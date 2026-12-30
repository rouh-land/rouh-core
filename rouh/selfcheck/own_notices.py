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
    """30 December 2026: most of 593 notifications in a week were finished jobs that needed nothing. What the
    person asked for is told once when it is ready ("how would I know something is ready if I am waiting for
    it?"); what Rouh started by itself is told only when it clearly needs them; nothing is left on the bell
    alone ("I never really go there")."""
    import uuid
    from types import SimpleNamespace

    from rouh import notice_weight as w
    from rouh import apps_hosting, notices, plain_report
    from rouh.models import Decision, HostedApp, Notice, RunWords

    tag = uuid.uuid4().hex[:8]
    who = SimpleNamespace(user_id=f"selfcheck-{tag}", org_id="")
    his, rouhs, carried = f"{tag}-his", f"{tag}-rouhs", f"{tag}-carried"
    done = "**Needs you:** nothing.\n\n**Result:** The page is ready."
    maybe = "**Needs you:** nothing to finish this. Optional: look at it on your phone.\n\n**Result:** Ready."
    needs = "**Needs you:** say yes or no."
    page, live = {"kind": "page"}, {"kind": "change", "live": True}

    def said(run, at, from_run=""):
        RunWords.objects.create(user_id=who.user_id, org_id="", run_id=run, words="Make the page", at=at,
                                from_run=from_run)

    def say(key, body, weight="", title="Done", **more):
        return notices.post(who, title=title, body=body, kind="job", key=key, weight=weight, phone_text="Done",
                            **more)

    def state(row):
        got = Notice.objects.get(id=row["id"])
        return got.state, got.phone

    try:
        said(his, time.time() - 60)
        said(carried, time.time() - 60, from_run=his)
        for want, run, result, body in (
                (w.LOUD, his, page, done), (w.LOUD, his, live, maybe), (w.LOUD, his, page, needs),
                (w.LOUD, his, {"kind": "failed"}, ""), (w.ACTIVITY, his, {"kind": "saving_again"}, ""),
                (w.ACTIVITY, rouhs, page, done), (w.ACTIVITY, rouhs, live, maybe),
                (w.ACTIVITY, rouhs, page, "It is done, as far as it goes."), (w.LOUD, rouhs, page, needs),
                (w.LOUD, rouhs, page, "**Needs you:**\n\n- Choose the date."), (w.ACTIVITY, carried, page, done),
                (w.LOUD, rouhs, {"kind": "answer", "short": True}, done), (w.LOUD, rouhs, {"kind": "needs_you"}, done),
                (w.LOUD, rouhs, {"kind": "change", "live": False}, done), (w.LOUD, rouhs, {"kind": "cut_short"}, done)):
            got = w.of_job(run, result, body)
            expect(got == want, f"{result} of {run} saying {body!r} is {got}, not {want}")
        for want, body in ((w.DONE_HEAD, done), (w.OPTIONAL_HEAD, maybe), (w.ASKS_HEAD, needs)):
            expect(w.title_of("\u2705 Done: X", page, body) == f"{want} X", f"{body!r} is not headed {want}")
        for want, body in (("The page is ready.", done), ("Ready.\n\n**Optional**: look at it on your phone.", maybe),
                           (needs, needs)):
            expect(w.words_of(page, body) == want, f"{body!r} is told as {w.words_of(page, body)!r}")
        wrong = plain_report.faults(done, needs, "", [])
        expect(any("Optional" in f for f in wrong), "a rewritten report may drop what the person could do")
        expect(any("must start with nothing" in f for f in plain_report.faults(needs, done, "", [])),
               "a rewritten report may ask for something the job did not")

        # Told once: the second report with nothing asked since is kept, and never takes the first away.
        # A last sentence that says there is nothing to do does not put it under the bell.
        first = say(f"job:{his}:page:1", done + " Nothing for you to do.", w.LOUD, title="\u2705 Done: X")
        expect(state(first) == (notices.NEW, notices.DUE), "work the person asked for was not told")
        expect(w.of_job(his, page, done) == w.ACTIVITY, "a job told twice that it is done")
        again = say(f"job:{his}:page:2", done, w.ACTIVITY, title="\u2705 Done: X")
        w.settle_job(who, his, again["id"], True, True)
        expect(state(again) == (notices.READ, "") and state(first)[0] == notices.NEW,
               "a silent second report took away the first, unseen")
        said(his, time.time() + 1)
        expect(w.of_job(his, page, done) == w.LOUD, "asked again, and not told")
        w.settle_job(who, his, say(f"job:{his}:page:3", done, w.LOUD)["id"], True)
        expect(state(first)[0] == notices.READ, "a job's earlier notification still waits beside its newer one")

        asked = say("job:a:answer:3", "say yes or no.", title="\U0001f449 Needs you: X", link="/chat/c1")
        w.settle_job(who, "a", say("job:a:answer:4", done, w.LOUD)["id"], True)
        expect(state(asked)[0] == notices.NEW, "a question was settled by a later report")
        # An app that opens again takes its own alert away (it did not on 30 December 2026: a name missing).
        app = HostedApp.objects.create(user_id=who.user_id, org_id="", slug=f"a{tag}", name="Recipes", state="down",
                                       url="https://recipes.example/", down_since=time.time())
        apps_hosting._say_changed([app], [])
        down = Notice.objects.get(user_id=who.user_id, kind="apps")
        expect(down.state == notices.NEW and "Recipes" in down.title and "recipes.example" in down.body,
               "an app that is down is not said, or not which app")
        HostedApp.objects.filter(id=app.id).update(state="answering")
        apps_hosting._say_changed([], [(app, app.down_since)])
        expect(set(Notice.objects.filter(user_id=who.user_id, kind="apps").values_list("state", flat=True))
               == {notices.READ}, "an app opens again and its alert still waits")
        d = Decision.objects.create(user_id=who.user_id, org_id=who.org_id, source="selfcheck", source_id="w",
                                    key="w", title="Q", question="Q?", status="open", created_at=time.time(),
                                    updated_at=time.time())
        asks = say("job:b:answer:1", "Which?", w.ACTIVITY, link="/chat/c1", decision_id=d.id)
        w.chat_seen(who, "c1")
        expect(state(asked)[0] == notices.READ, "the chat was opened and its job still waits")
        expect(state(asks) == (notices.NEW, notices.DUE), "a decision was kept quiet or read by opening its chat")
    finally:
        Notice.objects.filter(user_id=who.user_id).delete()
        RunWords.objects.filter(user_id=who.user_id).delete()
        HostedApp.objects.filter(user_id=who.user_id).delete()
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
