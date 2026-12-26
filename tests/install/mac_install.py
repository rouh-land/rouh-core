#!/usr/bin/env python3
"""One whole setup of Rouh for Mac on a clean Intel Mac of GitHub's, with nobody there (task 176, step 176-34).

It does the person's part, by the app's own buttons and boxes, while the hand check a person runs on a real Mac
(deploy/mac/release-check/mac-release-check.sh) runs beside it: that downloads the released app from rouh.land, times and
checks every step from outside, and at the end takes all of it off again. So one run proves the app and the hand check.

    python3 tests/install/mac_install.py --out DIR --to answers                       no account, no key: to Rouh answering
    printf '%s\\n%s\\n' "$KEY" "$TOKEN" | python3 tests/install/mac_install.py --out DIR --to reply      to a first AI reply

`--to reply` signs up, pays and guards its secrets as the nightly Linux test does, with that test's own code
(full_install.py says how): the same address, the same 0.25 dollars held by rouh.land, the same meter.

Never on a person's Mac: it runs on GitHub's machines only, which are thrown away. Run by .github/workflows/mac-install.yml.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE.parents[1] / "deploy/mac/release-check/mac-release-check.sh"
APP = "/Applications/Rouh for Mac.app"
SUPPORT = Path.home() / "Library/Application Support/Rouh"
HOLD = Path("/tmp/rouh-check-hold")
ENV = {**os.environ, "DOCKER_HOST": f"unix://{Path.home()}/.colima/rouh/docker.sock", "DOCKER_CONFIG": str(SUPPORT / "docker"),
       "PATH": f"{SUPPORT}/tools/bin:{os.environ['PATH']}"}

#: The first control of the app whose words hold `want`, pressed; or every control, for the record.
LOOK = '''
on told(e)
  set t to ""
  tell application "System Events"
    repeat with k in {"AXTitle", "AXDescription", "AXValue"}
      try
        set v to value of attribute (k as text) of e
        if v is not missing value then set t to t & (v as text) & " | "
      end try
    end repeat
  end tell
  return t
end told
tell application "System Events"
  set p to first process whose name is "RouhForMac"
  set frontmost of p to true
  set out to ""
  repeat with w in windows of p
    repeat with e in (entire contents of w)
      try
        set r to role of e
        if WHAT is "" then
          if r is not "AXSecureTextField" then set out to out & r & " " & (my told(e)) & linefeed
        else if ROLES contains r and (my told(e)) contains WHAT then
          if enabled of e then
            ACT
            return "done"
          else
            set out to "off"
          end if
        end if
      end try
    end repeat
  end repeat
  return out
end tell
'''


class Stop(Exception):
    pass


def osa(script: str, timeout: float = 120) -> str:
    """Given on standard input, so nothing in it is ever an argument of a program."""
    try:
        r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "error: no answer"
    return r.stdout.strip() if r.returncode == 0 else "error: " + r.stderr.strip()[-200:]


def quoted(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def look(want: str = "", roles: str = "", act: str = "") -> str:
    return osa(LOOK.replace("WHAT", quoted(want)).replace("ROLES", quoted(roles)).replace("ACT", act))


def ran(*a: str, given: str = "", timeout: float = 180) -> subprocess.CompletedProcess:
    return subprocess.run(a, input=given, capture_output=True, text=True, timeout=timeout, env=ENV)


class Person:
    """What a person does in the app, each act tried until the app takes it, with a picture after it."""

    def __init__(self, out: Path, clean=lambda s: s) -> None:
        self.out, self.n, self.clean, self.said = out, 0, clean, ""

    def say(self, *a) -> None:
        line = time.strftime("%H:%M:%S ") + self.clean(" ".join(map(str, a)))
        print(line, flush=True)
        with open(self.out / "person.txt", "a") as f:
            f.write(line + "\n")

    def shot(self, name: str) -> None:
        self.n += 1
        subprocess.run(["screencapture", "-x", str(self.out / f"{self.n:02d}-{name}.png")], timeout=30)

    def until(self, what: str, limit: float, test) -> None:
        end = time.time() + limit
        while time.time() < end:
            got = test()
            if got is True or got == "done":
                self.say("ok", what)
                return
            time.sleep(3)
        self.shot("stuck")
        (self.out / "window.txt").write_text(self.clean(look()))
        raise Stop(f"{what}: not after {int(limit)} s ({str(got)[:160]})")

    def press(self, words: str, limit: float = 240) -> None:
        self.until(f"press {words}", limit, lambda: look(words, "AXButton AXLink AXRadioButton", "click e"))
        time.sleep(2)
        self.shot(re.sub(r"\W+", "-", words)[:24])

    def shows(self, words: str, limit: float = 90) -> None:
        self.until(f"shows {words}", limit, lambda: look(words, "AXStaticText AXButton AXHeading", "") == "done")

    def write(self, box: str, words: str, secret: bool = False) -> None:
        act = f'set focused of e to true\n delay 0.5\n keystroke "a" using command down\n delay 0.2\n keystroke {quoted(words)}'
        self.until(f"write {'(hidden)' if secret else words} in {box}", 60, lambda: look(box, "AXTextField AXSecureTextField", act))
        time.sleep(1)


def in_applications(me: Person) -> None:
    found: list[Path] = []

    def there() -> bool:
        found[:] = Path("/Volumes").glob("Rouh*/Rouh*.app")
        return bool(found)
    me.until("the disk image is open", 200, there)
    time.sleep(4)
    subprocess.run(["ditto", str(found[0]), APP], check=True)
    opening = subprocess.Popen(["open", APP])       # it waits while macOS asks

    def past_the_question() -> bool:
        if opening.poll() is not None:
            return True
        me.said = osa('tell application "System Events" to tell process "CoreServicesUIAgent" to click button "Open" of window 1', 20)
        if me.said.startswith("error"):             # it does not always show itself to System Events
            subprocess.run(["/tmp/pointer", "click", "1019", "436"], timeout=20)
        time.sleep(4)
        return opening.poll() is not None
    time.sleep(10)
    me.shot("macos-asks")
    me.until("macOS asked, and Open was pressed", 400, past_the_question)
    time.sleep(10)
    me.shot("open")


def set_up(me: Person, email: str) -> None:
    me.press("Run Rouh on this Mac")
    me.press("Set Up Rouh")
    me.shows("Your Mac", 120)
    me.shot("checked")
    me.press("Continue")
    me.press("Set Up Rouh")
    me.press("Choose Connected")
    me.write("First name", "Test")
    me.write("Last name", "Install")
    me.write("Email", email)
    me.shot("about-you")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--to", choices=["answers", "reply"], required=True)
    ap.add_argument("--run", default=f"mac-by-hand-{int(time.time())}")
    a = ap.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "darwin":
        sys.exit("only on a Mac of GitHub's")
    a.out.mkdir(parents=True, exist_ok=True)
    result: dict = {"to": a.to, "why": "", "began": time.time()}
    fi = key = token = None
    if a.to == "reply":
        sys.path.insert(0, str(HERE))
        import full_install as fi
        key, token = sys.stdin.readline().strip(), sys.stdin.readline().strip()
        if not (key.startswith("sk-ant-") and token):
            sys.exit("the test was not given its key and token")
        fi.HIDE.extend([key, token])
        # The same questions to the new Rouh, asked with the app's own docker instead of another account's.
        fi.as_user = lambda user, *c, timeout=180, given="": ran(*c, given=given, timeout=timeout)
    me = Person(a.out, fi.clean if fi else (lambda s: s))
    HOLD.write_text("held")
    with open(a.out / "check.txt", "w") as said:
        check = subprocess.Popen(["bash", str(CHECK), "--self-test", a.to, "--minutes", "25"], stdout=said, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env={**os.environ, "ROUH_CHECK_HOLD": str(HOLD)})
    checked = lambda: (a.out / "check.txt").read_text()     # noqa: E731
    meter = you = None
    spent = None
    try:
        if fi:
            fi.land(token, "clear")
        in_applications(me)
        set_up(me, fi.EMAIL if fi else "nobody@example.com")
        if not fi:
            me.until("Rouh answers on this Mac", 2700, lambda: "setup.rouh-answers" in checked() or check.poll() is not None)
        else:
            reply(me, fi, a, key, token, result)
    except Exception as e:  # noqa: BLE001 - every way it can end is a result
        result["why"] = me.clean(f"{e}" if isinstance(e, Stop) or (fi and isinstance(e, fi.Failed)) else f"{type(e).__name__}: {e}")
        me.say("STOPPED:", result["why"])
        me.shot("stopped")
    if fi and result.get("given"):
        result["meter"].end.set()
        try:
            spent = sum(c["usd"] for c in fi.add_up("mac"))
            fi.land(token, "spent", run=a.run, usd=spent)
        except Exception as e:  # noqa: BLE001 - then the whole of what is held for the run counts
            me.say("what it spent could not be read:", e)
        if result["why"]:
            fi.stop_rouh("mac")
    result.pop("meter", None)
    HOLD.unlink(missing_ok=True)
    try:
        if result["why"] and check.poll() is None:
            for name in ("app.log", "hostd.log"):
                f = Path.home() / "Library/Logs/Rouh" / name
                if f.exists():
                    (a.out / name).write_text(me.clean(f.read_text(errors="replace")[-20000:]))
            check.terminate()               # as a person's Ctrl-C: cut off, then taken off with --undo
            check.wait(60)
            with open(a.out / "undo.txt", "w") as said:
                subprocess.run(["bash", str(CHECK), "--undo", "--self-test", "undo"], stdout=said, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=900)
        else:
            check.wait(1500)
    except subprocess.TimeoutExpired:
        check.kill()
        result["why"] = result["why"] or "the hand check did not end"
    me.shot("after")
    if fi:
        try:
            me.say("cleared:", fi.land(token, "clear"))
        except fi.Failed as e:
            me.say(e)
    mine = Path.home() / "rouh-mac-check.txt"
    if mine.exists():
        (a.out / "rouh-mac-check.txt").write_text(me.clean(mine.read_text()))
    result.update(check_exit=check.returncode, cost_usd=spent, minutes=round((time.time() - result.pop("began")) / 60, 1))
    result["ok"] = not result["why"] and check.returncode == 0
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    if fi:
        bad = fi.leaks(a.out)
        if bad:
            result = {"ok": False, "why": f"a secret was in {', '.join(bad)}, which was deleted"}
            (a.out / "result.json").write_text(json.dumps(result) + "\n")
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


def reply(me: Person, fi, a, key: str, token: str, result: dict) -> None:
    """From the person's details to a right answer in the chat."""
    me.press("Continue")
    me.shows("Check your email", 2400)
    you = fi.Stranger(argparse.Namespace(user="mac", out=a.out, chrome="", run=a.run, broken=""), fi.Steps(), key, token)
    me.write("The 6-digit code", you.say_code(), secret=True)
    me.shows("Your Rouh is born!", 300)
    me.shot("born")
    me.press("Next")
    me.shows("a brain", 120)
    fi.frugal("mac")
    you.say_key()                       # rouh.land holds the money, or this stops here; the meter starts
    result.update(given=True, meter=you.meter)
    me.write("API key", key, secret=True)
    me.press("Check Key")
    me.shows("Run Rouh's agents on a Claude plan", 180)
    me.press("Go on without a plan")
    me.press("Use My API Key for Agents")
    me.shows("Your Rouh's address", 180)
    me.shot("address")
    me.press("Continue", 240)
    me.shows("Rouh is ready", 240)
    me.press("Open Rouh")               # as a person does, in the Mac's own browser
    time.sleep(15)
    me.shot("opened")
    asked = fi.in_rouh("mac", fi.MODEL)
    if "haiku" not in asked["model"]:
        raise Stop(f"the chat would be answered by {asked['model']}, not by the cheapest model, so nothing was asked")
    link = re.search(r"https?://\S+", fi.as_user("mac", "docker", "exec", "-w", "/code", fi.container("mac", "core"),
                                                 "python", "manage.py", "signin_link", fi.EMAIL).stdout)
    if not link:
        raise Stop("Rouh gave no sign-in link")
    began = time.time()
    result["reply"] = fi.first_reply(link.group(0), a.out, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    result["reply_seconds"] = round(time.time() - began)
    if you.meter.over:
        raise Stop(you.meter.over)


if __name__ == "__main__":
    sys.exit(main())
