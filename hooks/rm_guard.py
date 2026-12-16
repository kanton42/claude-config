#!/usr/bin/env python3
"""PreToolUse guard for delete commands in Bash/PowerShell.

Covers rm, rmdir, unlink (Bash) and Remove-Item with its aliases
rm, ri, rd, rmdir, del, erase (PowerShell).

The command is split at unquoted ; & && | || newlines, ( ) and block braces,
and each delete segment is judged on its own targets (tracking `cd` between
segments; a `( ... )` group restores the directory afterwards).

- Every target resolves strictly inside the project or a temp dir
  ($TMPDIR/$TEMP/$TMP, system temp, Claude scratchpad)          -> allow
- Any target outside, unresolvable variable (incl. loop variables),
  delete inside $(...)/backticks, target built from a substitution,
  piped/xargs/find-fed delete, no explicit target, or anything
  unparseable                                                    -> ask
- No delete command at all                                       -> no opinion

Parentheses and command substitutions elsewhere (method calls, foreach,
"$($x.Name)" in PowerShell strings) are fine.
"""

import json
import os
import re
import sys
import tempfile

IS_WIN = os.name == "nt"
GIT_BASH_DRIVE = re.compile(r"^/([a-zA-Z])(?=/|$)")
BASH_VAR = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
PS_ENV_VAR = re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
PS_PATH_FLAG = re.compile(r"^-(?:path|literalpath|pspath|lp):(.+)$", re.IGNORECASE)
REDIRECT = re.compile(r"^\d*(?:>>?|<|&>)")
CD_CMDS = {"cd", "chdir", "pushd", "set-location", "sl"}
WRAPPERS = {"sudo", "command", "env", "nohup", "time", "exec"}
# Bash keywords that may precede a command in the same segment.
KEYWORDS = {"do", "then", "else", "if", "elif", "while", "until", "!"}
DELETE_CMDS = {"rm", "rmdir", "unlink", "remove-item", "ri", "rd", "del", "erase"}
DELETE_WORD = re.compile(
    r"\b(?:" + "|".join(sorted(DELETE_CMDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
# Segments that have their own `ask` rules in settings.json; never emit
# `allow` for a command containing them, so those rules still apply.
SENSITIVE = re.compile(r"^git\s+reset\s+--hard\b", re.IGNORECASE)
TEMP_VARS = ("TMPDIR", "TEMP", "TMP")
# PowerShell parameters whose value is not a path (value is skipped).
PS_VALUE_PARAMS = {
    "erroraction", "ea", "warningaction", "wa", "informationaction", "infa",
    "errorvariable", "ev", "warningvariable", "wv", "informationvariable", "iv",
    "outvariable", "ov", "outbuffer", "ob", "pipelinevariable", "pv",
    "include", "exclude", "filter", "stream", "credential",
}  # fmt: skip
OPEN, CLOSE = "\0(", "\0)"  # scope markers emitted by split_segments
PAREN_ARG = "\0arg"  # token: this command's arguments continue inside ( )


class Ask(Exception):
    pass


def decide(decision, reason):
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": f"rm_guard: {reason}",
                }
            }
        )
    )
    sys.exit(0)


def to_native(path):
    """Map Git Bash /c/... -> C:/... and /tmp -> system temp on Windows."""
    if IS_WIN:
        if path == "/tmp" or path.startswith("/tmp/"):
            path = tempfile.gettempdir() + path[4:]
        path = GIT_BASH_DRIVE.sub(lambda m: m.group(1) + ":", path)
    return path


def resolve(path, base):
    path = to_native(os.path.expanduser(path))
    return os.path.normcase(os.path.realpath(os.path.join(base, path)))


PS_LOCAL_VAR = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
BASH_ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def lookup(name, assigned, use_env=True):
    """Variable assigned earlier in this command, else (optionally) env."""
    if name in assigned:
        if assigned[name] is None:
            raise Ask(f"variable ${name} has an unresolvable value")
        return assigned[name]
    val = os.environ.get(name) if use_env else None
    if not val and use_env and name.upper() in TEMP_VARS:
        val = tempfile.gettempdir()
    if not val:
        raise Ask(f"variable ${name} is not set")
    return val


