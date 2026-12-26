#!/usr/bin/env python3
"""One whole install of Rouh on Linux, done as a stranger does it, on a machine that is thrown away.

Petar, 25 December 2026, about the launch room's line "A full test install: it only checks the pieces an install
downloads" (task 196): what an install fetches was checked every minute, and nothing ran the install itself.

    printf '%s\n%s\n' "$KEY" "$TOKEN" | sudo python3 tests/install/full_install.py --user stranger --out DIR

It is run by .github/workflows/full-install.yml, every night and at each new release, on a fresh Ubuntu machine of
GitHub's. It types the public command in a real terminal of an ordinary account, so it runs rouh.land's own install.sh
of that minute, and answers each question the way a stranger does, mostly with Enter, the answer it recommends.

**All the way to a first reply** (Petar, 26 December 2026: "if it stops at the AI key, we don't know that it really works.
can't you give it a key so the test goes all the way to the first reply?"): it signs up with an address of its own, types
the code rouh.land really emailed there, sees its Rouh born, gives it a real Anthropic key, opens the sign-in link the
installer printed in a real browser, and asks one sum in the chat. Only the right answer in the chat, with a finished
answer of Anthropic's behind it in Rouh's own log, is a pass: an error, an empty answer or a canned line is not.

**Its money.** Before the key is typed, Rouh is put on the cheapest model it has (Saver, and Haiku for the chat), every night and background job
is switched off and its own spending limit is set to `LIMIT_USD`. rouh.land then holds 0.25 dollars of the month's 10 for
this run (rouh-land `launch/install_test.py`); with no room left the key is never typed and the result says so. While the
key is in use the log is added up every few seconds, and at `STOP_USD` Rouh is stopped on the spot. It is stopped the
moment the test ends either way.

**Its secrets**, the key and the token for rouh.land, come on standard input, one a line: never an argument, a file or the
environment. Everything written or printed goes through `clean`, and at the end every file in DIR is searched for them.

**What a failure means.** `stopped` says when it is no fault of the install: "cap" (this month's money), "provider"
(Anthropic is not answering) or "key" (Anthropic refuses the test's own key). None of them is a pass.

DIR gets result.json (what the launch room reads, by way of the branch install-checks), install.log and pictures.
The exit code is 0 only when every step passed. Standard library, and Playwright for the page.
"""
from __future__ import annotations

import argparse
import json
import os
import pty
import random
import re
import secrets
import select
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

#: The public command, as rouh.land shows it, with one thing added: a name of its own, which rouh.land leaves out of
#: its count of installers taken (rouh-land `launch/counting.py`, 26 December 2026), because a test is not a person.
#: What it gets is the same file everybody gets.
UA = "Mozilla/5.0 (compatible; RouhInstallTestBot/1.0; +https://rouh.land/)"
PUBLIC = f"curl -fsSL -A '{UA}' https://rouh.land/install.sh | sh"
STOPS_AT = "one AI reply in the chat: no plan for the agents, no phone, no second day"
LAND = "https://rouh.land/launch/install-test"
#: Left out of every launch number (rouh-land `launch.room.TESTS`), and deleted with its Rouh after each run.
EMAIL = "creator+install-test@rouhmail.com"
#: Rouh's own limit for the day, and where this test stops Rouh itself. Both under the 0.25 rouh.land holds for a run,
#: because an answer already on its way is only counted when it ends.
LIMIT_USD, STOP_USD = 0.15, 0.18
BROWSER, KEY, REPLY = "The first page, in a browser", "The AI key", "The first AI reply"

