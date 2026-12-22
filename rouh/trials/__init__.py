"""Trials: a made-up person tries a change the way a real one would, before it ships.

Petar, 4 November 2026: "Rouh is bad at human usability. What it builds tends to be complicated
and confusing, and its explanations are hard to read." So every change a person will see goes
through one more stage of gene therapy after its Playwright proof: a fresh tester who knows nothing
about Rouh's code, plans or words is handed a persona and a goal, and tries to reach it through a
real browser, at a phone's size, thinking out loud. Playwright says the change works; a trial says a
person can use it. Their reports are kept apart, and a gene passes both.

**The tester** is the model on the Smart tier (the use `trial_tester`, `rouh/modeldefaults.py`),
asked one step at a time through the LLM service, which asks Claude Code on the subscription for
every use of Trials and never the per-use API (Petar, 1 December 2026: "can you move testing trials
to claude code please?", `Use.claude_code`, `one/claude_ask.py`). Its whole context is its tester's profile (a row,
`TrialTester`, the person's own, written in the second person; the first two come from `personas/`), a short brief of what Rouh is to them (`BRIEF`, or `NEW_BRIEF` for a newcomer and for every try that begins on a site that is not Rouh, such as https://rouh.land), the goal in the
persona's own words, and how to test (`GUIDANCE`). It sees what a person sees and nothing else: the
screen as a picture, the words on it, and a number beside each thing that can be pressed or typed
in, with the words on that thing (`bin/rouh-trial`, which drives the browser). It never sees code,
the page's hidden labels, or an API.

**Where it runs.** The browser is driven where the app being tried is running: a run's own test
world (`./e2e.sh serve`) in its checkout. Each step is sent here (`/internal/trials`), where the
screenshot is kept, the tester is asked what it does next, and the step is written down. So the
person's database holds every trial, whichever run made it, and the model is the one the Models page
names.

**Problems accumulate.** Every confusing or bad moment becomes a problem on one list, with the
persona's own words, the screenshot, how bad it was (blocked, confused, annoyed, minor), the trial
and gene it came from, and when. The same problem seen again (the same screen and the same issue,
judged by the Smart model against the open problems, `trial_matcher`) raises its count and keeps the
new sighting instead of being added twice. The owner's own confusions go on the same list, from
`owner`: a term they ask the meaning of, or saying something in Rouh is confusing (`owner_said`).
A problem is closed, never by hand, when the wave of fixes the owner chose it for has finished (Petar,
22 November 2026: one try and one wave of fixes, with no second test), or when a later trial that passes
visits its screen without tripping on it; closed problems stay on the list with when and by which wave or
trial, and a later try that meets one again opens it again, as `reopen` does by hand.

**Jobs and discussions** (Petar, 4 November 2026, after "Terrible first version of trials"): every try
belongs to a job, what is being tested, and the list shows jobs; who tried each shows only once one is
opened. Every problem has what should have happened, what did and a suggested fix, and a thread where the
owner writes and Rouh answers (`say`, the use `trial_discuss`), from which it is set aside (won't fix,
with why), decided ("fix it like this", which the next round's builder reads), or sent as feedback to
Gene therapy (`set_verdict`). A problem set aside no longer fails a try.

**Pass** is the persona managing the goal with no blocked or confused problem. A failed trial is
fixed by the builder and tried again by a new tester (round 2, then 3); after round 3 the change
ships anyway, its problems stay open, and the owner is told in one line (`_told_shipped`).

Every row carries `org_id` and `user_id`, and every query names both.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("rouh.trials")

#: The model uses on the Models page (`rouh/modeldefaults.py`).
USE = "trial_tester"
MATCH_USE = "trial_matcher"
#: Writing a whole tester from a sentence, and Rouh's side of a problem's discussion.
WRITE_USE = "trial_writer"
TALK_USE = "trial_discuss"
#: A short name for each step of a try from before steps had one, written once and kept (`name_steps`).
NAME_USE = "trial_step_names"

#: Where the personas are: one Markdown file each, in the second person, with a short header.
PERSONAS = Path(__file__).resolve().parent / "personas"
#: Who tries a change unless another persona is asked for by name, and the setting that changes it.
DEFAULT_PERSONA = "vesela"
DEFAULT_SETTING = "trials_persona"
#: The switch that pauses every tester at once (Petar, 5 November 2026), a setting of the person's.
PAUSE_SETTING = "trials_paused"
#: What a run's report and test results say when a try was not started because its tester was paused.
SKIPPED = "skipped: tester paused"

#: How bad a problem is, worst first, as the page says it.
HOW_BAD = ("blocked", "confused", "annoyed", "minor")
HOW_BAD_NAMES = {"blocked": "Stopped the tester", "confused": "Confused the tester", "annoyed": "Annoyed the tester",
                 "minor": "Small"}
#: Which of them fail a trial.
FAILS = ("blocked", "confused")
#: A try's two modes (Petar, 4 November 2026). auto: a test while a feature is built; its builder fixes
#: what tripped the tester, within what was already approved, and tries again, at most two rounds, then it
#: ships, with nobody asked. review: one the owner asked for in their own words ("Have Vesela test this");
#: a report of the walk-through, results and suggestions to read and discuss, and nothing is fixed or
#: shipped from it until the owner chooses what and how. Naming a tester alone never makes a review: the
#: request to have someone test it does.
MODES = ("auto", "review")
MODE_NAMES = {"auto": "Automatic test while building", "review": "Review you asked for"}
#: A trial's states.
STATES = ("queued", "running", "passed", "failed", "broken")
#: The most steps one trial takes before the tester is asked to stop, and the most rounds there are.
#: 30 until 3 December 2026, 60 that morning, 90 since that afternoon (Petar: "60 might be too little.
#: 90 steps is better"). At the last one the server writes the ending itself (`step`).
MOST_STEPS = 90
#: A running try with no new step for this long has lost what was driving it: its ending is written from
#: the steps it kept (`close_stalled`). A step waits at most about ten minutes on the tester's model.
STALLED_AFTER = 20 * 60
#: A try found stalled later than this is closed as one that could not finish, its steps kept, without an
#: ending written so long after (the sweep's first pass on 3 December 2026 found 56 tries 12 to 14 hours
#: old, lost to restarts the night before and already reported from their steps). Every new stall is
#: found within half an hour, so only that backlog meets it.
STALE_ENDING_AFTER = 6 * 3600
#: How many endings the sweep writes at once.
SWEEP_AT_ONCE = 3
#: How much of a tester's thought at one step, and of its closing answers, is kept: whole, in practice.
THINK_KEPT = 12000
ANSWERS_KEPT = 12000
ROUNDS = 3

#: What Rouh is to the persona: the same for every one of them. Its last sentence, and the bullet "Judge the
#: screen as it is now" in GUIDANCE, since Petar, 13 December 2026 (task 232, problem W5): after the Memory box
#: was renamed Knowledge, the first tester still looked for the memory in it, and that was put down as a
#: problem of Rouh. "How is that a problem of the product? It is A problem of the tester is that he/she
#: remembers. If anything, the tester instructions should be updated."
BRIEF = ("You've had Rouh, a personal assistant on your phone and computer, for two weeks. A friend set "
         "it up for you. You talk or type to it and it does things for you. Rouh changes often, so you do not "
         "rely on where things used to be or what they used to be called: you go by what the screen shows you now.")
#: For a newcomer's try (a launch page, an email, a post): they have never used Rouh, so they are not told
#: they have had it two weeks (1 December 2026: Daniel read a launch note as someone who "already has Rouh
#: installed from a mate", because every tester was given BRIEF). A goal that begins with NEWCOMER asks for it.
NEWCOMER = "New to Rouh."
NEW_BRIEF = ("You have never used Rouh before. Unless what you want to do says otherwise, you have not heard of it "
             "before what you are about to see: judge it as someone meeting it for the first time.")

#: For a blind try (`rouh-trial run --blind`): something is put in front of the tester and nothing around it says
#: what it is, so neither Rouh nor an app is named anywhere but in what they are shown. Petar, 22 December 2026,
#: on the headline tests: "none of the people have ever heard of Rouh to begin with". NEW_BRIEF names Rouh.
BLIND = "Shown cold."
BLIND_GUIDANCE = """\
## How to do this

- Answer as yourself, in your own words, in English, the way you really talk, with your own patience, attention and skills.
- You know what is written about you above, what any person like you knows, and what is on the screen. Nothing else.
- Say when you are unsure, and say "I don't know" when you do not. Never guess what a word means. A short answer is fine, and so is not caring.
- Nobody is hoping for a particular answer.

## What you are shown

Each time, you are shown a picture of your screen, the words on it, and a list of the things that can be tapped or typed into. Each of those has a small yellow number beside it in the picture. The yellow numbers are not part of the page: ignore them.

## How to answer

Answer with one JSON object and nothing else:

{
  "step_name": "a short name for this step, 2 to 6 words",
  "mind": "one short sentence: what is in your mind right now",
  "doing": "what you do now, in a few words",
  "do": {"action": "tap, type, scroll_down, scroll_up, back, wait, done or give_up", "number": the yellow number for tap and type, "text": "what you type, whole", "enter": true to press Enter after typing}
}

Use "done" when the screen says you have finished, and "give_up" when you would really stop. With either one, add:
"ending": {"managed": "yes, partly or no", "nearly_gave_up": "", "how_it_went": "one sentence, in your words", "answers": ""}
"""
#: What a tester types, kept whole on a blind try, where the typed words are the answers; elsewhere it fills a form.
TYPED_KEPT, BLIND_TYPED_KEPT = 500, 8000

#: The three screens a try is made on: a phone's and a tablet's (by touch) and a desktop's (by mouse), and their
#: names (a tablet since Petar, 2 December 2026). Each tester has one as their usual screen (`TrialTester.device`),
#: which a try uses unless the one who starts it picks another.
DEVICES = ("phone", "tablet", "desk")
DEVICE_NAMES = {"phone": "Phone", "tablet": "Tablet", "desk": "Desktop"}
#: The size of each, in CSS pixels, as `rouh-trial run` opens it.
DEVICE_SIZES = {"phone": (390, 844), "tablet": (820, 1180), "desk": (1440, 900)}


def device_of(value) -> str:
    """phone, tablet or desk, from what a person, a tool or a run said ("desktop", "desk", "ipad", "mobile")."""
    v = str(value or "").strip().lower()
    if v in ("desk", "desktop", "computer", "laptop", "wide"):
        return "desk"
    if v in ("tablet", "ipad"):
        return "tablet"
    return "phone"


#: A test world's own hosts: an address on one of them is a page of Rouh, read by its path alone.
LOCAL_HOSTS = ("127.0.0.1", "localhost", "0.0.0.0", "::1")


def outside_url(page) -> str:
    """The whole address when a try begins on a site that is not Rouh (https://rouh.land), else "". Petar,
    2 December 2026: Helia's two tries of https://rouh.land opened Rouh's own Guide, because the address was cut
    to its path, "/", and her run was told to begin at Rouh's first screen in a test world."""
    p = str(page or "").strip()
    m = re.match(r"^(https?)://([^/?#\s]+)", p, flags=re.I)
    if not m:
        return ""
    host = m.group(2).rsplit("@", 1)[-1]
    host = host.strip("[]") if host.startswith("[") else host.split(":")[0]
    return "" if host.lower() in LOCAL_HOSTS else p


def page_of(page) -> str:
    """Where a try begins, as it is kept: an outside site's whole address, or a page of Rouh by its path."""
    p = str(page or "").strip()
    if not p:
        return ""
    if outside_url(p):
        return outside_url(p)
    if not p.startswith("/"):
        p = "/" + re.sub(r"^[a-z]+://[^/]+/?", "", p, flags=re.I)
    return p


GUIDANCE = """\
## How to do this

- Say what comes to your mind naturally, as yourself. At every step, say what you see and whatever comes to your mind about it, in your own words, in English, the way you would say it to a friend sitting next to you.
- Say when you are unsure. Never guess what a word means: if you do not know a word, say that you do not know it.
- Behave like yourself, with your own patience, attention and skills. Read as much as you would really read. If you would give up at this point, give up.
- You can only look at the screen and use it, the way a person does: tap something, type into a box, scroll, or go back. You cannot see anything that is not on the screen.
- When you come to a screen for the first time, or it changes a lot, answer three questions in your own words: What is this? What do I do here? What happens when I do it? If you cannot answer one clearly, say so.
- Every time something stops you, confuses you, annoys you, or is a small bother, say it as a problem, in your own words.
- After you do something, look again at what you did it on: how it looks now that it is done, and how the same kind of thing looks further up the screen from before. If it shows you more than you need, such as words telling you what you can already see, say it as a problem, even a minor one.
- Judge the screen as it is now. Do not go looking for something where you think it used to be, or by a name you think it used to have, and never say "it moved", "it was renamed" or "it used to be here" as a problem. Find your way by what the screen shows today. If you cannot find what you want, the problem is what this screen does not tell you now, such as: Nothing on this screen says where my memory is.

## What you are shown

Each time, you are shown a picture of your screen. Every thing on it that can be tapped or typed into has a small yellow number beside it, so you can say which one you mean. The yellow numbers are not part of the app: ignore them when you judge how it looks. Under the picture you are given the words on the screen, and the list of numbered things with the words written on each one.

## How to answer

Answer with one JSON object and nothing else:

{
  "step_name": "a short name for what you are doing at this step, 2 to 6 words, such as: Looking for the memory link",
  "see": "what you see, in a sentence or two",
  "mind": "what comes to your mind about it, naturally, as yourself",
  "new_screen": true or false,
  "answers": {"what": "What is this?", "how": "What do I do here?", "then": "What happens when I do it?", "clear": [true or false, true or false, true or false]} or null when the screen is not new,
  "problems": [{"what": "the problem in one short line about the app, not about you, such as: The round button has no words", "said": "your own words about it", "expected": "what you expected to happen or to see, in a sentence", "happened": "what happened or what you saw instead, in a sentence", "how_bad": "blocked, confused, annoyed or minor"}],
  "doing": "what you do now, in your words, such as: I tap Run trial.",
  "do": {"action": "tap, type, scroll_down, scroll_up, back, wait, done or give_up", "number": the yellow number for tap and type, "text": "what you type", "enter": true to press Enter after typing}
}

"blocked" means you cannot go on. "confused" means you do not understand something you need. "annoyed" means you understand but it bothers you. "minor" is a small thing.
Use "done" when you have done what you wanted, and "give_up" when you would stop trying. With either one, add:
"ending": {"managed": "yes, partly or no", "nearly_gave_up": "where you nearly gave up, or an empty string", "how_it_went": "two or three sentences, in your words", "answers": "if what you came for asked you questions, your answer to each of them, numbered, whole; otherwise an empty string"}
"""

ENDING_NOW = ("You have been trying for a long time now, and you stop here. Answer with one JSON object and "
              "nothing else: {\"ending\": {\"managed\": \"yes, partly or no\", \"nearly_gave_up\": \"...\", "
              "\"how_it_went\": \"two or three sentences, in your words\", \"answers\": \"if what you came "
              "for asked you questions, your answer to each of them, numbered, whole; otherwise an empty string\"}, \"problems\": [any problem you "
              "have not said yet, as before]}")

MATCH = """You keep a list of usability problems people had with an app. You are given the open problems already on the list, each with its number, its screen and what it is, and new problems just found, each with its index, its screen and what it is.

For each new problem, say whether it is the same problem as one already on the list: the same screen (or the same thing on every screen) and the same issue, even in other words. If two new problems are the same issue as each other, say so too. A different issue on the same screen is not the same problem.

For each new problem that is not the same as one on the list, also suggest how to fix it: one or two plain sentences saying what to change on the screen so the person would not trip, such as: Put the word Save on the button, and say what it saves. Leave "fix" empty for one that is the same as another.

Answer with JSON alone: {"matches": [{"new": 0, "same_as": 12 or null, "same_as_new": an earlier new index or null, "fix": "how to fix it, or an empty string"}]}"""


class Refused(ValueError):
    """What the person or a run asked cannot be done, in a sentence to say."""


class NotFound(Refused):
    pass


class Paused(Refused):
    """The tester (or everyone) is paused, so no try was started. Not a failure: a build that meets it
    skips its trial, says `SKIPPED` in its report, and carries on."""

    def __init__(self, message: str, *, tester: str = "", everyone: bool = False):
        super().__init__(message)
        self.tester, self.everyone = tester, everyone


# --- testers -------------------------------------------------------------------------------------
#
# Petar, 4 November 2026: "I need to be able to see and manage the people testing the software. I want
# to be able to add more people and remove them. I want to see their full profile and everything written
# on them." So a tester is a row (`TrialTester`), the person's own: Vesela and Boris are written from the
# two files in `personas/` the first time a person's Trials are read, and from then on they are rows
# like any other, edited, added and removed (archived, so an old try still says who did it).


class _Whose:
    """Who a row belongs to, for the functions that are handed a row rather than a person."""

    def __init__(self, org_id, user_id):
        self.org_id, self.user_id = str(org_id), str(user_id)


#: The sections a tester's profile has, in order, as headings in the second person: what Rouh writes
#: for a new one, and what the add form starts with.
SECTIONS = ("Home", "Your work", "Your family", "Money", "Education and languages", "Your devices and apps",
            "How good you are with technology", "How you read", "Your patience and temperament",
            "What annoys you", "What makes you trust or distrust software",
            "How you react to jargon, errors and long text", "Bad experiences with apps",
            "What you want from a personal assistant", "Habits and quirks")

THEM = {"her": ("she", "her"), "him": ("he", "his"), "them": ("they", "their")}


def _header(text: str) -> tuple[dict, str]:
    """A persona file's header (name, short, device, age, job, city, them) and the rest of it."""
    head: dict = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    head[k.strip()] = v.strip()
            body = text[end + 4:].lstrip("\n")
    return head, body


def _key_for(name: str) -> str:
    first = re.sub(r"[^a-z0-9]+", "", str(name or "").strip().split(" ")[0].lower()) if str(name or "").strip() else ""
    return first or "tester"


def ensure_testers(who) -> None:
    """The two testers every Rouh starts with, written from their files once, the first time this person's
    testers are read. Never again: a person who removed them both keeps them removed."""
    M = _m()
    if M.TrialTester.objects.filter(**_whose(who)).exists():
        return
    now = _now()
    from django.db import IntegrityError

    for path in sorted(PERSONAS.glob("*.md")):
        head, body = _header(path.read_text(encoding="utf-8"))
        try:
            age = int(head.get("age") or 0) or None
        except ValueError:
            age = None
        try:
            M.TrialTester.objects.create(
                **_whose(who), key=path.stem, name=head.get("name") or path.stem.title(), age=age,
                job=head.get("job", ""), city=head.get("city", ""), short=head.get("short", ""),
                device=head.get("device", "phone"), them=head.get("them", "them"), profile=body.strip(),
                made_by="seed", created_at=now, updated_at=now)
        except IntegrityError:
            continue


def _tester_rows(who, *, archived: bool = False):
    ensure_testers(who)
    q = _m().TrialTester.objects.filter(**_whose(who))
    return q if archived else q.filter(archived_at__isnull=True)


def tester_brief(row, team_names: dict | None = None) -> dict:
    """A tester as a list shows them, and as the old persona dicts were: {id, name, first, short, ...}, with the team
    they are on. `team_names` is {team key: name}, read once for a whole list."""
    team = getattr(row, "team", "") or ""
    if team and team_names is None:
        team_names = _team_names(_Whose(row.org_id, row.user_id))
    return {"team": team if team and team in (team_names or {}) else "",
            "team_name": (team_names or {}).get(team, "") if team else "", "id": row.key, "key": row.key, "name": row.name, "first": row.name.split()[0] if row.name else row.key,
            "short": row.short, "device": row.device, "them": row.them, "age": row.age, "job": row.job,
            "city": row.city, "archived": row.archived_at is not None, "made_by": row.made_by,
            "paused": row.paused_at is not None, "paused_at": row.paused_at, "skipped": row.skipped or 0,
            "skipped_at": row.skipped_at}


def personas(who) -> list[dict]:
    """Every tester who has not been removed, oldest first."""
    tn = _team_names(who)
    return [tester_brief(r, tn) for r in _tester_rows(who).order_by("created_at", "id")]


def _tester(who, pid: str, *, archived: bool = True):
    pid = str(pid or "").strip().lower()
    rows = list(_tester_rows(who, archived=True).order_by("archived_at", "created_at"))
    for r in rows:
        if r.archived_at is not None and not archived:
            continue
        if r.key == pid or r.name.lower() == pid or (r.name.split() or [""])[0].lower() == pid:
            return r
    live = [r for r in rows if r.archived_at is None]
    raise NotFound(f"There is no tester called {pid or 'that'}: there are "
                   + (", ".join(r.name.split()[0] for r in live) or "none") + ".")


def persona(who, pid: str) -> dict:
    return tester_brief(_tester(who, pid, archived=False))


def persona_text(who, pid: str) -> str:
    return _tester(who, pid).profile.strip()


def default_persona(who) -> str:
    """The tester every trial uses unless another is asked for by name: the person's setting, or Vesela,
    or the first tester there is."""
    from rouh.models import UserSetting

    got = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=DEFAULT_SETTING)
           .values_list("value", flat=True).first())
    ids = [p["id"] for p in personas(who)]
    return got if got in ids else DEFAULT_PERSONA if DEFAULT_PERSONA in ids else (ids[0] if ids else DEFAULT_PERSONA)


def auto_persona(who) -> str:
    """The tester an automatic try uses when none is named (Petar, 22 November 2026: automatic testing is a
    switch, with a tick for each tester who runs when it is on): the one who tries every change while they
    are ticked, else the first ticked tester, else the one who tries every change, whose pause then says so."""
    default = default_persona(who)
    rows = list(_tester_rows(who).order_by("created_at", "id"))
    free = [r.key for r in rows if r.paused_at is None]
    return default if default in free else (free[0] if free else default)


def set_default_persona(who, pid: str) -> str:
    from rouh.models import UserSetting

    p = persona(who, pid)
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=DEFAULT_SETTING,
                     value=p["id"], updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    return p["id"]


def _tester_counts(who) -> dict:
    """For each tester: how many tries they did, how many are going now, and how many problems they found."""
    M = _m()
    tries: dict = {}
    running: dict = {}
    for key, state in M.Trial.objects.filter(**_whose(who)).values_list("persona", "state"):
        tries[key] = tries.get(key, 0) + 1
        if state in ("queued", "running"):
            running[key] = running.get(key, 0) + 1
    found: dict = {}
    for key, pid in M.TrialSighting.objects.filter(**_whose(who), source="persona").values_list("persona", "problem_id"):
        found.setdefault(key, set()).add(pid)
    return {"tries": tries, "running": running, "found": {k: len(v) for k, v in found.items()}}


def testers(who, *, archived: bool = False) -> list[dict]:
    """The testers for the Testers page: the default first, then oldest first, each with their counts."""
    default = default_persona(who)
    counts = _tester_counts(who)
    rows = sorted(_tester_rows(who, archived=archived), key=lambda r: (r.archived_at is not None, r.key != default,
                                                                       r.created_at))
    tn = _team_names(who)
    return [{**tester_brief(r, tn), "default": r.key == default, "tries": counts["tries"].get(r.key, 0),
             "running": counts["running"].get(r.key, 0), "problems": counts["found"].get(r.key, 0)} for r in rows]


def _tester_rows_light(who) -> list:
    """Every tester of this person, the removed ones too, oldest first, without their long profiles; the two every
    Rouh starts with are written first if there are none at all."""
    M = _m()
    fields = [f.name for f in M.TrialTester._meta.concrete_fields if f.name != "profile"]
    rows = list(M.TrialTester.objects.filter(**_whose(who)).only(*fields).order_by("created_at", "id"))
    if not rows:
        ensure_testers(who)
        rows = list(M.TrialTester.objects.filter(**_whose(who)).only(*fields).order_by("created_at", "id"))
    return rows