def expand(token, shell, v):
    """Expand plain variables; anything else with `$` is unresolvable -> ask.

    `v` holds variables assigned earlier in the same command:
    v["env"] for Bash vars / PowerShell $env:, v["ps"] for PowerShell $vars.
    """
    if shell == "PowerShell":
        token = PS_ENV_VAR.sub(lambda m: lookup(m.group(1), v["env"]), token)
        token = PS_LOCAL_VAR.sub(lambda m: lookup(m.group(1), v["ps"], False), token)
    else:
        token = BASH_VAR.sub(lambda m: lookup(m.group(1) or m.group(2), v["env"]), token)
    if "$" in token:
        raise Ask(f"cannot resolve {token!r}")
    return token


def record_assignment(toks, shell, v):
    """Remember `S=...` / `export S=...` (Bash) or `$S = '...'` (PowerShell).

    Returns True if the segment was a pure assignment.
    """
    def value(raw):
        if "\0" in raw:
            return None  # value computed in ( ): unknown
        try:
            return expand(raw.strip("\"'"), shell, v)
        except Ask:
            return None  # known name, unknown value -> later use asks

    if shell == "PowerShell":
        if len(toks) >= 2 and toks[0].startswith("$") and toks[1] == "=":
            name = toks[0][1:]
            val = value(toks[2]) if len(toks) == 3 else None
            if name.lower().startswith("env:"):
                v["env"][name[4:]] = val
            else:
                v["ps"][name] = val
            return True
        return False
    body = toks[1:] if toks[0] == "export" else toks
    matches = [BASH_ASSIGN.match(t) for t in body]
    if not body or not all(matches):
        return False
    for m in matches:
        v["env"][m.group(1)] = value(m.group(2))
    return True


def is_absolute(path):
    path = to_native(os.path.expanduser(path))
    if IS_WIN:
        return bool(os.path.splitdrive(path)[0]) and os.path.isabs(path)
    return os.path.isabs(path)


HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def strip_heredocs(cmd):
    """Blank heredoc bodies (e.g. commit messages): they are data, not code.

    Approximation: an unquoted-delimiter body could still run $(...); that
    exotic case is accepted.
    """
    out, pending = [], []
    for line in cmd.split("\n"):
        if pending:
            delim, dash = pending[0]
            check = line.lstrip("\t") if dash else line
            if check.rstrip("\r") == delim:
                pending.pop(0)
            out.append("")
            continue
        pending.extend((m.group(3), bool(m.group(1))) for m in HEREDOC.finditer(line))
        out.append(line)
    return "\n".join(out)


def blank_quotes(cmd, quotes, shell):
    """Replace the contents of the given quote types with spaces."""
    out, q, i = [], None, 0
    bash = shell != "PowerShell"
    while i < len(cmd):
        ch = cmd[i]
        if bash and ch == "\\" and q != "'" and i + 1 < len(cmd):
            pair = cmd[i : i + 2]
            out.append("  " if q and q in quotes else pair)
            i += 2
            continue
        if q:
            if ch == q:
                q = None
                out.append(ch)
            else:
                out.append(" " if q in quotes else ch)
        else:
            if ch in "'\"":
                q = ch
            out.append(ch)
        i += 1
    return "".join(out)


