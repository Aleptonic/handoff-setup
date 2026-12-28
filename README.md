# handoff-setup

**An enforced handoff between coding agents.** Plain files, one bash script, one Python installer. No orchestrator, no daemon, no vendor lock-in.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![Handoff flow between Claude Code, Codex, local models and a git repo](docs/handoff-flow.png)

## Why

Switching between coding agents (Claude Code, Codex, a local model, ChatGPT) on one repo usually means re-explaining the state of the work. A copied chat does not carry the decisions, and a session that dies at a usage limit takes its reasoning with it.

`handoff-setup` keeps that state in the repo instead. Every agent reads the same rules, claims a task, and leaves a written trail. A check script makes sure the trail exists before a session ends.

## What it sets up

| File | Purpose |
|---|---|
| `AGENTS.md` | Tool-neutral rules: a project block, a versioned process block, and a local block for your own rules |
| `CLAUDE.md` | Imports `AGENTS.md`, plus Claude-only notes |
| `.agents/rules/antigravity.md` | Gives Antigravity its agent name (`antigravity`); it reads `AGENTS.md` on its own |
| `TASKS.md` | Task queue with a claim per task, and a "Now" line |
| `HANDOFF.md` | Append-only log, newest first: done, commit, verified, decisions, files, next, blockers |
| `scripts/handoff-check.sh` | Fails a session that leaves work or reasoning uncommitted |
| `.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json` | Hooks that run the check at session start and after each turn (Claude Code, Codex, Antigravity) |

## How it works

1. **Start.** The agent runs `scripts/handoff-check.sh --start`. This records what is already uncommitted, so your own edits are not counted against the agent. Files already uncommitted are listed so the next agent can read them first: they may be the previous agent's unsaved work.
2. **Work.** The agent claims one task in `TASKS.md`, works only in the files the spec allows, writes reasoning into `HANDOFF.md` as it goes, and checkpoints with commits (`wip:` is fine).
3. **End.** The agent adds a `HANDOFF.md` entry (done, decisions, next) and commits.
4. **Gate.** `handoff-check.sh` fails if files changed and were not committed, or if an agent commit came after the last `HANDOFF.md` update. As a Claude Code Stop hook it blocks the turn once and tells the agent what to fix. A second stop is let through, so a stuck agent cannot loop.

Commits are tagged `[<agent>:<role>] <what>`, for example `[codex:exec] port tree engine`. Roles are `arch` (write the spec), `exec` (implement) and `review` (check a diff). An agent never reviews its own exec work, and only the human marks a task `done`.

## Quick start

Requires `git`, `bash` and `python3`.

```bash
# 1. Install the skill (Claude Code reads ~/.claude/skills; Codex reads ~/.agents/skills;
#    Antigravity reads ~/.gemini/config/skills)
git clone -b stable https://github.com/Aleptonic/handoff-setup ~/.claude/skills/handoff-setup
ln -s ~/.claude/skills/handoff-setup ~/.agents/skills/handoff-setup   # symlink, do not copy
ln -s ~/.claude/skills/handoff-setup ~/.gemini/config/skills/handoff-setup   # only if you use Antigravity

# 2. In any git repo, preview what would change (writes nothing)
S=~/.claude/skills/handoff-setup/scripts/bootstrap.py
python3 $S plan --repo .

# 3. Apply it, then commit by path
python3 $S apply --repo .
git add AGENTS.md CLAUDE.md TASKS.md HANDOFF.md scripts/handoff-check.sh .claude .codex .agents
git commit -m "[claude:arch] add multi-agent handoff system"

# 4. Confirm the check passes
scripts/handoff-check.sh
```

With Claude Code installed you can also just ask: "set up the handoff in this repo". The skill drafts a project block from your README, shows you the plan, and applies it after you approve.

The installer is safe to re-run. It plans first, touches only text between its own markers, never overwrites a file it did not create, and upgrades its own older unedited files while reporting a conflict on anything you edited. Options: `--project FILE` (JSON with `what`, `layout`, `decisions`, `commands`, `style`), `--agent NAME`, `--skip codex,claude-hooks,antigravity`.

