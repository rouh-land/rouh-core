"""Rouh's own asks: an Action or a Decision that Rouh or one of its jobs put to the person, taken
back or brought up to date when later work changes what it needs.

Petar, 4 December 2026 (task 214): a job asked him for an R2 bucket and token (Action 524), a
later step made it unnecessary, and the job's report said "I had no tool to dismiss it, so please
dismiss it on its page". "I would like you to have the right tools to do such stuff, not a one
time fix for this situation." His rule on decisions is that he is never flooded with them, and
that even pressing dismiss is not acceptable.

So Rouh's chat (the decisions and actions tools) and every job (its `owner_asks` tool,
`job_gateway`) can:

- **withdraw** one of Rouh's own asks that is still open, with the reason: it is closed as
  withdrawn, never as answered, so nothing is said or done in the person's name. Withdrawing
  Rouh's own question and answering his are two different things and stay so: the answer, the
  source's yes and no, are never touched. At its source it is let go of where the source holds
  it (a job's waiting request or call taken back, a task's question taken out of its meta and
  the task out of waiting), so the next sync does not ask it again;
- **update** one whose details changed: its title, its question, why it matters, what happens
  next, how urgent it is, and for an action its page (what to do, the steps, how long). Never
  its options, its recommendation or its risk, which are what an answer is checked against.

Only the asks of Rouh's own work (`OWN`): a task's question, a goal step, a job's request or
call, a job stopped at its prompt. A trusted contact's request, a mail case, a promise and a
landing's clash are somebody else's, and stay his to answer.

Each is one row of What Rouh did (`unrestricted.record`) with its Undo (`put_back`, the step
kind "decision"), and an event on the decision's own history; a withdrawn one shows in Done
lately with why, and Open again on its page puts it back too (`reopen`).
"""
from __future__ import annotations

import logging
import time
from types import SimpleNamespace

from . import decisions

log = logging.getLogger("rouh.own_asks")

#: The sources whose asks are Rouh's own work's: what a job or Rouh's planning put to him.
OWN = frozenset({"task", "goal", "approval", "job"})

#: What an update may change on the decision itself, with how long each may be.
FIELDS = {"title": 300, "question": decisions.QUESTION_MOST, "why": 2000, "then": 600}
#: And on an action's page (`actions.content_of`).
PAGE = ("do", "after", "check", "wait", "minutes", "steps", "story")

REASON_MOST = 600

#: The key on `Decision.action` that marks one withdrawn by this module, kept so the next sync
#: does not ask it again (`actions.closed_by_itself`) and so Undo knows what to put back.
MARK = "withdrawn"
#: The key on `Decision.action` that holds what an update changed, laid over the source's words
#: at every sync (`overrides`), until its source asks something new.
UPDATED = "updated"


class Refused(decisions.Refused):
    pass


def _row(who, ident):
    if decisions.ref_of(ident) is None:
        raise Refused("Which one? Give its number, such as Action 524 or Decision 42.")
    row = decisions._row(who, ident)
    if row is None:
        raise Refused("There is no such decision or action.")
    return row


def _own(row) -> None:
    if row.source not in OWN:
        raise Refused(
            f"{decisions.name_of(row)} is not Rouh's own ask: it came from "
            f"{_source_words(row.source)}, so it is the person's to answer, and it stays.")


def _source_words(source: str) -> str:
    return {"mail": "a trusted contact's email", "delegate": "a trusted contact's request",
            "promise": "a promise somebody made", "conflict": "a landing's clash",
            "contribution": "a contribution to the shared code", "run": "a run of the one program",
            "gate": "a call in a chat waiting on a yes", "offline": "the person's own list"}.get(
        str(source or ""), f"its {source or 'own'} source")


def _reason(text) -> str:
    said = " ".join(str(text or "").split())[:REASON_MOST]
    if len(said) < 8:
        raise Refused("Say why, in a plain sentence: what later work made it unnecessary or "
                      "changed it. It is what the person reads.")
    return said


def _who_did(by: str) -> str:
    by = str(by or "").strip()
    return by if by else "Rouh"


# --- withdraw ----------------------------------------------------------------------------------


