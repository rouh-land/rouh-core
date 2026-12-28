"""The heartbeat's rows: its state, its events, its spend, its beats and the approval queue.

Everything the heartbeat keeps in the database is read and written here, each row by its
person's `user_id` and `org_id`: the settings row and what waits on it, what it has spent and
its daily cap, each beat's row, and the queue of what needs the owner's yes, named by its
decision's number. The loop that uses them is `rouh/heartbeat.py`.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from . import clock, quests
from .heartbeat_settings import DEFAULT_CAP, DEFAULT_INTERVAL, config_of

if TYPE_CHECKING:
    from .heartbeat_policy import Beat

log = logging.getLogger("rouh.heartbeat")

#: The most events kept waiting for a beat.
PENDING_MOST = 40


@dataclass
class _Who:
    user_id: str
    org_id: str


# --- the rows ------------------------------------------------------------------------


def _models():
    from . import models

    return models


def _whose(who) -> dict:
    return {"user_id": str(who.user_id), "org_id": str(who.org_id)}


def ensure(who):
    """This person's heartbeat, made with the default settings the first time. Never None."""
    m = _models()
    row = m.HeartbeatState.objects.filter(**_whose(who)).first()
    if row is not None:
        return row
    now = time.time()
    row, _made = m.HeartbeatState.objects.get_or_create(
        **_whose(who),
        defaults=dict(state="on", interval_minutes=DEFAULT_INTERVAL, daily_cap=DEFAULT_CAP,
                      config={}, pending=[], own={}, notes=[], wakes=[], sent=[], held=[],
                      created_at=now, updated_at=now))
    return row


def is_off(who) -> bool:
    """Whether this Rouh's heartbeat is Off (`lean`, item `heartbeat`): nothing beats by itself."""
    from . import lean

    org = str(getattr(who, "org_id", "") or "") or None
    return not lean.runs("heartbeat", org)


#: What a beat skipped because the heartbeat is Off says.
OFF_SAID = ("The heartbeat is off on this Rouh. Turn it on in Heartbeat (Background checks), Settings, "
            "or in Anatomy (Settings), Meta, What Rouh keeps and runs.")


def state_of(who):
    return _models().HeartbeatState.objects.filter(**_whose(who)).first()


def _save(row, **fields) -> None:
    fields["updated_at"] = time.time()
    _models().HeartbeatState.objects.filter(id=row.id).update(**fields)
    for key, value in fields.items():
        setattr(row, key, value)


def _looked(row, now: float, said: str) -> None:
    """When the timer last looked in code and found nothing, for the page: a look leaves no beat."""
    from django.db import transaction

    m = _models()
    with transaction.atomic():
        fresh = m.HeartbeatState.objects.select_for_update().filter(id=row.id).first()
        if fresh is None:
            return
        own = dict(fresh.own or {})
        own["last_look"] = {"at": now, "said": said[:200]}
        m.HeartbeatState.objects.filter(id=row.id).update(own=own)
    row.own = own


def _owned(who_pair, beat: "Beat | None", kind: str) -> list:
    """What is the heartbeat's own of this kind, and the quest's the beat is on."""
    user_id, org_id = who_pair
    if not user_id:
        return []
    m = _models()
    own = (m.HeartbeatState.objects.filter(user_id=user_id, org_id=org_id)
           .values_list("own", flat=True).first())
    found = list((own or {}).get(kind, [])) if isinstance(own, dict) else []
    if beat is not None and beat.work_id is not None:
        work = quests.by_id(user_id, org_id, beat.work_id)
        if work is not None:
            found += list((work.own or {}).get(kind, []))
    return found


def _own_add(beat: Beat, kind: str, value: str) -> None:
    if beat.work_id is not None:
        quests.own_add(beat.user_id, beat.org_id, beat.work_id, kind, value)
        return
    _state_own_add(beat.user_id, beat.org_id, kind, value)


def _state_own_add(user_id: str, org_id: str, kind: str, value: str, most: int = 199) -> None:
    from django.db import transaction

    m = _models()
    with transaction.atomic():
        row = (m.HeartbeatState.objects.select_for_update()
               .filter(user_id=user_id, org_id=org_id).first())
        if row is None:
            return
        own = dict(row.own or {})
        listed = [v for v in own.get(kind, []) if v != value][-most:]
        own[kind] = listed + [value]
        m.HeartbeatState.objects.filter(id=row.id).update(own=own, updated_at=time.time())