#: The headings the installer prints, as patterns, and the step each one begins, in the words the launch room shows.
HEADINGS = [
    ("Checking this server", "Check the server"),
    ("Installing what is missing", "Install what is missing"),
    ("Checking what rouh\\.land hands out", "Check the signatures"),
    ("Installing Docker", "Install Docker"),
    ("Getting Rouh's updater", "Get the updater"),
    (r"Is this machine just for Rouh\?", "The question about this machine"),
    ("Starting Rouh", "Download and start Rouh"),
    (r"A new Rouh, or yours brought back\?", "Setup opens"),
    (r"What kind of Rouh do you want\?", "Setup, first question"),
    ("About you", "Setup asks for your details"),
    ("Check your email", "The emailed code"),
    ("Your Rouh is born!", "The account and the birth"),
    (r"Give .{1,80} a brain\s*$", KEY),
    ("Run Rouh's agents on a plan", "The question about a plan"),
    ("Rouh is ready", "Setup finishes"),
]
#: What each question on the way is answered with, Enter unless `Stranger` says otherwise. The last one is the link.
QUESTIONS = {r"Go on\? \[Y/n\] ": "", r"Just for Rouh\? \[y/N\] ": "", r"press Enter to keep these: ": "", r"New or bring back\? \[N/b\] ": "",
             r"Press Enter to go on with a Connected Rouh\. ": "", r"Connected or Independent\? \[C/i\] ": "",
             r"First name: ": "first", r"Last name \([^)]*\): ": "Install", r"Email: ": EMAIL, r"Your time zone \[[^\]]*\]: ": "",
             r"Password \(hidden\): ": "password", r"The same password again \(hidden\): ": "password", r"Code: ": "code",
             r"Nickname \([^)]*\): ": "", r"Anthropic or OpenAI\? \[A/o\] ": "company", r"Your Anthropic key \(hidden\): ": "key",
             r"Connect a plan now\? \[[^\]]*\] ": "plan", r"Use my API key for agents\? \[y/N\] ": "y",
             r"Choose a new address of your own [^\n]*\? \[y/N\] ": "", r"Did you move one here\? \[y/N\] ": ""}
#: The one-time link it ends with, on the Rouh's own address. The other ending, an SSH tunnel, is a failure here.
LINK = re.compile(r"signs you in once[^\n]*\n\s*(https://\S+)\s*\n")
TUNNEL = "Open Rouh from your own computer: first, in a terminal there"
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\r")


class Failed(Exception):
    pass


class Stopped(Failed):
    """It could not go on, through no fault of the install. `why` is cap, provider or key."""

    def __init__(self, why: str, said: str):
        super().__init__(said)
        self.why = why


HIDE: list[str] = []


def clean(text: str) -> str:
    """Text with this test's secrets out of it, and any one-time link."""
    for word in HIDE:
        text = text.replace(word, "(hidden)")
    text = re.sub(r"sk-ant-[\w-]+", "(hidden)", text)
    return re.sub(r"(https?://[^\s/]+/)[^\s\"']*[A-Za-z0-9_-]{16,}[^\s\"']*", r"\1(one-time link)", text)


def leaks(out: Path) -> list[str]:
    """The files that hold a secret, or a piece of one, which are deleted: nothing in DIR may."""
    pieces = {w[i:i + 16].encode() for w in HIDE if len(w) >= 16 for i in range(len(w) - 15) if w[i:i + 16] != "sk-ant-api03-"}
    bad = []
    for f in sorted(p for p in out.rglob("*") if p.is_file()):
        data = f.read_bytes()
        if any(p in data for p in pieces):
            bad.append(f.name)
            f.unlink()
    return bad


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


