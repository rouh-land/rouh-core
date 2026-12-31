"""CONTAINERS.md: a way into a Rouh that is broken (26 December 2026, guard/README.md "The recovery page").

Every row breaks this Rouh on purpose, the way one was or could be broken, and then gets back in as its owner
would: from a browser the size of a phone, signed in through the real forms, touching nothing on the machine.

    rescue.page       /recover with a Rouh that works: its owner signs in and nobody else does, it asks for no
                      file of Rouh's own, and a problem report is shown before it goes
    rescue.screen     a script error blacks the screen out: the dead screen says so and leads to /recover, and
                      Rouh goes back by itself to the version whose screen opened
    rescue.files      page files missing, and one from another version: Rouh makes its files whole again
    rescue.cut-off    an update stopped while its files were being put in place, as when a computer is switched
                      off: the next start finishes it
    rescue.stopped    Rouh's main process ended, then hung, then unable to start at all: /recover answers in
                      each, and Go back is pressed there
    rescue.release    a change of the data makes going back unsafe: that is said, nothing goes back, a release
                      nobody signed is refused, and a signed one is found and taken by itself
"""
from __future__ import annotations

import contextlib
import json
import shlex
import subprocess
import time

import smoke
from smoke import Failed, Stack, check, expect

CODE = "git -c safe.directory='*' -C /code"
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}
OWNER = "alex@example.com"
#: The first line of the page's own script, where a script error stops everything after it.
APP = "rouh/static/app.js"


def _ask(s: Stack, op: str, **fields) -> dict:
    """The protected core, asked in its own container: the one part no check here breaks."""
    r = s.run("guard", "python -I - <<'PY'\n"
              "import json, socket\n"
              "c = socket.socket(socket.AF_UNIX); c.settimeout(1500); c.connect('/run/guard/guard.sock')\n"
              f"c.sendall((json.dumps(json.loads({json.dumps({'op': op, **fields})!r})) + '\\n').encode())\n"
              "print(c.makefile().readline())\nPY", user="10001:10001", timeout=1600)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Failed(f"the protected core did not answer {op}: {(r.stderr or r.stdout)[-400:]}") from None


def _compose(s: Stack, *args: str) -> subprocess.CompletedProcess:
    """What happens to the containers themselves: one killed, one started."""
    return subprocess.run([*s.compose, *args], capture_output=True, text=True, timeout=300)


def _account(s: Stack, want, limit: float, why: str) -> dict:
    """The recovery page's own account of this Rouh, until `want` of it is true."""
    end, got = time.time() + limit, {}
    while time.time() < end:
        with contextlib.suppress(Failed):
            got = _ask(s, "rescue")
            if want(got):
                return got
        time.sleep(3)
    raise Failed(f"{why}: after {int(limit)} s the account was {json.dumps(got)[:1500]}; the guard said: {s.logs('guard', 40)[-1500:]}")


def _opened(s: Stack, limit: float = 600) -> dict:
    return _account(s, lambda g: (g.get("current") or {}).get("opened") and not g.get("broken") and not g.get("going"), limit,
                    "no browser of the protected core's opened Rouh's screen")


def _change(s: Stack, script: str, why: str) -> dict:
    """A commit on the code that runs, taken by the protected core's own checks; it is live, broken or not."""
    r = s.run("core", f"""set -e
rm -rf /tmp/broken && git -c safe.directory='*' clone -q /code /tmp/broken && cd /tmp/broken
{script}
git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -q -m {shlex.quote(why)} -m "Gene: screen"
{CODE} fetch -q /tmp/broken +HEAD:refs/proposals/stack-rescue
git rev-parse HEAD
""", user="10001:10001", env={"HOME": "/tmp"})
    expect(r.returncode == 0, f"the change could not be made: {(r.stderr or r.stdout)[-400:]}")
    commit = r.stdout.strip().splitlines()[-1]
    got = _ask(s, "propose", commit=commit, why=why, by="the stack test")
    expect(got.get("ok"), f"the change did not go live: {json.dumps(got)[-1200:]}")
    return got["point"]


