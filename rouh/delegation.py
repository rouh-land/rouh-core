"""May decide for: a trusted contact's authority over a goal, a quest or a task (`DELEGATION.md`).

Petar, 9 October 2026, by voice: "You do the research, she asks for more research if needed,
she makes the decisions, approves goal steps and modifies plan and quest. If needed plan
modification to yourself with extra permissions that can be assigned to trusted contacts,
assign to [her]." So any trusted contact can be given, by the owner alone, the authority to
decide for them over named pieces of work, and nothing else.

Four rules hold everything here:

- **A grant is explicit, by object, and the owner's.** `grant` and `revoke` are his press in
  Settings or his own words to Rouh (`tools.ToolRegistry._delegate`). The one thing Rouh
  does by itself is keep a promise he approved (`extend`): a grant's `pending` words name
  work not made yet, and once it is, Rouh extends the grant to it, and only to goals and
  quests made after the promise was.
- **Every check is made at the moment of acting.** `Scope.of` reads the rows as they are,
  so a revoke, a contact switched off or an address taken off stops the next action.
- **Some things are never theirs** (`NEVER`): money, deleting, publishing and sharing,
  sending or committing the owner to anybody, and Rouh's own code, rules and permissions.
  What falls there becomes the owner's, with their recommendation and their words on it
  (`hold_for_owner`).
- **Everything is written down, with their exact words** (`models.DelegateAct`), and the
  owner can undo it (`undo`).

They act by email through their case (`rouh/mail_cases.py`), with the case tool
`delegate_act` (`act`), which checks who sent it and that the words are theirs every time.

Who decides what now, the email that tells them, and what the pages and Rouh's own prompts say
of it are here. The other parts are modules of their own, and every name anything else reads
stays reachable here: what a grant may be over and what is never theirs (`delegation_kinds.py`),
the grants held (`delegation_grants.py`), given and taken back (`delegation_giving.py`) and what
they reach (`delegation_scope.py`), an act checked and written down (`delegation_acting.py`,
`delegation_actions.py`, `delegation_record.py`) and put back (`delegation_undo.py`), the words
of the email (`delegation_brief.py`), and what a case's turn is told (`delegation_words.py`).
"""
from __future__ import annotations

import asyncio
import logging

from . import owner as owners
from .delegation_acting import _commits, done_in_case, hold_for_owner  # noqa: F401
from .delegation_actions import act
from .delegation_brief import brief_address, brief_text
from .delegation_giving import (  # noqa: F401
    _contact, extend, find_contact, grant, promises, revoke, set_on)
from .delegation_grants import code_of_row, listing, name_of_row, rows  # noqa: F401
from .delegation_kinds import (  # noqa: F401
    DECISION_SOURCES, KINDS, NEVER, NEVER_ACTS, Refused, _Who, _models, _norm, _tree,
    words_are_theirs)
from .delegation_record import (  # noqa: F401
    BOOKKEEPING, _act_dict, _with_work, acts, acts_of, digest, log_act)
from .delegation_scope import Scope, covers_decision, never_for_decision
from .delegation_undo import undo
from .delegation_words import case_paragraph, case_tools  # noqa: F401

log = logging.getLogger("rouh.delegation")


def deciders(user_id, org_id) -> list[Scope]:
    """Every contact who decides something now, with their scope: for the desk and the pages.

    Kept until a table it is worked out from is written to (`rouh/kept_reads.py`): it works out
    every task's access for each delegate, about 0.35 s, and was worked out again under every
    reading of the Decisions page, Goals and the list of chats (20 December 2026)."""
    from . import kept_reads

    return kept_reads.kept(("deciders", str(user_id), str(org_id)), _decider_tables(),
                           lambda: _deciders(user_id, org_id))