def install(command: list[str], steps: Steps, out: Path, limit: float, quiet: float, answer, end=None) -> str:
    """The command in a terminal of its own, each question answered by `answer`, to the link it ends with (or the
    question `end`). All it said, which goes to install.log cleaned."""
    pid, fd = pty.fork()
    if pid == 0:
        os.environ["TERM"] = "xterm"
        os.execvp(command[0], command)
    said, answered, seen, asked, began, last = "", 0, set(), set(), time.time(), time.time()
    raw = b""
    done, linked = False, 0.0
    try:
        while not done:
            if linked and time.time() - linked > 60:
                break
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
            said = ANSI.sub("", raw.decode("utf-8", "replace"))
            for words, name in HEADINGS:
                # A heading is a line of its own; the plan printed before the first question names some too.
                if name not in seen and re.search(r"(?m)^\s*" + words, said):
                    seen.add(name)
                    steps.begin(name)
            if end and re.search(end + r"$", said[answered:]):
                done = True
            elif LINK.search(said):         # it is let finish what it says after it
                linked = linked or time.time()
            elif TUNNEL in said:
                raise Failed("the new Rouh's own web address did not answer, so it offered an SSH tunnel instead")
            for q, what in () if done or linked else QUESTIONS.items():
                if re.search(r"(?:^|\n)[^\n]*" + q + r"$", said[answered:]):
                    if q in asked:
                        raise Failed(f"it asked the same thing again: {tail(said[answered:])}")
                    asked.add(q)
                    words = answer(what)
                    if "hidden" in q:
                        time.sleep(1.5)     # it stops showing what is typed just after it asks
                    answered = len(said)
                    os.write(fd, words.encode() + b"\n")
                    last = time.time()
                    break
    finally:
        (out / "install.log").write_text(clean(said), encoding="utf-8")
        try:
            if end and done:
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
    if not (done or linked):
        raise Failed(f"it ended before setup was finished: {tail(said)}")
    return said


def tail(said: str) -> str:
    """The reason in what was said: the installer's own refusal when there is one, else its last lines."""
    why = re.findall(r"Rouh is not installed:\s*(.+)", said)
    lines = [" ".join(x.split()) for x in said.splitlines() if x.strip()]
    return (why[-1] if why else " / ".join(lines[-3:]))[:400]


def as_user(user: str, *command: str, timeout: float = 180, given: str = "") -> subprocess.CompletedProcess:
    """`given` is its standard input: `sudo -i` rewrites an argument with a $ or a new line in it."""
    return subprocess.run(["sudo", "-iu", user, *command], capture_output=True, text=True, timeout=timeout, input=given)


def container(user: str, service: str) -> str:
    ps = as_user(user, "docker", "ps", "-q", "--filter", f"label=com.docker.compose.service={service}")
    got = ps.stdout.split()
    if len(got) != 1:
        raise Failed(f"Rouh's {service} is not running for the account that installed it: {tail(ps.stdout + ps.stderr) or 'no container'}")
    return got[0]


def in_rouh(user: str, code: str) -> dict:
    """A few lines run inside the new Rouh, for what a person would set on its pages. The last line is JSON."""
    r = as_user(user, "docker", "exec", "-i", "-w", "/code", container(user, "core"), "python", "manage.py", "shell", given=code)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        raise Failed(f"the new Rouh could not be made cheap for the test: {tail(r.stdout + r.stderr)}") from None


