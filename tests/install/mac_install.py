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
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE.parents[1] / "deploy/mac/release-check/mac-release-check.sh"
APP = "/Applications/Rouh for Mac.app"
SUPPORT = Path.home() / "Library/Application Support/Rouh"
HOLD = Path("/tmp/rouh-check-hold")
ENV = {**os.environ, "DOCKER_HOST": f"unix://{Path.home()}/.colima/rouh/docker.sock", "DOCKER_CONFIG": str(SUPPORT / "docker"),
       "PATH": f"{SUPPORT}/tools/bin:{os.environ['PATH']}"}

#: What works the app's windows (hands.swift, built by the workflow).
HANDS = "/tmp/hands"


def way_in(fi) -> str:
    """What Open Rouh opens, asked for as the app asks (rouh/web/setup_api.py, open_rouh): a one-time link on the new Rouh's
    own web address, for a browser this can read."""
    got = fi.as_user("mac", "docker", "exec", "-w", "/code", fi.container("mac", "core"), "python", "manage.py", "setup_code")
    code = (got.stdout.strip().splitlines() or [""])[-1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,}", code):
        raise Stop("Rouh gave no setup code: " + (got.stdout + got.stderr)[-200:])
    fi.HIDE.append(code)
    end = time.time() + 150
    while True:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8420/setup/api/open", b"{}", {
                "Content-Type": "application/json", "Authorization": f"Bearer {code}"}), timeout=60) as r:
            doc = json.load(r)
        if doc.get("where") == "relay":
            return doc["url"]
        if time.time() > end:
            raise Stop("the new Rouh's own web address was not reachable, so Open Rouh had only this Mac's own")
        time.sleep(5)


class Stop(Exception):
    pass


def hands(*lines: str) -> str:
    """Told on standard input, so a secret is never an argument of a program."""
    try:
        r = subprocess.run([HANDS], input="\n".join(lines), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "the app did not answer"
    return r.stdout.strip() or f"no answer ({r.returncode})"


def ran(*a: str, given: str = "", timeout: float = 180) -> subprocess.CompletedProcess:
    return subprocess.run(a, input=given, capture_output=True, text=True, timeout=timeout, env=ENV)


class Person:
    """What a person does in the app, each act tried until the app takes it, with a picture after it."""

    def __init__(self, out: Path, clean=lambda s: s) -> None:
        self.out, self.n, self.clean = out, 0, clean

    def say(self, *a) -> None:
        line = time.strftime("%H:%M:%S ") + self.clean(" ".join(map(str, a)))
        print(line, flush=True)
        with open(self.out / "person.txt", "a") as f:
            f.write(line + "\n")

    def shot(self, name: str) -> None:
        self.n += 1
        try:
            subprocess.run(["screencapture", "-x", str(self.out / f"{self.n:02d}-{name}.png")], timeout=90)
        except subprocess.TimeoutExpired:       # a slow Mac: a picture is never why a run ends
            self.say("no picture:", name)

    def until(self, what: str, limit: float, test) -> None:
        end = time.time() + limit
        while time.time() < end:
            got = test()
            if got is True or got in ("done", "yes"):
                self.say("ok", what)
                return
            time.sleep(3)
        self.shot("stuck")
        (self.out / "window.txt").write_text(self.clean(hands("see")))
        raise Stop(f"{what}: not after {int(limit)} s ({str(got)[:160]})")

    def press(self, words: str, limit: float = 240) -> None:
        self.until(f"press {words}", limit, lambda: hands("press", words))
        time.sleep(2)
        self.shot(re.sub(r"\W+", "-", words)[:24])

    def shows(self, words: str, limit: float = 90) -> None:
        self.until(f"shows {words}", limit, lambda: hands("find", words))

    def goes_on(self, button: str, words: str, limit: float = 900) -> None:
        """`words` show. On a slow Mac the app may say first that Rouh is not answering yet, "try again in a moment": then
        `button` is pressed again, as a person does, and it is said how often."""
        again = 0

        def test() -> str:
            nonlocal again
            if hands("find", "Rouh is not answering yet") == "yes" and hands("press", button) == "done":
                again += 1
                time.sleep(8)
            return hands("find", words)
        self.until(f"shows {words}", limit, test)
        if again:
            self.say(f"it said Rouh was not answering yet; {button} was pressed again {again} times")

    def write(self, box: str, words: str, secret: bool = False) -> None:
        self.until(f"write {'(hidden)' if secret else words} in {box}", 60, lambda: hands("type", box, words))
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
        hands("click", "1019", "436")           # Open, where macOS puts it on this screen: the question is in no app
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
        check = subprocess.Popen(["bash", str(CHECK), "--self-test", a.to, "--minutes", "40"], stdout=said, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env={**os.environ, "ROUH_CHECK_HOLD": str(HOLD)})
    checked = lambda: (a.out / "check.txt").read_text()     # noqa: E731
    spent = None
    try:
        if fi:
            fi.land(token, "clear")
        in_applications(me)
        set_up(me, fi.EMAIL if fi else "nobody@example.com")
        if not fi:
            me.until("Rouh answers on this Mac", 3900, lambda: "setup.rouh-answers" in checked() or check.poll() is not None)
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
    me.shows("Check your email", 3600)
    you = fi.Stranger(argparse.Namespace(user="mac", out=a.out, chrome="", run=a.run, broken=""), fi.Steps(), key, token)
    me.write("The 6-digit code", you.say_code(), secret=True)
    me.goes_on("Confirm", "Your Rouh is born!")
    me.shot("born")
    me.press("Next")
    me.goes_on("Next", "a brain")
    fi.frugal("mac")
    # The meter reads every few seconds, which this small Mac feels: it starts when there is something to spend. Until
    # then nothing asks a model but the check of the key, and Rouh's own limit of the day is set.
    meter, you.meter.thread = you.meter.thread, argparse.Namespace(start=lambda: None)
    you.say_key()                       # rouh.land holds the money, or this stops here
    result.update(given=True, meter=you.meter)
    me.write("API key", key, secret=True)
    me.press("Check Key")

    me.goes_on("Check Key", "Run Rouh's agents on a Claude plan")
    me.press("Go on without a plan")
    me.press("Use My API Key for Agents")
    me.goes_on("Use My API Key for Agents", "Your Rouh's address")
    me.shot("address")
    me.press("Continue")
    me.goes_on("Continue", "Rouh is ready")
    me.press("Open Rouh")               # as a person does, in the Mac's own browser
    time.sleep(60)
    me.shot("opened")
    me.say("Safari after Open Rouh:", "open" if subprocess.run(["pgrep", "-x", "Safari"], capture_output=True).returncode == 0 else "not open")
    subprocess.run(["pkill", "-x", "Safari"])       # this small Mac has no room for two browsers beside Rouh
    time.sleep(20)
    meter.start()
    asked = fi.in_rouh("mac", fi.MODEL)
    if "haiku" not in asked["model"]:
        raise Stop(f"the chat would be answered by {asked['model']}, not by the cheapest model, so nothing was asked")
    link = way_in(fi)
    began = time.time()
    result["reply"] = fi.first_reply(link, a.out, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", patience=4)
    result["reply_seconds"] = round(time.time() - began)
    if not any(c["purpose"] in (fi.CHAT, "turn") and c["status"] == "ok" and c["wrote"] > 0 and c["at"] > began for c in fi.add_up("mac")):
        raise Stop("the chat showed the answer, but Rouh's log has no finished answer of Anthropic's for it")
    if you.meter.over:
        raise Stop(you.meter.over)


if __name__ == "__main__":
    sys.exit(main())
