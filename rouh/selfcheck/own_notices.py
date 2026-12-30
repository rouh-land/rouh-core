"""Rouh's own checks of what the person is told and shown as waiting: notifications, the counts on
Now and on the bell, and the Beats page.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import time

from . import expect


def undo_points_are_quiet() -> None:
    import asyncio

    from rouh import codechanges, notices

    told: list[dict] = []

    async def notify(**kw):
        told.append(kw)

    def tell(got: dict) -> list[dict]:
        told.clear()
        asyncio.run(codechanges.Watch()._tell(got))
        return list(told)

    real = notices.notify
    notices.notify = notify
    try:
        live = tell({"ok": True, "commit": "a" * 40, "point": {"n": 41, "why": "a run's change"}})
        expect(not live, f"a change that went live was still told: {live}")
        again = tell({"ok": True, "commit": "b" * 40, "point": {"n": 41}, "said": "It is already in the code that runs."})
        expect(not again, f"a change already running was told: {again}")
        refused = tell({"ok": False, "commit": "c" * 40, "refused": "the checks failed: rouh.selfcheck own"})
        # Plain words first, saying it was not put in; the core's own words under them, for whoever helps
        # (item 15 of task 197-09).
        expect(len(refused) == 1 and refused[0]["title"] == "A change of Rouh's code did not go live"
               and "nothing changed" in refused[0]["body"] and "checks failed" in refused[0]["details"],
               f"a refused change was not told: {refused}")
        broke = tell({"ok": False, "commit": "d" * 40, "error": "the protected core did not answer"})
        expect(len(broke) == 1 and "did not answer" in broke[0]["body"] and "nothing changed" in broke[0]["body"]
               and "did not answer" in broke[0]["details"], f"a change that broke was not told: {broke}")
        waits = tell({"ok": False, "commit": "e" * 40, "refused": "Waiting for a Rouh update to core 1.1"})
        expect(len(waits) == 1 and "waits for a Rouh update" in waits[0]["title"],
               f"a change waiting for an update was not told: {waits}")
    finally:
        notices.notify = real


def decisions_count_is_level() -> None:
    """4 November 2026: the count on the navigation's Now tab looked stuck at 55 or 56.

    A tab was told the count only when the desk itself moved it, and never again on connect,
    so a count told while a phone's socket was away, or a `tell` whose read failed, stayed on
    the screen for good. This writes more decisions than any page holds, moves the count behind
    the desk's back, and asks the desk's own sync step what it tells."""
    import asyncio
    import uuid
    from types import SimpleNamespace

    from rouh import decision_desk, decisions
    from rouh.models import Decision

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    told: list[dict] = []

    async def push(_who, message):
        told.append(message)

    desk = decision_desk.Desk(owner=lambda: who, push=push)
    now = time.time()

    def made(n: int, start: int = 0) -> None:
        Decision.objects.bulk_create([Decision(
            user_id=who.user_id, org_id=who.org_id, source="selfcheck", source_id=str(i),
            key=f"k{i}", title=f"Question {i}", question=f"Question {i}?", status=decisions.OPEN,
            created_at=now, updated_at=now) for i in range(start, start + n)])

    try:
        made(120)
        got = decisions.counts(who)
        expect(got["open"] == 120, f"120 decisions wait and the count says {got['open']}")
        asyncio.run(desk.tell(who))
        expect(told and told[-1]["open"] == 120, f"the tabs were told {told[-1:]}")
        told.clear()
        expect(not asyncio.run(desk.level(who)) and not told,
               f"a count nothing moved was told again: {told}")
        # Two more arrive, and one is answered, with nobody telling the desk.
        made(2, start=120)
        Decision.objects.filter(user_id=who.user_id, key="k0").update(status=decisions.APPLIED)
        expect(asyncio.run(desk.level(who)) and told and told[-1]["open"] == 121,
               f"a count that moved behind the desk's back was not told: {told}")
    finally:
        Decision.objects.filter(user_id=who.user_id).delete()


def notices_bell_counts_all() -> None:
    """4 November 2026: the bell looked stuck at 55 or 56. Its number was the unread among the
    60 newest notices sent to the page, so it could never pass that share, and stayed put as
    each new one pushed an old one out of the 60. This writes more than the list holds.

    Since 26 November 2026 the count is every unread one ever kept, older than the week too: it
    is the number the Notifications page says at its top (`notices.unread_count`), where an old
    one is read or cleared, and the two are one number."""
    import uuid
    from types import SimpleNamespace

    from rouh import notices
    from rouh.models import Decision, Notice

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    now = time.time()

    def made(n: int, state: str, at: float, **more) -> None:
        Notice.objects.bulk_create([Notice(
            user_id=who.user_id, org_id=who.org_id, kind="job", title=f"Notice {i}", state=state,
            created_at=at + i, **more) for i in range(n)])

    try:
        made(70, notices.LATER, now - 7200)     # to read, older
        made(8, notices.READ, now - 600)        # read, newest
        got = notices.listing(who)
        expect(len(got["items"]) == notices.LISTED, f"{len(got['items'])} listed")
        expect(got["unread"] == 70, f"70 wait to be read and the bell says {got['unread']}")
        # One asks a decision that was answered somewhere else: it is read, and not counted.
        d = Decision.objects.create(user_id=who.user_id, org_id=who.org_id, source="selfcheck",
                                    source_id="n", key="n", title="Q", question="Q?",
                                    status="applied", created_at=now, updated_at=now)
        made(1, notices.NEW, now - 30000, decision_id=d.id)
        expect(notices.listing(who)["unread"] == 70, "a settled decision's notice was counted")
        # A week and a day old is still to read: out of the list, never out of the bell, and the
        # same number as the Notifications page's.
        made(3, notices.LATER, now - (notices.KEEP_DAYS + 1) * 86400)
        expect(notices.listing(who)["unread"] == 73, "notices older than the week were not counted")
        expect(notices.browse(who)["totals"]["unread"] == 73, "the page and the bell disagree")
    finally:
        Notice.objects.filter(user_id=who.user_id).delete()
        Decision.objects.filter(user_id=who.user_id).delete()


def finished_work_is_quiet() -> None:
    """30 December 2026: most of 593 notifications in a week were finished jobs that needed nothing. Those are
    kept as read; whatever needs the person, failed, or is in doubt still waits for them."""
    import uuid
    from types import SimpleNamespace

    from rouh import notice_weight as w
    from rouh import notices
    from rouh.models import Decision, Notice

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    done = "**Needs you:** nothing.\n\n**Result:** The page is ready."
    for want, result, said, more in (
            (w.ACTIVITY, {"kind": "answer"}, done, ""),
            (w.ACTIVITY, {"kind": "change", "live": True}, done, ""),
            (w.BELL, {"kind": "answer"}, done, "- \u26a0\ufe0f One link was not tried."),
            (w.BELL, {"kind": "page"}, "**Needs you:** nothing now. Two things must be settled later.", ""),
            (w.LOUD, {"kind": "page"}, "**Needs you:**\n\n- Choose the date.", ""),
            (w.LOUD, {"kind": "answer"}, "**Needs you:** say yes or no.", ""),
            (w.LOUD, {"kind": "answer"}, "It is done. Which one do you want?", ""),
            (w.LOUD, {"kind": "answer", "short": True}, done, ""),
            (w.LOUD, {"kind": "change", "live": False}, done, ""),
            (w.LOUD, {"kind": "needs_you"}, done, ""), (w.LOUD, {"kind": "cut_short"}, done, "")):
        got = w.of_job("selfcheck", result, said, more)
        expect(got == want, f"{result} saying {said!r} is {got}, not {want}")

    def say(key, body, weight="", **more):
        return notices.post(who, title="Done", body=body, kind="job", key=key, weight=weight, phone_text="Done", **more)

    def state(row):
        got = Notice.objects.get(id=row["id"])
        return got.state, got.phone

    try:
        expect(state(say("job:a:answer:1", done, w.ACTIVITY)) == (notices.READ, ""), "finished work was told")
        expect(notices.unread_count(who) == 0, "finished work is counted on the bell")
        waits = say("job:a:answer:2", "**Needs you:** nothing now. More later.", w.BELL, link="/chat/c1")
        needs = say("job:a:answer:3", "**Needs you:** say yes or no.", link="/chat/c1")
        expect(state(needs) == (notices.NEW, notices.DUE), "a job that needs the person was kept quiet")
        expect(w.settle_job(who, "a", needs["id"], True) == 1 and state(waits)[0] == notices.READ,
               "a job's earlier notification still waits beside its newer one")
        last = say("job:a:answer:4", done, w.ACTIVITY)
        w.settle_job(who, "a", last["id"], True)
        expect(state(needs)[0] == notices.NEW, "a question was settled by a later report")
        d = Decision.objects.create(user_id=who.user_id, org_id=who.org_id, source="selfcheck", source_id="w",
                                    key="w", title="Q", question="Q?", status="open", created_at=time.time(),
                                    updated_at=time.time())
        asks = say("job:b:answer:1", "Which?", w.ACTIVITY, link="/chat/c1", decision_id=d.id)
        w.chat_seen(who, "c1")
        expect(state(needs)[0] == notices.READ, "the chat was opened and its job still waits")
        expect(state(asks) == (notices.NEW, notices.DUE), "a decision was kept quiet or read by opening its chat")
    finally:
        Notice.objects.filter(user_id=who.user_id).delete()
        Decision.objects.filter(user_id=who.user_id).delete()


def beats_page_reads_approvals_and_cap() -> None:
    """4 November 2026: the Beats page answered "Something went wrong on the server".

    From 29 October `beatlog._row` took each approval's decision number as `decided` and then
    reused the name for whether the beat reached a decision, so any beat that asked for a yes
    raised AttributeError and the whole listing failed. The same day the spend went to $6.70
    against a $6.00 cap, because a beat was started with a few cents of it left. This builds
    both shapes and asks the page's own functions."""
    import uuid
    from decimal import Decimal
    from types import SimpleNamespace

    from rouh import beatlog, heartbeat
    from rouh.models import HeartbeatApproval, HeartbeatBeat, HeartbeatState, LLMRequest

    who = SimpleNamespace(user_id=f"selfcheck-{uuid.uuid4().hex[:8]}", org_id="")
    now = time.time()
    try:
        row = heartbeat.ensure(who)
        HeartbeatState.objects.filter(id=row.id).update(daily_cap=Decimal("6.00"),
                                                        chat_id=f"{who.user_id}-chat")
        row.refresh_from_db()
        beat = HeartbeatBeat.objects.create(
            user_id=who.user_id, org_id=who.org_id, trigger="timer", status="done",
            outcome="nothing", cost=Decimal("0.80"), started_at=now - 120, finished_at=now - 60)
        HeartbeatApproval.objects.create(
            user_id=who.user_id, org_id=who.org_id, beat_id=beat.id, what="Send a mail",
            tool="send_mail", asked_at=now - 90)
        got = beatlog.listing(who)
        expect([b["id"] for b in got["beats"]] == [beat.id], f"the listing has {got['beats']}")
        expect(len(got["beats"][0]["approvals"]) == 1, "the beat's approval is not listed")
        expect(got["cap_paused"] == "", f"nothing is spent and it says {got['cap_paused']!r}")

        # $5.90 spent: a beat that may cost $0.80 is not started. Spent now, not some seconds ago: just
        # after midnight that was the day before's, and every change checked then was refused.
        LLMRequest.objects.create(user_id=who.user_id, org_id=who.org_id,
                                  session_id=row.chat_id, started_at=time.time(),
                                  purpose="heartbeat_decide", cost_usd=Decimal("5.90"))
        expect(heartbeat.beat_reserve(row) == Decimal("0.80"),
               f"the reserve is {heartbeat.beat_reserve(row)}, not the dearest beat's $0.80")
        said = beatlog.listing(who)["cap_paused"]
        expect(said.startswith("Paused for today: $0.10 of the $6.00 daily cap is left"),
               f"with $0.10 left it says {said!r}")
        # $6.70 spent: the cap is reached, and the page says so and when it beats again.
        LLMRequest.objects.create(user_id=who.user_id, org_id=who.org_id,
                                  session_id=row.chat_id, started_at=now - 20,
                                  purpose="heartbeat_decide", cost_usd=Decimal("0.80"))
        said = beatlog.listing(who)["cap_paused"]
        expect(said == "Paused for today: daily cap of $6.00 reached ($6.70 spent, $0.70 over, "
                       "by the beat that was running when it was reached); beats again "
                       "tomorrow at 08:00.", f"past the cap it says {said!r}")
        expect(heartbeat.view(who)["state"]["capped"] == said, "the Heartbeat page says otherwise")
    finally:
        LLMRequest.objects.filter(user_id=who.user_id).delete()
        HeartbeatApproval.objects.filter(user_id=who.user_id).delete()
        HeartbeatBeat.objects.filter(user_id=who.user_id).delete()
        HeartbeatState.objects.filter(user_id=who.user_id).delete()
