#!/usr/bin/env python3
"""Upgrade, merge and version-guard tests for scripts/bootstrap.py.

Usage: python3 tests/test_bootstrap.py   (needs git and python3; standard library only)
       TEST_BASH=/bin/bash python3 tests/test_bootstrap.py   # run the check script with another bash

tests/smoke.sh covers a fresh install and the check script's gate. This file covers
what the README promises on top of that: older unedited installs upgrade in place,
hand edits are kept, existing files are merged, and a release cannot change the
process block or the check script without recording the old version's hash.

Fixtures (tests/fixtures/):
  process/v<N>.md   the process block exactly as process rules vN wrote it
  check/<label>.sh  handoff-check.sh exactly as the skill wrote it at <label>
  check/current.sh  a copy of assets/handoff-check.sh as of the current release
  agy-rule/<label>.md, agy-rule/current.md   the same for assets/antigravity.rule.md
"""
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
BOOT = SKILL / "scripts" / "bootstrap.py"
FIX = SKILL / "tests" / "fixtures"

_spec = importlib.util.spec_from_file_location("bootstrap", BOOT)
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)

# Stock hashes whose source file no longer exists anywhere, so they have no fixture.
# Keep this list short: every entry here is an upgrade path the tests cannot exercise.
LOST_CHECK = {"cede65e00831129cc5138f81cfe1ef5028bfe6aa20ca1c386271cb95d358abae": "2.0"}

BASH = os.environ.get("TEST_BASH", "bash")

GIT_ENV = {**os.environ,
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

RERUN_FIX = ("If you changed it on purpose:\n"
             "  1. Save the previous version as a fixture (see the names in tests/fixtures/).\n"
             "  2. Add its sha256 to {table} in scripts/bootstrap.py{bump}.\n"
             "  3. Save the new version as the current fixture.\n"
             "See maintainer docs: 'Upgrade hashes'.")


def run(cmd, cwd, stdin=None):
    return subprocess.run(cmd, cwd=cwd, env=GIT_ENV, input=stdin, capture_output=True, text=True)


class Repo:
    """A throwaway git repo."""

    def __init__(self, commit=True):
        self.path = Path(tempfile.mkdtemp(prefix="handoff-test-"))
        self.git("init", "-q")
        if commit:
            self.write("README.md", "# demo\n")
            self.git("add", "README.md")
            self.git("commit", "-qm", "init")

    def git(self, *args):
        r = run(["git", *args], self.path)
        if r.returncode:
            raise AssertionError(f"git {' '.join(args)} failed: {r.stderr}")
        return r.stdout

    def write(self, rel, text):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def read(self, rel):
        return (self.path / rel).read_text()

    def boot(self, cmd, *extra):
        r = run([sys.executable, "-I", str(BOOT), cmd, "--repo", str(self.path), *extra], self.path)
        if r.returncode:
            raise AssertionError(f"bootstrap {cmd} failed:\n{r.stdout}\n{r.stderr}")
        return r.stdout

    def check(self, *args):
        return run([BASH, "scripts/handoff-check.sh", *args], self.path).returncode

    def agy(self, mode, payload, cwd=None):
        """Run an Antigravity mode as Antigravity does: JSON on stdin, from .agents/. Returns (exit, stdout)."""
        script = str(self.path / "scripts" / "handoff-check.sh")
        r = run([BASH, script, mode], cwd or self.path / ".agents", stdin=json.dumps(payload))
        return r.returncode, r.stdout

    def changes_planned(self, *extra):
        return [l for l in self.boot("plan", *extra).splitlines() if re.match(r"^\[(CREATE|UPDATE)", l)]

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)


def line_for(out, path):
    """The plan/apply summary line for one file, e.g. '[UPDATE  ] AGENTS.md — ...'."""
    for l in out.splitlines():
        if re.match(rf"^\[[A-Z ]+\] {re.escape(path)} — ", l):
            return l
    raise AssertionError(f"no line for {path} in:\n{out}")


def process_fixtures():
    out = {}
    for p in sorted((FIX / "process").glob("v*.md")):
        out[int(p.stem[1:])] = p.read_text()
    return out


