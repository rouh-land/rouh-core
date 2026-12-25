"""**approval** and **gate**: a tool call that runs only on the person's yes.

The heartbeat's, the quests' and the jobs' queue (`rouh/heartbeat.py`, `rouh/job_gateway.py`),
and a call held at its permission gate (`rouh/permissions.py`, `rouh/gates.py`). Both say the
risk of the call the same way, read from its tool (`risk_of_tool`).
"""
from __future__ import annotations

import re
import time

from .. import decisions, owner
from ..decisions import Applied, Ask, Settled
from .base import Source, _Who, _args_text, _delegate_said, _epoch, _owner, hooks, log

_SENDING = ("send", "mail", "forward", "reply", "telegram", "message", "invite", "email")
#: Named for mail, and sending none: marking, labelling or binning, and what new mail did.
#: Both were labelled "sending" until 2 November 2026.
_NOT_SENDING = frozenset({"modify_mail", "mail_alerts", "draft_mail"})
_PUBLISHING = ("publish", "post", "share", "tweet", "linkedin", "comment")
_MONEY = ("stripe", "pay", "card", "buy", "purchase", "refund", "charge", "order", "shipping")
#: Calendar changes that tell the guests, which is sending.
_TELLS_GUESTS = ("guests", "add_guests", "attendees", "notify", "send_updates")
_FOR_GOOD_ACTION = re.compile(r"(^|_)(delete|purge|erase|destroy|wipe|empty_trash|expunge)(_|$)")


def risk_of_tool(tool: str, args: dict | None = None) -> str:
    """How risky running a queued tool is, worked out from what the call does.

    Until 2 November 2026 anything not plainly money, publishing or sending was "irreversible",
    so a DNS record and a certificate request for the rouh.land move ‹Owner› had asked for were
    each labelled "Cannot be undone", and that label alone carried them through the gate to
    ‹him› (Decisions 385 and 386). ‹His› words that day: "I want ot undrstand what caused it and
    to change so tomorrow I don't get a decision but whatever the new thing gets done". So an
    unknown call is not "irreversible" any more: a DNS record, a setting, a certificate that can
    be withdrawn, a file in a repository or a deploy with an undo point can all be undone, and
    "irreversible" is kept for what deletes for good (`protected`'s own list of it). Nothing to
    run is a decision only."""
    from .. import his_word, protected

    name = str(tool or "").lower()
    args = args if isinstance(args, dict) else {}
    action = str(args.get("action") or "").lower()
    if not name:
        return "reversible"
    said = f"{name} {action}"
    if any(w in said for w in _MONEY):
        return "money"
    if any(w in said for w in _PUBLISHING):
        return "publishing"
    if name not in _NOT_SENDING and any(w in said for w in _SENDING):
        return "sending"
    if "calendar_event" in name and any(args.get(k) for k in _TELLS_GUESTS):
        return "sending"
    if name in protected.REFUSED or protected._deletes(name) or \
            any(args.get(k) for k in protected._FOR_GOOD) or _FOR_GOOD_ACTION.search(action):
        return "irreversible"
    # What cannot be worked out at all and could do a great deal - a tool nobody has said what it
    # does, a command on the server - is not taken as undoable: it fails closed.
    if name in his_word.OPEN_ENDED or his_word.unknown(name, args):
        return "irreversible"
    return "reversible"


def job_gateway_withdrawn() -> str:
    from .. import job_gateway

    return job_gateway.WITHDRAWN


