# SPDX-License-Identifier: Apache-2.0
"""How much of the person's attention one notification takes, decided in code when it is written.

‹owner›, 30 December 2026: "too many notifications. In multiple solutions should be deployed to resolve
that issue". Of the 593 written in the week before, 452 were about a job, most of
them opening with "Needs you: nothing", and each was dropped in over the page, counted on the bell and
pushed to the phone; 2,500 were unread. So a notification now has one of three weights:

- **`LOUD`**: as before, on the screen, then the phone. Everything not named below, so a kind nobody
  thought of is never lost: a question, a decision, a failure, a reminder, a job that needs the person.
- **`BELL`**: unread under the bell, never over the page and never on the phone. A job that says nothing
  is needed and still names something open, or a heartbeat check that restates what another job said.
- **`ACTIVITY`**: written as read. It is on the Notifications page and in its chat, and asks for no
  attention at all: a finished job whose report says plainly that nothing is needed, a tried change that
  went live, an app that is answering again.

Nothing is deleted and nothing is a setting. What already waited was gone through once by the same rule
(`tidy_once`), and what it marked read is written down so it can be put back.
"""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("rouh.notice_weight")

LOUD, BELL, ACTIVITY = "loud", "bell", "activity"

#: A report's first line, "**Needs you:** ...", and what it says after it (`run_report.REPORT_SHAPE`).
_NEEDS = re.compile(r"^\W{0,4}needs you\W{0,6}([^\n]*)", re.I)
#: The whole of that line when nothing at all is needed: "nothing.", "nothing right now.", "nothing to do."
_PLAIN = re.compile(r"^nothing(?: (?:right now|now|to do|needed|at all))?[\s.!*]*$", re.I)
_NOTHING = re.compile(r"^nothing\b", re.I)
#: What a report marks as still open.
_OPEN = "⚠"


def of_report(overview: str, details: str = "") -> str:
    """The weight of a finished job's report, from its own first line. One that has no such line, or whose
    line names something, is `LOUD`: a doubt is always told."""
    got = _NEEDS.match(str(overview or "").strip())
    said = got.group(1).strip() if got else ""
    if not _NOTHING.match(said):
        return LOUD
    if _PLAIN.match(said) and _OPEN not in f"{overview}{details}":
        return ACTIVITY
    return BELL


#: What a result is when the job did what it was asked (`job_phone.message_for`).
FINISHED = frozenset({"page", "files", "answer", "change"})


def of_job(job_id: str, result: dict, overview: str, details: str = "") -> str:
    """The weight of what one job ended with. Stopped, failed, short of its end, or not live: `LOUD`."""
    kind = str(result.get("kind") or "")
    if kind == "saving_again":
        return BELL     # it is saved again by itself, and says so when it is or cannot be
    if kind not in FINISHED or result.get("short") or (kind == "change" and not result.get("live")):
        return LOUD
    weight = of_report(overview, details)
    return of_beat(job_id) if weight == LOUD and _is_beat(job_id) else weight


#: How a finished job that names something the person has to do is headed, in place of "Done".
DONE_HEAD, ASKS_HEAD = "\u2705 Done:", "\U0001f449 Needs you:"


def title_of(title: str, result: dict, overview: str) -> str:
    """A finished job's title, saying so when its report asks something of the person. Tried by a made-up
    person on 30 December 2026: "It's got a green tick, says 'Done', and then the first line says 'Needs you'
    ... I'd walk right past a 400 euro decision"."""
    if str(result.get("kind") or "") in FINISHED and title.startswith(DONE_HEAD) \
            and _NEEDS.match(str(overview or "").strip()) and of_report(overview) == LOUD:
        return ASKS_HEAD + title[len(DONE_HEAD):]
    return title


def _is_beat(job_id: str) -> bool:
    from . import heartbeat_jobs

    try:
        return heartbeat_jobs.is_beat_job(job_id)
    except Exception:  # noqa: BLE001 - a doubt is told
        log.exception("could not read whether job %s is a heartbeat's", job_id)
        return False


def of_beat(job_id: str) -> str:
    """A heartbeat check that names something needed. What it sent the person itself is already a
    notification of its own; what it only noted waits under the bell."""
    from .models import HeartbeatBeat

    told = HeartbeatBeat.objects.filter(run_id=job_id, outcome="telegram").exists()
    return ACTIVITY if told else BELL


# --- settling what is over ------------------------------------------------------------------


#: What a job said on the way that its finishing settles, by the word in its key (`job_phone.message_for`).
_ON_THE_WAY = ("stuck", "saving", "stopped", "stalled")


def settle_job(who, job_id: str, except_id: int, finished: bool) -> int:
    """One notification a job: its earlier unread ones that asked for nothing are read when it says something
    new, and once it has finished, the ones saying it was stuck or stopped too. One that named something the
    person has to do stays until it is read, or its chat is opened."""
    from . import notices

    user_id, org_id = notices._ids(who)
    if not job_id:
        return 0
    rows = notices._model().objects.filter(
        user_id=user_id, org_id=org_id, kind="job", key__startswith=f"job:{job_id}:", decision_id=None,
        state__in=(notices.NEW, notices.LATER)).exclude(id=except_id)
    over = []
    for r in rows[:100]:
        what = notices.job_of(r.key)[1]
        if what in _ON_THE_WAY:
            if finished:
                over.append(r.id)
        elif what in FINISHED and "not live" not in r.title and "Not finished" not in r.title \
                and of_report(r.body, r.details) != LOUD:
            over.append(r.id)
    return notices.act(who, over, "read")


