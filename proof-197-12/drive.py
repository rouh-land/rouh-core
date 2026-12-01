"""Types into a real terminal at a person's pace (pexpect, 110 x 50) and keeps a transcript with the
seconds since the start on every line. Task 197, step 197-12 (proof).
Usage: drive.py ANSWERS TRANSCRIPT -- COMMAND...
ANSWERS lines are `<regex> => <answer> @<seconds a person takes to read and type it>`.
<enter> is Enter. A line starting `once:` is answered once."""
import os, re, sys, time
import pexpect

answers_file, transcript = sys.argv[1:3]
cmd = sys.argv[sys.argv.index("--") + 1:]
rules = []
for line in open(answers_file).read().splitlines():
    if " => " in line and not line.startswith("#"):
        want, send = line.split(" => ", 1)
        m = re.match(r"(.*?)\s+@(\d+)$", send)
        send, delay = (m.group(1), int(m.group(2))) if m else (send, 0)
        rules.append([want.removeprefix("once:"), send, want.startswith("once:"), delay])
T0 = float(os.environ.get("T0") or time.time())
OUT = os.environ.get("OUT", ".")


def now() -> float:
    return time.time() - T0


def stamp(what: str) -> None:
    with open(OUT + "/times.txt", "a") as f:
        f.write(f"{time.strftime('%H:%M:%S', time.gmtime())} {now():7.1f}s {what}\n")


class Stamped:
    def __init__(self, f):
        self.f, self.fresh = f, True

    def write(self, s):
        for part in re.split(r"(\n)", s):
            if not part:
                continue
            if self.fresh:
                self.f.write(f"[{now():7.1f}] ")
            self.f.write(part)
            self.fresh = part == "\n"
        self.f.flush()

    def flush(self):
        self.f.flush()


env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
c = pexpect.spawn(cmd[0], cmd[1:], env=env, encoding="utf-8", timeout=3600, dimensions=(50, 110))
c.logfile_read = Stamped(open(transcript, "w"))
stamp("started: " + " ".join(cmd))
person = 0.0
while True:
    live = [r for r in rules if r[1] is not None]
    i = c.expect([r[0] for r in live] + [pexpect.EOF])
    if i == len(live):
        break
    want, send, once, delay = live[i]
    stamp(f"asked: {want}  (the person takes {delay}s)")
    time.sleep(delay)
    person += delay
    if once:
        live[i][1] = None
    c.sendline("" if send == "<enter>" else send)
c.close()
stamp(f"ended, exit {c.exitstatus}; the person spent {person:.0f}s reading and typing")
print(f"exit {c.exitstatus}")
sys.exit(c.exitstatus or 0)
