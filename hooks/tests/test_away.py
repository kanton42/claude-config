"""Tests for away.sh + away-guard.sh.
Run: python3 ~/.claude/hooks/tests/test_away.py  (Windows: ~/miniconda3/python.exe ...)"""
import json, os, subprocess, sys, tempfile, time

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FLAG = os.path.join(tempfile.mkdtemp(), "away")
ENV = {**os.environ, "CLAUDE_AWAY_FLAG": FLAG}


def run(script, *args, stdin=""):
    p = subprocess.run(["bash", f"{HOOKS}/{script}", *args], input=stdin,
                       capture_output=True, text=True, env=ENV)
    return p.returncode, p.stdout.strip()


def guard():
    rc, out = run("away-guard.sh", stdin='{"tool_name":"AskUserQuestion"}')
    assert rc == 0, rc
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None


failures = total = 0
def check(name, cond):
    global failures, total
    print(("OK  " if cond else "FAIL") + " " + name)
    failures += not cond
    total += 1

check("off by default -> allow", guard() is None)
rc, out = run("away.sh")
check("default on", rc == 0 and "ON" in out and "12 h" in out)
check("on -> deny", guard() == "deny")
check("status on", "ON" in run("away.sh", "status")[1])
run("away.sh", "off")
check("off -> allow", guard() is None and not os.path.exists(FLAG))
check("status off", run("away.sh", "status")[1] == "Away mode OFF.")
rc, out = run("away.sh", "3")
check("bare hours", rc == 0 and "3 h" in out and guard() == "deny")
check("bad hours rejected", run("away.sh", "on", "x")[0] == 1)
check("zero hours rejected", run("away.sh", "on", "0")[0] == 1)
check("bad command rejected", run("away.sh", "later")[0] == 1)
with open(FLAG, "w") as f:
    f.write(str(int(time.time()) - 5))
check("expired -> allow + flag removed", guard() is None and not os.path.exists(FLAG))
open(FLAG, "w").close()
check("empty flag -> deny (treated as on)", guard() == "deny")
os.remove(FLAG)

print(f"{total - failures}/{total} passed")
sys.exit(1 if failures else 0)