def deciders_lately(user_id, org_id) -> list[Scope]:
    """`deciders` for a list that only marks what waits on whom (Chats, `rouh/chathome.py`), and never
    waits for it to be worked out again because some task was written to: a change to who was given
    what is seen within a couple of seconds, and a task moved, made or filed under what they decide
    within a minute or so."""
    from . import kept_reads, objects, taskmeta
    from .models import PageGuest
    from .models.trust import Grant, TrustedAddress, TrustedContact

    def make() -> list[Scope]:
        # Every task and meta from one read each, as `decisions.delegated` does.
        with objects.read_once(), taskmeta.read_once():
            return _deciders(user_id, org_id)

    return kept_reads.kept_behind(
        ("deciders lately", str(user_id), str(org_id)),
        kept_reads.tables_of(PageGuest, TrustedContact, TrustedAddress, Grant), make)


def deciders_ready() -> None:
    """`deciders_lately` worked out as Rouh starts, for each owner with a delegate, so the first list of
    chats after an update does not wait for it."""
    from .models import PageGuest

    # bounded: one row an owner with a delegate
    for user_id, org_id in (PageGuest.objects.filter(role="decide", rel__startswith="_task/")
                            .values_list("user_id", "org_id").distinct()):
        deciders_lately(user_id, org_id)


def _decider_tables() -> tuple[str, ...]:
    """Every table a delegate's scope is worked out from: who was given what, the contacts and
    their addresses, the grants, the tasks with their metas, projects, links, and the quests."""
    from . import kept_reads
    from .models import LongWork, PageGuest
    from .models.objects import Link, ObjectRow, Project, Task
    from .models.trust import Grant, TrustedAddress, TrustedContact

    return kept_reads.tables_of(PageGuest, TrustedContact, TrustedAddress, Grant, Task, Project,
                                Link, ObjectRow, LongWork)


def _deciders(user_id, org_id) -> list[Scope]:
    from . import trusted

    from .models import PageGuest

    emails = set(PageGuest.objects.filter(user_id=str(user_id), org_id=str(org_id),
                                          role="decide", rel__startswith="_task/")
                 .values_list("email", flat=True))
    if not emails:
        return []
    store = trusted.TrustStore()
    contacts = {}
    for e in sorted(emails):
        c = store.trusted_for(str(user_id), str(org_id), e)
        if c is not None:
            contacts[c.id] = c
    tree = _tree()
    out = []
    for cid in sorted(contacts):
        scope = Scope.of(user_id, org_id, contacts[cid], tree=tree)
        if scope.decides():
            out.append(scope)
    return out


def decider_of(row, scopes: list[Scope] | None = None):
    """The contact who decides this decision, when one does and it is not gated, else None."""
    if row.source not in DECISION_SOURCES or never_for_decision(row):
        return None
    for scope in scopes if scopes is not None else deciders(row.user_id, row.org_id):
        if covers_decision(scope, row):
            return scope.contact
    return None


def briefed_decisions(user_id, org_id, ids) -> set[int]:
    """Which of these decisions were emailed to the person who decides them."""
    m = _models()
    ids = [int(i) for i in ids or [] if i is not None]
    return set(m.DelegateAct.objects.filter(user_id=str(user_id), org_id=str(org_id),
                                            act="briefed", decision_id__in=ids)
               .values_list("decision_id", flat=True)) if ids else set()


def notes_on_decisions(user_id, org_id, ids) -> dict[int, list[dict]]:
    """What delegates said about decisions they could not make: their recommendation and
    words, drawn on the card."""
    m = _models()
    out: dict[int, list[dict]] = {}
    ids = [int(i) for i in ids or [] if i is not None]
    if not ids:
        return out
    for a in m.DelegateAct.objects.filter(user_id=str(user_id), org_id=str(org_id),
                                          decision_id__in=ids,
                                          outcome__in=("for_owner", "for_petar")) \
            .order_by("at"):
        out.setdefault(int(a.decision_id), []).append(
            {"name": a.contact_name, "words": a.words, "said": a.said, "at": a.at,
             "why": a.why})
    return out


