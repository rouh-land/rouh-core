"""Screenshot comparisons: the one committed browser suite in this repository.

Petar asked for it on 5 October 2026, before app.js was split into modules and
its files given content-hashed names, so that a refactor which is meant to
change nothing can be shown to have changed nothing. Every other proof here is
still a live drive over Playwright MCP (AGENTS.md); this suite is the exception
because what it guards is "the screens look exactly as they did", and that is a
question only a stored picture can answer.

    ./e2e.sh visual                   compare every screen with its baseline
    ./e2e.sh visual -k brief          one screen, both widths
    ./e2e.sh visual --update          take new baselines, on purpose
    ./e2e.sh visual --capture-before .one/tmp/refactor-before   before editing
    ./e2e.sh visual --compare-before .one/tmp/refactor-before   after refactoring

Refactors use a fresh capture in their own worktree and run, never the committed
pictures. Capture must finish successfully before editing. Compare uses that
same immutable set within 24 hours, with the same checks and browser settings.

Each screen is taken at two widths, a phone (390 x 844) and a desk
(1440 x 900), in one world built for the suite (`world` below): a fixed small
workspace, the stand-in model, and nothing that reaches the network, so the
same code draws the same pixels. What moves or depends on the moment - the
orb's animation, the machine's load, clocks, the commit on the version chip -
is hidden or painted over with a flat mask before the comparison, CSS
animations are stopped by Playwright itself, and the browser's clock is held
at one moment.

A screen passes when no more than `MAX_DIFF_RATIO` of its pixels differ by more
than `PIXEL_THRESHOLD` in any channel, which absorbs anti-aliasing and nothing
a person would notice. A failure writes three pictures under
tests/e2e/.artifacts/visual/: what was expected, what was drawn, and the
difference in red.

The baselines are this machine's Chromium (the one ./e2e.sh installs) on
this server's fonts. Taken anywhere else, text renders a pixel differently and every
screen fails; run the suite where the baselines were taken, or take new ones
there with --update and commit them.
"""
from __future__ import annotations

import os
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.e2e import conftest as harness
from .reference import References

HERE = Path(__file__).resolve().parent
BASELINES = HERE / "baselines"
ARTIFACTS = HERE.parent / ".artifacts" / "visual"
ROOT = HERE.parents[2]

#: `./e2e.sh visual --update` sets this: write what is drawn as the new
#: baseline instead of comparing with the old one.
UPDATING = os.environ.get("ROUH_VISUAL_UPDATE") == "1"


def pytest_addoption(parser):
    group = parser.getgroup("visual")
    group.addoption("--capture-before", metavar="DIRECTORY", help="capture this refactor's before pictures")
    group.addoption("--compare-before", metavar="DIRECTORY", help="compare with this refactor's before pictures")


