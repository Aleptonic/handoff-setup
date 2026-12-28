#!/usr/bin/env python3
"""handoff-setup: scan a repo, plan the multi-agent handoff files, apply them.

  bootstrap.py scan  [--repo PATH]
  bootstrap.py plan  [--repo PATH] [--project FILE] [--agent NAME] [--skip codex,claude-hooks,antigravity]
  bootstrap.py apply [same options]            # writes; `plan` never writes

Rules the script keeps, so the skill is safe to run in any repo and to re-run:
  - never overwrites a file it did not create; it merges or reports a conflict
  - only touches the text between its own <!-- handoff:... --> markers
  - TASKS.md and HANDOFF.md are never rewritten, only created or prepended to
  - a HANDOFF.md entry is added only when something actually changed
"""
import argparse, difflib, hashlib, json, re, subprocess, sys
from datetime import datetime
from pathlib import Path

VERSION = "3"
SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"

P_RE = re.compile(r"<!-- handoff:project:start -->\n(.*?)\n<!-- handoff:project:end -->", re.S)
PR_RE = re.compile(r"<!-- handoff:process v(\d+) start -->\n(.*?)\n<!-- handoff:process end -->", re.S)
CHECK = "scripts/handoff-check.sh"
START_CMD = f'"$(git rev-parse --show-toplevel)/{CHECK}" --start'
STOP_CMD = f'"$(git rev-parse --show-toplevel)/{CHECK}" --hook'
# Claude Code: re-record the baseline on startup, resume and /clear, but never on
# compaction (that would hide this session's own uncommitted work).
# Codex: kept at "startup"; Codex trusts each hook by hash, so changing it would
# make the human re-approve the hook in every repo.
HOOKS = {".claude/settings.json": {"SessionStart": ("startup|resume|clear", START_CMD), "Stop": (None, STOP_CMD)},
         ".codex/hooks.json": {"SessionStart": ("startup", START_CMD), "Stop": (None, STOP_CMD)}}
OLD_MATCHERS = {"startup"}  # matchers earlier versions wrote; safe to upgrade
# Antigravity: one named hook in .agents/hooks.json. Its hooks answer in JSON (exit codes
# do not block a stop there) and run with no trust prompt, so `plan` must show this file.
# SessionStart fires only for a new conversation, not on resume. The hook runs in .agents/,
# so the command finds the repo root itself.
AGY_HOOKS = ".agents/hooks.json"
AGY_RULE = ".agents/rules/antigravity.md"  # names the agent; Antigravity loads always_on rules every turn
AGY_NAME = "handoff-check"
AGY_ENTRY = {"SessionStart": [{"type": "command", "command": f'"$(git rev-parse --show-toplevel)/{CHECK}" --agy-start', "timeout": 60}],
             "Stop": [{"type": "command", "command": f'"$(git rev-parse --show-toplevel)/{CHECK}" --agy-hook', "timeout": 60}]}

# sha256 of files exactly as earlier skill versions wrote them. A repo copy that
# matches one of these was never edited by hand, so it is safe to upgrade.
# Anything else is the human's edit and is kept (reported as CONFLICT).
STOCK_PROCESS = {"ed84d0f8005d1171cb6dbc672ea723b40907a59c87f51ed6d55d9612e2b3b02e": "1",
                 "d8337814fa9fb76abbfed041fee7a4dbaef3c43e6e2c2cf8e91fb64545a607bd": "2"}
STOCK_AGY_RULE = {}  # sha256 -> label of .agents/rules/antigravity.md as earlier versions wrote it
STOCK_CHECK = {"699cd78ed1e51c9e4c0a53e6ba6d08a0c68edaa2921f7f52cbeb627da0fe2178": "1",
               "cede65e00831129cc5138f81cfe1ef5028bfe6aa20ca1c386271cb95d358abae": "2.0",
               "678de3cb005180e7d17d9e4990f34fb6c5e6ad13f4efa85c96518dbbb41f2a63": "2.1"}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sh(cmd, cwd, check=False):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"command failed: {' '.join(cmd)}\n{r.stderr}")
    return r.stdout.strip() if r.returncode == 0 else ""