def testers_page(who, *, archived: bool = False, personas: bool = False, pre: "_Read | None" = None) -> dict:
    """Everything the Testers page reads (`GET /api/trials/testers`), in five queries, not twenty: the same
    answer `testers`, `teams`, `default_persona` and `paused_all` give one by one.

    5 December 2026: the page took 12.3 s behind a busy chat turn, 2.1 s of it in 22 queries, because each of
    those four read the testers (and checked the seed testers were written) again, and the counts read every
    try there ever was into Python. Each query waits for Python's lock behind a busy turn, so the fewer the
    better: the person's two settings in one, every tester once (without their long profiles), the teams once,
    and the counts added up by the database."""
    from django.db.models import Count, Q

    from rouh.models import UserSetting

    M = _m()
    # With `pre` (`_Read`, the whole Trials page's reading) the testers, the teams and the tries are its own.
    rows = pre.testers if pre is not None else _tester_rows_light(who)
    live = [r for r in rows if r.archived_at is None]
    settings = {n: (v, at) for n, v, at in UserSetting.objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id or ""), name__in=[DEFAULT_SETTING, PAUSE_SETTING])
        .values_list("name", "value", "updated_at")}
    # As `default_persona`: the person's setting, or Vesela, or the first tester there is.
    got = (settings.get(DEFAULT_SETTING) or (None, None))[0]
    ids = [r.key for r in live]
    default = got if got in ids else DEFAULT_PERSONA if DEFAULT_PERSONA in ids else (ids[0] if ids else DEFAULT_PERSONA)
    # As `paused_all`.
    paused = False
    if PAUSE_SETTING in settings:
        try:
            paused = bool(json.loads(settings[PAUSE_SETTING][0] or "false"))
        except ValueError:
            paused = False
    team_rows = pre.teams if pre is not None else list(M.TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    tn = {t.key: t.name for t in team_rows}
    # As `_tester_counts`, added up by the database.
    tries: dict = {}
    running: dict = {}
    if pre is not None:
        for t in pre.tries:
            tries[t.persona] = tries.get(t.persona, 0) + 1
            if t.state in ("queued", "running"):
                running[t.persona] = running.get(t.persona, 0) + 1
    else:
        for key, n, going in (M.Trial.objects.filter(**_whose(who)).order_by().values("persona")
                              .annotate(n=Count("id"), going=Count("id", filter=Q(state__in=("queued", "running"))))
                              .values_list("persona", "n", "going")):
            tries[key], running[key] = n, going
    from .reading import kept, stamp

    # How many different problems each tester found: a sum over every sighting (48 thousand live, 0.1 s), kept until
    # the data under it changes (`reading.kept`).
    found = kept(who, "found_per_tester", stamp(who), lambda: dict(
        M.TrialSighting.objects.filter(**_whose(who), source="persona").order_by().values("persona")
        .annotate(n=Count("problem_id", distinct=True)).values_list("persona", "n")))
    # As `testers`: the default first, then oldest first.
    shown = sorted(rows if archived else live, key=lambda r: (r.archived_at is not None, r.key != default, r.created_at))
    listed = [{**tester_brief(r, tn), "default": r.key == default, "tries": tries.get(r.key, 0),
               "running": running.get(r.key, 0), "problems": found.get(r.key, 0)} for r in shown]
    # As `teams`: each team with its live testers, oldest first.
    by: dict = {}
    for r in live:
        by.setdefault(r.team if r.team in tn else "", []).append(tester_brief(r, tn))
    out = {"testers": listed, "teams": [team_dict(who, t, members=by.get(t.key, [])) for t in team_rows],
           "default": default, "paused_all": paused}
    if personas:
        # As `personas`: every tester not removed, oldest first (`GET /api/trials` reads it with the rest).
        out["personas"] = [tester_brief(r, tn) for r in live]
    return out


# --- pausing ------------------------------------------------------------------------------------
#
# Petar, 5 November 2026: "Can you please pause vesela and Boris testing. ideally give me a pause button I
# can toggle on/off". A paused tester, or every tester while the switch that pauses everyone is on, starts
# no automatic try: not the ones a build or a nightly run starts. A try already going may finish. Petar,
# 7 November 2026: "the pause is for automatically running her on all various developments. That should be
# separate from times I ask you specifically". So a review the owner asked for (`mode="review"`) still
# starts while the tester is paused, and the pause stays exactly as it was: nothing resumes anybody.
# Pausing changes nothing else: they stay on the list and stay the
# one who tries every change, so resuming puts everything back exactly as it was. A build that meets a
# pause skips its trial quietly (`Paused`, `SKIPPED`): it is never a failure, and never worked round.


def paused_all(who) -> float | None:
    """When every tester was paused at once, or None while that switch is off."""
    from rouh.models import UserSetting

    got = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=PAUSE_SETTING)
           .values_list("value", "updated_at").first())
    if not got:
        return None
    try:
        on = bool(json.loads(got[0] or "false"))
    except ValueError:
        on = False
    return got[1] if on else None


def pause_state(who) -> dict:
    """The switch for everyone, and who is paused on their own."""
    since = paused_all(who)
    return {"all": since is not None, "all_since": since,
            "testers": {r.key: r.paused_at for r in _tester_rows(who) if r.paused_at is not None}}


def set_paused(who, pid: str = "", on: bool = True) -> dict:
    """Pause or resume one tester (`pid`), or with no tester, the switch that pauses everyone. At once, and
    nothing else about them changes."""
    if not str(pid or "").strip():
        from rouh.models import UserSetting

        UserSetting.objects.bulk_create(
            [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=PAUSE_SETTING,
                         value=json.dumps(bool(on)), updated_at=time.time())],
            update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
        return {"everyone": True, "paused": bool(on), **pause_state(who)}
    r = _tester(who, pid, archived=False)
    if on and r.paused_at is None:
        r.paused_at = _now()
    elif not on:
        r.paused_at = None
    r.updated_at = _now()
    r.save(update_fields=["paused_at", "updated_at"])
    return {"everyone": False, **tester_brief(r), "paused_all": paused_all(who) is not None}


def is_paused(who, pid: str) -> tuple[bool, bool]:
    """(paused, because everyone is) for the tester with this key."""
    if paused_all(who) is not None:
        return True, True
    r = _m().TrialTester.objects.filter(**_whose(who), key=pid).only("paused_at").first()
    return (r is not None and r.paused_at is not None), False


def _refuse_if_paused(who, pid: str) -> None:
    """Raise `Paused` when this tester may not start a try now, and count the skip on them."""
    paused, everyone = is_paused(who, pid)
    if not paused:
        return
    M = _m()
    from django.db.models import F

    now = _now()
    M.TrialTester.objects.filter(**_whose(who), key=pid).update(skipped=F("skipped") + 1, skipped_at=now)
    row = M.TrialTester.objects.filter(**_whose(who), key=pid).first()
    first = (row.name.split() or [pid])[0] if row else pid
    if everyone:
        said = (f"All testing is paused, so {first} did not start a test run. Nothing failed: the trial was skipped. "
                "Turn automatic testing on at the top of Evolution, Testing.")
    else:
        said = (f"{first} is paused, so no test run was started. Nothing failed: the trial was skipped. "
                f"Tick {first} beside Automatic testing at the top of Evolution, Testing.")
    raise Paused(said, tester=pid, everyone=everyone)


def profile_sections(row) -> list[dict]:
    """A profile cut at its headings, each heading said of the tester rather than to them, for the page."""
    _, body = _header(row.profile or "")
    she, her = THEM.get(row.them, THEM["them"])
    first = (row.name.split() or [row.key])[0]
    out, title, lines = [], "", []

    def heading(h: str) -> str:
        h = re.sub(r"^You are\b.*$", "Who " + she + " is", h.strip())
        h = re.sub(r"^Your\b", first + "'s", h)
        h = re.sub(r"\byou are\b", f"{she} is" if she != "they" else "they are", h)
        h = re.sub(r"\byou react\b", f"{she} reacts" if she != "they" else "they react", h)
        h = re.sub(r"\byou read\b", f"{she} reads" if she != "they" else "they read", h)
        h = re.sub(r"\bannoys you\b", f"annoys {her if her != 'his' else 'him'}" if she != "they" else "annoys them", h)
        h = re.sub(r"\byou want\b", f"{she} wants" if she != "they" else "they want", h)
        h = re.sub(r"\bmakes you\b", f"makes {'him' if she == 'he' else 'her' if she == 'she' else 'them'}", h)
        h = re.sub(r"\byour\b", her, h)
        h = re.sub(r"\byou\b", she, h)
        return h[:1].upper() + h[1:]

    def flush():
        text = "\n".join(lines).strip()
        if title or text:
            out.append({"title": heading(title) if title else "Who " + she + " is", "text": text})

    for line in body.splitlines():
        m = re.match(r"^#{1,3}\s+(.*)$", line)
        if m:
            flush()
            title, lines = m.group(1), []
        else:
            lines.append(line)
    flush()
    return [s for s in out if s["text"]]


#: How many of a tester's or a journey's tries one reading gives; the page asks for the next ones when wanted.
TRIES_PAGE = 30


def tester_tries(who, pid: str, *, offset: int = 0, limit: int = TRIES_PAGE) -> list[dict]:
    """A tester's tries, newest first, `limit` of them from `offset`, read together (`_Few`)."""
    key = _tester(who, pid).key
    offset, limit = max(0, int(offset or 0)), max(1, min(int(limit or TRIES_PAGE), 100))
    rows = list(_m().Trial.objects.filter(**_whose(who), persona=key).defer("screens")
                .order_by("-created_at", "-number")[offset:offset + limit])
    few = _Few(who, rows)
    return [trial_dict(t, pre=few) for t in rows]


def tester_read(who, pid: str) -> dict:
    """One tester whole: everything written about them, in sections, with their newest tries (`tester_tries`; the
    rest a page at a time: Hades's 748 tries, the newest 100 of them read one by one, took 1.3 s)."""
    r = _tester(who, pid)
    counts = _tester_counts(who)
    tries = tester_tries(who, r.key)
    return {**tester_brief(r), "default": r.key == default_persona(who), "profile": r.profile,
            "running": counts["running"].get(r.key, 0), "paused_all": paused_all(who) is not None,
            "sections": profile_sections(r), "tries": tries, "tries_count": counts["tries"].get(r.key, 0),
            "problems": counts["found"].get(r.key, 0), "created_at": r.created_at, "updated_at": r.updated_at,
            "text": r.profile, "teams": [{"key": k, "name": n} for k, n in _team_names(who).items()]}


def persona_read(who, pid: str) -> dict:
    return tester_read(who, pid)


def _clean_tester(fields: dict) -> dict:
    name = _cut(fields.get("name"), 80)
    if not name:
        raise Refused("A tester needs a name.")
    try:
        age = int(str(fields.get("age") or "").strip() or 0) or None
    except ValueError:
        raise Refused("Their age is a number, such as 41.") from None
    if age is not None and not 12 <= age <= 100:
        raise Refused("Their age is between 12 and 100.")
    them = str(fields.get("them") or "them").strip().lower()
    device = str(fields.get("device") or "phone").strip().lower()
    profile = str(fields.get("profile") or "").strip()[:30000]
    if len(profile) < 80:
        raise Refused("Write more about them: a tester is only as real as what is written about them.")
    return {"name": name, "age": age, "job": _cut(fields.get("job"), 160), "city": _cut(fields.get("city"), 80),
            "short": _cut(fields.get("short"), 200), "them": them if them in THEM else "them",
            "device": device_of(device), "profile": profile}


def add_tester(who, fields: dict, *, made_by: str = "owner") -> dict:
    """A new tester, from the add form or a tool. Their key is their first name, made unique."""
    clean = _clean_tester(fields)
    M = _m()
    taken = set(M.TrialTester.objects.filter(**_whose(who)).values_list("key", flat=True))
    ensure_testers(who)
    taken |= set(M.TrialTester.objects.filter(**_whose(who)).values_list("key", flat=True))
    base = _key_for(clean["name"])
    key, n = base, 2
    # Words the pages' addresses use after /testers are never a tester's key.
    taken |= {"new", "draft", "edit"}
    while key in taken:
        key, n = f"{base}{n}", n + 1
    now = _now()
    M.TrialTester.objects.create(**_whose(who), key=key, made_by=made_by if made_by in ("owner", "rouh") else "owner",
                                 created_at=now, updated_at=now, **clean)
    return tester_read(who, key)


def edit_tester(who, pid: str, fields: dict) -> dict:
    r = _tester(who, pid, archived=False)
    clean = _clean_tester({**tester_brief(r), "profile": r.profile, **{k: v for k, v in fields.items() if v is not None}})
    for k, v in clean.items():
        setattr(r, k, v)
    r.updated_at = _now()
    r.save()
    return tester_read(who, r.key)


def remove_tester(who, pid: str) -> dict:
    """A tester taken off the list: archived, so their old tries still say who did them. Never the one who
    tries every change: another is made that first."""
    r = _tester(who, pid, archived=False)
    if r.key == default_persona(who):
        raise Refused(f"{r.name.split()[0]} tests every change. Make someone else the one who does first.")
    r.archived_at = _now()
    r.save(update_fields=["archived_at"])
    return tester_brief(r)


# --- teams ---------------------------------------------------------------------------------------
#
# Petar, 2 December 2026: "can we setup teams in the testing feature. I want to have separate people for separate
# jobs and it needs to be clear who is who ... Then I want to be able to say what I want to test by team X not person
# X." A team (`TrialTeam`) has a name and its testers; a tester is on one team at most (`TrialTester.team`), so every
# place that names a tester can say which team they are on. Asking a team to test something starts one try for each
# of its testers, all in one job.


