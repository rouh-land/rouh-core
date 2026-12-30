"""CONTAINERS.md: Rouh's updates (task 140, steps 140-18 and 140-19).

The stack's Rouh is made an older one: its code says it came from a release (.git/rouh-installed.json,
as a first start writes it), it gets two genes of its own - one the release does not touch, one that
changes the same line of README.md the release changes - and a stand-in for rouh.land (port 9021 of
the stand-ins, `ROUH_CODE_RELEASE_URL` and `ROUH_CODE_TARBALL` in settings.env) serves a newer release
built from that same code, as GitHub's tarball of a commit is (`git archive`, which names its commit).

    updates.press   Update to the newest Rouh, pressed on Meta, Changes: the release's files come in,
                    the gene is kept, the clashing purpose is adapted to its local title, the
                    protected core makes it an undo point, Rouh starts again, and the Rouh updates chat says so (General until 17 December 2026)
    updates.ride    Ride along, for a Connected Rouh: a second release is taken by itself at a quiet
                    moment, with no press
    updates.stuck   Your Rouh is stuck: while the update waits behind a change it cannot take, Meta,
                    Changes names it, counts what waits behind it and the security fixes among them,
                    and offers Unstuck from the protected core (checked at that check's stop)

    updates.cut-off    the machine goes off as an update starts, while it is checked and while its files are put in
                       place: this Rouh is whole on one version after each, and a newer release, published in
                       between, comes in by itself
    updates.repair     a release marked as a repair, in what is signed, is taken at the next look, on a day that
                       has had its update
    updates.urgent     an urgent release, made as GitHub makes it, on such a day: the repair on main comes in, and the
                       feature that landed before it does not
    updates.phone      Update now on /recover, from a phone, on such a day: it is cut off half way and goes on by itself

Every update is a run of its own (19 November 2026, `code_update.start_run`), which drives the walk
with its tools `update_status`, `update_step` and `update_done` (rouh/worker_mcp.py). The stack's
Claude Code is the stand-in (tests/stack/fake-claude), which cannot follow a brief, so `_drive`
does what the run's model would: it calls those very tools in the worker, as the run, by its id.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import shutil
import time
from pathlib import Path

import smoke
from smoke import Failed, Stack, check, expect

CODE = "git -c safe.directory='*' -C /code"
SERVE = "/tmp/release"
_DONE: dict = {}
# Every change a release carries is checked as every change of Rouh's code is, before the protected
# core takes it (rouh/codechanges.py checks_refuse, from b1ac16f7 on 28 November 2026), and one of
# those checks is that every file it adds or changes belongs to a gene (rouh/genes/owners.json). A
# real release's files always do, as land.sh holds main to it; so the stand-in's releases put theirs
# where a gene owns them: the stack test's own folder (test-worlds), beside three.js (screen), and
# Rouh's test helpers (test-worlds). Under docs/ and as rouh/stack_access.py they belonged to no gene,
# and every update was refused: "docs/stack-exact-one.md belongs to no gene".
_OWN = "tests/stack/updates"
_VENDORED = "rouh/static/three/stackvendor.min.js"
_ACCESS = "rouh/testing/stack_access.py"


def _browser(s: Stack, phase: str, expected: list[str] | None = None) -> None:
    """The update button and its visible result, in Chromium driven over Playwright MCP.

    Sign in through the real form, never by a cookie or a function inside the page. The
    transcript and screenshot are kept with the container proof on both platforms.
    """
    from pathlib import Path
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        executable = p.chromium.executable_path

    transcript = []
    updates_chat = _updates_chat(s) if phase != "press" else ""
    async def drive():
        params = StdioServerParameters(command=os.environ.get("STACK_PLAYWRIGHT_MCP", "playwright-mcp"),
                                       args=["--headless", "--isolated", "--browser=chromium", "--executable-path=" + executable])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                async def call(name, **args):
                    result = await session.call_tool(name, args)
                    text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
                    transcript.append(name + "\n" + text)
                    expect(not result.is_error and "### Error" not in text, "Playwright MCP: " + text[-1200:])
                    return text

                await call("browser_navigate", url=s.url + "/login")
                await call("browser_type", target="#email", text="alex@example.com")
                await call("browser_click", target="#continueBtn")
                page = await call("browser_snapshot")
                email_link = "Check your email" in page
                if email_link:
                    await call("browser_click", target="text=Can't get the email?")
                await call("browser_type", target="#password", text=smoke.STACK_PASSWORD)
                await call("browser_click", target="button:text-is('Sign in with password')" if email_link
                           else "button:text-is('Sign in')")
                await call("browser_navigate", url=s.url + "/anatomy/meta/changes")
                # The whole page on a busy runner takes longer than the five seconds the tool waits by itself.
                await call("browser_run_code_unsafe", code="async (page) => page.getByText('How new releases come')"
                                                           ".first().waitFor({timeout: 60000})")
                if phase == "press":
                    await call("browser_click", target="summary:text-is('Every change since this Rouh was installed')")
                    record = await call("browser_snapshot", target="#changesBody")
                    for words in ("Exact master change one", "Exact master change two", "Stack release 1", "Not taken yet"):
                        expect(words in record, "the ledger before pressing Update did not show " + words)
                    await call("browser_click", target="button:text-is('Update to the newest Rouh')")
                else:
                    await call("browser_click", target="summary:text-is('Every change since this Rouh was installed')")
                    record = await call("browser_snapshot", target="#changesBody")
                    for words in expected or []:
                        expect(words in record, "the visible update record did not show " + words)
                    shot = Path.cwd() / ".playwright-mcp" / ("updates-" + phase + ".png")
                    await call("browser_take_screenshot", filename=str(shot), scale="css")
                    shutil.copyfile(shot, s.out / shot.name)
                    await call("browser_navigate", url=s.url + "/?chat=" + updates_chat)
                    await call("browser_wait_for", time=3)
                    general = await call("browser_snapshot")
                    result_words = "needs a frontier model" if phase in ("frontier-wait", "stuck") else "Adapted for this Rouh:"
                    expect("Rouh's update:" in general and result_words in general,
                           "the Rouh updates chat did not visibly explain the update's result")
    try:
        asyncio.run(drive())
    except BaseException as exc:
        def reason(e):
            return "; ".join(reason(c) for c in e.exceptions) if isinstance(e, BaseExceptionGroup) else str(e)
        raise Failed("Playwright MCP: " + reason(exc)[-1200:]) from None
    finally:
        Path(s.out / ("updates-" + phase + "-mcp.txt")).write_text("\n\n".join(transcript))


#: Signs a stand-in release with the stack test's own key (ROUH_CODE_RELEASE_KEY in settings.env); nothing but
#: this test believes it.
SIGN = """
import hashlib, sys
sys.path.insert(0, "/code/rouh")
import release_signature
def sign(row, database=False, repair=""):
    row["number"] = "0.0.%d" % (row["version"] % 1000000)
    row["signed"] = release_signature.sign_ed25519({"kind": release_signature.KIND, "format": 1, "commit": row["commit"], "number": row["number"],
        "since": "", "live_since": row["live_since"], "signed_at": row["released_at"], "notes": row["notes"], "database": database, "settings": False, "repair": repair},
        hashlib.sha256(b"rouh stack test releases").digest(), "installation")
    return row