def _add_event(who, event: dict) -> bool:
    """One event onto the waiting list. False when there is no heartbeat for this person."""
    from django.db import transaction

    m = _models()
    with transaction.atomic():
        row = m.HeartbeatState.objects.select_for_update().filter(**_whose(who)).first()
        if row is None:
            return False
        pending = list(row.pending or [])
        pending.append(event)
        m.HeartbeatState.objects.filter(id=row.id).update(
            pending=pending[-PENDING_MOST:], updated_at=time.time())
    return True


def _take_events(row) -> list:
    """Every waiting event, taken off the list for the beat that is handling them."""
    from django.db import transaction

    m = _models()
    with transaction.atomic():
        fresh = m.HeartbeatState.objects.select_for_update().get(id=row.id)
        events = list(fresh.pending or [])
        m.HeartbeatState.objects.filter(id=row.id).update(pending=[], updated_at=time.time())
    row.pending = []
    return events


def _put_back(row, events: list) -> None:
    from django.db import transaction

    if not events:
        return
    m = _models()
    with transaction.atomic():
        fresh = m.HeartbeatState.objects.select_for_update().get(id=row.id)
        merged = (events + list(fresh.pending or []))[-PENDING_MOST:]
        m.HeartbeatState.objects.filter(id=row.id).update(pending=merged, updated_at=time.time())


def _midnight() -> float:
    now = clock.now()
    return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def beat_chats(row) -> list[str]:
    """Every chat this person's beats run in: the Heartbeat chat and each quest's."""
    chats = [row.chat_id] if row.chat_id else []
    # bounded: one person's quests, a handful, one column
    chats += [c for c in _models().LongWork.objects.filter(user_id=row.user_id, org_id=row.org_id)
              .exclude(chat_id="").values_list("chat_id", flat=True)]
    # And the chats of quests deleted or reset (`quests.reset`): what their beats cost
    # today was really spent, and still counts against the daily cap.
    fresh = _models().HeartbeatState.objects.filter(id=row.id).values_list("own", flat=True).first()
    chats += [c for c in ((fresh or {}).get("retired_chats") or []) if c and c not in chats]
    return chats


def spend(row, since: float = 0.0) -> Decimal:
    """What every beat cost since then, the heartbeat's and each quest's: the model requests
    made in the chats beats ran in until 18 November 2026, and what each beat that is a job cost
    per use, its wake-up check and its job (`HeartbeatBeat.cost`)."""
    return _spent_between(row, since, None)


def _spent_between(row, start: float, end: float | None) -> Decimal:
    from django.db.models import Sum

    m = _models()
    total = Decimal("0")
    chats = beat_chats(row)
    if chats:
        reqs = m.LLMRequest.objects.filter(session_id__in=chats, started_at__gte=start,
                                           user_id=row.user_id, org_id=row.org_id)
        if end is not None:
            reqs = reqs.filter(started_at__lt=end)
        total += Decimal(reqs.aggregate(n=Sum("cost_usd"))["n"] or 0)
    jobs = m.HeartbeatBeat.objects.filter(user_id=row.user_id, org_id=row.org_id, kind="job",
                                          started_at__gte=start, cost__isnull=False)
    if end is not None:
        jobs = jobs.filter(started_at__lt=end)
    total += Decimal(jobs.aggregate(n=Sum("cost"))["n"] or 0)
    return total


def _chat_spend(chat: str, user_id: str, since: float) -> Decimal:
    if not chat:
        return Decimal("0")
    from django.db.models import Sum

    found = _models().LLMRequest.objects.filter(
        session_id=chat, started_at__gte=since, user_id=user_id).aggregate(n=Sum("cost_usd"))["n"]
    return Decimal(found or 0)


_dollars = quests.dollars

#: What the next full beat may cost is judged by the newest of these many, from this
#: many days back (`beat_reserve`).
RESERVE_BEATS, RESERVE_DAYS = 10, 7


def beat_reserve(row) -> Decimal:
    """What the next full beat may cost: the most any of the newest full beats cost, but
    never more than the cap itself.

    Kept back from the cap before a beat starts, so a beat never starts with too little
    left to finish (4 November 2026: $6.70 spent against a $6.00 cap, a beat having started
    with some cents left). Never more than the cap, so a day with nothing spent always gets
    a beat even after one dear one; a beat that runs into the cap is stopped (`_full`).
    """
    since = time.time() - RESERVE_DAYS * 86400
    costs = list(_models().HeartbeatBeat.objects.filter(
        user_id=row.user_id, org_id=row.org_id, started_at__gte=since, cost__isnull=False)
        .exclude(status__in=("skipped", "running", "queued"))
        .order_by("-id").values_list("cost", flat=True)[:RESERVE_BEATS])
    most = max((Decimal(c) for c in costs), default=Decimal(0))
    return min(most, Decimal(row.daily_cap or 0))


