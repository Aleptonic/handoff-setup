# AGENTS.md — shared rules for every agent

Tool-neutral source of truth. Any agent (Claude Code, Codex, ChatGPT, a human)
reads this first. Tool-specific files (`CLAUDE.md`, etc.) only point here.

<!-- handoff:project:start -->
{{PROJECT_BLOCK}}
<!-- handoff:project:end -->

<!-- handoff:process v{{VERSION}} start -->
## Never

- Commit secrets: `.env*` files, keys, tokens, credentials files (a committed
  template or example file is fine).
- Push or deploy unless the human asks in this session.
- `git add -A`, `git add .` or `git commit -a`. Stage by path, so the human's own
  uncommitted edits never land in an agent commit.
- Change a database schema, deployed functions or secrets without a task that
  says so.
- Change architecture in this file without a task.
- Rewrite older `HANDOFF.md` entries. Append a correction instead.
- Mark a task `done`. Only the human does that, after review.

## Definition of done (exec)

1. Only the files the spec allows were changed.
2. Every check in the spec was run, and the handoff says which passed.
3. `TASKS.md` and `HANDOFF.md` are updated and committed on `main`.

---

## Multi-agent handoff (platform-agnostic)

**Roles belong to tasks, not to models.** Roles: `arch` (spec), `exec`
(implement), `review` (check a diff). Any agent can take any role.

**Agents:** `claude` (Claude Code / app), `codex` (Codex CLI / app),
`gpt` (ChatGPT web), `human` (the repo owner). Add rows as tools are added.
At session start, state `agent: <name>` and use it everywhere.

**Files:** `TASKS.md` (queue + "Now" dashboard), `HANDOFF.md` (append-only log,
newest on top, ~50 lines; archive to `docs/handoffs/YYYY-MM.md`),
`docs/plans/<task>.md` (one spec per task: goal, files allowed, interfaces,
expected behaviour, how to verify). No spec, no exec, unless the task is `tiny`.

**Branch:** everyone commits straight to `main`. No task branches.
**Commits:** `[<agent>:<role>] <what>`, e.g. `[codex:exec] port tree engine`.
Agents take turns, one at a time, in this one checkout.

### Session start

1. Run `scripts/handoff-check.sh --start`. It records what is already
   uncommitted, so the end check counts only your changes. If it lists files,
   read their diff first: they may be the last agent's unsaved work.
   The last session probably ended without a handoff. Rebuild its entry from
   the diff and mark it `reconstructed`. Say what the diff shows. List what it
   cannot tell you (the why, what was checked) under Next, and ask the human.
   Do not write guesses into the log as facts.
   Claude Code and Codex run this automatically (SessionStart hook; Codex
   asks the human to trust the hook once).
2. Read `TASKS.md` "Now", then the top entries of `HANDOFF.md`.
3. Resuming? Start from the last entry's "Next" line. Trust the files over chat memory.
4. New task? Claim exactly one: set its row to `in progress` with your agent
   name, and commit that claim on its own. A row that already has an agent is
   not yours. Ask the human.

### While working

- Work only in the spec's listed files.
- **Write reasoning down when you make it, not at the end.** Keep your entry at
  the top of `HANDOFF.md` and update its Decisions and Next lines as they change.
  You may edit your own entry until your session ends; older ones are fixed.
- **Checkpoint often.** Each time the work is resumable, commit it with the
  updated entry (`wip:` commits are fine). A session can end without warning
  (limits, crash). Uncommitted work and unwritten reasoning are lost.

### Session end (and before any long pause)

1. Run `git log --oneline -5` and copy a real hash. A commit cannot contain its
   own hash, so cite the commit before the one that carries the entry.
2. Update the `TASKS.md` row and "Now", and the `HANDOFF.md` entry:

```
- [YYYY-MM-DD HH:MM, <agent>:<role>, Txx] Done: <what>.
  Commit <hash>. Verified: <checks run + result, or "not run">.
  Decisions: <choices made and why>. Files: <paths touched>.
  Next: <single next step>. Blockers: <none / what>.
```

3. Commit your changes, entry included. Leave none of your work uncommitted.
4. Run `scripts/handoff-check.sh`; it must exit 0. It fails on changes made
   since `--start` that are not committed, or an agent commit after the last
   `HANDOFF.md` update. Claude Code and Codex run it after every turn (Stop
   hook in `.claude/settings.json` and `.codex/hooks.json`); every other agent
   runs it by hand.

### Review

- Review the commits (`git log -p <range>`), not the summary.
- An agent never reviews its own exec work. The human, a fresh session, or a
  different agent reviews it. Claude and Codex can review each other.
- The reviewer approves, or adds follow-up rows to `TASKS.md`. It does not
  silently fix the work.
- Tasks become `done` only after the human reviews; the reviewed commit range
  goes in `HANDOFF.md`.

### Tiny tasks

A `tiny` task may skip the spec file if it touches one file, touches no
state/auth/data/API, and has an exact check. It still needs a claim, a commit
and a handoff line.

### Web/chat agents

Agents that cannot read the repo: the human pastes `TASKS.md`, `HANDOFF.md` and
the one spec at the start, and commits the updated versions at the end.
<!-- handoff:process end -->

<!-- handoff:local:start -->
## Repo-specific process rules

Add this repo's own process rules here (extra done-criteria, extra handoff
lines). The handoff-setup skill never edits this section, so it survives a
refresh. Do not edit the process block above: a re-run keeps a hand-edited
block as it is and stops upgrading it.
<!-- handoff:local:end -->
