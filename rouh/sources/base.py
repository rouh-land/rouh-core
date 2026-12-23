"""What every source of decisions is built on (`rouh/decision_sources.py`).

`Source` is the adapter each part of Rouh that asks the person something has: what it asks,
what became of it, and how an answer goes back. `hooks` is what the runtime lends the
adapters, one object for all of them. Below them are the small things several sources say or
read the same way: whose workspace this is, a delegate's answer, what a yes does.
"""
from __future__ import annotations

import logging

from .. import decisions
from ..decisions import Applied, Ask, Settled

log = logging.getLogger("rouh.decision_sources")


class Hooks:
    """What the runtime lends the adapters. None until the runtime sets it."""

    #: async (folder, text, his own words in it or "") -> (chat id, chat title): his answer said
    #: in the task's chat.
    deliver_task = None
    #: The live heartbeat (`heartbeat.LIVE`).
    heartbeat = None
    #: async (question id, "yes"|"no") -> (answer, why not)
    one_answer = None
    #: () -> the one program's open questions, or None when it is not connected.
    one_questions = None
    #: The timekeeper, for a goal step marked complete.
    keeper = None
    #: async (conflict id, n) -> {"ok", "why", ...}
    conflict_answer = None
    #: The runtime's config, for the conflict records' place.
    cfg = None
    #: async (run id, words) -> what the job said: his words typed into a job's prompt
    #: (`tools.reply_to_task`).
    reply_to_task = None
    #: () -> the mail cases' desk (`mail_cases.CaseDesk`), or None when new mail is not
    #: handled on this server.
    mail_desk = None
    #: The tool registry's permission gate (`permissions.Gate`): the questions waiting at it,
    #: and the way an answer reaches it.
    gate = None


hooks = Hooks()


class Source:
    kind = ""
    label = ""
    #: Its chip on a decision's line: where it came from, in a word or two.
    tag = ""
    #: Whether its `link` is the item's own page, where the decision is answered in full: a
    #: line opens it. One without such a page opens the decision's own, `/decisions/<number>`.
    own_page = False
    #: Whether it can be closed without an answer.
    can_dismiss = False
    #: Whether his own words are acted on (handed to a job that may carry the risk out),
    #: so a gated question answered in words needs that risk confirmed too.
    text_acts = False
    #: Whether the source tells his phone itself, so the desk does not tell it twice.
    notifies = False
    #: Whether its questions are about a date - a promise that is late - so a date in them that
    #: has passed never makes one probably stale (`decisions.stale_reasons`).
    dated = False

    def collect(self, who) -> list[Ask] | None:
        raise NotImplementedError

    def census(self, who) -> dict[str, str] | None:
        """What this source asks now, counted at the source itself and not through the
        decisions: {its own id for it: one line}, or None when it cannot be read. What the
        migration counts before and after (`manage.py decisions_migrate`)."""
        asks = self.collect(who)
        return None if asks is None else {a.source_id: a.title for a in asks}

    def why_not(self, who, source_id: str) -> str:
        """Why something the census counts has no open decision."""
        return "it no longer waits on you"

    def settled(self, who, row) -> Settled | None:
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        raise NotImplementedError

    def dismiss(self, who, row) -> str:
        raise decisions.Refused("This one cannot be dismissed.")

    def can_reopen(self, row) -> bool:
        """Whether a question it closed by itself can be opened again (`decisions.reopen`)."""
        return False

    def reopen(self, who, row) -> str:
        raise decisions.Refused("That cannot be undone now.")

    # --- the gate (`rouh/decision_gate.py`) ---------------------------------------------------

    def gate(self, who, ask):
        """Whether this question may reach the person at all, where code can tell: a
        `decision_gate.Verdict`, or None to have the gate's judge read it. A source that says
        nothing is read by the judge, so nothing new floods him by default."""
        return None

    def background(self, who, ask) -> str:
        """What the judge is told about the work a question came from, beyond its own words."""
        return ""

    def on_cleared(self, who, ask, verdict) -> None:
        """The gate kept this question from him: let go of it at the source, where the source
        holds it in a way the person sees (a task left waiting). Called again whenever the source
        asks it again, so it must be safe to repeat."""

    def on_reopened(self, who, row) -> str:
        """He opened again what the gate cleared: ask it again at the source. What to say."""
        return "Open again, and waiting on you."


def _owner(who) -> bool:
    """Whether `who` is the person the workspace is for: tasks, goals, runs and landings
    are the install's, and asked of its owner (`telegram.phone_owner`), never of a guest
    or a second account."""
    from .. import telegram
    from ..tenancy import Tenancy

    try:
        owner = telegram.phone_owner(Tenancy())
    except Exception:
        log.exception("decisions: whose workspace this is could not be read")
        return False
    return owner is not None and str(owner.user_id) == str(who.user_id) \
        and str(owner.org_id) == str(who.org_id)


def _delegate_said(row) -> str:
    """A delegate's answer, said as theirs and never as the owner's (`rouh/delegation.py`): their
    name, the answer, and their own words as they wrote them. "" for his own answer."""
    if not str(row.answered_by or "").startswith("delegate:"):
        return ""
    got = row.answer or {}
    name = got.get("by_name") or "The person ‹owner› gave authority over this"
    words = got.get("words") or ""
    return (f"{name}, who decides for this by ‹owner›'s grant, answered: {got.get('said') or ''}"
            + (f"\nTheir words: \u201c{words}\u201d" if words else ""))


def _yes_from(options, recommended: str, then: str = "", note: str = "") -> str:
    """What a yes does, from what the source already says: the recommended answer and what it
    means, else what an answer does (`then`); and the risk in plain words when there is one.
    "" when none of them says it, which the gate refuses (`decisions.missing_line`)."""
    rec = next((o for o in options or [] if o.get("id") == recommended), None)
    said = ""
    if rec is not None and rec.get("detail"):
        said = f"{rec['label']}: {str(rec['detail']).rstrip('.')}."
    elif then:
        said = str(then).strip()
    if said and note and note.rstrip(".").lower() not in said.lower():
        said = said.rstrip(".") + ". " + note.rstrip(".") + "."
    return said


def _project_of(folder: str) -> str:
    top = str(folder or "").strip("/").split("/", 1)[0]
    return {"work": "Work", "personal": "Personal", "rouh": "Rouh",
            "private": "Personal"}.get(top.lower(), top.replace("-", " ").title() if top else "")


def _args_text(args) -> str:
    import json

    try:
        return json.dumps(args or {}, ensure_ascii=False, indent=1)[:1500]
    except (TypeError, ValueError):
        return str(args)[:1500]


def _epoch(value) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if hasattr(value, "timestamp"):
        return float(value.timestamp())
    try:
        from datetime import datetime

        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class _Who:
    def __init__(self, user_id, org_id):
        self.user_id, self.org_id = user_id, org_id
