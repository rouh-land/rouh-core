"""What a heartbeat's beat may do by itself, decided in code.

The beat a turn or a job's call is running under (`Beat`, `BEAT`), whether this turn is held to
the heartbeat's rules at all (`held`), the lists of what it may use, why a call is refused
(`check`, `offered`), and what a beat started and made, written down as its own as it goes
(`noted`, `sent_in`). `BEAT`, `TURN_NOTE`, `APPROVED` and `CHATS` are made here and only here;
`rouh/heartbeat.py` hands on the very same ones.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import re
from dataclasses import dataclass, field

from . import protected, quests
from .heartbeat_rows import _models, _own_add, _owned

log = logging.getLogger("rouh.heartbeat")


# --- the turn a beat is ----------------------------------------------------------


@dataclass
class Beat:
    """One beat's turn, written down as it goes: set around it in `BEAT`."""

    id: int
    user_id: str
    org_id: str
    chat: str
    trigger: str = "timer"
    #: The quest it is on (its record's id), or None for the heartbeat's own duties.
    work_id: int | None = None
    tools: list = field(default_factory=list)
    seen: set = field(default_factory=set)
    outcome: str = ""
    said: str = ""
    asked: list = field(default_factory=list)
    duties: list = field(default_factory=list)
    #: A beat that is a background job (`rouh/heartbeat_jobs.py`): rebuilt for each call its job
    #: makes through Rouh's gateway, so what it records is written to its row at once (`keep_beat`).
    job: bool = False
    #: What it is about, "task:182", "run:abc" (`heartbeat_jobs.subjects_of`).
    subjects: list = field(default_factory=list)

    def saw(self, name: str, call_id: str = "") -> None:
        key = call_id or f"{name}-{len(self.tools)}"
        if key in self.seen:
            return
        self.seen.add(key)
        self.tools.append({"name": name})

    def held_back(self, name: str) -> None:
        for one in reversed(self.tools):
            if one["name"] == name and not one.get("held"):
                one["held"] = True
                return
        self.tools.append({"name": name, "held": True})


#: Set around a beat's turn, and inherited by every tool call in it.
BEAT: contextvars.ContextVar["Beat | None"] = contextvars.ContextVar("rouh_heartbeat", default=None)

#: Set by each turn (`runtime.Turn._run`): whether it answers a note of Rouh's own
#: software rather than the person's words.
TURN_NOTE: contextvars.ContextVar[bool] = contextvars.ContextVar("rouh_turn_note", default=False)

#: Set around an action the owner said yes to in the queue (`runtime._heartbeat_tool`): what
#: only ever runs on their yes - a refund - runs then and only then.
APPROVED: contextvars.ContextVar[bool] = contextvars.ContextVar("rouh_heartbeat_yes", default=False)

#: Every chat a beat runs in - the Heartbeat chat and each quest's own - so a note
#: answered in one is held to the heartbeat's rules too: a run's report said there is not the owner.
CHATS: set[str] = set()


def held() -> bool:
    """Whether this turn is held to the heartbeat's rules.

    A beat, and any turn in a beat's chat that answers a note rather than the owner's own
    words. The owner typing into one of those chats is the owner.
    """
    if BEAT.get() is not None:
        return True
    if not TURN_NOTE.get() or not CHATS:
        return False
    from .memory import ANSWERING

    return ANSWERING.get() in CHATS


def saw(message: dict) -> None:
    """A message a beat's turn sent: its tool calls are written on the beat (`runtime.Turn.emit`)."""
    beat = BEAT.get()
    if beat is None or not isinstance(message, dict) or message.get("type") != "tool_start":
        return
    with contextlib.suppress(Exception):
        beat.saw(str(message.get("name") or ""), str(message.get("id") or ""))


# --- what a beat may do by itself ----------------------------------------------------

