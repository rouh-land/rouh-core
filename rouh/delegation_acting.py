"""Before and after a delegate's act: who sent it, whether it was done already, and what became of it.

`check_sender` proves the message is theirs; `_goal_in` and `_quest_in` find the work they
named when it is one of theirs; and each act ends done (`_done`), refused (`_refused`) or
held for the owner with their recommendation (`hold_for_owner`), always written down. What
they may do is said by `scope_text`. The acts themselves are in `delegation_actions.py`."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .wording import w
from .delegation_kinds import DECISION_SOURCES, NEVER, Refused, _models, _norm, words_are_theirs
from .delegation_record import BOOKKEEPING, log_act
from .delegation_scope import Scope, covers_decision, never_for_decision


@dataclass
class Turn:
    """Who is acting, checked: the case their message is, and the contact it is from."""

    who: object
    contact: object
    case: object
    written: str
    channel: str


def check_sender(who, case_id: int, trusted_id: int) -> Turn:
    """The case's sender is this contact, exactly, and confirmed; or Refused with why, which
    becomes a question back to them, never an action."""
    from . import mail_cases, trusted
    from .models import MailCase

    case = MailCase.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                   id=int(case_id or 0)).first()
    if case is None:
        raise Refused("This is not a message from a trusted contact.")
    contact = trusted.TrustStore().get(str(who.user_id), str(who.org_id), case.contact_id) \
        if case.contact_id else None
    if contact is None or contact.id != int(trusted_id or 0):
        raise Refused("The message is not from the contact who was given authority.")
    if not contact.trusted:
        raise Refused(f"{contact.name} is switched off, so they decide nothing now.")
    if not contact.recognises(case.sender):
        raise Refused(f"It did not come from one of {contact.name}'s own addresses.")
    if not case.identity_ok:
        raise Refused("Gmail could not confirm it really came from that address "
                      f"({case.identity_said or 'no DKIM or SPF alignment'}), so nothing was "
                      "done: ask them to send it again from their own address.")
    written = mail_cases.unquoted((case.email or {}).get("body") or "")
    return Turn(who=who, contact=contact, case=case, written=written,
                channel=mail_cases.channel_of(case))


def _key(turn: Turn, act: str, target: str, words: str, asked: dict) -> str:
    raw = json.dumps([turn.case.id, act, target, _norm(words), asked], sort_keys=True,
                     default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def _before(turn: Turn, key: str):
    m = _models()
    return m.DelegateAct.objects.filter(user_id=str(turn.who.user_id),
                                        org_id=str(turn.who.org_id), key=key,
                                        outcome__in=("done", "for_owner", "for_petar")).first()


def done_in_case(user_id, org_id, case_id, asks) -> dict:
    """The asks of a case that its sender, deciding for the work, already had done in the same
    message through their own authority (`act`): {ask ident: what was done}. The mail gate
    reads it (`mail_ledger.judge`, `done_by`), so the same request by email and by this path is
    one thing, done once, and never waits for the owner after it was done (Petar, 21 October
    2026: one ask, one decision)."""
    m = _models()
    if not case_id or not asks:
        return {}
    done = list(m.DelegateAct.objects.filter(  # bounded: one email's own acts
        user_id=str(user_id), org_id=str(org_id), case_id=int(case_id), outcome="done")
        .exclude(act__in=(*BOOKKEEPING, "grant", "extend", "revoke", "undo"))
        .exclude(words="").order_by("at"))
    out = {}
    for a in asks:
        hit = next((d for d in done if words_are_theirs(d.words, getattr(a, "quote", ""))), None)
        if hit is not None:
            out[a.ident] = hit.said
    return out


def hold_for_owner(turn: Turn, act: str, *, why: str, words: str, said: str, asked: dict,
                   target_kind: str = "", target: str = "", number: int = 0, title: str = "",
                   decision=None, grant=None, key: str = "") -> str:
    """What they decided that is the owner's: kept as their recommendation, attributed, for
    their decision. On a decision that exists, drawn on its card; otherwise a decision of its own
    (`decision_sources.DelegateSource`)."""
    log_act(turn.who.user_id, turn.who.org_id, turn.contact, act, grant=grant,
            target_kind=target_kind, target=target, number=number, title=title, words=words,
            said=said, asked=asked, outcome="for_owner", why=why, decision=decision,
            case_id=turn.case.id, channel=turn.channel, key=key)
    from . import decision_desk

    if decision_desk.LIVE is not None:
        decision_desk.LIVE.poke()
    return (f"Held for ‹owner›: {why}. Their recommendation and their words are on it, "
            f"attributed to {turn.contact.name}. Tell them it is ‹owner›'s to decide and that ‹he› "
            "has their recommendation.")


def _done(turn: Turn, act: str, *, said: str, words: str, asked: dict, target_kind: str,
          target: str, number: int, title: str, grant=None, undo=None, decision=None,
          key: str = "") -> str:
    log_act(turn.who.user_id, turn.who.org_id, turn.contact, act, grant=grant,
            target_kind=target_kind, target=target, number=number, title=title, words=words,
            said=said, asked=asked, outcome="done", decision=decision, case_id=turn.case.id,
            channel=turn.channel, undo=undo or {}, key=key)
    return f"Done, as {turn.contact.name}'s decision, written down with their words: {said}"


def _refused(turn: Turn, act: str, why: str, words: str, asked: dict) -> str:
    log_act(turn.who.user_id, turn.who.org_id, turn.contact, act, words=words, asked=asked,
            outcome="refused", why=why, case_id=turn.case.id, channel=turn.channel)
    return f"Not done: {why}"


def _commits(text: str, contact, who=None) -> str:
    """What a step's own work would commit the owner to, in words, or "": a step Rouh would do
    that signs, files or engages somebody. Never money: whether something moves money is what
    the action does - a payment, a charge, Stripe (`NEVER_ACTS`) - and never words in a text
    (Petar, 21 October 2026, after a request for a timeline that mentioned his steps of paying
    and filing was held as moving money)."""
    from . import commitments

    held = [c for c in commitments.commitments(text or "", contact, who) if c["kind"] != "money"]
    if held:
        return "it would commit ‹owner›: " + commitments.commitments_said(held)
    return ""


def _goal_in(scope: Scope, said, *, reading: bool = False):
    """The goal they named, when they decide for it, or with `reading` may read it."""
    from . import goals

    goal, why = goals.find(said)
    if goal is None:
        raise Refused(why)
    if not (scope.covers_task(goal.id) or reading and goal.id in scope.read_ids):
        raise Refused(f"Goal {goal.number} is not one they "
                      + ("may read." if reading else "decide for."))
    return goal


def _quest_in(scope: Scope, who, said, *, reading: bool = False):
    """The quest they named, when they decide for it, or with `reading` may read it."""
    from . import quests

    row = quests.find(who, said)
    if row is None:
        raise Refused(f"There is no quest {said}.")
    if not (scope.covers_quest(row.id) or reading and row.task_id in scope.read_ids):
        raise Refused(f"Quest {row.task_number} is not one they "
                      + ("may read." if reading else "decide for."))
    return row


def _named_work(scope: Scope, who, args) -> dict:
    """The goal or quest a request names, when it is one of theirs, to file what is held
    under it; {} otherwise."""
    try:
        if args.get("quest") not in (None, ""):
            row = _quest_in(scope, who, args.get("quest"))
            return {"target_kind": "quest", "target": str(row.id),
                    "number": row.task_number or 0, "title": row.title}
        if args.get("goal") not in (None, ""):
            goal = _goal_in(scope, args.get("goal"))
            return {"target_kind": "goal", "target": goal.id, "number": goal.number or 0,
                    "title": goal.title}
    except Refused:
        pass
    return {}


def scope_text(turn: Turn) -> str:
    """Their grants and the open decisions inside them, for the case's turn."""
    from . import decisions as dmod
    from .models import Decision

    scope = Scope.of(turn.who.user_id, turn.who.org_id, turn.contact)
    if not scope.decides():
        return f"{turn.contact.name} decides nothing now (no grant, or it was revoked)."
    lines = [f"{turn.contact.name} may decide for: {scope.words()}.",
             "Never theirs, even there: " + "; ".join(w(x) for x in NEVER.values()) + "."]
    open_rows = Decision.objects.filter(user_id=str(turn.who.user_id),
                                        org_id=str(turn.who.org_id),
                                        status__in=dmod.ANSWERABLE,
                                        source__in=DECISION_SOURCES)
    mine = [r for r in open_rows if covers_decision(scope, r)]
    if mine:
        lines.append("Open decisions in it:")
        for r in mine:
            gate = never_for_decision(r)
            opts = "; ".join(f'{o["id"]} "{o["label"]}"' for o in r.options or [])
            lines.append(f"- {dmod.name_of(r)} [{r.context}] {r.question}"
                         + (f" Options: {opts}." if opts else "")
                         + (" Their own words are accepted." if r.allow_other else "")
                         + (f" ‹owner›'S: {gate}; only their recommendation is kept." if gate
                            else ""))
    else:
        lines.append("No decision in it is open now.")
    return "\n".join(lines)
