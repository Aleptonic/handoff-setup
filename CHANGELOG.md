# Changelog

Two versions matter here. The **skill release** (this file, git tags) is what you clone. The **process rules version** (`v3` today) is stamped into each repo's `AGENTS.md` and changes only when the rules themselves change.

## 0.1.0 (first release)

- Installer with `scan`, `plan` (dry run) and `apply`. It only touches text between its own markers and never overwrites a file it did not create.
- Process rules v3: shared `AGENTS.md`, `TASKS.md` claims, append-only `HANDOFF.md`, commit tags `[<agent>:<role>]`. An agent that finds a previous session's unsaved work rebuilds the entry from the diff, marks it `reconstructed` and lists what it could not tell.
- `scripts/handoff-check.sh`: session-start baseline, end-of-turn check, Stop hook for Claude Code and Codex. Agent names with digits, hyphens, underscores or capitals (`qwen3`, `qwen-coder`) are recognised.
- The skill tries `git pull --ff-only` on itself before each run. Repos change only when you approve a `plan`.
- Older unedited installs (rules v1, v2) upgrade in place instead of reporting a conflict.
- Guide for local models and agents without hooks: `docs/local-agents.md`.
- Smoke test and CI on Linux and macOS.