@contextlib.contextmanager
def _phone(s: Stack, name: str):
    """A page of a browser the size of a phone; what it showed last is kept with the test's results."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_context(**PHONE).new_page()
        try:
            yield pg
        finally:
            with contextlib.suppress(Exception):
                pg.screenshot(path=str(s.out / f"rescue-{name}.png"))
            browser.close()


def _in(s: Stack, pg, limit: float = 120) -> str:
    """The owner, in on /recover by the password; the page's words. A page that does not answer yet is opened again."""
    end = time.time() + limit
    while True:
        try:
            r = pg.goto(s.url + "/recover", timeout=15000)
            if r and r.status < 500 and pg.locator("main").count():
                break
        except Exception as e:  # noqa: BLE001 - the port is changing hands
            if time.time() > end:
                raise Failed(f"/recover did not open for {int(limit)} s: {str(e)[:200]}") from None
        expect(time.time() < end, f"/recover did not open for {int(limit)} s; the core said: {s.logs('core', 30)[-900:]}")
        time.sleep(2)
    if "/recover/sign-in" in pg.url:
        pg.goto(s.url + "/recover/sign-in?with=password")
        pg.fill("#email", OWNER); pg.fill("#password", smoke.STACK_PASSWORD)
        pg.click("button:has-text('Sign in')")
        expect(pg.url.rstrip("/").endswith("/recover"), f"the owner could not sign in on the recovery page: {pg.inner_text('main')[:400]}")
    return pg.inner_text("main")


def _works(s: Stack, pg) -> None:
    """Rouh's own screen, in the phone's browser: its code ran, and a press on it is answered."""
    pg.goto(s.url + "/", timeout=60000)
    pg.wait_for_function("() => window.rouhStarted === true", timeout=60000)
    expect(pg.locator("#rouhDead").count() == 0, "Rouh's screen still says that it did not open")