def on_work(user_id, org_id, *, goal_id: str = "", quest_id: str = "") -> dict:
    """Who decides for a goal or quest, and what they did there, for its page."""
    scopes = deciders(user_id, org_id)
    names = [s.contact.name for s in scopes
             if (goal_id and s.covers_task(goal_id)) or (quest_id and s.covers_quest(quest_id))]
    done = []
    if goal_id:
        done += acts(user_id, org_id, target_kind="goal", target=goal_id, most=20)
    if quest_id:
        done += acts(user_id, org_id, target_kind="quest", target=str(quest_id), most=20)
    return {"deciders": names, "acts": sorted(done, key=lambda d: -d["at"])[:20]}


# --- the briefs they are sent -------------------------------------------------------------


def _briefed(user_id, org_id, contact_id) -> set[int]:
    m = _models()
    return set(m.DelegateAct.objects.filter(user_id=str(user_id), org_id=str(org_id),
                                            contact_id=int(contact_id), act="briefed")
               .values_list("decision_id", flat=True))


async def brief_delegates(who, send) -> int:
    """Email each delegate the decisions newly waiting on them, once each, and say how many
    went. `send(address, subject, body)` is Rouh's own mailbox; nothing goes when it is None."""
    from . import decisions as dmod
    from .models import Decision

    if send is None:
        return 0
    scopes = await asyncio.to_thread(deciders, who.user_id, who.org_id)
    if not scopes:
        return 0
    open_rows = await asyncio.to_thread(lambda: list(Decision.objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id), status__in=dmod.WAITING,
        source__in=DECISION_SOURCES)))
    went = 0
    for scope in scopes:
        c = scope.contact
        told = await asyncio.to_thread(_briefed, who.user_id, who.org_id, c.id)
        fresh = [r for r in open_rows if r.id not in told and covers_decision(scope, r)
                 and not never_for_decision(r)]
        if not fresh or not c.addresses:
            continue
        address = await asyncio.to_thread(brief_address, who.user_id, who.org_id, c)
        subject, body = brief_text(c, fresh)
        # The letter leaves Rouh here: the owner's marks are filled in for whose decisions
        # these are.
        subject, body = owners.say(subject, who), owners.say(body, who)
        try:
            await send(address, subject, body)
        except Exception as exc:  # noqa: BLE001 - tried again on the next pass
            log.warning("the decision brief to %s could not be sent: %s", c.name, exc)
            continue
        for r in fresh:
            await asyncio.to_thread(
                log_act, who.user_id, who.org_id, c, "briefed", target_kind="decision",
                target=str(r.id), title=r.question[:200], decision=r, channel="email",
                said=f"Rouh emailed {c.name} {dmod.name_of(r)} to decide, at {address}.")
            await asyncio.to_thread(dmod.told, r.id, f"emailed to {c.name}, who decides it")
        went += len(fresh)
    return went


def model_block(user_id, org_id) -> str:
    """Who decides what now, for Rouh's own prompt: empty when nobody does."""
    try:
        scopes = deciders(user_id, org_id)
        held = promises(user_id, org_id)
    except Exception:
        log.exception("who decides what could not be read for the prompt")
        return ""
    lines = [f"- {s.contact.name} decides for {s.words()}." for s in scopes]
    for d in held:
        c = _contact(user_id, org_id, d.contact_id)
        if c is not None:
            lines.append(f"- Promised to {c.name}, once made: {d.pending} When you make it, "
                         f"extend it with delegate {{\"action\": \"extend\", \"contact\": "
                         f"\"{c.name}\", \"goals\": [...], \"quests\": [...]}}.")
    return "\n".join(lines)