def check_fixtures():
    return {p.stem: p.read_text() for p in sorted((FIX / "check").glob("*.sh"))}


def rule_fixtures():
    return {p.stem: p.read_text() for p in sorted((FIX / "agy-rule").glob("*.md"))}


def agents_with(process_text, project="Demo project.", local=True):
    """An AGENTS.md as the skill would have written it, around a given process block."""
    parts = ["# AGENTS.md — shared rules for every agent", "",
             "<!-- handoff:project:start -->", f"## What this repo is\n\n{project}", "<!-- handoff:project:end -->", "",
             process_text, ""]
    if local:
        parts += [b.local_block(), ""]
    return "\n".join(parts)


# ---------------------------------------------------------------- version guard
class VersionGuard(unittest.TestCase):
    """Fails when the process block or check script changes without recording the old hash."""

    def test_process_block_matches_current_fixture(self):
        fx = process_fixtures()
        cur = fx.get(int(b.VERSION))
        self.assertIsNotNone(cur, f"no fixture tests/fixtures/process/v{b.VERSION}.md for VERSION = \"{b.VERSION}\"")
        self.assertEqual(b.process_block(), cur,
                         f"The process block in assets/AGENTS.template.md changed, but VERSION is still "
                         f"\"{b.VERSION}\" and tests/fixtures/process/v{b.VERSION}.md still holds the old text.\n"
                         + RERUN_FIX.format(table="STOCK_PROCESS", bump=", and bump VERSION"))

    def test_old_process_fixtures_are_recorded(self):
        for n, text in process_fixtures().items():
            if n == int(b.VERSION):
                continue
            self.assertLess(n, int(b.VERSION), f"fixture v{n}.md is newer than VERSION {b.VERSION}")
            self.assertEqual(b.STOCK_PROCESS.get(b.sha(text)), str(n),
                             f"tests/fixtures/process/v{n}.md is not in STOCK_PROCESS as \"{n}\": "
                             f"repos on rules v{n} would get CONFLICT instead of an upgrade.")

    def test_every_stock_process_hash_has_a_fixture(self):
        have = {b.sha(t) for n, t in process_fixtures().items()}
        for h, n in b.STOCK_PROCESS.items():
            self.assertIn(h, have, f"STOCK_PROCESS entry v{n} ({h[:12]}…) has no fixture, so its upgrade is untested")

    def test_current_process_block_is_not_stock(self):
        self.assertNotIn(b.sha(b.process_block()), b.STOCK_PROCESS,
                         "the current process block is listed in STOCK_PROCESS as an old version")

    def test_check_script_matches_current_fixture(self):
        cur = check_fixtures().get("current")
        self.assertIsNotNone(cur, "no fixture tests/fixtures/check/current.sh")
        self.assertEqual((SKILL / "assets" / "handoff-check.sh").read_text(), cur,
                         "assets/handoff-check.sh changed, but tests/fixtures/check/current.sh still holds the old text.\n"
                         + RERUN_FIX.format(table="STOCK_CHECK", bump=""))

    def test_old_check_fixtures_are_recorded(self):
        for label, text in check_fixtures().items():
            if label == "current":
                continue
            self.assertEqual(b.STOCK_CHECK.get(b.sha(text)), label,
                             f"tests/fixtures/check/{label}.sh is not in STOCK_CHECK as \"{label}\": "
                             f"repos with that copy would get CONFLICT instead of an upgrade.")

    def test_every_stock_check_hash_has_a_fixture(self):
        have = {b.sha(t) for t in check_fixtures().values()}
        for h, label in b.STOCK_CHECK.items():
            if h in LOST_CHECK:
                continue
            self.assertIn(h, have, f"STOCK_CHECK entry {label} ({h[:12]}…) has no fixture, so its upgrade is untested")

    def test_antigravity_rule_matches_current_fixture(self):
        cur = rule_fixtures().get("current")
        self.assertIsNotNone(cur, "no fixture tests/fixtures/agy-rule/current.md")
        self.assertEqual((SKILL / "assets" / "antigravity.rule.md").read_text(), cur,
                         "assets/antigravity.rule.md changed, but tests/fixtures/agy-rule/current.md still holds the old text.\n"
                         + RERUN_FIX.format(table="STOCK_AGY_RULE", bump=""))

    def test_old_antigravity_rules_are_recorded(self):
        have = set()
        for label, text in rule_fixtures().items():
            have.add(b.sha(text))
            if label != "current":
                self.assertEqual(b.STOCK_AGY_RULE.get(b.sha(text)), label,
                                 f"tests/fixtures/agy-rule/{label}.md is not in STOCK_AGY_RULE as \"{label}\"")
        for h, label in b.STOCK_AGY_RULE.items():
            self.assertIn(h, have, f"STOCK_AGY_RULE entry {label} has no fixture")
        cur = (SKILL / "assets" / "antigravity.rule.md").read_text()
        self.assertNotIn(b.sha(cur), b.STOCK_AGY_RULE, "the current rule is listed in STOCK_AGY_RULE")

    def test_current_check_script_is_not_stock(self):
        cur = (SKILL / "assets" / "handoff-check.sh").read_text()
        self.assertNotIn(b.sha(cur), b.STOCK_CHECK, "the current check script is listed in STOCK_CHECK as an old version")