def _team_key(name: str) -> str:
    words = re.sub(r"^\s*team\s+", "", str(name or ""), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")[:40] or "team"


def _team_names(who) -> dict:
    """{team key: its name} for every team of this person, in the order they were made."""
    return dict(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id").values_list("key", "name"))


def _tester_teams(who) -> dict:
    """{tester key: team name} for every tester on a team, the removed ones too, so an old try says the team."""
    tn = _team_names(who)
    return {k: tn[t] for k, t in _m().TrialTester.objects.filter(**_whose(who)).exclude(team="").values_list("key", "team")
            if t in tn}


def _team(who, ref):
    """A team by its key or its name, with or without the word team: "UX", "team ux", "Rouh Launch", "rouh-launch"."""
    want = str(ref or "").strip()
    if not want:
        raise NotFound("Say which team.")
    rows = list(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    key = _team_key(want)
    for r in rows:
        if r.key == key or r.name.lower() == want.lower() or _team_key(r.name) == key:
            return r
    raise NotFound(f"There is no team called {want}: there are "
                   + (", ".join(r.name for r in rows) or "none yet") + ".")


def is_team_name(who, ref) -> bool:
    try:
        _team(who, ref)
        return True
    except NotFound:
        return False


def is_tester_name(who, ref) -> bool:
    try:
        _tester(who, ref, archived=False)
        return True
    except NotFound:
        return False


def team_members(who, ref, *, paused_too: bool = True) -> list[dict]:
    """The testers on a team, oldest first, the removed ones left out."""
    t = _team(who, ref)
    tn = {t.key: t.name}
    rows = _tester_rows(who).filter(team=t.key).order_by("created_at", "id")
    return [tester_brief(r, tn) for r in rows if paused_too or r.paused_at is None]


def team_dict(who, t, *, members: list | None = None) -> dict:
    members = members if members is not None else team_members(who, t.key)
    return {"key": t.key, "name": t.name, "members": members, "count": len(members),
            "created_at": t.created_at, "updated_at": t.updated_at}


def team(who, ref) -> dict:
    """One team with its testers, by its key or its name: a team's own page."""
    return team_dict(who, _team(who, ref))


def teams(who) -> list[dict]:
    """Every team with its testers, in the order they were made, and the testers on no team."""
    rows = list(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    tn = {t.key: t.name for t in rows}
    by: dict = {}
    for r in _tester_rows(who).order_by("created_at", "id"):
        by.setdefault(r.team if r.team in tn else "", []).append(tester_brief(r, tn))
    return [team_dict(who, t, members=by.get(t.key, [])) for t in rows]


def team_line(t: dict) -> str:
    return (f"Team {t['name']} ({t['key']}): " + (", ".join(m["first"] for m in t["members"]) or "nobody yet")
            + f". Page: /evolution/testing/team/{t['key']}")


def _testers_named(who, names) -> list:
    """The testers named, from a list or from words: ["Vesela", "Boris"], "Vesela, Boris", "Helia & Hades", or a list
    written out as text, which is how a tool's caller can hand it over."""
    if isinstance(names, str):
        try:
            got = json.loads(names)
            names = got if isinstance(got, list) else [names]
        except ValueError:
            names = [names]
    words = []
    for n in names or []:
        words += [w.strip(" \"'[]") for w in re.split(r"\s*(?:,|&|\+|\band\b)\s*", str(n or ""))]
    names = [w for w in words if w]
    out = []
    for n in names or []:
        r = _tester(who, n, archived=False)
        if r not in out:
            out.append(r)
    return out


def team_create(who, name: str, members=None) -> dict:
    """A new team, with the testers named on it (each moved off any team they were on)."""
    name = _cut(name, 60)
    name = re.sub(r"^\s*team\s+", "", name, flags=re.I).strip()
    if not name:
        raise Refused("A team needs a name, such as UX.")
    key = _team_key(name)
    if key in ("new", "none"):
        raise Refused(f"A team cannot be called {name}.")
    M = _m()
    if M.TrialTeam.objects.filter(**_whose(who), key=key).exists():
        raise Refused(f"There is a team called {name} already.")
    rows = _testers_named(who, members)
    now = _now()
    M.TrialTeam.objects.create(**_whose(who), key=key, name=name, created_at=now, updated_at=now)
    for r in rows:
        r.team, r.updated_at = key, now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, _team(who, key))


def team_rename(who, ref, name: str) -> dict:
    """A team called something else. Its key, and so its address, changes with it; its testers come along."""
    t = _team(who, ref)
    name = re.sub(r"^\s*team\s+", "", _cut(name, 60), flags=re.I).strip()
    if not name:
        raise Refused("Say the team's new name.")
    key = _team_key(name)
    M = _m()
    if key != t.key and M.TrialTeam.objects.filter(**_whose(who), key=key).exists():
        raise Refused(f"There is a team called {name} already.")
    from django.db import transaction

    with transaction.atomic():
        M.TrialTester.objects.filter(**_whose(who), team=t.key).update(team=key, updated_at=_now())
        t.key, t.name, t.updated_at = key, name, _now()
        t.save(update_fields=["key", "name", "updated_at"])
    return team_dict(who, t)


def team_add(who, ref, members) -> dict:
    """Testers put on a team. A tester is on one team, so one already on another moves."""
    t = _team(who, ref)
    rows = _testers_named(who, members)
    if not rows:
        raise Refused("Say which testers to put on the team.")
    now = _now()
    for r in rows:
        r.team, r.updated_at = t.key, now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, t)


def team_remove(who, ref, members) -> dict:
    """Testers taken off a team: they stay testers, on no team."""
    t = _team(who, ref)
    rows = _testers_named(who, members)
    if not rows:
        raise Refused("Say which testers to take off the team.")
    off = [r for r in rows if r.team == t.key]
    if not off:
        raise Refused(", ".join(r.name.split()[0] for r in rows) + f" {'is' if len(rows) == 1 else 'are'} not on team {t.name}.")
    now = _now()
    for r in off:
        r.team, r.updated_at = "", now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, t)


def team_delete(who, ref) -> dict:
    """A team taken away. Its testers stay testers, on no team, and their old tries are untouched."""
    t = _team(who, ref)
    M = _m()
    names = [r.name.split()[0] for r in _tester_rows(who, archived=True).filter(team=t.key)]
    M.TrialTester.objects.filter(**_whose(who), team=t.key).update(team="", updated_at=_now())
    t.delete()
    return {"key": t.key, "name": t.name, "freed": names}


def set_tester_team(who, pid: str, ref: str) -> dict:
    """One tester's team, from their page: a team's key, or "" for none."""
    r = _tester(who, pid, archived=False)
    r.team = _team(who, ref).key if str(ref or "").strip() else ""
    r.updated_at = _now()
    r.save(update_fields=["team", "updated_at"])
    return tester_read(who, r.key)


def set_team_paused(who, ref, on: bool) -> dict:
    """Every tester on a team paused or resumed at once, from the header's Who runs (Petar, 2 December 2026: the row
    of a tick for every tester was "too many now"). The others are untouched."""
    t = _team(who, ref)
    now = _now()
    q = _m().TrialTester.objects.filter(**_whose(who), team=t.key, archived_at__isnull=True)
    if on:
        q.filter(paused_at__isnull=True).update(paused_at=now, updated_at=now)
    else:
        q.update(paused_at=None, updated_at=now)
    return team_dict(who, t)


def team_keys(who, ref) -> list[str]:
    """The keys of a team's testers, the removed ones too, for narrowing a list to what the team did."""
    t = _team(who, ref)
    return list(_m().TrialTester.objects.filter(**_whose(who), team=t.key).values_list("key", flat=True))


DRAFT = """You write the profile of a made-up person who will test an app called Rouh, a personal assistant on the phone and computer. The person is played by a model, so the profile is written TO them, in the second person ("You are ...", "You live ..."), and it must be detailed and concrete enough that they behave like a real, particular person: their patience, how they read, which words they know and which they do not, what annoys them.

Write it in plain English. Make the person ordinary and believable, never a software developer unless asked. Keep any real person's name, address or company out of it: everyone in it is made up.

Answer with one JSON object and nothing else:
{"name": "first and last name", "age": a number, "job": "their job and where, in a few words", "city": "the city", "short": "one line on who they are, such as: 41, head of HR in Plovdiv, does almost everything on her iPhone", "them": "her, him or them", "device": "phone, tablet or desk: the screen they use most", "profile": "the whole profile in Markdown"}

The profile starts with a heading "# You are <name>" and a paragraph of who they are, then has exactly these sections, each a "## " heading with several sentences or a short list under it, in this order:
""" + "\n".join("- " + s for s in SECTIONS)


async def draft_tester(who, sentence: str) -> dict:
    """A whole tester written by Rouh from one sentence, for the person to read and change before it is kept."""
    from rouh import llm

    sentence = _cut(sentence, 600)
    if len(sentence) < 8:
        raise Refused("Describe them in a sentence first, such as: a retired teacher in Varna who is wary of apps.")
    got = await llm.ask(WRITE_USE, system=DRAFT, messages=f"Write the profile of this person: {sentence}",
                        max_tokens=6000, who=who, read_only=True, timeout=240, subject="a new tester")
    data = _json_in(got.text) or {}
    if not data.get("profile") or not data.get("name"):
        raise Refused("Rouh's answer could not be turned into a profile this time. Press the button again in a "
                      "minute, or fill in the boxes below yourself. Nothing was saved.")
    out = {k: data.get(k) for k in ("name", "age", "job", "city", "short", "them", "device", "profile")}
    out["profile"] = str(out.get("profile") or "").strip()
    return out


def system_for(who, pid: str, goal: str, page: str = "") -> str:
    """The tester's whole context: their profile, the brief, the goal and how to test. Nothing else.

    A try that begins on a site that is not Rouh (https://rouh.land, a post, a shop) is always a newcomer's:
    there the tester does not have Rouh and has never seen it. Petar, 2 December 2026: Helia read rouh.land
    "as someone who already has Rouh" (try 479), and Hades as a beginner "whose friend set it up" (478),
    because only a goal beginning "New to Rouh." kept BRIEF's two weeks and the friend from them."""
    goal = goal.strip()
    if goal.startswith(BLIND):
        return "\n\n".join([persona_text(who, pid), "## What is happening now\n\n" + goal[len(BLIND):].strip(),
                            BLIND_GUIDANCE])
    new = goal.startswith(NEWCOMER)
    if new:
        goal = goal[len(NEWCOMER):].strip()
    new = new or bool(outside_url(page))
    return "\n\n".join([persona_text(who, pid), "## Rouh\n\n" + (NEW_BRIEF if new else BRIEF),
                        "## What you want to do now\n\n" + goal, GUIDANCE])


# --- small helpers -------------------------------------------------------------------------------


def _whose(who) -> dict:
    return {"org_id": str(who.org_id), "user_id": str(who.user_id)}


def _m():
    from rouh import models

    return models


def _now() -> float:
    return time.time()


def _cut(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def screen_name(title: str, key: str = "") -> str:
    """A screen as a person would name it: the browser tab's words without Rouh's own name after them."""
    name = re.sub(r"\s+[-–|]\s*Rouh\s*$", "", _cut(title, 200)).strip()
    return name if name and name != "Rouh" else ("Rouh's first screen" if key in ("", "/") else name or key)


def screen_key(url: str) -> str:
    """Which screen an address is, the same for every one of its kind: the path, with every number
    in it taken out (`/evolution/testing/12` is `/evolution/testing/#`), and no query. A page of a site that is
    not Rouh keeps its site in front (`rouh.land/`, `rouh.land/synapse`): Petar, 2 December 2026, Helia's try of
    https://rouh.land said "(/)" at every step, and its problems were filed with those of Rouh's own first screen."""
    raw = str(url or "").strip()
    host = ""
    if outside_url(raw):
        host = re.match(r"^[a-z]+://([^/?#\s]+)", raw, flags=re.I).group(1).rsplit("@", 1)[-1].lower()
        host = re.sub(r"^www\.", "", host)
    path = re.sub(r"^[a-z]+://[^/?#]+", "", raw, flags=re.I).split("?", 1)[0].split("#", 1)[0]
    path = re.sub(r"(?<=/)(?:[A-Z]{2,5}-)?\d+(?=/|$)", "#", path or "/")
    path = path.rstrip("/") or "/"
    return host + path if host else path


def shots_dir(who, trial_id: int) -> Path:
    from rouh.config import config

    return Path(config.data_dir) / "trials" / re.sub(r"[^\w.-]", "_", str(who.org_id)) / str(int(trial_id))


def _json_in(text: str) -> dict | None:
    """The first whole JSON object in a model's words, fenced or not, with words around it or not."""
    text = str(text or "")
    decoder = json.JSONDecoder()
    best = None
    i = text.find("{")
    while i >= 0:
        try:
            got, _ = decoder.raw_decode(text, i)
        except ValueError:
            got = None
        if isinstance(got, dict):
            if "do" in got or "ending" in got or "matches" in got:
                return got
            best = best or got
        i = text.find("{", i + 1)
    return best


#: The kinds of row numbered from a counter: a try, a journey, a job and a problem.
COUNTED = ("Trial", "TrialJob", "TrialRequest", "TrialProblem")


def _number_next(model, who) -> int:
    """The next number of a try, a journey, a job or a problem, taken from its counter (`TrialCounter`), which only
    ever goes up. A number is never given out twice, even after its row was taken out (Petar, 2 December 2026: a
    new try of Helia's got 479 again, the number of a deleted try, and showed that try's pictures; "make sure you
    never reuse an old number/old run for new one"). A counter used for the first time starts from the highest
    number there is; after that the rows left never lower it."""
    from django.db import IntegrityError, transaction
    from django.db.models import Max

    M = _m()
    kind = model.__name__
    for _ in range(3):
        try:
            with transaction.atomic():
                row = M.TrialCounter.objects.select_for_update().filter(**_whose(who), kind=kind).first()
                if row is None:
                    top = int(model.objects.filter(**_whose(who)).aggregate(n=Max("number"))["n"] or 0)
                    row = M.TrialCounter.objects.create(**_whose(who), kind=kind, last=top)
                # A row numbered by hand (a merge, a self-check) never lets the counter fall behind it.
                top = int(model.objects.filter(**_whose(who), number__gt=row.last).aggregate(n=Max("number"))["n"] or 0)
                row.last = max(row.last, top) + 1
                row.save(update_fields=["last"])
                return row.last
        except IntegrityError:
            continue  # two first uses at once: the other made the counter, so take from it
    raise RuntimeError(f"no number could be taken for a {kind}")


def _retire_numbers(who, **highest) -> None:
    """The numbers of rows taken out, {kind: number}: their counters are made to be past them, so they are never
    given out again, even by a counter that had never been used before they went."""
    from django.db.models import Max

    M = _m()
    models_of = {"Trial": M.Trial, "TrialJob": M.TrialJob, "TrialRequest": M.TrialRequest, "TrialProblem": M.TrialProblem}
    for kind, n in highest.items():
        if not n or kind not in models_of:
            continue
        row = M.TrialCounter.objects.select_for_update().filter(**_whose(who), kind=kind).first()
        if row is None:
            top = int(models_of[kind].objects.filter(**_whose(who)).aggregate(n=Max("number"))["n"] or 0)
            M.TrialCounter.objects.create(**_whose(who), kind=kind, last=max(top, int(n)))
        elif row.last < int(n):
            row.last = int(n)
            row.save(update_fields=["last"])


# --- what is shown ------------------------------------------------------------------------------

#: What the owner made of a problem, as the page says it. "" is not looked at yet.
#: Not a problem is no longer one of them (Petar, 23 November 2026): Won't fix with a reason is the one way to set
#: a problem aside, and migration 0276 turned every old one into it. A not_a_problem still met (an old row, an old
#: caller) reads as Won't fix, never as an error.
VERDICTS = {"": "Not looked at yet", "wont_fix": "Won't fix",
            "decided": "Decided how to fix it", "sent": "Sent as feedback"}
#: The verdicts that set a problem aside: it no longer fails a trial, and it is not on the open list.
SET_ASIDE = ("wont_fix", "not_a_problem")
#: The page's filter of where a problem stands.
STANDINGS = ("open", "decided", "fixed", "set_aside", "all")


def _verdict(p) -> str:
    """The verdict as it is shown: an old not_a_problem reads as wont_fix."""
    return "wont_fix" if p.verdict == "not_a_problem" else p.verdict


def _reason(p) -> str:
    """Why it won't be fixed; an old not_a_problem says so in its reason."""
    if p.verdict == "not_a_problem":
        return ("Not a problem: " + p.reason.strip()) if (p.reason or "").strip() else "Not a problem"
    return p.reason


def standing(p) -> str:
    """Where one problem stands, in one word the page filters by: fixed (its wave of fixes finished, or a passing
    trial got past it),
    set_aside (won't fix), decided (decided or sent as feedback) or open."""
    if p.status == "closed":
        return "fixed"
    if p.verdict in SET_ASIDE:
        return "set_aside"
    if p.verdict in ("decided", "sent"):
        return "decided"
    return "open"


def _names(who) -> dict:
    """Every tester's key and first name, the removed ones too, so an old try still says who did it."""
    return {r.key: (r.name.split() or [r.key])[0] for r in _tester_rows(who, archived=True)}


def shot_key(t) -> str:
    """What makes a try's screenshot addresses its own: its row's id, which no other try ever has, even one given
    the same number after it was taken out."""
    return str(t.id)


class _Stand:
    """A problem as far as where it stands goes (`standing`): its status and verdict, and nothing else."""

    __slots__ = ("status", "verdict")

    def __init__(self, status, verdict):
        self.status, self.verdict = status, verdict


class _Read:
    """Everything one reading of the Trials page stands on, each read once (`GET /api/trials`, `shell`).

    20 December 2026: that reading took 42.7 s live, 17.5 s of it in 264 queries, because the jobs, the job list, the
    counts and the forty newest tries each read the tries, the journeys, the sightings and the problems again, and each
    of the forty tries read its own job, request, sightings, problems and first try one query at a time: a sightings
    query by try is a whole scan of the table, which has no index by try. Behind a busy chat turn every query waits for
    Python's lock, so the fewer the better: here the whole of it is about a dozen, whatever the counts. Only the two
    fields of a problem that say where it stands are read, never its long words."""

    #: What the jobs and the job list read of a try: never its ending, its screens or its words.
    TRY_FIELDS = ("id", "org_id", "user_id", "number", "persona", "state", "round", "managed", "mode", "job_id",
                  "created_at", "device", "void_at")

    def __init__(self, who):
        from django.db import connection

        settle_waves(who)
        M, w = _m(), _whose(who)
        self.tries = list(M.Trial.objects.filter(**w).order_by("created_at", "number").only(*self.TRY_FIELDS))
        self.journeys = list(M.TrialJob.objects.filter(**w).order_by("number"))
        self.requests = {r.id: r for r in M.TrialRequest.objects.filter(**w)}
        sightings, problems = M.TrialSighting._meta.db_table, M.TrialProblem._meta.db_table
        with connection.cursor() as cur:
            # For each try, the different problems it found that are still on the list, with the ones that are not
            # plain open by where they stand: one row a try, added up by the database, rather than every sighting
            # (48 thousand live) and every problem (27 thousand) read into Python one row at a time.
            cur.execute(
                "SELECT s.trial_id, array_agg(DISTINCT s.problem_id), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status = 'closed'), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status <> 'closed' AND p.verdict = ANY(%s)), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status <> 'closed' AND p.verdict IN ('decided', 'sent')) "
                f"FROM {sightings} s JOIN {problems} p ON p.id = s.problem_id AND p.org_id = s.org_id "
                "AND p.user_id = s.user_id WHERE s.org_id = %s AND s.user_id = %s AND s.trial_id IS NOT NULL "
                "GROUP BY s.trial_id", [list(SET_ASIDE), w["org_id"], w["user_id"]])
            self.found, settled = {}, _Standings()
            for tid, ids, fixed, aside, decided in cur.fetchall():
                self.found[tid] = set(ids)
                for got, stand in ((fixed, _Standings.FIXED), (aside, _Standings.ASIDE), (decided, _Standings.DECIDED)):
                    for pid in got or ():
                        settled[pid] = stand
            # Every problem a try found is on the list (the join above), and one not settled is open.
            self.problems = settled
            # Where every problem stands, counted by the database.
            cur.execute(f"SELECT status, verdict, count(*) FROM {problems} WHERE org_id = %s AND user_id = %s "
                        "GROUP BY status, verdict", [w["org_id"], w["user_id"]])
            self.by = {k: 0 for k in ("open", "decided", "fixed", "set_aside")}
            for st, v, n in cur.fetchall():
                self.by[standing(_Stand(st, v))] += n
        # The testers (the removed ones too, so an old try still says who did it) and the teams, once, for the
        # tries' names and teams here and for `testers_page`.
        self.testers = _tester_rows_light(who)
        self.teams = list(M.TrialTeam.objects.filter(**w).order_by("created_at", "id"))
        team_names = {t.key: t.name for t in self.teams}
        self.names, self.teams_of = {}, {}
        for r in self.testers:
            self.names[r.key] = (r.name.split() or [r.key])[0]
            if r.team and r.team in team_names:
                self.teams_of[r.key] = team_names[r.team]
        self.journey = {j.id: j for j in self.journeys}
        self.journey_names: dict = {}
        for j in self.journeys:
            if j.request_id:
                self.journey_names.setdefault(j.request_id, []).append(j.name)
        self.number_of = {t.id: t.number for t in self.tries}


class _Few:
    """What `trial_dict` reads beside a try, for a short list of tries (a tester's, a journey's, the newest), each
    read once for all of them: the same attributes as `_Read`, for these tries only. Without it each try in a list
    read its own journey, job, sightings, problems and first try (a tester's 100 tries: 941 queries, 1.3 s)."""

    def __init__(self, who, tries: list):
        M, w = _m(), _whose(who)
        ids = [t.id for t in tries]
        self.testers = _tester_rows_light(who)
        # bounded: the person's teams, a handful.
        team_names = {t.key: t.name for t in M.TrialTeam.objects.filter(**w)}
        self.names, self.teams_of = {}, {}
        for r in self.testers:
            self.names[r.key] = (r.name.split() or [r.key])[0]
            if r.team and r.team in team_names:
                self.teams_of[r.key] = team_names[r.team]
        self.journey = {j.id: j for j in M.TrialJob.objects.filter(**w, id__in={t.job_id for t in tries if t.job_id})}
        rids = {j.request_id for j in self.journey.values() if j.request_id}
        self.requests = {r.id: r for r in M.TrialRequest.objects.filter(**w, id__in=rids)} if rids else {}
        self.journey_names: dict = {}
        if rids:
            # bounded: the journeys of the jobs on screen.
            for rid, name in (M.TrialJob.objects.filter(**w, request_id__in=rids).order_by("number")
                              .values_list("request_id", "name")):
                self.journey_names.setdefault(rid, []).append(name)
        # bounded: the sightings of the tries on screen.
        seen = list(M.TrialSighting.objects.filter(**w, trial_id__in=ids).values_list("trial_id", "problem_id")
                    .distinct()) if ids else []
        self.problems = {pid: _Stand(st, v) for pid, st, v in M.TrialProblem.objects.filter(
            **w, id__in={pid for _, pid in seen}).values_list("id", "status", "verdict")} if seen else {}
        self.found: dict = {}
        for tid, pid in seen:
            if pid in self.problems:
                self.found.setdefault(tid, set()).add(pid)
        firsts = {t.first_id for t in tries if t.first_id}
        self.number_of = dict(M.Trial.objects.filter(**w, id__in=firsts).values_list("id", "number")) if firsts else {}


class _Standings(dict):
    """{problem id: where it stands} for the problems a try found: the ones read, and open for every other one."""

    OPEN, FIXED, ASIDE, DECIDED = _Stand("open", ""), _Stand("closed", ""), _Stand("open", "wont_fix"), _Stand("open", "decided")

    def __missing__(self, key):
        return self.OPEN

    def __contains__(self, key):
        return True


def trial_dict(t, *, steps: bool = False, names: dict | None = None, teams_of: dict | None = None,
               pre: _Read | None = None) -> dict:
    """One try. With `pre` (`_Read`) everything beside the try's own row is taken from it, with no query."""
    who = _Whose(t.org_id, t.user_id)
    if pre is not None:
        names, teams_of = pre.names, pre.teams_of
    names = names if names is not None else _names(who)
    out = {"number": t.number, "persona": t.persona, "persona_name": names.get(t.persona) or t.persona.title(),
           "team_name": (teams_of if teams_of is not None else _tester_teams(who)).get(t.persona, ""),
           "goal": t.goal, "subject": t.subject or t.page or "", "gene": t.gene, "page": t.page,
           "round": t.round, "first": None, "state": t.state, "passed": t.state == "passed",
           "managed": t.managed, "nearly_gave_up": t.nearly_gave_up, "ending": t.ending, "steps": t.steps,
           "seconds": round(t.seconds or 0), "problems": t.problems, "why": t.why, "by": t.by, "run_id": t.run_id,
           "model": t.model, "created_at": t.created_at, "started_at": t.started_at, "ended_at": t.ended_at,
           "job": None, "job_name": "", "mode": t.mode or "auto",
           "mode_name": MODE_NAMES.get(t.mode or "auto", t.mode),
           "device": device_of(getattr(t, "device", "")), "device_name": DEVICE_NAMES[device_of(getattr(t, "device", ""))],
           "outside": bool(outside_url(t.page)), "key": shot_key(t),
           # Not counted (Petar, 8 December 2026): kept, but left out of its journey's counts and result.
           "void": ({"at": t.void_at, "why": t.void_why, "by": t.void_by}
                    if getattr(t, "void_at", None) else None)}
    if t.job_id:
        if pre is not None:
            j = pre.journey.get(t.job_id)
        else:
            j = _m().TrialJob.objects.filter(id=t.job_id, org_id=t.org_id, user_id=t.user_id).first()
        if j is not None:
            out["job"], out["job_name"] = j.number, j.name
            if pre is not None:
                r = pre.requests.get(j.request_id) if j.request_id else None
                title = request_title(r, pre.journey_names.get(r.id, [])) if r is not None else ""
            else:
                r = _request_row(j)
                title = request_title(r) if r is not None else ""
            out["request"] = {"number": r.number, "title": title} if r is not None else None
    # How many of the problems it found are still not fixed, so a try says it without opening it.
    if pre is not None:
        rows = [pre.problems[i] for i in pre.found.get(t.id, ()) if i in pre.problems]
    else:
        ids = set(_m().TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
                  .values_list("problem_id", flat=True))
        rows = list(_m().TrialProblem.objects.filter(id__in=ids, org_id=t.org_id, user_id=t.user_id)) if ids else []
    out["open"] = sum(1 for p in rows if standing(p) in ("open", "decided"))
    # How many different problems it found, the same unit as "open": `problems` is what the try wrote
    # down, where one problem can be counted twice (the Trials pages, 7 November 2026).
    out["found_n"] = len(rows)
    # One count of problems wherever a try is read, the page's: the different problems it found. What the tester
    # said, with one problem told twice, is kept as "problems_said" (Petar, 2 December 2026: Helia's 479 said 106
    # problems on its page and 139 to Rouh).
    out["problems_said"] = t.problems
    if rows or t.state not in ("queued", "running"):
        out["problems"] = len(rows)
    if t.first_id and pre is not None:
        out["first"] = pre.number_of.get(t.first_id)
    elif t.first_id:
        out["first"] = _m().Trial.objects.filter(id=t.first_id, org_id=t.org_id, user_id=t.user_id).values_list(
            "number", flat=True).first()
    if steps:
        walk = _m().TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("n")
        out["walk"] = [{"n": s.n, "at": s.at, "url": s.url, "screen": s.screen, "title": screen_name(s.title, s.screen),
                        "name": s.name,
                        # Said only for a blind try: elsewhere it can be a password typed at a sign-in.
                        **({"typed": (s.action or {}).get("text") or ""} if str(t.goal or "").startswith(BLIND) else {}),
                        "shot": bool(s.shot), "see": s.see, "think": s.think, "does": s.does,
                        "model": s.model, "refused": s.refused or [], "refusals": s.refusals or [],
                        "answers": s.answers or None, "found": s.found or []} for s in walk]
        seen = list(_m().TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("at"))
        probs = {p.id: p for p in rows}
        notes = _note_counts(who, list(probs))
        # Which of them wait on the owner's choice, read once for the whole try: asked for each problem, the longest
        # try's page made 367 queries of it and took 2.4 s (20 December 2026).
        reviewed = _reviewed_ids(who, list(probs))
        local = local_numbers(who, t)
        out["found"] = [{**problem_brief(probs[s.problem_id], notes=notes, reviewed=reviewed), "local": local.get(s.problem_id),
                         "step": s.step, "quote": s.quote,
                         "how_bad": s.how_bad, "worst": probs[s.problem_id].how_bad}
                        for s in seen if s.problem_id in probs]
        out["found"].sort(key=lambda f: (HOW_BAD.index(f["how_bad"]) if f["how_bad"] in HOW_BAD else 9, f["step"] or 0))
        closed = _m().TrialProblem.objects.filter(closed_by=t.id, org_id=t.org_id, user_id=t.user_id)
        out["closed"] = [{"number": p.number, "what": p.what} for p in closed]
        # The waves of fixes from this try, newest last, and for each problem the newest wave it is in.
        out["waves"] = waves(who, t)
        latest: dict = {}
        for w in out["waves"]:
            for n in w["problems"]:
                latest[n] = w
        for f in out["found"]:
            w = latest.get(f["number"])
            f["wave"] = ({"number": w["number"], "state": w["state"], "started_at": w["started_at"],
                          "ended_at": w["ended_at"]} if w else None)
    return out


def listing(who, *, persona_id: str = "", since: float | None = None, limit: int = 200, job: int | None = None,
            team: str = "", pre: _Read | None = None) -> list[dict]:
    if pre is not None and not (persona_id or team or since or job):
        # The newest tries whole but for the screens each one went through, which a try in a list never shows.
        return [trial_dict(t, pre=pre) for t in
                _m().Trial.objects.filter(**_whose(who)).defer("screens").order_by("-created_at", "-number")[:limit]]
    settle_waves(who)
    q = _m().Trial.objects.filter(**_whose(who))
    if persona_id:
        q = q.filter(persona=_tester(who, persona_id).key)
    if team:
        q = q.filter(persona__in=team_keys(who, team))
    if since:
        q = q.filter(created_at__gte=since)
    if job:
        q = q.filter(job_id=_job(who, job).id)
    rows = list(q.defer("screens").order_by("-created_at", "-number")[:limit])
    few = _Few(who, rows)
    return [trial_dict(t, pre=few) for t in rows]


def _trial(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no trial {number}.") from None
    t = _m().Trial.objects.filter(**_whose(who), number=n).first()
    if t is None:
        raise NotFound(f"There is no trial {n}.")
    return t


def one(who, number) -> dict:
    settle_waves(who)
    return trial_dict(_trial(who, number), steps=True)


def local_numbers(who, t) -> dict:
    """Each problem of this try and its number within it, {problem id: n}: 1, 2, 3 ... by the step it was first met
    at (problems of no one step last), then the order it was found. A number once given is kept: a problem new to
    the try is numbered after its last (Petar, 22 November 2026). Existing tries were numbered by migration 0271."""
    from django.db import transaction

    M = _m()
    mine = M.TrialProblemNumber.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
    have = dict(mine.values_list("problem_id", "n"))
    first: dict = {}
    for pid, step, at, sid in (M.TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
                               .values_list("problem_id", "step", "at", "id")):
        rank = (step if step else 10 ** 6, at, sid)
        if pid not in first or rank < first[pid]:
            first[pid] = rank
    if all(pid in have for pid in first):
        return have
    with transaction.atomic():
        # One at a time per try, so two readers never give two problems the same number.
        M.Trial.objects.select_for_update().filter(id=t.id).first()
        have = dict(mine.values_list("problem_id", "n"))
        n = max(have.values(), default=0)
        rows = []
        for pid in sorted(first, key=first.get):
            if pid not in have:
                n += 1
                have[pid] = n
                rows.append(M.TrialProblemNumber(org_id=t.org_id, user_id=t.user_id, trial_id=t.id, problem_id=pid, n=n))
        M.TrialProblemNumber.objects.bulk_create(rows)
    return have


def _numbers_of(who, ids) -> dict:
    """For each problem id, its numbers in the tries it was met in, the first try first: [{"trial", "n"}]."""
    M = _m()
    rows = list(M.TrialProblemNumber.objects.filter(**_whose(who), problem_id__in=list(ids)).values_list("problem_id", "trial_id", "n"))
    tnum = dict(M.Trial.objects.filter(**_whose(who), id__in={r[1] for r in rows}).values_list("id", "number"))
    out: dict = {}
    for pid, tid, n in rows:
        if tid in tnum:
            out.setdefault(pid, []).append({"trial": tnum[tid], "n": n})
    for v in out.values():
        v.sort(key=lambda x: x["trial"])
    return out


def shot_path(who, number, step: int, *, key: str | None = None) -> Path | None:
    """One step's screenshot. With `key`, only when it is that try's own key (`trial_dict`'s "key")."""
    t = _trial(who, number)
    if key is not None and str(key) != shot_key(t):
        return None
    s = _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who), n=int(step)).first()
    if s is None or not s.shot:
        return None
    path = shots_dir(who, t.id) / s.shot
    return path if path.is_file() else None


# --- jobs ----------------------------------------------------------------------------------------
#
# Petar: "I want a list of jobs. Each job will have multiple tries and has to say who did it, but only
# when I click on the job." A job is what is being tested; a try is one tester's go at it.


def _job(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no job {number}.") from None
    j = _m().TrialJob.objects.filter(**_whose(who), number=n).first()
    if j is None:
        raise NotFound(f"There is no job {n}.")
    return j


def _job_problems(who, job_ids: list) -> dict:
    """For each job: the ids of the problems its tries found."""
    M = _m()
    trial_job = dict(M.Trial.objects.filter(**_whose(who), job_id__in=job_ids, void_at__isnull=True)
                     .values_list("id", "job_id"))
    out: dict = {}
    for tid, pid in M.TrialSighting.objects.filter(**_whose(who), trial_id__in=list(trial_job)).values_list(
            "trial_id", "problem_id"):
        out.setdefault(trial_job[tid], set()).add(pid)
    return out


def job_dict(j, *, tries: list | None = None, latest=None, count: int = 0, problems: list | None = None,
             request=None, request_names: list | None = None) -> dict:
    """A journey (`TrialJob`): its goal, its attempts' count and newest result, and the job it belongs to."""
    probs = problems or []
    r = _request_row(j) if request is None else (request or None)
    out = {"number": j.number, "name": j.name, "goal": j.goal, "covers": j.covers, "page": j.page, "gene": j.gene,
           "request": {"number": r.number, "title": request_title(r, request_names)} if r is not None else None,
           "created_at": j.created_at, "updated_at": j.updated_at, "tries_count": count,
           "open": sum(1 for p in probs if standing(p) in ("open", "decided")),
           "found": len(probs), "latest": None, "last_at": None}
    if latest is not None:
        out["latest"] = {"number": latest.number, "state": latest.state, "round": latest.round,
                         "managed": latest.managed, "mode": latest.mode or "auto"}
        out["last_at"] = latest.created_at
    if tries is not None:
        out["tries"] = tries
    return out


def jobs(who, *, tester: str = "", result: str = "", team: str = "", pre: _Read | None = None) -> list[dict]:
    """Every job, the one tried most lately first, with its latest result, its tries and its open problems.
    Who tried each is not said here: only once a job is opened. Everything is read once (`_Read`), or taken from `pre`."""
    pre = pre or _Read(who)
    rows = pre.journeys
    trials = [t for t in pre.tries if t.job_id in pre.journey]
    by_job: dict = {}
    for t in trials:
        by_job.setdefault(t.job_id, []).append(t)
    # As `_job_problems`: for each job, the problems its counted tries found.
    pids: dict = {}
    for t in trials:
        if not t.void_at and t.id in pre.found:
            pids.setdefault(t.job_id, set()).update(pre.found[t.id])
    probs = pre.problems
    key = _tester(who, tester).key if tester else ""
    crew = set(team_keys(who, team)) if team else set()
    teams_of, names, reqs = pre.teams_of, pre.names, pre.requests
    # A job with no title of its own is named from its journeys: all of them are in `rows` already.
    journeys_of = pre.journey_names
    found_n = {tid: len(ids) for tid, ids in pre.found.items()}
    out = []
    for j in rows:
        mine = by_job.get(j.id, [])
        if key and not any(t.persona == key for t in mine):
            continue
        if team and not any(t.persona in crew for t in mine):
            continue
        # A try marked as not counted is listed, but is neither the journey's result nor one of its attempts' count.
        counted = [t for t in mine if not t.void_at]
        latest = counted[-1] if counted else None
        if result and (latest.state if latest else "none") != result:
            continue
        d = job_dict(j, latest=latest, count=len(counted), problems=[probs[i] for i in pids.get(j.id, ()) if i in probs],
                     request=reqs.get(j.request_id) or False, request_names=journeys_of.get(j.request_id, []))
        # Each attempt in a line: who, its result and how many problems it found (the dashboard's journeys).
        d["attempts"] = [{"number": t.number, "persona": t.persona, "persona_name": names.get(t.persona) or t.persona.title(),
                          "team_name": teams_of.get(t.persona, ""),
                          "state": t.state, "mode": t.mode or "auto", "created_at": t.created_at,
                          "device": device_of(t.device), "device_name": DEVICE_NAMES[device_of(t.device)],
                          "found_n": found_n.get(t.id, 0), "void": bool(t.void_at)} for t in reversed(mine)]
        out.append(d)
    out.sort(key=lambda d: -(d["last_at"] or d["updated_at"] or 0))
    return out


# --- jobs: one request the person gave, holding its journeys ---------------------------------------
#
# Petar, 22 November 2026: "JOB -> JOURNEYS (tries) -> ATTEMPTS (runs)". A job (`TrialRequest`) is one request,
# with the person's own words; a journey (`TrialJob`) is one goal a tester is asked to reach; an attempt (`Trial`)
# is one tester going through a journey.

def _request_row(j):
    if not getattr(j, "request_id", None):
        return None
    return _m().TrialRequest.objects.filter(id=j.request_id, org_id=j.org_id, user_id=j.user_id).first()


def _titled(names: list) -> str:
    names = [n for n in names if n]
    if not names:
        return "A test"
    if len(names) == 1:
        return names[0]
    heads = {n.split(":", 1)[0].strip() for n in names if ":" in n}
    if len(heads) == 1 and all(":" in n for n in names):
        return f"{heads.pop()}: {len(names)} journeys"
    return f"{names[0]}, and {len(names) - 1} more"


def request_title(r, names: list | None = None) -> str:
    """A job's title: its own, or one made from its journeys' names."""
    if r.title:
        return r.title
    if names is None:
        names = list(_m().TrialJob.objects.filter(request_id=r.id, org_id=r.org_id, user_id=r.user_id)
                     .order_by("number").values_list("name", flat=True))
    return _titled(names)


def _one_at_a_time(who) -> None:
    """Hold this person's trials lock until the transaction around the call ends: whoever finds or makes a job or a
    journey does it alone, so two tries of one request never both find nothing and make two. PostgreSQL's
    transaction-level advisory lock, keyed on the person; nothing is held on another database (none is run here)."""
    from django.db import connection

    if connection.vendor != "postgresql":
        return
    import zlib

    key = zlib.crc32(f"trials:{who.org_id}:{who.user_id}".encode("utf-8"))
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [7307, key - (1 << 31)])


def _request_for(who, *, key: str = "", title: str = "", prompt: str = "", source: str = "", number=None,
                 kind: str = ""):
    """The job a new journey goes into: the one named by number, one being started with the same key in the last
    twelve hours (the other journeys of the same request), or a new one."""
    M = _m()
    if number:
        try:
            n = int(str(number).strip().lstrip("#"))
        except (TypeError, ValueError):
            n = 0
        got = M.TrialRequest.objects.filter(**_whose(who), number=n).first()
        if got is not None:
            return got
    key = _cut(key, 400)
    if key:
        got = (M.TrialRequest.objects.filter(**_whose(who), key=key, created_at__gte=_now() - 12 * 3600)
               .order_by("-created_at").first())
        if got is not None:
            if title and not got.title:
                M.TrialRequest.objects.filter(id=got.id).update(title=_cut(title, 160))
            return got
    from django.db import IntegrityError, transaction

    now = _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialRequest.objects.create(**_whose(who), number=_number_next(M.TrialRequest, who),
                                                      title=_cut(title, 160), prompt=str(prompt or "").strip()[:8000],
                                                      source=_cut(source, 20), key=key,
                                                      kind=kind if kind in KINDS else kind_of(source),
                                                      created_at=now, updated_at=now)
        except IntegrityError:
            continue
    raise Refused("The job could not be numbered just now; try again.")


def merge_duplicates(who, *, dry: bool = False, models=None) -> dict:
    """Put back together what tries started side by side made twice, before `_one_at_a_time` held them apart:
    jobs of one request (the same key, the later made within twelve hours of the first, as `_request_for` would
    have found it) become the first of them, and journeys in one job with the same name and goal become the first of
    those. Every attempt, and so every finding and verdict, moves with its journey; only the emptied duplicates go.
    Says what it merged: {"jobs": [[kept, [merged, ...]], ...], "journeys": [...]}, by their numbers. Migration
    0295 runs it once for every person with `models` its own (`Trial`, `TrialJob` and `TrialRequest`)."""
    from django.db import transaction

    M = models or _m()
    out: dict = {"jobs": [], "journeys": []}
    with transaction.atomic():
        _one_at_a_time(who)
        firsts: dict = {}
        for r in M.TrialRequest.objects.filter(**_whose(who)).exclude(key="").order_by("created_at", "number"):
            first = firsts.get(r.key)
            if first is None or r.created_at - first.created_at > 12 * 3600:
                firsts[r.key] = r
                continue
            got = next((g for g in out["jobs"] if g[0] == first.number), None)
            if got is None:
                out["jobs"].append([first.number, [r.number]])
            else:
                got[1].append(r.number)
            if not dry:
                M.TrialJob.objects.filter(**_whose(who), request_id=r.id).update(request_id=first.id)
                fill = {k: getattr(r, k) for k in ("title", "prompt") if getattr(r, k) and not getattr(first, k)}
                M.TrialRequest.objects.filter(id=first.id).update(updated_at=max(first.updated_at, r.updated_at), **fill)
                for k, v in fill.items():
                    setattr(first, k, v)
                r.delete()
        # Journeys: with the jobs above already together (or, on a dry look, as they would be).
        into = {}
        for kept, gone in out["jobs"]:
            for n in gone:
                into[n] = kept
        numbers = dict(M.TrialRequest.objects.filter(**_whose(who)).values_list("id", "number"))
        held: dict = {}
        for j in M.TrialJob.objects.filter(**_whose(who)).exclude(request_id=None).order_by("number"):
            job_no = numbers.get(j.request_id)
            job_no = into.get(job_no, job_no)
            k = (job_no, (j.name or "").strip().lower(), (j.goal or "").strip())
            first = held.get(k)
            if first is None:
                held[k] = j
                continue
            got = next((g for g in out["journeys"] if g[0] == first.number), None)
            if got is None:
                out["journeys"].append([first.number, [j.number]])
            else:
                got[1].append(j.number)
            if not dry:
                M.Trial.objects.filter(**_whose(who), job_id=j.id).update(job_id=first.id)
                fill = {f: getattr(j, f) for f in ("page", "gene", "covers") if getattr(j, f) and not getattr(first, f)}
                M.TrialJob.objects.filter(id=first.id).update(updated_at=max(first.updated_at, j.updated_at), **fill)
                j.delete()
    return out


#: Who started a job (Petar, 22 November 2026): manual is testing the person started (the start form, or asked for in
#: a chat), automatic is testing Rouh started by itself (the switch for automatic testing, a build's own tests).
KINDS = ("manual", "automatic")


def kind_of(source: str = "", mode: str = "") -> str:
    """A new job's kind: manual when the person asked for it (a review, the form, a chat), else automatic."""
    return "manual" if mode == "review" or source in ("chat", "form") else "automatic"


def _request_summaries(who, rows: list, *, attempts: bool = False, pre: _Read | None = None) -> dict:
    """For each job (`TrialRequest.id`): its journeys, attempts, how many journeys a tester finished, and its problems
    by where they stand - found, fixed (by a wave, or a later try that got past it), set aside (Won't fix
    problem), resolved (the two together, everything settled), decided (chosen to fix, not fixed yet) and open (not
    settled: still to decide, or decided and waiting for its fix). With `attempts`, each journey's attempts too."""
    M = _m()
    out = {r.id: {"journeys": [], "attempts_n": 0, "void_n": 0, "finished": 0, "found": 0, "fixed": 0, "set_aside": 0,
                  "resolved": 0, "decided": 0, "open": 0, "last_at": None} for r in rows}
    if not rows:
        return out
    if pre is not None:
        # The whole page's reading, read once (`_Read`): the same rows, filtered here rather than asked for again.
        journeys = [j for j in pre.journeys if j.request_id in out]
        jids = {j.id for j in journeys}
        tries = [t for t in pre.tries if t.job_id in jids]
        # Each try's problems are sets already, every one of them still on the list.
        per_try = {t.id: pre.found[t.id] for t in tries if t.id in pre.found}
        probs = pre.problems
    else:
        journeys = list(M.TrialJob.objects.filter(**_whose(who), request_id__in=list(out)).order_by("number"))
        # Only what a summary says of a try: never its screens, ending or words (the Dashboard's job cards spent
        # 190 ms turning screens nobody showed into Python, 20 December 2026).
        # bounded: the tries of the journeys of the jobs on screen.
        tries = list(M.Trial.objects.filter(**_whose(who), job_id__in=[j.id for j in journeys])
                     .only(*_Read.TRY_FIELDS, "managed", "started_at", "void_why", "void_by")
                     .order_by("created_at", "number"))
        seen = list(M.TrialSighting.objects.filter(**_whose(who), trial_id__in=[t.id for t in tries])
                    .values_list("trial_id", "problem_id").distinct())
        # Only where each stands is read (`standing`), never a problem's long words, and as plain values: thousands
        # of model objects for two fields each took 200 ms (20 December 2026).
        probs = {pid: _Stand(st, v) for pid, st, v in M.TrialProblem.objects.filter(
            **_whose(who), id__in={pid for _, pid in seen}).values_list("id", "status", "verdict")}
    by_j: dict = {}
    for t in tries:
        by_j.setdefault(t.job_id, []).append(t)
    t_job = {t.id: t.job_id for t in tries}
    j_req = {j.id: j.request_id for j in journeys}
    per_req: dict = {}
    per_j: dict = {}
    void = {t.id for t in tries if t.void_at}
    if pre is None:
        per_try = {}
        for tid, pid in seen:
            if pid in probs:
                per_try.setdefault(tid, set()).add(pid)
    for tid, pids in per_try.items():
        if tid in void:
            # A try that does not count keeps its own findings, but they are not its journey's or its job's.
            continue
        per_j.setdefault(t_job[tid], set()).update(pids)
        per_req.setdefault(j_req[t_job[tid]], set()).update(pids)
    names = (pre.names if pre is not None else _names(who)) if attempts else {}
    teams_of = (pre.teams_of if pre is not None else _tester_teams(who)) if attempts else {}

    def tally(d: dict, ids) -> dict:
        for pid in ids:
            st = standing(probs[pid])
            d["found"] += 1
            if st == "fixed":
                d["fixed"] += 1
            elif st == "set_aside":
                d["set_aside"] += 1
            else:
                d["open"] += 1
                if st == "decided":
                    d["decided"] += 1
        d["resolved"] = d["fixed"] + d["set_aside"]
        return d

    for rid, ids in per_req.items():
        tally(out[rid], ids)
    for j in journeys:
        listed = by_j.get(j.id, [])
        mine = [t for t in listed if not t.void_at]
        s = out[j.request_id]
        s["attempts_n"] += len(mine)
        s["void_n"] += len(listed) - len(mine)
        # A journey is finished when any of its testers said they managed it, all the way.
        done = any(t.managed == "yes" for t in mine)
        s["finished"] += 1 if done else 0
        last = mine[-1].created_at if mine else None
        if last and (s["last_at"] or 0) < last:
            s["last_at"] = last
        jd = {"number": j.number, "name": j.name, "goal": j.goal, "covers": j.covers, "page": j.page, "attempts_n": len(mine),
              "finished": done, "last_at": last}
        if attempts:
            jd.update(tally({"found": 0, "fixed": 0, "set_aside": 0, "resolved": 0, "decided": 0, "open": 0},
                            per_j.get(j.id, ())))
            jd["attempts"] = [{"number": t.number, "persona": t.persona,
                               "persona_name": names.get(t.persona) or t.persona.title(), "state": t.state,
                               "team_name": teams_of.get(t.persona, ""), "managed": t.managed, "mode": t.mode or "auto", "created_at": t.created_at,
                               "device": device_of(t.device), "device_name": DEVICE_NAMES[device_of(t.device)],
                               "started_at": t.started_at, "found_n": len(per_try.get(t.id, ())),
                               # Kept and not counted (Petar, 8 December 2026): shown, and left out of every count.
                               "void": ({"why": t.void_why, "by": t.void_by, "at": t.void_at} if t.void_at else None),
                               # Its own problems where they stand now, for the small ring on its row.
                               "tally": tally({"found": 0, "fixed": 0, "set_aside": 0, "resolved": 0, "decided": 0,
                                               "open": 0}, per_try.get(t.id, ()))}
                              for t in reversed(listed)]
        s["journeys"].append(jd)
    return out


def _request_out(r, s: dict) -> dict:
    return {"number": r.number, "title": request_title(r, [j["name"] for j in s["journeys"]]), "prompt": r.prompt,
            "source": r.source, "kind": r.kind if r.kind in KINDS else kind_of(r.source),
            "created_at": r.created_at, "updated_at": r.updated_at,
            "journeys": [j["number"] for j in s["journeys"]],
            "summary": {k: v for k, v in s.items() if k != "journeys"} | {"journeys_n": len(s["journeys"])}}


def requests(who, *, kind: str = "", pre: _Read | None = None) -> list[dict]:
    """Every job, the one tried most lately first: its title, the person's words, whether the person started it
    (manual) or Rouh did (automatic), its journeys' numbers and its summary (`_request_summaries`)."""
    M = _m()
    if pre is not None:
        rows = [r for r in pre.requests.values() if kind not in KINDS or r.kind == kind]
    else:
        q = M.TrialRequest.objects.filter(**_whose(who))
        if kind in KINDS:
            q = q.filter(kind=kind)
        rows = list(q)
    sums = _request_summaries(who, rows, pre=pre)
    out = [_request_out(r, sums[r.id]) for r in rows]
    out = [d for d in out if d["journeys"]]
    out.sort(key=lambda d: -(d["summary"]["last_at"] or d["updated_at"] or d["created_at"] or 0))
    return out


def job_whole(who, number) -> dict:
    """One job whole, for its page: its summary, and each journey with its attempts, newest first, with who did each."""
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no job {number}.") from None
    r = _m().TrialRequest.objects.filter(**_whose(who), number=n).first()
    if r is None:
        raise NotFound(f"There is no job {n}.")
    s = _request_summaries(who, [r], attempts=True)[r.id]
    out = _request_out(r, s)
    out["journeys"] = s["journeys"]
    return out


def job(who, number) -> dict:
    """One job whole: its goal and what it covers, and its tries, newest first, each with who did it."""
    j = _job(who, number)
    M = _m()
    q = M.Trial.objects.filter(**_whose(who), job_id=j.id)
    # Its newest tries, read together (`_Few`): a journey of 92 tries read one by one took 1.1 s (20 December 2026).
    trials = list(q.defer("screens").order_by("-created_at", "-number")[:TRIES_PAGE])
    latest = q.filter(void_at__isnull=True).order_by("-created_at", "-number").first()
    pids = _job_problems(who, [j.id]).get(j.id, set())
    probs = list(M.TrialProblem.objects.filter(**_whose(who), id__in=pids).only("id", "status", "verdict"))
    few = _Few(who, trials)
    out = job_dict(j, tries=[trial_dict(t, pre=few) for t in trials], latest=latest,
                   count=q.filter(void_at__isnull=True).count(), problems=probs)
    out["tries_all"] = q.count()
    return out


def edit_job(who, number, *, name=None, goal=None, covers=None, page=None) -> dict:
    j = _job(who, number)
    if page is not None:
        # Where its tries begin: a page of Rouh by its path, or a public site's whole address (https://rouh.land).
        j.page = _cut(page_of(page), 400)
    if name is not None:
        if not _cut(name, 160):
            raise Refused("A journey needs a name, such as: Sign up and sign in for the first time.")
        j.name = _cut(name, 160)
    if goal is not None:
        j.goal = _cut(goal, 400)
    if covers is not None:
        j.covers = str(covers or "").strip()[:2000]
    j.updated_at = _now()
    j.save()
    return job(who, number)


def delete_try(who, number, *, stopped: bool = False) -> dict:
    """A try taken out for good, as if it never happened, only on the owner's own words (Petar, 2 December 2026:
    Helia's two tries of rouh.land that opened Rouh's Guide instead; the same day, Delete on a test run's page and
    on each run in its journey's list: "make sure when I press delete nothing is left"). Its steps, screenshots,
    sightings, waves of fixes, share links and notices go with it; a problem only it found goes too, and one also
    seen elsewhere keeps its other sightings, counted again from them. A problem it closed by getting past it is
    open again, as it was before it. Its journey and job stay, with no try of it left if it was the last one (Petar
    did not ask for journeys to go): their counts are read from the tries there are, so they are right at once.
    A try still going is taken out only once its run has been stopped (`delete_run`, which says `stopped`).
    Its number is never given out again (`_retire_numbers`)."""
    import shutil

    M = _m()
    t = _trial(who, number)
    if t.state in ("queued", "running") and not stopped:
        raise Refused(f"Test run {t.number} is still going: it can be taken out once it has ended.")
    W = _whose(who)
    sights = list(M.TrialSighting.objects.filter(**W, trial_id=t.id))
    pids = {x.problem_id for x in sights}
    gone, kept = [], []
    from django.db import transaction

    # Every number this takes out stays taken: the try's, and each problem that goes with it.
    numbers = {"Trial": t.number}

    with transaction.atomic():
        waves = list(M.TrialWave.objects.filter(**W, trial_id=t.id).values_list("id", flat=True))
        M.TrialSighting.objects.filter(**W, trial_id=t.id).delete()
        M.TrialProblemNumber.objects.filter(**W, trial_id=t.id).delete()
        M.TrialWave.objects.filter(**W, trial_id=t.id).delete()
        M.TrialStep.objects.filter(**W, trial_id=t.id).delete()
        for p in M.TrialProblem.objects.filter(**W, id__in=pids):
            rest = list(M.TrialSighting.objects.filter(**W, problem_id=p.id).order_by("at"))
            if not rest:
                M.TrialNote.objects.filter(**W, problem_id=p.id).delete()
                M.TrialProblemNumber.objects.filter(**W, problem_id=p.id).delete()
                gone.append(p.number)
                numbers["TrialProblem"] = max(numbers.get("TrialProblem", 0), p.number)
                p.delete()
                continue
            p.count = len(rest)
            p.personas = sorted({x.persona for x in rest if x.persona})
            p.how_bad = min((x.how_bad for x in rest), key=lambda h: HOW_BAD.index(h) if h in HOW_BAD else 9)
            p.first_at, p.last_at = rest[0].at, rest[-1].at
            p.save(update_fields=["count", "personas", "how_bad", "first_at", "last_at"])
            kept.append(p.number)
        # What it closed is open again, as before it: a problem it got past, and one a wave of its own fixed.
        M.TrialProblem.objects.filter(**W, status="closed", closed_by=t.id).update(
            status="open", closed_at=None, closed_by=None, closed_wave=None, closed_note="")
        if waves:
            M.TrialProblem.objects.filter(**W, status="closed", closed_wave__in=waves).update(
                status="open", closed_at=None, closed_by=None, closed_wave=None, closed_note="")
        # A later try that named it as the first of its rounds names nothing now.
        M.Trial.objects.filter(**W, first_id=t.id).update(first_id=None)
        tid = t.id
        _retire_numbers(who, **numbers)
        t.delete()
    shutil.rmtree(shots_dir(who, tid), ignore_errors=True)
    # Its share links name it by number, so they go with it rather than open whatever is given that number next.
    try:
        from rouh import trialshare

        trialshare.forget(who, t.number)
    except Exception:  # noqa: BLE001 - the try is gone either way; a link left over opens "not there any more"
        log.exception("the share links of test run %s could not be taken out", t.number)
    # A notice that pointed at it (Shipped anyway) goes too, rather than open a page that is not there.
    try:
        from rouh import notices

        notices._model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), kind="trials",
                                        link__endswith=f"/evolution/testing/{t.number}").delete()
    except Exception:  # noqa: BLE001 - the try is gone either way
        log.exception("the notices of test run %s could not be taken out", t.number)
    said = (f"Test run {number} is deleted, with {len(gone)} problem{'s' if len(gone) != 1 else ''} only it found"
            + (f"; {len(kept)} also seen in other runs {'keeps its' if len(kept) == 1 else 'keep their'} other sightings"
               if kept else "") + ".")
    return {"number": int(number), "problems_gone": gone, "problems_kept": kept, "journey": _job_no(t.job_id),
            "said": said}


