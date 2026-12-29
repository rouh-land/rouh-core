"""Whose words a turn answers, and what a turn for somebody other than the owner may reach.

Petar, 29 December 2026: "Close the gap for telegram reading comments. And think about not closing
this specific gap but also other similar gaps." A contact's chat had been answered by the owner's own
Claude Code session, which has a shell and every file of the workspace: the tool list of
`mail_turn` was held only for the tools of Rouh's registry, and the session's own were not among them.
So the question "is this turn somebody else's?" is asked in one place, here, and everything that hands a
turn something of the owner's asks it:

- **Which engine answers** (`claude_code_chats.applies`, `freechat`, `brain`): never one with tools of its
  own. Rouh's own loop answers, whose every tool goes through the registry. With no key for it, the turn
  fails and says so; it is never put on the owner's plan instead.
- **What it is told** (`brain_system`): only the positions in `TOLD`. The owner's goals, place, other
  chats, meetings, memory, open page and tasks are left out, and a block added tomorrow is left out too.
- **What it remembers** (`memory_messages.history`): that person's own messages and Rouh's answers to
  them (`their_entries`), never the owner's half of the same chat.
- **Which tools it has** (`mail_turn.MailTurn.may_use`): only those in `HELD`, each with what holds it to
  what is theirs. A tool no line here describes is refused, whatever a list, a grant or a capability says.
- **What those tools read**: the mail they are on (`may_read_mail`), the calendars given to them
  (`calendars`), their own contact (`own_contact`), the jobs of their own messages (`own_jobs`), the
  tasks and pages shared with them (`trusted.Grants`, `task_access.Access`).

`rouh/selfcheck/own_reach.py` walks every tool, engine and block, and fails when one is reachable here
with nothing said of it. The owner's own turns are never touched: `somebody_elses` is False for them.
"""
from __future__ import annotations

import json
import logging
import re
from email.utils import getaddresses

log = logging.getLogger("rouh.turn_reach")

#: The positions of the prompt's live context (`brain_system`) somebody else's turn is told: what is turned
#: off in the chat. Everything else there is the owner's own.
TOLD = frozenset({32})

#: Every tool a turn for somebody else may have, with what holds it to what is theirs. Being here gives
#: nothing: `mail_turn` still decides which of them a turn is offered. Not being here refuses it.
HELD: dict[str, str] = {
    # Public, or Rouh's own code.
    "web_search": "public web pages",
    "web_fetch": "public web pages",
    "eu_trade_mark": "a public register",
    "read_capability": "Rouh's own code, nothing of the owner's",
    # Read, and held to what is theirs.
    "read_mail": "the mail they are on (may_read_mail), or the inbox grant they hold",
    "read_mail_attachment": "the mail they are on (may_read_mail), or the inbox grant they hold",
    "read_recent_mail": "the mail they are on (may_read_mail), or the inbox grant they hold",
    "list_calendars": "the calendars given to them (calendars)",
    "list_calendar_events": "the calendars given to them (calendars)",
    "read_calendar_event": "the calendars given to them (calendars)",
    "search_contacts": "their own contact (own_contact)",
    "show_contact": "their own contact (own_contact)",
    "check_tasks": "the jobs started for their own messages (own_jobs)",
    "look_at_task": "the jobs started for their own messages (own_jobs)",
    "read_granted_tasks": "the tasks and pages shared with them (trusted.Grants)",
    "shared_page_comments": "the pages shared with them (shared_comments.Reach)",
    "find_for_them": "what everybody reading the answer may see (slack_team)",
    # Written, and held to what is theirs.
    "update_contact_profile": "the research on their own contact (apple_contacts.note)",
    "show_on_screen": "a card on the owner's own screen; nothing goes back",
    "case_report": "the report of their own message (mail_cases)",
    "share_granted_page": "a page of a task shared with them, to their own address (trusted.Grants)",
    "shared_task": "a task they may edit, or one made shared with them (task_access)",
    "remember_for_contact": "notes marked as theirs, under the Memory grant",
    "clockwork_for_contact": "their own Clockwork items, under the Clockwork grant",
    "delegate_act": "what the owner gave them authority over (delegation.Scope)",
    "create_calendar_event": "the calendars given to them (MailTurn.calendars)",
    "update_calendar_event": "the calendars given to them (MailTurn.calendars)",
    "assistant_job": "a job that waits for the owner's approval, then runs in the box",
    "make_picture": "a new picture, from no picture of the owner's (own_picture)",
    "change_picture": "a picture made for them (own_picture)",
}


def current():
    """The turn that answers somebody else's message (`mail_turn.MailTurn`), or None."""
    from . import mail_turn

    turn = mail_turn.now()
    return turn if turn is not None and not turn.from_owner else None