FRUGAL = """
import json
from rouh import code_update, lean, modeldefaults, spending_limit, tenancy
from rouh.web import firstrun
org, by = str(firstrun.the_owner().org_id), "the install test"
modeldefaults.put_mode(org, "saver", by=by)
# In a release from before 26 December 2026 Saver does not reach a chat answered by Claude Code, which takes the Smart tier's model.
modeldefaults.put_auto(org, False, "tiers", by=by)
modeldefaults.put_tier(org, "smart", model="claude-haiku-4-5", by=by)
lean.set_preset("installed", by=by, org_id=org, confirm=True)     # a new Rouh takes no other choice before this one
off = [i.id for i in lean.ITEMS if i.kind == "job" and "off" in i.modes]
for one in [o for o in off if lean.runs(o, org)]:
    lean.set_choice(one, "off", by=by, org_id=org)
# "Ride along" starts a run of Claude Code, paid by the key, in a new Rouh's first minutes when a release is newer than its base.
code_update.set_mode(tenancy.Tenancy().identity_of(str(firstrun.the_owner().pk)), "press")
held = spending_limit.put(org, daily=LIMIT, monthly=LIMIT, at_limit="stop")
print(json.dumps({"limit": held["daily"], "stops": held["at_limit"], "still_on": [o for o in off if lean.runs(o, org)] + ([] if code_update.mode() == "press" else ["updates"])}))
"""
#: The model the chat will be answered on, asked before a word is sent.
MODEL = """
import json
from rouh import freechat, modeldefaults, tenancy
from rouh.config import config
from rouh.web import firstrun
# The running Rouh was given the key while it ran, which a process started beside it does not see: here only that there is one.
object.__setattr__(config, "anthropic_api_key", config.anthropic_api_key or "given")
me = str(firstrun.the_owner().pk)
with tenancy.speaking(tenancy.Tenancy().identity_of(me)):
    now = modeldefaults.Now()
    print(json.dumps({"model": freechat.defaults(me)["model"], "org": now.org, "smart": now.tier("smart")[:3], "keys": [k for k, v in now.keys.items() if v]}))
"""
#: Anthropic's own addresses (docs: "IP addresses"), for `--break reply`.
ANTHROPIC = "160.79.104.0/23"


def cut_off() -> None:
    """`--break reply`: the new Rouh cannot reach Anthropic any more, and this machine still can. What Rouh then says in
    the chat, an error of its own, must not pass, and it must not be called Anthropic's fault."""
    for where in ("DOCKER-USER", "FORWARD"):
        subprocess.run(["iptables", "-I", where, "-d", ANTHROPIC, "-j", "REJECT"], check=True, timeout=30)


def frugal(user: str) -> None:
    got = in_rouh(user, FRUGAL.replace("LIMIT", str(LIMIT_USD)))
    if got.get("limit") != LIMIT_USD or got.get("stops") != "stop" or got.get("still_on"):
        raise Failed(f"the new Rouh did not keep the test's spending limit: {got}")


CHAT = "chat, by Claude Code"
#: What Claude Code used, from the transcripts it writes as it goes, at Rouh's own list prices. An administrator's chat is
#: answered by it, also on an API key, and Rouh's log has an answer only once it is over, or not at all before 26 December 2026.
CLAUDE = """
import glob, json, os, sys
from datetime import datetime
sys.path.insert(0, "/code")
from rouh import costs
seen, dear = {}, []
base = os.path.expanduser("~/.claude/projects")
def shut(e):
    if not isinstance(e, FileNotFoundError):        # none yet is none spent; one that cannot be read is not
        raise e
for root, dirs, files in os.walk(base, onerror=shut):
    for f in files:
        if not f.endswith(".jsonl"):
            continue
        for line in open(os.path.join(root, f), errors="replace"):
            try:
                r = json.loads(line)
                m = r["message"]
                if r["type"] == "assistant" and m["usage"] and m["model"] != "<synthetic>":
                    seen[m["id"]] = (r["timestamp"], m)
            except (ValueError, KeyError, TypeError):
                pass
out = []
for at, m in seen.values():
    u, usd = m["usage"], costs.cost_of(m["usage"], m["model"])
    if usd is None:
        sys.exit("no price for " + m["model"])
    out.append({"purpose": "CHAT", "model": m["model"], "status": "ok", "http_status": 200, "done": True, "error": "", "usd": usd,
                "read": sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                "wrote": int(u.get("output_tokens") or 0), "at": datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()})
print(json.dumps(out))
"""


def claude_calls(user: str) -> list[dict]:
    r = as_user(user, "docker", "exec", "-i", "-w", "/code", container(user, "worker"), "python", "-", given=CLAUDE.replace("CHAT", CHAT))
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        raise Failed(f"what Claude Code spent could not be read: {tail(r.stdout + r.stderr)}") from None


