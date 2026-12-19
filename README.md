# claude-config

Global (user-level) Claude Code configuration, versioned directly in `~/.claude`.

**This is the `linux` branch** (Ubuntu machine). `main` is the Windows configuration. Hooks and tests
are kept cross-platform, so fixes to them can be cherry-picked between the branches; `CLAUDE.md`
(Environment section) and this README are the intended differences.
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
# Windows config instead: bash /tmp/cc/install.sh "" main   (or CLAUDE_CONFIG_BRANCH=main)
```

Existing files that the repo would overwrite are backed up to `~/.claude/backups/pre-config-<timestamp>/`.
Requires `git`, `bash`, `jq` and `python3` (hooks); on Linux `notify-send` (`libnotify-bin`) for desktop
notifications, and the VS Code `code` command for click-to-focus.

## Tests

```bash
python3 ~/.claude/hooks/tests/test_rm_guard.py   # Windows-only cases are skipped off Windows
python3 ~/.claude/hooks/tests/test_away.py
```

## Update

Edit in place in `~/.claude`, then `git -C ~/.claude commit -am "..." && git -C ~/.claude push`.
Elsewhere: `git -C ~/.claude pull`. To carry a hook fix to the other machine's branch:
`git -C ~/.claude fetch && git -C ~/.claude cherry-pick <sha>` on that branch.
