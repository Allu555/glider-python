"""Waits for the trial model, then scores it fairly and checks the installed one, one after another."""
import os, subprocess, sys, time
g = os.path.expandvars(r"%LOCALAPPDATA%\Glide")
env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
while "11752" in subprocess.run(["tasklist", "/FI", "PID eq 11752"], capture_output=True, text=True).stdout: time.sleep(5)
def run(name, *a):
    r = subprocess.run([sys.executable, "-W", "ignore", *a], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    print(f"== {name} (exit {r.returncode})\n" + "\n".join((r.stdout + (r.stderr[-800:] if r.returncode else "")).strip().splitlines()[-16:]), flush=True)
run("ordinary, last reading", "-m", "glide.score", "small", "last")
run("trial with second opinion, last reading (not heard before)", "-m", "glide.score", g + r"\trial-voice", "last")
run("installed: Malayalam and English", "spike/after_training.py")
run("installed: noise", "spike/noise_commands.py")
run("installed: real listening", "spike/bench_listen.py", ".", "second", "plain", "pairs")
print("FINISHED", flush=True)
