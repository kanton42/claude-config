#!/usr/bin/env bash
# Notification hook: desktop notification (notify-send) when Claude Code needs
# permission or input. Clicking "Open" focuses the project's VS Code window.
# Never fails the hook.
command -v notify-send >/dev/null 2>&1 || exit 0
input="$(cat)"

type="" msg="" cwd=""
if command -v jq >/dev/null 2>&1; then
  { IFS= read -r type; IFS= read -r msg; IFS= read -r cwd; } < <(
    printf '%s' "$input" | jq -r '(.notification_type // ""), (.message // "" | gsub("\n"; " ")), (.cwd // "")' 2>/dev/null)
fi
case "$type" in
  permission_prompt)  title="Claude Code: permission needed" ;;
  idle_prompt)        title="Claude Code: waiting for your input" ;;
  elicitation_dialog) title="Claude Code: input requested" ;;
  "")                 title="Claude Code" ;;
  *)                  exit 0 ;;  # only notify when Claude actually waits for the user
esac
[ -n "$cwd" ] && title="$title - ${cwd##*/}"
msg="${msg:-Claude Code needs your attention}"

if [ -n "$cwd" ] && command -v code >/dev/null 2>&1; then
  # Wait for a click in a detached process so the hook returns at once;
  # give up after 10 min so no notify-send lingers.
  setsid -f bash -c '
    a=$(timeout 600 notify-send -a "Claude Code" -i code -A default=Open "$1" "$2" 2>/dev/null)
    [ "$a" = default ] && code "$3"' _ "$title" "$msg" "$cwd" >/dev/null 2>&1 </dev/null
else
  notify-send -a "Claude Code" -i code "$title" "$msg"
fi
exit 0