def _number(said) -> int:
    try:
        return int(str(said).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"{said} is not a number.") from None


def journey_number(who, *, journey=None, said=None) -> int | None:
    """The journey a new try goes into, by number. `journey` is a journey's own number (`rouh-trial run --journey`),
    taken as it is. `said` is a number that may be a journey's or a job's (`--job-number`, and the tools that
    called a journey a job), and is taken only when it can mean one journey and nothing else.

    Petar, 8 December 2026, task 207 step 207-09: `rouh-trial jobs` shows "Journey 315: ... (job 99: ...)", and a
    job passed 99, which is also an older journey's number; five tries went into that unrelated journey without a
    word. So a number that is a journey's in one reading and a different job's in the other is refused, naming both
    and what to say instead; a job's number alone is taken only when the job has one journey."""
    if journey not in (None, "", 0, "0"):
        return _job(who, journey).number
    if said in (None, "", 0, "0"):
        return None
    n = _number(said)
    M = _m()
    j = M.TrialJob.objects.filter(**_whose(who), number=n).first()
    r = M.TrialRequest.objects.filter(**_whose(who), number=n).first()
    if j is not None and (r is None or j.request_id == r.id):
        return j.number
    if r is not None:
        names = list(M.TrialJob.objects.filter(**_whose(who), request_id=r.id).order_by("number")
                     .values_list("number", "name"))
        title = request_title(r, [x[1] for x in names])
        if j is None and len(names) == 1:
            return names[0][0]
        theirs = "; ".join(f"journey {a}: {b}" for a, b in names[:6]) or "no journey yet"
        if j is not None:
            raise Refused(f"{n} is two different things: journey {n} is \"{j.name}\", and job {n} is \"{title}\" "
                          f"({theirs}). Say which with --journey <the journey's number>; nothing was started.")
        raise Refused(f"Job {n} (\"{title}\") has {len(names)} journeys ({theirs}). Say which with "
                      f"--journey <its number>; nothing was started.")
    raise NotFound(f"There is no journey or job {n}.")