def calls(user: str) -> list[dict]:
    """Every request made of a model with the key: the ones in Rouh's own log, and Claude Code's, each once. An answer of
    Claude Code's is in up to three places: its transcript as it goes, the turn's cost when it is over (small calls of its
    own included), and, since 26 December 2026 (`rouh/claude_code_paid.py`), a row of the log. The dearest of them counts."""
    ours, its = logged(user), claude_calls(user)
    rows = sum(c["usd"] for c in ours if c["endpoint"] == "claude-code")
    ours = [c for c in ours if c["endpoint"] != "claude-code"]
    turns = float(in_database(user, "select coalesce(sum(cost), 0) from spend")) - sum(c["usd"] for c in ours if c["purpose"] == "turn")
    beside = max(rows, turns) - sum(c["usd"] for c in its)
    if beside > 0.000001:
        its.append({"purpose": "Claude Code's own small calls", "model": "claude", "status": "ok", "http_status": 200, "done": True,
                    "error": "", "read": 0, "wrote": 0, "usd": beside, "at": 0})
    return ours + its


def in_database(user: str, sql: str) -> str:
    return as_user(user, "docker", "exec", "-i", container(user, "postgres"), "sh",
                   given=f'psql -U "$POSTGRES_USER" -d "${{POSTGRES_DB:-$POSTGRES_USER}}" -Atc "{sql}"\n').stdout.strip()


def logged(user: str) -> list[dict]:
    """Rouh's own log of model requests, read straight from its database."""
    sql = ("select coalesce(json_agg(r order by id), '[]') from (select id, purpose, endpoint, model, status, http_status, finished_at is not null as done, "
           "input_tokens + cache_read_tokens + cache_write_tokens as read, output_tokens as wrote, coalesce(cost_usd, 0)::float as usd, "
           "started_at as at, left(error, 200) as error from llm_requests) r")
    got = in_database(user, sql)
    try:
        return json.loads(got)
    except ValueError:
        raise Failed("what the new Rouh spent could not be read from its database") from None


def stop_rouh(user: str) -> None:
    """Every part that could ask a model, stopped at once. Its database stays, to add up what it spent."""
    for service in ("core", "worker"):
        ids = as_user(user, "docker", "ps", "-aq", "--filter", f"label=com.docker.compose.service={service}").stdout.split()
        if ids:
            as_user(user, "docker", "update", "--restart=no", *ids)
            as_user(user, "docker", "kill", *ids)


class Meter:
    """Adds up what the new Rouh spends while the key is in use, and stops it at `STOP_USD`, or when that cannot be read."""

    def __init__(self, user: str) -> None:
        self.user, self.over, self.end = user, "", threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def watch(self) -> None:
        missed = 0
        while not self.end.wait(3):
            try:
                spent, missed = sum(c["usd"] for c in calls(self.user)), 0
            except Exception:  # noqa: BLE001 - a money check that cannot look is one that stops
                spent, missed = 0.0, missed + 1
            if spent >= STOP_USD or missed >= 5:
                self.over = f"it was stopped at ${spent:.3f}" if spent else "it was stopped, because what it spends could not be read"
                stop_rouh(self.user)
                return


def land(token: str, do: str, **more) -> dict:
    """rouh.land's side of this test (rouh-land `launch/install_test.py`)."""
    req = urllib.request.Request(LAND, json.dumps({"do": do, **more}).encode(), {
        "Content-Type": "application/json", "Authorization": f"Bearer {token}", "User-Agent": UA})
    for again in (3, 10, 0):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            why = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
            time.sleep(again)
    raise Failed(f"rouh.land did not answer the test itself ({do}): {why}")