def work_line(user_id, org_id, *, task_id: str = "", quest_id: str = "") -> str:
    """One paragraph for a goal step's run or a quest's beat, when somebody decides for it."""
    try:
        scopes = deciders(user_id, org_id)
    except Exception:
        log.exception("who decides for a piece of work could not be read")
        return ""
    names = [s.contact.name for s in scopes
             if (task_id and s.covers_task(task_id)) or (quest_id and s.covers_quest(quest_id))]
    if not names:
        return ""
    who = " and ".join(names)
    return (f"{who} decides for this work, by ‹owner›'s grant: a decision or an approval you "
            f"leave for the person here goes to {who}, by email, and not to ‹owner›. Write it as "
            f"you would for ‹him›, warmly and professionally. Never leave {who} anything that "
            "spends money, sends anything on ‹owner›'s behalf, publishes, or commits ‹owner› or "
            "‹company› to anybody (signing, filing, registering, applying, paying): those stay "
            "‹owner›'s, and you only prepare them.")


# --- whom Rouh writes to about the work ----------------------------------------------------


def people_of_quest(user_id, org_id, quest_id) -> list[tuple[object, list[str]]]:
    """The trusted contacts, switched on, who decide for or edit this quest - its task, or a
    goal it names - each with their ticked addresses: the people Rouh works with on it.

    Petar, 23 October 2026, after a beat on a delegate's quest queued for his yes an email to her
    of the timeline she had asked for herself: "she should have been able to make decisions
    on the stuff she is working on". Sending, in what stays his (`NEVER`), is sending to
    somebody else or in his name. Rouh writing from its own inbox to the person the work was
    given to, about that work, is working with them, and needs nobody's yes
    (`heartbeat._mail_refusal`)."""
    from . import quests, task_access, trusted

    from .models import PageGuest

    work = quests.by_id(str(user_id), str(org_id), quest_id)
    task_id = str(getattr(work, "task_id", "") or "")
    if not task_id:
        return []
    emails = set(PageGuest.objects.filter(
        user_id=str(user_id), org_id=str(org_id), role__in=(task_access.EDIT, task_access.DECIDE),
        rel__startswith="_task/").values_list("email", flat=True))
    store, root = task_access._store(), task_access._root()
    if not emails or store is None or not root:
        return []
    owner, tree, mails = _Who(str(user_id), str(org_id)), _tree(), trusted.TrustStore()
    contacts: dict = {}
    for e in sorted(emails):
        c = mails.trusted_for(str(user_id), str(org_id), e)
        if c is not None and getattr(c, "trusted", False) and c.addresses:
            contacts[c.id] = c
    out = []
    for cid in sorted(contacts):
        c = contacts[cid]
        access = task_access.Access(store, root, c, owner, tree=tree)
        levels = access.levels()
        ids = [task_id, *access.links()[0].get(task_id, ())]
        if any(task_access.at_least(levels.get(i, ""), task_access.EDIT) for i in ids):
            out.append((c, [a.lower() for a in c.addresses]))
    return out


def quest_people_line(user_id, org_id, quest_id) -> str:
    """What a beat on a quest is told about writing to the people it works with on it, or ""."""
    try:
        people = people_of_quest(user_id, org_id, quest_id)
    except Exception:
        log.exception("the people of quest %s could not be read", quest_id)
        return ""
    if not people:
        return ""
    names = "; ".join(f"{c.name} ({', '.join(a)})" for c, a in people)
    return ("PEOPLE YOU WORK WITH ON IT, by ‹owner›'s grant: " + names + ". Write to them "
            "yourself, with send_mail from Rouh's own inbox (inbox \"rouh\"), about this work: "
            "deliver what they asked for, ask for their decisions, remind them as the plan "
            "allows, and answer their mail. That is working with them, not sending in ‹owner›'s "
            "name, and needs nobody's yes, so never queue it with heartbeat_ask. Keep to the "
            "quest's own rules on when and how often. Never write as ‹owner›, never promise or "
            "commit ‹owner› or ‹company› to anything, and mail to anybody else still needs "
            "‹his› yes.")


def _deciding_owners() -> set:
    """Every owner somebody decides for, as (user id, organisation id)."""
    from .models import PageGuest

    return set(PageGuest.objects.filter(role="decide", rel__startswith="_task/")
               .values_list("user_id", "org_id"))