def void_try(who, number, *, why: str, by: str = "") -> dict:
    """Mark a try as not counted, without deleting anything (Petar, 8 December 2026: "Give a clear way to mark stray
    tries as void or not counting without deleting them, so a job doesn't need to delete to clean up"). It stays in
    its journey's list and keeps its steps, pictures and findings, and is left out of the journey's result, its
    count of attempts and its problems. A try still going may be marked too: nothing is stopped. Any run may do it;
    `count_again` undoes it."""
    why = _cut(why, 400)
    if not why:
        raise Refused("Say why it does not count, such as: it went into the wrong journey.")
    t = _trial(who, number)
    t.void_at, t.void_why, t.void_by = _now(), why, _cut(by, 120)
    t.save(update_fields=["void_at", "void_why", "void_by"])
    return trial_dict(t)


def count_again(who, number) -> dict:
    """A try marked as not counted counts again."""
    t = _trial(who, number)
    t.void_at, t.void_why, t.void_by = None, "", ""
    t.save(update_fields=["void_at", "void_why", "void_by"])
    return trial_dict(t)


def where_it_went(t: dict) -> str:
    """One line saying which journey, and which job, a try went into, so a wrong number shows at once."""
    if not t.get("job"):
        return f"Try {t['number']} is in no journey."
    r = t.get("request") or {}
    return (f"Try {t['number']} went into journey {t['job']}: \"{t.get('job_name') or ''}\""
            + (f", in job {r['number']}: \"{r.get('title') or ''}\"" if r else "") + ".")


def _job_no(job_id) -> int | None:
    return _m().TrialJob.objects.filter(id=job_id).values_list("number", flat=True).first() if job_id else None


async def delete_run(who, number, *, by: str = "") -> dict:
    """Delete on a test run (its page, or its row in its journey's list): a run still going is stopped first, and
    then everything of it is taken out (`delete_try`). Only the run that was started for it alone (Run again, a
    review asked for by hand: `run_alone`) is stopped; a build's own run that is testing itself goes on without
    the try, and so does the run asking (`by`, "run <id>").

    On 8 December 2026 a job running round 0 of task 207's testers deleted five of its own tries, which it had
    started itself; each try named the job's run as its own, so the delete stopped the job in the middle of its
    work, with nothing committed. Since then only `run_alone` is stopped."""
    import asyncio

    from rouh import nightly_feature

    t = await asyncio.to_thread(_trial, who, number)
    going = t.state in ("queued", "running")
    asker = str(by or "").split()[-1] if str(by or "").startswith(("run ", "job ")) else ""
    if (going and t.run_id and t.run_alone and t.run_id != asker
            and nightly_feature.hooks.stop is not None):
        try:
            await nightly_feature.hooks.stop(t.run_id, f"Test run {t.number} was deleted")
        except Exception:  # noqa: BLE001 - the run's further steps find no try and end; the try still goes
            log.exception("the run of test run %s could not be stopped", t.number)
    return await asyncio.to_thread(delete_try, who, number, stopped=going)


def _job_for(who, *, job_no=None, name: str = "", subject: str = "", goal: str = "", page: str = "", gene: str = "",
             first_id: int | None = None):
    """The job a new try belongs to: the one named, its first try's, one already called the same, or a new one."""
    M = _m()
    if job_no:
        return _job(who, job_no)
    if first_id:
        jid = M.Trial.objects.filter(id=first_id, **_whose(who)).values_list("job_id", flat=True).first()
        if jid:
            got = M.TrialJob.objects.filter(id=jid, **_whose(who)).first()
            if got is not None:
                return got
    title = _cut(name or subject or "", 160)
    if title:
        got = M.TrialJob.objects.filter(**_whose(who), name__iexact=title).first()
        if got is not None:
            return got
    if goal:
        got = M.TrialJob.objects.filter(**_whose(who), goal=goal).order_by("-updated_at").first()
        if got is not None:
            return got
    title = title or _cut(goal, 120) or (page or "A page of Rouh")
    from django.db import IntegrityError, transaction

    now = _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialJob.objects.create(**_whose(who), number=_number_next(M.TrialJob, who),
                                                  name=title[:1].upper() + title[1:], goal=_cut(goal, 400),
                                                  page=_cut(page, 400), gene=_cut(gene, 80), created_at=now,
                                                  updated_at=now)
        except IntegrityError:
            continue
    raise Refused("The job could not be numbered just now; try again.")


def job_line(j: dict) -> str:
    latest = j.get("latest") or {}
    state = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
             "broken": "could not finish"}.get(latest.get("state"), "not tried yet")
    r = j.get("request") or {}
    return (f"Journey {j['number']}: {j['name']}" + (f" (job {r['number']}: {r['title']})" if r else "")
            + f" - latest attempt {state}; {j['tries_count']} attempts; {j['open']} problems "
            f"open. Goal: {j['goal'] or '-'}  Page: /evolution/testing/"
            + (f"job/{r['number']}" if r else f"journey/{j['number']}"))


# --- the short index the model reads first ------------------------------------------------------
#
# Petar, 2 December 2026: one `trials` call that only had to find Helia's runs answered with every journey and
# its whole goal, 123,317 tokens of one call's 175,261. So a list is an index, one short line a run or a journey,
# and the whole of one is opened by its number (read, job). Nothing is cut: every line is there, page by page,
# and every detail is in the whole view.

STATE_WORDS = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
               "broken": "could not finish"}


def tries_index(who, *, persona_id: str = "", job: int | None = None, request: int | None = None,
                state: str = "", device: str = "", since: float | None = None, team: str = "") -> list[dict]:
    """Every try that matches, newest first, as the few fields of its line in the index: never cut, read in a
    handful of queries whatever their number."""
    M = _m()
    q = M.Trial.objects.filter(**_whose(who))
    if persona_id:
        q = q.filter(persona=_tester(who, persona_id).key)
    if team:
        q = q.filter(persona__in=team_keys(who, team))
    if job:
        q = q.filter(job_id=_job(who, job).id)
    if request:
        r = M.TrialRequest.objects.filter(**_whose(who), number=int(request)).first()
        if r is None:
            raise NotFound(f"There is no job {request}.")
        q = q.filter(job_id__in=list(M.TrialJob.objects.filter(**_whose(who), request_id=r.id).values_list("id", flat=True)))
    if state:
        q = q.filter(state=state)
    if device:
        q = q.filter(device=device_of(device))
    if since:
        q = q.filter(created_at__gte=since)
    rows = list(q.order_by("-created_at", "-number").values(
        "number", "persona", "state", "device", "mode", "created_at", "job_id"))
    jobs_by = {j["id"]: j for j in M.TrialJob.objects.filter(**_whose(who), id__in={r["job_id"] for r in rows if r["job_id"]})
               .values("id", "number", "name", "request_id")}
    reqs = dict(M.TrialRequest.objects.filter(**_whose(who), id__in={j["request_id"] for j in jobs_by.values()
                                                                     if j["request_id"]}).values_list("id", "number"))
    names, teams_of = _names(who), _tester_teams(who)
    out = []
    for r in rows:
        j = jobs_by.get(r["job_id"]) or {}
        out.append({"number": r["number"], "persona": r["persona"], "team_name": teams_of.get(r["persona"], ""),
                    "persona_name": names.get(r["persona"]) or r["persona"].title(), "state": r["state"],
                    "device_name": DEVICE_NAMES[device_of(r["device"])], "mode": r["mode"] or "auto",
                    "created_at": r["created_at"], "job": j.get("number"), "job_name": j.get("name") or "",
                    "request": reqs.get(j.get("request_id"))})
    return out


def try_index_line(t: dict) -> str:
    """One try in the index: number, date, tester, journey, job, screen, result."""
    when = time.strftime("%Y-%m-%d", time.localtime(t["created_at"]))
    return (f"Try {t['number']} | {when} | {t['persona_name']}" + (f" ({t['team_name']})" if t.get("team_name") else "") + " | "
            + (f"journey {t['job']}" if t.get("job") else "no journey")
            + (f" | job {t['request']}" if t.get("request") else "")
            + f" | {t['device_name'].lower()} | {STATE_WORDS.get(t['state'], t['state'])}"
            + (" | review" if t.get("mode") == "review" else ""))


def journey_index_line(j: dict) -> str:
    """One journey in the index: number, name, job, attempts, latest result and date, open problems. Its goal and
    its attempts one by one are in the whole view (job)."""
    latest = j.get("latest") or {}
    when = time.strftime("%Y-%m-%d", time.localtime(j["last_at"])) if j.get("last_at") else "never"
    r = j.get("request") or {}
    return (f"Journey {j['number']}: {j['name']}" + (f" | job {r['number']}" if r else "")
            + f" | {j['tries_count']} attempts | latest {STATE_WORDS.get(latest.get('state'), 'not tried yet')}, {when}"
            + f" | {j['open']} open problems")


def page_of_index(lines: list[str], *, offset: int = 0, most: int = 100) -> tuple[list[str], str]:
    """A page of an index, and the sentence that says which lines it is and how to reach the rest: a long index
    is read page by page, never cut without saying so."""
    offset = max(0, int(offset or 0))
    most = max(1, int(most or 100))
    page = lines[offset:offset + most]
    return page, page_said(len(lines), offset=offset, most=most, shown=len(page))


def page_said(total: int, *, offset: int = 0, most: int = 100, shown: int = 0) -> str:
    """The sentence that says which lines a page of an index is, for a page the database cut (`page_of_index`)."""
    offset, most = max(0, int(offset or 0)), max(1, int(most or 100))
    if total <= most and not offset:
        return ""
    said = f"lines {offset + 1}-{offset + shown} of {total}" if shown else f"nothing from line {offset + 1}: there are {total}"
    nxt = f"; the next page is offset {offset + most}" if offset + most < total else "; this is the last page"
    return f"This page shows {said}{nxt}, or narrow it with the filters."


# --- problems ------------------------------------------------------------------------------------


def _note_counts(who, ids: list) -> dict:
    out: dict = {}
    if ids:
        for pid in _m().TrialNote.objects.filter(**_whose(who), problem_id__in=ids, kind="said").values_list(
                "problem_id", flat=True):
            out[pid] = out.get(pid, 0) + 1
    return out


def _reviewed_ids(who, ids) -> set:
    """Of these problems, the ones a review the owner asked for found: those wait on the owner's choice."""
    if not ids:
        return set()
    # One query: the reviews are a subquery, never their ids read into Python and sent back (1,244 live).
    reviews = _m().Trial.objects.filter(**_whose(who), mode="review").values("id")
    # bounded: the sightings of the problems given.
    return set(_m().TrialSighting.objects.filter(**_whose(who), problem_id__in=list(ids), trial_id__in=reviews)
               .values_list("problem_id", flat=True))


def problem_brief(p, *, notes: dict | None = None, reviewed: set | None = None, waves: dict | None = None) -> dict:
    """A problem as every place that shows it shows it: where it stands, the owner's verdict, its discussion's size,
    and whether it waits on the owner's choice (found by a review they asked for, and not decided yet)."""
    if reviewed is None:
        reviewed = _reviewed_ids(_Whose(p.org_id, p.user_id), [p.id])
    return {"awaiting_choice": p.id in reviewed and p.status == "open" and not p.verdict,"number": p.number, "what": p.what, "how_bad": p.how_bad, "count": p.count, "status": p.status,
            "standing": standing(p), "verdict": _verdict(p), "verdict_name": VERDICTS.get(_verdict(p), p.verdict),
            "decision": p.decision, "reason": _reason(p), "expected": p.expected, "actual": p.actual, "fix": p.fix,
            "screen": p.screen, "screen_name": p.screen_name or p.screen or "", "source": p.source,
            "personas": p.personas or [], "notes": (notes or {}).get(p.id, 0), "feedback_id": p.feedback_id,
            "verdict_at": p.verdict_at, "fixed_by_wave": _wave_of(p, waves)}


def problem_dict(p, *, sightings: bool = True, notes: bool = False, names: dict | None = None,
                 numbers: dict | None = None, pre: dict | None = None) -> dict:
    """One problem whole. `pre` is what `problem_dicts` read once for a whole list; without it, it is read here."""
    who = _Whose(p.org_id, p.user_id)
    nums = (numbers if numbers is not None else _numbers_of(who, [p.id])).get(p.id, [])
    brief = (problem_brief(p, notes=pre["notes"], reviewed=pre["reviewed"], waves=pre["waves"]) if pre
             else problem_brief(p, notes=_note_counts(who, [p.id])))
    tt = pre["teams_of"] if pre and "teams_of" in pre else _tester_teams(who)
    out = {**brief, "numbers": nums, "home": nums[0] if nums else None,
           "persona_teams": {k: tt[k] for k in (p.personas or []) if tt.get(k)},
           "gene": p.gene, "closed_at": p.closed_at,
           "closed_by": None, "closed_note": p.closed_note, "first_at": p.first_at, "last_at": p.last_at,
           "verdict_at": p.verdict_at}
    if p.closed_by:
        if pre:
            t = pre["trials"].get(p.closed_by)
            out["closed_by"] = t.number if t is not None else None
        else:
            out["closed_by"] = _m().Trial.objects.filter(id=p.closed_by, org_id=p.org_id, user_id=p.user_id).values_list(
                "number", flat=True).first()
    if sightings:
        names = names if names is not None else _names(who)
        teams_of = tt
        if pre:
            rows = pre["sightings"].get(p.id, [])
            trials, jobs_of = pre["trials"], pre["jobs"]
            shots = {(r.trial_id, r.step): (r.trial_id, r.step) in pre["shots"] for r in rows
                     if r.trial_id and r.step is not None}
        else:
            rows = list(_m().TrialSighting.objects.filter(problem_id=p.id, org_id=p.org_id, user_id=p.user_id)
                        .order_by("-at")[:40])
            trials = {t.id: t for t in _m().Trial.objects.filter(id__in={r.trial_id for r in rows if r.trial_id},
                                                                  org_id=p.org_id, user_id=p.user_id)}
            jobs_of = {j.id: j for j in _m().TrialJob.objects.filter(
                id__in={t.job_id for t in trials.values() if t.job_id}, org_id=p.org_id, user_id=p.user_id)}
            shots = {}
            for r in rows:
                if r.trial_id and r.step is not None:
                    shots[(r.trial_id, r.step)] = _m().TrialStep.objects.filter(
                        trial_id=r.trial_id, n=r.step, org_id=p.org_id, user_id=p.user_id).exclude(shot="").exists()
        out["sightings"] = []
        for r in rows:
            t = trials.get(r.trial_id)
            j = jobs_of.get(t.job_id) if t is not None and t.job_id else None
            out["sightings"].append({
                "quote": r.quote, "how_bad": r.how_bad, "source": r.source, "persona": r.persona,
                "persona_name": names.get(r.persona) or r.persona.title(), "trial": t.number if t else None,
                "team_name": teams_of.get(r.persona, "") if r.persona else "",
                "trial_key": shot_key(t) if t else None,
                "round": t.round if t else None, "mode": (t.mode or "auto") if t else "", "job": j.number if j else None,
                "job_name": j.name if j else "",
                "step": r.step, "shot": bool(shots.get((r.trial_id, r.step))), "chat": r.chat, "at": r.at})
        out["jobs"] = sorted({(s["job"], s["job_name"]) for s in out["sightings"] if s["job"]})
        out["jobs"] = [{"number": n, "name": name} for n, name in out["jobs"]]
    if notes:
        out["thread"] = [{"who": n.who, "kind": n.kind, "text": n.text, "at": n.at}
                         for n in _m().TrialNote.objects.filter(problem_id=p.id, org_id=p.org_id, user_id=p.user_id)
                         .order_by("at", "id")]
    return out


def _wave_of(p, waves: dict | None = None) -> dict | None:
    """The wave that fixed a problem, as the page says it on the green tick's hover: its try, its number, and when.
    `waves` is {id: (wave, its try's number)}, read once for a whole list."""
    if not p.closed_wave or p.status != "closed":
        return None
    if waves is not None:
        w, t = waves.get(p.closed_wave) or (None, None)
        if w is None:
            return None
        return {"trial": t, "number": w.number,
                "at": w.ended_at or p.closed_at or w.started_at}
    w = _m().TrialWave.objects.filter(id=p.closed_wave, org_id=p.org_id, user_id=p.user_id).first()
    if w is None:
        return None
    t = _m().Trial.objects.filter(id=w.trial_id, org_id=p.org_id, user_id=p.user_id).values_list("number", flat=True).first()
    return {"trial": t, "number": w.number, "at": w.ended_at or p.closed_at or w.started_at}


def _rank(p) -> tuple:
    order = {"open": 0, "decided": 1, "set_aside": 2, "fixed": 3}
    return (order.get(standing(p), 9), HOW_BAD.index(p.how_bad) if p.how_bad in HOW_BAD else 9, -p.count, -p.last_at)


#: Where a problem stands, as `standing` says it, for the database to filter and order by.
_DECIDED = ("decided", "sent")


def _standing_q(status: str):
    from django.db.models import Q

    if status == "fixed":
        return Q(status="closed")
    if status == "set_aside":
        return ~Q(status="closed") & Q(verdict__in=SET_ASIDE)
    if status == "decided":
        return ~Q(status="closed") & Q(verdict__in=_DECIDED)
    return ~Q(status="closed") & ~Q(verdict__in=SET_ASIDE + _DECIDED)


def _seen_again():
    """Decided or sent, and hit again by a later try's sighting: the fix did not hold (the page's `seenAgain`)."""
    from django.db.models import Exists, OuterRef

    later = _m().TrialSighting.objects.filter(org_id=OuterRef("org_id"), user_id=OuterRef("user_id"),
                                              problem_id=OuterRef("id"), at__gt=OuterRef("verdict_at"))
    return Exists(later)


def _awaiting_q(who):
    """Found by a review the owner asked for, and not decided yet: waiting on their choice (`problem_brief`)."""
    from django.db.models import Exists, OuterRef, Q

    reviews = _m().Trial.objects.filter(**_whose(who), mode="review").values("id")
    seen = _m().TrialSighting.objects.filter(org_id=OuterRef("org_id"), user_id=OuterRef("user_id"),
                                             problem_id=OuterRef("id"), trial_id__in=reviews)
    return Q(status="open") & Q(verdict="") & Exists(seen)


def problem_query(who, *, status: str = "", source: str = "", persona_id: str = "", screen: str | None = None,
                  since: float | None = None, job: int | None = None, trial: int | None = None, team: str = "",
                  bad: str = "", again: bool | None = None):
    """The problems a list asks for, as a query the database answers: never every problem read into Python to be
    filtered there (23 thousand open, live, 20 December 2026). `status` is where they stand (open, decided, fixed,
    set_aside, awaiting, all; closed is fixed); `again` keeps only the decided ones seen again after (True) or the
    others (False); `screen` None is every screen, "" the ones on no screen."""
    from django.db.models import Q

    status = "fixed" if status == "closed" else status
    M = _m()
    q = M.TrialProblem.objects.filter(**_whose(who))
    if source in ("persona", "owner"):
        q = q.filter(source=source)
    if screen is not None:
        q = q.filter(screen=screen)
    if bad in HOW_BAD:
        q = q.filter(how_bad=bad)
    if job or trial:
        tries = (M.Trial.objects.filter(**_whose(who), job_id=_job(who, job).id).values("id")
                 if job else [_trial(who, trial).id])
        q = q.filter(id__in=M.TrialSighting.objects.filter(**_whose(who), trial_id__in=tries).values("problem_id"))
    if status in ("open", "decided", "fixed", "set_aside"):
        q = q.filter(_standing_q(status))
    elif status == "awaiting":
        q = q.filter(_awaiting_q(who))
    if again is not None:
        q = q.filter(_standing_q("decided")).annotate(_again=_seen_again()).filter(_again=bool(again))
    if persona_id:
        q = q.filter(personas__contains=[_tester(who, persona_id).key])
    if team:
        crew = team_keys(who, team)
        any_of = Q(pk__in=[])
        for k in crew:
            any_of |= Q(personas__contains=[k])
        q = q.filter(any_of)
    if since:
        q = q.filter(last_at__gte=since)
    return q


def _ranked(q):
    """Open first, then decided, set aside and fixed; within each the worst, then the most seen, then the newest
    (`_rank`), ordered by the database."""
    from django.db.models import Case, IntegerField, Value, When

    stand = Case(When(status="closed", then=Value(3)), When(verdict__in=SET_ASIDE, then=Value(2)),
                 When(verdict__in=_DECIDED, then=Value(1)), default=Value(0), output_field=IntegerField())
    bad = Case(*[When(how_bad=b, then=Value(i)) for i, b in enumerate(HOW_BAD)], default=Value(9),
               output_field=IntegerField())
    return q.annotate(_stand=stand, _bad=bad).order_by("_stand", "_bad", "-count", "-last_at", "-number")


def problems(who, *, status: str = "", source: str = "", persona_id: str = "", screen: str = "",
             since: float | None = None, job: int | None = None, trial: int | None = None, team: str = "",
             limit: int | None = None, offset: int = 0) -> list[dict]:
    """The list: open first, then decided, set aside and fixed; within each the worst and the most seen first.
    `status` is where they stand (open, decided, fixed, set_aside, all; closed is fixed). With `limit`, only that
    many from `offset`; the page always asks for a page of them (`problems_page`)."""
    settle_waves(who)
    q = _ranked(problem_query(who, status=status, source=source, persona_id=persona_id, screen=screen or None,
                              since=since, job=job, trial=trial, team=team))
    offset = max(0, int(offset or 0))
    rows = list(q[offset:offset + int(limit)] if limit else q[offset:] if offset else q)
    return problem_dicts(who, rows)


def problem_dicts(who, rows: list) -> list[dict]:
    """`problem_dict` for many problems at once, the same dicts, read in a handful of queries for the whole list
    rather than about ten for each problem: the Testing page's list of 900 problems took 3,500 queries, 2 s on an
    idle server and 30 s and more beside a chat turn, since every query hands Python's lock away (1 December 2026)."""
    if not rows:
        return []
    M, W = _m(), _whose(who)
    ids = [p.id for p in rows]
    names = _names(who)
    teams_of = _tester_teams(who)
    numbers = _numbers_of(who, ids)
    notes = _note_counts(who, ids)
    reviewed = _reviewed_ids(who, ids)
    sights: dict = {}
    for r in M.TrialSighting.objects.filter(**W, problem_id__in=ids).order_by("-at"):
        got = sights.setdefault(r.problem_id, [])
        if len(got) < 40:
            got.append(r)
    trial_ids = {r.trial_id for v in sights.values() for r in v if r.trial_id} | {p.closed_by for p in rows if p.closed_by}
    wave_ids = {p.closed_wave for p in rows if p.closed_wave and p.status == "closed"}
    waves = {w.id: w for w in M.TrialWave.objects.filter(**W, id__in=wave_ids)} if wave_ids else {}
    trial_ids |= {w.trial_id for w in waves.values()}
    trials_by = {t.id: t for t in M.Trial.objects.filter(**W, id__in=trial_ids).only(
        "id", "number", "round", "mode", "job_id")} if trial_ids else {}
    job_ids = {t.job_id for t in trials_by.values() if t.job_id}
    jobs_of = {j.id: j for j in M.TrialJob.objects.filter(**W, id__in=job_ids).only("id", "number", "name")} if job_ids else {}
    shot_trials = {r.trial_id for v in sights.values() for r in v if r.trial_id and r.step is not None}
    shots = set(M.TrialStep.objects.filter(**W, trial_id__in=shot_trials).exclude(shot="").values_list(
        "trial_id", "n")) if shot_trials else set()
    waves = {i: (w, trials_by[w.trial_id].number if w.trial_id in trials_by else None) for i, w in waves.items()}
    pre = {"notes": notes, "reviewed": reviewed, "sightings": sights, "trials": trials_by, "jobs": jobs_of,
           "shots": shots, "waves": waves, "teams_of": teams_of}
    return [problem_dict(p, names=names, numbers=numbers, pre=pre) for p in rows]