#: Research, and reading Rouh's own state, which changes nothing anywhere.
FREE = frozenset({
    "web_search", "web_fetch", "look_into", "youtube_search", "youtube_transcript", "eu_trade_mark",
    "read_doc", "search_drive", "list_drive_folder", "list_shared_drives", "list_drive_permissions",
    "check_tasks", "look_at_task", "read_task_log", "what_task_changed", "job_status", "one_runs",
    "what_is_running", "upcoming", "what_was_on_screen", "read_card", "recall_result", "show_on_screen",
    "revise_on_screen", "show_again",
    # Its duties: the calendar ahead, the goals, and the steps of them that are Rouh's.
    "list_calendars", "list_calendar_events", "read_calendar_event", "goals", "goal_step",
    # What the card and Stripe hold, which says only the brand, the last four and the caps.
    "payments",
    # The live browser, up to the last button: the press that pays, books, submits or
    # signs up is refused in code for every unattended turn (`protected.commit_step`).
    # Its fill_card is held to a quest below.
    "browser",
})
#: Reading mail, in Rouh's own inbox only: a beat never reads the owner's.
READS_MAIL = frozenset({"read_recent_mail", "read_mail", "read_mail_attachment", "show_inbox"})
#: Starting work.
STARTS = frozenset({"assistant_job", "one_start"})
#: Steering background work, the runs it started only.
STEERS = frozenset({"one_say", "one_stop", "stop_task", "reply_to_task"})
#: Private files: made by it, never shared, and changed only when they are its own.
MAKES_FILES = frozenset({"create_doc", "write_drive_file", "create_drive_folder"})
CHANGES_OWN_FILES = frozenset({"edit_doc", "edit_sheet", "edit_slides"})
#: Stripe: reading is free; making products, prices and links is for a quest.
STRIPE = "stripe"
STRIPE_READS = frozenset({"status", "payments", "balance", "list"})
STRIPE_MAKES = frozenset({"create_product", "create_price", "create_payment_link"})
#: Its own tools, offered in a beat and nowhere else: heartbeat_record writes what a beat did
#: about one subject to that subject's record, and heartbeat_reported marks a finished run as
#: reported (`rouh/heartbeat_jobs.py`).
OWN = ("heartbeat_end", "heartbeat_ask", "heartbeat_brief", "heartbeat_ledger",
       "heartbeat_next", "heartbeat_thread", "heartbeat_record", "heartbeat_reported")
#: The person's own control of it and of the quests it carries, never offered in a beat:
#: it would be granting itself.
CONTROL = ("heartbeat", "quest", "long_work")

ASK_HINT = ("If it should happen, queue it with heartbeat_ask: say exactly what would "
            "happen, to whom, why and at what cost, and it runs exactly as queued if ‹owner› "
            "says yes.")


#: Its own tools that keep a quest's brief and money: for a beat on one only.
ON_WORK = ("heartbeat_brief", "heartbeat_ledger")


def offered(name: str) -> bool:
    """Whether a tool is offered in this turn, as far as the heartbeat is concerned."""
    if not held():
        return name not in OWN
    if name in ON_WORK:
        beat = BEAT.get()
        return beat is not None and beat.work_id is not None
    return (name in FREE or name in READS_MAIL or name in STARTS or name in STEERS
            or name in MAKES_FILES or name in CHANGES_OWN_FILES or name in OWN
            or name in ("send_mail", "rouh_mail", "modify_mail", STRIPE))


def _refused(what: str) -> str:
    return f"{what} is not something a heartbeat may do by itself. {ASK_HINT}"


