# Changelog

Two versions matter here. The **skill release** (this file, git tags) is what you clone. The **process rules version** (`v3` today) is stamped into each repo's `AGENTS.md` and changes only when the rules themselves change.

## 0.2.0 (2026-12-28)

Process rules stay at v3. Re-run `/handoff-setup` in a repo to get the Antigravity files and the new check script.

- Antigravity support: `apply` writes `.agents/hooks.json` (named hook `handoff-check`, merged with your other named hooks, `--skip antigravity` to leave it out). `handoff-check.sh` gains `--agy-start` and `--agy-hook`, which answer in the JSON Antigravity reads: the start hook tells the model what was already uncommitted, and the Stop hook asks it to continue once when work or the log was left behind (it checks `continuationActive`, since Antigravity has no limit of its own on continues). Tested end to end with Antigravity CLI 1.6.4.
- `apply` also writes `.agents/rules/antigravity.md`, an always-on rule that gives Antigravity its agent name (`antigravity`) for commit tags, claims and `HANDOFF.md` entries. An edited copy is kept. The process block is unchanged.
- `handoff-check.sh` changed: unedited copies from earlier releases upgrade in place on the next `apply`.
- Tests: `tests/test_bootstrap.py` covers upgrades from process rules v1 and v2 and check script v1, hand-edited files kept as CONFLICT, merges into existing `AGENTS.md`, `CLAUDE.md`, `TASKS.md`, `HANDOFF.md` and hook files, the old `startup` matcher upgrade, and a repo with no commits. CI runs it on Linux and macOS.
- CI fails when the process block or `handoff-check.sh` changes without recording the old version's sha256. The old copies live in `tests/fixtures/`.

## 0.1.2 (2026-12-28)

- Self-update now tracks the `stable` branch, which moves only to tagged releases, instead of `main`. Clones on `main` switch to `stable` once on their next run. The README clone command uses `-b stable`.
- `.gitignore` trimmed to what this repo needs.

## 0.1.1 (2026-12-21)

- Process rules v3: an agent that finds a previous session's unsaved work rebuilds the entry from the diff, marks it `reconstructed` and lists what it could not tell.
- Repos on unedited process rules v2 upgrade in place to v3 instead of reporting a conflict.
- The skill tries `git pull --ff-only` on itself before each run. Repos change only when you approve a `plan`.
- Docs: example `HANDOFF.md` excerpt (`examples/HANDOFF.example.md`), social preview, Codex hooks note, this changelog.

## 0.1.0 (2026-12-21, first release)

- Installer with `scan`, `plan` (dry run) and `apply`. It only touches text between its own markers and never overwrites a file it did not create.
- Process rules v2: shared `AGENTS.md`, `TASKS.md` claims, append-only `HANDOFF.md`, commit tags `[<agent>:<role>]`. Unedited v1 installs upgrade in place.
- `scripts/handoff-check.sh`: session-start baseline, end-of-turn check, Stop hook for Claude Code and Codex. Agent names with digits, hyphens, underscores or capitals (`qwen3`, `qwen-coder`) are recognised.
- Guide for local models and agents without hooks: `docs/local-agents.md`.
- Smoke test and CI on Linux and macOS.