class ApprovalSource(Source):
    kind = "approval"
    label = "Approval"
    tag = "Approval"
    own_page = True

    def gate(self, who, ask):
        """Petar, 2 November 2026: "tomorrow I don't get a decision but whatever the new thing
        gets done". A job's call that ‹his› own words for the job already asked for never gets
        here: it ran (`his_word`, `job_gateway._on_his_word`). What a job did queue is judged
        like any other question: what spends, sends, publishes or truly cannot be undone is
        ‹his› by what it is; the rest goes to the judge, told why Rouh did not find ‹his› words
        covered it (`background`). A beat's queue is as it was."""
        from .. import decision_gate as gate

        calls = [p for p in ask.prepared or [] if isinstance(p, dict) and p.get("approval")]
        if ask.batch.startswith("job:") and not calls:
            # What a job asked with request_from_rouh, which only ‹he› can give: Rouh's gateway
            # asks it once whoever asks again (`job_gateway.request`).
            return gate.let_through("A job needs something only ‹he› can give, and Rouh's own "
                                    "tools could not give it.")
        if ask.batch.startswith("job:"):
            if ask.risk in gate.GATED:
                return gate.let_through("A job's call that ‹his› own words for it did not cover, "
                                        "and that spends, sends, publishes or cannot be undone.")
            return None
        if ask.risk in gate.GATED:
            return gate.let_through("The beat queued something it may never do by itself, and "
                                    "it waits for ‹his› yes.")
        return gate.keep_back("Nothing it would run spends, sends, publishes or cannot be "
                              "undone, so the beat goes on without ‹him›.")

    def background(self, who, ask) -> str:
        """For a job's calls: what the job is, the owner's own words behind it, and why Rouh's
        check of those words did not find they already ask for each call."""
        from ..models import JobRequest

        ids = [int(p["approval"]) for p in ask.prepared or []
               if isinstance(p, dict) and str(p.get("approval") or "").isdigit()]
        if not ids:
            return ""
        # bounded: the calls of the one decision asked about, by their ids
        rows = list(JobRequest.objects.filter(user_id=str(who.user_id),
                                              org_id=str(who.org_id or ""),
                                              approval_id__in=ids).order_by("id"))
        if not rows:
            return ""
        lines = [f"A background job, {rows[0].job_title or rows[0].job_id}, asked for these "
                 "calls through Rouh's gateway."]
        words = next((r.words for r in rows if r.words), "")
        lines.append("‹Owner›'s own words for the job:\n" + (words[:3000] if words else
                                                               "(none: nothing ‹he› said is behind it)"))
        for r in rows:
            lines.append(f"- {r.tool}: Rouh's check of ‹his› words said: "
                         f"{r.judged or '(not checked)'}")
        return "\n".join(lines)

    def on_cleared(self, who, ask, verdict) -> None:
        """A job's calls the gate kept from ‹him›: let go of at the source, so they do not wait
        in the queue for an answer nobody is asked for, and the job told by request_status."""
        from ..models import HeartbeatApproval, JobRequest

        ids = [int(p["approval"]) for p in ask.prepared or []
               if isinstance(p, dict) and str(p.get("approval") or "").isdigit()]
        if not ids or not ask.batch.startswith("job:"):
            return
        said = owner.say(f"Not put to ‹owner›, and nothing ran: {verdict.reason}", who)
        now = time.time()
        HeartbeatApproval.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""),
                                         id__in=ids, state="waiting").update(
            state="no", answered_on="gate", answered_at=now, result=said[:4000])
        JobRequest.objects.filter(approval_id__in=ids, outcome="pending").update(
            outcome="cleared", answer=said[:4000], settled_at=now)

    can_dismiss = True
    notifies = True

    def collect(self, who) -> list[Ask] | None:
        from .. import heartbeat, job_gateway, quests

        # A finished job's questions are nobody's to answer: withdrawn a day after it ended.
        try:
            job_gateway.expire_stale(who)
        except Exception:  # noqa: BLE001 - asked as before
            log.exception("stale job approvals could not be withdrawn")
        rows = heartbeat.waiting(who)
        works = {w.id: w for w in quests.all_of(who)} if rows else {}
        # Off, no beat carries on from an answer by itself: said on each of its own questions.
        off = bool(rows) and heartbeat.is_off(who)
        hears = ("The heartbeat is off on this Rouh, so nothing carries on from your answer by itself "
                 "until it is turned on or you press Beat now; a no runs nothing." if off else
                 "The heartbeat hears your answer either way; a no runs nothing.")
        out = []
        # One decision per job: a job's calls waiting together are one question, named by its
        # first call, which lists them all (`_job_calls`). Its asks for what only ‹he› can give
        # (no tool) stay one each, shared by every job that asks the same.
        jobs_calls: dict[str, list] = {}
        roots: dict[str, str] = {}
        for a in rows:
            if job_gateway.is_jobs(a) and a.tool:
                # Grouped by the work they serve: the run at the top of the runs that started
                # the job, so a job and the jobs it started ask one question, across tools.
                job = str(a.duty)[len(job_gateway.DUTY):]
                if job not in roots:
                    roots[job] = job_gateway.root_of(job)
                jobs_calls.setdefault(roots[job], []).append(a)
        for calls in jobs_calls.values():
            out.append(self._job_calls(sorted(calls, key=lambda x: x.id)))
        for a in rows:
            if job_gateway.is_jobs(a) and a.tool:
                continue
            work = works.get(a.work_id) if a.work_id is not None else None
            job = str(a.duty or "")[len(job_gateway.DUTY):] if job_gateway.is_jobs(a) else ""
            if work is not None:
                context = (f"Quest {work.task_number} · {work.title}" if work.task_number
                           else work.title)
                link = quests.address(work)
                project = "Quests"
            elif job:
                # Queued by a background job through Rouh's gateway (`rouh/job_gateway.py`).
                # No page of its own answers it, so its line opens the decision's own page.
                context = f"Job {job}"
                link = ""
                project = "Metabolism"
            else:
                context = "Heartbeat" + (f" · {a.duty}" if a.duty else "")
                # The beat that asked, opened on the beats' page, else the heartbeat's Today.
                link = heartbeat.beat_address(a.beat_id) if a.beat_id else heartbeat.HOME
                project = "Heartbeat"
            risk = risk_of_tool(a.tool, a.args)
            runs = (f"Runs {a.tool} once, with exactly what was queued, and nothing else."
                    if a.tool else "Nothing runs now: the heartbeat hears your yes and carries on.")
            note = " ".join(x for x in (a.what, f"To: {a.to_whom}." if a.to_whom else "",
                                        f"Cost: {a.cost}." if a.cost else "") if x)
            prepared = []
            if a.tool:
                prepared.append({"label": f"What runs: {a.tool}",
                                 "text": _args_text(a.args)})
            what = " ".join(str(a.what or "").split()).rstrip(".") or "Something the heartbeat queued"
            whose = (f"quest {work.task_number}" if work is not None and work.task_number else
                     "a quest" if work is not None else f"job {job}" if job else "the heartbeat")
            if job and not a.tool:
                runs = "Nothing runs: your answer goes to the jobs that asked."
            out.append(Ask(
                source_id=str(a.id), key=decisions.key_of(a.id),
                title=what if job else f"{what}, for {whose}", question=a.what,
                why=" ".join(x for x in (a.why, f"To: {a.to_whom}." if a.to_whom else "",
                                         f"Cost: {a.cost}." if a.cost else "") if x),
                then=("The job that asked is told your answer either way; a no runs nothing."
                      if job else hears),
                link=link, context=context, project=project,
                batch=(f"quest:{a.work_id}" if a.work_id is not None else f"job:{job}" if job
                       else "heartbeat"),
                options=([{"id": "yes", "label": "Give it", "detail": "Write it in your own "
                           "words; they go to the jobs that asked.", "go": True},
                          {"id": "no", "label": "No", "detail": "The jobs finish without it."}]
                         if job and not a.tool else
                         [{"id": "yes", "label": "Yes, do it", "detail": runs, "go": True},
                          {"id": "no", "label": "No", "detail": "Nothing runs."}]),
                # A job's reason is the job's words, which may carry what it read: never said as
                # Rouh's recommendation.
                recommended="" if job else "yes", recommended_why="" if job else a.why[:300],
                allow_other=True, answer_type="approval",
                urgency="now" if a.blocking else "today",
                risk=risk, risk_note=note[:600], prepared=prepared, asked_at=a.asked_at,
                history=[{"at": a.asked_at, "kind": "raised",
                          "detail": (f"Queued by heartbeat beat #{a.beat_id}" if a.beat_id
                                     else f"Asked by job {job} through Rouh's gateway" if job
                                     else "Queued") + (f" for {context}" if context and not job
                                                       else "") + "."}],
                # A job's ask the gateway read as hands-on is an action; one it read as a
                # question is a decision; one asked before it read either is read once
                # (`rouh/actions.py`).
                kind=("" if a.tool or not job else
                      "action" if (a.args or {}).get("hands_on") is True else
                      "decision" if (a.args or {}).get("hands_on") is False else ""),
                action=({"after": "The job that asked is told your answer, in your words, and "
                                  "carries on from it.",
                         "wait": (f"Job {job} is held until you do it." if a.blocking else
                                  f"Job {job} goes on without it meanwhile.")}
                        if job and not a.tool and (a.args or {}).get("hands_on") is not False
                        else {}),
                yes_does=" ".join(x for x in (
                    f"Runs {a.tool} once, exactly as queued." if a.tool else
                    "Nothing runs: your answer goes to the jobs that asked." if job else
                    "Nothing runs: the heartbeat hears your yes and carries on.",
                    f"To {str(a.to_whom).rstrip('.')}." if a.to_whom else "",
                    f"Costs {str(a.cost).rstrip('.')}." if a.cost else "") if x),
                wait_cost=(f"{whose[0].upper() + whose[1:]} is held until you answer."
                           if a.blocking else "Nothing waits on it."),
                blocks=bool(a.blocking)))
        return out

    def _job_calls(self, calls: list) -> Ask:
        """One job's calls that wait on ‹his› yes, as one decision (Petar, 2 November 2026):
        each listed with what runs, the riskiest of them its risk, and a yes runs each of them
        once, exactly as queued (`apply`)."""
        from .. import job_gateway

        from ..models import Run

        head = calls[0]
        job = str(head.duty or "")[len(job_gateway.DUTY):]
        root = job_gateway.root_of(job)
        work = (Run.objects.filter(id=root).values_list("title", flat=True).first() or "").strip()
        risks = [risk_of_tool(a.tool, a.args) for a in calls]
        order = ["money", "irreversible", "publishing", "sending"]
        risk = next((r for r in order if r in risks), "reversible")
        whats = [" ".join(str(a.what or "").split()).rstrip(".") or f"Run {a.tool}" for a in calls]
        own = [w.split(", for job ")[0] for w in whats]
        if len(calls) == 1:
            title = whats[0]
        else:
            # Labelled by its own calls and nothing else (191-02 package 1.7): the work's title
            # and another call's recipients never name it.
            title = f"{len(calls)} calls: " + "; ".join(own)
        # The reason is the issue they serve, then each call's own, said as the job's.
        reason = " ".join(str(head.why or "").split()) if len(calls) == 1 else (
            (f"All for one piece of work, {work}. " if work else "All for one piece of work. ")
            + " ".join(f"{i}. {a.tool}: {' '.join(str(a.why or '').split()) or 'no reason given.'}"
                       for i, a in enumerate(calls, 1)))
        to_whom = ", ".join(dict.fromkeys(a.to_whom for a in calls if a.to_whom))
        prepared = [{"label": f"What runs: {a.tool}", "text": _args_text(a.args),
                     "approval": a.id} for a in calls]
        note = " ".join(x for x in ("; ".join(whats) + ".", f"To: {to_whom}." if to_whom else "")
                        if x)
        each = "each of these once, exactly as queued" if len(calls) > 1 else \
            f"{head.tool} once, with exactly what was queued"
        return Ask(
            # A call joining is a new question, judged afresh: a verdict on the calls before it
            # is never stretched over it.
            source_id=str(head.id), key=decisions.key_of("job-calls", *[a.id for a in calls]),
            title=title[:300], question=title[:1200],
            why=" ".join(x for x in (reason, f"To: {to_whom}." if to_whom else "") if x),
            then="The jobs that asked are told your answer either way; a no runs nothing.",
            link="", context=f"Job {root}", project="Metabolism", batch=f"job:{root}",
            options=[{"id": "yes", "label": "Yes, do it" if len(calls) == 1 else "Yes, do all",
                      "each": "Yes", "detail": f"Runs {each}, and nothing else.", "go": True},
                     {"id": "no", "label": "No" if len(calls) == 1 else "No to all", "each": "No",
                      "detail": "Nothing runs."}],
            # Each call its own yes or no (191-02 package 1.7), answered one by one or all at once.
            items=[{"id": str(a.id), "label": own[i][:300],
                    "detail": f"{a.tool}: {_args_text(a.args)}"[:1200],
                    "why": " ".join(str(a.why or "").split())[:1200],
                    **({"text": f"To: {a.to_whom}"} if a.to_whom else {})}
                   for i, a in enumerate(calls)] if len(calls) > 1 else [],
            recommended="", recommended_why="", allow_other=True, answer_type="approval",
            urgency="now" if any(a.blocking for a in calls) else "today",
            risk=risk,
            risk_note=note[:600], prepared=prepared, asked_at=head.asked_at,
            history=[{"at": a.asked_at, "kind": "raised",
                      "detail": f"Asked by job {str(a.duty)[len(job_gateway.DUTY):]} through Rouh's gateway: {a.tool}."}
                     for a in calls],
            yes_does=f"Runs {each}." + (f" To {to_whom.rstrip('.')}." if to_whom else ""),
            wait_cost=f"Job {root} is held until you answer." if any(a.blocking for a in calls)
            else "Nothing waits on it.",
            blocks=any(a.blocking for a in calls))

    def settled(self, who, row) -> Settled | None:
        from .. import heartbeat
        from ..models import HeartbeatApproval

        try:
            ident = int(row.source_id)
        except ValueError:
            return None
        a = HeartbeatApproval.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                             id=ident).first()
        if a is None:
            if heartbeat.was_deleted(_Who(row.user_id, row.org_id), ident):
                return Settled(decisions.DISMISSED, result="Deleted from the queue.")
            return Settled(decisions.WITHDRAWN, result="It is not in the queue any more.")
        if a.state == heartbeat.RULE_STATE:
            # Ran because a beat may now do it by itself: nobody's yes, and never ‹his›.
            return Settled(decisions.APPLIED, said="Needed nobody's yes", channel="rule",
                           by="rouh", result=(" ".join(x for x in (
                               "Mail from Rouh's own inbox to the person who decides for this "
                               "work, about it, needs nobody's yes, so it went as queued.",
                               a.result or "") if x))[:600])
        if a.state == job_gateway_withdrawn():
            # Taken back by the job that asked, or its job ended a day ago: it leaves its bundle,
            # and what is left of the bundle is asked again on its own.
            return Settled(decisions.WITHDRAWN, result=(a.result or "Taken back.")[:600])
        if a.state in ("yes", "no", "failed"):
            said = {"yes": "Yes", "no": "No", "failed": "Yes"}[a.state]
            return Settled(decisions.APPLIED, said=said, channel=a.answered_on or "heartbeat",
                           result=(a.result or "")[:600])
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        live = hooks.heartbeat
        if live is None:
            return Applied(False, "The heartbeat is not running, so nothing could take it.")
        got = row.answer or {}
        yes = "yes" in (got.get("choice") or [])
        # A job's own entry: the jobs that asked are told, words and all (`job_gateway.answered`),
        # and no beat hears of it.
        jobs = str(getattr(row, "batch", "") or "").startswith("job:")
        if jobs and not yes and got.get("text") and "no" not in (got.get("choice") or []):
            # A job's question answered in ‹his› own words is answered, not refused.
            yes = True
        listed = [int(p["approval"]) for p in row.prepared or []
                  if isinstance(p, dict) and str(p.get("approval") or "").isdigit()]
        each = {str(k): str(v) for k, v in (got.get("items") or {}).items() if v}
        if jobs and each:
            # Each call its own answer: a yes runs that one, a no runs nothing of it, and one left
            # unanswered waits on.
            parts = []
            for ident in listed:
                verdict = each.get(str(ident))
                if verdict not in ("yes", "no"):
                    continue
                parts.append(await live.answer(who, ident, verdict == "yes", on=channel,
                                               words=str(got.get("text") or "")))
            ok = not any("could not run" in p for p in parts)
            return Applied(ok, " ".join(parts)[:3000] or "Nothing was answered.")
        if jobs and len(listed) > 1:
            # One decision for a job's calls: the answer is each one's, run one by one.
            parts = [await live.answer(who, ident, yes, on=channel,
                                       words=str(got.get("text") or ""))
                     for ident in listed]
            ok = not any("could not run" in p for p in parts)
            return Applied(ok, " ".join(parts)[:3000])
        said = await live.answer(who, row.source_id, yes, on=channel,
                                 words=str(got.get("text") or ""))
        by = "" if jobs else _delegate_said(row)
        if by:
            await live.event("answer", owner.say(f"On {decisions.name_of(row)}: {by}", who)[:900],
                             approval=int(row.source_id))
        elif got.get("text") and not jobs:
            await live.event("answer", owner.say(f"‹owner›'s own words on {decisions.name_of(row)}: ",
                                                 who) + f"{got['text'][:600]}",
                             approval=int(row.source_id))
        ok = not said.startswith(("There is no", "Which one", "Approval #")) and \
            "already answered" not in said and "could not run" not in said
        return Applied(ok, said)

    def dismiss(self, who, row) -> str:
        from .. import heartbeat

        listed = [str(p["approval"]) for p in row.prepared or []
                  if isinstance(p, dict) and str(p.get("approval") or "").isdigit()]
        return heartbeat.delete_approvals(who, listed or [row.source_id])