def _problem(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no problem {number}.") from None
    p = _m().TrialProblem.objects.filter(**_whose(who), number=n).first()
    if p is None:
        raise NotFound(f"There is no problem {n}.")
    return p


def problem(who, number) -> dict:
    return problem_dict(_problem(who, number), notes=True)


def _new_problem(who, *, what: str, screen: str, screen_name: str, how_bad: str, source: str, personas: list,
                 gene: str = "", now: float | None = None, expected: str = "", actual: str = "", fix: str = ""):
    from django.db import IntegrityError, transaction

    M = _m()
    now = now or _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialProblem.objects.create(
                    **_whose(who), number=_number_next(M.TrialProblem, who), screen=screen, screen_name=screen_name,
                    what=what, how_bad=how_bad, source=source, personas=personas, gene=gene, count=1,
                    first_at=now, last_at=now, expected=_cut(expected, 600), actual=_cut(actual, 600),
                    fix=_cut(fix, 800))
        except IntegrityError:
            continue
    raise Refused("The problem could not be numbered just now; try again.")


def _source_of(who, source: str, persona_id: str) -> tuple[str, str]:
    """"owner" (the owner's own words) or "persona" with the tester's key."""
    source = str(source or "").strip().lower()
    if source in ("", "owner", "petar", "me", "you", "person") and not persona_id:
        return "owner", ""
    return "persona", _tester(who, persona_id or source).key


def record(who, *, what: str, quote: str = "", screen: str = "", screen_name: str = "", how_bad: str = "confused",
           source: str = "owner", persona_id: str = "", gene: str = "", chat: str = "") -> dict:
    """A problem put on the list by hand: one of the owner's confusions, or one a tester hit outside a trial.
    An open problem with the same words on the same screen is seen again instead of written twice."""
    what = _cut(what, 300)
    if not what:
        raise Refused("Say what the problem is, in one short line.")
    bad = str(how_bad or "confused").lower().strip()
    bad = bad if bad in HOW_BAD else "confused"
    src, pid = _source_of(who, source, persona_id)
    key = screen_key(screen) if screen else ""
    name = _cut(screen_name, 200) or (screen_name_of_key(key) if key else "")
    row = (_m().TrialProblem.objects.filter(**_whose(who), status="open", screen=key, what__iexact=what).first())
    if row is not None:
        return sighting(who, row.number, quote=quote or what, how_bad=bad, source=src, persona_id=pid, chat=chat)
    now = _now()
    row = _new_problem(who, what=what, screen=key, screen_name=name, how_bad=bad, source=src,
                       personas=[pid] if pid else [], gene=_cut(gene, 80), now=now)
    _m().TrialSighting.objects.create(**_whose(who), problem_id=row.id, quote=_cut(quote or what, 1200), how_bad=bad,
                                      source=src, persona=pid, chat=_cut(chat, 120), at=now)
    return problem_dict(row)


def screen_name_of_key(key: str) -> str:
    """A name for a screen known only by its address: the last words of it."""
    parts = [p for p in key.split("/") if p and p != "#"]
    return " ".join(parts[-2:]).replace("-", " ").capitalize() if parts else "Rouh's first screen"


def sighting(who, number, *, quote: str, how_bad: str = "", source: str = "owner", persona_id: str = "",
             trial: int | None = None, step: int | None = None, chat: str = "") -> dict:
    """One more time a problem on the list was seen: its count goes up and the words are kept with it."""
    p = _problem(who, number)
    quote = _cut(quote, 1200)
    if not quote:
        raise Refused("Say what was said or seen, in the words it was said in.")
    bad = str(how_bad or p.how_bad).lower().strip()
    bad = bad if bad in HOW_BAD else p.how_bad
    src, pid = _source_of(who, source, persona_id)
    trial_id = _trial(who, trial).id if trial else None
    now = _now()
    p.count += 1
    p.last_at = now
    p.how_bad = _worse(p.how_bad, bad)
    if pid and pid not in (p.personas or []):
        p.personas = list(p.personas or []) + [pid]
    p.save(update_fields=["count", "last_at", "how_bad", "personas"])
    _m().TrialSighting.objects.create(**_whose(who), problem_id=p.id, trial_id=trial_id,
                                      step=int(step) if step is not None and trial_id else None, quote=quote,
                                      how_bad=bad, source=src, persona=pid, chat=_cut(chat, 120), at=now)
    return problem_dict(p)


def reopen(who, number, *, note: str = "") -> dict:
    """A closed problem back on the open list, when it turns out not to be fixed. Closing is never by hand:
    only a passing trial that visits its screen closes one."""
    p = _problem(who, number)
    if p.status != "open":
        p.status, p.closed_at, p.closed_by, p.closed_wave = "open", None, None, None
        p.closed_note = _cut(f"Opened again: {note}" if note else "Opened again.", 400)
        p.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
    return problem_dict(p)


# --- a problem's discussion and the owner's verdict ----------------------------------------------
#
# Petar: "for each try, I want to see the different problems and discuss them." He writes, Rouh answers
# in the thread on the Smart tier with the problem, its screenshot and the try in front of it, and from
# there he sets it aside (won't fix, with why), decides how it is fixed (which the builder of the
# next round reads, `rouh-trial problems --status decided`), or sends it as feedback to Gene therapy.


def set_verdict(who, number, verdict: str, *, decision: str = "", feedback_id: str = "", reason: str = "") -> dict:
    """The owner's verdict on a problem, said in its thread as one line. "" takes a verdict back. Won't fix keeps
    why (`reason`, Petar, 22 November 2026), for reading later why problems were declined."""
    p = _problem(who, number)
    verdict = str(verdict or "").strip().lower().replace(" ", "_").replace("'", "")
    if verdict in ("not", "not_a_problem"):
        # No longer a choice (23 November 2026): an old caller's Not a problem is Won't fix, saying so.
        verdict, reason = "wont_fix", ("Not a problem: " + str(reason).strip()) if str(reason or "").strip() else "Not a problem"
    verdict = {"won't_fix": "wont_fix", "wontfix": "wont_fix", "undo": "", "open": "",
               "feedback": "sent"}.get(verdict, verdict)
    if verdict not in VERDICTS:
        raise Refused("A verdict is wont_fix (with why), decided (with how to fix it), sent, or nothing.")
    decision = str(decision or "").strip()[:3000]
    if verdict == "decided" and not decision:
        raise Refused("Say how it should be fixed: \"Fix it like this: ...\".")
    now = _now()
    if verdict == "decided" and p.status == "closed":
        # A fixed problem ticked again is chosen for a new wave: it is open until that wave has finished.
        p.status, p.closed_at, p.closed_by, p.closed_wave = "open", None, None, None
        p.closed_note = "Chosen again for a new wave."
        p.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
    p.verdict, p.verdict_at = verdict, now if verdict else None
    p.decision = decision if verdict == "decided" else (p.decision if verdict == "sent" else "")
    reason = str(reason or "").strip()[:3000]
    p.reason = reason if verdict == "wont_fix" else ""
    if feedback_id:
        p.feedback_id = _cut(feedback_id, 80)
    p.verdict_was = ""
    p.save(update_fields=["verdict", "verdict_at", "decision", "reason", "feedback_id", "verdict_was"])
    line = {"": "Taken back: it is open again.",
            "wont_fix": "Marked as won't fix" + (f": {reason}" if reason else "."), "decided": f"Decided: {decision}",
            "sent": "Sent as feedback, to Rouh's list of changes to itself (Gene therapy)."}[verdict]
    _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="owner", kind="verdict", text=line, at=now)
    return problem(who, number)


TALK = """You are Rouh, a personal assistant, talking with ‹owner›, the person you belong to, about one usability problem a made-up test person ran into while trying a page of Rouh on their phone. You are shown the problem, every time it was seen with the tester's own words, the try it came from step by step, the discussion so far, and the screenshot of the moment.

Answer ‹owner›'s last message in the thread. Be short and plain: two to five sentences, no headings, no jargon, no code. Say what you think is really going on for the tester and why, and when it helps, suggest one concrete way to fix it on the screen. If ‹owner› seems to be deciding, say in one line what you would mark it as: Won't fix (and why), or Fix it like this: <how>. Never pretend you changed anything: you only talk here."""


def _talk_context(who, p) -> tuple[str, str | None]:
    """The problem, its sightings, the try it was first seen in, and the thread, as text; and one screenshot."""
    d = problem_dict(p, notes=True)
    lines = [f"Problem {d['number']}: {d['what']}", f"How bad: {HOW_BAD_NAMES.get(d['how_bad'], d['how_bad'])}",
             f"On the screen: {d['screen_name'] or 'somewhere in Rouh'}", f"Where it stands: {VERDICTS.get(d['verdict'])}"
             + (" (fixed: " + (f"wave {d['fixed_by_wave']['number']} fixed it" if d.get("fixed_by_wave")
                                   else "a later try got past it") + ")" if d["status"] == "closed" else "")]
    for k, label in (("expected", "What should have happened"), ("actual", "What happened"), ("fix", "Suggested fix"),
                     ("decision", "Decided fix"), ("reason", "Why it won't be fixed")):
        if d.get(k):
            lines.append(f"{label}: {d[k]}")
    lines.append("")
    lines.append("Every time it was seen:")
    for s in d.get("sightings") or []:
        lines.append(f"- {s['persona_name'] if s['source'] == 'persona' else '‹owner›'}"
                     + (f", try {s['trial']} step {s['step']} ({s['job_name']})" if s.get("trial") else "")
                     + f": \"{s['quote']}\"")
    shot = None
    first = next((s for s in reversed(d.get("sightings") or []) if s.get("trial")), None)
    if first:
        t = _trial(who, first["trial"])
        lines += ["", f"The try: {d['sightings'][0]['persona_name']} wanted to: {t.goal}"]
        for s in _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("n")[:MOST_STEPS]:
            lines.append(f"Step {s.n} ({screen_name(s.title, s.screen)}): saw: {s.see} | thought: {s.think} | did: {s.does}")
        if t.ending:
            lines.append(f"Ending: managed it: {t.managed or '-'}. {t.ending}")
        if first.get("shot"):
            path = shot_path(who, first["trial"], first["step"])
            if path is not None:
                shot = base64.b64encode(path.read_bytes()).decode("ascii")
    lines += ["", "The discussion so far:"]
    for n in d.get("thread") or []:
        reader = n["who"].startswith("guest:") and n["who"][len("guest:"):]
        # A note from somebody the testing run is shared with (`rouh/trialshare.py`), in their own words.
        lines.append(f"{'‹owner›' if n['who'] == 'owner' else ('A person it is shared with, ' + reader) if reader else 'Rouh'}: "
                     f"{n['text']}")
    return "\n".join(lines), shot


async def say(who, number, text: str) -> dict:
    """The owner writes in a problem's thread, and Rouh answers there. The owner's words are kept even when
    Rouh cannot answer just now, and the answer says why."""
    import asyncio

    from rouh import llm, owner

    text = str(text or "").strip()[:4000]
    if not text:
        raise Refused("Write something first.")
    p = await asyncio.to_thread(_problem, who, number)
    await asyncio.to_thread(lambda: _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="owner",
                                                                  kind="said", text=text, at=_now()))
    context, shot = await asyncio.to_thread(_talk_context, who, p)
    content: list[dict] = []
    if shot:
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": shot}})
    content.append({"type": "text", "text": await asyncio.to_thread(owner.say, context + "\n\nAnswer ‹owner›'s last message.", who)})
    system = await asyncio.to_thread(owner.say, TALK, who)
    error = "it said nothing"
    try:
        got = await llm.ask(TALK_USE, system=system, messages=[{"role": "user", "content": content}],
                            max_tokens=900, who=who, read_only=True, timeout=180, subject=f"problem {p.number}")
        reply, model = got.text.strip(), got.model
    except Exception as exc:  # noqa: BLE001 - the owner's words are kept, and the thread says Rouh could not answer
        log.exception("trials: problem %s could not be answered", p.number)
        reply, model = "", ""
        error = str(exc).strip() or type(exc).__name__
    if reply:
        await asyncio.to_thread(lambda: _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="rouh",
                                                                      kind="said", text=reply[:6000], model=model[:80],
                                                                      at=_now()))
    out = await asyncio.to_thread(problem, who, number)
    if not reply:
        out["unanswered"] = f"Rouh could not answer just now ({error[:200]}). Your words are kept."
    return out


def feedback_text(who, number) -> str:
    """One problem as a report for Gene therapy: what, where, steps, expected, actual, how to fix, in plain words."""
    d = problem(who, number)
    s = next((x for x in d.get("sightings") or [] if x.get("trial")), None)
    lines = [f"Trials, problem {d['number']}: {d['what']}", "",
             f"Where: {d['screen_name'] or 'somewhere in Rouh'}" + (f" ({d['screen']})" if d["screen"] else ""),
             f"How bad: {HOW_BAD_NAMES.get(d['how_bad'], d['how_bad'])}, seen {d['count']} "
             f"time{'' if d['count'] == 1 else 's'}"]
    if s:
        lines.append(f"Found by {s['persona_name']} in try {s['trial']}, step {s['step']} ({s['job_name']}): "
                     f"/evolution/testing/{s['trial']}")
    for k, label in (("expected", "What should have happened"), ("actual", "What happened"),
                     ("decision", "Fix it like this"), ("fix", "Suggested fix")):
        if d.get(k):
            lines += ["", f"{label}: {d[k]}"]
    quotes = [x for x in d.get("sightings") or [] if x.get("quote")][:3]
    if quotes:
        lines += ["", "In their words:"] + [f"- \"{x['quote']}\" ({x['persona_name'] if x['source'] == 'persona' else 'me'})"
                                            for x in quotes]
    lines += ["", f"The problem's page: /evolution/testing/problem/{d['number']}"]
    return "\n".join(lines)


def page_of_gene(key: str) -> str:
    """The address a gene's page opens at, from its manifest, or ""."""
    from rouh import genes

    for m in genes.read():
        if m.get("id") == key:
            return str(m.get("route") or "")
    return ""


def counts(who, *, pre: _Read | None = None) -> dict:
    if pre is not None:
        by = dict(pre.by)
        return {"trials": len(pre.tries), "jobs": len(pre.journeys), "open": by["open"] + by["decided"],
                "closed": by["fixed"], **{"by": by}}
    settle_waves(who)
    # Only the two fields where a problem stands is read from (`standing`): the whole rows cost the page's list
    # a second reading of every problem.
    rows = list(_m().TrialProblem.objects.filter(**_whose(who)).only("id", "status", "verdict"))
    by = {k: 0 for k in ("open", "decided", "fixed", "set_aside")}
    for p in rows:
        by[standing(p)] += 1
    return {"trials": _m().Trial.objects.filter(**_whose(who)).count(), "jobs": _m().TrialJob.objects.filter(
        **_whose(who)).count(), "open": by["open"] + by["decided"], "closed": by["fixed"], **{"by": by}}


def screens(who) -> list[dict]:
    """Every screen a problem is on, for the page's filter."""
    seen: dict[str, str] = {}
    for key, name in _m().TrialProblem.objects.filter(**_whose(who)).values_list("screen", "screen_name"):
        if key not in seen or (name and not seen[key]):
            seen[key] = name or key
    # The owner's words in a chat have no screen: they are found by who said them, not by where.
    return [{"key": k, "name": v or "Somewhere in Rouh"} for k, v in sorted(seen.items(), key=lambda kv: kv[1]) if k]


def line_for_model(t: dict) -> str:
    state = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
             "broken": "could not finish"}.get(t["state"], t["state"])
    when = time.strftime("%Y-%m-%d", time.localtime(t["created_at"]))
    return (f"Trial {t['number']} ({when}): {t['persona_name']}" + (f" of team {t['team_name']}" if t.get("team_name") else "") + f" tried {t['job_name'] or t['subject'] or 'a page'}"
            f"{' (journey ' + str(t['job']) + (', job ' + str(t['request']['number']) if t.get('request') else '') + ')' if t.get('job') else ''}"
            f", round {t['round']} of "
            f"{ROUNDS}, on a {(t.get('device_name') or 'Phone').lower()}, {state}; managed it: {t['managed'] or '-'}; {t['steps']} steps; {t['problems']} problems. "
            f"Goal: {t['goal']}" + (f"  Began at: {t['page']}" if t.get("outside") else "") + f"  Page: /evolution/testing/{t['number']}"
            + (f"  NOT COUNTED: {(t['void'] or {}).get('why') or 'marked so'}" if t.get("void") else ""))


def problem_line(p: dict) -> str:
    tt = p.get("persona_teams") or {}
    who = p["source"] == "owner" and "the owner" or ", ".join(
        x.title() + (f" ({tt[x]})" if tt.get(x) else "") for x in p["personas"]) or "a tester"
    quote = (p.get("sightings") or [{}])[0].get("quote", "")
    stand = {"open": "open", "decided": "decided", "fixed": "fixed", "set_aside": "set aside"}[p.get("standing") or "open"]
    if p.get("awaiting_choice"):
        stand += ", waiting on the owner's choice from a review: leave it alone"
    home = p.get("home")
    return (f"Problem {p['number']}" + (f" (try {home['trial']} #{home['n']})" if home else "") + f" [{stand}{': ' + p['verdict_name'].lower() if p.get('verdict') else ''}] on "
            f"{p['screen_name'] or 'somewhere in Rouh'}: {p['what']} "
            f"({HOW_BAD_NAMES.get(p['how_bad'], p['how_bad']).lower()}, seen {p['count']} time"
            f"{'' if p['count'] == 1 else 's'}, by {who})" + (f" - \"{quote}\"" if quote else "")
            + (f" Fix it like this: {p['decision']}" if p.get("decision") else "")
            + (f" Won't fix, because: {p['reason']}" if p.get("reason") else "")
            + (f" Suggested fix: {p['fix']}" if p.get("fix") and not p.get("decision") else ""))


# --- a trial, step by step ----------------------------------------------------------------------


def start(who, *, persona_id: str = "", goal: str = "", subject: str = "", gene: str = "", page: str = "",
          round_no: int = 1, first: int | None = None, number: int | None = None, by: str = "",
          run_id: str = "", job_no=None, job_name: str = "", mode: str = "auto", request: dict | None = None,
          device: str = "") -> dict:
    """A new trial (an attempt), running, or a queued one taken up by the run that came for it (`number`). It belongs
    to the journey named (`job_no`, or one called `job_name`), its first round's journey, or a journey made for it;
    a journey with no job yet goes into the one `request` describes ({"number"?, "key", "title", "prompt",
    "source"}), and without one into its run's (`by`), so one request is one job however many journeys it has."""
    M = _m()
    if number:
        t = _trial(who, number)
        if t.state not in ("queued", "broken"):
            raise Refused(f"Trial {t.number} has already run.")
        t.state, t.started_at, t.by = "running", _now(), _cut(by, 120) or t.by
        t.run_id = _cut(run_id, 80) or t.run_id
        # The screen it is really tried on is the run's: a queued desktop try run on a phone says phone. A run that
        # names none keeps the one the try was queued with.
        t.device = device_of(device) if device else (t.device or "phone")
        t.save(update_fields=["state", "started_at", "by", "run_id", "device"])
        return trial_dict(t)
    mode = mode if mode in MODES else "auto"
    page = page_of(page)
    # Room for a goal that asks questions, such as Petar's ten (1 December 2026: 400 letters squeezed them).
    goal = _cut(goal, 1500)
    if not goal and job_no:
        goal = _job(who, job_no).goal
    if not goal:
        raise Refused("A trial needs its goal: one sentence, as the person would put it.")
    pid = persona(who, persona_id)["id"] if persona_id else (default_persona(who) if mode == "review" else auto_persona(who))
    # A try made at no screen in particular is made at the tester's usual one (Petar, 2 December 2026).
    if not str(device or "").strip():
        try:
            device = persona(who, pid).get("device") or "phone"
        except Refused:
            device = "phone"
    # A paused tester, or everyone while all testing is paused, starts no automatic try (Petar, 5 November
    # 2026); a review the owner asked for still starts, and leaves the pause as it was (7 November 2026).
    if mode != "review":
        _refuse_if_paused(who, pid)
    # A review has no rounds: nothing is fixed between its tries until the owner chooses.
    round_no = 1 if mode == "review" else max(1, min(ROUNDS, int(round_no or 1)))
    first_id = None
    if round_no > 1:
        if first:
            first_id = _trial(who, first).id
        else:
            earlier = M.Trial.objects.filter(**_whose(who), persona=pid, goal=goal, round=1).order_by("-created_at").first()
            first_id = earlier.id if earlier else None
    # One request is one job, however many testers it names and however fast their tries are started. The job and
    # the journey are found or made under one lock per person, so tries started side by side (a chat's turn calling
    # the tool once for each tester at the same moment) queue here, and the second finds what the first made. Without
    # it each looked, found nothing, and made its own: Jobs 13 and 14 on 23 November 2026 and Jobs 23 and 24 on
    # 2 December, each pair made 3 ms apart from one request (Petar: "this duplication is driving me crazy").
    from django.db import transaction

    with transaction.atomic():
        _one_at_a_time(who)
        j = _job_for(who, job_no=job_no, name=job_name, subject=subject, goal=goal, page=page, gene=gene,
                     first_id=first_id)
        if not j.request_id:
            req = dict(request or {})
            if not req.get("key") and not req.get("number"):
                src = "run" if str(by).startswith("run ") else (req.get("source") or ("form" if mode == "review" else "run"))
                req = {**req, "source": src, "key": f"by:{_cut(by, 120)}" if by else f"journey:{j.id}"}
            r = _request_for(who, key=str(req.get("key") or ""), title=str(req.get("title") or ""),
                             prompt=str(req.get("prompt") or ""), source=str(req.get("source") or ""),
                             number=req.get("number"), kind=kind_of(str(req.get("source") or ""), mode))
            _m().TrialJob.objects.filter(id=j.id).update(request_id=r.id)
            j.request_id = r.id
    if not subject:
        subject = j.name
    _m().TrialRequest.objects.filter(id=j.request_id, **_whose(who)).update(updated_at=_now())
    now = _now()
    M.TrialJob.objects.filter(id=j.id).update(updated_at=now, **({"goal": goal} if not j.goal else {}),
                                              **({"page": _cut(page, 400)} if page and not j.page else {}),
                                              **({"gene": _cut(gene, 80)} if gene and not j.gene else {}))
    for _ in range(5):
        try:
            from django.db import IntegrityError, transaction

            with transaction.atomic():
                t = M.Trial.objects.create(**_whose(who), number=_number_next(M.Trial, who), persona=pid, goal=goal,
                                           job_id=j.id, mode=mode, device=device_of(device),
                                           subject=_cut(subject, 160), gene=_cut(gene, 80), page=_cut(page, 400),
                                           round=round_no, first_id=first_id, state="queued" if not by else "running",
                                           by=_cut(by, 120), run_id=_cut(run_id, 80), created_at=now,
                                           started_at=now if by else None)
            # A new try starts with a pictures folder of its own and nothing in it: one left from anything before
            # under the same id is never shown as this try's (Petar, 2 December 2026).
            import shutil

            shutil.rmtree(shots_dir(who, t.id), ignore_errors=True)
            return trial_dict(t)
        except IntegrityError:
            continue
    raise Refused("The trial could not be numbered just now; try again.")


def _history(t, most: int = 12) -> str:
    """What the tester said so far, in its own words, as plain text: each earlier step, what it saw,
    thought and did. Only its own words: never the page's."""
    rows = list(_m().TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("-n")[:most])
    if not rows:
        return ""
    lines = ["What you have done so far, in your own words:"]
    blind = str(t.goal or "").startswith(BLIND)
    for s in reversed(rows):
        if blind:
            # Only what they wrote: never what the screen showed, so a question about what they remember is one.
            wrote = _cut((s.action or {}).get("text"), BLIND_TYPED_KEPT)
            lines.append(f"Step {s.n} ({s.title or 'a screen'}): " + (f"you wrote: {wrote}" if wrote else f"you did: {s.does}"))
            continue
        lines.append(f"Step {s.n} ({s.title or 'a screen'}): you saw: {s.see} You thought: {_cut(s.think, 2000)} "
                     f"You did: {s.does}")
    return "\n".join(lines) + "\n\n"


def _observation_text(n: int, obs: dict) -> str:
    marks = obs.get("marks") or []
    lines = []
    for m in marks[:150]:
        words = _cut(m.get("words"), 120)
        kind = _cut(m.get("kind"), 30) or "something to tap"
        lines.append(f"[{int(m.get('n') or 0)}] {kind}: " + (f"\"{words}\"" if words else "no words, only a small picture"))
    where = []
    if obs.get("at_top") is False:
        where.append("there is more above")
    if obs.get("at_bottom") is False:
        where.append("there is more below, if you scroll down")
    said = _cut(obs.get("note"), 300)
    return "\n".join([
        f"Step {n}. This is your screen now." + (f" ({said})" if said else ""),
        f"The words at the top of the browser tab: {_cut(obs.get('title'), 120) or '(none)'}",
        "", "Words on the screen:", str(obs.get("text") or "(none)")[:6000],
        "", "Things you can tap or type into:", "\n".join(lines) or "(none)",
        "", ("On this screen " + " and ".join(where) + ".") if where else "",
        "Answer with one JSON object, as you were told.",
    ])


