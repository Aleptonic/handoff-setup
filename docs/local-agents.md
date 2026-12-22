# Using handoff-setup with local models

The protocol is plain files in git, so it does not care where the model runs. Any agent that can read `AGENTS.md`, run shell commands and make commits can follow it, whether the model is hosted or runs on your machine under Ollama or LM Studio.

**Status.** The files, the check script and the installer are covered by `tests/smoke.sh`. A full agent session on a local model has not yet been verified end to end by the maintainer. Treat the local-model setup below as the intended design until a tested combination is listed here.

## What a local agent needs

1. It reads `AGENTS.md` (Codex does; OpenCode creates and reads one; Claude Code reads it through the `@AGENTS.md` import in `CLAUDE.md`).
2. It can run shell commands, to call `scripts/handoff-check.sh`.
3. It can edit files and make commits.
4. Its model can follow a rules block of about 1,250 tokens and use tools reliably. This is the part that varies most with small models.

## Launching an agent against a local model

These are the documented launch forms for three agents. Check each tool's own docs, since flags change.

```bash
# Codex CLI against Ollama or LM Studio
codex --oss -m <model>
# or let Ollama configure it
ollama launch codex --model <model>
```

Claude Code and OpenCode can also be pointed at a local Ollama model; NVIDIA's playbook walks through all three: <https://build.nvidia.com/playbooks/cli-coding-agent>.

## Name the agent

Commits are tagged `[<agent>:<role>]` and the check recognises the tag to decide whether `HANDOFF.md` is up to date. Use letters, digits, `-`, `_` or `.`, for example `qwen3` or `qwen-coder`. Add a row for it to the **Agents** list in `AGENTS.md`, and have the agent state `agent: <name>` at session start.

Older copies of `handoff-check.sh` only recognised letters, so a name like `qwen3` silently skipped the stale-log check. Re-run the installer (`plan`, then `apply`) in repos set up earlier to pick up the fix.

## If the tool has no hooks

Claude Code and Codex can run the check automatically. For anything else, run it yourself around the session. A shell function does it:

```bash
# in ~/.zshrc or ~/.bashrc
agent-run() {
  local check; check="$(git rev-parse --show-toplevel)/scripts/handoff-check.sh" || return
  "$check" --start || return
  "$@"
  "$check"
}

# usage
agent-run codex --oss -m qwen3-coder:30b
```

Without a hook this is a report after the session, not a gate. It tells you what the agent left uncommitted or unlogged; it cannot make the agent fix it mid-turn.

## Small-model considerations

These are risks to plan for, not measured results.

- **Context budget.** The process block takes about 1,250 tokens of every session. Local setups often run with 16k or 32k context windows, so keep the project block in `AGENTS.md` short and give each task a single small spec.
- **Tool use varies by model.** Some local models can analyse code but fail to create or edit files. Test one before trusting it with a task.
- **Rules can be skipped.** The check catches two things: uncommitted work and a stale log. Everything else in the protocol depends on the model following instructions, so review the diff, as the protocol already requires.

## Local agents handing off to each other

Roles belong to tasks, not models, so two local models can take turns: for example a small fast model on `exec` tasks and a larger one on `review`. They do not message each other. They hand off through `TASKS.md` and `HANDOFF.md`, one at a time, in one checkout, and a human marks tasks done. A cloud agent can join the same rotation without changes.

## Sources

- Codex local models: Ollama and LM Studio via `--oss` (<https://apidog.com/blog/codex-open-source-models-oss-mode/>)
- NVIDIA playbook: Claude Code, OpenCode and Codex CLI against a local Ollama model (<https://build.nvidia.com/playbooks/cli-coding-agent>)
- OpenCode and `AGENTS.md` (<https://leanpub.com/read/small-ai/using-opencode-as-a-local-first-agentic-coding-assistant>)