@pytest.fixture(scope="session", autouse=True)
def references(request, browser):
    capture = request.config.getoption("--capture-before")
    compare = request.config.getoption("--compare-before")
    if not capture and not compare:
        return None
    if (capture and compare) or UPDATING:
        raise pytest.UsageError("use exactly one of --capture-before, --compare-before or --update")
    path = Path(capture or compare).resolve()
    if path == BASELINES.resolve() or BASELINES.resolve() in path.parents:
        raise pytest.UsageError("refactor references belong in scratch, outside the committed baselines")
    source = {"worktree": str(ROOT.resolve()),
              "run": harness.scratchenv.outside("ONE_RUN") or harness.scratchenv.outside("ROUH_JOB"),
              "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()}
    environment = json.loads(json.dumps({
        "browser": browser.version, "widths": WIDTHS, "clock": FROZEN_AT,
        "masked": ALWAYS_MASKED, "hidden": HIDDEN, "steady": STEADY,
        "pixel_threshold": PIXEL_THRESHOLD, "max_diff_ratio": MAX_DIFF_RATIO,
    }))
    try:
        refs = References(path, capture=bool(capture),
                          cases=[item.nodeid for item in request.session.items],
                          environment=environment, source=source)
    except (ValueError, OSError, KeyError) as exc:
        raise pytest.UsageError(f"Cannot use refactor pictures: {exc}") from exc
    request.config._visual_references = refs
    return refs


def pytest_sessionfinish(session, exitstatus):
    refs = getattr(session.config, "_visual_references", None)
    if refs is not None:
        reporter = session.config.pluginmanager.getplugin("terminalreporter")
        passed = exitstatus == 0 and getattr(session.config, "_visual_passed", set()) == set(refs.data["cases"])
        try:
            refs.finish(passed)
            if exitstatus == 0 and not passed:
                raise ValueError("every selected check must pass; skipped checks do not complete a set")
            if passed and reporter:
                action = "Captured" if refs.capture else "Compared"
                reporter.write_line(f"{action} {len(refs.seen)} fresh before/after pictures: {refs.path}")
        except ValueError as exc:
            session.exitstatus = 1
            if reporter:
                reporter.write_line(f"Refactor pictures incomplete: {exc}", red=True)

#: How far a channel may move before a pixel counts as different (0-255).
PIXEL_THRESHOLD = 32
#: How much of a screen may differ before it fails: 0.2%, which is about 2,600
#: pixels at a desk and 640 on a phone - a few glyphs' anti-aliasing, never a
#: moved panel, a changed colour or a missing button.
MAX_DIFF_RATIO = 0.002

WIDTHS = {
    "phone": {"viewport": {"width": 390, "height": 844}, "is_mobile": True,
              "has_touch": True, "device_scale_factor": 1},
    "desk": {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1},
}

#: Painted over on every screen, wherever they are: things that are right to
#: differ from one run to the next.
ALWAYS_MASKED = (
    "#orbStats .orb-stat-v",   # cpu, ram and spend read off the live machine
    ".card-when",              # the time a card was drawn
    ".msg-time", ".msg-when",  # the time a message was said
    ".turn-usage",             # prompt length and caching change as code grows
    ".tline",                  # how a reply was made: its milliseconds and costs are each run's own
    ".ver-chip", "#verRev", "#verWhen", "#verNum",  # the commit this checkout is on
)

#: Taken out of the picture rather than painted over, because they are drawn
#: under things that are worth comparing: the orb is a canvas animated every
#: frame, and its rings are this machine's load, and opened full screen it is
#: the whole window, with its controls and numbers on top of it. The sky
#: over the sidebar is where a falling star crosses it: in a fresh browser
#: not for an hour at least, but one that came due is shown a few seconds
#: after the page is up, so it is hidden rather than trusted to be empty.
HIDDEN = "#orb, #orb3d, .orb3d-labels, #orbRing, .sb-sky { visibility: hidden !important; }"

#: The menu's button stands still while the page measures it. With reduced motion, which these
#: pictures are taken with, app.css gives everything a transition of a thousandth of a second
#: (`* { transition-duration: 0.001s !important }`), `bottom` included, so `placeFold`
#: (app/controls.js) takes the button's offset away, still measures it where it was, and puts it
#: in the other of its two places each time it is asked: which one a picture showed was how many
#: times that had been, odd or even. Without the transition it is measured where it really is.
#:
#: The open orb's numbers (processor, memory, spending) are this machine's and are painted over,
#: but the wider a number is, the further it pushes its neighbours and their names, every three
#: seconds on a busy machine. Each stands in a place of one width.
STEADY = ("#sidebarToggle { transition: none !important; } "
          "#orbStats .orb-stat-v { display: inline-block; width: 15ch; overflow: hidden; "
          "vertical-align: bottom; }")

#: The moment the suite pretends it is, for the browser's own clock. Server
#: times are masked; this keeps a page's "today" and its relative times still.
FROZEN_AT = "2026-10-05T09:00:00+00:00"


def _workspace(folder: Path) -> Path:
    """The small fixed workspace conftest.py builds, as a git checkout.

    Never this checkout's own workspace/: that changes every day, and a task
    browser drawn from it would fail on every new task.
    """
    ws = folder / "workspace"
    harness.build_workspace(ws, work_only=True)
    for argv in (["git", "init", "-q"], ["git", "add", "-A"],
                 ["git", "-c", "user.email=world@example.invalid", "-c",
                  "user.name=The harness", "commit", "-qm", "the visual suite's workspace"]):
        subprocess.run(argv, cwd=ws, check=True, capture_output=True)
    return ws


#: A closed email case, so /mail/case has something fixed to draw.
SEED_CASE = r'''
import django
django.setup()
from rouh.models import UserSetting
# Scheduled work is exercised separately: a visual world must draw the same
# screen whether started before or after the person's morning-brief time.
UserSetting.objects.update_or_create(
    user_id="1", org_id="org-default", name="morning_brief",
    defaults={"value": '{"on": false}', "updated_at": 1791190800.0})
from rouh.models.trust import MailCase
MailCase.objects.filter(key="visual-case").delete()
MailCase.objects.create(
    user_id="1", org_id="org-default", message_id="m-visual-1", key="visual-case",
    thread_id="t-visual-1", sender="sam@example.org", sender_name="Sam Rivera",
    subject="Can we move Thursday's call?",
    email={"from": "Sam Rivera <sam@example.org>",
           "subject": "Can we move Thursday's call?",
           "body": "Hi,\n\nSomething came up on Thursday. Could we move our call "
                   "to Friday at 10?\n\nThanks,\nSam"},
    identity_ok=True, identity_said="Gmail confirmed the sender (DKIM, SPF)",
    stage="done", route="nothing", outcome="Nothing to do: Alex answers this one.",
    created_at=1791190800.0, updated_at=1791190800.0)
# Synapse makes its two example datasets the first time it is opened, in the
# background, and a screen taken while they fill in is a different screen
# every time. Said to have been done already, it shows Synapse Master alone,
# which is made here rather than whenever the contacts sync gets to it.
from django.db import connection
with connection.cursor() as c:
    c.execute("INSERT INTO synapse.backend_status (org_id, name, status, said) "
              "VALUES ('org-default', 'seeded:1', 'done', 'examples made') ON CONFLICT DO NOTHING")
from rouh.synapse import master
master.make("org-default", "1")
'''


@pytest.fixture(scope="session")
def world(tmp_path_factory):
    """Rouh with the stand-in model, a fixed workspace and a fixed email case."""
    from rouh.testing import browser

    folder = tmp_path_factory.mktemp("visual")
    nowhere = "http://127.0.0.1:1/no-network"
    generator = browser.start(
        folder,
        ROUH_ASSISTANT_REPO=str(_workspace(folder)),
        # The morning brief reads public feeds; here they answer nothing, so
        # the brief draws the same "could not be read" sections every time.
        ROUH_BRIEF_WEATHER_URL=nowhere, ROUH_BRIEF_WORLD_FEED=nowhere,
        ROUH_BRIEF_CHANNEL_FEED=nowhere, ROUH_BRIEF_CHANNEL_PAGE=nowhere,
        ROUH_BRIEF_HISTORY_FEED=nowhere, ROUH_BRIEF_JOKE_FEED=nowhere,
        TMUX=None,
    )
    live = next(generator)
    env = {**os.environ, **live.database, "ROUH_DATA_DIR": live.data_dir,
           "PYTHONPATH": str(ROOT), "DJANGO_SETTINGS_MODULE": "rouh.project.settings"}
    try:
        # Seed with the server stopped so no scheduled work races the fixtures.
        live.stop_the_server()
        seeded = subprocess.run([sys.executable, "-c", SEED_CASE], cwd=ROOT, env=env,
                                capture_output=True, text=True)
        if seeded.returncode:
            raise RuntimeError(f"The visual fixtures could not be seeded:\n{seeded.stderr}")
        # Each task's status and summary, which are the database's.
        work_tasks = {k: v for k, v in harness.TASKS_SAY.items() if k.startswith("work/")}
        harness.seed_tasks(env, Path(live.data_dir), folder / "workspace", said=work_tasks)
        live.start_the_server()
        yield live
    finally:
        generator.close()


@pytest.fixture(params=list(WIDTHS))
def width(request) -> str:
    return request.param


@pytest.fixture
def screen(browser, world, width, references):
    """A signed-in page at one width, on a conversation nobody has had yet."""
    from rouh.testing.accounts import PASSWORD, USERNAME

    world.forget_the_conversation()
    context = browser.new_context(
        **WIDTHS[width], permissions=["microphone"], timezone_id="Europe/Athens",
        locale="en-GB", color_scheme="dark", reduced_motion="reduce")
    # Nothing leaves this machine: a page that reaches for a font or a feed on
    # the internet would draw whatever the network said that minute.
    context.route("**/*", lambda route: route.continue_()
                  if route.request.url.startswith(("http://127.0.0.1", "ws://127.0.0.1",
                                                   "data:", "blob:", "about:"))
                  else route.abort())
    context.add_init_script("""(() => {
      const steady = new CSSStyleSheet();
      steady.replaceSync(%s);
      document.adoptedStyleSheets = [...document.adoptedStyleSheets, steady];
    })()""" % json.dumps(STEADY))
    page = context.new_page()
    # What the page has asked the server and not been answered yet (`still`), but for what it only
    # tells it, which draws nothing and which the browser never says has finished.
    page.asking = set()
    page.on("request", lambda r: None if r.url.endswith(TOLD) else page.asking.add(r))
    page.on("requestfinished", lambda r: page.asking.discard(r))
    page.on("requestfailed", lambda r: page.asking.discard(r))
    page.clock.install(time=FROZEN_AT)
    page.goto(world.base_url + "/login")
    # One box first (since 4 November 2026, `rouh/web/auth.py`): a username, not an email, goes
    # straight on to the password.
    page.fill("#email", USERNAME)
    page.click("#continueBtn")
    page.wait_for_selector("input[name=password]")
    page.fill("input[name=password]", PASSWORD)
    page.click("button:has-text('Sign in')")
    page.wait_for_selector("#input")
    harness.wait_until_live(page)
    page.screen_width = width
    page.visual_references = references
    yield page
    context.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A picture of the page a screen failed on before it was photographed - a
    wait that timed out - beside the comparisons' own pictures."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.passed:
        passed = getattr(item.config, "_visual_passed", set())
        passed.add(item.nodeid)
        item.config._visual_passed = passed
    page = item.funcargs.get("screen") if hasattr(item, "funcargs") else None
    if report.when == "call" and report.failed and page is not None:
        try:
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(ARTIFACTS / f"{item.name}.failed.png"))
        except Exception:
            pass