async def step(who, number, obs: dict) -> dict:
    """One step: keep the screenshot, ask the tester what it sees, thinks and does, write it down, and hand
    back what the browser is to do. `obs` is {url, title, text, marks, shot, marked, at_top, at_bottom, note}."""
    import asyncio

    from rouh import llm

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        raise Refused(f"Trial {t.number} is not running.")
    n = await asyncio.to_thread(lambda: _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).count() + 1)
    shot = ""
    raw = obs.get("shot") or ""
    if raw:
        try:
            data = base64.b64decode(raw)
            folder = shots_dir(who, t.id)
            folder.mkdir(parents=True, exist_ok=True)
            shot = f"{n}.jpg"
            (folder / shot).write_bytes(data[:4_000_000])
        except (ValueError, OSError):
            log.exception("a trial's screenshot could not be kept")
            shot = ""
    history = await asyncio.to_thread(_history, t)
    system = await asyncio.to_thread(system_for, who, t.persona, t.goal, t.page or "")
    image = obs.get("marked") or raw
    got, said, model, usage = None, "", "", {}
    #: Each model that refused on the way to this step's answer, in order, and what each wrote before it was
    #: stopped and why (`llm.ask`, `usage["refusals"]`).
    refused: list = []
    refusals: list = []
    for tries in range(3):
        if tries:
            await asyncio.sleep(3 * tries)
        content: list[dict] = []
        # An answer with nothing in it is asked again a little differently, since the same question
        # gave nothing three times running (trials 8, 9, 13 and 14): the second time without the picture
        # (the words and the numbered things are still there), the third also without the older steps.
        if image and not tries:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}})
        given = _cut(obs.get("given"), 600)
        text = (f"What you were given for this: {given}\n\n" if given else "") + (history if tries < 2 else "") \
            + _observation_text(n, obs)
        if tries:
            text += ("\n\n(The picture of the screen could not be shown this time: go by the words and the numbered "
                     "things.)" if image else "") + "\n\nAnswer with one JSON object and nothing else."
        content.append({"type": "text", "text": text})
        # A refused answer is asked again once, then of the next provider on the use's list (Petar,
        # 1 December 2026: Opus 5.5 refused 1,772 of 1,905 tester answers in one day's reviews).
        answer = await llm.ask(USE, system=system, messages=[{"role": "user", "content": content}], max_tokens=4000,
                               who=who, subject=f"trial {t.number}, step {n}", timeout=180, past_refusal=True)
        said, model, usage = answer.text, answer.model, answer.usage
        refused += usage.get("refused") or []
        refusals += [r for r in usage.get("refusals") or [] if isinstance(r, dict)]
        got = _json_in(said)
        if got:
            break
    if not got:
        log.warning("trial %s step %s: the tester said %r", t.number, n, said[:2000])
        raise Refused("The tester did not answer in a form that can be read: "
                      + (_cut(said, 300) or f"{model} said nothing ({usage}).")
                      + (f" Refused by: {', '.join(refused)}." if refused else ""))
    do = got.get("do") if isinstance(got.get("do"), dict) else {}
    action = str(do.get("action") or "").strip().lower().replace(" ", "_")
    if action not in ("tap", "type", "scroll_down", "scroll_up", "back", "wait", "done", "give_up"):
        action = "give_up" if n >= MOST_STEPS else "wait"
    do = {"action": action, "number": do.get("number"), "text": _cut(do.get("text"), BLIND_TYPED_KEPT if str(t.goal or "").startswith(BLIND) else TYPED_KEPT),
          "enter": bool(do.get("enter"))}
    answers = got.get("answers") if isinstance(got.get("answers"), dict) else {}
    if answers:
        clear = answers.get("clear") if isinstance(answers.get("clear"), list) else []
        answers = {"what": _cut(answers.get("what"), 600), "how": _cut(answers.get("how"), 600),
                   "then": _cut(answers.get("then"), 600), "clear": [bool(c) for c in clear[:3]] + [True] * (3 - len(clear[:3]))}
    # The tester's own words. The field was "think" until 2 December 2026 (task 212, step 212-02): Opus 5.5's
    # safety filter read "Think out loud" with a field named think as an attempt to copy its hidden reasoning
    # and refused (reason code reasoning_extraction). It was "opinion" for an evening (step 212-03), which
    # turned some testers' words into a headed review; it is "mind" since (step 212-04, "say what comes to
    # your mind naturally"). Answers in either older shape still read. It is kept in the `think` column.
    opinion = got.get("mind") or got.get("opinion") or got.get("think")
    found = []
    for p in got.get("problems") or []:
        if isinstance(p, dict) and _cut(p.get("what"), 300):
            bad = str(p.get("how_bad") or "").lower().strip()
            found.append({"what": _cut(p.get("what"), 300), "said": _cut(p.get("said") or p.get("what"), 800),
                          "expected": _cut(p.get("expected"), 500), "happened": _cut(p.get("happened"), 500),
                          "how_bad": bad if bad in HOW_BAD else "minor"})
    # A question of the three they could not answer is a problem in itself.
    if answers and not all(answers["clear"]) and not found:
        which = [q for q, ok in zip(("What is this?", "What do I do here?", "What happens when I do it?"),
                                    answers["clear"]) if not ok]
        found.append({"what": "Could not answer: " + " ".join(which), "said": _cut(opinion, 800),
                      "how_bad": "confused"})
    url = _cut(obs.get("url"), 1000)

    def write():
        _m().TrialStep.objects.create(
            **_whose(who), trial_id=t.id, n=n, at=_now(), url=url, screen=screen_key(url),
            title=_cut(obs.get("title"), 200), shot=shot, see=_cut(got.get("see"), 1500),
            think=_cut(opinion, THINK_KEPT), does=_cut(got.get("doing"), 600), action=do, answers=answers or {},
            found=found, name=_step_name(got.get("step_name")), model=model[:80], refused=refused[:20],
            refusals=_kept_refusals(refusals))
        key = screen_key(url)
        screens_seen = list(t.screens or [])
        if key not in screens_seen:
            screens_seen.append(key)
        _m().Trial.objects.filter(id=t.id).update(steps=n, model=model[:80], screens=screens_seen)

    await asyncio.to_thread(write)
    out = {"ok": True, "step": n, "do": do, "doing": _cut(got.get("doing"), 600), "think": _cut(opinion, 600),
           "model": model, "refused": refused}
    if action in ("done", "give_up"):
        ending = got.get("ending") if isinstance(got.get("ending"), dict) else {}
        out["ending"] = ending
        out["finished"] = await finish(who, t.number, ending=ending, gave_up=action == "give_up")
    elif n >= MOST_STEPS:
        # The last step there is time for: the ending is written here, in the same request, rather than
        # left to a second call from whatever drives the browser (trial 1041, 3 December 2026: its
        # runner was stopped between its last step and that call, and the try stayed "running").
        out["finished"] = await finish(who, t.number, why=f"Out of time after {n} steps.")
    return out


def _kept_refusals(refusals: list) -> list:
    """What a step keeps of each refusal on the way to its answer: who, why, and what was written before each stop."""
    out = []
    for r in refusals[:6]:
        out.append({"model": _cut(r.get("model"), 80), "category": _cut(r.get("category"), 80),
                    "explanation": _cut(r.get("explanation"), 600), "request_id": _cut(r.get("request_id"), 120),
                    "safety_stops": int(r.get("safety_stops") or 0), "said": _cut(r.get("said"), 300),
                    "written": [w[:THINK_KEPT] for w in (r.get("written") or [])[:4] if isinstance(w, str)]})
    return out


async def _ending_now(who, t) -> dict:
    """Out of steps, or stopped: the tester is asked once for its ending."""
    from rouh import llm

    import asyncio

    history = await asyncio.to_thread(_history, t)
    system = await asyncio.to_thread(system_for, who, t.persona, t.goal, t.page or "")
    try:
        answer = await llm.ask(USE, system=system, messages=[{"role": "user", "content": history + ENDING_NOW}],
                               max_tokens=4000, who=who, subject=f"trial {t.number}, ending", timeout=120,
                               past_refusal=True)
    except Exception:  # noqa: BLE001 - the trial ends without the words, said as such
        log.exception("trial %s: the ending could not be asked", t.number)
        return {}
    got = _json_in(answer.text) or {}
    ending = got.get("ending") if isinstance(got.get("ending"), dict) else {}
    extra = [p for p in got.get("problems") or [] if isinstance(p, dict) and p.get("what")]
    if extra:
        def add():
            last = _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("-n").first()
            if last is not None:
                last.found = list(last.found or []) + [
                    {"what": _cut(p.get("what"), 300), "said": _cut(p.get("said") or p.get("what"), 800),
                     "how_bad": p.get("how_bad") if p.get("how_bad") in HOW_BAD else "minor"} for p in extra]
                last.save(update_fields=["found"])
        await asyncio.to_thread(add)
    return ending


#: The endings being written now, by trial id, so a second ask for the same ending waits on the first
#: rather than writing it twice (the runner's own call and `close_stalled`, or a call asked again).
_FINISHING: dict = {}


async def finish(who, number, *, ending: dict | None = None, gave_up: bool = False, why: str = "") -> dict:
    """The ending, written whole even when whoever asked for it goes away half way.

    Trial 1041 (3 December 2026) took its last step and then its runner was stopped while the ending was
    being asked of the model: the request went with it, and the try stayed "running" with no ending. So
    the work goes on in a task of its own that a dropped request does not cancel, and one ending is
    written once however many ask for it."""
    import asyncio

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        return trial_dict(t)
    task = _FINISHING.get(t.id)
    if task is None or task.done():
        task = asyncio.ensure_future(_finish(who, number, ending=ending, gave_up=gave_up, why=why))
        _FINISHING[t.id] = task
        task.add_done_callback(lambda _t, key=t.id: _FINISHING.pop(key, None) if _FINISHING.get(key) is _t else None)
    return await asyncio.shield(task)


async def close_stalled(now: float | None = None) -> list[int]:
    """Every running try, whoever's, with no new step for `STALLED_AFTER`: its ending is written from the
    steps it kept, or, when even that cannot be done, it is marked as one that could not finish, with why.
    So no try stays "running" for ever and nothing waiting on one (`rouh-trial wait`) waits in vain.
    Gives back the numbers it closed."""
    import asyncio

    from django.db.models import Max

    now = _now() if now is None else now

    def stalled():
        M = _m()
        rows = list(M.Trial.objects.filter(state="running", started_at__lt=now - STALLED_AFTER).order_by("-created_at"))
        out = []
        for t in rows:
            last = M.TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).aggregate(
                at=Max("at"))["at"]
            quiet = now - max(last or 0, t.started_at or t.created_at)
            if quiet >= STALLED_AFTER:
                out.append((t.org_id, t.user_id, t.number, t.steps or 0, quiet))
        return out

    minutes = STALLED_AFTER // 60

    async def close(org, user, number, steps, quiet) -> int:
        who = _Whose(org, user)
        try:
            if steps and quiet < STALE_ENDING_AFTER:
                await finish(who, number, why=f"Nothing drove it on after step {steps} for {minutes} minutes, so "
                                              f"Rouh wrote its ending from the {steps} steps it kept.")
            elif steps:
                await asyncio.to_thread(broken, who, number, f"It stopped after step {steps} and was found "
                                        f"{int(quiet // 3600)} hours later; its steps are kept, and no ending was "
                                        "written so long after.")
            else:
                await asyncio.to_thread(broken, who, number, f"It took no step in {minutes} minutes: whatever "
                                                             "was to drive its browser never began.")
            log.warning("trial %s had stalled after %s steps; it is closed", number, steps)
        except Exception as exc:  # noqa: BLE001 - said on the try itself, never left running
            log.exception("trial %s had stalled, and its ending could not be written", number)
            await asyncio.to_thread(broken, who, number, f"It stalled after step {steps}, and its ending could "
                                                         f"not be written ({type(exc).__name__}: {str(exc)[:200]}).")
        return number

    gate = asyncio.Semaphore(SWEEP_AT_ONCE)

    async def one(row) -> int:
        async with gate:
            return await close(*row)

    closed = list(await asyncio.gather(*(one(r) for r in await asyncio.to_thread(stalled))))
    return closed


async def _finish(who, number, *, ending: dict | None = None, gave_up: bool = False, why: str = "") -> dict:
    """The ending: whether they managed it, the problems put on the list, problems they got past closed,
    and pass or fail."""
    import asyncio

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        return trial_dict(t)
    ending = dict(ending or {})
    if not ending.get("managed"):
        ending = {**(await _ending_now(who, t)), **{k: v for k, v in ending.items() if v}}
    managed = str(ending.get("managed") or "").strip().lower()
    # Cut short with no ending of their own (the tester stopped answering) is "partly", never a "no" they did not say.
    managed = managed if managed in ("yes", "partly", "no") else ("no" if gave_up else "partly")
    found = await _put_on_list(who, t)
    try:
        await name_steps(who, number)
    except Exception:  # noqa: BLE001 - a step's name is never worth the ending
        log.exception("trial %s: its steps could not be named", t.number)
    t = await asyncio.to_thread(_trial, who, number)
    # A problem the owner set aside (won't fix) no longer fails a try.
    stops = any(f["how_bad"] in FAILS and f.get("verdict") not in SET_ASIDE for f in found)
    state = "passed" if managed == "yes" and not stops else "failed"

    def write():
        now = _now()
        t.managed, t.state = managed, state
        t.nearly_gave_up = _cut(ending.get("nearly_gave_up"), 800)
        # The answers a goal asked for are kept whole beside the words (Petar, 1 December 2026: half the
        # scores of a day's reviews were lost when the tool kept 2,000 to 3,000 letters).
        said, asked = _cut(ending.get("how_it_went"), 4000), _cut(ending.get("answers"), ANSWERS_KEPT)
        t.ending = said + (f"\n\nAnswers: {asked}" if asked else "")
        t.why = _cut(why, 400)
        t.problems = len(found)
        t.ended_at = now
        t.seconds = now - (t.started_at or t.created_at)
        t.save(update_fields=["managed", "state", "nearly_gave_up", "ending", "why", "problems", "ended_at", "seconds"])
        if state == "passed":
            _close_got_past(who, t, {f["problem_id"] for f in found})
        if state == "failed" and t.round >= ROUNDS and t.mode != "review":
            _told_shipped(who, t)
        return trial_dict(t, steps=True)

    return await asyncio.to_thread(write)


def broken(who, number, why: str) -> dict:
    """The trial could not finish (the browser, the app or the tester failed): said, and nothing closed."""
    t = _trial(who, number)
    if t.state in ("running", "queued"):
        t.state, t.why, t.ended_at = "broken", _cut(why, 600) or "It could not finish.", _now()
        t.seconds = t.ended_at - (t.started_at or t.created_at)
        t.save(update_fields=["state", "why", "ended_at", "seconds"])
    return trial_dict(t)


async def _matches(who, new: list[dict], open_rows: list) -> list[dict]:
    """For each new problem: the open problem it is the same as, or an earlier new one, by the Smart model;
    or by the same screen and the same words when it cannot be asked."""
    from rouh import llm

    plain = [{"new": i, "same_as": next((p.number for p in open_rows if p.screen == f["screen"]
                                         and p.what.lower() == f["what"].lower()), None),
              "same_as_new": next((j for j in range(i) if new[j]["screen"] == f["screen"]
                                   and new[j]["what"].lower() == f["what"].lower()), None), "fix": ""}
             for i, f in enumerate(new)]
    if not new:
        return []
    listed = "\n".join(f"Problem {p.number} on {p.screen_name or p.screen}: {p.what}" for p in open_rows[:80]) or "(none)"
    fresh = "\n".join(f"New {i} on {f['screen_name'] or f['screen']}: {f['what']} (said: {f['said'][:200]})"
                      for i, f in enumerate(new))
    try:
        answer = await llm.ask(MATCH_USE, system=MATCH, max_tokens=1200, who=who, read_only=True, timeout=120,
                               messages=f"Open problems on the list:\n{listed}\n\nNew problems:\n{fresh}")
    except Exception:  # noqa: BLE001 - matched by their words instead, never lost
        log.exception("trial problems could not be matched by the model")
        return plain
    got = (_json_in(answer.text) or {}).get("matches")
    if not isinstance(got, list):
        return plain
    numbers = {p.number for p in open_rows}
    out = []
    for i in range(len(new)):
        m = next((g for g in got if isinstance(g, dict) and g.get("new") == i), {}) or {}
        same = m.get("same_as") if m.get("same_as") in numbers else None
        twin = m.get("same_as_new") if isinstance(m.get("same_as_new"), int) and 0 <= m.get("same_as_new") < i else None
        out.append({"new": i, "same_as": same, "same_as_new": twin, "fix": _cut(m.get("fix"), 800)})
    return out


def _worse(a: str, b: str) -> str:
    return min(a, b, key=lambda x: HOW_BAD.index(x) if x in HOW_BAD else 9)


async def _put_on_list(who, t) -> list[dict]:
    """Every problem the trial's steps named, on the list: a new problem, or a sighting of one already there."""
    import asyncio

    M = _m()

    def gather():
        steps = list(M.TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("n"))
        new = []
        for s in steps:
            for f in s.found or []:
                new.append({**f, "step": s.n, "screen": s.screen, "screen_name": screen_name(s.title, s.screen)})
        keys = {f["screen"] for f in new}
        # Every problem not fixed, set aside ones too: one seen again is counted, never written twice. One a wave of
        # fixes fixed is in too: met again, it is opened again rather than written down a second time.
        from django.db.models import Q

        open_rows = list(M.TrialProblem.objects.filter(**_whose(who), screen__in=keys).filter(
            Q(status="open") | Q(status="closed", closed_wave__isnull=False)))
        return new, open_rows

    new, open_rows = await asyncio.to_thread(gather)
    matches = await _matches(who, new, open_rows)

    def write():
        by_number = {p.number: p for p in open_rows}
        made: dict[int, object] = {}
        out = []
        for m in matches:
            f = new[m["new"]]
            now = _now()
            row = by_number.get(m["same_as"]) if m["same_as"] else made.get(m["same_as_new"]) if m["same_as_new"] is not None else None
            if row is None:
                for _ in range(5):
                    from django.db import IntegrityError, transaction

                    try:
                        with transaction.atomic():
                            row = M.TrialProblem.objects.create(
                                **_whose(who), number=_number_next(M.TrialProblem, who), screen=f["screen"],
                                screen_name=_cut(f["screen_name"], 200), what=f["what"], how_bad=f["how_bad"],
                                source="persona", personas=[t.persona], gene=t.gene, count=1, first_at=now, last_at=now,
                                expected=_cut(f.get("expected"), 600), actual=_cut(f.get("happened"), 600),
                                fix=_cut(m.get("fix"), 800))
                        break
                    except IntegrityError:
                        continue
            else:
                if row.status == "closed":
                    row.status, row.closed_at, row.closed_by, row.closed_wave = "open", None, None, None
                    row.closed_note = _cut(f"Opened again: trial {t.number} met it again.", 400)
                    row.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
                row.count += 1
                row.last_at = now
                row.how_bad = _worse(row.how_bad, f["how_bad"])
                if t.persona not in (row.personas or []):
                    row.personas = list(row.personas or []) + [t.persona]
                # What was expected and what happened, kept from the first sighting that said them.
                row.expected = row.expected or _cut(f.get("expected"), 600)
                row.actual = row.actual or _cut(f.get("happened"), 600)
                row.save(update_fields=["count", "last_at", "how_bad", "personas", "expected", "actual"])
            made[m["new"]] = row
            M.TrialSighting.objects.create(**_whose(who), problem_id=row.id, trial_id=t.id, step=f["step"],
                                           quote=f["said"], how_bad=f["how_bad"], source="persona", persona=t.persona,
                                           at=now)
            out.append({"problem_id": row.id, "number": row.number, "how_bad": f["how_bad"], "verdict": row.verdict})
        return out

    return await asyncio.to_thread(write)


def _close_got_past(who, t, tripped: set) -> int:
    """Open problems on a screen this passing trial visited that it did not trip on are closed by it."""
    keys = set(t.screens or [])
    if not keys:
        return 0
    rows = _m().TrialProblem.objects.filter(**_whose(who), status="open", screen__in=keys).exclude(id__in=tripped)
    return rows.update(status="closed", closed_at=_now(), closed_by=t.id,
                       closed_note=f"Trial {t.number} visited this screen and did not trip on it.")


def _told_shipped(who, t) -> None:
    """After round 3 a change ships anyway, and the owner is told in one line."""
    try:
        from rouh import notices

        name = trial_dict(t)["persona_name"]
        notices.post(who, title=f"Shipped anyway: {name} still struggles with {t.subject or 'a change'} after two "
                                f"rounds of fixes.",
                     link=f"/evolution/testing/{t.number}", link_label="See the trial", kind="trials",
                     key=f"trial-shipped-{t.org_id}-{t.id}")
    except Exception:  # noqa: BLE001 - the line is worth saying, never worth failing the trial over
        log.exception("trial %s: the owner could not be told", t.number)


# --- the owner's own confusions -----------------------------------------------------------------

#: What saying something in Rouh is confusing looks like, in English or Bulgarian.
_CONFUSED = re.compile(
    r"\b(?:(?:this|that|it)(?:'s| is| was)? (?:so |very |really |too )?(?:confusing|unclear|hard to (?:read|follow|understand))"
    r"|(?:i )?(?:still )?(?:don'?t|do not|didn'?t|did not|can'?t|cannot) (?:understand|follow|get) (?:this|that|it|what)"
    r"|makes no sense|what does (?:this|that) (?:mean|button do)|i(?:'m| am) (?:lost|confused))\b"
    r"|не разбирам|объркващо|неясно", re.I)


def owner_said(who, text: str, *, chat: str = "", screen: str = "", screen_name: str = "") -> list[int]:
    """Put the owner's own confusion on the list: a term they ask the meaning of (`plain_words.asked_terms`,
    the same reading that keeps the terms they asked about), or saying something in Rouh is confusing.
    The numbers of the problems written to, or none. Never raises."""
    try:
        from rouh import plain_words

        text = str(text or "").strip()
        if who is None or not text or len(text) > 1500:
            return []
        found: list[tuple[str, str]] = []
        for term in plain_words.asked_terms(text):
            found.append((f"What “{term}” means", "confused"))
        if not found and _CONFUSED.search(text):
            # Said of the screen in front of them, or of an answer: the words are kept as the sighting,
            # and the title says what happened, so it reads on its own.
            found.append(((f"Found {screen_name} confusing" if screen_name else "Found an answer in a chat confusing"),
                          "confused"))
        if not found:
            return []
        M = _m()
        out = []
        now = _now()
        for what, bad in found:
            row = (M.TrialProblem.objects.filter(**_whose(who), source="owner", status="open", screen=screen or "")
                   .filter(what__iexact=what).first())
            if row is None:
                row = M.TrialProblem.objects.create(
                    **_whose(who), number=_number_next(M.TrialProblem, who), screen=screen or "",
                    screen_name=_cut(screen_name, 200) or ("A word Rouh used" if what.startswith("What “") else "A chat with Rouh"),
                    what=what, how_bad=bad, source="owner", personas=[], count=1, first_at=now, last_at=now)
            else:
                row.count += 1
                row.last_at = now
                row.save(update_fields=["count", "last_at"])
            M.TrialSighting.objects.create(**_whose(who), problem_id=row.id, quote=_cut(text, 1200), how_bad=bad,
                                           source="owner", chat=_cut(chat, 120), at=now)
            out.append(row.number)
        return out
    except Exception:  # noqa: BLE001 - noting a confusion is never worth a turn
        log.exception("the owner's confusion could not be put on the list")
        return []


# --- a review's chosen fixes, run in waves ------------------------------------------------------
#
# Petar, 22 November 2026: the problems he ticks on a try's page are fixed together, as one batch, by the
# one run Fix the ones I chose starts; each batch is a wave, written down and listed on the try's page.
# A problem in a wave still running is not put in another; one a finished wave fixed goes in a new wave only
# when it is chosen again after that wave began; one in a wave that failed can be chosen again at once.

#: The run states that end a wave, and which of them mean its run finished its work.
WAVE_DONE = ("idle", "done", "saving")
WAVE_FAILED = ("failed", "killed", "lost", "reaped")
#: A wave whose run the register never knew is called failed after this long.
WAVE_LOST_AFTER = 6 * 3600