"""


def _release(s: Stack, n: int, script: str, repair: str = "", ends: str = "", pick: str = "") -> str:
    """A release built in the stand-ins from this Rouh's first commit (n=1) or the release before,
    served at standins:9021; its commit. `ends` is the last lines of its commit, and `pick` shell that says
    in $sha what is released when it is not that commit."""
    extra = '-m "Security: closes an access hole"' if n == 3 else f'-m "{ends}"' if ends else ''
    r = s.run("standins", f"""set -e
cd /tmp
if [ ! -d rel ]; then
  git clone -q /tmp/git/rouh-core.git rel
  cd rel && git checkout -q -B release "$(git rev-list --max-parents=0 HEAD)" && cd ..
fi
cd rel
{script}
git add -A
git -c user.name=Rouh -c user.email=rouh@localhost commit -q -m "Stack release {n}" {extra}
sha=$(git rev-parse HEAD)
{pick}
git -C /tmp/git/rouh-core.git fetch -q /tmp/rel +HEAD:refs/heads/main
mkdir -p {SERVE}/mac/code {SERVE}/tarball
git archive --format=tar.gz --prefix=rouh-core-$sha/ $sha > {SERVE}/tarball/$sha
python - "$sha" <<'PY'
{SIGN}
import json, sys, os
sha = sys.argv[1]
path = "{SERVE}/mac/code/release.json"
old = json.load(open(path)) if os.path.exists(path) else {{"recent": []}}
row = {{"commit": sha, "version": 20261112000000 + {n}, "released_at": "2026-11-{10 + n}T03:00:00Z",
       "live_since": "2026-11-{9 + n}T03:00:00Z", "notes": ["Stack release {n}"]}}
sign(row, repair={repair!r})
json.dump({{"ok": True, **row, "recent": [row] + old.get("recent", [])}}, open(path, "w"))
PY
if ! (exec 3<>/dev/tcp/127.0.0.1/9021) 2>/dev/null; then
  nohup python3 -m http.server 9021 --directory {SERVE} >/tmp/release-server.log 2>&1 &
  sleep 1
fi
echo "$sha"
""", timeout=180)
    if r.returncode:
        raise Failed(f"the stand-in release {n} could not be made: {(r.stderr or r.stdout)[-600:]}")
    return r.stdout.strip().splitlines()[-1]


def _again(fn, limit: float = 300):
    """fn(), tried again while Rouh is starting again (an update or a gene going live restarts it)."""
    end = time.time() + limit
    while True:
        try:
            return fn()
        except (OSError, ValueError, Failed) as e:
            if time.time() > end:
                raise Failed(f"Rouh did not answer for {int(limit)} s: {e}") from None
            time.sleep(5)


def _updates(s: Stack, look: bool = False) -> dict:
    def one():
        code, body, _ = s.get("/api/settings/updates" + ("?look=1" if look else ""))
        if code in (502, 503, 504):
            raise OSError(f"it answered {code}")
        expect(code == 200, f"/api/settings/updates answered {code}: {body[:300]}")
        return json.loads(body)
    return _again(one)


def _post_again(s: Stack, path: str, body: dict) -> dict:
    from checks_nightly import _post

    return _again(lambda: _post(s, path, body))


def _until_updated(s: Stack, want: str, limit: float, why: str) -> dict:
    end = time.time() + limit
    last: dict = {}
    while time.time() < end:
        try:
            last = _updates(s)
        except (Failed, OSError, ValueError):
            time.sleep(3)
            continue
        if (last.get("current") or {}).get("commit") == want and not last.get("pending") and not last.get("busy"):
            return last
        if (last.get("last") or {}).get("ok") is False and (last["last"].get("release") == want) and not last.get("busy") and not last.get("pending"):
            raise Failed(f"{why}: it did not update: {last['last'].get('said')}; waiting: "
                         + json.dumps([r for r in (last.get("ledger") or {}).get("changes", [])
                                       if r.get("status") not in ("copied", "adapted")])[-2400:])
        time.sleep(3)
    raise Failed(f"{why}: still {json.dumps({k: last.get(k) for k in ('current', 'busy', 'pending', 'last', 'why_not', 'ride')})[:900]}; "
                 f"the guard said: {s.logs('guard', 40)[-900:]}")


def _tool(s: Stack, run: str, name: str, args: dict | None = None) -> str:
    """One of the update run's tools, called in the worker as that run (ONE_RUN), through
    rouh/worker_mcp.py itself."""
    program = ("import json, sys\nsys.path.insert(0, '/code/rouh')\nimport worker_mcp as w\n"
               f"text, failed = w.update({name!r}, json.loads({json.dumps(args or {})!r}))\n"
               "print(json.dumps({'text': text, 'failed': failed}))\n")
    r = s.run("worker", "python3 -I - <<'PY'\n" + program + "PY", user="10001", env={"ONE_RUN": run}, timeout=180)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])["text"]
    except (ValueError, IndexError, KeyError):
        return f"the tool could not be called: {(r.stderr or r.stdout)[-400:]}"


def _drive(s: Stack, why: str, limit: float = 1800) -> str:
    """The update's run, driven as its model would: update_status, and update_step whenever it says
    Next: Call update_step, until it says the update is over, then update_done. The run's id."""
    end = time.time() + limit
    run = ""

    def going() -> str:
        try:
            got = _updates(s).get("run") or {}
        except Failed:
            return ""
        # Only a run that is going: the card keeps showing the last one after it said it was over.
        return str(got.get("id") or "") if got.get("going") else ""

    while time.time() < end and not run:
        run = going()
        if not run:
            time.sleep(2)
    expect(run, f"{why}: no run was started for the update")
    said = ""
    while time.time() < end:
        said = _tool(s, run, "update_status")
        if "This run is not updating Rouh" in said:
            # The card named another run for a moment (on arm64, 21 December 2026, the one before the update's
            # own): look again for the update's run rather than ask this one until the time is up.
            run = going() or run
        elif "Next: Call update_step" in said:
            _tool(s, run, "update_step")
        elif "The update is over" in said:
            outcome = "updated" if "outcome updated" in said else "stopped"
            done = _tool(s, run, "update_done", {"outcome": outcome, "said": said[:600]})
            expect("Kept" in done, f"{why}: update_done was not kept: {done}")
            return run
        time.sleep(2)
    raise Failed(f"{why}: the run {run} was still going: {said[-600:]}")