# ---------------------------------------------------------------- upgrades
class Upgrades(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.cleanup()

    def test_unedited_old_process_rules_upgrade_in_place(self):
        for n, old in process_fixtures().items():
            if n == int(b.VERSION):
                continue
            for local in (True, False):  # v1 installs predate the handoff:local section
                with self.subTest(version=n, has_local=local):
                    r = Repo()
                    try:
                        r.write("AGENTS.md", agents_with(old, local=local))
                        out = r.boot("apply")
                        self.assertIn(f"process rules v{n} -> v{b.VERSION}", line_for(out, "AGENTS.md"))
                        a = r.read("AGENTS.md")
                        self.assertIn(b.process_block(), a)
                        self.assertNotIn(old, a)
                        self.assertEqual(a.count("<!-- handoff:local:start -->"), 1)
                        self.assertIn("Demo project.", a, "project block was lost")
                        self.assertEqual(r.changes_planned(), [], "re-run after the upgrade is not idempotent")
                    finally:
                        r.cleanup()

    def test_hand_edited_old_process_rules_are_kept(self):
        old = process_fixtures()[min(process_fixtures())]
        edited = old.replace("\n<!-- handoff:process end -->", "\n- My own rule.\n<!-- handoff:process end -->")
        before = self.r.write("AGENTS.md", agents_with(edited)).read_text()
        out = self.r.boot("apply")
        self.assertIn("[CONFLICT] AGENTS.md", out)
        self.assertIn("edited by hand", line_for(out, "AGENTS.md"))
        self.assertEqual(self.r.read("AGENTS.md"), before)

    def test_hand_edited_current_process_rules_are_kept(self):
        edited = b.process_block().replace("## Never", "## Never\n\n- My own rule.", 1)
        self.assertNotEqual(edited, b.process_block())
        before = self.r.write("AGENTS.md", agents_with(edited)).read_text()
        out = self.r.boot("apply")
        self.assertIn("[CONFLICT] AGENTS.md", out)
        self.assertEqual(self.r.read("AGENTS.md"), before)

    def test_unedited_old_check_script_upgrades(self):
        current = (SKILL / "assets" / "handoff-check.sh").read_text()
        for label, old in check_fixtures().items():
            if label == "current":
                continue
            with self.subTest(label=label):
                r = Repo()
                try:
                    r.write(b.CHECK, old)
                    out = r.boot("apply")
                    self.assertIn(f"unedited v{label} copy -> current", line_for(out, b.CHECK))
                    self.assertEqual(r.read(b.CHECK), current)
                    self.assertTrue(os.access(r.path / b.CHECK, os.X_OK), "upgraded script is not executable")
                finally:
                    r.cleanup()

    def test_hand_edited_check_script_is_kept(self):
        edited = (SKILL / "assets" / "handoff-check.sh").read_text() + "\n# my tweak\n"
        self.r.write(b.CHECK, edited)
        out = self.r.boot("apply")
        self.assertIn(f"[CONFLICT] {b.CHECK}", out)
        self.assertEqual(self.r.read(b.CHECK), edited)

    def test_old_startup_matcher_is_upgraded(self):
        old = {"hooks": {"SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": b.START_CMD}]}],
                         "Stop": [{"hooks": [{"type": "command", "command": b.STOP_CMD}]}]}}
        self.r.write(".claude/settings.json", json.dumps(old, indent=2) + "\n")
        self.r.write(".codex/hooks.json", json.dumps(old, indent=2) + "\n")
        out = self.r.boot("apply")
        self.assertIn("SessionStart matcher -> startup|resume|clear", line_for(out, ".claude/settings.json"))
        claude = json.loads(self.r.read(".claude/settings.json"))
        self.assertEqual(claude["hooks"]["SessionStart"][0]["matcher"], "startup|resume|clear")
        self.assertEqual(len(claude["hooks"]["Stop"]), 1, "Stop hook was duplicated")
        # Codex trusts hooks by hash, so its matcher must stay as it was.
        self.assertIn("[NOOP    ] .codex/hooks.json", out)
        self.assertEqual(json.loads(self.r.read(".codex/hooks.json")), old)

    def test_human_matcher_on_our_hook_is_left_alone(self):
        mine = {"hooks": {"SessionStart": [{"matcher": "startup|resume", "hooks": [{"type": "command", "command": b.START_CMD}]}],
                          "Stop": [{"hooks": [{"type": "command", "command": b.STOP_CMD}]}]}}
        self.r.write(".claude/settings.json", json.dumps(mine, indent=2) + "\n")
        out = self.r.boot("apply")
        self.assertIn("[NOOP    ] .claude/settings.json", out)
        self.assertEqual(json.loads(self.r.read(".claude/settings.json")), mine)


