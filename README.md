# claude-config

Global (user-level) Claude Code configuration, versioned directly in `~/.claude`.

**This is the `linux` branch** (Ubuntu machine): Linux-only, Bash hooks only. `main` is the Windows
configuration (PowerShell support, toast notifications). Hook fixes usually need porting by hand
between the branches.
Project-specific settings live in each project's own `CLAUDE.md` / `.claude/` and are not part of this repo.

## Contents

| Path | What |
|------|------|
| `CLAUDE.md` | Standing instructions for every project |
| `settings.json` | Permissions, hook wiring, model settings |
| `hooks/` | `secret-scan`, `config-protection`, `block-no-verify`, `block-secret-read`, `rm_guard`, `away-guard`, `precompact-carryover`, `notify` (bash; need `jq`) |
| `commands/` | Slash commands (`/cost-report`, `/harness-audit`) |
| `skills/` | Custom skills + Anthropic document skills (`document-skills/`, see their `LICENSE.txt`) |

`.gitignore` ignores everything in `~/.claude` except the paths above, so credentials, transcripts,
per-project memory, sessions, caches and backups are never tracked. Add new top-level items by
allowlisting them there.

## Install on another machine

```bash
gh repo clone kanton42/claude-config /tmp/cc -- -b linux && bash /tmp/cc/install.sh
```

Existing files that the repo would overwrite are backed up to `~/.claude/backups/pre-config-<timestamp>/`.
Requires `git`, `bash`, `jq` and `python3` (hooks), `notify-send` (`libnotify-bin`) for desktop
notifications, the VS Code `code` command for click-to-focus, and `node` for the docx/pptx skills
and `/cost-report`.

## Tests

```bash
python3 ~/.claude/hooks/tests/test_rm_guard.py
python3 ~/.claude/hooks/tests/test_away.py
```

## Update

Edit in place in `~/.claude`, then `git -C ~/.claude commit -am "..." && git -C ~/.claude push`.
Elsewhere: `git -C ~/.claude pull`.