def somebody_elses() -> bool:
    """Whether the words this turn answers are anybody's but the owner's: a contact's or a stranger's
    message on any channel, a contact's Clockwork item, or a guest's on a shared page."""
    from . import senders

    return current() is not None or senders.guest() is not None


def held(name: str) -> bool:
    """Whether a turn for somebody else may have this tool at all: only one `HELD` describes, or one whose
    hard limit the owner approves ask by ask (`mail_turn.EFFECTS`)."""
    from . import mail_turn

    return name in HELD or name in mail_turn.EFFECTS


def _contact(turn):
    from . import trusted

    if not turn.trusted_id:
        return None
    return trusted.TrustStore().get(turn.user_id, turn.org_id, turn.trusted_id)


def said(owner: str) -> str:
    """What a contact's turn is told of what it can reach, so it offers them nothing this chat cannot do."""
    return (f"What this chat can read and change for them, held by Rouh's code: the tasks and pages of {owner}'s "
            "shared with them (read_granted_tasks), a task they may edit, mail they wrote or were sent, their own "
            f"contact, the jobs of their own messages, and a calendar of {owner}'s only when one is given to them. "
            "Never offer or promise anything beyond that. When they want something kept in a task or page they may "
            f"only read, or something that is not shared with them, say plainly that it needs {owner}, and report "
            "it as an ask.")


# --- the chat ---------------------------------------------------------------------------------


def their_entries(history: list) -> list:
    """Of a chat's messages, only this person's own messages to Rouh and what Rouh did with them.

    A case's turn runs in a chat the owner talks in too. An entry is theirs when its case is
    (`case_lines`); on Slack, where others read the answer, only when it is the same thread. A run of
    their own Clockwork items is theirs as well. Anything not known to be theirs is left out."""
    from . import case_lines, mail_turn, reminders, turnmarks

    turn = current()
    if turn is None or not history:
        return []
    out: list = []
    spans = case_lines.entries(history)
    cases = case_lines._cases_for([note for _a, _b, note in spans]) if spans else {}  # noqa: SLF001
    in_public = bool(turn.withheld) and mail_turn.SLACK_WITHHELD <= turn.withheld
    keep: list[tuple[int, int]] = []
    for a, b, note in spans:
        case = cases.get(case_lines._digest(note))  # noqa: SLF001
        if case is None:
            continue
        theirs = str(case.get("contact_id") or 0) == str(turn.trusted_id) if turn.trusted_id else (
            bool(turn.sender) and not case.get("contact_id") and case.get("sender") == turn.sender)
        if theirs and (not in_public or (turn.thread_id and case.get("thread_id") == turn.thread_id)):
            keep.append((a, b))
    if turn.message_id.startswith("clockwork:"):
        contact = _contact(turn)
        mark = f"this was scheduled for {contact.name}, a trusted contact" if contact is not None else ""
        for i, message in enumerate(history):
            note = case_lines._note_text(message)  # noqa: SLF001
            if not mark or not note[len(turnmarks.NOTE):].lstrip().startswith(reminders.SCHEDULED) \
                    or mark not in note[:600]:
                continue
            end = i + 1
            while end < len(history) and not case_lines._starts_turn(history[end]):  # noqa: SLF001
                end += 1
            keep.append((i, end))
    for a, b in sorted(keep):
        out += history[a:b]
    return out


# --- mail in Rouh's own inbox -------------------------------------------------------------------


def _emails(turn) -> set[str]:
    from . import sharing

    contact = _contact(turn)
    found = {turn.sender, *((contact.addresses or ()) if contact is not None else ())}
    return {sharing.clean_email(a) for a in found} - {""}


def mail_query(query: str) -> str:
    """A search of Rouh's own inbox, narrowed to the mail this person is on; as it was for the owner."""
    turn = current()
    if turn is None:
        return query
    who = " ".join(f"{field}:{one}" for one in sorted(_emails(turn)) for field in ("from", "to", "cc"))
    query = " ".join(str(query or "").split())
    # With no address of theirs nothing matches; `may_read_mail` holds each message found as well.
    who = f"{{{who}}}" if who else "from:nobody@invalid"
    return f"({query}) {who}" if query else who


def may_read_mail(message: dict) -> bool:
    """Whether a message in Rouh's own inbox may be read in this turn: any for the owner; for somebody else
    only one they wrote, were sent or were copied on, or one of the very thread this turn answers."""
    turn = current()
    if turn is None:
        return True
    if turn.thread_id and str(message.get("thread_id") or "") == turn.thread_id:
        return True
    from . import sharing

    on_it = {sharing.clean_email(a) for _n, a in getaddresses(
        [str(message.get(k) or "") for k in ("from", "to", "cc")])} - {""}
    return bool(on_it & _emails(turn))


NOT_THEIR_MAIL = ("That message is not one they wrote or were sent, so it is not read for them. "
                  "read_recent_mail finds the mail they are on.")


# --- calendars ------------------------------------------------------------------------------------