def settle(page, ms: int = 600) -> None:
    """Fonts loaded, and a moment for the last frame of layout to land."""
    page.evaluate("() => document.fonts ? document.fonts.ready.then(() => true) : true")
    page.wait_for_timeout(ms)


#: What is on the page, as one string: every element drawn, with its place and its own words. Not
#: what is painted over or taken out of the pictures, nor what is past the window's edge: either
#: may go on changing, and none of it is in a picture.
_DRAWN = """(unseen) => {
  const out = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest(unseen)) continue;
    const r = el.getBoundingClientRect();
    const box = [Math.max(r.left, 0), Math.max(r.top, 0),
                 Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)].map(Math.round);
    if (box[2] <= box[0] || box[3] <= box[1]) continue;
    let own = '';
    for (const n of el.childNodes) if (n.nodeType === 3) own += n.data;
    out.push([el.tagName, ...box, own.trim()].join(' '));
  }
  return out.join('\\n');
}"""

#: Not waited for: where the page only tells the server something (the event log, a press of the
#: navigation), and the machine's load, asked every three seconds for as long as the page is open,
#: whose one number in a picture, today's spending, is waited for by itself (`_spending_said`).
TOLD = ("/api/events", "/api/nav/tap", "/api/machine/load")

#: How long the page must stand unchanged, how long after the last nudge, and how long all of
#: it is waited for, in ms.
STILL_FOR, STILL_AFTER, STILL_WITHIN = 2_000, 1_250, 60_000