#: What opening a chat reads: what that chat itself says. A decision, a reminder and a step only the person
#: can do keep waiting until they are dealt with.
IN_CHAT = ("job", "message")


def chat_seen(who, chat: str) -> int:
    """The person opened this chat or wrote in it: what waited to be read about it is on the screen in it."""
    from . import notices, run_report

    if who is None or not chat:
        return 0
    user_id, org_id = notices._ids(who)
    ids = list(notices._model().objects.filter(
        user_id=user_id, org_id=org_id, kind__in=IN_CHAT, decision_id=None,
        link=run_report.chat_address(chat), state__in=(notices.NEW, notices.LATER),
    ).order_by("-id").values_list("id", flat=True)[:100])
    return notices.act(who, ids, "read")


async def chat_opened(who, chat: str) -> None:
    """`chat_seen`, and every tab's bell told. Never raises: the chat opens either way."""
    import asyncio

    from . import notices

    try:
        if await asyncio.to_thread(chat_seen, who, chat):
            await notices.tell(who)
    except Exception:  # noqa: BLE001
        log.exception("the notifications of chat %s could not be marked read", chat)


_DOWN = re.compile(r"^apps-down-([\d-]+)-\d+$")


def _apps_over(who, still_down) -> list[tuple[int, str]]:
    """Every waiting "is not answering" whose apps all answer again, with the state it is in."""
    from . import notices

    user_id, org_id = notices._ids(who)
    down = {str(i) for i in still_down}
    over = []
    for ident, key, state in notices._model().objects.filter(
            user_id=user_id, org_id=org_id, kind="apps", key__startswith="apps-down-",
            state__in=(notices.NEW, notices.LATER)).order_by("-id").values_list("id", "key", "state")[:500]:
        got = _DOWN.match(key)
        if got and not set(got.group(1).split("-")) & down:
            over.append((ident, state))
    return over


def settle_apps(who, still_down) -> int:
    """Every "is not answering" whose apps all answer again is read."""
    from . import notices

    over, n = [ident for ident, _ in _apps_over(who, still_down)], 0
    for i in range(0, len(over), 100):
        n += notices.act(who, over[i:i + 100], "read")
    return n


# --- what already waited --------------------------------------------------------------------

TIDIED = "notices_tidied_20261230"
#: A finished job from before this many days that never said it needs anything is no news any more.
OLD_DAYS = 7


def _over(row, beats: dict, now: float) -> bool:
    """Whether a notification that waits today would not have waited under the rule above."""
    from . import notices

    old = row.created_at < now - OLD_DAYS * 86400
    if row.decision_id:
        return False
    if row.kind == "trials":
        return row.key.startswith("trial-shipped-")
    if row.kind == "apps":
        return row.key.startswith("apps-up-")
    if row.kind != "job":
        return False
    job, what = notices.job_of(row.key)
    if what == "saving":
        return old
    if what not in FINISHED or not row.title.startswith("✅"):
        return False
    weight = of_report(row.body, row.details)
    if weight == ACTIVITY:
        return True
    if weight == BELL:
        return old
    if job in beats:
        return old or beats[job] == "telegram"
    return old and not _NEEDS.search(row.body.strip())


def _who(user_id, org_id):
    return type("Who", (), {"user_id": user_id, "org_id": org_id})()


def tidy_once(now: float | None = None) -> int:
    """What waited under the bell before this rule, gone through by it once: marked read, never dismissed or
    deleted, with the numbers written down first (`TIDIED`) so `notices.undo` can put each back."""
    from django.db import IntegrityError, transaction

    from . import notices
    from .models import HeartbeatBeat, HostedApp
    from .models.memory import AppState

    now = now or time.time()
    try:
        with transaction.atomic():
            AppState.objects.create(key=TIDIED, value="[]")
    except IntegrityError:
        return 0
    model, last, changed, people = notices._model(), 0, [], {}
    while True:
        rows = list(model.objects.filter(id__gt=last, state__in=(notices.NEW, notices.LATER))
                    .order_by("id")[:300])
        if not rows:
            break
        last = rows[-1].id
        jobs = [notices.job_of(r.key)[0] for r in rows if r.kind == "job"]
        # bounded: the beats of the 300 notifications in hand.
        beats = dict(HeartbeatBeat.objects.filter(run_id__in=[j for j in jobs if j][:300])
                     .values_list("run_id", "outcome")[:600])
        for r in rows:
            whose = (r.user_id, r.org_id)
            people.setdefault(whose, [])
            if _over(r, beats, now):
                people[whose].append(r.id)
                changed.append([r.id, r.state])
    for (user_id, org_id), ids in people.items():
        down = (HostedApp.objects.filter(user_id=user_id, org_id=org_id, state="down")
                .values_list("id", flat=True)[:500])
        for ident, state in _apps_over(_who(user_id, org_id), down):
            if ident not in ids:
                ids.append(ident)
                changed.append([ident, state])
    AppState.objects.filter(key=TIDIED).update(value=json.dumps(changed))
    n = 0
    for (user_id, org_id), ids in people.items():
        who = _who(user_id, org_id)
        for i in range(0, len(ids), 100):
            n += notices.act(who, ids[i:i + 100], "read")
    log.info("notifications that asked for nothing and still waited: %d marked read", n)
    return n


__all__ = ["ACTIVITY", "BELL", "LOUD", "chat_opened", "chat_seen", "of_job", "of_report", "settle_apps",
           "settle_job", "tidy_once"]
