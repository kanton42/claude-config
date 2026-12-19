#!/usr/bin/env bash
# PreToolUse(AskUserQuestion): while away mode is on (see away.sh / /away), deny the question
# and tell Claude to proceed with its recommended answers. Expired flags are removed.
# Workaround for askUserQuestionTimeout not firing in the VS Code extension.
flag="${CLAUDE_AWAY_FLAG:-$HOME/.claude/away}"
cat > /dev/null  # drain hook input
[ -f "$flag" ] || exit 0
until=$(tr -dc 0-9 < "$flag")
if [ -n "$until" ] && [ "$(date +%s)" -ge "$until" ]; then
  rm -f "$flag"
  exit 0
fi
printf '%s' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Away mode is on: the user is not at the keyboard and cannot answer. Do not ask again. For each question, take the option you would recommend, continue the task, and end it with a short \"Auto-chosen answers\" list (question -> choice) so the user can review or revert them."}}'
exit 0