def check(name: str, args) -> str:
    """Why this call is refused in a held turn, or "" when it may go.

    Only the tool and its arguments decide, never anything the turn read.
    """
    if not held():
        if name in OWN:
            return f"{name} is a heartbeat's own tool, used only inside a beat."
        return ""
    args = args if isinstance(args, dict) else {}
    beat = BEAT.get()
    who = _who_of(beat)
    if name == "rouh_mail":
        # Rouh's own rouhmail.com address: read as Rouh's inbox is, and a send held to send_mail's rule.
        from . import mail_sends

        name, args = mail_sends.as_send(name, args)
        if name == "rouh_mail":
            return ""
    if name == "browser" and str(args.get("action") or "").strip().lower() == "fill_card":
        if beat is None or beat.work_id is None:
            return ("The card is only ever filled for the plan of a quest, in a beat on that "
                    "quest. This turn is not one.")
        said = args.get("quest") or args.get("work")
        if said not in (None, ""):
            work = quests.by_id(beat.user_id, beat.org_id, beat.work_id)
            if work is None or not quests.same(work, said):
                return "The card is filled only for the quest this beat is on."
        return ""
    if name in OWN or name in FREE:
        return ""
    if name in READS_MAIL:
        if str(args.get("inbox") or "").strip().lower() != "rouh":
            return ("A heartbeat reads Rouh's own inbox only. Call it again with inbox "
                    "\"rouh\".")
        return ""
    if name in STARTS:
        brief = " ".join(str(args.get(k) or "") for k in ("brief", "request", "title"))
        tasks = args.get("tasks")
        if isinstance(tasks, list):
            brief += " " + " ".join(json.dumps(t) for t in tasks if isinstance(t, dict))
        if protected.aimed_at_rouh(brief):
            return ("A run aimed at Rouh's own code or this server is not something a heartbeat starts. If it is to "
                    "repair a failing test or check, a release that is held up or a scheduled job that did not work, "
                    "call rouh_repairs: Rouh starts that repair by itself, with ‹owner›'s standing yes, so queue "
                    f"nothing and ask ‹him› nothing. For anything else: {ASK_HINT}")
        return ""
    if name in STEERS:
        ident = _run_named(args)
        if not ident or ident not in _owned(who, beat, "runs"):
            return _refused(f"{name} on a run the heartbeat did not start")
        return ""
    if name in MAKES_FILES:
        if args.get("anyone_with_link") or args.get("people") or args.get("drive"):
            return _refused(f"{name} shared with anybody or in a shared drive")
        if args.get("file_id") and str(args["file_id"]) not in _owned(who, beat, "files"):
            return _refused(f"{name} over a file the heartbeat did not make")
        return ""
    if name in CHANGES_OWN_FILES:
        doc = _doc_id(str(args.get("document") or ""))
        if not doc or doc not in _owned(who, beat, "files"):
            return _refused(f"{name} on a document the heartbeat did not make")
        return ""
    if name == STRIPE:
        action = str(args.get("action") or "status").strip().lower()
        if action in STRIPE_READS:
            return ""
        if action in STRIPE_MAKES:
            if beat is None or beat.work_id is None:
                return _refused("Making Stripe products, prices or links outside a beat on a "
                                "quest")
            return ""
        return _refused(f"Stripe's {action}")
    if name == "modify_mail":
        if args.get("trash") or any(args.get(k) for k in ("permanently", "delete_forever")):
            return _refused("Binning mail")
        inbox = str(args.get("inbox") or "rouh").strip().lower()
        if inbox != "rouh":
            return "A heartbeat marks and labels mail in Rouh's own inbox only (inbox \"rouh\")."
        return ""
    if name == "send_mail":
        return _mail_refusal(who, beat.work_id if beat is not None else None, args)
    return _refused(name)


def _mail_refusal(who, work_id, args: dict) -> str:
    """Why a beat may not send this mail by itself, or "" when it may.

    To ‹owner› ‹himself›, always. In a beat on a quest, also from Rouh's own inbox to the
    trusted contacts who decide for or edit that quest (`delegation.people_of_quest`), copying
    ‹owner› or not: that is Rouh working with the person the work was given to, not sending in
    ‹his› name (Petar, 23 October 2026). Anybody else, a draft, or ‹his› own inbox waits for
    ‹his› yes. Only the addresses and the inbox decide, never the words."""
    if args.get("draft_id"):
        return _refused("Sending a draft")
    wanted = _addresses(args.get("to"), args.get("cc"), args.get("bcc"))
    mine = _owners(who)
    if wanted and mine and all(a in mine for a in wanted):
        return ""
    if wanted and work_id is not None and \
            str(args.get("inbox") or "rouh").strip().lower() == "rouh":
        from . import delegation

        try:
            people = delegation.people_of_quest(who[0], who[1], work_id)
        except Exception:  # noqa: BLE001 - nobody known is nobody allowed
            log.exception("the people of quest %s could not be read", work_id)
            people = []
        theirs = {a for _c, addresses in people for a in addresses}
        if theirs and any(a in theirs for a in wanted) and \
                all(a in theirs or a in mine for a in wanted):
            return ""
    return _refused("Mail to anybody but ‹owner› ‹himself› and the people who decide for or "
                    "edit this quest, from Rouh's own inbox,")


