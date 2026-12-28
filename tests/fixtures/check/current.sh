#!/usr/bin/env bash
# Handoff check — agents commit straight to main; this makes sure nothing an
# agent did is left only in its head or its working tree (AGENTS.md).
#
#   scripts/handoff-check.sh --start   # session start: record what is ALREADY
#                                      # uncommitted (the human's own edits), so
#                                      # the end check counts only this session's
#   scripts/handoff-check.sh           # session end: exit 0 ok, 1 problems
#   scripts/handoff-check.sh --hook    # Claude Code Stop hook: exit 2 makes Claude fix it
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
esac

# A Stop hook that already blocked once must not block again, or Claude loops.
retry=0
if [ $mode = hook ] && grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then
  retry=1
fi

root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
cd "$root" || exit 0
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

if [ $mode = start ]; then
  snapshot > "$baseline"
  n=$(grep -c . "$baseline")
  echo "handoff-check: baseline recorded, $n path(s) already uncommitted."
  if [ "$n" -gt 0 ]; then
    echo "These are ignored at session end unless you change them. If one is a"
    echo "previous agent's unsaved work, read its diff before you start:"
    sed 's/^[^ ]* /  /' "$baseline" | head -20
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

[ ${#problems[@]} -eq 0 ] && exit 0

{
  echo "Handoff check failed — the next agent would lose context:"
  for p in "${problems[@]}"; do echo "- $p"; done
  echo "See AGENTS.md, 'Session end'."
} >&2

if [ $mode = hook ]; then
  [ $retry -eq 1 ] && exit 0
  exit 2
fi
exit 1