def provider(key: str) -> tuple[str, str]:
    """Whether Anthropic answers this key right now, asked past Rouh: ("", "") when it does, so the fault is ours."""
    body = {"model": "claude-haiku-4-5", "max_tokens": 1, "messages": [{"role": "user", "content": "OK"}]}
    said = ""
    for wait in (5, 15, 0):
        try:
            urllib.request.urlopen(urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps(body).encode(), {
                "Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}), timeout=60).read()
            return "", ""
        except urllib.error.HTTPError as e:
            said = " ".join(e.read(600).decode("utf-8", "replace").split())
            if e.code != 429 and e.code < 500:
                return "key", f"Anthropic says {e.code}: {said}"
            said = f"Anthropic says {e.code}: {said}"
        except OSError as e:
            said = f"Anthropic cannot be reached: {type(e).__name__}"
        time.sleep(wait)
    return "provider", said


class Stranger:
    """Who answers: a person with a name, a password and a mailbox of their own, and an Anthropic key."""

    def __init__(self, a, steps: Steps, key: str, token: str) -> None:
        self.a, self.steps, self.key, self.token = a, steps, key, token
        self.password = "Aa7!" + secrets.token_urlsafe(18)
        HIDE.append(self.password)
        self.meter = Meter(a.user)
        self.money: dict = {}
        self.given = False      # whether the new Rouh was handed the key
        self.first_question = 0

    def __call__(self, what: str) -> str:
        return getattr(self, "say_" + what, lambda: what)()

    def say_first(self) -> str:
        self.first_question = round(time.time() - self.steps.began)
        self.steps.begin(BROWSER)
        first_page(self.a.user, self.a.out, self.a.chrome)
        self.steps.begin("Your details are taken")
        return "Test"

    def say_password(self) -> str:
        return self.password

    def say_code(self) -> str:
        end = time.time() + 240
        while time.time() < end:
            got = land(self.token, "code").get("code")
            if got:
                return got
            time.sleep(4)
        raise Failed("rouh.land's email with the code did not arrive in 4 minutes")

    def say_company(self) -> str:
        frugal(self.a.user)
        return ""

    def say_key(self) -> str:
        self.money = land(self.token, "reserve", run=self.a.run)
        if self.money.get("go") is not True:
            raise Stopped("cap", f"this month's AI money for the test is used up: ${self.money.get('month', 0):.2f} of ${self.money.get('of', 0):.0f}")
        self.given = True
        self.meter.thread.start()
        return self.key[:-6] + "AAAAAA" if self.a.broken == "key" else self.key

    def say_plan(self) -> str:
        return "3"


#: How often Enter was pressed before the first message went: 2 or more means that Rouh did not take it at once.
PRESSED = [0]


def first_reply(url: str, out: Path, chrome: str, patience: float = 1) -> str:
    """The one-time link in a real browser, one sum asked in the chat, and the right answer to it. What Rouh said.
    `patience` makes each wait that much longer, for a slow machine (mac_install.py)."""
    a, b = random.randint(120, 480), random.randint(120, 480)
    ask, want = f"What is {a} plus {b}? Answer with only the number.", str(a + b)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 1280, "height": 900})
        pg.set_default_timeout(30000 * patience)
        try:
            pg.goto(url, timeout=60000 * patience)
            box, end = pg.locator("#input"), time.time() + 60 * patience
            while not (box.count() and box.is_visible()):
                if time.time() > end:
                    raise Failed(f"the sign-in link did not lead to the chat; it showed: {' '.join(pg.inner_text('body').split())[:200]}")
                if "/setup/" in pg.url:     # how freely it may act, and a voice: Continue, and Skip for now
                    go = pg.locator("button[type=submit]:visible, a:visible:has-text('Skip for now')")
                    if go.count():
                        go.last.click()
                pg.wait_for_timeout(1500)
            pg.screenshot(path=str(out / "chat-first.png"))
            box.click()
            box.fill(ask)
            PRESSED[0] = 1
            box.press("Enter")
            # Seen once in six runs (51954157034): the message was not sent and its words stayed in the box. A person presses again,
            # so the test does too, and the result says how often (`enter_pressed`).
            for _ in range(8):
                pg.wait_for_timeout(2500)
                if ask not in (box.input_value() if box.evaluate("e => 'value' in e") else box.inner_text()):
                    break
                PRESSED[0] += 1
                box.press("Enter")
            words, end = "", time.time() + 150 * patience
            while time.time() < end:
                new = pg.locator(".turn.assistant:not(.typing):not(.partial) > .turn-body").all_inner_texts()
                words = " ".join(" ".join(new).split())
                if re.search(rf"\b{want}\b", words):
                    return words[:200]
                pg.wait_for_timeout(1000)
            shown = " ".join(pg.inner_text("#transcript").split())[-300:] if pg.locator("#transcript").count() else ""
            raise Failed(f"no AI reply to a sum in the chat. It showed: {words[:300] or shown or 'nothing'}")
        except Failed:
            raise
        except Exception as e:  # noqa: BLE001 - whatever the browser says is the answer
            raise Failed(f"the chat could not be used: {type(e).__name__}: {str(e).splitlines()[0][:200]}") from None
        finally:
            pg.screenshot(path=str(out / "chat.png"))
            br.close()