#: Where Rouh says how an update went: the standing chat "Rouh updates" since 17 December 2026, when
#: General went (`code_update` says it in `conversations.standing("updates", ...)`); General before.
_UPDATES_CHAT = "conversations.STANDING + 'updates'"


def _updates_chat(s: Stack) -> str:
    """The id of the chat Rouh's updates are said in, or "conversation" (General) on an older Rouh."""
    out = s.manage(f"""
from rouh import conversations
from rouh.models.memory import AppState
print("chat=" + (AppState.objects.filter(key={_UPDATES_CHAT}).values_list("value", flat=True).first() or "conversation"))
""")
    found = re.findall(r"chat=(\S+)", out)
    return found[-1] if found else "conversation"


def _general_says(s: Stack, words: str, limit: float = 600) -> str:
    """The newest message with `words` in the chat Rouh's updates are said in (`_updates_chat`). It is said once a
    browser has opened the screen on the new version, which is a minute or more after Rouh answers."""
    end = time.time() + limit
    while time.time() < end:
        chat = _updates_chat(s)
        out = s.manage(f"""
from rouh.models.memory import TranscriptMessage
from rouh.models.objects import ChatMessage
said = [m.content for m in TranscriptMessage.objects.filter(session_id={chat!r}, content__contains={words!r}).order_by("-id")[:1]]
said += [m.body for m in ChatMessage.objects.filter(chat_id={chat!r}, body__contains={words!r}).order_by("-seq")[:1]]
print(said[0][:2000] if said else "")
""").strip()
        if out:
            return out
        time.sleep(5)
    raise Failed(f"Rouh's updates chat never said {words!r}")


def _claude_plan(s: Stack, on: bool) -> None:
    """The worker's stand-in Claude Code signed in on its made-up plan, or out of it (one/tests/fake_claude.py,
    `auth`): an update's adapting job is asked there and nowhere else (Petar, 28 December 2026)."""
    mark = "$HOME/.claude/.fake-signed-in"
    r = s.run("worker", f"mkdir -p $HOME/.claude && touch {mark}" if on else f"rm -f {mark}",
              user="10001:10001", env={"HOME": "/home/rouh"})
    expect(r.returncode == 0, f"the stand-in Claude Code's sign-in: {(r.stderr or r.stdout)[-300:]}")
    # The first run's Anthropic key put Claude Code on that key, which no plan is: signing in takes it off
    # (`one/claude_signin.only`), and signing out here puts it back as the first run left it.
    said = s.manage("import asyncio\nfrom rouh import claude_plan\nfrom rouh.web import claude_signin\n"
                    f"asyncio.run(claude_signin._ask('api_key', timeout=30, on={not on}))\n"
                    "print('PLAN', asyncio.run(claude_plan.know(force=True)))")
    expect(f"PLAN {on}" in said, f"Claude Code's sign-in, asked for {on}: {said[-300:]}")


def _adapted_on_plan(s: Stack) -> None:
    """Every question the adapting job asked went to the owner's plan, at $0, and none to a paid key."""
    asked = s.manage("from rouh.models import LLMRequest\nprint('ASKED', sorted({(r.endpoint, float(r.cost_usd or 0)) "
                     "for r in LLMRequest.objects.filter(purpose='code_adapt')}))")
    expect("ASKED [('claude_code', 0.0)]" in asked, f"the adapting job was not asked on the plan alone: {asked[-400:]}")


def _older(s: Stack, more: str = "") -> str:
    """This Rouh made an older one with two genes of its own; the release it came from. `more` commits
    further genes of its own in the same clone, so they pass the protected core's checks with these two."""
    # The check before (guard.undo) may have just put other code in place, and Rouh be starting
    # again on it: let it settle first.
    s.on_newest()
    root = s.run("core", f"{CODE} rev-list --max-parents=0 HEAD").stdout.split()[0]
    came_from = root
    r = s.run("core", f"""set -e
printf '{{"commit": "{came_from}", "named_by": "the stack test"}}\\n' > /code/.git/rouh-installed.json
rm -rf /tmp/genes && git -c safe.directory='*' clone -q /code /tmp/genes && cd /tmp/genes
mkdir -p docs && printf 'A gene of this Rouh own.\\n' > docs/stack-gene.md && git add -A
git -c user.name=Rouh -c user.email=rouh@localhost commit -q -m "A gene of its own" -m "Gene: stack-keep"
sed -i '1s/.*/# Rouh (this Rouh own words)/' README.md && git add -A
git -c user.name=Rouh -c user.email=rouh@localhost commit -q -m "Its own words at the top" -m "Gene: stack-clash"
{more}
{CODE} fetch -q /tmp/genes +HEAD:refs/proposals/stack-genes
{CODE} rev-parse refs/proposals/stack-genes
""", user="10001:10001", env={"HOME": "/tmp"})
    expect(r.returncode == 0, f"the genes could not be made: {(r.stderr or r.stdout)[-400:]}")
    genes = r.stdout.strip().splitlines()[-1]
    got = _again(lambda: s.manage(f"""
from rouh import guardface
print(guardface.ask("propose", commit={genes!r}, why="the stack test's two genes", by="the stack test", timeout=1800.0))
""", timeout=1900), 180)
    expect("'ok': True" in got, f"the genes did not go live: {got[-600:]}")
    # Rouh starts again on them once the answers in progress are over.
    s.on_newest()
    return came_from


