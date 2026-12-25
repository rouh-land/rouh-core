#!/usr/bin/env python3
"""One whole install of Rouh on Linux, done as a stranger does it, on a machine that is thrown away.

Petar, 25 December 2026, about the launch room's line "A full test install: it only checks the pieces an install
downloads" (task 196): what an install fetches was checked every minute, and nothing ran the install itself.

    sudo python3 tests/install/full_install.py --user stranger --out DIR [--chrome google-chrome]

It is run by .github/workflows/full-install.yml, every night and at each new release, on a fresh Ubuntu machine of
GitHub's. It runs the installer in a real terminal of an ordinary account (a copy of install.sh; see PUBLIC), answers each question with Enter,
the answer the installer recommends, and goes on to the first screen that wants the person's own details. Then it opens
the first-run page in a real browser, and asks the installed `rouh` for its own check (`rouh doctor`).

**It stops there, on purpose.** The next step sends a code to an email address and makes a rouh.land account and a Rouh,
which would count as real ones; the step after needs a paid AI key. So a pass says nothing about either.

DIR gets result.json (what the launch room reads, by way of the branch install-checks), install.log and first-run.png.
The exit code is 0 only when every step passed. Standard library, and Playwright for the page.
"""
from __future__ import annotations

import argparse
import json
import os
import pty
import re
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

#: The public command. rouh.land counts every GET of install.sh as an installer taken, whatever name it
#: comes under (seen 25 December 2026), and a test must not count as a person. So until rouh.land leaves
#: this name out, the test pipes in the copy beside this file, and only `--live` types the public command.
#: Everything the installer then fetches is live either way. The copy cannot see a later change to
#: rouh.land's install.sh: take it afresh when that changes, and the result says which was used.
UA = "Mozilla/5.0 (compatible; RouhInstallTestBot/1.0; +https://rouh.land/)"
PUBLIC = f"curl -fsSL -A '{UA}' https://rouh.land/install.sh | sh"
COPY, COPIED = Path(__file__).with_name("install.sh"), "25 December 2026"
HANDED = Path("/tmp/rouh-install.sh")   # where the ordinary user can read it
STOPS_AT = "the first screen that asks for a name and email: no account, no Rouh and no AI key"

#: The headings the installer prints, and the step each one begins, in the words the launch room shows.
HEADINGS = [
    ("Checking this server", "Check the server"),
    ("Installing what is missing", "Install what is missing"),
    ("Checking what rouh.land hands out", "Check the signatures"),
    ("Installing Docker", "Install Docker"),
    ("Getting Rouh's updater", "Get the updater"),
    ("Is this machine just for Rouh?", "The question about this machine"),
    ("Starting Rouh", "Download and start Rouh"),
    ("A new Rouh, or yours brought back?", "Setup opens"),
    ("What kind of Rouh do you want?", "Setup, first question"),
    ("About you", "Setup asks for your details"),
]
#: Each question on the way, answered with Enter. Where the last one appears, the install is done.
QUESTIONS = [r"Go on\? \[Y/n\] ", r"Just for Rouh\? \[y/N\] ", r"press Enter to keep these: ", r"New or bring back\? \[N/b\] ",
             r"Press Enter to go on with a Connected Rouh\. ", r"Connected or Independent\? \[C/i\] "]
END = r"First name: "
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\r")


class Failed(Exception):
    pass


class Steps:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.began = time.time()

    def begin(self, name: str) -> None:
        self.end()
        self.rows.append({"name": name, "ok": None, "at": time.time()})
        print(f"\n== {name}", flush=True)

    def end(self, ok: bool = True) -> None:
        if self.rows and self.rows[-1]["ok"] is None:
            r = self.rows[-1]
            r.update(ok=ok, seconds=round(time.time() - r["at"]))

    def out(self) -> list[dict]:
        return [{k: v for k, v in r.items() if k != "at"} for r in self.rows]


def install(command: list[str], steps: Steps, log, limit: float, quiet: float) -> str:
    """The command in a terminal of its own, to the first screen that wants the person's details. All it said."""
    pid, fd = pty.fork()
    if pid == 0:
        os.environ["TERM"] = "xterm"
        os.execvp(command[0], command)
    said, answered, seen, began, last = "", 0, set(), time.time(), time.time()
    raw = b""
    done = False
    try:
        while True:
            if time.time() - began > limit:
                raise Failed(f"it was not done after {int(limit / 60)} minutes")
            if time.time() - last > quiet:
                raise Failed(f"it said nothing for {int(quiet / 60)} minutes, after: {tail(said)}")
            if not select.select([fd], [], [], 5)[0]:
                continue
            try:
                got = os.read(fd, 65536)
            except OSError:
                got = b""
            if not got:
                break
            last = time.time()
            raw += got
            text = ANSI.sub("", raw.decode("utf-8", "replace"))
            log.write(text[len(said):] if text.startswith(said) else "")
            log.flush()
            said = text
            for words, name in HEADINGS:
                # A heading is a line of its own; the plan printed before the first question names some too.
                if name not in seen and re.search(r"(?m)^\s*" + re.escape(words), said):
                    seen.add(name)
                    steps.begin(name)
            if re.search(END + r"$", said[answered:]):
                done = True
                break
            for q in QUESTIONS:
                if re.search(q + r"$", said[answered:]):
                    answered = len(said)
                    os.write(fd, b"\n")
                    break
    finally:
        try:
            if done:
                os.write(fd, b"\x03")
                time.sleep(2)
            os.kill(pid, signal.SIGHUP)
        except OSError:
            pass
        os.close(fd)
        for _ in range(20):
            if os.waitpid(pid, os.WNOHANG)[0]:
                break
            time.sleep(0.5)
        else:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
    if not done:
        raise Failed(f"it ended before setup asked for the person's details: {tail(said)}")
    return said