def repo_root(arg):
    start = Path(arg or ".").resolve()
    top = sh(["git", "rev-parse", "--show-toplevel"], start)
    if not top:
        sys.exit("NOT_A_GIT_REPO: run `git init` here first (the handoff system lives in git).")
    return Path(top)


def read(p):
    return p.read_text() if p.exists() else None


# ---------------------------------------------------------------- scan
def scan(root):
    manifests = [n for n in ["package.json", "pubspec.yaml", "pyproject.toml", "requirements.txt",
                             "Cargo.toml", "go.mod", "Gemfile", "pom.xml", "build.gradle", "Makefile",
                             "docker-compose.yml", "vercel.json", "next.config.js", "tsconfig.json"]
                 if (root / n).exists()]
    readmes = [p.name for p in root.glob("README*")]
    top = sorted(p.name + ("/" if p.is_dir() else "") for p in root.iterdir()
                 if not p.name.startswith(".") and p.name not in {"node_modules"})
    commits = sh(["git", "rev-list", "--count", "HEAD"], root) or "0"
    tracked = len([l for l in sh(["git", "ls-files"], root).splitlines() if l])
    existing = {n: (root / n).exists() for n in
                ["AGENTS.md", "CLAUDE.md", "TASKS.md", "HANDOFF.md", CHECK,
                 ".claude/settings.json", ".codex/hooks.json", AGY_HOOKS, AGY_RULE]}
    a = read(root / "AGENTS.md") or ""
    state = ("set_up" if PR_RE.search(a) else "partial" if any(existing.values()) else "none")
    return {"repo": str(root), "commits": int(commits), "tracked_files": tracked,
            "fresh": int(commits) <= 1 and tracked <= 5 and not manifests,
            "manifests": manifests, "readmes": readmes, "top_level": top, "existing": existing,
            "handoff_state": state,
            "process_version_in_repo": (PR_RE.search(a).group(1) if PR_RE.search(a) else None),
            "process_version_in_skill": VERSION}


# ---------------------------------------------------------------- project block
def project_block(proj):
    if not proj:
        return ("## What this repo is\n\n"
                "TODO(handoff-setup): one paragraph on what this project is and who it is for.\n\n"
                "## Layout\n\nTODO(handoff-setup): the main folders and what each is for.\n\n"
                "## Decisions on record (with evidence)\n\n"
                "- TODO(handoff-setup): add decisions as they are made, each with a commit hash or file.\n\n"
                "## Commands\n\n```bash\n# TODO(handoff-setup): install / run / test / lint commands\n```\n\n"
                "## Code style\n\n- Match the surrounding code: naming, comment density, file layout.\n"
                "- Add no new package or dependency unless the task spec allows it.")
    out = ["## What this repo is", "", proj.get("what", "TODO(handoff-setup)").strip(), ""]
    if proj.get("layout"):
        out += ["## Layout", ""] + [f"- `{x['path']}` — {x['desc']}" for x in proj["layout"]] + [""]
    out += ["## Decisions on record (with evidence)", ""]
    out += [f"- {d}" for d in proj.get("decisions", [])] or ["- None yet. Add each decision with a commit hash or file."]
    out += ["", "## Commands", "", "```bash", proj.get("commands", "# TODO(handoff-setup)").strip(), "```", "",
            "## Code style", ""]
    out += [f"- {s}" for s in proj.get("style", ["Match the surrounding code: naming, comment density, file layout.",
                                                    "Add no new package or dependency unless the task spec allows it."])]
    return "\n".join(out)


def render_agents(proj):
    t = (ASSETS / "AGENTS.template.md").read_text().replace("{{VERSION}}", VERSION)
    return t.replace("{{PROJECT_BLOCK}}", project_block(proj))


def process_block():
    return PR_RE.search((ASSETS / "AGENTS.template.md").read_text().replace("{{VERSION}}", VERSION)).group(0)


def local_block():
    return re.search(r"<!-- handoff:local:start -->.*?<!-- handoff:local:end -->",
                     (ASSETS / "AGENTS.template.md").read_text(), re.S).group(0)


# ---------------------------------------------------------------- planning
class Act:
    def __init__(s, path, kind, why, old=None, new=None, mode=None):
        s.path, s.kind, s.why, s.old, s.new, s.mode = path, kind, why, old, new, mode