#: Today's spending as the page says it, or null where the page has nowhere to say it; "" while
#: the note of what the last answer cost stands in its place. It says it beside the circle only: a
#: menu or an orb opened before the page first heard the sum leaves "$0.00 today" in it, unseen, for
#: as long as it is open, which was waited for in vain on a busy machine.
_SPENT = """() => {
  const says = document.getElementById('orbCostSays'), layer = document.getElementById('orbLayer');
  if (!says || !layer || layer.getAttribute('data-orb') !== 'corner') return null;
  return document.querySelector('.ready-rising') ? '' : (says.textContent || '').trim();
}"""


#: Every finished answer on the page has the button that keeps it at the top of the chat
#: (`keepButtonsDraw`, app/new_here.js), drawn 0.7 s after the last change to the conversation: on a
#: busy machine later than everything else. True where the page has no such button to draw.
_ANSWERS_WHOLE = """() => !document.getElementById('keptAnswers')
  || [...document.querySelectorAll('#transcript .turn.assistant:not(.typing):not(.partial) > .turn-acts')]
       .every(row => !row.querySelector('.act-copy') || row.querySelector('.act-keep'))"""


def _spending_said(page) -> bool:
    """The page says what the server says was spent today, and its note of the last answer's cost,
    which stands for six seconds after the next look at the server, has been and gone."""
    says = page.evaluate(_SPENT)
    if says is None:
        return True
    if not says:
        return False
    answer = page.context.request.get("/".join(page.url.split("/")[:3]) + "/api/machine/load")
    limit = (answer.json() if answer.ok else {}).get("limit")
    return not limit or says == limit["said"]["today"] + " today"