def tail(said: str) -> str:
    """The reason in what was said: the installer's own refusal when there is one, else its last lines."""
    why = re.findall(r"Rouh is not installed:\s*(.+)", said)
    lines = [" ".join(x.split()) for x in said.splitlines() if x.strip()]
    return (why[-1] if why else " / ".join(lines[-3:]))[:400]


def as_user(user: str, *command: str, timeout: float = 180) -> subprocess.CompletedProcess:
    return subprocess.run(["sudo", "-iu", user, *command], capture_output=True, text=True, timeout=timeout)


def first_page(user: str, out: Path, chrome: str) -> None:
    ps = as_user(user, "docker", "ps", "-q", "--filter", "label=com.docker.compose.service=core")
    core = ps.stdout.split()
    if len(core) != 1:
        raise Failed(f"Rouh's core is not running for the account that installed it: {tail(ps.stdout + ps.stderr) or 'no container'}")
    r = as_user(user, "docker", "exec", "-w", "/code", core[0], "python", "manage.py", "setup_link")
    link = re.search(r"http://127\.0\.0\.1:\d+/setup\?code=[A-Za-z0-9_-]+", r.stdout)
    if not link:
        raise Failed("Rouh gave no address for its first page")
    from playwright.sync_api import sync_playwright

    errors: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
        got = pg.goto(link.group(0), timeout=60000)
        pg.wait_for_load_state()
        try:
            if not got or got.status != 200:
                raise Failed(f"the first page answered {got.status if got else 'nothing'}")
            if "/setup" not in pg.url:
                raise Failed("the first page is not the setup page")
            # Its first question, answered as recommended, must lead to the form: the page works, not only loads.
            start = pg.locator("button[type=submit], button[value=connected]")
            if not pg.query_selector("#firstName") and start.count():
                start.first.click()
            pg.wait_for_selector("#firstName", timeout=30000)
        except Failed:
            raise
        except Exception as e:  # noqa: BLE001 - whatever the browser says is the answer
            words = " ".join(pg.inner_text("body").split())[:200]
            raise Failed(f"the first page did not lead to the form for the person's details ({type(e).__name__}); it showed: {words}") from None
        finally:
            pg.screenshot(path=str(out / "first-run.png"))
            b.close()
    if errors:
        raise Failed(f"the first page had a script error: {errors[0]}")


def doctor(user: str) -> str:
    r = as_user(user, "rouh", "doctor", timeout=300)
    print(r.stdout[-6000:], flush=True)
    if r.returncode:
        # Its mark for a problem is a cross in a terminal and [no] anywhere else (deploy/linux/common.py).
        bad = [" ".join(x.split())[:200] for x in re.findall(r"(?m)^\s*(?:\u2717|\[no\])\s*(.+)$", ANSI.sub("", r.stdout))]
        raise Failed("rouh doctor says to fix: " + ("; ".join(bad) or tail(r.stdout + r.stderr))[:400])
    return r.stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--user", default="stranger")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--chrome", default="/usr/bin/google-chrome")
    ap.add_argument("--minutes", type=float, default=35, help="how long the install may take")
    ap.add_argument("--command", help="instead of the public one, for a check of this script")
    ap.add_argument("--live", action="store_true", help="type the public command; rouh.land counts it as an installer taken")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    public = PUBLIC if a.live else f"cat {HANDED} | sh"
    if not a.live and not a.command:
        HANDED.write_bytes(COPY.read_bytes())
        HANDED.chmod(0o644)
    steps, said, why = Steps(), "", ""
    install_seconds = None
    steps.begin("Start the installer")
    try:
        with open(a.out / "install.log", "w", encoding="utf-8") as log:
            cmd = ["sh", "-c", a.command] if a.command else ["sudo", "-iu", a.user, "sh", "-c", public]
            said = install(cmd, steps, log, a.minutes * 60, 15 * 60)
        steps.end()
        install_seconds = round(time.time() - steps.began)
        if not a.command:
            steps.begin("The first page, in a browser")
            first_page(a.user, a.out, a.chrome)
            steps.begin("Rouh's own check (rouh doctor)")
            doctor(a.user)
        steps.end()
    except Exception as e:  # noqa: BLE001 - every way it can end is a result
        why = str(e) if isinstance(e, Failed) else f"{type(e).__name__}: {e}"
        steps.end(False)
    got = re.search(r"Rouh is running \(base ([^,]+), release ([^,]+),", said)
    commit = re.search(r"signed, tested commit ([0-9a-f]{10})", said)
    failed = next((r["name"] for r in steps.rows if r["ok"] is False), "")
    doc = {"ok": not failed, "failed_step": failed, "said": why[:500], "install_seconds": install_seconds,
           "seconds": round(time.time() - steps.began), "steps": steps.out(), "stops_at": STOPS_AT,
           "installer": "rouh.land's own install.sh" if a.live else f"a copy of install.sh taken on {COPIED}",
           "base": got.group(1) if got else "", "release": got.group(2) if got else "", "commit": commit.group(1) if commit else ""}
    (a.out / "result.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(doc, indent=1, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