def first_page(user: str, out: Path, chrome: str) -> None:
    r = as_user(user, "docker", "exec", "-w", "/code", container(user, "core"), "python", "manage.py", "setup_link")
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
    print(clean(r.stdout[-6000:]), flush=True)
    if r.returncode:
        # Its mark for a problem is a cross in a terminal and [no] anywhere else (deploy/linux/common.py).
        bad = [" ".join(x.split())[:200] for x in re.findall(r"(?m)^\s*(?:\u2717|\[no\])\s*(.+)$", ANSI.sub("", r.stdout))]
        raise Failed("rouh doctor says to fix: " + ("; ".join(bad) or tail(r.stdout + r.stderr))[:400])
    return r.stdout


def add_up(user: str, wait: float = 40) -> list[dict]:
    """What it spent, once nothing is on its way any more."""
    end, got = time.time() + wait, calls(user)
    while time.time() < end:
        time.sleep(4)
        now = calls(user)
        if len(now) == len(got) and all(c["done"] for c in now):
            return now
        got = now
    return got


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--user", default="stranger")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--chrome", default="/usr/bin/google-chrome")
    ap.add_argument("--minutes", type=float, default=45, help="how long the install may take")
    ap.add_argument("--run", default=f"by-hand-{int(time.time())}", help="this run's name in the month's sum")
    ap.add_argument("--break", dest="broken", choices=["", "key", "reply"], default="", help="fail on purpose at an AI step, to prove that it is seen")
    ap.add_argument("--command", help="instead of the public one and only to the first question, for a check of this script")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    key, token = ("", "") if a.command else (sys.stdin.readline().strip(), sys.stdin.readline().strip())
    HIDE.extend(x for x in (key, token) if x)
    steps, said, why, stopped, reply_seconds, reply = Steps(), "", "", "", 0, ""
    you = Stranger(a, steps, key, token)
    spent: list[dict] | None = None
    steps.begin("Start the installer")
    try:
        if a.command:
            said = install(["sh", "-c", a.command], steps, a.out, a.minutes * 60, 15 * 60, lambda what: "", end="First name: ")
            you.first_question = round(time.time() - steps.began)
        else:
            if not (key.startswith("sk-ant-") and token):
                raise Failed("the test was not given its key and token")
            land(token, "clear")        # what a run that was cut off left behind
            said = install(["sudo", "-iu", a.user, "sh", "-c", PUBLIC], steps, a.out, a.minutes * 60, 15 * 60, you)
            link = LINK.search(said).group(1)
            steps.begin(REPLY)
            if a.broken == "reply":
                cut_off()
            asked = in_rouh(a.user, MODEL)
            model = asked["model"]
            print("the chat will be answered by", asked)
            if "haiku" not in model:
                raise Failed(f"the chat would be answered by {model}, not by the cheapest model, so nothing was asked ({asked})")
            reply = first_reply(link, a.out, a.chrome)
            reply_seconds = round(time.time() - steps.began)
            # A chat answered by Claude Code, or by the API: never the title of the chat or another small call beside it.
            if not any(c["purpose"] in (CHAT, "turn") and c["status"] == "ok" and c["wrote"] > 0 and c["at"] > steps.rows[-1]["at"]
                       for c in add_up(a.user)):
                raise Failed("the chat showed the answer, but Rouh's log has no finished answer of Anthropic's for it")
            steps.begin("Rouh's own check (rouh doctor)")
            doctor(a.user)
        steps.end()
    except Exception as e:  # noqa: BLE001 - every way it can end is a result
        why = str(e) if isinstance(e, Failed) else f"{type(e).__name__}: {e}"
        stopped = e.why if isinstance(e, Stopped) else ""
        if not (a.out / "install.log").exists() or not said:
            said = (a.out / "install.log").read_text(encoding="utf-8") if (a.out / "install.log").exists() else ""
        steps.end(False)
    you.meter.end.set()
    if you.meter.over:
        why = f"{you.meter.over}. {why}".strip()
        steps.rows[-1]["ok"] = False
    failed = next((r["name"] for r in steps.rows if r["ok"] is False), "")
    if you.given:
        try:
            spent = add_up(a.user)
        except Exception as e:  # noqa: BLE001 - then the whole of what is held for the run counts
            print("what it spent could not be read:", clean(str(e)))
        if failed in (KEY, REPLY) and not stopped and not you.meter.over and a.broken != "key":
            stopped, more = provider(key)
            # Anthropic may answer again by now: what it told Rouh a minute ago counts too.
            busy = [c for c in spent or [] if c["model"].startswith("claude") and c["http_status"] in (429, 500, 502, 503, 504, 529)]
            if not stopped and busy:
                stopped, more = "provider", f"Anthropic said {busy[-1]['http_status']} to Rouh: {busy[-1]['error']}"
            why = f"{more} {why}".strip() if stopped else why
    if not a.command:
        stop_rouh(a.user)
        try:
            if spent is not None:
                you.money = land(token, "spent", run=a.run, usd=sum(c["usd"] for c in spent))
            print("cleared:", land(token, "clear"))
        except Failed as e:
            print(e)                    # the next run clears it, and the workflow does once more
    got = re.search(r"Rouh is running \(base ([^,]+), release ([^,]+),", said)
    commit = re.search(r"signed, tested commit ([0-9a-f]{10})", said)
    done = [r["name"] for r in steps.rows if r["ok"]]
    doc = {"ok": not failed, "failed_step": failed, "stopped": stopped, "said": clean(why)[:500], "reached": done[-1] if done else "",
           "install_seconds": you.first_question or None, "reply_seconds": reply_seconds or None, "reply": clean(reply), "enter_pressed": PRESSED[0] or None,
           "cost_usd": round(sum(c["usd"] for c in spent), 6) if spent is not None else None, "month_usd": you.money.get("month"),
           "model_calls": [{k: c[k] for k in ("purpose", "model", "status", "http_status", "read", "wrote", "usd")} for c in spent or []],
           "broken_on_purpose": a.broken, "seconds": round(time.time() - steps.began), "steps": steps.out(), "stops_at": STOPS_AT,
           "installer": "rouh.land's own install.sh" if not a.command else "another command",
           "base": got.group(1) if got else "", "release": got.group(2) if got else "", "commit": commit.group(1) if commit else ""}
    text = json.dumps(doc, indent=1, ensure_ascii=False)
    (a.out / "result.json").write_text(text + "\n")
    bad = leaks(a.out)
    if bad:
        doc = {"ok": False, "failed_step": "Keep the key secret", "said": f"a secret was in {', '.join(bad)}, which was deleted", "steps": steps.out() if "result.json" not in bad else []}
        text = json.dumps(doc, indent=1, ensure_ascii=False)
        (a.out / "result.json").write_text(text + "\n")
    print(text)
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