def _press(s: Stack) -> None:
    came_from = _older(s)
    _post_again(s, "/api/settings/updates/mode", {"mode": "press"})
    before = _updates(s)
    expect((before.get("current") or {}).get("commit") == came_from, f"this Rouh does not say it came from the old release: {before.get('current')}")
    r1 = _release(s, 1, f"mkdir -p {_OWN}\n"
                        f"printf 'Exact one.\\n' > {_OWN}/exact-one.md\n"
                        # A vendored library as three.js is: one line of 300 KB, copied whole, never as text.
                        "python -c \"import random;r=random.Random(7);print('export const v=' + repr(''.join(r.choice('abcdef0123456789') for _ in range(300000))) + ';', end='')\" > " + _VENDORED + "\n"
                        "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Exact master change one'\n"
                        f"printf 'Exact two.\\n' > {_OWN}/exact-two.md\n"
                        "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Exact master change two'\n"
                        f"printf 'New in release 1.\\n' > {_OWN}/release-1.md\n"
                        "sed -i '1s/.*/# Rouh (release 1 words)/' README.md")
    seen = _updates(s, look=True)
    expect((seen.get("newest") or {}).get("commit") == r1, f"the newest release is not the stand-in's: {seen.get('newest')} {seen.get('check_error')}")
    expect(not seen.get("up_to_date") and "Stack release 1" in (seen.get("whats_new") or []),
           f"it does not say what is new: {seen.get('whats_new')}")
    expect(not seen.get("why_not"), f"it says it cannot update: {seen.get('why_not')}")
    expect((seen.get("ledger") or {}).get("waiting") == 3,
           f"released changes are missing before the press: {seen.get('ledger')}")
    _browser(s, "press")
    _claude_plan(s, True)
    _drive(s, "the pressed update")
    after = _until_updated(s, r1, 1800, "the pressed update")
    s.on_newest()
    files = s.run("core", f"cat /code/{_OWN}/release-1.md /code/docs/stack-gene.md; head -4 /code/README.md").stdout
    expect("New in release 1" in files, f"the release's file is not in the code: {files}")
    vendored = _VENDORED
    ours = s.run("core", f"sha256sum /code/{vendored}").stdout.split()[:1]
    theirs = s.run("standins", f"git -C /tmp/rel show {r1}:{vendored} | sha256sum").stdout.split()[:1]
    expect(ours and ours == theirs, f"the one-line library did not arrive byte for byte: {ours} {theirs}")
    expect("A gene of this Rouh own" in files, f"the gene of its own was lost: {files}")
    expect("this Rouh own words" in files and "Release 1 words, fitted" in files,
           f"the master change was not adapted while keeping the local title: {files}")
    ledger = after.get("ledger") or {}
    expect((ledger.get("counts") or {}).get("copied") == 2, f"the two exact changes are not recorded: {ledger}")
    expect((ledger.get("counts") or {}).get("adapted") == 1, f"the adapted change is not in the ledger: {ledger}")
    _adapted_on_plan(s)
    said = _general_says(s, "Rouh's update:")
    expect("1 adapted" in said and "0 waiting" in said, f"the Rouh updates chat does not report the adaptation: {said}")
    _browser(s, "copied-and-adapted", ["Copied exactly", "Adapted for this Rouh", "Stack release 1"])
    points = s.manage("from rouh import guardface\nprint(guardface.ask('status')['code']['point'])")
    expect("Rouh's update" in points, f"the update is not the undo point that runs: {points[-400:]}")


@check("updates.press")
def updates_press(s: Stack) -> None:
    if "press" in _DONE:
        if _DONE["press"]:
            raise Failed(_DONE["press"])
        return
    try:
        _press(s)
        _DONE["press"] = ""
    except Exception as e:  # noqa: BLE001
        _DONE["press"] = str(e)[:900]
        raise


@check("updates.ride")
def updates_ride(s: Stack) -> None:
    if "ride" in _DONE:
        if _DONE["ride"]:
            raise Failed(_DONE["ride"])
        return
    updates_press(s)
    # Ride along is for a Connected Rouh: the stack's first run chose On its own, which asks nobody.
    s.manage("""
from rouh import relay
from rouh.web import firstrun
firstrun._save(relay.owner(), connected=True)
""")
    try:
        # Two commits, so that enough released ones are there for updates.history-rewrite after it.
        r2 = _release(s, 2, f"printf 'Exact three.\\n' > {_OWN}/exact-three.md\n"
                            "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Exact master change three'\n"
                            f"printf 'New in release 2.\\n' > {_OWN}/release-2.md")
        _post_again(s, "/api/settings/updates/mode", {"mode": "ride"})
        _drive(s, "riding along")
        after = _until_updated(s, r2, 1800, "riding along")
        expect((after.get("last") or {}).get("by") == "riding along", f"it was not the ride along: {after.get('last')}")
        s.on_newest()
        files = s.run("core", f"cat /code/{_OWN}/release-2.md; head -1 /code/README.md").stdout
        expect("New in release 2" in files and "this Rouh own words" in files, f"after the ride along: {files}")
        _general_says(s, "copied exactly")
        _DONE["ride"] = ""
    except Exception as exc:
        _DONE["ride"] = str(exc)[:900]
        raise
    finally:
        s.manage("""
from rouh import relay
from rouh.web import firstrun
firstrun._save(relay.owner(), connected=False)
""")


#: The newest of Rouh's own migrations in the code under test. The two migrations below build on it, so
#: one Rouh adds later never leaves them a second leaf beside it (the check failed from 12 November
#: 2026, when 0249 came after the 0248 they used to name, task 187).
_NEWEST_MIGRATION = sorted(p.stem for p in (Path(__file__).resolve().parents[2] / "rouh" / "migrations").glob("[0-9][0-9][0-9][0-9]_*.py"))[-1]