def cap_reached(row, cfg: dict, spent: Decimal, reserve: Decimal) -> str:
    """Why no full beat runs again today, in a sentence, or "" while one may.

    Said the same way on the Heartbeat page, the Beats page, in its status and as the
    reason of a beat skipped for it."""
    cap = Decimal(row.daily_cap or 0)
    if spent + reserve <= cap and spent < cap:
        return ""
    back = (f"beats again tomorrow at {cfg['hours']['work_from']}" if cfg["wakes"]["timer"]
            else "beats again tomorrow")
    if spent > cap:
        return (f"Paused for today: daily cap of {_dollars(cap)} reached ({_dollars(spent)} "
                f"spent, {_dollars(spent - cap)} over, by the beat that was running when it "
                f"was reached); {back}.")
    if spent >= cap:
        return (f"Paused for today: daily cap of {_dollars(cap)} reached "
                f"({_dollars(spent)} spent); {back}.")
    return (f"Paused for today: {_dollars(cap - spent)} of the {_dollars(cap)} daily cap is "
            f"left ({_dollars(spent)} spent), less than a beat can cost (up to "
            f"{_dollars(reserve)}); {back}.")


def cap_state(row, cfg: dict | None = None) -> str:
    """`cap_reached` for this person now, read from the database."""
    cfg = cfg or config_of(row)
    return cap_reached(row, cfg, spend(row, _midnight()), beat_reserve(row))


# --- the beats and the queue ------------------------------------------------------------


def _beat_row(who, trigger: str, events: list, *, status: str, reason: str = "",
              work_id: int | None = None, beat_id: int | None = None,
              subjects: list | None = None) -> int:
    now = time.time()
    extra = {"kind": "job", "subjects": list(subjects or [])[:20]} if subjects is not None else {}
    if beat_id is not None:
        # A check the owner asked for (`questcheck.ask`): its row, queued until now, is the beat.
        _models().HeartbeatBeat.objects.filter(id=beat_id).update(
            events=events[:PENDING_MOST], status=status, reason=reason[:600],
            finished_at=now if status == "skipped" else None, **extra)
        return beat_id
    row = _models().HeartbeatBeat.objects.create(
        **_whose(who), trigger=trigger, work_id=work_id, events=events[:PENDING_MOST],
        status=status, reason=reason[:600], started_at=now,
        finished_at=now if status == "skipped" else None, **extra)
    return row.id


def skipped(who, trigger: str, events: list, reason: str, work_id: int | None = None,
            beat_id: int | None = None) -> int:
    log.info("heartbeat skipped (%s%s): %s", trigger, f", work {work_id}" if work_id else "", reason)
    return _beat_row(who, trigger, events, status="skipped", reason=reason, work_id=work_id,
                     beat_id=beat_id)


def queue(beat: Beat | None, who_pair, *, tool: str, args: dict, what: str, to_whom: str,
          why: str, cost: str, blocking: bool, duty: str = "", work_id: int | None = None) -> int:
    user_id, org_id = who_pair
    if beat is not None and work_id is None:
        work_id = beat.work_id
    row = _models().HeartbeatApproval.objects.create(
        user_id=user_id, org_id=org_id, beat_id=beat.id if beat else None, work_id=work_id,
        duty=duty[:40] if work_id is None else "", tool=tool or "", args=args or {},
        what=what[:1000], to_whom=to_whom[:300], why=why[:1000], cost=cost[:200],
        blocking=bool(blocking), state="waiting", asked_at=time.time())
    if beat is not None:
        beat.asked.append(row.id)
    return row.id


def _numbers_of(user_id, org_id, ids, *, take_in: bool = True) -> dict[str, int]:
    """The decisions' numbers of these approvals, {approval id: number} (`decisions`)."""
    from . import decisions

    try:
        return decisions.numbers_of_sources(_Who(str(user_id), str(org_id)), "approval", ids,
                                            take_in=take_in)
    except Exception:
        log.exception("the approvals' decision numbers could not be read")
        return {}


