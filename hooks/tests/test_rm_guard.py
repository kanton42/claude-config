"""Regression tests for rm_guard. Run: python3 ~/.claude/hooks/tests/test_rm_guard.py"""
import json, os, subprocess, sys, tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rm_guard.sh")
P = "/home/u/proj"  # fake project; paths need not exist
HOME = os.path.expanduser("~")
TMP = tempfile.gettempdir()
B = "Bash"
CASES = [
    # in project (any depth)
    (B, "rm -rf build", "allow"),
    (B, "rm -rf src/a/b/c/deep.txt", "allow"),
    (B, 'rm -rf ./data/tmp "out dir"', "allow"),
    (B, "rm -rf /home/u/proj/sub", "allow"),
    (B, "rm -rf ../proj/src", "allow"),
    # temp dirs + variables
    (B, "rm -f $TMPDIR/render/Rueckgang_2026_Kurzfassung* && cp x.pptx $TMPDIR/render/ && bash ../DPD_slides/tools/render_pptx.sh $TMPDIR/render/x.pptx 100 >/dev/null 2>&1; ls $TMPDIR/render | grep Kurz", "allow"),
    (B, "rm -rf ${TMPDIR}/foo /tmp/bar", "allow"),
    (B, "rm -rf $TMPDIR", "ask"),
    (B, "rm -rf $HOME", "ask"),
    (B, "rm -rf $NOT_SET_VAR/x", "ask"),
    # chaining + cd tracking
    (B, "cd src && rm -rf x", "allow"),
    (B, "cd .. && rm -rf x", "ask"),
    (B, "cd /home && rm -rf u/proj/x", "allow"),
    (B, "echo hi; rm x", "allow"),
    (B, "rm x && rm /etc/x", "ask"),
    (B, "rm x && git reset --hard", "none"),
    (B, "(cd src && rm x)", "allow"),
    (B, "rm $(cat list)", "ask"),
    (B, "ls | xargs rm", "ask"),
    # outside / odd
    (B, "rm -rf /home/other", "ask"),
    (B, "rm -rf ..", "ask"),
    (B, "rm -rf ~", "ask"),
    (B, "rm -rf .", "ask"),
    (B, r"rm my\ file", "ask"),
    (B, "rm -- -weird", "allow"),
    # Bash rmdir / unlink
    (B, "rmdir build/empty", "allow"),
    (B, "unlink /home/other/x", "ask"),
    (B, "find . -name '*.pyc' | xargs unlink", "ask"),
    # commit messages / quoted text mentioning deletes
    (B, "git commit -q -F - <<'EOF'\nTreat rm, del (e.g. Remove-Item) alike\n\n- rm -rf / (no)\nEOF\ngit push -q origin main", "none"),
    (B, "git commit -m \"drop rm rules (now in hook)\" && git push", "none"),
    (B, "git commit -m 'use `rm` and $(x) (literal)'", "none"),
    (B, "cat <<EOF > notes.txt\nrm everything (joke)\nEOF\nrm -rf build", "allow"),
    (B, "cat <<'EOF'\nx\nEOF\nrm -rf /etc", "ask"),
    (B, "echo \"$(rm -rf x)\"", "ask"),
    (B, "git commit -m \"fix `rm` call\"", "ask"),
    (B, "rm \"file (1).txt\"", "allow"),
    # variables assigned in the same command
    (B, "S=" + TMP + "/x\ncd $S && python - <<'EOF'\nprint(1)\nEOF\nrm -rf /home/u/proj/out/memprobe", "allow"),
    (B, "S=/home/u/proj/out; rm -rf $S/a ${S}/b", "allow"),
    (B, "export S=/etc; rm -rf $S/x", "ask"),
    (B, "D=build && cd $D && rm -rf tmp", "allow"),
    # partly quoted words: "$S"/x stays one word
    (B, 'S="' + TMP + '/sp"; sed -i \'s/a\\[2\\]/a[0]/\' "$S/f.py"; rm -f "$S"/step_*.png', "allow"),
    (B, 'rm -f "$TMPDIR"/x.png', "allow"),
    (B, 'S="/etc"; rm -f "$S"/x.png', "ask"),
    (B, 'rm -rf "/home/u/proj"/../other', "ask"),
    (B, 'rm -f "build"/x \'out\'/y', "allow"),
    (B, "S=$UNSET_X/a; rm -rf $S", "ask"),
    (B, "cd $UNSET_X && rm -rf /home/u/proj/a", "allow"),
    (B, "cd $UNSET_X && rm -rf a", "ask"),
    (B, "cd - && rm -rf a", "ask"),
    # path-qualified / alias-bypass deletes, newline-separated commands
    (B, "/usr/bin/rm -rf /etc/x", "ask"),
    (B, r"\rm -rf build", "allow"),
    (B, r"\rm -rf /etc/x", "ask"),
    (B, "ls\nrm -rf /etc/x", "ask"),
    (B, "ls\n\trm -rf /etc/x", "ask"),
    (B, "RM -rf /etc/x", "ask"),
    # parentheses / blocks / substitutions (Bash)
    (B, "(cd /etc && rm x)", "ask"),
    (B, "(cd /etc); rm -rf x", "allow"),
    (B, "python -c \"print(1)\" && rm -rf build", "allow"),
    (B, "ls $(pwd) && rm -rf build", "allow"),
    (B, "rm -rf $(pwd)/build", "ask"),
    (B, "{ rm -rf build; }", "allow"),
    (B, "rm -rf proj/{a,b}", "ask"),
    (B, "for f in a b; do rm $f; done", "ask"),
    (B, "for TMPDIR in /etc; do rm -rf $TMPDIR/x; done", "ask"),
    (B, "if true; then rm -rf build; else rm -rf /etc/x; fi", "ask"),
    (B, "if [ -d build ]; then rm -rf build; fi", "allow"),
    (B, "rm `cat list`", "ask"),
    (B, "cd $(git rev-parse --show-toplevel) && rm -rf x", "ask"),
    # Linux paths
    (B, "rm -rf /", "ask"),
    (B, "rm -rf /etc/x", "ask"),
    (B, f"rm -rf {HOME}/Documents/x", "ask"),
    (B, "rm -rf ~/x", "ask"),
    (B, "rm -rf /tmp/x", "allow"),
    (B, "cd /tmp && rm -rf x", "allow"),
    (B, "sudo rm -rf /var/lib/x", "ask"),
    # no rm
    (B, "git rm file", "none"),
    (B, "ls -la", "none"),
    (B, "echo rm", "none"),
]
env = {**os.environ, "CLAUDE_PROJECT_DIR": P, "TMPDIR": TMP}
env.pop("NOT_SET_VAR", None)
bad = 0
for tool, cmd, want in CASES:
    inp = json.dumps({"cwd": P, "tool_name": tool, "tool_input": {"command": cmd}})
    r = subprocess.run(["bash", HOOK], input=inp, capture_output=True, text=True, env=env, timeout=10)
    out = r.stdout
    if out.strip():
        h = json.loads(out)["hookSpecificOutput"]
        got, why = h["permissionDecision"], h["permissionDecisionReason"]
    else:
        got, why = "none", r.stderr.strip()[-120:]
    ok = got == want
    bad += not ok
    print(f"{'OK ' if ok else 'BAD'} [{tool[:2]}] {cmd[:60]:60} -> {got:5} {why}")
print(f"{len(CASES) - bad}/{len(CASES)} passed")
sys.exit(bad)