# At the very end, before only import.existing (which stops this stack): these change the code that
# runs, which the Creator's checks and Put back, among the last, read as theirs.
def _local_gene() -> str:
    """The commands that commit local code and schema in a clone of this Rouh's code."""
    migration = ("from django.db import migrations\nclass Migration(migrations.Migration):\n"
                 " dependencies=[('rouh'," + repr(_NEWEST_MIGRATION) + ")]\n"
                 " operations=[migrations.RunSQL('CREATE TABLE update_memory_local (id integer PRIMARY KEY, body text, local_word text)',"
                 "'DROP TABLE update_memory_local')]\n")
    files = {_ACCESS: "GREETING='local greeting'\ndef allowed(name): return True\n",
             "rouh/migrations/9000_local_update_memory.py": migration}
    program = "import json\nfrom pathlib import Path\nfiles=json.loads(" + repr(json.dumps(files)) + ")\n"
    program += "for n,v in files.items(): Path(n).write_text(v)\n"
    # One of the release's own migrations, changed here in a word: since 28 December 2026 a table of its own beside the
    # release's migrations fits with no model (`code_evolution.own_schema`), and only a Rouh whose migrations differ
    # from shared main's still has a database change fitted by a frontier model, which is what is checked.
    program += ("p=Path('rouh/migrations/" + _NEWEST_MIGRATION + ".py')\n"
                "p.write_text(p.read_text()+'\\n# This Rouh has this one changed.\\n')\n")
    return ("python - <<'PY'\n" + program + "PY\ngit add -A\n"
            "git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Local memory schema and greeting'\n")


def _local_sensitive(s: Stack) -> None:
    """Local code and schema, made as a normal gene through this Rouh's protected core."""
    r = s.run("core", "set -e\nrm -rf /tmp/update-local\ngit -c safe.directory='*' clone -q /code /tmp/update-local\n"
                     "cd /tmp/update-local\n" + _local_gene()
                     + CODE + " fetch -q /tmp/update-local +HEAD:refs/proposals/update-local\n"
                     + CODE + " rev-parse refs/proposals/update-local", user="10001:10001", timeout=120)
    expect(r.returncode == 0, f"the local sensitive fixtures could not be committed: {r.stderr[-500:]}")
    sha = r.stdout.strip().splitlines()[-1]
    result = _again(lambda: s.manage("from rouh import guardface\nprint(guardface.ask('propose',commit=" + repr(sha)
                                    + ",why='local memory schema and greeting',timeout=1800))", timeout=1900))
    expect("'ok': True" in result, f"the local schema gene did not pass: {result[-700:]}")
    s.on_newest()


def _local_memory(s: Stack) -> None:
    """What is kept in the local schema, which the database update must leave as it was."""
    _again(lambda: s.manage("from django.db import connection\nwith connection.cursor() as c: "
                            "c.execute(\"INSERT INTO update_memory_local VALUES (1,'memory one','local one'),(2,'memory two','local two') ON CONFLICT DO NOTHING\")"))


@check("updates.security-database-frontier")
def updates_sensitive(s: Stack) -> None:
    # Once only, as press and ride: updates.history-rewrite builds on it, and a second pass would
    # make its local gene, its migration and release 3 again.
    if "sensitive" in _DONE:
        if _DONE["sensitive"]:
            raise Failed(_DONE["sensitive"])
        return
    try:
        _sensitive(s)
        _DONE["sensitive"] = ""
    except Exception as e:  # noqa: BLE001
        _DONE["sensitive"] = str(e)[:900]
        raise
    finally:
        _claude_plan(s, False)


def _updated_once(s: Stack) -> None:
    """A Rouh that has taken one release, on a stack that is not the one updates.press and updates.ride
    are checked on (smoke.PARTS): what the security and database changes start from, without the
    clash and the ride along, which that other part checks."""
    came_from = _older(s, _local_gene())
    _post_again(s, "/api/settings/updates/mode", {"mode": "press"})
    before = _updates(s)
    expect((before.get("current") or {}).get("commit") == came_from, f"this Rouh does not say it came from the old release: {before.get('current')}")
    r1 = _release(s, 1, f"mkdir -p {_OWN}\nprintf 'New before release 1.\\n' > {_OWN}/release-0.md\n"
                        "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Stack release 0'\n"
                        f"printf 'New in release 1.\\n' > {_OWN}/release-1.md")
    _updates(s, look=True)
    _post_again(s, "/api/settings/updates/now", {})
    _drive(s, "the first update")
    _until_updated(s, r1, 1800, "the first update")
    s.on_newest()


def _full_history(s: Stack) -> None:
    """Older installations retain complete Git history. Their durable ledger is sufficient;
    removing the snapshot marker must not restore the old "updated with git" block."""
    s.run("core", "rm /code/.git/rouh-installed.json", user="10001:10001")
    full = _updates(s)
    expect(full.get("how") == "history" and full.get("up_to_date"),
           f"the full-history installation lost its accepted boundary: {full.get('current')}")
    _post_again(s, "/api/settings/updates/mode", {"mode": "press"})