**Updating.** If you installed by `git clone`, the skill pulls its latest release from the `stable` branch each time it runs (`stable` moves only to tagged releases, so unreleased work on `main` never reaches you). Your repos change only when you approve a `plan`, so run `/handoff-setup` in a repo to bring its rules up to date. See the [changelog](CHANGELOG.md).

## Usage by agent

| Agent | How it follows the protocol |
|---|---|
| **Claude Code** | Reads `CLAUDE.md`, which imports `AGENTS.md`. Hooks run the check automatically. |
| **Codex** | Reads `AGENTS.md` and runs `.codex/hooks.json`. Codex asks you to review and trust each hook once (`/hooks`); after that the check runs automatically. Until then, run it by hand. |
| **Antigravity** | Reads `AGENTS.md`, gets its agent name from `.agents/rules/antigravity.md`, and runs `.agents/hooks.json`. Antigravity runs workspace hooks without asking you first, so check the `plan` before you apply. It starts the check for each new conversation only, not when you resume one, so edits you make between sessions can count as the agent's. Tested with Antigravity CLI 1.6.4; the IDE is untested. |
| **Local models** | Any agent that reads `AGENTS.md`, runs shell commands and commits can follow the same files. See [docs/local-agents.md](docs/local-agents.md). |
| **ChatGPT (web)** | No repo access: paste `TASKS.md`, `HANDOFF.md` and the one spec, then commit what it returns. |

A `HANDOFF.md` entry looks like this:

```
- [YYYY-MM-DD HH:MM, <agent>:<role>, Txx] Done: <what>.
  Commit <hash>. Verified: <checks run + result, or "not run">.
  Decisions: <choices made and why>. Files: <paths touched>.
  Next: <single next step>. Blockers: <none / what>.
```

Three real entries, shortened and anonymised, are in [`examples/HANDOFF.example.md`](examples/HANDOFF.example.md).

## What it is not

- **Not an orchestrator or runtime.** It does not run agents, schedule work, sandbox them or connect them to other tools. It is the bookkeeping layer: tasks, claims and a written trail that any agent can pick up.
- **Not for parallel agents in one working tree.** Agents take turns, one at a time, in one checkout, committing straight to `main`. The uncommitted-changes baseline assumes this. For parallel agents, use separate git worktrees; combining that with this protocol is untested.
- **Not a transcript transfer.** Tools that copy a chat session between agents solve a different problem. This keeps a short, structured, committed record instead.

## Cost

The process block in `AGENTS.md` is about 5 KB, roughly 1,250 tokens (a 4-characters-per-token estimate), loaded by every agent every session. The Stop hook makes an agent commit and update `HANDOFF.md` after any turn that changed files, which adds tool calls. That is the point, but it is strict. To run the check by hand instead of per turn, install with `--skip claude-hooks,codex,antigravity` and run `scripts/handoff-check.sh` at session end.

## Known limits

- Developed and used on macOS. CI runs the smoke test on Linux and macOS. Windows is untested; use WSL or Git Bash.
- Direct commits to `main` suit a solo developer or a small trusted group, not a branch-and-PR team. To work on another branch, check it out and tell the agent to commit there. The files and hooks keep working on that branch, so you do not need to re-run the installer.
- Hook behavior depends on your Claude Code, Codex and Antigravity versions.
- Existing hand-written handoff rules in `AGENTS.md` are detected and not duplicated, conflicting rules need to be handled by you (the HUMAN).

## Tests

```bash
tests/smoke.sh
python3 tests/test_bootstrap.py
```

`tests/smoke.sh` installs into a throwaway repo, checks that a re-run changes nothing, then checks that the gate catches the two failures it claims to: uncommitted work at session end, and an agent commit with no `HANDOFF.md` update. It also checks agent names such as `qwen3` and `qwen-coder`, and the shell wrapper from the local-agents guide.

`tests/test_bootstrap.py` checks the upgrade and merge promises: unedited older rules and check scripts upgrade in place, hand edits are kept as CONFLICT, existing `AGENTS.md`, `CLAUDE.md`, `TASKS.md`, `HANDOFF.md` and hook files are merged, and a repo with no commits works. It also fails when the process block or `handoff-check.sh` changes without the old version's hash being recorded, so a release cannot strand repos on the old version.

## License

[MIT](LICENSE)