def _wave_dict(w) -> dict:
    return {"number": w.number, "problems": list(w.problems or []), "decisions": dict(w.decisions or {}),
            "state": w.state, "run_id": w.run_id, "said": w.said, "started_at": w.started_at, "ended_at": w.ended_at}


def _settle_wave(w) -> None:
    """A running wave whose run has ended is written down as done or failed, with what its run said."""
    if w.state != "running":
        return
    try:
        from rouh import runs

        row = runs.get(w.run_id) if w.run_id else None
        state = runs.status_of(row) if row is not None else ""
    except Exception:  # noqa: BLE001 - a wave's state is never worth the page
        log.exception("wave %s: its run could not be read", w.id)
        return
    if row is None:
        if _now() - w.started_at < WAVE_LOST_AFTER:
            return
        w.state, w.said = "failed", "Its run could not be found any more."
    elif state in WAVE_DONE:
        w.state = "done"
        w.said = _cut(getattr(row, "detail", "") or getattr(row, "summary", "") or "Its run finished.", 2000)
        w.ended_at = _now()
        w.save(update_fields=["state", "said", "ended_at"])
        _close_by_wave(w)
        return
    elif state in WAVE_FAILED:
        w.state = "failed"
        w.said = _cut(getattr(row, "detail", "") or f"Its run ended as {state}.", 2000)
    else:
        return
    w.ended_at = _now()
    w.save(update_fields=["state", "said", "ended_at"])


def _close_by_wave(w) -> int:
    """A wave that finished fixes its problems at once (Petar, 22 November 2026): each it was given, still open and
    not chosen again since the wave began, counts as fixed, with no re-test. A later try that meets one opens it again."""
    numbers = [n for n in (w.problems or []) if isinstance(n, int)]
    if not numbers:
        return 0
    t = _m().Trial.objects.filter(id=w.trial_id, org_id=w.org_id, user_id=w.user_id).values_list("number", flat=True).first()
    rows = _m().TrialProblem.objects.filter(org_id=w.org_id, user_id=w.user_id, number__in=numbers, status="open",
                                            verdict="decided", verdict_at__lte=w.started_at)
    return rows.update(status="closed", closed_at=w.ended_at or _now(), closed_by=None, closed_wave=w.id,
                       closed_note=f"Wave {w.number}" + (f" of test run {t}" if t else "") + " fixed this.")


def settle_waves(who) -> None:
    """Every wave of this person's still running settled against its run, so every count says what is fixed."""
    for w in _m().TrialWave.objects.filter(**_whose(who), state="running"):
        _settle_wave(w)


def waves(who, t) -> list[dict]:
    """A try's waves of fixes, oldest first, each settled against its run first."""
    rows = list(_m().TrialWave.objects.filter(**_whose(who), trial_id=t.id).order_by("number"))
    for w in rows:
        _settle_wave(w)
    return [_wave_dict(w) for w in rows]


def _in_waves(who, t) -> tuple[set, dict]:
    """The problem numbers in a running wave, and for each in a finished one when that wave began."""
    running, finished = set(), {}
    for w in _m().TrialWave.objects.filter(**_whose(who), trial_id=t.id).order_by("number"):
        _settle_wave(w)
        for n in w.problems or []:
            if w.state == "running":
                running.add(n)
            elif w.state == "done":
                finished[n] = w.started_at
    return running, finished


def chosen(who, number) -> list[dict]:
    """The problems a try found that the owner chose to have fixed, and how: "Fix it like this", not yet fixed,
    and not in a wave already: none in a running wave, and one a finished wave fixed only if chosen again since."""
    t = _trial(who, number)
    ids = set(_m().TrialSighting.objects.filter(**_whose(who), trial_id=t.id).values_list("problem_id", flat=True))
    rows = _m().TrialProblem.objects.filter(**_whose(who), id__in=ids, verdict="decided", status="open")
    running, finished = _in_waves(who, t)
    rows = [p for p in rows if p.number not in running
            and not (p.number in finished and (p.verdict_at or 0) <= finished[p.number])]
    return [problem_dict(p) for p in sorted(rows, key=_rank)]


def fix_brief(t: dict, picked: list[dict]) -> str:
    lines = [f"‹Owner› went through review {t['number']} of {t['job_name'] or t['subject'] or 'a page of Rouh'} "
             f"(/evolution/testing/{t['number']}) and chose these problems to fix, each the way they said. Fix these "
             "and nothing else from the review: every other problem it found is left as it is, because ‹owner› did "
             "not choose it.", ""]
    for p in picked:
        lines.append(f"- Problem {p['number']} on {p['screen_name'] or 'somewhere in Rouh'}"
                     + (f" ({p['screen']})" if p.get("screen") else "") + f": {p['what']}")
        lines.append(f"  Fix it like this: {p['decision']}")
        if p.get("expected"):
            lines.append(f"  What should have happened: {p['expected']}")
        if p.get("actual"):
            lines.append(f"  What happened: {p['actual']}")
    lines += ["", "Prove each fix in the browser, then run the automatic trial as the stage below says."]
    return "\n".join(lines)


async def fix_chosen(who, number) -> dict:
    """Start one run that fixes the problems the owner chose from a review, their way. Only when they press
    Fix the ones I chose, or say so in their own words."""
    import asyncio

    from rouh import nightly_feature, owner

    t = await asyncio.to_thread(one, who, number)
    picked = await asyncio.to_thread(chosen, who, number)
    if not picked:
        raise Refused("Nothing is chosen to fix yet: tick a problem, or press Use this fix or Say how to fix it on one.")
    wave = await asyncio.to_thread(_new_wave, who, number, picked)
    try:
        if nightly_feature.hooks.start is None:
            raise RuntimeError("Rouh's runs are not ready")
        agent = await asyncio.to_thread(nightly_feature.engine, who)
        got = await nightly_feature.hooks.start(
            brief=owner.say(fix_brief(t, picked), who),
            title=f"Fix what you chose from review {t['number']}: {len(picked)} problem{'' if len(picked) == 1 else 's'}",
            preset="improve_myself", agent=agent, use=nightly_feature.USE, org_id=str(who.org_id),
            one_fields={"browser_port": nightly_feature._free_port()})
    except Exception as exc:  # noqa: BLE001 - said plainly
        log.exception("review %s: its chosen fixes could not be started", t["number"])
        why = str(exc).strip().rstrip('.') or type(exc).__name__
        await asyncio.to_thread(_wave_ended, wave, "failed", f"Its run could not be started ({why}).")
        raise Refused(f"The fixes could not be started ({why}).") from None
    n = len(picked)
    run_id = str(got.get("id") or "")
    await asyncio.to_thread(_wave_run, wave, run_id)
    return {"run_id": run_id, "count": n, "wave": wave.number,
            "said": f"Wave {wave.number} started: Rouh is fixing the {n} problem{'' if n == 1 else 's'} you chose, your "
                    "way, in one go. Nothing else from this try is touched."}


def _new_wave(who, number, picked: list[dict]):
    from django.db import IntegrityError, transaction
    from django.db.models import Max

    t = _trial(who, number)
    M = _m()
    for _ in range(5):
        n = (M.TrialWave.objects.filter(**_whose(who), trial_id=t.id).aggregate(m=Max("number"))["m"] or 0) + 1
        try:
            with transaction.atomic():
                return M.TrialWave.objects.create(
                    **_whose(who), trial_id=t.id, number=n, problems=[p["number"] for p in picked],
                    decisions={str(p["number"]): p.get("decision") or "" for p in picked}, state="running",
                    started_at=_now())
        except IntegrityError:
            continue
    raise Refused("The wave could not be written down; press it again.")


def _wave_run(wave, run_id: str) -> None:
    wave.run_id = run_id[:120]
    wave.save(update_fields=["run_id"])


def _wave_ended(wave, state: str, said: str) -> None:
    wave.state, wave.said, wave.ended_at = state, _cut(said, 2000), _now()
    wave.save(update_fields=["state", "said", "ended_at"])


# --- each step's name ----------------------------------------------------------------------------

NAMES = """You name the steps of a usability test. A made-up person tried an app one screen at a time, and for each step you are given what they saw, what they thought and what they did. Give each step a short name, 2 to 6 plain words, for what the person was doing or trying at that step, the way a colleague would say it, such as "First screen", "Looking for the memory link", "Figuring out what the orb is", "Opening the Rules page". Names of neighbouring steps should differ where the steps differ. Answer with one JSON object and nothing else: {"names": {"1": "...", "2": "..."}}, one for every step you are given."""


def _step_name(value) -> str:
    name = re.sub(r"\s+", " ", str(value or "")).strip().strip("\"'.").strip()
    return _cut(name[:1].upper() + name[1:], 80) if name else ""


async def name_steps(who, number) -> dict:
    """Every step of a try that has no name yet is named, by one model call, and the names kept: so a try from
    before the tester named its steps reads step by step as well. Answers {"names": {n: name}}."""
    import asyncio

    from rouh import llm

    t = await asyncio.to_thread(_trial, who, number)

    def gather():
        return list(_m().TrialStep.objects.filter(trial_id=t.id, **_whose(who), name="").order_by("n"))

    steps = await asyncio.to_thread(gather)
    if not steps:
        return {"names": {}}
    lines = []
    for s in steps:
        lines.append(f"Step {s.n}, on the screen \"{screen_name(s.title, s.screen)}\":\n  Saw: {_cut(s.see, 400)}\n"
                     f"  Thought: {_cut(s.think, 500)}\n  Did: {_cut(s.does, 200)}")
    text = f"What they wanted: {t.goal}\n\n" + "\n\n".join(lines)
    answer = await llm.ask(NAME_USE, system=NAMES, messages=[{"role": "user", "content": text}], max_tokens=2000,
                           who=who, subject=f"trial {t.number}, naming its steps", timeout=120)
    got = _json_in(answer.text) or {}
    names = got.get("names") if isinstance(got.get("names"), dict) else {}
    out = {}

    def write():
        for s in steps:
            name = _step_name(names.get(str(s.n)) or names.get(s.n))
            if name:
                _m().TrialStep.objects.filter(id=s.id, name="").update(name=name)
                out[s.n] = name

    await asyncio.to_thread(write)
    return {"names": out}


# --- in gene therapy -----------------------------------------------------------------------------

#: The words that mark a run that only runs a trial, so it is not told to run one on top.
BY_HAND = "This run only runs a trial."

STAGE = """\
## Trials: can a person use it

After your Playwright proof passes, if your change touches anything a person sees (a page, a card, a screen, a message, an explanation), it goes through a trial before you land it. Playwright checks that it works; the trial checks that a person can use it. Keep the two reports apart: a gene passes both.

1. With your test world still up (`./e2e.sh serve`), run, from your checkout:
   `rouh-trial run --url http://127.0.0.1:<port><the page> --user <its sign-in> --password <its password> --goal "<one sentence>" --job "<what is being tested, in a few plain words>" --gene <the gene's key>`
   The goal is what the gene is for, written as the person would put it, with nothing about how it was built: "You want to see what Rouh did for you yesterday." The job is what is being tested, such as "Seeing yesterday's work"; every try of the same thing goes into the same job. The tester is the person's default (Vesela, unless they made someone else the default) unless the person asked for another by name (`--persona boris`); `rouh-trial personas` lists them.
2. It drives the browser as that person, at their usual screen's size (a phone's, a tablet's or a desktop's; `--device` picks another), and prints PASS or FAIL, what they said, the problems, and the try's page. Wait for it, however long it takes.
3. This is the automatic mode: nobody is asked, and no problem waits for the person's choice. PASS: land it. FAIL: fix what the tester tripped on yourself, within what this change was already asked and approved to be, prove the fix in the browser again, and run it again with `--round 2` (a new tester, who has seen nothing). At most two rounds of fixes: if `--round 3` still fails, land it anyway; the problems stay open on the list, and Rouh tells the person in one line. Where the person already decided ("Fix it like this", `rouh-trial problems --status decided`), do it their way; leave alone what they set aside (won't fix) and anything marked as waiting on their choice from a review they asked for.
4. In your last message, give the trial's result, its round and its page, apart from what Playwright showed.
5. If it prints `SKIPPED: skipped: tester paused` (it exits 0), the person has paused that tester, or all testing. That is not a failure and does not block anything: do not run it again, do not pick another tester, do not resume anyone, and do not try any other way round the pause. Land your change as you would after a pass, and write "Trial: skipped: tester paused" in your test results, and under Didn't go to plan in your last message, marked ✅ (the person paused it, so nothing waits on them), with what it means: no tester tried the change."""


FOR_AGENTS = """\
## Trials

A trial is a made-up person, a tester (Vesela unless the person made someone else the default, or asks for another by name), trying a page of Rouh on a phone, step by step, and saying out loud what confuses them. It has two modes. **Automatic** (`rouh-trial run`, the default): a test while a feature is built; its builder fixes what tripped the tester within the feature's approved scope and tries again, at most two rounds, then ships, with nobody asked. **Review** (`rouh-trial run --review`, or `rouh-trial queue`): only when the person asked in their own words for someone to test something ("Have Vesela test this"); it is a report of the walk-through, results and suggestions for them to read and discuss, and nobody fixes anything from it until they choose what and how on its page. Naming a tester alone never makes a review. Every try belongs to a job, what is being tested; every problem a tester hits, and every confusion of the person's own, is kept on one list in Rouh, where the person discusses each and decides what to do with it. You reach all of it with `rouh-trial`, from anywhere:

```sh
rouh-trial run --url http://127.0.0.1:<port>/<page> --user <login> --password <pw> --goal "You want to ..." --job "What is tested"   # in a test world you stood up; prints PASS or FAIL
rouh-trial queue --page /evolution/testing --goal "You want to ..." [--job "..."] [--persona boris] [--wait]   # or --gene <key>; Rouh stands a test world up and runs it
rouh-trial jobs | job <n>                      # what is being tested, and one job with its tries
rouh-trial list | read <n> | wait <n>          # the tries; one with its steps, the three answers and its ending
rouh-trial problems [--status open|decided|fixed|set_aside|all] [--persona vesela] [--job 3] [--source owner|persona]
rouh-trial problem <n>                         # one problem, with every time it was seen, its discussion and the person's decision
rouh-trial record "what goes wrong" --quote "the words said" [--screen /page] [--source owner|boris] [--how-bad confused]
rouh-trial sighting <n> --quote "the words said"   |   rouh-trial reopen <n> --note "why"
rouh-trial personas | persona <name>           # the testers, and one whole profile
rouh-trial tester-add --name "..." --profile-file p.md [--age 33 --job ... --city ... --short ...]   |   rouh-trial tester-edit <name> [...]
rouh-trial tester-remove <name> | default <name>   # only when the person says so in their own words
```

A tester can be paused by the person, or all testing at once (`rouh-trial personas` says who is). The pause is for automatic tries only: a paused tester starts no automatic try, and `rouh-trial run` then prints `SKIPPED: skipped: tester paused` and exits 0. That is never a failure and never blocks a build: record "skipped: tester paused" in your report and test results, carry on, and never work round it (another tester, resuming one, `--review` without the person asking, or anything else). A review the person asked for in their own words (`rouh-trial run --review`, or `rouh-trial queue`) still runs while the tester is paused, and the pause stays as it was. Only the person pauses and resumes, on Evolution, Trials, Testers or in their own words.

A goal is one sentence, as the person would put it, never how the thing was built. A problem is closed, never by hand, when the wave of fixes the person chose it for has finished, or when a later trial that passes gets past it. A problem the person decided ("Fix it like this") is fixed their way; one they set aside (won't fix) is left alone, and so is one waiting on their choice from a review."""


def for_runs(org: str) -> str:
    """What every agent is told about Trials, after its agent instructions (`agent_instructions`)."""
    return FOR_AGENTS


#: What a build is told instead of the trial stage while testing is paused. Petar, 6 November 2026: "if I
#: pause all testers, anything that gets build should be built nevertheless in the old way before we had
#: testers. so nightly builds for example should keep building". So a paused build has no trial stage to
#: run, wait on or fix from: one line, so its report still says why there was no trial.
PAUSED_STAGE = """\
## Trials are paused

The person has paused usability testing, so this change has no trial stage: do not run `rouh-trial`, and build, prove, commit and land exactly as you would without trials. Write "Trial: skipped: tester paused" in your test results, and under Didn't go to plan in your last message, marked ✅ (the person paused it, so nothing waits on them), with what it means: no tester tried the change. It is not a failure and blocks nothing."""


def build_paused(who) -> bool:
    """Whether a build's automatic trial would be skipped now: automatic testing is off, or no tester is ticked
    to run in it."""
    if who is None:
        return False
    paused, _ = is_paused(who, auto_persona(who))
    return paused


def _owner_who():
    from rouh.tenancy import Tenancy

    return Tenancy().only_person()


def stage_section(brief: str, who=None) -> str:
    """What a run of gene therapy is told about the trial stage: the stage, the one line that says trials are
    paused (the build goes on as before trials existed), or "" for a run that only runs a trial. Never an
    error: a pause that cannot be read is no pause, and nothing about it can stop a build."""
    if BY_HAND in brief:
        return ""
    try:
        if build_paused(who if who is not None else _owner_who()):
            return PAUSED_STAGE
    except Exception:  # noqa: BLE001 - a trial is never worth a build
        log.exception("trials: could not read whether testing is paused")
    return STAGE


def by_hand_brief(t: dict, name: str) -> str:
    link = f"/evolution/testing/{t['number']}"
    dev = device_of(t.get("device"))
    desk = f" --device {dev}"
    screen = {"desk": "a desktop's screen", "tablet": "a tablet's screen"}.get(dev, "a phone's screen")
    url = outside_url(t.get("page"))
    if url:
        # A site that is not Rouh (rouh.land): no test world, nothing to sign in to, and that address and no other.
        return "\n".join([
            f"‹Owner› asked for a review: a made-up person, {name}, tries {t['job_name'] or t['subject'] or url} the "
            f"way a real person would, on {screen}, with this goal: \"{t['goal']}\". {BY_HAND} It is a report for "
            "‹owner› to read and decide on: change no code, commit nothing, and fix nothing, whatever the tester finds.",
            "",
            f"It is a public site, not a page of Rouh: begin at {url} exactly, never at a test world or any page of "
            "Rouh's own, and stand no test world up.",
            f"1. Run `rouh-trial run --review --trial {t['number']} --url {url} --signed-out{desk}` from your checkout. "
            f"It drives the browser as {name} and asks Rouh's tester at every step. Wait for it to finish, however "
            "long it takes.",
            f"2. Read its first step with `rouh-trial read {t['number']}`: it must be on {url}. If it is not, say so "
            "plainly in your last message.",
            f"3. In your last message say, in two plain sentences, whether {name} managed it and what tripped them up, "
            f"give the review's page, {link}, and say that nothing is fixed until ‹owner› chooses what on that page.",
        ])
    return "\n".join([
        f"‹Owner› asked for a review: a made-up person, {name}, tries {t['job_name'] or t['subject'] or t['page'] or 'a page of Rouh'} the "
        f"way a real person would, with this goal: \"{t['goal']}\". {BY_HAND} It is a report for ‹owner› to read "
        "and decide on: change no code, commit nothing, and fix nothing, whatever the tester finds.",
        "",
        f"1. Stand up a test world with `./e2e.sh serve`, or one from `./e2e.sh serve --list` that has what "
        f"{t['page'] or 'the page'} needs, and note its address, sign-in and process id.",
        *([f"It begins at Rouh's first screen, {t['page'] or '/'}, unless the goal names another page of Rouh: then begin "
           "there, in step 2's --url, and say so."] if (t['page'] or '/') == '/' else []),
        f"2. Run `rouh-trial run --review --trial {t['number']} --url http://127.0.0.1:<port>{t['page'] or '/'} --user <its "
        f"sign-in> --password <its password>{desk}` from your checkout. It drives the browser as "
        f"{name} and asks Rouh's tester at every step. Wait for it to finish, however long it takes.",
        "3. Stop the world by its process id.",
        f"4. In your last message say, in two plain sentences, whether {name} managed it and what tripped them up, "
        f"give the review's page, {link}, and say that nothing is fixed until ‹owner› chooses what on that page.",
    ])


async def run_by_hand(who, *, persona_id: str = "", goal: str = "", page: str = "", subject: str = "",
                      gene: str = "", again: int | None = None, job_no=None, request: dict | None = None,
                      device: str = "") -> dict:
    """A trial the person asked for ("trial this page with Boris", or Run trial again on a trial's page):
    queued here, and run by a run that stands a test world up for it."""
    import asyncio

    from rouh import nightly_feature, owner

    if again:
        was = await asyncio.to_thread(one, who, again)
        persona_id = persona_id or was["persona"]
        goal, page, subject, gene = goal or was["goal"], page or was["page"], subject or was["subject"], gene or was["gene"]
        job_no = job_no or was.get("job")
        device = device or was.get("device") or ""
    if job_no:
        j = await asyncio.to_thread(_job, who, job_no)
        goal, page, gene = goal or j.goal, page or j.page, gene or j.gene
        job_no = j.number
    page = str(page or "").strip()
    if not page and gene:
        page = await asyncio.to_thread(page_of_gene, gene)
        if not page:
            raise Refused(f"The gene {gene} has no page of its own: say the address to begin at.")
    page = page_of(page)
    if not goal:
        raise Refused("Say what the person is trying to do there, in one sentence, as they would put it.")
    if not page:
        raise Refused("Say where the trial begins: a page's address in Rouh, or the gene whose page it is.")
    # A trial the owner asked for in their own words is a review: a report to read, never fixed by itself.
    t = await asyncio.to_thread(lambda: start(who, persona_id=persona_id, goal=goal, page=page, subject=subject,
                                              gene=gene, job_no=job_no, mode="review", request=request,
                                              device=device))
    name = t["persona_name"]
    try:
        if nightly_feature.hooks.start is None:
            raise RuntimeError("Rouh's runs are not ready")
        agent = await asyncio.to_thread(nightly_feature.engine, who)
        got = await nightly_feature.hooks.start(
            brief=owner.say(by_hand_brief(t, name), who), title=f"Trial {t['number']}: {name} tries {t['job_name'] or t['subject'] or 'a page'}",
            preset="improve_myself", agent=agent, use=nightly_feature.USE, org_id=str(who.org_id),
            one_fields={"browser_port": nightly_feature._free_port()})
    except Exception as exc:  # noqa: BLE001 - said, and the trial says why it never ran
        log.exception("trial %s could not be started", t["number"])
        await asyncio.to_thread(broken, who, t["number"], f"Its run could not be started: {exc}")
        raise Refused(f"The trial could not be started ({str(exc).strip().rstrip('.') or type(exc).__name__}).") from None
    run = str(got.get("id") or "")
    await asyncio.to_thread(lambda: _m().Trial.objects.filter(**_whose(who), number=t["number"]).update(
        run_id=run, run_alone=True))
    return {**t, "run_id": run, "said": f"Test run {t['number']} is starting: {name} will go through {t['job_name'] or t['subject'] or 'it'}"
                                         f" on a {t['device_name'].lower()}"
                                         + (f", at {t['page']}" if t.get("outside") else "") + ". "
                                         "It takes a few minutes. Nothing is fixed from it until you choose what."}


__all__ = ["DEVICES", "DEVICE_NAMES", "DEVICE_SIZES", "device_of", "outside_url", "page_of", "BRIEF", "DEFAULT_PERSONA", "GUIDANCE", "HOW_BAD", "MATCH_USE", "NotFound", "Paused", "Refused", "SKIPPED",
           "STAGE", "PAUSED_STAGE", "USE", "build_paused", "paused_all", "pause_state", "set_paused", "is_paused",
           "broken", "close_stalled", "counts", "persona_read", "record", "reopen", "sighting", "default_persona", "finish", "listing", "one", "owner_said",
           "persona", "personas", "problem", "problems", "run_by_hand", "screen_key", "set_default_persona",
           "stage_section", "start", "step", "testers", "tester_read", "add_tester", "edit_tester", "remove_tester",
           "draft_tester", "jobs", "job", "edit_job", "delete_try", "delete_run", "journey_number", "void_try", "count_again", "where_it_went", "requests", "merge_duplicates", "job_whole", "KINDS", "request_title", "set_verdict", "say", "feedback_text", "VERDICTS", "MODES",
           "fix_chosen", "chosen", "teams", "team", "team_dict", "team_line", "set_team_paused", "is_team_name", "is_tester_name", "team_members", "team_keys", "team_create",
           "team_rename", "team_add", "team_remove", "team_delete", "set_tester_team"]