def _sensitive(s: Stack) -> None:
    alone = s.part == "updates-sensitive"
    _claude_plan(s, True)
    _updated_once(s) if alone else updates_ride(s)
    _full_history(s)
    if not alone:
        _local_sensitive(s)
    _local_memory(s)
    # Three independent purposes: an ordinary adapted change, security, and database work.
    # A cheaper model must be refused for all three before any request is sent.
    s.manage("from rouh import modeldefaults,relay\no=relay.owner().org_id\n"
             "modeldefaults.put(o,'auto',on=False,box='uses',by='stack')\n"
             "modeldefaults.put(o,'code_adapt',tier='cheaper',by='stack')\n"
             "modeldefaults.put(o,'code_adapt',lock=True,by='stack')")
    r3 = _release(s, 3, "printf \"GREETING='master greeting'\\ndef allowed(name): return name == 'owner'\\n\" > " + _ACCESS)
    # The newest migration is found when it runs, not named: a name such as 0255_permission_gates
    # in the release's text made Rouh rightly treat it as a security change (code_evolution.SENSITIVE),
    # which this database-only release is not (16 November 2026, task 187, step 187-03).
    migration = ("import pathlib\nfrom django.db import migrations\nclass Migration(migrations.Migration):\n"
                 " dependencies=[('rouh',sorted(p.stem for p in pathlib.Path(__file__).parent.glob('[0-9][0-9][0-9][0-9]_*.py') if p.stem<'9000')[-1])]\n"
                 " operations=[migrations.RunSQL('CREATE TABLE IF NOT EXISTS update_memory "
                 "(id integer PRIMARY KEY, body text); ALTER TABLE update_memory ADD COLUMN source text',"
                 "'ALTER TABLE update_memory DROP COLUMN source')]\n")
    r4 = _release(s, 4, "printf %s " + shlex.quote(migration) + " > rouh/migrations/9001_master_update.py")
    r5 = _release(s, 5, "printf 'Master improved naming again.\\n' >> README.md")
    _post_again(s, "/api/settings/updates/now", {})
    _drive(s, "the cheaper model's update")
    result = _updates(s)
    rows = {r["master"]: r for r in result["ledger"]["changes"]}
    expect(rows[r3]["status"] == "waiting" and "frontier model" in rows[r3]["reason"],
           f"weaker model was not refused for the security change: {rows[r3]}")
    # Changes come in strictly in order (19 November 2026): the database change and the README line
    # after it wait for the security change, rather than come in around it, so this Rouh never runs
    # a mix of code that never ran anywhere. Until then release 5 went in by git around the two.
    for later in (r4, r5):
        expect(rows[later]["status"] == "depends" and "in order" in (rows[later].get("reason") or ""),
               f"a change after the waiting one did not wait for it: {rows[later]}")
    expect(((result.get("last") or {}).get("stopped_at") or {}).get("master") == r3,
           f"the update does not say where it stopped: {result.get('last')}")
    # Your Rouh is stuck (task 98, gap G20): the sign names the change, counts what waits and the security
    # fixes among them, and the protected core offers Unstuck. The press itself is the owner's only.
    _browser(s, "frontier-wait", ["Not taken yet", "needs a frontier model", "Urgent security update"])
    try:
        stuck = result.get("stuck") or {}
        expect((stuck.get("where") or {}).get("master") == r3 and stuck["where"].get("behind") == 2
               and stuck["where"].get("security", 0) >= 1 and stuck.get("can") and not stuck.get("why_not"),
               f"the stuck sign's facts are wrong: {stuck}")
        _browser(s, "stuck", ["Your Rouh is stuck", "security fix", "Unstuck"])
        _DONE["stuck"] = ""
    except Failed as exc:
        _DONE["stuck"] = str(exc)[:900]
    s.manage("from rouh import modeldefaults,relay\no=relay.owner().org_id\n"
             "modeldefaults.put(o,'code_adapt',tier='smart',by='stack')")
    _post_again(s, "/api/settings/updates/now", {})
    _drive(s, "security and database adaptation", 2700)
    after = _until_updated(s, r5, 2700, "security and database adaptation")
    rows = {r["master"]: r for r in after["ledger"]["changes"]}
    expect(rows[r3]["status"] == rows[r4]["status"] == "adapted",
           f"the sensitive changes were not adapted: security {rows[r3]}, database {rows[r4]}")
    expect(rows[r5]["status"] in ("copied", "adapted"), f"the README line did not come in after them: {rows[r5]}")
    values = _again(lambda: s.manage("from django.db import connection\nwith connection.cursor() as c:\n"
                                    " c.execute('SELECT body,local_word,source FROM update_memory_local ORDER BY id')\n print(c.fetchall())"))
    expect("memory one" in values and "local one" in values and "memory two" in values, f"memory lost: {values}")
    records = s.py("guard", "from pathlib import Path\nimport json\n"
                  "rows=[json.loads(p.read_text()) for p in Path('/guard/database-updates').glob('*/outcome.json')]\n"
                  "print(json.dumps([r for r in rows if r.get('applied')]))").stdout
    expect('"rehearsal": true' in records and '"private_copy_removed": true' in records
           and '"running_code_compatible": true' in records
           and '"verified_after_application": true' in records
           and '"preserved": true' in records and '"before": 2' in records,
           f"no protected backup, rehearsal or counts: {records[-1000:]}")
    copies = s.py("guard", "from pathlib import Path\nprint(list(Path('/guard').glob('rehearsal-*')))").stdout
    expect(copies.strip() == "[]", f"the private real-data copy was not removed: {copies}")
    _adapted_on_plan(s)
    _general_says(s, "Adapted for this Rouh:")      # said once the screen has opened on it
    _browser(s, "security-and-database", ["Adapted for this Rouh", "Stack release 3", "Stack release 4"])


@check("updates.stuck")
def updates_stuck(s: Stack) -> None:
    """Read where updates.security-database-frontier, which runs just before, stood at its stop."""
    if "stuck" not in _DONE:
        raise Failed("updates.security-database-frontier did not reach the stop where this Rouh is stuck")
    if _DONE["stuck"]:
        raise Failed(_DONE["stuck"])