def substitution_bodies(live, shell):
    """Contents of $( ... ) (balanced) and, in Bash, `...` regions."""
    bodies, i = [], live.find("$(")
    while i != -1:
        depth, j = 0, i + 1
        while j < len(live):
            if live[j] == "(":
                depth += 1
            elif live[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        bodies.append(live[i + 2 : j])
        i = live.find("$(", i + 2)
    if shell != "PowerShell":
        bodies += live.split("`")[1::2]
    return bodies


def split_segments(cmd, shell):
    """Split at unquoted ; & | newlines, ( ) and block braces.

    Keeps 2>&1 / &> intact. Emits OPEN/CLOSE markers for ( ) so the caller
    can restore the directory after a subshell. Bash braces only split when
    they are command-grouping tokens (`{ ` / ` }`), not ${VAR} or a{b,c}.
    """
    segs, cur, quote = [], [], None
    ps = shell == "PowerShell"

    def flush(marker=None):
        segs.append("".join(cur))
        cur.clear()
        if marker:
            segs.append(marker)

    for i, ch in enumerate(cmd):
        prev = cmd[i - 1] if i else ""
        nxt = cmd[i + 1] if i + 1 < len(cmd) else ""
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            cur.append(ch)
            continue
        if ch == "&" and (prev in "<>" or nxt == ">"):
            cur.append(ch)
            continue
        if ch in ";&|\n":
            flush()
        elif ch == "(":
            if "".join(cur).strip():
                cur.append(" " + PAREN_ARG)  # args continue inside ( )
            flush(OPEN)
        elif ch == ")":
            flush(CLOSE)
        elif ch == "{" and prev != "$" and (ps or nxt in " \t\n"):
            flush()
        elif ch == "}" and (ps or prev in " \t\n;"):
            flush()
        else:
            cur.append(ch)
    if quote:
        raise Ask("unbalanced quotes")
    flush()
    return [s.strip() for s in segs if s.strip()]


def split_words(seg):
    """Split at unquoted whitespace and drop the quotes, so partly quoted words
    like "$S"/x.png stay one word. Backslashes stay literal (Windows paths),
    as with shlex posix=False, which split "$S"/x.png into two words.
    """
    out, cur, quote, quoted = [], [], None, False
    for ch in seg:
        if quote:
            if ch == quote:
                quote = None
            else:
                cur.append(ch)
        elif ch in "'\"":
            quote, quoted = ch, True
        elif ch.isspace():
            if cur or quoted:
                out.append("".join(cur))
            cur, quoted = [], False
        else:
            cur.append(ch)
    if quote:
        raise Ask("unparseable command")
    if cur or quoted:
        out.append("".join(cur))
    return out


def tokenize(seg):
    toks = split_words(seg)
    out, skip = [], False
    for t in toks:
        if skip:
            skip = False
            continue
        if REDIRECT.match(t):
            # bare `>` / `2>` takes the next token as its target
            skip = re.fullmatch(r"\d*(?:>>?|<|&>)", t) is not None
            continue
        out.append(t)
    return out


def rm_targets(toks, shell):
    """Return delete-target list, or None if the segment isn't a delete."""
    while toks and toks[0].lower() in WRAPPERS:
        toks = toks[1:]
    if not toks:
        return None
    lowered = [t.lower() for t in toks]
    # /usr/bin/rm, rm.exe, \rm (alias bypass) -> rm
    lowered[0] = re.sub(r"\.exe$", "", re.split(r"[\\/]", lowered[0])[-1])
    if lowered[0] not in DELETE_CMDS:
        if lowered[0] in {"xargs", "find"} and DELETE_CMDS.intersection(lowered):
            raise Ask(f"delete fed by {lowered[0]}")
        return None
    targets, opts_done, skip = [], False, False
    for t in toks[1:]:
        if skip:
            skip = False
            continue
        if not opts_done and t == "--":
            opts_done = True
            continue
        if not opts_done and t.startswith("-"):
            m = PS_PATH_FLAG.match(t)
            if m:
                targets.append(m.group(1))
            elif shell == "PowerShell" and t[1:].lower() in PS_VALUE_PARAMS:
                skip = True  # e.g. -ErrorAction SilentlyContinue
            continue
        targets.append(t)
    if shell == "PowerShell":
        # Remove-Item -Path a,b  /  "a","b"
        targets = [p.strip("\"' ") for t in targets for p in t.split(",")]
        targets = [t for t in targets if t]
    if not targets:
        raise Ask(f"{toks[0]} without explicit target (piped input?)")
    return targets


def safe_roots(project):
    roots = {project}
    for name in TEMP_VARS:
        if os.environ.get(name):
            roots.add(resolve(os.environ[name], project))
    roots.add(resolve(tempfile.gettempdir(), project))
    return roots


def main():
    data = json.load(sys.stdin)
    shell = data.get("tool_name", "Bash")
    cmd = strip_heredocs(data.get("tool_input", {}).get("command", ""))
    # `live`: single-quoted text removed (literal in Bash and PowerShell);
    # double-quoted text stays because $(...) still runs inside it.
    live = blank_quotes(cmd, "'", shell)
    if not DELETE_WORD.search(live):
        sys.exit(0)

    cwd = resolve(to_native(data.get("cwd") or os.getcwd()), "/")
    project = resolve(os.environ.get("CLAUDE_PROJECT_DIR") or cwd, cwd)
    roots = safe_roots(project)

    try:
        # A delete hidden inside $(...) / backticks (even within a quoted
        # argument of another command) is not a segment of its own.
        if any(DELETE_WORD.search(b) for b in substitution_bodies(live, shell)):
            raise Ask("delete inside command substitution")
        segs = split_segments(cmd, shell)
        saw_rm = sensitive = False
        assigned = {"env": {}, "ps": {}}
        cwd_stack = []
        for seg in segs:
            if seg == OPEN:
                cwd_stack.append(cwd)
                continue
            if seg == CLOSE:
                if cwd_stack and shell != "PowerShell":
                    cwd = cwd_stack.pop()  # Bash ( ) is a subshell
                elif cwd_stack:
                    cwd_stack.pop()
                continue
            if SENSITIVE.match(seg):
                sensitive = True
            toks = tokenize(seg)
            if shell != "PowerShell":
                while toks and toks[0] in KEYWORDS:
                    toks = toks[1:]
                if len(toks) >= 2 and toks[0] in ("for", "select"):
                    assigned["env"][toks[1]] = None  # loop var: unknown value
                    continue
            if not toks:
                continue
            if record_assignment(toks, shell, assigned):
                continue
            if toks[0].lower() in CD_CMDS:
                args = [t for t in toks[1:] if not t.startswith("-")]
                if toks[1:] == ["-"]:
                    cwd = None  # previous dir: unknown
                elif not args:
                    cwd = resolve("~", "/")
                elif "\0" in args[0]:
                    cwd = None  # cd (Join-Path ...) / cd $(...)
                else:
                    try:
                        target = expand(args[0], shell, assigned)
                        cwd = resolve(target, cwd) if cwd or is_absolute(target) else None
                    except Ask:
                        cwd = None  # only matters for later relative targets
                continue
            if toks[0].lower() == "popd":
                cwd = None
                continue
            targets = rm_targets(toks, shell)
            if targets is None:
                continue
            saw_rm = True
            for raw in targets:
                if "\0" in raw:
                    raise Ask(f"{toks[0]} target computed in parentheses")
                if shell != "PowerShell":
                    if raw.endswith("\\"):
                        raise Ask(f"ambiguous path {raw!r}")
                    if "`" in raw or re.search(r"(?<!\$)\{", raw):
                        raise Ask(f"{raw}: substitution or brace expansion")
                path = expand(raw, shell, assigned)
                if cwd is None and not is_absolute(path):
                    raise Ask(f"{raw}: working directory unknown after cd")
                full = resolve(path, cwd or "/")
                if not any(full.startswith(r + os.sep) for r in roots):
                    raise Ask(f"{raw} is outside the project and temp dirs")
    except Ask as e:
        decide("ask", str(e))

    if saw_rm and not sensitive:
        decide("allow", "rm targets inside project/temp")
    sys.exit(0)


if __name__ == "__main__":
    main()
