#!/usr/bin/env bash
# Handoff check — agents commit straight to main; this makes sure nothing an
# agent did is left only in its head or its working tree (AGENTS.md).
#
#   scripts/handoff-check.sh --start   # session start: record what is ALREADY
#                                      # uncommitted (the human's own edits), so
#                                      # the end check counts only this session's
#   scripts/handoff-check.sh           # session end: exit 0 ok, 1 problems
#   scripts/handoff-check.sh --hook    # Claude Code / Codex Stop hook: exit 2 makes the agent fix it
#   scripts/handoff-check.sh --agy-start  # Antigravity SessionStart hook: --start, answered in JSON
#   scripts/handoff-check.sh --agy-hook   # Antigravity Stop hook: answers in JSON, always exits 0
#
# The end check fails when:
#   - a file changed (tracked or untracked) that was not already changed, with
#     the same content, at --start
#   - the newest agent commit ("[agent:role] ...") came after the last
#     HANDOFF.md update
set -uo pipefail

mode=check
case "${1:-}" in
  --start) mode=start ;;
  --hook)  mode=hook ;;
  --agy-start) mode=agy-start ;;
  --agy-hook)  mode=agy-hook ;;
esac

# Antigravity reads a hook's stdout as JSON: every agy-* exit prints an answer.
ok() { case $mode in agy-*) echo '{}' ;; esac; exit 0; }
json_str() { # escape text for a JSON string (bash 3.2 safe)
  local s=$1
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '%s' "$s"
}

# A Stop hook that already blocked once must not block again, or the agent loops.
# Claude Code and Codex send "stop_hook_active"; Antigravity sends "continuationActive"
# and has no limit of its own on forced continues. Antigravity: never block a stop
# the user cancelled or an error ended.
retry=0
case $mode in
  hook) grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true' && retry=1 ;;
  agy-hook)
    input=$(cat)
    if printf '%s' "$input" | grep -q '"continuationActive"[[:space:]]*:[[:space:]]*true' ||
       printf '%s' "$input" | grep -Eq '"terminationReason"[[:space:]]*:[[:space:]]*"(USER_CANCELED|ERROR)"'; then
      ok
    fi ;;
  agy-start) cat >/dev/null ;;
esac

root=$(git rev-parse --show-toplevel 2>/dev/null) || ok
cd "$root" || ok
baseline="$(git rev-parse --git-dir)/handoff-baseline"

# One line per changed path: "<content hash or 'deleted'> <path>".
# A repo with no commits yet has no HEAD: compare against the index instead, so
# staged files still count.
snapshot() {
  { if git rev-parse -q --verify HEAD >/dev/null; then git diff --name-only HEAD
    else git diff --name-only --cached; git diff --name-only; fi
    git ls-files --others --exclude-standard; } |
    sort -u |
    while IFS= read -r p; do
      if [ -e "$p" ]; then echo "$(git hash-object -- "$p") $p"; else echo "deleted $p"; fi
    done
}

if [ $mode = start ] || [ $mode = agy-start ]; then
  snapshot > "$baseline"
  n=$(grep -c . "$baseline")
  msg="handoff-check: baseline recorded, $n path(s) already uncommitted."
  if [ "$n" -gt 0 ]; then
    msg="$msg
These are ignored at session end unless you change them. If one is a
previous agent's unsaved work, read its diff before you start:
$(sed 's/^[^ ]* /  /' "$baseline" | head -20)"
  fi
  if [ $mode = start ]; then
    echo "$msg"
  elif [ "$n" -gt 0 ]; then
    printf '{"injectSteps":[{"systemMessage":{"systemMessage":"%s"}}]}\n' "$(json_str "$msg")"
  else
    echo '{}'
  fi
  exit 0
fi

problems=()

new=""
while IFS= read -r line; do
  [ -n "$line" ] || continue
  if [ -f "$baseline" ] && grep -Fxq -- "$line" "$baseline"; then continue; fi
  new="$new
  ${line#* }"
done < <(snapshot)
if [ -n "$new" ]; then
  hint="Commit them (stage by path; a 'wip:' commit is fine):"
  [ -f "$baseline" ] || hint="No baseline: run 'scripts/handoff-check.sh --start' at session start. Then commit your own changes:"
  problems+=("Changes not committed. $hint$new")
fi

last_agent=$(git log -1 --format=%H --extended-regexp --regexp-ignore-case --grep='^\[[a-z0-9_.-]+:(arch|exec|review)\]' 2>/dev/null)
last_handoff=$(git log -1 --format=%H -- HANDOFF.md 2>/dev/null)
if [ -n "$last_agent" ] && [ "$last_agent" != "$last_handoff" ]; then
  if [ -z "$last_handoff" ] || git merge-base --is-ancestor "$last_handoff" "$last_agent"; then
    problems+=("Agent commit $(git log -1 --format='%h %s' "$last_agent") came after the last HANDOFF.md update. Update the entry (Done, Decisions, Next) and commit it.")
  fi
fi

[ ${#problems[@]} -eq 0 ] && ok

report=$(
  echo "Handoff check failed — the next agent would lose context:"
  for p in "${problems[@]}"; do echo "- $p"; done
  echo "See AGENTS.md, 'Session end'."
)

if [ $mode = agy-hook ]; then
  printf '{"decision":"continue","reason":"%s"}\n' "$(json_str "$report")"
  exit 0
fi
echo "$report" >&2

if [ $mode = hook ]; then
  [ $retry -eq 1 ] && exit 0
  exit 2
fi
exit 1