def calendars() -> frozenset | None:
    """The calendars this turn may read, or None for any: the owner's turn, and a calendar grant that
    reaches every calendar. Somebody with no calendar grant reads none, unless the owner approved this very
    ask to change ‹his› calendar."""
    from . import grants, mail_turn

    turn = current()
    if turn is None:
        return None
    if turn.calendars is not None:
        return turn.calendars
    if turn.mode == mail_turn.CARRY_OUT and grants.CALENDAR_LIMIT in turn.limits:
        return None
    named = frozenset(str(c) for one in turn.authorized or () if one.get("capability") == "calendar.write"
                      for c in one.get("scope") or ())
    if not turn.trusted_id or not grants.calendars_of(turn.user_id, turn.org_id, turn.trusted_id):
        return named
    reach = grants.calendar_reach(turn.user_id, turn.org_id, turn.trusted_id)
    return None if reach is None else reach | named


NO_CALENDAR = ("None of ‹owner›'s calendars is shared with them, so nothing of one can be read or said here. "
               "If they need one, say so in case_report and Rouh asks ‹owner›.")


# --- contacts, jobs and pictures ----------------------------------------------------------------


def own_contact(contact_id) -> bool:
    """Whether a contact may be looked up in this turn: anybody for the owner, their own for somebody else."""
    turn = current()
    return turn is None or bool(turn.sender_contact) and str(contact_id or "") == str(turn.sender_contact)


def own_jobs(rows: list[dict]) -> list[dict]:
    """The jobs a turn may list or look into: every one for the owner; for somebody else only the ones
    started for their own messages."""
    turn = current()
    if turn is None or not rows:
        return rows
    if not turn.trusted_id:
        return []
    from .models import MailCase

    # bounded: one short column, of one contact's own cases that started a job
    theirs = {j for j in MailCase.objects.filter(user_id=turn.user_id, org_id=turn.org_id,
                                                 contact_id=turn.trusted_id)
              .exclude(job_id="").values_list("job_id", flat=True)}
    ids = [(r, str(r.get("id") or "")) for r in rows]
    # Eight characters or more: a run is named by the start of its id, never by a letter or two of it.
    return [r for r, i in ids if len(i) >= 8 and any(
        len(j) >= 8 and (i.startswith(j) or j.startswith(i)) for j in theirs)]


def own_picture(chat: str, record: dict) -> bool:
    """Whether a picture of this chat may be drawn from in this turn: any for the owner; for somebody else
    only one Rouh drew in their own turns, never one the owner brought or had made."""
    turn = current()
    if turn is None:
        return True
    wanted = str((record or {}).get("id") or "")
    return bool(wanted) and (wanted in turn.pictures or wanted in _pictures(chat))


#: The tools that draw, whose results name what they drew.
_DRAWS = frozenset({"make_picture", "change_picture"})


def _pictures(chat: str) -> set[str]:
    """The ids of the pictures Rouh drew in this person's own entries of the chat, as the drawing tools said
    them (`imaging.said_for_tool`), and never one only named in somebody's words."""
    from .memory import Memory

    out: set[str] = set()
    try:
        drew: set[str] = set()
        for message in their_entries(Memory()._window(chat, -1, depth=99)):  # noqa: SLF001
            content = message.get("content")
            for b in content if isinstance(content, list) else ():
                if b.get("type") == "tool_use" and b.get("name") in _DRAWS:
                    drew.add(str(b.get("id")))
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in drew:
                    out |= set(re.findall(r"\(id ([\w-]+)\)", json.dumps(b.get("content"))))
    except Exception:  # noqa: BLE001 - a picture not known to be theirs is not drawn from
        log.exception("the pictures of %s could not be read", chat)
        return set()
    return out


# --- a guest's page --------------------------------------------------------------------------------


def notes_shared(owner_id: str, org_id: str, email: str):
    """Which notes beside a page may ground an answer to somebody it is shared with: a function of a file's
    path, true only for one in a task shared with them. A page shared by itself shares the page alone, and a
    visitor with a link is nobody, so neither brings any note."""
    if not owner_id or not email:
        return lambda rel: False
    from . import task_access
    from .tenancy import Identity

    try:
        access = task_access.for_email(Identity(user_id=str(owner_id), org_id=str(org_id)), email)
    except Exception:  # noqa: BLE001 - without the record nothing is shared
        log.exception("what is shared with a guest could not be read")
        access = None
    if access is None:
        return lambda rel: False

    def may(rel: str) -> bool:
        ident = access.task_of_path(str(rel or ""))
        return bool(ident) and bool(access.level(ident))

    return may


__all__ = ["HELD", "NOT_THEIR_MAIL", "NO_CALENDAR", "TOLD", "calendars", "current", "held", "mail_query",
           "may_read_mail", "notes_shared", "own_contact", "own_jobs", "own_picture", "said", "somebody_elses",
           "their_entries"]