def _who_of(beat: "Beat | None"):
    if beat is not None:
        return (beat.user_id, beat.org_id)
    from .tenancy import speaker

    me = speaker()
    return (str(me.user_id), str(me.org_id)) if me is not None else ("", "")


def _run_named(args: dict) -> str:
    for key in ("run", "run_id", "task_id", "task", "id"):
        value = args.get(key)
        if value:
            return str(value).strip()
    return ""


_DOC_ID = re.compile(r"/d/([A-Za-z0-9_-]{20,})|^([A-Za-z0-9_-]{20,})$")


def _doc_id(text: str) -> str:
    found = _DOC_ID.search(text.strip())
    return (found.group(1) or found.group(2)) if found else ""


def _addresses(*fields) -> list[str]:
    from email.utils import getaddresses

    out = []
    for value in fields:
        if not value:
            continue
        values = value if isinstance(value, list) else [str(value)]
        for _name, address in getaddresses([str(v) for v in values]):
            address = address.strip().lower()
            if address:
                out.append(address)
    return out


def _owners(who) -> list[str]:
    user_id, org_id = who
    if not user_id:
        return []
    from . import my_card

    try:
        return [a.lower() for a in my_card.own_addresses(user_id, org_id)]
    except Exception:  # noqa: BLE001 - nobody known is nobody allowed
        log.exception("the owner's own addresses could not be read")
        return []


def noted(name: str, args, out) -> None:
    """A tool a beat called, and what it answered: what it started and made is its own."""
    beat = BEAT.get()
    if beat is None:
        return
    with contextlib.suppress(Exception):
        text = out if isinstance(out, str) else str(out or "")
        if name in STARTS:
            got = json.loads(text) if text.strip().startswith("{") else {}
            if isinstance(got, dict) and got.get("id"):
                _own_add(beat, "runs", str(got["id"]))
        elif name in MAKES_FILES:
            for found in _MADE.finditer(text):
                _own_add(beat, "files", found.group(1) or found.group(2))


#: Where an answer names what it made: a Google link, or "document id ..." / "file id ...".
_MADE = re.compile(r"/d/([A-Za-z0-9_-]{20,})|\b(?:document|file|folder) id ([A-Za-z0-9_-]{10,})")


def refused(name: str) -> None:
    """A call a beat was refused, written on the beat as held back."""
    beat = BEAT.get()
    if beat is not None:
        with contextlib.suppress(Exception):
            beat.held_back(name)


def sent_in(thread_id: str) -> None:
    """Mail a beat sent: its thread is the beat's own from now on, the quest's if it is on one."""
    beat = BEAT.get()
    if beat is not None and thread_id:
        with contextlib.suppress(Exception):
            _own_add(beat, "threads", thread_id)


def current_work() -> int | None:
    """The quest the beat running here is on (its record's id), or None."""
    beat = BEAT.get()
    return beat.work_id if beat is not None else None


def job_beat(beat_id: int) -> "Beat | None":
    """A beat that is a background job, as its job's calls through Rouh's gateway are made
    under it (`job_gateway`): its row read back, with what it already asked. None when there is
    no such beat or it is over, so a job that outlived its beat does nothing as the heartbeat."""
    m = _models()
    row = m.HeartbeatBeat.objects.filter(id=beat_id).first()
    if row is None or row.status != "running":
        return None
    # bounded: what one beat asked, a handful
    asked = list(m.HeartbeatApproval.objects.filter(beat_id=row.id).values_list("id", flat=True))
    return Beat(id=row.id, user_id=str(row.user_id), org_id=str(row.org_id), chat="",
                trigger=row.trigger, work_id=row.work_id, tools=list(row.tools or []),
                outcome=row.outcome or "", said=row.said or "", asked=asked,
                duties=list(row.duties or []), job=True, subjects=list(row.subjects or []))


def keep_beat(beat: "Beat") -> None:
    """What a beat that is a job recorded in one call, written to its row: how it ended, what it
    said, the duties it named and the tools it called."""
    if not beat.job:
        return
    _models().HeartbeatBeat.objects.filter(id=beat.id, status="running").update(
        outcome=beat.outcome, said=beat.said[:2000], duties=beat.duties[:20],
        tools=beat.tools[:80])