@check("rescue.page")
def rescue_page(s: Stack) -> None:
    s.on_newest()
    _opened(s)
    s.manage(f"""
from django.contrib.auth import get_user_model
U = get_user_model()
if not U.objects.filter(username="blake").exists():
    U.objects.create_user(username="blake", email="blake@example.com", password={smoke.STACK_PASSWORD!r})
""")
    with _phone(s, "page") as pg:
        asked = []
        pg.on("request", lambda r: asked.append(r.url))
        for who, word in (("blake@example.com", smoke.STACK_PASSWORD), (OWNER, "not-the-password")):
            pg.goto(s.url + "/recover/sign-in?with=password")
            pg.fill("#email", who); pg.fill("#password", word)
            pg.click("button:has-text('Sign in')")
            expect("do not sign the owner" in pg.inner_text("main"), f"{who} was not turned away: {pg.inner_text('main')[:300]}")
        r = pg.request.post(s.url + "/recover/restart", form={"token": "x"}, headers={"Origin": s.url})
        expect(r.status == 403, f"a press by nobody signed in was answered {r.status}")
        # Inside Rouh's phone app there is no browser round the page: it keeps clear of the clock and the home bar
        # by itself, and every step has the way back to Rouh.
        room = {"top": 59, "bottom": 34, "left": 0, "right": 0}
        pg.context.new_cdp_session(pg).send("Emulation.setSafeAreaInsetsOverride", {"insets": room})
        for step in ("/recover/sign-in", "/recover/sign-in?with=password"):
            pg.goto(s.url + step)
            expect(pg.evaluate("document.querySelector('main').firstElementChild.getBoundingClientRect().top") >= room["top"],
                   f"{step} is drawn under the phone's clock")
            expect(pg.get_attribute("a:has-text('Back to Rouh')", "href") == "/", f"{step} has no way back to Rouh")
        words = _in(s, pg)
        expect("Rouh works" in words and any(w in words for w in ("newest version", "Update now", "not known")),
               f"the recovery page of a Rouh that works said: {words[:500]}")
        r = pg.request.post(s.url + "/recover/restart", form={"token": "x"}, headers={"Origin": s.url})
        expect(r.status == 403, f"a press without the page's own token was answered {r.status}")
        pg.click("text=Report a problem")
        pre = pg.inner_text("pre")
        expect("screen: opened" in pre and OWNER not in pre, f"what a report would say: {pre}")
        pg.fill("#words", "The stack test")
        pg.click("button:has-text('Send the report')")
        expect("The report is saved" in pg.inner_text("main"), f"the report: {pg.inner_text('main')[:300]}")
        others = [u for u in asked if "/recover" not in u]
        expect(not others, f"the recovery page asked for something else: {others[:5]}")
        expect(pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the recovery page scrolls sideways on a phone")


@check("rescue.screen")
def rescue_screen(s: Stack) -> None:
    good = _opened(s)["current"]
    with _phone(s, "screen") as pg:
        _in(s, pg)
        _change(s, f"sed -i '1i throw new Error(\"the stack test broke this screen\");' {APP}", "A change that blacks the screen out")
        s.on_newest()
        pg.goto(s.url + "/", timeout=60000)
        # Seconds when every file arrives. Where one never does (29 December 2026, a style sheet asked for as Rouh
        # had just started again), the page waits a minute, opens itself again once, and only then says it is dead
        # (`index.html`, LONGEST): the longest it may take, so the longest this waits.
        pg.wait_for_selector("#rouhDead a", timeout=135000)
        pg.screenshot(path=str(s.out / "rescue-dead-screen.png"))
        pg.click("#rouhDead a")
        words = pg.inner_text("main")
        expect(pg.url.rstrip("/").endswith("/recover") and "Rouh" in words, f"the dead screen led to {pg.url}: {words[:300]}")
        after = _account(s, lambda g: (g.get("current") or {}).get("went_back") == "auto" and g["current"].get("opened") and not g.get("going"),
                         900, "Rouh did not go back by itself")
        expect(after["current"]["label"] == good["label"], f"it went back to {after['current']}, not {good}")
        words = _in(s, pg)
        expect("Rouh went back by itself. Nothing was lost." in words and "did not open" in words, f"the recovery page after it went back: {words[:600]}")
        # Both versions are of one release here: what differs is said by the change's own title.
        expect("It also has “A change that blacks the screen out”" in words, f"the two versions are not told apart: {words[:600]}")
        s.on_newest()
        _works(s, pg)
    head = s.run("guard", f"head -1 /code/{APP}").stdout
    expect("stack test broke" not in head, "the broken script is still there")


@check("rescue.files")
def rescue_files(s: Stack) -> None:
    _opened(s)
    s.on_newest()
    r = s.run("guard", "cd /code/rouh && rm static/app/controls.js && printf 'export const x = ;' > static/app/helpers.js"
                       " && sed -i 's/id=\"briefChannels\"/id=\"ofAnotherVersion\"/' templates/rouh/index.html", user="10001:10001")
    expect(r.returncode == 0, f"the files could not be broken: {r.stderr[-300:]}")
    s.run("core", "kill -TERM $(pgrep -f 'uvicorn' | head -1)", user="10001:10001")
    time.sleep(5)
    with _phone(s, "files") as pg:
        _in(s, pg, 600)
        s.on_newest()
        _opened(s, 900)
        _works(s, pg)
    # And with Rouh running on, nothing starting again: a phone that has none of the files kept says that its screen is
    # dead, and that is enough.
    with _phone(s, "files-missing") as pg:
        s.run("guard", "cd /code/rouh && rm static/app/controls.js static/app.css", user="10001:10001")
        _in(s, pg)
        pg.goto(s.url + "/", timeout=60000)
        pg.wait_for_selector("#rouhDead a", timeout=90000)
        _account(s, lambda g: not s.run("guard", f"{CODE} status --porcelain").stdout.strip() and (g.get("current") or {}).get("opened"), 900,
                 "the missing files did not come back")
        s.on_newest()
        _works(s, pg)


@check("rescue.cut-off")
def rescue_cut_off(s: Stack) -> None:
    _opened(s)
    was = s.run("guard", f"{CODE} rev-parse HEAD").stdout.strip()
    r = s.run("core", """set -e
rm -rf /tmp/next && git -c safe.directory='*' clone -q /code /tmp/next && cd /tmp/next
printf 'next\\n' >> README.md && sed -i '1i throw new Error("half");' rouh/static/app.js && rm rouh/static/app/controls.js
git add -A && git -c user.name=Rouh -c user.email=rouh@localhost commit -q -m "The update that was cut off"
git -c safe.directory='*' -C /code fetch -q /tmp/next +HEAD:refs/proposals/stack-cut-off
git rev-parse HEAD""", user="10001:10001", env={"HOME": "/tmp"})
    expect(r.returncode == 0, f"the update could not be made: {r.stderr[-300:]}")
    new = r.stdout.strip().splitlines()[-1]
    # As the power going leaves it: the protected core's record says it was moving, some files are the new
    # version's and some the old one's, and git's own lock is still there. Nothing had time to end well.
    _compose(s, "kill", "guard", "core")
    box = _compose(s, "ps", "-aq", "guard").stdout.split()[0]
    image = subprocess.run(["docker", "inspect", "-f", "{{.Image}}", box], capture_output=True, text=True, timeout=60).stdout.strip()
    r = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "0:0", "--volumes-from", box, "--entrypoint", "bash", image, "-c", f"""set -e
python - <<'PY'
import json
p = "/guard/points.json"
d = json.load(open(p)); d["moving"] = {{"to": "{new}", "at": 1}}; open(p, "w").write(json.dumps(d))
PY
setpriv --reuid=10001 --regid=10001 --clear-groups -- bash -c "cd /code && git -c safe.directory='*' checkout -q {new} -- rouh/static/app.js README.md && rm rouh/static/app/controls.js && touch .git/index.lock"
"""], capture_output=True, text=True, timeout=120)
    _compose(s, "up", "-d", "--no-deps", "--no-recreate", "guard", "core")
    expect(r.returncode == 0, f"the half update could not be laid out: {(r.stderr or r.stdout)[-500:]}")
    with _phone(s, "cut-off") as pg:
        _in(s, pg, 600)
        s.on_newest()
        _works(s, pg)
    left = s.run("guard", f"{CODE} rev-parse HEAD; {CODE} status --porcelain; ls /code/.git/index.lock 2>/dev/null").stdout.split()
    expect(left == [was], f"the code is not whole again: {left[:6]} (was {was})")
    _opened(s)


