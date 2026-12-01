"""Types into a real terminal as a person would (pexpect, a pseudo-terminal of 110 x 50) and keeps the
transcript. Task 176, step 176-32 (proof). Usage: drive.py ANSWERS TRANSCRIPT CODE_BRANCH -- COMMAND...

ANSWERS lines are `<regex> => <answer>`; whichever question comes, in any order, gets its answer.
<enter> is Enter; <emailed-code> waits for the code rouh.land emailed: the job outside reads it from
Rouh's inbox and pushes it as code.txt to CODE_BRANCH. A line starting `once:` is answered once."""
import os, re, subprocess, sys, time
import pexpect

answers_file, transcript, code_branch = sys.argv[1:4]
cmd = sys.argv[sys.argv.index("--") + 1:]
rules = []
for line in open(answers_file).read().splitlines():
    if " => " in line and not line.startswith("#"):
        want, send = line.split(" => ", 1)
        once = want.startswith("once:")
        rules.append([want.removeprefix("once:"), send, once])
started = int(time.time())


def stamp(what: str) -> None:
    with open(os.environ.get("OUT", ".") + "/times.txt", "a") as f:
        f.write(f"{time.strftime('%H:%M:%S', time.gmtime())} {int(time.time()) - started:5d}s {what}\n")


def emailed_code() -> str:
    stamp("waiting for the emailed code")
    for _ in range(180):
        r = subprocess.run(["git", "fetch", "-q", "origin", f"+refs/heads/{code_branch}:refs/remotes/origin/code"], capture_output=True)
        if r.returncode == 0:
            when = int(subprocess.run(["git", "log", "-1", "--format=%ct", "origin/code"], capture_output=True, text=True).stdout or 0)
            if when >= started:
                stamp("the emailed code came in")
                return subprocess.run(["git", "show", "origin/code:code.txt"], capture_output=True, text=True).stdout.strip()
        time.sleep(10)
    raise SystemExit("no emailed code came in 30 minutes")


log = open(transcript, "w")
env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
c = pexpect.spawn(cmd[0], cmd[1:], env=env, encoding="utf-8", timeout=2400, dimensions=(50, 110))
c.logfile_read = log
stamp("started: " + " ".join(cmd))
while True:
    live = [r for r in rules if r[1] is not None]
    i = c.expect([r[0] for r in live] + [pexpect.EOF])
    if i == len(live):
        break
    want, send, once = live[i]
    stamp("asked: " + want)
    if once:
        live[i][1] = None
    if send == "<emailed-code>":
        c.sendline(emailed_code())
    else:
        c.sendline("" if send == "<enter>" else send)
c.close()
stamp(f"ended, exit {c.exitstatus}")
print(f"exit {c.exitstatus}")
sys.exit(c.exitstatus or 0)