def decision_numbers_of(rows) -> dict[int, int]:
    """{approval id: its decision's number} for these approvals, for a page that lists them
    (`approval_line`); one that is no decision yet is left out."""
    whose: dict[tuple, list] = {}
    for a in rows:
        whose.setdefault((str(a.user_id), str(a.org_id)), []).append(a.id)
    out: dict[int, int] = {}
    for (user_id, org_id), ids in whose.items():
        for ident, number in _numbers_of(user_id, org_id, ids, take_in=False).items():
            out[int(ident)] = number
    return out


def approval_ids_of(who, numbers) -> dict[int, int]:
    """{decision number: approval id} for the decisions a beat or Rouh's tool names by number
    (heartbeat_end's approvals, the heartbeat tool's answer and delete_approval): the number is
    the only name an approval is given, so it is turned back into the queue's own id here."""
    from . import decision_numbers

    wanted = {n for n in (decision_numbers.read(str(x)) for x in (numbers or [])) if n}
    if not wanted:
        return {}
    rows = (_models().Decision.objects.filter(**_whose(who), source="approval",
                                             number__in=wanted)
            .values_list("number", "source_id"))
    return {number: int(sid) for number, sid in rows if str(sid).isdigit()}


def decision_holding(who, approval_id):
    """The decision still answerable that holds this approval, as its own question or as one
    call of a job's bundle (`decision_sources.ApprovalSource`), or None when none does."""
    from . import decisions

    try:
        ident = str(int(str(approval_id).strip().lstrip("#")))
    except (TypeError, ValueError):
        return None
    rows = _models().Decision.objects.filter(**_whose(who), source="approval",
                                             status__in=decisions.ANSWERABLE).order_by("-id")
    for row in rows:
        if str(row.source_id) == ident or any(
                isinstance(p, dict) and str(p.get("approval") or "") == ident
                for p in row.prepared or []):
            return row
    return None


async def answer_as_decision(who, row, yes: bool, *, channel: str, confirm: str = "",
                             approval_id=None) -> dict:
    """The owner's yes or no to a heartbeat or job approval, given the one way every answer is
    (`decisions.answer`, 191-02 package 1.4): its risk confirmed when it spends, sends,
    publishes or cannot be undone, and its undo window before anything runs. One call of a
    bundle is answered as that item alone. {"ok", "said", "confirm": risk or ""}."""
    from . import decision_desk, decisions

    word = "yes" if yes else "no"
    item = str(approval_id) if approval_id is not None and row.items and any(
        str(i.get("id")) == str(approval_id) for i in row.items) else ""
    kw = ({"items": {item: word}} if item else {"choice": [word]})
    desk = decision_desk.LIVE
    try:
        if desk is not None:
            got = await desk.answer(who, row.id, confirm=confirm, channel=channel, **kw)
        else:
            got = await asyncio.to_thread(lambda: decisions.answer(
                who, row.id, confirm=confirm, channel=channel, **kw))
    except decisions.NeedsConfirm as exc:
        return {"ok": False, "confirm": exc.risk,
                "said": f"{decisions.name_of(row)} not answered: {exc}"}
    except decisions.Refused as exc:
        return {"ok": False, "confirm": "", "said": f"{decisions.name_of(row)}: {exc}"}
    return {"ok": True, "confirm": "",
            "said": f"{decisions.name_of(row)}: " + (got.get("said") or "Answered.")}


def _name_of(a) -> str:
    """How an approval is named to the owner: its decision, "Decision 351", or "Approval 16"
    when it is no decision yet."""
    number = _numbers_of(a.user_id, a.org_id, [a.id], take_in=False).get(str(a.id))
    return _called(a, number) if number else "This approval"


def _called(a, number) -> str:
    """"Decision 351", or "Action 430" when the person's row of it is a hands-on step only they
    can do (`rouh/actions.py`), which shares the numbers."""
    from . import decision_numbers
    from .models import Decision

    try:
        kind = (Decision.objects.filter(user_id=str(a.user_id), org_id=str(a.org_id or ""),
                                        number=number).values_list("kind", flat=True).first()
                or "")
    except Exception:  # noqa: BLE001 - named as a decision
        kind = ""
    return decision_numbers.called(number, kind)