@check("rescue.stopped")
def rescue_stopped(s: Stack) -> None:
    _opened(s)
    with _phone(s, "stopped") as pg:
        # Ended: the container brings it back, and the page is there in between and after.
        s.run("core", "kill -KILL $(pgrep -f 'uvicorn' | head -1)", user="10001:10001")
        _in(s, pg, 180)
        s.on_newest()
        _works(s, pg)
        # Hung: it holds its port and answers nothing. The rescue service sees it, and starts it again by itself.
        s.run("core", "kill -STOP $(pgrep -f 'uvicorn' | head -1)", user="10001:10001")
        began = time.time()
        time.sleep(5)
        words = _in(s, pg, 420)
        print(f"      a hung Rouh: /recover answered after {int(time.time() - began)} s: {words.splitlines()[2:3]}", flush=True)
        s.on_newest()
        _works(s, pg)
        # It cannot start at all, on this machine only: no check could have seen it.
        _opened(s)
        _change(s, "printf '\\nimport os as _o\\nif _o.path.isdir(\"/run/rouh-rescue\"):\\n    raise SystemExit(\"the stack test stops it\")\\n' >> rouh/server.py",
                "A change that stops Rouh from starting")
        time.sleep(10)
        words = _in(s, pg, 420)
        end = time.time() + 300
        while "Rouh is not running" not in words and time.time() < end:
            time.sleep(3)
            words = _in(s, pg, 60)
        expect("Rouh is not running" in words, f"the recovery page of a Rouh that cannot start said: {words[:500]}")
        pg.screenshot(path=str(s.out / "rescue-not-running.png"))
        # A photo sent to Rouh meanwhile is told that Rouh is away, never that it is too big.
        photo = pg.request.post(s.url + "/attachments/chat-none", data=b"\xff\xd8\xff" + b"0" * 4_000_000)
        expect(photo.status == 503 and photo.headers.get("retry-after"), f"a photo sent while Rouh is away was answered {photo.status}: {photo.text()[:200]}")
        pg.click("text=Go back to the last version that worked")
        expect("Your chats, tasks, files and settings stay" in pg.inner_text("main"), "going back does not say what happens to the data")
        pg.click("button:has-text('Go back')")
        _account(s, lambda g: (g.get("current") or {}).get("went_back") == "owner" and g["current"].get("opened"), 900, "going back from the phone")
        s.on_newest()
        _works(s, pg)


