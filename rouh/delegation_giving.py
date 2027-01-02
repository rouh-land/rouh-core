"""Giving a trusted contact authority, and taking it back.

The contact as the owner says them (`find_contact`), `grant`, `revoke`, one row of the
contact's page set to a level (`set_on`), and the one thing Rouh does by itself: keeping a
promise the owner approved (`extend`)."""
from __future__ import annotations

from .delegation_grants import (
    LEVEL_OF, POWER_OF, _grants_of, _is_step, _kind_of, _target_of, _task_of, name_of_row, rows)
from .delegation_kinds import KINDS, POWERS, Refused, _tree
from .delegation_record import log_act
from .wording import w as _w


def _contact(user_id, org_id, contact_id):
    from . import trusted

    return trusted.TrustStore().get(str(user_id), str(org_id), contact_id)


def find_contact(user_id, org_id, said):
    """A trusted contact by their id, name or one of their addresses."""
    from . import trusted

    said = str(said or "").strip()
    if not said:
        return None
    every = trusted.TrustStore().all(str(user_id), str(org_id))
    if said.isdigit():
        hit = next((c for c in every if str(c.id) == said), None)
        if hit is not None:
            return hit
    low = said.lower()
    hit = next((c for c in every if low in [a.lower() for a in c.addresses]), None)
    if hit is not None:
        return hit
    named = [c for c in every if low == c.name.lower()] or \
        [c for c in every if low in c.name.lower()] or \
        [c for c in every if any(w and w in c.name.lower().split() for w in low.split())]
    return named[0] if len(named) == 1 else None


#: Said after a grant or revoke something scheduled made on the person's stored words, so its
#: line on the contact's page and in the record says it was not a press of theirs just then.
_BY_CLOCKWORK = {"clockwork": " Done by Clockwork, on your own words stored with it."}

#: What each level lets them do, as a grant says it.
_POWER_SAID = {"decide": "authority to decide for", "edit": "editing of", "read": "reading of"}


def grant(who, contact_id, kind: str, ref, *, power: str = "decide", pending: str | None = "",
          by: str = "owner", channel: str = "settings", words: str = ""):
    """Give a trusted contact a level on one goal, quest, task or step: decide (the default),
    edit or read. It is a record of the one permission (`rouh/task_access.py`), the same one the
    Share panel and the contact's page write, and it reaches what is under it and, for a quest,
    the goals it names. The owner's alone (`extend` is the promise Rouh keeps). Answers the
    `Grant`. `words` are his own that asked for it, when it came through Rouh's `delegate` tool,
    kept on the act; `channel` "clockwork" is something scheduled doing it on his stored words.

    A step is granted on its own, with what is under it, and not the task it is in: they
    decide its decisions and read its folder, its notes and pages, and nothing else of the
    task."""
    from . import quests, task_access

    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        raise Refused(_w("A grant is over a goal, a quest, a task or a step."))
    power = power if power in POWERS else "decide"
    contact = _contact(who.user_id, who.org_id, contact_id)
    if contact is None:
        raise Refused("That trusted contact is not one of yours.")
    if not contact.trusted:
        raise Refused(f"{contact.name} is switched off. Trust them first.")
    if kind == "task":
        # A step named as a task is granted as the step it is. Never the other way: a task
        # named as a step is refused, because granting it would reach more than was asked.
        found = _task_of(str(ref or "").strip().lstrip("#"))
        if found is not None and _is_step(found):
            kind = "step"
    target, number, title = _target_of(kind, ref, who)
    ident = target
    if kind == "quest":
        q = quests.get(who, target)
        ident = getattr(q, "task_id", "") if q is not None else ""
        if not ident:
            raise Refused(f"Quest {number}{_w(" has no task to give anybody.")}")
    try:
        task_access.set_level(who, contact, ident, LEVEL_OF[power],
                              pending=None if pending is None else
                              " ".join(str(pending or "").split())[:600],
                              granted_by="rouh" if by == "rouh" else "owner")
    except ValueError as exc:
        raise Refused(str(exc)) from None
    row = next((g for g in _grants_of(who.user_id, who.org_id, contact) if g.task_id == ident),
               None)
    if row is None:
        raise Refused("It could not be given: the record was not there afterwards.")
    log_act(who.user_id, who.org_id, contact, "extend" if by == "rouh" else "grant",
            grant=row, target_kind=row.kind, target=row.target, number=row.number,
            title=row.title,
            said=(f"{'Rouh extended' if by == 'rouh' else 'You gave'} {contact.name} "
                  f"{_POWER_SAID[power]} {name_of_row(row)}." + _BY_CLOCKWORK.get(channel, "")),
            channel=channel, words=words)
    return row


def _grant_row(who, token):
    """The record a grant id names, with the contact it is for, or (None, None)."""
    from .models import PageGuest
    from . import trusted

    p = PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                 token=str(token or "")).first()
    if p is None or not p.rel.startswith("_task/"):
        return None, None
    for c in trusted.TrustStore().all(str(who.user_id), str(who.org_id)):
        if p.email in [a.lower() for a in c.addresses]:
            got = next((g for g in _grants_of(who.user_id, who.org_id, c) if g.id == p.token),
                       None)
            return got, c
    return None, None


