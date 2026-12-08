#!/usr/bin/env bash
# Away mode toggle, used by /away. While on, away-guard.sh blocks AskUserQuestion so Claude
# proceeds with its recommended answers. The flag file holds the expiry (epoch seconds), so a
# forgotten "on" switches itself off.
# Usage: away.sh [on [hours] | <hours> | off | status]   (default: on for 12 h)
flag="${CLAUDE_AWAY_FLAG:-$HOME/.claude/away}"
cmd="${1:-on}"
hours="${2:-12}"
if [[ "$cmd" =~ ^[0-9]+$ ]]; then hours="$cmd"; cmd=on; fi

fmt() { date -d "@$1" '+%a %H:%M' 2>/dev/null || echo "epoch $1"; }

case "$cmd" in
  on)
    if ! [[ "$hours" =~ ^[0-9]+$ ]] || [ "$hours" -lt 1 ]; then
      echo "Hours must be a whole number >= 1, got '$hours'."; exit 1
    fi
    until=$(( $(date +%s) + hours * 3600 ))
    printf '%s\n' "$until" > "$flag"
    echo "Away mode ON until $(fmt "$until") (${hours} h). Questions are answered with the recommended option."
    ;;
  off)
    rm -f "$flag"
    echo "Away mode OFF. Questions are asked normally."
    ;;
  status)
    until=$( [ -f "$flag" ] && tr -dc 0-9 < "$flag" )
    if [ -f "$flag" ] && { [ -z "$until" ] || [ "$(date +%s)" -lt "$until" ]; }; then
      echo "Away mode ON${until:+ until $(fmt "$until")}."
    else
      echo "Away mode OFF."
    fi
    ;;
  *)
    echo "Usage: /away [on [hours] | <hours> | off | status]"; exit 1
    ;;
esac