def withdraw(who, ident, reason, *, by: str = "Rouh", via: str = "chat", where: str = "",
             title: str = "") -> dict:
    """Take back one of Rouh's own open asks, with why. Never answers it."""
    from django.db import transaction

    why = _reason(reason)
    with transaction.atomic():
        row = _row(who, ident)
        row = decisions._models().Decision.objects.select_for_update().get(id=row.id)
        _own(row)
        name = decisions.name_of(row)
        if row.status not in decisions.ANSWERABLE:
            raise Refused(f"{name}: " + decisions._already(row)
                          + " Nothing to take back.")
        now = time.time()
        mark = {"reason": why, "by": _who_did(by), "via": via, "at": now,
                "was": row.status, "snoozed_until": row.snoozed_until}
        # `stale` is what Your part's page reads to offer Open again on a withdrawn action.
        page = {**(row.action or {}), MARK: mark, "stale": f"Withdrawn by {_who_did(by)}: {why}"}
        page.pop("kept", None)
        result = (f"Withdrawn by {_who_did(by)}: {why} Rouh asked this, and later work no longer "
                  "needs it. Nothing was answered for you.")
        decisions._models().Decision.objects.filter(id=row.id).update(
            status=decisions.WITHDRAWN, resolved_at=now, updated_at=now, answered_by="rouh",
            channel="", snoozed_until=None, result=decisions._cut(result, 2000), action=page)
        decisions._event(row, "withdrawn", by="rouh", channel=via,
                         detail=f"Withdrawn by {_who_did(by)}: {why}")
    undo = {"kind": "decision", "do": "reopen", "id": row.id, "number": row.number,
            "source": row.source}
    undo.update(_let_go(who, row, why))
    ident_did = _record(who, via=via, where=where, title=title, tool="withdraw_ask",
                        args={"number": row.number, "reason": why},
                        what=f"Withdrew {name}: {row.title}", why=why,
                        result=result, undo=[undo])
    log.info("%s withdrawn by %s (%s): %s", name, _who_did(by), via, why)
    return {"ok": True, "number": row.number, "did": ident_did,
            "said": f"{name} is withdrawn: it is no longer asked, and nothing was answered. "
                    "It is in What Rouh did with Undo, and Open again on its page brings it back."}


def _let_go(who, row, why: str) -> dict:
    """Let go of it at its source, where the source would ask it again or show it to him: what
    to put back on Undo."""
    try:
        if row.source == "approval":
            return _let_go_approval(who, row, why)
        if row.source == "task":
            from . import decision_sources

            source = decision_sources.sources().get("task")
            if source is not None:
                source.on_cleared(who, SimpleNamespace(source_id=row.source_id),
                                  SimpleNamespace(reason=f"Withdrawn: {why}", recommendation="",
                                                  work=""))
                return {"task": True}
    except Exception:  # noqa: BLE001 - the mark on the decision still keeps it from being asked
        log.exception("%s could not be let go of at its source", decisions.name_of(row))
    return {}


def _approval_ids(row) -> list[int]:
    ids = {int(p["approval"]) for p in row.prepared or []
           if isinstance(p, dict) and str(p.get("approval") or "").isdigit()}
    if str(row.source_id or "").isdigit():
        ids.add(int(row.source_id))
    return sorted(ids)


def _let_go_approval(who, row, why: str) -> dict:
    from . import job_gateway
    from .models import HeartbeatApproval, JobRequest

    ids = list(HeartbeatApproval.objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id or ""), id__in=_approval_ids(row),
        state="waiting").values_list("id", flat=True))
    if not ids:
        return {}
    now = time.time()
    text = f"Withdrawn by Rouh, before anybody answered: {why} Nothing ran."
    asked = list(JobRequest.objects.filter(approval_id__in=ids, outcome__in=("pending", "owner"))
                 .values_list("id", "outcome"))
    HeartbeatApproval.objects.filter(id__in=ids, state="waiting").update(
        state=job_gateway.WITHDRAWN, answered_on="withdrawn", answered_at=now, result=text[:4000])
    for rid, _ in asked:
        JobRequest.objects.filter(id=rid).update(outcome=job_gateway.WITHDRAWN,
                                                 answer=text[:4000], settled_at=now)
    return {"approvals": ids, "requests": [[rid, outcome] for rid, outcome in asked]}


# --- put back ----------------------------------------------------------------------------------


def put_back(who, step: dict) -> list[str]:
    """What Rouh did's Undo of a withdrawal or an update. Raises when it cannot."""
    if step.get("do") == "reopen":
        return [reopen(who, int(step["id"]), step=step)["said"]]
    if step.get("do") == "fields":
        return [_unupdate(who, int(step["id"]), step)]
    raise Refused(f"no way to undo a decision step {step.get('do')!r}")