def still(page, mask=()) -> None:
    """Wait until everything the page is still fetching or moving has landed.

    On 23 December 2026 three of a night's eight refactors were held back because
    the untouched code did not draw the same picture twice: the note of what an
    answer cost, how much a message reads and an answer's last button came in
    after a picture or before it, by how busy the machine was. So a picture waits
    until no question is open to the server, nothing has moved for `STILL_FOR`,
    every answer has all its buttons, and the spending on the page is the server's
    own. Then the page is told its size again, which is what makes it measure the
    menu button's place, and to ask again what the chat reads (`app/reading.js`),
    which it asks once for a chat, before or after its first answer was written
    down, and says in different words for each. It must stand as it did: where
    that moves something, all of it is waited for once more. Nothing is hidden by
    this: a page that never comes to rest fails, saying so, rather than being
    photographed half way.
    """
    # Off whatever was pressed last: a button under a mouse left resting there brings up its hint,
    # or not, by how busy the machine is.
    page.mouse.move(1, 1)
    unseen = ", ".join((*ALWAYS_MASKED, *mask, HIDDEN.split("{")[0].strip()))
    waited, before, unchanged = 0, None, 0
    nudged, moved = None, []
    while waited < STILL_WITHIN:
        now = page.evaluate(_DRAWN, unseen)
        if before is not None and now != before:
            moved = sorted(set(now.splitlines()) ^ set(before.splitlines()))
        unchanged = unchanged + 250 if now == before and not page.asking else 0
        before = now
        if nudged is not None and now != nudged:
            nudged = None
        if nudged is not None and unchanged >= STILL_AFTER:
            return
        if nudged is None and unchanged >= STILL_FOR \
                and page.evaluate(_ANSWERS_WHOLE) and _spending_said(page):
            page.evaluate("""() => { window.dispatchEvent(new Event('rouh:reading-again'));
                                     window.dispatchEvent(new Event('resize')); }""")
            nudged, unchanged = now, 0
        page.wait_for_timeout(250)
        waited += 250
    pytest.fail(f"The page did not come to rest within {STILL_WITHIN // 1000} s: "
                f"still asking {sorted(r.url for r in page.asking)}, "
                f"spending said {page.evaluate(_SPENT)!r}, last to move {moved[:6]}, "
                f"every answer whole {page.evaluate(_ANSWERS_WHOLE)}.")


def _compare(expected, drawn):
    """How many pixels differ by more than the threshold, and a picture of where."""
    from PIL import Image, ImageChops

    if expected.size != drawn.size:
        return expected.size[0] * expected.size[1], None
    delta = ImageChops.difference(expected.convert("RGB"), drawn.convert("RGB"))
    # The biggest of the three channels' differences, pixel by pixel.
    r, g, b = delta.split()
    biggest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    over = biggest.point(lambda v: 255 if v > PIXEL_THRESHOLD else 0)
    count = over.histogram()[255]
    picture = drawn.convert("RGB").copy()
    picture = Image.blend(picture, Image.new("RGB", picture.size, (0, 0, 0)), 0.6)
    picture.paste((255, 0, 0), mask=over)
    return count, picture


def shoot(page, name: str, mask=()) -> None:
    """Photograph the page and compare it with its baseline, or replace it."""
    from io import BytesIO

    from PIL import Image

    full = f"{name}-{page.screen_width}"
    locators = [page.locator(s) for s in (*ALWAYS_MASKED, *mask)]
    # A button can move under the pointer when the reply ends. Leave it before
    # taking either picture so a timed hover explanation is not photographed.
    page.mouse.move(5, 500)
    still(page, mask)
    png = page.screenshot(animations="disabled", caret="hide", mask=locators,
                          mask_color="#ff00ff", scale="css", style=HIDDEN)
    refs = page.visual_references
    if refs is not None:
        try:
            before = refs.picture(full, png)
        except (ValueError, OSError) as exc:
            pytest.fail(str(exc))
        if before is None:
            return
        expected = Image.open(BytesIO(before))
    else:
        BASELINES.mkdir(parents=True, exist_ok=True)
        baseline = BASELINES / f"{full}.png"
        if UPDATING or not baseline.exists():
            baseline.write_bytes(png)
            if not UPDATING:
                pytest.fail(f"{full}: there was no baseline, so this one was written. "
                            "Look at it, and commit it if it is right.")
            return
        expected = Image.open(baseline)
    drawn = Image.open(BytesIO(png))
    count, picture = _compare(expected, drawn)
    total = drawn.size[0] * drawn.size[1]
    if count > total * MAX_DIFF_RATIO:
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        expected.save(ARTIFACTS / f"{full}.expected.png")
        drawn.save(ARTIFACTS / f"{full}.actual.png")
        if picture is not None:
            picture.save(ARTIFACTS / f"{full}.diff.png")
        pytest.fail(f"{full}: {count} of {total} pixels differ "
                    f"({count / total:.3%}, allowed {MAX_DIFF_RATIO:.1%}). "
                    f"Pictures in {ARTIFACTS}.")