# ---------------------------------------------------------------- merges into existing files
class Merges(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.cleanup()

    def test_agents_md_without_markers_gets_rules_appended(self):
        own = "# My rules\n\nBe kind to the build.\n"
        self.r.write("AGENTS.md", own)
        proj = self.r.write("proj.json", json.dumps({"what": "A demo."}))
        out = self.r.boot("apply", "--project", str(proj))
        why = line_for(out, "AGENTS.md")
        self.assertIn("appended process rules", why)
        self.assertIn("project block not added", why)
        a = self.r.read("AGENTS.md")
        self.assertTrue(a.startswith(own.rstrip("\n")), "the human's text was changed")
        self.assertEqual(a.count(b.process_block()), 1)
        self.assertNotIn("handoff:project:start", a)
        self.assertEqual(self.r.changes_planned("--project", str(proj)), [], "re-run is not idempotent")

    def test_agents_md_with_handwritten_handoff_rules_is_not_touched(self):
        own = "# Rules\n\nRun scripts/handoff-check.sh before you stop.\n"
        self.r.write("AGENTS.md", own)
        out = self.r.boot("apply")
        self.assertIn("[CONFLICT] AGENTS.md", out)
        self.assertIn("not duplicated", line_for(out, "AGENTS.md"))
        self.assertEqual(self.r.read("AGENTS.md"), own)

    def test_claude_md_without_import_gets_it_prepended(self):
        self.r.write("CLAUDE.md", "My Claude notes.\n")
        self.r.boot("apply")
        self.assertEqual(self.r.read("CLAUDE.md"), "@AGENTS.md\n\nMy Claude notes.\n")

    def test_settings_with_other_hooks_are_merged(self):
        theirs = {"permissions": {"allow": ["Bash(npm test)"]},
                  "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "./lint.sh"}]}],
                            "Stop": [{"hooks": [{"type": "command", "command": "./notify.sh"}]}]}}
        self.r.write(".claude/settings.json", json.dumps(theirs, indent=2) + "\n")
        out = self.r.boot("apply")
        self.assertIn("other settings kept", line_for(out, ".claude/settings.json"))
        got = json.loads(self.r.read(".claude/settings.json"))
        self.assertEqual(got["permissions"], theirs["permissions"])
        self.assertEqual(got["hooks"]["PreToolUse"], theirs["hooks"]["PreToolUse"])
        stops = [h["command"] for e in got["hooks"]["Stop"] for h in e["hooks"]]
        self.assertEqual(stops, ["./notify.sh", b.STOP_CMD], "the human's Stop hook was lost or reordered")
        self.assertEqual(got["hooks"]["SessionStart"][0]["matcher"], "startup|resume|clear")
        self.assertEqual(self.r.changes_planned(), [], "re-run is not idempotent")

    def test_invalid_json_settings_are_not_touched(self):
        bad = '{"hooks": {"Stop": [ }\n'
        self.r.write(".claude/settings.json", bad)
        out = self.r.boot("apply")
        self.assertIn("[CONFLICT] .claude/settings.json", out)
        self.assertIn("not valid JSON", line_for(out, ".claude/settings.json"))
        self.assertEqual(self.r.read(".claude/settings.json"), bad)
        self.assertTrue((self.r.path / ".codex/hooks.json").exists(), "one bad file stopped the other hooks")

    def test_skip_writes_no_hook_files(self):
        self.r.boot("apply", "--skip", "codex,claude-hooks")
        self.assertFalse((self.r.path / ".claude/settings.json").exists())
        self.assertFalse((self.r.path / ".codex/hooks.json").exists())

    def test_existing_tasks_and_handoff_are_preserved(self):
        tasks = "# Tasks\n\n| T07 | mine |\n"
        log = "# Handoff log\n\n- [2026-01-01 10:00, claude:exec, T07] Done: old entry.\n"
        self.r.write("TASKS.md", tasks)
        self.r.write("HANDOFF.md", log)
        self.r.boot("apply")
        self.assertEqual(self.r.read("TASKS.md"), tasks)
        h = self.r.read("HANDOFF.md")
        self.assertTrue(h.startswith("# Handoff log\n\n- ["), "new entry is not on top")
        self.assertIn("Done: set up the multi-agent handoff system", h)
        self.assertTrue(h.endswith("- [2026-01-01 10:00, claude:exec, T07] Done: old entry.\n"), "old entry was changed")