class GateSource(Source):
    """A tool call held until the owner says yes (`rouh/permissions.py`): by a gate they switched on
    (`rouh/gates.py`), or by what every mode asks (`unrestricted.STILL_ASKS`), with the reason the call
    was held with, the same one its card in the chat gives (`permissions.ask_about`).

    The same question is drawn under the turn with Allow and Not now; here it is on the Decisions
    list too, with its notice, so it reaches him wherever he is looking and is never a silent
    failure. Whichever is pressed first answers it; the other closes. A call nobody answers is
    refused when its time runs out, and its decision closes as expired with the reason."""

    kind = "gate"
    label = "Rouh asks first"
    tag = "Asks first"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A call is held in the conversation until ‹he› says yes.")

    def collect(self, who) -> list[Ask] | None:
        if not _owner(who) or hooks.gate is None:
            return None
        out = []
        for q in hooks.gate.asks():
            name = str(q.get("name") or "")
            what = str(q.get("what") or f"Run {name}").rstrip(".")
            detail = "" if q.get("question", "").rstrip("?") == what else str(q.get("detail") or "")
            why = str(q.get("why") or "")
            gone = "It is gone for good; Rouh cannot bring it back." if what.startswith("Delete ") else ""
            args = q.get("args") if isinstance(q.get("args"), dict) else {}
            risk = risk_of_tool(name, args)
            body = _args_text(args) if args else ""
            out.append(Ask(
                source_id=str(q["id"]), key=decisions.key_of("gate", q["id"]),
                # A question that is its title again is drawn once.
                title=what, question=what if not detail else str(q.get("question") or f"{what}. May I?"),
                why=why, about=why,
                link=str(q.get("why_at") or "/anatomy/behaviour/gates"), project="Rouh",
                batch="gate",
                options=[{"id": "yes", "label": "Allow", "go": True,
                          "detail": gone or "This once."},
                         {"id": "no", "label": "Not now", "detail": str(
                             q.get("undone") or "It was not done.").replace(" was ", " is ")}],
                allow_other=False, answer_type="yes_no", urgency="now", kind="decision",
                due_at=_epoch(q.get("expires_at")), risk=risk,
                risk_note=f"{what}{': ' + detail if detail else ''}"[:600],
                prepared=[{"label": "What it would run", "text": f"{name}\n{body}"[:1500]}],
                asked_at=_epoch(q.get("asked_at")),
                yes_does=gone or f"{what}, this once.",
                wait_cost="The conversation is held until you answer, and it is not done when "
                          "its time runs out.",
                blocks=True))
        return out

    def settled(self, who, row) -> Settled | None:
        ended = hooks.gate.ended.get(row.source_id, "") if hooks.gate is not None else ""
        from .. import permissions

        if ended == permissions.NO_ANSWER_AT_ALL or (not ended and row.due_at
                                                      and row.due_at < time.time()):
            return Settled(decisions.EXPIRED,
                           result="Nobody answered in time, so it was not done.")
        if ended == permissions.ALLOW:
            return Settled(decisions.WITHDRAWN, said="Allow", channel="screen",
                           result="Allowed under the conversation, and it ran once.")
        return Settled(decisions.WITHDRAWN, said="Not now", channel="screen",
                       result="Answered under the conversation: it was not done.")

    async def apply(self, who, row, channel: str) -> Applied:
        if hooks.gate is None:
            return Applied(False, "Rouh's tools are not running in this process.")
        yes = "yes" in ((row.answer or {}).get("choice") or [])
        if not hooks.gate.answer(row.source_id, yes):
            return Applied(True, "It had already been answered or had run out of time, so "
                                 "nothing more was done.")
        return Applied(True, "It runs once." if yes else
                       "Nothing was deleted." if row.title.startswith("Delete ") else "It was not done.")
