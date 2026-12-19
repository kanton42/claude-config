#!/usr/bin/env bash
# Notification hook: desktop notification when Claude Code needs permission
# or input. Windows: toast via notify.ps1 (shown as VS Code). Linux: notify-send,
# same filtering and wording as notify.ps1; clicking "Open" focuses the VS Code
# window of the project. macOS: osascript fallback. Never fails the hook.
here="${0%/*}"
input="$(cat)"

if command -v powershell.exe >/dev/null 2>&1; then
  ps1="$here/notify.ps1"
  command -v cygpath >/dev/null 2>&1 && ps1="$(cygpath -w "$ps1")"
  printf '%s' "$input" | powershell.exe -NoProfile -NonInteractive \
    -ExecutionPolicy Bypass -File "$ps1" >/dev/null 2>&1
elif command -v notify-send >/dev/null 2>&1; then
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
elif command -v osascript >/dev/null 2>&1; then
  osascript -e 'display notification "Claude Code needs your attention" with title "Claude Code"'
fi
exit 0
