"""What a case's turn is told of its contact's authority: the tools a grant adds, and in words."""
from __future__ import annotations

import logging

from .delegation_kinds import NEVER
from .delegation_scope import Scope

log = logging.getLogger("rouh.delegation")


def case_tools(who, contact) -> tuple[str, ...]:
    """The tools a case's turn adds for a contact with a grant: acting on it, and reading
    what it covers."""
    try:
        scope = Scope.of(who.user_id, who.org_id, contact)
    except Exception:
        log.exception("the grants of %s could not be read", getattr(contact, "name", "?"))
        return ()
    out: tuple[str, ...] = ()
    if scope.decides():
        out += ("delegate_act",)
    if "read_granted_tasks" not in contact.tools() and (scope.read_ids or _pages_shared(who, contact)):
        out += ("read_granted_tasks",)
    return out


def _pages_shared(who, contact) -> bool:
    """Whether a page is shared with this contact by itself: what they may read is read in their chat too."""
    from . import task_access

    try:
        access = task_access.access_for(who, contact)
        return bool(access is not None and access.pages)
    except Exception:  # noqa: BLE001 - nothing is offered that is not known
        log.exception("the pages shared with %s could not be read", getattr(contact, "name", "?"))
        return False


def case_paragraph(who, contact, owner: str = "‹owner›") -> str:
    """What a case's reading is told about a contact's authority, or "" for none."""
    try:
        scope = Scope.of(who.user_id, who.org_id, contact)
    except Exception:
        log.exception("the grants of %s could not be read", getattr(contact, "name", "?"))
        return ""
    if not scope.decides():
        # What they may read or edit is said with every task's level (`mail_cases.tasks_said`).
        return ""
    name = contact.name
    return "\n".join([
        f"- may decide for (authority {owner} gave them): {scope.words()}. Inside it {name} "
        f"decides as {owner} would: answers its decisions, completes, approves or rejects its "
        "steps, changes its plan and deadline, edits, pauses and resumes its quest and asks "
        "for a beat, and asks for more research. When this message decides any of that, "
        "carry it out now, in this turn, with delegate_act (action list first, then one call "
        "per thing, each with their own words copied exactly), then report done with a reply "
        f"that confirms exactly what was done, warmly and professionally, as Rouh, {owner}'s "
        "assistant. A request for research is delegate_act research, not needs_work.",
        f"  Never theirs, even there, and held for {owner} with their recommendation by "
        "delegate_act itself: " + "; ".join(NEVER.values()) + ". Say in the reply that "
        f"those are {owner}'s and that ‹he› has their recommendation. If delegate_act says it "
        "could not be sure who sent it, do nothing and ask them to write from their own "
        "address.",
    ])
