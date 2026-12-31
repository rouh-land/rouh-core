# SPDX-License-Identifier: Apache-2.0
"""How much of the person's attention one notification takes, decided in code when it is written.

‹owner›, 30 December 2026: "too many notifications". Of the 593 written in the week before, 452 were about a
job, most of them opening with "Needs you: nothing", each dropped in over the page, counted on the bell and
pushed to the phone. The first cut kept every finished job that needed nothing as read, and ‹he› answered the
same day: "how would I know something is ready if I am waiting for it?", and of what only waited under the
bell: "I never really go there". So a notification is told or it is not, and who asked for the work decides:

- **`LOUD`**: on the screen, then the phone. Work ‹he› asked for ‹him›self (`asked_for`), once when it is
  ready, whether or not it needs anything; whatever clearly needs ‹him›; what stopped or failed; and everything
  not named here, so a kind nobody thought of is never lost.
- **`ACTIVITY`**: written as read. It is on the Notifications page and in its chat, and asks for no attention
  at all: work Rouh started by itself that does not clearly need ‹him›, a job saying again that it is done
  with nothing asked since, a tried change that went live, an app that is answering again.

A result that arrives while ‹he› is looking at its chat is read there and told nowhere else (`settledSpare`
in `app/notices.js`). Several jobs of one request are not held back to be told together: in that week four
results of one chat came within ten minutes of another, so a wait for the rest would delay every one for nothing.

**Three titles** (`title_of`): Done; Done with an optional step, said as optional in the words; and Needs you,
only when the work is blocked or incomplete without ‹him› (`run_report.REPORT_SHAPE`).

Nothing is deleted and nothing is a setting. What already waited was gone through once (`tidy_once`), and
what it marked read is written down so it can be put back.
"""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("rouh.notice_weight")

LOUD, ACTIVITY = "loud", "activity"

#: A report's first line, "**Needs you:** ...", and what it says after it (`run_report.REPORT_SHAPE`).
_NEEDS = re.compile(r"^\W{0,4}needs you\W{0,6}([^\n]*)", re.I)
#: The whole of that line when nothing at all is needed: "nothing.", "nothing right now.", "nothing to do."
_PLAIN = re.compile(r"^nothing(?: (?:right now|now|to do|needed|at all))?[\s.!*]*$", re.I)
_NOTHING = re.compile(r"^nothing\b", re.I)
#: "Needs you: nothing to finish this. Optional: ...", the step the person may take and need not.
_OPTIONAL = re.compile(r"^nothing\b[^\n]*?\boptional\b", re.I)


def _said(overview: str) -> str | None:
    """What a report says under Needs you, or None when it has no such line."""
    got = _NEEDS.match(str(overview or "").strip())
    return got.group(1).strip() if got else None


def asks(overview: str) -> bool:
    """Whether a report says that the work needs the person."""
    said = _said(overview)
    return said is not None and not _NOTHING.match(said)


def optional(overview: str) -> bool:
    """Whether a report names a step that is the person's to take or leave."""
    return bool(_OPTIONAL.match(_said(overview) or ""))


#: What a result is when the job did what it was asked (`job_phone.message_for`).
FINISHED = frozenset({"page", "files", "answer", "change"})

#: The `app_state` key saying the person started a run by hand, with no chat and so no words of theirs kept.
BY_HAND = "run_by_hand:"


def by_hand(run_id: str) -> None:
    """The person started this run with a press or in the Start box (`starting.start`). Never raises."""
    from .models.memory import AppState

    try:
        AppState.objects.get_or_create(key=f"{BY_HAND}{run_id}", defaults={"value": str(time.time())})
    except Exception:  # noqa: BLE001 - its result is still on its own page
        log.exception("run %s: that it was started by hand could not be kept", run_id)


def asked_for(job_id: str) -> float:
    """When the person last asked this job for something themselves, or 0.0 for work Rouh started.

    Their own words kept with the run say so (`his_word.keep`): what started it, what they said to it since,
    or what they stored with a scheduled item. A run the heartbeat, a night or another job started has none,
    or only words carried over from the job above it, which tells them itself."""
    from .models import RunWords
    from .models.memory import AppState

    said = RunWords.objects.filter(run_id=job_id, from_run="").order_by("-at").values_list("at", flat=True).first()
    if said:
        return float(said)
    hand = AppState.objects.filter(key=f"{BY_HAND}{job_id}").values_list("value", flat=True).first()
    return float(hand or 0)


def _told_since(job_id: str, asked: float) -> bool:
    """Whether the last thing this job said since it was asked is already that it is done. Not when it was
    that it needs the person, or a step only they can do: then done is news."""
    from django.db.models import Q

    from . import notices

    title = (notices._model().objects.filter(
        Q(key__startswith=f"job:{job_id}:") | Q(key__startswith=f"handoff:{job_id}:"), created_at__gte=asked)
        .order_by("-id").values_list("title", flat=True).first())
    return str(title or "").startswith((DONE, UPDATE_HEAD))