def on_work_any(*, goal_id: str = "", quest_id: str = "") -> dict:
    """`on_work` for whoever's workspace this is: the goal's page has no person to ask."""
    m = _models()
    owners = set(m.DelegateAct.objects.filter(target=str(goal_id or quest_id))
                 .values_list("user_id", "org_id")) | _deciding_owners()
    out = {"deciders": [], "acts": []}
    for u, o in sorted(owners):
        got = on_work(u, o, goal_id=goal_id, quest_id=quest_id)
        out["deciders"] += got["deciders"]
        out["acts"] += got["acts"]
    out["acts"].sort(key=lambda d: -d["at"])
    return out


def _goal_acts(user_id, org_id, goal_ids, *, most: int = 20) -> dict[str, list[dict]]:
    """`acts(user_id, org_id, target_kind="goal", target=g, most=most)` for every goal at once,
    by goal id: one query, and the work they were done in named once (`_with_work`, which reads
    every grant), rather than both once a goal (29 November 2026)."""
    m = _models()
    q = (m.DelegateAct.objects.filter(user_id=str(user_id), org_id=str(org_id), target_kind="goal",
                                      target__in=[str(g) for g in goal_ids])
         .exclude(act__in=BOOKKEEPING).exclude(act__in=("grant", "extend", "revoke", "undo")))
    by: dict[str, list[dict]] = {}
    for a in q.order_by("-at", "-id"):
        kept = by.setdefault(str(a.target), [])
        if len(kept) < most:
            kept.append(_act_dict(a))
    every = [d for kept in by.values() for d in kept]
    if every:
        _with_work(user_id, org_id, every)
    return by


def on_work_many(goal_ids) -> dict[str, dict]:
    """`on_work_any` for many goals at once, by goal id: the goals listing asked it once a goal,
    two queries each even when nobody decides for anybody (29 November 2026). Here the acts'
    owners are one query and the owners somebody decides for one more, and each owner's
    deciders are read once for all the goals."""
    ids = [str(g) for g in goal_ids if g]
    if not ids:
        return {}
    m = _models()
    by_goal: dict[str, set] = {g: set() for g in ids}
    for target, u, o in (m.DelegateAct.objects.filter(target__in=ids)
                         .values_list("target", "user_id", "org_id")):
        by_goal.setdefault(target, set()).add((u, o))
    deciding = _deciding_owners()
    scopes_of: dict = {}
    acts_of: dict = {}
    out = {}
    for goal_id in ids:
        names, done = [], []
        for u, o in sorted(by_goal.get(goal_id, set()) | deciding):
            if (u, o) not in scopes_of:
                scopes_of[(u, o)] = deciders(u, o)
                acts_of[(u, o)] = _goal_acts(u, o, ids, most=20)
            names += [s.contact.name for s in scopes_of[(u, o)] if s.covers_task(goal_id)]
            done += sorted(acts_of[(u, o)].get(goal_id, []), key=lambda d: -d["at"])[:20]
        done.sort(key=lambda d: -d["at"])
        out[goal_id] = {"deciders": names, "acts": done}
    return out


def work_line_any(*, task_id: str = "", quest_id: str = "") -> str:
    """`work_line` for whoever's workspace this is: every person with a grant out."""
    try:
        owners = _deciding_owners()
    except Exception:
        log.exception("who decides for a piece of work could not be read")
        return ""
    return " ".join(x for x in (work_line(u, o, task_id=task_id, quest_id=quest_id)
                                for u, o in sorted(owners)) if x)


__all__ = ["KINDS", "NEVER", "Refused", "Scope", "act", "acts", "brief_delegates",
           "covers_decision", "decider_of", "deciders", "digest", "extend", "grant",
           "hold_for_owner", "listing", "model_block", "never_for_decision", "on_work",
           "people_of_quest", "quest_people_line", "revoke", "undo", "words_are_theirs",
           "work_line"]