def reopen(who, ident, *, step: dict | None = None, by: str = "person") -> dict:
    """Open again what was withdrawn here: it waits on the person once more, as it was before
    (snoozed until the same time, if it was), and its source asks it again."""
    m = decisions._models()
    row = decisions._row(who, ident)
    if row is None:
        raise Refused("There is no such decision or action.")
    mark = (row.action or {}).get(MARK)
    if row.status != decisions.WITHDRAWN or not isinstance(mark, dict):
        raise Refused(f"{decisions.name_of(row)} is not withdrawn, so there is nothing to open again.")
    step = step or _undo_step(who, row.id) or {}
    now = time.time()
    try:
        if step.get("approvals"):
            from .models import HeartbeatApproval, JobRequest

            from . import job_gateway

            HeartbeatApproval.objects.filter(
                user_id=str(who.user_id), org_id=str(who.org_id or ""), id__in=step["approvals"],
                state=job_gateway.WITHDRAWN).update(state="waiting", answered_on="",
                                                     answered_at=None, result="")
            for rid, outcome in step.get("requests") or []:
                JobRequest.objects.filter(id=int(rid), outcome=job_gateway.WITHDRAWN).update(
                    outcome=str(outcome or "pending"), settled_at=None)
        if step.get("task"):
            from . import decision_sources

            source = decision_sources.sources().get("task")
            if source is not None:
                source.on_reopened(who, row)
    except Exception:  # noqa: BLE001 - the decision itself waits on him again whatever happens
        log.exception("%s could not be asked again at its source", decisions.name_of(row))
    page = {k: v for k, v in (row.action or {}).items() if k not in (MARK, "stale")}
    page["kept"] = True        # his again: never withdrawn by itself after this
    snoozed = mark.get("was") == decisions.SNOOZED and (mark.get("snoozed_until") or 0) > now
    m.Decision.objects.filter(id=row.id, status=decisions.WITHDRAWN).update(
        status=decisions.SNOOZED if snoozed else decisions.OPEN,
        snoozed_until=mark.get("snoozed_until") if snoozed else None, resolved_at=None,
        result="", answered_by="", channel="", action=page, updated_at=now)
    decisions._event(row, "opened again", by=by,
                     detail="Opened again: the withdrawal was undone, and it waits on you.")
    _mark_undone(who, row.id)
    return {"ok": True, "said": f"{decisions.name_of(row)} is open again, and waits on you.",
            "decision": decisions.get(who, row.id)}


def _undo_step(who, row_id: int) -> dict | None:
    from .models import UnrestrictedAction

    for r in (UnrestrictedAction.objects.filter(
            user_id=str(who.user_id), org_id=str(who.org_id or ""), tool="withdraw_ask",
            undone_at=None).order_by("-id")[:200]):
        for s in (r.undo or {}).get("steps") or []:
            if isinstance(s, dict) and s.get("kind") == "decision" and s.get("id") == row_id:
                return s
    return None


def _mark_undone(who, row_id: int) -> None:
    """Open again from the decision's own page: its row of What Rouh did says so, and offers no
    second Undo."""
    from .models import UnrestrictedAction

    for r in (UnrestrictedAction.objects.filter(
            user_id=str(who.user_id), org_id=str(who.org_id or ""), tool="withdraw_ask",
            undone_at=None).order_by("-id")[:200]):
        if any(isinstance(s, dict) and s.get("id") == row_id for s in (r.undo or {}).get("steps") or []):
            UnrestrictedAction.objects.filter(id=r.id, undone_at=None).update(
                undone_at=time.time(), undone_said="Opened again: it waits on you.")


# --- update ------------------------------------------------------------------------------------