def of_job(job_id: str, result: dict, overview: str) -> str:
    """The weight of what one job ended with."""
    kind = str(result.get("kind") or "")
    if kind == "saving_again":
        return ACTIVITY     # it is saved again by itself, and says so when it is or cannot be
    asked = asked_for(job_id)
    if kind == "failed" and not asked:
        return ACTIVITY     # Rouh's own checks of its jobs say this where it matters (`job_watch`)
    if kind not in FINISHED or result.get("short") or (kind == "change" and not result.get("live")):
        return LOUD
    if asks(overview):
        return of_beat(job_id) if not asked and _is_beat(job_id) else LOUD
    return LOUD if asked and not _told_since(job_id, asked) else ACTIVITY


#: How a finished job's title starts: done, done with a step the person may take, and one that needs them.
DONE = "\u2705 Done"
DONE_HEAD, OPTIONAL_HEAD, ASKS_HEAD = f"{DONE}:", f"{DONE}, optional step:", "\U0001f449 Needs you:"
#: What a job says after its report was given, with nothing asked of it since: the new thing alone
#: (`rouh/report_again.py`).
UPDATE_HEAD = "\u270f\ufe0f Update:"


def title_of(title: str, result: dict, overview: str) -> str:
    """A finished job's title, by what its report says is left. Tried by a made-up person on 30 December
    2026: "It's got a green tick, says 'Done', and then the first line says 'Needs you' ... I'd walk right
    past a 400 euro decision". ‹owner›, the same day: "if it is done, usually it is done ... it is done,
    but optionally you could do x. is an often case"."""
    if str(result.get("kind") or "") not in FINISHED or not title.startswith(DONE_HEAD):
        return title
    head = ASKS_HEAD if asks(overview) else OPTIONAL_HEAD if optional(overview) else DONE_HEAD
    return head + title[len(DONE_HEAD):]


#: A report's overview: what it says under Needs you, then its Result.
_TWO = re.compile(r"^\W{0,4}needs you\W{0,6}(?P<needs>.+?)\n\s*\n\W{0,4}result\W{0,6}(?P<result>.+)$", re.I | re.S)


def words_of(result: dict, overview: str) -> str:
    """What a finished job's notification says under its title, which already says whether it is done or needs
    the person: the result, and the optional step after it, with no "Needs you: nothing" to push both off a
    phone's screen. Its message in the chat keeps the report as it is."""
    got = _TWO.match(str(overview or "").strip())
    if not got or str(result.get("kind") or "") not in FINISHED:
        return overview
    needs, said = got["needs"].strip(), got["result"].strip()
    if asks(overview):
        return f"{needs}\n\n**Result:** {said}"
    if optional(overview):
        step = re.split(r"\boptional\b", needs, maxsplit=1, flags=re.I)[1]
        return f"{said}\n\n**Optional**{step}"
    return said if _PLAIN.match(needs) else overview


def _is_beat(job_id: str) -> bool:
    from . import heartbeat_jobs

    try:
        return heartbeat_jobs.is_beat_job(job_id)
    except Exception:  # noqa: BLE001 - a doubt is told
        log.exception("could not read whether job %s is a heartbeat's", job_id)
        return False


def of_beat(job_id: str) -> str:
    """A heartbeat check whose report names something needed. The check itself decides what the person is told
    and tells it (`HeartbeatBeat.outcome`), so its own job says it a second time to nobody. One that never got
    as far as deciding is told."""
    from .models import HeartbeatBeat

    decided = HeartbeatBeat.objects.filter(run_id=job_id).exclude(outcome="").exists()
    return ACTIVITY if decided else LOUD


# --- settling what is over ------------------------------------------------------------------


#: What a job said on the way that its finishing settles, by the word in its key (`job_phone.message_for`).
_ON_THE_WAY = ("stuck", "saving", "stopped", "stalled", "failed")


def settle_job(who, job_id: str, except_id: int, finished: bool, silent: bool = False) -> int:
    """One notification a job: its earlier unread ones that asked for nothing are read when it says something
    new, and once it has finished, the ones saying it was stuck or stopped too. One that named something the
    person has to do stays until it is read, or its chat is opened. What is `silent` takes the place of
    nothing: the "Done" they have not seen yet is the only one that tells them."""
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
        elif not silent and what in FINISHED and "not live" not in r.title and "Not finished" not in r.title \
                and not r.title.startswith(ASKS_HEAD) and not asks(r.body):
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
    """Whether a notification that waits today is old news. Newer work the person asked for is told as
    it finishes (`of_job`); what had piled up before is not told again."""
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
    said = _said(row.body) or ""
    if _PLAIN.match(said) and "\u26a0" not in f"{row.body}{row.details}":
        return True
    if _NOTHING.match(said):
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


__all__ = ["ACTIVITY", "LOUD", "asked_for", "asks", "by_hand", "chat_opened", "chat_seen", "of_job", "optional",
           "settle_apps", "settle_job", "tidy_once", "title_of", "words_of"]