def plan_agents(root, proj, acts):
    p, cur = root / "AGENTS.md", read(root / "AGENTS.md")
    if cur is None:
        acts.append(Act("AGENTS.md", "create", "new file from template", None, render_agents(proj)))
        return
    new, notes, kept = cur, [], []
    m = PR_RE.search(new)
    if m:
        if m.group(0) != process_block():
            if sha(m.group(0)) in STOCK_PROCESS:
                new = new.replace(m.group(0), process_block())
                notes.append(f"process rules v{m.group(1)} -> v{VERSION}")
                if "<!-- handoff:local:start -->" not in new:
                    new = new.replace(process_block(), process_block() + "\n\n" + local_block(), 1)
                    notes.append("added the handoff:local section for this repo's own rules")
            else:
                kept.append(f"process rules (v{m.group(1)}) were edited by hand, so they were kept. "
                            f"Move your own rules into the handoff:local section, then re-run to get v{VERSION}")
    elif "handoff-check.sh" in cur or "## Multi-agent handoff" in cur:
        kept.append("file already has handoff rules but no skill markers; nothing appended, "
                    "so the rules are not duplicated")
    else:
        new = new.rstrip("\n") + "\n\n" + process_block() + "\n"
        notes.append("appended process rules; your existing text is untouched")
    if proj:
        block = f"<!-- handoff:project:start -->\n{project_block(proj)}\n<!-- handoff:project:end -->"
        pm = P_RE.search(new)
        if pm and pm.group(0) != block:
            new = new.replace(pm.group(0), block)
            notes.append("project block refreshed")
        elif not pm:
            notes.append("project block not added: file has no markers, so your own sections are kept")
    if new != cur:
        acts.append(Act("AGENTS.md", "update", "; ".join(notes + [f"NOT CHANGED: {k}" for k in kept]), cur, new))
    elif kept:
        acts.append(Act("AGENTS.md", "conflict", "; ".join(kept)))
    else:
        acts.append(Act("AGENTS.md", "noop", "already current" + (" (project block has TODOs)" if "TODO(handoff-setup)" in cur else "")))


def plan_claude(root, acts):
    cur = read(root / "CLAUDE.md")
    if cur is None:
        acts.append(Act("CLAUDE.md", "create", "new file from template", None, (ASSETS / "CLAUDE.template.md").read_text()))
    elif "@AGENTS.md" not in cur:
        acts.append(Act("CLAUDE.md", "update", "added `@AGENTS.md` import at the top; rest kept", cur, "@AGENTS.md\n\n" + cur))
    else:
        acts.append(Act("CLAUDE.md", "noop", "already imports AGENTS.md"))


def plan_script(root, acts):
    src = (ASSETS / "handoff-check.sh").read_text()
    cur = read(root / CHECK)
    if cur is None:
        acts.append(Act(CHECK, "create", "check script", None, src, mode=0o755))
    elif cur == src:
        acts.append(Act(CHECK, "noop", "identical to the skill's copy"))
    elif sha(cur) in STOCK_CHECK:
        acts.append(Act(CHECK, "update", f"unedited v{STOCK_CHECK[sha(cur)]} copy -> current", cur, src, mode=0o755))
    else:
        acts.append(Act(CHECK, "conflict", "differs from the skill's copy; kept yours (diff it by hand if you want the new one)"))


def merge_hooks(text, rel):
    try:
        data = json.loads(text) if text else {}
    except json.JSONDecodeError:
        return None, "existing file is not valid JSON; not touched"
    hooks = data.setdefault("hooks", {})
    added = []
    for event, (matcher, cmd) in HOOKS[rel].items():
        entries = hooks.setdefault(event, [])
        mine = [e for e in entries if any(cmd in h.get("command", "") for h in e.get("hooks", []))]
        if mine:
            for e in mine:  # upgrade a matcher an older version wrote; leave the human's own alone
                if matcher and e.get("matcher") != matcher and e.get("matcher") in OLD_MATCHERS:
                    e["matcher"] = matcher
                    added.append(f"{event} matcher -> {matcher}")
            continue
        entry = {"hooks": [{"type": "command", "command": cmd}]}
        if matcher:
            entry = {"matcher": matcher, **entry}
        entries.append(entry)
        added.append(event)
    return (json.dumps(data, indent=2) + "\n", added)