def approval_line(a, number=None) -> str:
    """One queue entry, as it is said: what, to whom, why, at what cost.

    Named only by its decision's number, "Decision 351", which is how the owner knows it and
    what heartbeat_end and the heartbeat tool take (`approval_ids_of`). Never the queue's own
    id: "#16" reads as a decision's number and is not one, and two names for one thing is one
    too many (Petar, 29 October 2026: "no, I don't want duplicates")."""
    line = f"{_called(a, number)}: {a.what}" if number else f"Not yet a decision: {a.what}"
    if a.to_whom:
        line += f" To: {a.to_whom}."
    if a.why:
        line += f" Why: {a.why}"
    if a.cost:
        line += f" Cost: {a.cost}."
    return " ".join(line.split())


def beat_address(beat_id) -> str:
    """One beat's own place: the beats' page with that beat opened and brought into view
    (`beatspage.js`). Petar, 29 October 2026 (fr_7765d34deebf): a heartbeat's notice opened
    the Heartbeat page, not the beat it was about, and once the notice was gone the beat
    could not be found again."""
    from . import addressing

    return f"{addressing.anatomy_address('beats')}?beat={int(beat_id)}"


def waiting(who, work_id=Ellipsis) -> list:
    rows = _models().HeartbeatApproval.objects.filter(**_whose(who), state="waiting")
    if work_id is not Ellipsis:
        rows = rows.filter(work_id=work_id)
    return list(rows.order_by("id"))


#: An approval that ran because a beat may now do it by itself, with nobody's yes
#: (`Heartbeat.settle_by_rule`).
RULE_STATE = "rule"

#: How many deleted approvals are remembered, so a late yes to one can say it is gone.
DELETED_MOST = 500


def delete_approvals(who, ids) -> str:
    """Delete these waiting approvals for good: not a yes and not a no.

    Nothing they describe ever runs, and no event is raised, so the heartbeat is never told
    they were answered; its next beat simply no longer finds them waiting. Their numbers are
    kept on the heartbeat's own record, so a late yes to one can say it is gone.
    An approval already answered is a record of what happened, and is left alone."""
    from django.db import transaction

    if not isinstance(ids, list) or not ids:
        raise ValueError("Pick at least one approval.")
    try:
        wanted = sorted({int(str(i).strip().lstrip("#")) for i in ids})[:200]
    except (TypeError, ValueError):
        raise ValueError("ids are the approvals' numbers.") from None
    m = _models()
    numbers = {int(k): v for k, v in _numbers_of(who.user_id, who.org_id, wanted,
                                                 take_in=False).items()}
    with transaction.atomic():
        rows = list(m.HeartbeatApproval.objects.select_for_update()
                    .filter(**_whose(who), id__in=wanted))
        gone = [a.id for a in rows if a.state == "waiting"]
        answered = [a for a in rows if a.state != "waiting"]
        if gone:
            m.HeartbeatApproval.objects.filter(**_whose(who), id__in=gone,
                                               state="waiting").delete()
            state = m.HeartbeatState.objects.select_for_update().filter(**_whose(who)).first()
            if state is not None:
                own = dict(state.own or {})
                kept = [i for i in own.get("deleted_asks", []) if i not in gone]
                own["deleted_asks"] = (kept + gone)[-DELETED_MOST:]
                m.HeartbeatState.objects.filter(id=state.id).update(own=own,
                                                                    updated_at=time.time())
    if not gone:
        if answered:
            return (" ".join(f"{_name_of(a)} was already answered ({a.state})." for a in answered[:5])
                    + " An answered approval is kept as the record of it.")
        raise ValueError("None of those approvals is there any more.")
    # Named by their decisions' numbers, which were read before the rows went.
    names = [f"Decision {n}" if n else "one with no decision number"
             for n in (numbers.get(i) for i in gone)]
    said = ((f"Deleted {names[0]}. Nothing it describes will run, and the heartbeat "
             "is not told it was answered.") if len(names) == 1 else
            (f"Deleted {len(names)}: {', '.join(names[:-1])} and {names[-1]}. Nothing "
             "they describe will run, and the heartbeat is not told they were answered."))
    if answered:
        said += " Left alone, already answered: " + ", ".join(_name_of(a) for a in answered) + "."
    return said


def was_deleted(who, ident: int) -> bool:
    row = state_of(who)
    return bool(row and ident in (row.own or {}).get("deleted_asks", []))


def own_thread(who, thread_id: str) -> bool:
    row = state_of(who)
    return bool(row and thread_id and thread_id in (row.own or {}).get("threads", []))