@check("updates.history-rewrite")
def updates_rewrite(s: Stack) -> None:
    """Shared main's history rewritten (task 98, step 98-26: a real name out of every public commit),
    every released commit with a new id and the map published on history-map: the next update follows
    it, rather than stopping at "not a continuation of shared main"."""
    if s.part == "updates":
        updates_ride(s)
        _full_history(s)
    else:
        updates_sensitive(s)
    r = s.run("standins", """set -e
cd /tmp/rel
git rev-list --reverse HEAD > /tmp/before
FILTER_BRANCH_SQUELCH_WARNING=1 git -c user.name=Rouh -c user.email=rouh@localhost filter-branch -f \
  --msg-filter 'sed "s/^Stack release/Stack Release/; s/^Exact master/Exact Master/"' HEAD >/dev/null 2>&1
git rev-list --reverse HEAD > /tmp/after
(echo "old new"; paste -d' ' /tmp/before /tmp/after) > /tmp/commit-map
git -C /tmp/git/rouh-core.git fetch -q /tmp/rel +HEAD:refs/heads/main
rm -rf /tmp/map && git init -q -b history-map /tmp/map && cp /tmp/commit-map /tmp/map/commit-map
git -C /tmp/map add commit-map && git -C /tmp/map -c user.name=Rouh -c user.email=rouh@localhost commit -qm "The map"
git -C /tmp/git/rouh-core.git fetch -q /tmp/map +history-map:refs/heads/history-map
cat /tmp/commit-map
""", timeout=300)
    expect(r.returncode == 0, f"shared main could not be rewritten: {(r.stderr or r.stdout)[-600:]}")
    moved = {old: new for old, _, new in (line.partition(" ") for line in r.stdout.strip().splitlines()[1:]) if old != new}
    expect(len(moved) >= 5, f"the rewrite gave too few commits new ids: {moved}")
    r6 = _release(s, 6, f"printf 'After the rewrite.\\n' > {_OWN}/release-6.md")
    _post_again(s, "/api/settings/updates/now", {})
    _drive(s, "the update after the rewrite")
    after = _until_updated(s, r6, 1800, "the update after the rewrite")
    s.on_newest()
    rows = {row["master"]: row for row in after["ledger"]["changes"]}
    expect(not set(moved) & set(rows), f"the ledger still names old ids: {sorted(set(moved) & set(rows))}")
    expect(set(moved.values()) & set(rows), f"the ledger does not name the new ids: {sorted(rows)}")
    expect(rows.get(r6, {}).get("status") == "copied", f"the change after the rewrite was not copied: {rows.get(r6)}")
    files = s.run("core", f"cat /code/{_OWN}/release-6.md").stdout
    expect("After the rewrite" in files, f"the release after the rewrite is not in the code: {files}")
    said = s.manage("from rouh import code_evolution as e\nprint(e.ledger().get('history_rewritten'))")
    expect("'to'" in said, f"the ledger does not say it followed the rewrite: {said[-300:]}")


def _code(s: Stack) -> tuple[str, str]:
    """The commit the code is on, and whatever is not as that commit has it."""
    out = s.run("guard", f"{CODE} rev-parse HEAD; {CODE} status --porcelain; ls /code/.git/*.lock 2>/dev/null; true").stdout.split("\n", 1)
    return out[0].strip(), out[1].strip()


def _power_cut(s: Stack) -> None:
    """The machine goes off, and is switched on again: nothing had time to end well."""
    from checks_rescue import _compose

    _compose(s, "kill", "guard", "core", "worker")
    time.sleep(3)
    r = _compose(s, "up", "-d", "--no-deps", "--no-recreate", "guard", "core", "worker")
    expect(r.returncode == 0, f"the stack did not come up again: {r.stderr[-400:]}")


def _run_going(s: Stack, why: str, limit: float = 900, other: str = "") -> str:
    """The update's run, started by Rouh itself; not `other`, the one that was cut off."""
    end, got = time.time() + limit, {}
    while time.time() < end:
        got = _updates(s)
        run = got.get("run") or {}
        if run.get("going") and run.get("id") != other:
            return str(run["id"])
        time.sleep(3)
    raise Failed(f"{why}: no run was started: " + json.dumps({k: got.get(k) for k in ("run", "last", "current", "pending", "why_not", "mode")})[:1200])


def _riding(s: Stack, on: bool) -> None:
    s.manage(f"""
from rouh import relay
from rouh.web import firstrun
firstrun._save(relay.owner(), connected={on})
""")


@check("updates.cut-off")
def updates_cut_off(s: Stack) -> None:
    from checks_rescue import _opened

    _updated_once(s) if s.part == "updates-cut-off" else updates_rewrite(s)
    s.on_newest()
    _opened(s)
    was = _code(s)[0]
    _riding(s, True)
    _release(s, 7, f"printf 'Exact seven.\\n' > {_OWN}/exact-seven.md\n"
                   "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'Exact master change seven'\n"
                   f"printf 'New in release 7.\\n' > {_OWN}/release-7.md")
    _post_again(s, "/api/settings/updates/mode", {"mode": "ride"})

    # 1. As the update starts.
    run = _run_going(s, "riding along to release 7")
    _power_cut(s)
    s.on_newest()
    expect(_code(s) == (was, ""), f"cut off as it started, the code is not whole: {_code(s)}")

    # 2. While the protected core checks the prepared release. Nobody presses anything: it goes on by itself.
    run = _run_going(s, "after the first cut", other=run)
    end = time.time() + 900
    while time.time() < end and not _updates(s).get("pending"):
        if "Next: Call update_step" in _tool(s, run, "update_status"):
            _tool(s, run, "update_step")
        time.sleep(0.5)
    expect(_updates(s).get("pending"), "the update was never handed to the protected core")
    _power_cut(s)
    s.on_newest()
    expect(_code(s) == (was, ""), f"cut off while it was checked, the code is not whole: {_code(s)}")

    # A newer release comes out meanwhile, and 3. everything of the protected core is ended while that one's files are put in place.
    r8 = _release(s, 8, f"printf 'New in release 8.\\n' > {_OWN}/release-8.md")
    s.run("guard", """cat > /tmp/cut.py <<'PY'
import json, os, signal, time
while True:
    try:
        m = json.load(open("/guard/points.json")).get("moving")
    except (OSError, ValueError):
        m = None
    if m:
        # Said once and whole: this goes round again until the container itself is gone, and one that ended
        # while the note was being written anew left it empty.
        if not os.path.exists("/guard/stack-cut"):
            with open("/guard/stack-cut.new", "w") as f:
                f.write(m["to"])
            os.rename("/guard/stack-cut.new", "/guard/stack-cut")
        os.kill(-1, signal.SIGKILL)
    time.sleep(0.002)
PY
nohup setsid python -I /tmp/cut.py >/dev/null 2>&1 &""", user="0")
    # The run may be cut off once more by that; whichever run Rouh starts is driven, as its model would.
    end = time.time() + 2400
    while time.time() < end:
        try:
            _drive(s, "the newer release after the cuts", 600)
        except Failed as exc:
            print(f"      driving goes on: {str(exc)[:200]}", flush=True)
        if (_updates(s).get("current") or {}).get("commit") == r8:
            break
        time.sleep(3)
    after = _until_updated(s, r8, 1200, "the newer release after the cuts")
    s.on_newest()
    _opened(s, 900)
    cut = s.run("guard", "cat /guard/stack-cut && rm /guard/stack-cut").stdout.strip()
    expect(re.fullmatch("[0-9a-f]{40}", cut), "the files were never being put in place while it was watched")
    expect((after.get("last") or {}).get("by") != "a press" and _code(s)[1] == "", f"after the cuts: {after.get('last')} {_code(s)}")
    files = s.run("core", f"cat /code/{_OWN}/exact-seven.md /code/{_OWN}/release-7.md /code/{_OWN}/release-8.md; head -1 /code/README.md").stdout
    expect(all(w in files for w in ("Exact seven", "New in release 7", "New in release 8", "this Rouh own words")), f"the release is not whole: {files}")
    _DONE["cut-off"] = r8