def plan_hooks(root, rel, acts):
    cur = read(root / rel)
    new, added = merge_hooks(cur, rel)
    if new is None:
        acts.append(Act(rel, "conflict", added))
    elif cur is None:
        acts.append(Act(rel, "create", "hooks: " + ", ".join(added), None, new))
    elif added:
        acts.append(Act(rel, "update", "hooks: " + ", ".join(added) + "; other settings kept", cur, new))
    else:
        acts.append(Act(rel, "noop", "hooks already present"))


def merge_agy_hooks(text):
    """Add our named hook to .agents/hooks.json; keep every other named hook as it is."""
    try:
        data = json.loads(text) if text else {}
    except json.JSONDecodeError:
        return None, "existing file is not valid JSON; not touched"
    if not isinstance(data, dict):
        return None, "existing file is not a JSON object of named hooks; not touched"
    if AGY_NAME in data:
        if data[AGY_NAME] == AGY_ENTRY:
            return text, []
        return None, f"the `{AGY_NAME}` hook was edited by hand; kept yours"
    ours = {h["command"] for hs in AGY_ENTRY.values() for h in hs}
    if any(isinstance(h, dict) and h.get("command") in ours
           for spec in data.values() if isinstance(spec, dict)
           for hs in spec.values() if isinstance(hs, list) for h in hs):
        return text, []  # the human already wired the check under another name
    data[AGY_NAME] = AGY_ENTRY
    return json.dumps(data, indent=2) + "\n", ["SessionStart", "Stop"]


def plan_agy_rule(root, acts):
    src = (ASSETS / "antigravity.rule.md").read_text()
    cur = read(root / AGY_RULE)
    if cur is None:
        acts.append(Act(AGY_RULE, "create", "Antigravity rule: agent name `antigravity`", None, src))
    elif cur == src:
        acts.append(Act(AGY_RULE, "noop", "identical to the skill's copy"))
    elif sha(cur) in STOCK_AGY_RULE:
        acts.append(Act(AGY_RULE, "update", f"unedited v{STOCK_AGY_RULE[sha(cur)]} copy -> current", cur, src))
    else:
        acts.append(Act(AGY_RULE, "conflict", "differs from the skill's copy; kept yours"))


def plan_agy_hooks(root, acts):
    cur = read(root / AGY_HOOKS)
    new, added = merge_agy_hooks(cur)
    if new is None:
        acts.append(Act(AGY_HOOKS, "conflict", added))
    elif cur is None:
        acts.append(Act(AGY_HOOKS, "create", "Antigravity hooks: " + ", ".join(added)
                        + " (Antigravity runs workspace hooks without asking)", None, new))
    elif added:
        acts.append(Act(AGY_HOOKS, "update", "Antigravity hooks: " + ", ".join(added) + "; other named hooks kept", cur, new))
    else:
        acts.append(Act(AGY_HOOKS, "noop", "hooks already present"))


def plan_tasks_handoff(root, proj, acts, changed):
    todo = proj is None
    rows = ("| T01 | Fill in the project context in `AGENTS.md` (run the handoff-setup skill again once the repo has content) "
            "| arch | — | todo | — | — |") if todo else ""
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    if not (root / "TASKS.md").exists():
        t = (ASSETS / "TASKS.template.md").read_text().replace("{{DATE}}", today).replace("{{TASK_ROWS}}", rows)
        acts.append(Act("TASKS.md", "create", "new file from template", None, t))
    else:
        acts.append(Act("TASKS.md", "noop", "exists; never rewritten by the skill"))
    if not (root / "HANDOFF.md").exists():
        acts.append(Act("HANDOFF.md", "create", "new log with the creation entry", None, "# Handoff log — newest on top, append only\n\n@ENTRY@"))
    elif changed:
        cur = read(root / "HANDOFF.md")
        lines = cur.split("\n", 1)
        head, rest = (lines[0], lines[1] if len(lines) > 1 else "")
        acts.append(Act("HANDOFF.md", "update", "new entry on top; older entries untouched",
                        cur, head + "\n\n@ENTRY@\n" + rest.lstrip("\n")))
    else:
        acts.append(Act("HANDOFF.md", "noop", "nothing changed, so no entry"))