# ---------------------------------------------------------------- repo with no commits
class NoCommits(unittest.TestCase):
    def setUp(self):
        self.r = Repo(commit=False)

    def tearDown(self):
        self.r.cleanup()

    def test_install_and_check_without_head(self):
        out = self.r.boot("apply")
        self.assertIn("[CREATE  ] AGENTS.md", out)
        self.assertIn("Commit —", self.r.read("HANDOFF.md"))
        # Stage part of the install so the index path in snapshot() is used.
        self.r.git("add", "AGENTS.md", "CLAUDE.md")
        self.assertEqual(self.r.check("--start"), 0)
        self.assertEqual(self.r.check(), 0, "unchanged files after --start were counted")
        self.r.write("new.txt", "x\n")
        self.r.git("add", "new.txt")
        self.assertEqual(self.r.check(), 1, "a newly staged file was not caught")
        self.r.git("rm", "-q", "--cached", "new.txt")
        (self.r.path / "new.txt").unlink()
        self.assertEqual(self.r.check(), 0)
        self.r.write("AGENTS.md", self.r.read("AGENTS.md") + "\nedit\n")
        self.assertEqual(self.r.check(), 1, "an edit to a staged file was not caught")


# ---------------------------------------------------------------- Antigravity
# Stdin as Antigravity 1.6.4 sent it in the hook test (maintainer notes, 2026-12-28), trimmed.
AGY_START_IN = {"conversationId": "c0ffee00-0000-4000-8000-000000000000", "hookEventName": "SessionStart",
                "cwd": "/repo", "workspacePaths": ["/repo"], "modelName": "gemini-4-neon-high"}
