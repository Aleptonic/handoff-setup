---
name: handoff-setup
description: Set up, or refresh, the multi-agent handoff system in any git repo: AGENTS.md (shared rules for Claude, Codex, ChatGPT and humans), CLAUDE.md, TASKS.md, HANDOFF.md, scripts/handoff-check.sh and the session hooks. Use this whenever the user says handoff, handoff doc, shared context, "set up the agent rules", "bootstrap this repo for multiple agents", "carry the handoff setup to this project", asks how agents should hand work to each other, or starts a new project and wants the same working rules as their other repos. Also use it to re-run and update an existing setup. The first run writes everything needed; re-running only keeps it current and is never required.
---

# handoff-setup

Gives a repo one shared set of working rules and a written trail, so any agent
(Claude, Codex, ChatGPT, the human) can pick up where the last one stopped.
The files are plain Markdown, so they work for agents that cannot run this
skill. The skill only saves the human from rebuilding them by hand.

## What gets created

| File | Purpose |
|---|---|
| `AGENTS.md` | Tool-neutral rules. A project block (what the repo is, commands, decisions), a process block (handoff rules, versioned) and a local block (the repo's own process rules, never touched by the skill) |
| `CLAUDE.md` | Imports `AGENTS.md`, plus Claude-only notes |
| `.agents/rules/antigravity.md` | Names the agent for Antigravity (`trigger: always_on`); Antigravity reads `AGENTS.md` itself |
| `TASKS.md` | Task queue and a "Now" line |
| `HANDOFF.md` | Append-only log, newest first. The first entry is written by this skill, with the real date and time, so the trail starts with where the system came from |
| `scripts/handoff-check.sh` | Fails the session if work or reasoning was left uncommitted |
| `.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json` | Run the check at session start and after each turn, for Claude Code, Codex and Antigravity (merged, never replaced) |

`scripts/bootstrap.py` does the file work, so every run behaves the same.
Judgment (what the project is, which decisions are on record) is yours and the human's.

**Cost, so the human can decide.** The process block is about 5 KB (roughly 1,250 tokens) and every
agent loads it every session. The Stop hook makes the agent commit and update
`HANDOFF.md` after any turn that changed files, which adds tool calls and tokens.
That is the point (nothing is lost when a session dies), but it is strict. A human
who does not want it per turn can pass `--skip claude-hooks,codex,antigravity` and run
`scripts/handoff-check.sh` by hand at session end.

**Hooks.** Claude Code re-records the baseline on `startup`, `resume` and `clear`,
never on compaction (that would hide the session's own uncommitted work). Codex
runs `.codex/hooks.json` once the human trusts each hook; its matcher stays
`startup`, because changing a hook makes Codex ask for trust again. Antigravity runs
`.agents/hooks.json` (one named hook, `handoff-check`) with no trust prompt, so point the human at
that file in the plan. Its hooks answer in JSON (`--agy-start`, `--agy-hook`); exit codes do not
block a stop there. It fires the start hook only for a new conversation, not on resume.

## Workflow

Run the script as `python3 ~/.claude/skills/handoff-setup/scripts/bootstrap.py <cmd> --repo <path>`.

0. **Update the skill (quiet, optional).** If the skill folder is a git clone, update it from
   the `stable` branch, which only ever points at tagged releases (pushes to `main` do not reach you):
   `git -C ~/.claude/skills/handoff-setup fetch -q origin stable`, then, if the clone is still on
   `main`, `git -C ~/.claude/skills/handoff-setup checkout -q stable` (one-time switch), then
   `git -C ~/.claude/skills/handoff-setup pull -q --ff-only origin stable`. If any step fails
   (offline, not a clone, local edits, no `stable` branch yet), say so in one line and carry on with
   the installed version. Updating the skill does not touch any repo: the repo's rules change only
   through `plan` and `apply` below.
1. **Scan.** Run `scan`. If it says `NOT_A_GIT_REPO`, offer `git init` and stop until the human agrees.
   Read `handoff_state`:
   - `none`: first run.
   - `partial`: some files exist (the human's own `AGENTS.md`, a `settings.json`). They get merged, never replaced.
   - `set_up`: a re-run. Treat it as a refresh (see below).
2. **Draft the project block.** The system must work on the first run, so a thin
   project block is fine; a missing one is not a blocker.
   - **Repo has content** (`fresh` is false): read the README, manifests and top-level
     folders from the scan and draft `what`, `layout`, `commands`, `decisions`.
     Only write facts you saw in the repo. Anything you cannot verify stays out.
   - **Fresh repo** (`fresh` is true, almost nothing to read): ask the human two or three
     multiple-choice questions (what the project is for, the stack, how it will be run),
     or skip the project file. With no `--project`, the script writes clearly marked
     `TODO(handoff-setup)` sections and adds task T01 to fill them later. That is
     fine and expected.
   - Save the draft to a scratch JSON file: `what`, `layout` (list of `{path, desc}`),
     `decisions` (each with evidence), `commands` (text), `style` (list).
   - Show the draft to the human and fix what they correct.
3. **Plan (dry run).** Run `plan` with `--project <file>` if you have one. It prints each file as
   CREATE / UPDATE / NOOP / CONFLICT with a diff, and writes nothing. Summarise it for the human
   in plain words and ask for approval before applying. Never skip this, because the human's
   existing files are the thing most at risk.
4. **Apply.** Run `apply` with the same options. Pass `--skip codex`, `--skip claude-hooks` or
   `--skip antigravity` if the human does not use that tool.
5. **Commit, only if asked.** Stage by path (`AGENTS.md CLAUDE.md TASKS.md HANDOFF.md scripts/handoff-check.sh .claude .codex .agents`),
   commit as `[claude:arch] add multi-agent handoff system`, then run `scripts/handoff-check.sh`
   and confirm it exits 0. Do not push unless the human asks.
6. **Tell the human** how the other agents use it: Codex reads `AGENTS.md` and runs the check
   through `.codex/hooks.json` after the human trusts the hooks once (or by hand with `--skip codex`);
   Antigravity reads `AGENTS.md` and runs `.agents/hooks.json` without asking;
   ChatGPT on the web gets `TASKS.md`, `HANDOFF.md` and one spec pasted in, and the human commits what it returns.

## Re-running (refresh)

The system never depends on a re-run. Re-run when the repo has grown and the project block is
stale or still has TODOs, or when the skill's process rules have a newer version. The script
only touches text between its own markers, so the human's own sections survive.

- Re-scan, redraft the project block from the repo as it is now, then `plan` and show the diff.
- If the repo's process block is an older, unedited version, the plan shows it as an UPDATE. Explain what changed.
- If the process block was edited by hand, the plan keeps it and says so (CONFLICT, or "NOT CHANGED"
  inside an UPDATE). Offer to move the human's additions into the `handoff:local` section
  (add that section if the file predates it), then re-run so the upgrade can apply. Never paste
  the new block over their edits.
- `scripts/handoff-check.sh` and the hook matchers are upgraded the same way: only when the repo's
  copy is exactly what an older skill version wrote.
- A HANDOFF entry is added only when something actually changed, so an unchanged re-run is silent.
- When a re-run fills in the TODO sections, tell the human that task T01 can now be closed.
  Only the human marks a task `done`, and the script never edits `TASKS.md` after creating it.
- If `scripts/handoff-check.sh` was edited by hand, the script reports CONFLICT and
  keeps the repo's version. Offer to show the diff; do not overwrite.

## Things to get right

- **Never invent project facts.** A wrong "decision on record" is worse than a TODO, because
  later agents will trust it.
- **Existing `AGENTS.md` without markers:** the process block is appended and the human's text
  is left alone. The project block is not added, because their own sections already cover it.
  If the file already holds handoff rules written by hand (it mentions `handoff-check.sh`),
  nothing is appended, so the rules are not duplicated.
- **Editing this skill's templates:** when you change the process block, bump `VERSION` and add the
  old block's sha256 to `STOCK_PROCESS` in `bootstrap.py`. When you change `handoff-check.sh`, add the
  old file's sha256 to `STOCK_CHECK`. Otherwise repos on the old version report CONFLICT instead of upgrading.
  The same goes for `assets/antigravity.rule.md` and `STOCK_AGY_RULE`.
  Keep the old and new copies in `tests/fixtures/` (`process/v<N>.md`, `check/<label>.sh`, `check/current.sh`,
  `agy-rule/<label>.md`, `agy-rule/current.md`);
  `tests/test_bootstrap.py` fails until the fixtures and hashes agree.
- **Installed copies:** Codex reads `~/.agents/skills` and Antigravity reads `~/.gemini/config/skills`.
  Keep those entries symlinks to `~/.claude/skills/handoff-setup`, never copies, so they cannot drift.
- **Nested `.claude` folders** (for example inside an app subfolder) are not touched. The hooks
  use `git rev-parse --show-toplevel`, so a root-level hook works from any subfolder.
- **Entries are history.** Never edit older HANDOFF entries; the script prepends.
- **Dates:** the script stamps local date, time and timezone, so do not hand-write them.