def entry_text(root, acts, agent, first, todo):
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    prev = sh(["git", "log", "-1", "--format=%h"], root) or "—"
    did = [f"{a.kind} {a.path}" for a in acts if a.kind in ("create", "update")]
    skipped = [f"{a.path} ({a.why})" for a in acts if a.kind == "conflict"]
    verb = "set up" if first else "refreshed"
    kept = any(a.kind == "update" or a.kind == "noop" for a in acts)
    body = (f"- [{stamp}, {agent}:arch, —] Done: {verb} the multi-agent handoff system with the\n"
            f"  handoff-setup skill (process rules v{VERSION}).\n"
            f"  Changes: {', '.join(did)}.\n"
            f"  Commit {prev} (the commit before the one carrying this entry). Verified: not yet;\n"
            f"  scripts/handoff-check.sh has not been run after the commit.\n"
            f"  Decisions: the skill writes only between its own markers and never overwrites a file it did\n"
            f"  not create." + (" Existing files were merged." if kept and not first else "")
            + (f" Kept as-is: {'; '.join(skipped)}." if skipped else "") + "\n"
            f"  Next: {'fill the TODO(handoff-setup) sections in AGENTS.md (re-run the skill once the repo has content), then ' if todo else ''}"
            f"commit and run scripts/handoff-check.sh. Blockers: none.\n")
    return body


def build_plan(root, proj, agent, skip):
    acts = []
    plan_agents(root, proj, acts)
    plan_claude(root, acts)
    plan_script(root, acts)
    if "claude-hooks" not in skip:
        plan_hooks(root, ".claude/settings.json", acts)
    if "codex" not in skip:
        plan_hooks(root, ".codex/hooks.json", acts)
    if "antigravity" not in skip:
        plan_agy_hooks(root, acts)
        plan_agy_rule(root, acts)
    first = not PR_RE.search(read(root / "AGENTS.md") or "")
    changed = any(a.kind in ("create", "update") for a in acts)
    plan_tasks_handoff(root, proj, acts, changed)
    todo = proj is None and any("TODO(handoff-setup)" in (a.new or a.old or "") for a in acts if a.path == "AGENTS.md")
    for a in acts:
        if a.new and "@ENTRY@" in a.new:
            a.new = a.new.replace("@ENTRY@", entry_text(root, [x for x in acts if x.path != "HANDOFF.md"], agent, first, todo))
    return acts


def show(acts, root, verbose):
    for a in acts:
        print(f"[{a.kind.upper():8}] {a.path} — {a.why}")
        if verbose and a.kind == "update":
            d = difflib.unified_diff((a.old or "").splitlines(), (a.new or "").splitlines(), "before", "after", lineterm="", n=1)
            print("\n".join("    " + l for l in list(d)[:80]))
        elif verbose and a.kind == "create" and a.new:
            print("\n".join("    + " + l for l in (a.new or "").splitlines()[:12]) + "\n    + ...")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["scan", "plan", "apply"])
    ap.add_argument("--repo")
    ap.add_argument("--project", help="JSON file: what, layout[{path,desc}], decisions[], commands, style[]")
    ap.add_argument("--agent", default="claude")
    ap.add_argument("--skip", default="", help="comma list: codex, claude-hooks, antigravity")
    a = ap.parse_args()
    root = repo_root(a.repo)
    if a.cmd == "scan":
        print(json.dumps(scan(root), indent=2))
        return
    proj = json.loads(Path(a.project).read_text()) if a.project else None
    acts = build_plan(root, proj, a.agent, {s for s in a.skip.split(",") if s})
    show(acts, root, verbose=(a.cmd == "plan"))
    if a.cmd == "plan":
        n = sum(1 for x in acts if x.kind in ("create", "update"))
        print(f"\nDRY RUN: {n} file(s) would change. Nothing written.")
        return
    for x in acts:
        if x.kind in ("create", "update"):
            f = root / x.path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(x.new)
            if x.mode:
                f.chmod(x.mode)
    print(f"\nAPPLIED. Nothing is committed or pushed. Next: review `git diff`, then commit by path.")


if __name__ == "__main__":
    main()