@check("rescue.release")
def rescue_release(s: Stack) -> None:
    import checks_updates as up

    _opened(s)
    root = s.run("core", f"{CODE} rev-list --max-parents=0 HEAD").stdout.split()[0]
    s.run("core", f"printf '{{\"commit\": \"{root}\", \"named_by\": \"the stack test\"}}\\n' > /code/.git/rouh-installed.json", user="10001:10001")
    newest = s.run("core", "ls /code/rouh/migrations | grep '^[0-9]' | sort | tail -1").stdout.strip().removesuffix(".py")

    def migration(name: str, after: str, forward: str) -> str:
        text = (f"from django.db import migrations\n\n\nclass Migration(migrations.Migration):\n    dependencies = [('rouh', {after!r})]\n"
                f"    operations = [migrations.RunSQL({forward!r}, migrations.RunSQL.noop)]\n")
        return f"printf %s {shlex.quote(text)} > rouh/migrations/{name}.py"

    _change(s, migration("9101_stack_rescue", newest, "CREATE TABLE stack_rescue (id int primary key, words text not null); "
                                                      "INSERT INTO stack_rescue VALUES (1, 'kept');"), "A table of its own")
    s.on_newest()
    _opened(s)
    _change(s, migration("9102_stack_rescue_moves", "9101_stack_rescue", "ALTER TABLE stack_rescue RENAME COLUMN words TO said;")
            + f"\nsed -i '1i throw new Error(\"the stack test broke this screen\");' {APP}", "A change of the data, and of the screen")
    got = _account(s, lambda g: g.get("broken") and (g.get("back") or {}).get("ok") is False, 900, "going back was not found unsafe")
    expect("changed how your data is kept" in got["back"]["why"], f"why it is not safe: {got['back']}")
    with _phone(s, "unsafe") as pg:
        words = _in(s, pg)
        expect("Going back is not safe now" in words and "Go back to the last version" not in words, f"the recovery page: {words[:600]}")
    # A release nobody signed is not even named.
    release = f"sed -i '1i /* mended, says the stack test */' {APP}"
    r1 = up._release(s, 1, release)
    s.run("standins", "cd /tmp/release/mac/code && cp release.json signed.json && python - <<'PY'\n"
                      "import json\nd = json.load(open('release.json'))\nd.pop('signed'); [r.pop('signed', None) for r in d['recent']]\n"
                      "json.dump(d, open('release.json', 'w'))\nPY")
    time.sleep(75)
    got = _ask(s, "rescue")
    expect(got.get("broken") and not got.get("newer") and not got.get("going"), f"a release nobody signed was taken up: {json.dumps(got)[:900]}")
    s.run("standins", "cd /tmp/release/mac/code && mv signed.json release.json")
    _account(s, lambda g: (g.get("current") or {}).get("opened") and not g.get("broken") and not g.get("going"), 2400,
             "the signed release was not taken by itself")
    s.on_newest()
    head = s.run("guard", f"head -1 /code/{APP}; {CODE} log -1 --format=%B").stdout
    expect("mended, says the stack test" in head and r1[:12] in head, f"the code that runs is not the release: {head[:600]}")
    kept = s.manage("from django.db import connection\nc = connection.cursor()\nc.execute('select said from stack_rescue')\nprint(c.fetchall())")
    expect("kept" in kept, f"the data did not stay: {kept}")
    with _phone(s, "release") as pg:
        _in(s, pg)
        _works(s, pg)


smoke.LIMIT.update({"rescue.page": 900, "rescue.screen": 2400, "rescue.files": 2700, "rescue.cut-off": 1500, "rescue.stopped": 3600, "rescue.release": 5400})
smoke.LAST.update({"rescue.page", "rescue.screen", "rescue.files", "rescue.cut-off", "rescue.stopped"})
smoke.FINAL.add("rescue.release")
