"""**promise**: a promise made to the person in Slack that is late (`rouh/slack_promises.py`)."""
from __future__ import annotations

import time

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _Who, log


class PromiseSource(Source):
    """Promises made to him in Slack that are late (`rouh/slack_promises.py`).

    Petar, 16 October 2026, asking why Slack promises went to the decisions list, and agreeing to
    this split ("Do it"): a promise is not a decision until it is overdue and he must choose what
    to do; before that it is a deadline, and deadlines belong on Clockwork. So his own promises are
    never here - each is a Clockwork reminder a day before it is due (`slack_promises.clockwork`) -
    and one made to him is shown nowhere until its time has passed with nothing in the
    conversation to show it kept. Only then is it one decision of its own, in full: who promised
    what, by when, how late it is, the link, and Chase (the nudge drafted for it, or his own words,
    posted as Rouh's bot on his yes to that sending), Wait (asked again in a few days) or Drop. One
    that a later message showed kept closes by itself, and its line in the history has Undo.

    Until 17 October every open promise was also an item of one line with a count here, "N open
    promises in Slack" (`GROUP`), and one of his own came up in full a day before it was due; the
    line is withdrawn by the first sync after that (`settled`) and never asked again.
    """

    kind = "promise"
    label = "Slack promise"
    tag = "Promise"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("A promise made to ‹him› is late, and chasing it sends a message "
                                "in ‹his› name.")
    text_acts = True
    dated = True

    #: The source id of the one line with a count, which is not asked any more.
    GROUP = "group"

    @staticmethod
    def context_of(p) -> str:
        from .. import slack_promises

        return f"Slack · {slack_promises.where_said(p)}"

    def collect(self, who) -> list[Ask] | None:
        from .. import clock, slack_promises

        try:
            rows = slack_promises.late(who)
        except Exception:
            log.exception("decisions: the promises in Slack could not be read")
            return None
        now, zone = time.time(), clock.zone_of(who)
        return [self._late(p, now, zone) for p in rows]

    def _late(self, p, now: float, zone) -> Ask:
        from .. import slack_promises

        where = slack_promises.where_said(p)
        name = (p.by_name or "They").split()[0]
        due = slack_promises.due_words(p, now, zone)
        _c, _t, goes = slack_promises.nudge_where(p)
        nudge = slack_promises.nudge_text(p)
        back = slack_promises.wait_day(now + slack_promises.WAIT_DAYS * 86400.0, zone)
        options = [
            {"id": "chase", "label": "Chase", "go": True,
             "detail": f"Rouh's bot posts the nudge below to {name} in {goes}."},
            {"id": "wait", "label": "Wait",
             "detail": f"Ask again on {back}, unless {name} shows it done in Slack before then."},
            {"id": "drop", "label": "Drop", "detail": "Stop watching it. Nothing is sent."}]
        question = f"{slack_promises.said(p)}, {due}, and nothing in the conversation since shows it kept."
        said_where = f"{name} said it in {where}" + (f": \u201c{p.quote.rstrip('.')}.\u201d" if p.quote else ".")
        reminded = f" Rouh reminded {name} on {clock_day(p.reminded_at, zone)}." if p.reminded_at else ""
        waited = (f" You said Wait {p.waits} time{'s' if p.waits != 1 else ''}." if p.waits else "")
        return Ask(
            # Waiting adds to the key only once he has waited, so a question asked before Wait was
            # an answer keeps its row and number and takes the new options in place.
            source_id=f"p{p.id}", key=decisions.key_of("slack-promise", p.id, p.reopened, p.reminders,
                                                       *([p.waits] if p.waits else [])),
            title=f"{slack_promises.said(p)}, {due}", question=question,
            why=said_where + reminded + waited + " Something else posts your own words in place of the nudge.",
            link=slack_promises.link_of(p), context=self.context_of(p), project="Slack",
            options=options, recommended="chase",
            recommended_why="It is late, and nothing since shows it kept.",
            allow_other=True, answer_type="choice", urgency="today",
            due_at=p.due_at or None, risk="sending",
            risk_note=f"Posts a message to {p.by_name} in Slack, as Rouh.",
            prepared=[{"part": "A", "label": "The nudge, if you pick Chase", "text": nudge,
                       "when": f"Posted as Rouh in {goes}"}],
            asked_at=max(p.made_at, p.due_at),
            history=[{"at": slack_ts(p.ts) or p.made_at, "kind": "raised",
                      "detail": f"Said in {where}: \u201c{p.quote}\u201d"}],
            yes_does=f"Chase: Rouh's bot posts one nudge to {name} in {goes}.",
            wait_cost=f"It only gets later: nothing since shows {name} kept it.")

    def settled(self, who, row) -> Settled | None:
        from .. import clock, slack_promises

        if row.source_id == self.GROUP:
            return Settled(decisions.WITHDRAWN,
                           result="Promises are not asked about before they are late any more: yours are "
                                  "reminders on Clockwork (Schedule), and one made to you comes here once it is late.")
        p = slack_promises.one(who, row.source_id)
        if p is None:
            return Settled(decisions.WITHDRAWN, result="The promise is gone.")
        if p.status == slack_promises.KEPT and p.closed_by == "itself":
            return Settled(decisions.APPLIED, said="Kept", channel="Slack",
                           result=slack_promises.kept_words(p), by="itself")
        if p.status == slack_promises.KEPT:
            return Settled(decisions.APPLIED, said="Done", result="Closed as kept.")
        if p.status == slack_promises.DROPPED:
            return Settled(decisions.APPLIED, said="Drop", result="Dropped.")
        if p.by_petar:
            return Settled(decisions.WITHDRAWN, result="Your own promise is a reminder on Clockwork (Schedule) now.")
        if p.wait_until and p.wait_until > time.time():
            return Settled(decisions.WITHDRAWN, result="Asked again on "
                           f"{slack_promises.wait_day(p.wait_until, clock.zone_of(who))}.")
        return Settled(decisions.WITHDRAWN, result="It is not late yet, so it waits quietly until it is.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import slack, slack_promises

        answer = row.answer or {}
        text = str(answer.get("text") or "").strip()
        if row.source_id == self.GROUP:
            return Applied(False, "Promises are not asked about before they are late any more.")
        verdict = ((answer.get("choice") or [""])[0]) or ("chase" if text else "")
        # The answers it had until 17 October: Remind them is Chase, and Done closes it as kept.
        verdict = {"remind": "chase"}.get(verdict, verdict)
        try:
            if verdict == "done":
                said = await asyncio.to_thread(slack_promises.close, who, row.source_id, slack_promises.KEPT,
                                               note=text)
            elif verdict == "drop":
                said = await asyncio.to_thread(slack_promises.close, who, row.source_id,
                                               slack_promises.DROPPED, note=text)
            elif verdict == "wait":
                said = await asyncio.to_thread(slack_promises.wait, who, row.source_id)
            elif verdict == "chase":
                said = await asyncio.to_thread(slack_promises.remind, who, row.source_id, text)
            else:
                return Applied(False, "Chase, Wait or Drop.")
        except (ValueError, slack.NotSetUp) as exc:
            return Applied(False, str(exc))
        except slack.SlackError as exc:
            return Applied(False, f"Slack would not post it ({exc.error}). Nothing went.")
        return Applied(True, said)

    def can_reopen(self, row) -> bool:
        from .. import slack_promises

        if str(row.answered_by or "") != "itself" or not str(row.source_id).startswith("p"):
            return False
        p = slack_promises.one(_Who(row.user_id, row.org_id), row.source_id)
        return p is not None and p.status == slack_promises.KEPT and p.closed_by == "itself"

    def reopen(self, who, row) -> str:
        from .. import slack_promises

        try:
            return slack_promises.reopen(who, row.source_id)
        except ValueError as exc:
            raise decisions.Refused(str(exc)) from None


def _slack():
    from .. import slack

    return slack


def slack_ts(ts) -> float:
    return _slack().ts_float(ts)


def clock_day(at: float, zone) -> str:
    """A day as a person says it: "16 Oct"."""
    import datetime as dt

    return dt.datetime.fromtimestamp(at, zone).strftime("%-d %b") if at else ""
