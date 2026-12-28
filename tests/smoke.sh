#!/usr/bin/env bash
# Smoke test: install into a throwaway repo, then prove the gate catches the failures it claims to.
# Usage: tests/smoke.sh   (needs git, bash, python3)
set -euo pipefail
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
BOOT="$SKILL/scripts/bootstrap.py"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass() { echo "ok   - $1"; }
fail() { echo "FAIL - $1"; exit 1; }
expect() { # expect <exit code> <label> <cmd...>
  local want="$1" label="$2"; shift 2
  set +e; "$@" >/dev/null 2>&1 </dev/null; local got=$?; set -e
  [ "$got" -eq "$want" ] && pass "$label (exit $got)" || fail "$label: wanted exit $want, got $got"
}

cd "$T"; git init -q; git config user.email t@example.com; git config user.name t
echo "# demo" > README.md; git add README.md; git commit -qm init

python3 -I "$BOOT" apply --repo "$T" >/dev/null
for f in AGENTS.md CLAUDE.md TASKS.md HANDOFF.md scripts/handoff-check.sh .claude/settings.json .codex/hooks.json .agents/hooks.json .agents/rules/antigravity.md; do
  [ -e "$f" ] && pass "created $f" || fail "missing $f"
done

# a second run must change nothing
if python3 -I "$BOOT" plan --repo "$T" | grep -qE '^\[(CREATE|UPDATE)'; then fail "re-run is not idempotent"; else pass "re-run plans no changes"; fi

git add AGENTS.md CLAUDE.md TASKS.md HANDOFF.md scripts .claude .codex .agents
git commit -qm "[claude:arch] add multi-agent handoff system"
expect 0 "clean repo passes the check" bash scripts/handoff-check.sh

# failure 1: uncommitted work at session end
bash scripts/handoff-check.sh --start >/dev/null
echo "change" >> README.md
expect 1 "uncommitted change is caught" bash scripts/handoff-check.sh
set +e; echo '{}' | bash scripts/handoff-check.sh --hook >/dev/null 2>&1; got=$?; set -e
[ "$got" -eq 2 ] && pass "Stop hook blocks with exit 2" || fail "hook exit was $got, wanted 2"
set +e; echo '{"stop_hook_active": true}' | bash scripts/handoff-check.sh --hook >/dev/null 2>&1; got=$?; set -e
[ "$got" -eq 0 ] && pass "hook does not loop on a second stop" || fail "hook looped (exit $got)"
# Antigravity: answers in JSON on stdout and always exits 0
agy() { set +e; out=$(printf '%s' "$2" | bash scripts/handoff-check.sh "$1" 2>/dev/null); got=$?; set -e; }
agy --agy-hook '{"continuationActive":false,"terminationReason":"NO_TOOL_CALL"}'
[ "$got" -eq 0 ] && echo "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["decision"]=="continue" and "README.md" in d["reason"]' \
  && pass "Antigravity Stop hook asks to continue, in JSON" || fail "Antigravity Stop hook: exit $got, output $out"
agy --agy-hook '{"continuationActive":true,"terminationReason":"NO_TOOL_CALL"}'
[ "$got" -eq 0 ] && [ "$out" = "{}" ] && pass "Antigravity hook does not loop on a forced continue" || fail "Antigravity hook looped: $out"
agy --agy-hook '{"continuationActive":false,"terminationReason":"USER_CANCELED"}'
[ "$got" -eq 0 ] && [ "$out" = "{}" ] && pass "Antigravity hook lets a cancelled turn stop" || fail "Antigravity hook blocked a cancel: $out"

# failure 2: committed, but HANDOFF.md not updated
git add README.md; git commit -qm "[claude:exec] edit readme"
expect 1 "agent commit without a HANDOFF.md update is caught" bash scripts/handoff-check.sh
echo "- note" >> HANDOFF.md; git add HANDOFF.md; git commit -qm "update handoff"
expect 0 "passes once the log is updated" bash scripts/handoff-check.sh
agy --agy-hook '{"continuationActive":false,"terminationReason":"NO_TOOL_CALL"}'
[ "$got" -eq 0 ] && [ "$out" = "{}" ] && pass "Antigravity hook passes a clean repo" || fail "Antigravity hook on a clean repo: $out"

# agent names used by local models (digits, hyphens, underscores, capitals) are recognised
for name in qwen3 qwen-coder opencode_qwen Qwen3-Coder; do
  echo "$name" >> README.md; git add README.md; git commit -qm "[$name:exec] change"
  expect 1 "agent '$name' without a HANDOFF.md update is caught" bash scripts/handoff-check.sh
  echo "- $name" >> HANDOFF.md; git add HANDOFF.md; git commit -qm "update handoff"
done

# the shell wrapper from docs/local-agents.md reports what an agent left behind
agent-run() {
  local check; check="$(git rev-parse --show-toplevel)/scripts/handoff-check.sh" || return
  "$check" --start || return
  "$@"
  "$check"
}
expect 0 "agent-run passes when the agent leaves nothing behind" agent-run true
expect 1 "agent-run reports uncommitted work" agent-run sh -c 'echo stray >> README.md'
echo "all smoke checks passed"