def update(who, ident, changes: dict, reason, *, by: str = "Rouh", via: str = "chat",
           where: str = "", title: str = "") -> dict:
    """Bring one of Rouh's own open asks up to date: its words and, for an action, its page.
    Kept over its source's words at every sync until the source asks something new."""
    from . import actions

    why = _reason(reason)
    if not isinstance(changes, dict) or not changes:
        raise Refused("Say what changes: title, question, why, then, urgency, and for an action "
                      "do, steps, minutes, after, check, wait or story.")
    unknown = sorted(set(changes) - set(FIELDS) - set(PAGE) - {"urgency"})
    if unknown:
        raise Refused(f"These cannot be changed here: {', '.join(unknown)}. Its options, "
                      "recommendation and risk are what an answer is checked against, and stay.")
    row = _row(who, ident)
    _own(row)
    name = decisions.name_of(row)
    if row.status not in decisions.ANSWERABLE:
        raise Refused(f"{name}: " + decisions._already(row) + " Nothing to update.")
    fields = {}
    for key, most in FIELDS.items():
        if key in changes:
            said = decisions._cut(changes[key], most)
            if key in ("title", "question") and not said:
                raise Refused(f"Its {key} cannot be empty.")
            fields[key] = said
    if "urgency" in changes:
        if changes["urgency"] not in decisions.URGENCY:
            raise Refused(f"urgency is one of {', '.join(decisions.URGENCY)}.")
        fields["urgency"] = changes["urgency"]
    page_given = {k: changes[k] for k in PAGE if k in changes}
    if page_given and not actions.is_action(row):
        raise Refused(f"{name} is a decision: it has no steps or page of an action to change.")
    page_new = actions.content_of(page_given) if page_given else {}
    if page_given and not page_new:
        raise Refused("Those page details were empty or not readable.")
    was_fields = {k: getattr(row, k) for k in fields}
    was_page = {k: (row.action or {}).get(k) for k in page_new}
    have = dict(row.action or {})
    kept = dict(have.get(UPDATED) or {})
    old_kept = dict(kept)
    kept.update(fields)
    kept.update({f"page.{k}": v for k, v in page_new.items()})
    have.update(page_new)
    have[UPDATED] = kept
    now = time.time()
    decisions._models().Decision.objects.filter(id=row.id).update(
        **fields, action=have, updated_at=now)
    changed = ", ".join(list(fields) + list(page_new))
    decisions._event(row, "updated", by="rouh", channel=via,
                     detail=f"Brought up to date by {_who_did(by)} ({changed}): {why}")
    ident_did = _record(who, via=via, where=where, title=title, tool="update_ask",
                        args={"number": row.number, "changed": changed, "reason": why},
                        what=f"Updated {name}: {changed}", why=why,
                        result=f"{name} now says what is true today. Nothing was answered.",
                        undo=[{"kind": "decision", "do": "fields", "id": row.id,
                               "number": row.number, "fields": was_fields, "page": was_page,
                               "kept": old_kept}])
    log.info("%s updated by %s (%s): %s", name, _who_did(by), via, changed)
    return {"ok": True, "number": row.number, "did": ident_did,
            "said": f"{name} is up to date ({changed}). It is in What Rouh did with Undo."}


def _unupdate(who, row_id: int, step: dict) -> str:
    row = decisions._row(who, row_id)
    if row is None:
        raise Refused("That decision is not there any more.")
    have = dict(row.action or {})
    for k, v in (step.get("page") or {}).items():
        if v is None:
            have.pop(k, None)
        else:
            have[k] = v
    if step.get("kept"):
        have[UPDATED] = step["kept"]
    else:
        have.pop(UPDATED, None)
    fields = {k: v for k, v in (step.get("fields") or {}).items() if k in FIELDS or k == "urgency"}
    decisions._models().Decision.objects.filter(id=row.id).update(
        **fields, action=have, updated_at=time.time())
    decisions._event(row, "updated", by="person", detail="The update was undone: it says what it "
                                                         "said before.")
    return f"{decisions.name_of(row)} says what it said before"


def overrides(row) -> tuple[dict, dict]:
    """What an update laid over its source's words, for the sync to keep: (fields, page)."""
    kept = (getattr(row, "action", None) or {}).get(UPDATED)
    if not isinstance(kept, dict):
        return {}, {}
    fields = {k: v for k, v in kept.items() if k in FIELDS or k == "urgency"}
    page = {k[5:]: v for k, v in kept.items() if k.startswith("page.") and k[5:] in PAGE}
    return fields, page


# --- written down ------------------------------------------------------------------------------


def _record(who, *, via, where, title, tool, args, what, why, result, undo) -> int:
    from . import unrestricted

    return unrestricted.record(who, via=via, where=str(where or via), title=str(title or ""),
                               tool=tool, args=args, what=what, why=why, result=result, ok=True,
                               undo=undo)


# --- what a job or the chat is told ------------------------------------------------------------


def open_own(who, most: int = 30) -> list[dict]:
    """Rouh's own asks still open, newest first, for a job's list: number, kind, title, source."""
    rows = (decisions._models().Decision.objects
            .filter(**decisions._whose(who), source__in=OWN, status__in=decisions.ANSWERABLE)
            .order_by("-id")[:most])
    return [{"number": r.number, "kind": r.kind or "decision", "title": r.title,
             "source": r.source, "context": r.context, "asked": r.created_at} for r in rows]


def listing_words(who) -> str:
    rows = open_own(who)
    if not rows:
        return "Nothing Rouh or its jobs asked the person is open now."
    lines = []
    for r in rows:
        name = decisions.name_of({"number": r["number"], "kind": r["kind"]})
        ctx = f" ({r['context']})" if r["context"] else ""
        lines.append(f"- {name}{ctx}: {r['title']}")
    return ("Rouh's own asks still open on the person, newest first:\n" + "\n".join(lines)
            + "\nWithdraw one your work made unnecessary, or update one whose details changed. "
              "Never answer one: that is the person's.")


__all__ = ["FIELDS", "OWN", "PAGE", "Refused", "listing_words", "open_own", "overrides",
           "put_back", "reopen", "update", "withdraw"]