def _day_used(s: Stack) -> None:
    """This Rouh rides along, and has had today's update."""
    if "cut-off" not in _DONE:
        raise Failed("updates.cut-off, which this starts from, did not pass")
    # As Rouh's own user: written by root, the record could not be read by Rouh, which then began a new one.
    s.manage("import os, time\nos.setgid(10001); os.setuid(10001)\nfrom rouh import code_update as u\nu._change(auto_at=time.time())")
    _riding(s, True)


@check("updates.repair")
def updates_repair(s: Stack) -> None:
    _day_used(s)
    _release(s, 9, f"printf 'New in release 9.\\n' > {_OWN}/release-9.md")
    time.sleep(75)
    got = _updates(s)
    expect(not (got.get("run") or {}).get("going") and (got.get("current") or {}).get("commit") == _DONE["cut-off"],
           f"an ordinary release was taken on a day that had its update: {got.get('run')} {got.get('current')}")
    r10 = _release(s, 10, f"printf 'New in release 10.\\n' > {_OWN}/release-10.md", repair="Mends a screen that stays black.")
    _drive(s, "the repair")
    _until_updated(s, r10, 1200, "the repair")
    s.on_newest()
    _DONE["repair"] = r10


#: What deploy/container/urgent_release.py does at GitHub: the last release with only the repair on it, tied to main.
_URGENT = """sha=$(python - "$out" <<'PY'
import subprocess, sys
sys.path.insert(0, "/code")
from rouh import urgent_release as ur
out, main = sys.argv[1], ur._out(".", "rev-parse", "HEAD")
repairs = ur.wanted(".", out, main)
assert len(repairs) == 1 and not ur.why_not(".", repairs[0]), (repairs, [ur.why_not(".", c) for c in repairs])
made = ur.build(".", out, repairs)
tied = ur.link(".", main, out, made)
assert not ur.refused(".", out, tied, made), ur.refused(".", out, tied, made)
subprocess.run(["git", "reset", "-q", "--hard", tied], check=True)
print(made)
PY
)"""


@check("updates.urgent")
def updates_urgent(s: Stack) -> None:
    _day_used(s)
    s.on_newest()
    mends = "Mends a list that opens empty."
    urgent = _release(s, 11, f"out=$(git rev-parse HEAD)\nprintf 'A feature that waits.\\n' > {_OWN}/feature-11.md\n"
                             "git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -qm 'A feature that waits'\n"
                             "printf 'MENDED = 11\\n' > rouh/testing/stack_urgent.py", repair=mends, ends="Release-urgent: " + mends, pick=_URGENT)
    _drive(s, "the urgent release")
    _until_updated(s, urgent, 1200, "the urgent release")
    s.on_newest()
    got = s.run("core", f"cat /code/rouh/testing/stack_urgent.py; ls /code/{_OWN}").stdout
    expect("MENDED = 11" in got, f"the repair is not in the code: {got}")
    expect("feature-11.md" not in got, f"a feature that waits came in with the repair: {got}")


@check("updates.phone")
def updates_phone(s: Stack) -> None:
    from checks_rescue import _account, _compose, _in, _opened, _phone, _works

    _day_used(s)
    s.on_newest()
    _opened(s, 900)
    r12 = _release(s, 12, f"printf 'New in release 12.\\n' > {_OWN}/release-12.md")
    with _phone(s, "update") as pg:
        end = time.time() + 400
        while "A newer version, Rouh 0.0.12" not in _in(s, pg):
            expect(time.time() < end, f"/recover does not offer the newer release: {pg.inner_text('main')[:500]}")
            time.sleep(5)
        pg.click("a:has-text('Update now')")
        expect("Your chats, tasks, files and settings stay" in pg.inner_text("main"), "updating does not say what happens to the data")
        pg.click("button:has-text('Update now')")
        words = _in(s, pg)
        expect("Started" in words and "You can close it" in words, f"/recover does not say how the update goes: {words[:500]}")
        pg.screenshot(path=str(s.out / "rescue-updating.png"))
        time.sleep(20)
        _compose(s, "kill", "guard")
        _compose(s, "up", "-d", "--no-deps", "--no-recreate", "guard")
        _account(s, lambda g: r12 in s.run("guard", f"{CODE} log -5 --format=%B").stdout and (g.get("current") or {}).get("opened")
                 and not g.get("going"), 2400, "the update pressed on the phone did not go on after it was cut off")
        s.on_newest()
        _in(s, pg)
        _works(s, pg)
    # The ordinary release after an urgent one brings what waited, on top of the repair.
    got = s.run("core", f"cat /code/{_OWN}/release-12.md /code/{_OWN}/feature-11.md /code/rouh/testing/stack_urgent.py").stdout
    expect(all(w in got for w in ("New in release 12", "A feature that waits", "MENDED = 11")), f"release 12 is not whole in the code: {got}")


smoke.FINAL.update({"updates.press", "updates.ride", "updates.security-database-frontier", "updates.stuck",
                    "updates.history-rewrite", "updates.cut-off", "updates.repair", "updates.urgent", "updates.phone"})
smoke.LIMIT.update({"updates.press": 3600, "updates.ride": 2700, "updates.security-database-frontier": 5400,
                    "updates.history-rewrite": 2700, "updates.cut-off": 5400, "updates.repair": 2400, "updates.urgent": 2400, "updates.phone": 3600})
