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
        for want, body in ((w.DONE_HEAD, done), (w.DONE_HEAD, maybe), (w.ASKS_HEAD, needs)):
            expect(w.title_of("\u2705 Done: X", page, body) == f"{want} X", f"{body!r} is not headed {want}")
        for want, body in (("The page is ready.", done), ("Ready.\n\n**Optional:** Look at it on your phone.", maybe),
                           ("say yes or no.", needs)):
            expect(w.words_of(page, body) == want, f"{body!r} is told as {w.words_of(page, body)!r}")
        wrong = plain_report.faults(done, needs, "", [])
        expect(any("Optional" in f for f in wrong), "a rewritten report may drop what the person could do")
        expect(any("leave Needs you out" in f for f in plain_report.faults(needs, done, "", [])),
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


def a_notice_is_told_in_one_place() -> None:
    """31 December 2026: "I don't see much less notifications". What dropped in on the screen went to the phone 45
    seconds later as well, what Rouh did for itself was still pushed, and a request nobody could answer any more
    stayed up. On the screen of somebody who is there, or else on the phone, and gone when it is over."""
    import uuid
    from types import SimpleNamespace

    from rouh import notice_weight as w, notices
    from rouh.models import Notice, Run

    tag = uuid.uuid4().hex[:8]
    who = SimpleNamespace(user_id=f"selfcheck-{tag}", org_id="")
    now = time.time()

    def say(key, kind="reminder", **more):
        return notices.post(who, title="One", body="Words.", kind=kind, key=key, phone_text="One", **more)["id"]

    def state(n):
        got = Notice.objects.get(id=n)
        return got.state, got.phone

    def mine(at):
        return [r.id for r in notices.due(at) if r.user_id == who.user_id]

    waits = notices.hooks.browser_waits
    try:
        gone, there, left = say("gone"), say("there"), say("left")
        expect(notices.act(who, [there, left], "seen") == 2 and notices.act(who, [there], "stayed") == 1, "not kept")
        expect(state(there) == (notices.NEW, notices.SKIPPED), "somebody was there for it and the phone still says it")
        expect(notices.act(who, [gone], "stayed") == 0, "one nobody saw was kept off the phone")
        expect(mine(now + notices.GLANCE + 1) == [gone], "what no screen showed is not the only one the phone is told")
        expect(left in mine(time.time() + notices.AWAY + 1), "seen by a person who then left, and never on the phone")
        notices.claim(gone)
        notices.phoned(gone, notices.SENT)
        expect(state(gone) == (notices.LATER, notices.SENT), "what the phone said still drops in on the screen")
        expect(state(say("own", "rouh", quiet=True)) == (notices.READ, ""), "Rouh's own, with nothing to do, was pushed")

        for ident, status, ended in (("over", "done", now - 60), ("held", "waiting", None), ("old", "failed", now - 3 * 86400),
                                     ("fresh", "failed", now - 3600)):
            Run.objects.create(id=f"{tag}-{ident}", title="One", state=status, started_at=now - 4 * 86400, ended_at=ended)
        step, still = say(f"handoff:{tag}-over:1", "handoff"), say(f"handoff:{tag}-held:1", "handoff")
        old, fresh = say(f"job:{tag}-old:stuck:1", "job"), say(f"job:{tag}-fresh:stuck:1", "job")
        page = say("browser-1", "browser")
        Notice.objects.filter(user_id=who.user_id).update(created_at=now - 1000)
        Notice.objects.filter(id=old).update(created_at=now - 3 * 86400)
        notices.hooks.browser_waits = lambda _who: True
        w.settle_over()
        expect(state(page)[0] == notices.NEW, "a step the browser waits for was cleared")
        expect([state(n)[0] for n in (step, still, old, fresh)] == [notices.READ, notices.NEW, notices.READ, notices.NEW],
               f"what is over and what is not: {[state(n)[0] for n in (step, still, old, fresh)]}")
        notices.hooks.browser_waits = lambda _who: False
        w.settle_over()
        expect(state(page)[0] == notices.READ, "the browser waits for nothing and its request is still up")
    finally:
        notices.hooks.browser_waits = waits
        Notice.objects.filter(user_id=who.user_id).delete()
        Run.objects.filter(id__startswith=f"{tag}-").delete()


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


def a_report_is_given_once() -> None:
    """31 December 2026: a job was handed a message that had waited for the end of its turn, put one line of its
    notes right, and its whole report was in the chat twice, a minute apart. Given once now: what is new after it
    is said alone, what is not new is not said, and one asked for in between is told whole."""
    import asyncio
    import uuid
    from types import SimpleNamespace

    from rouh import assistant_job, notice_weight as w, notices, report_again, run_report, runs
    from rouh.models import Notice, RunWords
    from rouh.models.memory import AppState

    tag = uuid.uuid4().hex[:8]
    who = SimpleNamespace(user_id=f"selfcheck-{tag}", org_id="")

    def words(result, how):
        return f"**Needs you:** nothing.\n\n**Result:** {result}\n\n**How:**\n\n- {how}"

    first = words("Nothing passed, so launch as planned.", "The goal could not be set.")
    fixed = words("Nothing passed. Launch as planned.", "The goal was set after all.")
    chat, asked, answer = [], [], [("NOTE", "I said the goal could not be set. It was.")]

    async def quiet(*_a, **_k):
        return None

    async def compared(had, new, title, **_k):
        asked.append((had.text, new))
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]

    memory = SimpleNamespace(add_notice=lambda _c, text, _o: chat.append(text) or len(chat))
    job = assistant_job.Lander(None, memory, quiet, quiet, "")
    was = (notices._owner, runs.report_chat, run_report.destinations, report_again._ask, notices.tell)

    async def owner():
        return who

    def report(run, sha, text):
        asyncio.run(job._said_once(run, "One thing", text, {"kind": "files", "sha": sha}))

    def rows(run):
        return list(Notice.objects.filter(user_id=who.user_id, key__startswith=f"job:{run}:").order_by("id"))

    from rouh import chief_drafter

    drafted = chief_drafter.Desk.reported
    try:
        notices._owner, runs.report_chat, report_again._ask, notices.tell = owner, lambda _r: "chat-x", compared, quiet
        run_report.destinations = lambda *_a, **_k: []
        chief_drafter.Desk.reported = quiet
        run = tag
        RunWords.objects.create(user_id=who.user_id, org_id="", run_id=run, words="Find one thing", at=time.time() - 60,
                                from_run="")
        report(run, "a" * 40, first)
        expect(len(chat) == 1 and "The goal could not be set." in chat[0], "the first report was not told whole")
        report(run, "b" * 40, first)
        expect(len(chat) == 1 and not asked, "the same report was said again because its commit was new")
        report(run, "c" * 40, fixed)
        expect(len(chat) == 2 and "It was." in chat[1] and "Result" not in chat[1] and w.UPDATE_HEAD in chat[1],
               f"a report with one line put right was said as {chat[-1]!r}")
        got = rows(run)
        expect([r.state for r in got] == [notices.NEW, notices.READ],
               f"one report and a small correction called the person {[r.state for r in got]}")
        answer[0] = ("NOTHING", "")
        report(run, "d" * 40, words("Launch as planned, nothing passed.", "The goal was set."))
        expect(len(chat) == 2, "a report with nothing new in it was said again")
        answer[0] = RuntimeError("no model")
        report(run, "e" * 40, words("Launch as planned: nothing passed.", "The goal was set, yes."))
        expect(len(chat) == 3 and report_again.NOT_COMPARED in chat[2], "with no model a later report was lost or whole")
        answer[0] = ("TELL", "The picture you sent is on the page.")
        report(run, "f" * 40, words("Nothing passed.", "The picture is on the page."))
        expect(rows(run)[-1].state == notices.NEW and rows(run)[0].state == notices.NEW,
               "something new that was asked for was not told, or took the first report away unread")
        n = len(asked)
        report(run, "1" * 40, "**Needs you:** log in to the shop.\n\n**Result:** Nothing passed.")
        expect(len(asked) == n + 1 and rows(run)[-1].title.startswith(w.ASKS_HEAD), "what now needs them is not headed so")
        RunWords.objects.create(user_id=who.user_id, org_id="", run_id=run, words="Which is cheaper?", at=time.time(),
                                from_run="")
        report(run, "2" * 40, words("The blue one is cheaper.", "I compared both."))
        expect("**How:**" in chat[-1] and rows(run)[-1].state == notices.NEW, "an answer to a question was cut short")
    finally:
        (notices._owner, runs.report_chat, run_report.destinations, report_again._ask, notices.tell) = was
        chief_drafter.Desk.reported = drafted
        Notice.objects.filter(user_id=who.user_id).delete()
        RunWords.objects.filter(user_id=who.user_id).delete()
        AppState.objects.filter(key__startswith=f"phone_told:{tag}:").delete()


def early_message_goes_with_the_brief() -> None:
    """A message sent to a run before it began waited until its work was over (31 December 2026)."""
    from types import SimpleNamespace

    from one.run_hooks import RunHooks

    said = []
    runs = SimpleNamespace(takeovers={}, pending={"a": ["Blue, not red."], "b": ["Blue."]},
                           list=SimpleNamespace(append=lambda kind, **k: said.append((kind, k["body"]["via"]))))
    got = RunHooks._with_its_brief(runs, {"id": "a", "engine": "claude"})
    expect("Blue, not red." in got["hookSpecificOutput"]["additionalContext"] and "a" not in runs.pending
           and said == [("message.sent", "with its brief")], f"a message sent before a run began is not in its brief: {got}")
    expect(RunHooks._with_its_brief(runs, {"id": "b", "engine": "codex"}) == {} and "b" in runs.pending,
           "a message for Codex was handed over in a way it may not read, and lost")