def revoke(who, delegation_id, *, channel: str = "settings", words: str = "") -> str:
    """Take a grant back, at once: its record goes. What a record above it gives still holds,
    and the sentence says so."""
    from . import task_access

    row, contact = _grant_row(who, delegation_id)
    if row is None:
        raise Refused("That grant is not there any more.")
    try:
        left = task_access.set_level(who, contact, row.task_id, task_access.NONE)
    except ValueError:
        from . import sharing

        sharing.Guests().remove(who, row.id)
        left = ""
    said = (f"{contact.name if contact else 'They'} no longer "
            f"{'decides for' if row.power == 'decide' else 'edits' if row.power == 'edit' else 'reads'}"
            f" {name_of_row(row)} by this grant."
            + (" " + left.split(", and ", 1)[1][:1].upper() + left.split(", and ", 1)[1][1:]
               if ", and they still" in left else "")
            + _BY_CLOCKWORK.get(channel, ""))
    log_act(who.user_id, who.org_id, contact, "revoke", grant=row, target_kind=row.kind,
            target=row.target, number=row.number, title=row.title, said=said, channel=channel,
            words=words)
    return said


def set_on(who, contact_id, ident: str, level: str, *, channel: str = "settings") -> str:
    """One row of a contact's page set to a level - "view", "edit" or "decide" - or to none
    (""), as the one control there says it: a record of the one permission made, turned or taken
    away, through `grant` and `revoke`, so the record of acts keeps it. A promise on the record
    stays. The sentence of what it is now; Refused says why it could not be."""
    from . import task_access

    contact = _contact(who.user_id, who.org_id, contact_id)
    if contact is None:
        raise Refused("That trusted contact is not one of yours.")
    level = str(level or "").strip().lower()
    if level in ("none", "read"):
        level = {"none": "", "read": "view"}[level]
    if level not in ("", "view", "edit", "decide"):
        raise Refused("A level is none, read, edit or decide.")
    if not level:
        row = next((g for g in _grants_of(who.user_id, who.org_id, contact)
                    if g.task_id == ident), None)
        if row is not None:
            return revoke(who, row.id, channel=channel)
        # Nothing of its own: a task they asked for is theirs by that, and is taken back.
        try:
            return task_access.set_level(who, contact, ident, task_access.NONE)
        except ValueError as exc:
            raise Refused(str(exc)) from None
    tree = _tree()
    if tree is None or ident not in tree.rows:
        raise Refused(_w("That is not one of your tasks."))
    kind, target = _kind_of(tree, task_access._root(), ident, who)
    row = grant(who, contact_id, kind, f"record:{target}" if kind == "quest" else ident,
                power=POWER_OF[level], pending=None, channel=channel)
    return (f"{contact.name} " + {"decide": "decides for", "edit": "may edit",
                                  "read": "may read"}[row.power] + f" {name_of_row(row)}.")


def set_pending(who, delegation_id, words: str) -> None:
    from .models import PageGuest

    PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                             token=str(delegation_id or ""), rel__startswith="_task/").update(
        pending=" ".join(str(words or "").split())[:600])


def promises(user_id, org_id, contact_id=None) -> list:
    return [d for d in rows(user_id, org_id, contact_id) if d.pending]


def extend(who, contact_said, *, goals=(), quests=()) -> list[str]:
    """Keep a promise the owner approved: authority over the goals and quests named, for a
    contact who holds one (`PageGuest.pending`). Only goals and quests, only ones made after
    the promise was. Answers one sentence for each."""
    from . import quests as quest_mod
    from .models import Task

    contact = find_contact(who.user_id, who.org_id, contact_said)
    if contact is None:
        raise Refused("Which trusted contact? Give their name as on Trusted contacts.")
    held = promises(who.user_id, who.org_id, contact.id)
    if not held:
        raise Refused(f"{contact.name} holds no promise of authority to extend. Only ‹owner› "
                      "grants new authority.")
    since = min(d.created_at for d in held)
    out = []
    for kind, refs in (("goal", goals or ()), ("quest", quests or ())):
        for ref in refs:
            try:
                target, number, _title = _target_of(kind, ref, who)
                if kind == "goal":
                    made = Task.objects.filter(id=target).values_list("created_at", flat=True)
                    made_at = float(made[0] or 0) if made else 0.0
                else:
                    q = quest_mod.get(who, target)
                    made_at = float(getattr(q, "created_at", 0) or 0)
                if made_at and made_at < since:
                    raise Refused(f"{kind} {number} was made before the promise, so it is not "
                                  "what it promised; only ‹owner› can grant it.")
                grant(who, contact.id, kind, f"record:{target}" if kind == "quest"
                      else number or target, by="rouh", channel="rouh")
                out.append(f"{contact.name} now decides for {kind} {number}.")
            except Refused as exc:
                out.append(f"Not {kind} {ref}: {exc}")
    return out