AGY_STOP_IN = {**AGY_START_IN, "hookEventName": "Stop", "executionNum": 0, "continuationActive": False,
               "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "error": ""}


class AntigravityInstall(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.cleanup()

    def hooks(self):
        return json.loads(self.r.read(b.AGY_HOOKS))

    def test_fresh_install_writes_named_hook(self):
        out = self.r.boot("apply")
        self.assertIn("without asking", line_for(out, b.AGY_HOOKS))
        self.assertEqual(self.hooks(), {b.AGY_NAME: b.AGY_ENTRY})
        self.assertEqual(self.r.changes_planned(), [], "re-run is not idempotent")

    def test_plan_lists_the_file_before_writing(self):
        out = self.r.boot("plan")
        self.assertIn(f"[CREATE  ] {b.AGY_HOOKS}", out)
        self.assertFalse((self.r.path / b.AGY_HOOKS).exists(), "plan wrote the file")

    def test_other_named_hooks_are_kept(self):
        theirs = {"lint": {"PostToolUse": [{"matcher": "run_command", "hooks": [{"command": "./lint.sh"}]}]},
                  "off": {"enabled": False, "Stop": [{"command": "./x.sh"}]}}
        self.r.write(b.AGY_HOOKS, json.dumps(theirs, indent=2) + "\n")
        out = self.r.boot("apply")
        self.assertIn("other named hooks kept", line_for(out, b.AGY_HOOKS))
        self.assertEqual(self.hooks(), {**theirs, b.AGY_NAME: b.AGY_ENTRY})
        self.assertEqual(self.r.changes_planned(), [], "re-run is not idempotent")

    def test_invalid_or_unexpected_json_is_not_touched(self):
        for bad in ('{"lint": [ }\n', '[{"Stop": []}]\n'):
            with self.subTest(text=bad):
                self.r.write(b.AGY_HOOKS, bad)
                out = self.r.boot("apply")
                self.assertIn(f"[CONFLICT] {b.AGY_HOOKS}", out)
                self.assertEqual(self.r.read(b.AGY_HOOKS), bad)

    def test_hand_edited_hook_is_kept(self):
        edited = {b.AGY_NAME: {**b.AGY_ENTRY, "enabled": False}}
        text = json.dumps(edited, indent=2) + "\n"
        self.r.write(b.AGY_HOOKS, text)
        out = self.r.boot("apply")
        self.assertIn(f"[CONFLICT] {b.AGY_HOOKS}", out)
        self.assertIn("edited by hand", line_for(out, b.AGY_HOOKS))
        self.assertEqual(self.r.read(b.AGY_HOOKS), text)

    def test_check_wired_under_another_name_is_not_duplicated(self):
        mine = {"my-gate": {"Stop": [dict(b.AGY_ENTRY["Stop"][0])]}}
        text = json.dumps(mine, indent=2) + "\n"
        self.r.write(b.AGY_HOOKS, text)
        out = self.r.boot("apply")
        self.assertIn(f"[NOOP    ] {b.AGY_HOOKS}", out)
        self.assertEqual(self.r.read(b.AGY_HOOKS), text)

    def test_fresh_install_writes_the_name_rule(self):
        out = self.r.boot("apply")
        self.assertIn("agent name `antigravity`", line_for(out, b.AGY_RULE))
        rule = self.r.read(b.AGY_RULE)
        self.assertEqual(rule, (SKILL / "assets" / "antigravity.rule.md").read_text())
        self.assertTrue(rule.startswith("---\ntrigger: always_on\n---\n"), "rule must load every turn")
        self.assertIn("Agent name: `antigravity`", rule)

    def test_edited_name_rule_is_kept(self):
        mine = "---\ntrigger: always_on\n---\n\n- Agent name: `agy`.\n"
        self.r.write(b.AGY_RULE, mine)
        out = self.r.boot("apply")
        self.assertIn(f"[CONFLICT] {b.AGY_RULE}", out)
        self.assertEqual(self.r.read(b.AGY_RULE), mine)

    def test_other_rules_in_the_folder_are_untouched(self):
        self.r.write(".agents/rules/style.md", "Use tabs.\n")
        self.r.boot("apply")
        self.assertEqual(self.r.read(".agents/rules/style.md"), "Use tabs.\n")

    def test_old_name_rules_upgrade(self):
        current = (SKILL / "assets" / "antigravity.rule.md").read_text()
        for label, old in rule_fixtures().items():
            if label == "current":
                continue
            with self.subTest(label=label):
                r = Repo()
                try:
                    r.write(b.AGY_RULE, old)
                    self.assertIn(f"unedited v{label} copy -> current", line_for(r.boot("apply"), b.AGY_RULE))
                    self.assertEqual(r.read(b.AGY_RULE), current)
                finally:
                    r.cleanup()

    def test_skip_antigravity(self):
        self.r.boot("apply", "--skip", "antigravity")
        self.assertFalse((self.r.path / b.AGY_HOOKS).exists())
        self.assertFalse((self.r.path / b.AGY_RULE).exists())
        self.assertTrue((self.r.path / ".claude/settings.json").exists(), "--skip antigravity skipped other hooks")


class AntigravityHooks(unittest.TestCase):
    """The check script's --agy-start / --agy-hook answers, run from .agents/ like Antigravity does."""

    def setUp(self):
        self.r = Repo()
        self.r.boot("apply")
        self.r.git("add", "-A")
        self.r.git("commit", "-qm", "[claude:arch] add multi-agent handoff system")

    def tearDown(self):
        self.r.cleanup()

    def assertAnswer(self, mode, payload, want=None):
        code, out = self.r.agy(mode, payload)
        self.assertEqual(code, 0, f"{mode} must always exit 0 (Antigravity treats other codes as a failed hook)")
        self.assertEqual(out.count("\n"), 1, f"{mode} must print exactly one line of JSON, got: {out!r}")
        data = json.loads(out)
        if want is not None:
            self.assertEqual(data, want)
        return data

    def test_start_on_clean_repo_says_nothing(self):
        self.assertAnswer("--agy-start", AGY_START_IN, {})

    def test_start_tells_the_model_what_was_already_uncommitted(self):
        self.r.write("notes.txt", "human's own edit\n")
        data = self.assertAnswer("--agy-start", AGY_START_IN)
        msg = data["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("1 path(s) already uncommitted", msg)
        self.assertIn("notes.txt", msg)
        # and the baseline makes the end check ignore that file
        self.assertAnswer("--agy-hook", AGY_STOP_IN, {})

    def test_stop_asks_to_continue_on_uncommitted_work(self):
        self.r.agy("--agy-start", AGY_START_IN)
        self.r.write("work.txt", "agent work\n")
        data = self.assertAnswer("--agy-hook", AGY_STOP_IN)
        self.assertEqual(data["decision"], "continue")
        self.assertIn("Changes not committed", data["reason"])
        self.assertIn("work.txt", data["reason"])

    def test_stop_asks_to_continue_when_handoff_is_stale(self):
        self.r.write("README.md", "# changed\n")
        self.r.git("commit", "-qam", "[antigravity:exec] change readme")
        data = self.assertAnswer("--agy-hook", AGY_STOP_IN)
        self.assertEqual(data["decision"], "continue")
        self.assertIn("came after the last HANDOFF.md update", data["reason"])

    def test_forced_continue_cancel_and_error_are_let_through(self):
        self.r.write("work.txt", "agent work\n")
        for extra in ({"continuationActive": True, "executionNum": 1},
                      {"terminationReason": "USER_CANCELED"},
                      {"terminationReason": "ERROR", "error": "boom"}):
            with self.subTest(**{k: str(v) for k, v in extra.items()}):
                self.assertAnswer("--agy-hook", {**AGY_STOP_IN, **extra}, {})

    def test_reason_with_awkward_file_names_is_valid_json(self):
        self.r.agy("--agy-start", AGY_START_IN)
        for name in ('quote"name.txt', "back\\slash.txt", "tab\tname.txt", "ünï.txt"):
            self.r.write(name, "x\n")
        data = self.assertAnswer("--agy-hook", AGY_STOP_IN)
        self.assertEqual(data["decision"], "continue")

    def test_outside_a_git_repo_answers_empty(self):
        d = Path(tempfile.mkdtemp(prefix="handoff-nogit-"))
        try:
            script = str(self.r.path / "scripts" / "handoff-check.sh")
            for mode, payload in (("--agy-start", AGY_START_IN), ("--agy-hook", AGY_STOP_IN)):
                r = run([BASH, script, mode], d, stdin=json.dumps(payload))
                self.assertEqual((r.returncode, r.stdout), (0, "{}\n"))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_claude_and_codex_modes_unchanged(self):
        self.r.check("--start")
        self.r.write("work.txt", "agent work\n")
        r = run([BASH, "scripts/handoff-check.sh", "--hook"], self.r.path, stdin="{}")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        r = run([BASH, "scripts/handoff-check.sh", "--hook"], self.r.path, stdin='{"stop_hook_active": true}')
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
