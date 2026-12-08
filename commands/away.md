---
description: Toggle away mode. While on, question dialogs are skipped and Claude proceeds with its recommended answers.
argument-hint: "[on [hours] | <hours> | off | status]"
allowed-tools: Bash(bash ~/.claude/hooks/away.sh*)
---

Run exactly this command and reply with its output only, as one line:

`bash ~/.claude/hooks/away.sh $ARGUMENTS`

Do nothing else in this turn.
