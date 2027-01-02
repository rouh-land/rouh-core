"""What Rouh can actually do.

Two kinds of tool live here and they behave differently:

- **Ours.** A Python function runs on this box. `show_on_screen`, `remember`,
  `delegate_task`. These are listed with a JSON schema and executed by the loop
  in brain.py.
- **Anthropic's.** Web search and web fetch run on Anthropic's servers, which
  is where a network connection to the rest of the world is. They are declared
  in the same list but there is no function to write and no result to send back
  - they happen inside the model's turn. They are still Rouh's own tools and
  it calls them itself: `allowed_callers` below is what says so, and what it
  costs to leave unsaid.

Anything that can change the world outside this process is off by default and
named in the config, so turning one on is a decision someone made on purpose.

The tools of one subject are declared and run in a part of their own, in
`rouh/toolsets/`; `ToolRegistry` here puts the parts together, says the order,
and holds what every tool shares: the call itself and what is checked before it.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time

from . import (
    demo, imaging, inbox, rouh_invited, no_place, heartbeat, linkedin, mail_turn, mail_sends, permissions, protected,
    reminders, shared_comments, sharing, start_check, telegram, untrusted, worklabel)
from .one_client import OneClient, OneRefused
from . import tenancy, unrestricted
from .toolsets.canvas import CanvasTools
from .toolsets.cards import CardTools
from .toolsets.chats import ChatTools
from .toolsets.clockwork import ClockworkTools
from .toolsets.contacts import ContactTools
from .toolsets.decisions import DecisionTools, _within  # noqa: F401 - _within keeps its name here
from .toolsets.devices import DeviceTools
from .toolsets.evolution import EvolutionTools
from .toolsets.google_calendar import (  # noqa: F401 - the plain functions keep their names here
    GoogleCalendarTools,
    _addresses, _an_int, _calendar_access, _calendar_delete_question, _calendar_event_whole, _calendar_in_case,
    _calendar_listing, _calendar_reached, _calendar_reader, _calendar_restore_question, _calendar_row, _day_of,
    EVENT_KINDS,
)
from .toolsets.google_docs import (  # noqa: F401 - the plain functions keep their names here
    GoogleDocsTools,
    _deck_read, _find_doc, read_doc, _read_not_a_doc, _sheet_read,
)
from .toolsets.google_drive import (  # noqa: F401 - the plain functions keep their names here
    GoogleDriveTools,
    _bytes_of, _drive_rows, _GOOGLE_TYPE_FOR, _how_wide, _many, _not_for_drive, _scan_a_tree, _staged, _unstage,
)
from .toolsets.google_mail import GoogleMailTools
from .toolsets.google_mail_read import GoogleMailReadTools
from .toolsets.google_mail_send import GoogleMailSendTools
from .toolsets.incubator import IncubatorTools
from .toolsets.integrations import IntegrationTools
from .toolsets.jobs import JobTools, _their_words  # noqa: F401 - _their_words keeps its name here
from .toolsets.jobs_one import OneProgramTools
from .toolsets.machine import MachineTools
from .toolsets.memory import MemoryTools
from .toolsets.messaging import MessagingTools
from .toolsets.notes import NoteTools
from .toolsets.server_state import ServerStateTools, server_health  # noqa: F401 - server_health keeps its name here
from .toolsets.sharing import SharingTools
from .toolsets.sharing_people import GrantedTools
from .toolsets.shop import ShopTools
from .toolsets.slack import SlackTools
from .toolsets.tasks import TaskTools
from .toolsets.teams import TeamsTools
from .toolsets.trials import TrialTools
from .toolsets.web import WebTools
from .toolsets.work import WorkTools

log = logging.getLogger("rouh.tools")

#: Each tool's line in the tool catalogue is the `brief` it is declared with, a few plain words of what it
#: does and when to reach for it (`rouh/toolsearch.py`); its full description loads only when it is searched
#: for. Tools that are one family share one brief, and the catalogue lists a family on one line with every
#: member's name (Petar, 25 November 2026, task 182: "make them one line naming all eight"). The words after
#: the colon name what each member does, in the order they are declared.
FAMILY = {
    "calendar_events": "Make, change, delete or bring back a real calendar event, now",
    "workers": "Workers: what they do and did, terminal, answer or instruct, full log, what changed, tidy, stop",
    "one_runs": "The one program's Claude Code runs: list, start, say, stop, answer, let the person drive, take back",
    "task_moves": "When asked: move a task to a project, rename a task or step, move a step, pin or unpin",
    "teams": "Microsoft Teams: connected, teams, channels and chats, read, search, open a Teams link, post as ‹owner› (on ‹his› yes)",
    "slack": "Slack: connected and channels, read, search, join (on ‹owner›'s word), post as Rouh (on ‹his› yes), link a channel to a task",
    "quests": "Quests the heartbeat carries (long_work is the old name): list, create, edit, money, dates, pause, reset, delete",
    "beat": "A beat's own: end it, ask a yes, keep a quest's plan, record money, next beat, own a thread, record a subject, mark a run reported",
    "incubator": "The Incubator of gene ideas (INC-n): list, read, add, edit, status, merge, link, score",
}

#: What the person says out loud when they name a piece of work: "30" for a
#: task, "30-06" for a step. Both are turned into a folder through the object
#: rows (`steps.folder_of`), which is the only thing that knows where a task
#: sits now that a task sits under whatever projects own it.
_TASK_NUMBER = re.compile(r"\d{1,4}")
_STEP_NUMBER = re.compile(r"\d{1,4}-\d{1,3}")


def _said(value) -> bool:
    """Whether a tool was handed any words at all in this argument."""
    return bool(" ".join(str(value or "").split()))


#: Per-run choices, shared by every start tool.
RUN_MODEL_PROPERTY = {
    "type": "string",
    "description": (
        "The exact model id for this run alone. Pass the OpenAI model the person named "
        "and agent codex, on the ChatGPT subscription. Accepts the OpenAI ids listed by "
        "model_defaults. If omitted, Astra, Sol, Luna or Terra named by the person, in their "
        "own words, as doing the work is inferred even with agent codex; a model named only "
        "in the brief is not; otherwise the run uses its Models page default. "
        "An unknown or unavailable model fails, never switches models. Other runs are unchanged."),
}
RUN_AGENT_PROPERTY = {
    "type": "string", "enum": ["claude", "codex"],
    "description": "Use codex when an OpenAI model does the work, and pass its id in model. "
                   "Explicit claude means a model named in the request is only its subject.",
}


#: How a request goes to a job: at once, in the person's words, with no looking into it first. Petar, 25 November
#: 2026: a wrong-chat bug report waited through about eight lookups (job_status, read_rouh_log) before the fix job
#: started, though the job could have found the same itself; "you should be able to pass the job as requested by
#: me to the claude code run and it should be able to do it entirely on its own. and that should be the default
#: behavior." Until then these tools said "describe it fully, the worker cannot ask you anything", which read as
#: "diagnose it first". Every start tool says this instead (`selfcheck/own.py`, `hand_over_at_once`).
HAND_OVER = (
    "Call it as soon as you know the work goes here. Pass on what the person asked for, in their own "
    "words, with the context the conversation already holds (chat ids, task numbers, what they saw, "
    "a file if they named one). The job investigates, finds the cause and does the work on its own, "
    "with the code, the logs and the runs in front of it, so do not read logs, job states, code or "
    "the workspace first to make the brief better: looking into it is the job's work. "
    "It answers in a few seconds, once the job was looked at. Before that answer, never say that the job "
    "started. After it, say what its status says: running, it has started; queued, it waits, and for "
    "what; starting, it is still being set up and has not begun; no id, it did not start, and why.")
#: What a start tool's brief field asks for.
HAND_OVER_BRIEF = (
    "What the person asked for, in their own words as far as possible, plus the context the "
    "conversation already holds (chat ids, task numbers, what they saw). Not a diagnosis: "
    "the job finds out the rest itself.")


#: Who pays for Codex: the subscription unless the person asks for the API key.
BILLING_PROPERTY = {
    "type": "string",
    "enum": ["subscription", "api"],
    "description": (
        "Only for agent codex. Leave it out: Codex runs on its ChatGPT subscription. Send "
        "\"api\" only when the person explicitly asks for this Codex run to be billed to "
        "the OpenAI API key; it is billed per token, so never choose it for them."),
}


#: The boxes a job is handed as files (`rouh/boxes.py`, "Handing a box to a job").
BOXES_PROPERTY = {
    "type": "array",
    "items": {"type": "string"},
    "description": (
        "Boxes to hand the job as files, each by its number (\"3\") or its name "
        "(\"rouh-land-server\"), ONLY "
        "the ones the person just named themselves for this job (\"use box 3\", \"the password "
        "in rouh-land-server\"). Code puts each in the job's own folder at .secrets/box-<number> "
        "and overwrites and deletes that copy when the job ends (the box itself stays on the person's "
        "Boxes page until they delete it; never tell them the box was shredded); neither you nor the brief ever sees what is in it, so "
        "never open_box a box for a job. Say in the brief what the box is for. The tool refuses "
        "a box their words did not name, and a name that matches no box or several."),
}


# --- reading things off this machine -----------------------------------------
#
# run_command is the read-only half of looking after this server. The other
# half is delegate_task, which starts a background job and leaves a log (in the
# containers that job has no sudo on this machine, and reaches the person's own
# servers by ssh where Rouh's settings let it, one/briefs.py machine_words). So
# this only has to decide one thing: does the command read?
#
# It used to refuse every pipe. That was wrong in practice rather than in
# principle: the commands worth running are things like
#
#     grep -rn "table" /var/www/rouh/app --include=*.py -l | head -20
#
# which is two read-only commands and no way to write anything. Refusing it
# taught the assistant that the tool did not work, and the next move was to
# start a whole background worker to run a grep.
#
# So a pipeline is allowed and every stage of it is checked the same way. What
# stays banned is anything that could reach outside the pipeline: redirection,
# chaining, command substitution, background, and shell variables - the last of
# those because `ls $SOME_SECRET` prints the secret back in the error message.
#
# Nothing is run through a shell. The stages are wired together directly, so
# the ban is structural and not a matter of catching every metacharacter.

READ_ONLY_COMMANDS = {
    "ls", "cat", "head", "tail", "wc", "df", "du", "free", "uptime", "date",
    "ps", "systemctl", "journalctl", "git", "grep", "egrep", "fgrep", "rg",
    "find", "which", "hostname", "id", "whoami", "stat", "readlink", "nproc",
    "lsblk", "ip", "ss", "dpkg", "openssl", "nginx",
    "sha256sum", "md5sum", "sort", "uniq", "cut", "tr",
    "column", "basename", "dirname", "file", "diff", "jq", "tree", "realpath",
}

#: Taken off the list on 30 October 2026 (task 139, finding S1), each because it
#: does more than read: `awk` and `gawk` start other programs (`system`), `sed`
#: writes files (`w`, `-i`), `curl`, `dig` and `host` reach the network, and
#: `env` runs whatever follows it and prints this process's environment. Named
#: here so the refusal can say why and what to use instead.
NOT_READ_ONLY = {
    "awk": "it can start other programs. Use grep, cut, sort or jq to pick out what you need",
    "gawk": "it can start other programs. Use grep, cut, sort or jq to pick out what you need",
    "sed": "it can write files. Use grep -n, head and tail to read the lines you need",
    "curl": "it reaches the network, which commands here may not. Use web_fetch for a page",
    "dig": "it reaches the network, which commands here may not",
    "host": "it reaches the network, which commands here may not",
    "env": "it runs other programs and prints this process's environment",
}

#: Only ever reached by a later stage of a pipeline, where there is no file to
#: read and nothing to write to.
FORBIDDEN_ANYWHERE = (">", "<", ";", "&", "`", "$")

_SYSTEMCTL_VERBS = ("status", "is-active", "is-enabled", "is-failed", "list-units",
                    "list-timers", "list-unit-files", "show", "cat")

#: git's verbs that only read, and the options that would make one of them run a
#: program, write a file or change a setting.
_GIT_VERBS = ("log", "show", "status", "diff", "rev-parse", "ls-files", "ls-tree", "blame",
              "describe", "shortlog", "show-ref", "for-each-ref", "cat-file", "grep",
              "rev-list", "merge-base", "whatchanged")
#: Before the verb: git's own options, those taking a value, and those refused.
_GIT_GLOBAL_VALUE = ("-C", "--git-dir", "--work-tree", "--namespace")
_GIT_GLOBAL_REFUSED = ("-c", "--config-env", "--exec-path", "-p", "--paginate")
#: After the verb.
_GIT_REFUSED = ("--ext-diff", "-O", "--open-files-in-pager", "--output")

#: `find`'s actions that run a program, delete or write a file.
_FIND_REFUSED = ("-delete", "-exec", "-execdir", "-ok", "-okdir",
                 "-fprint", "-fprint0", "-fprintf", "-fls")

#: Options that make an otherwise reading command write, run something or change
#: the machine, by command. An option given as `--name=value` counts as `--name`.
_REFUSED_OPTIONS = {
    "sort": ("-o", "--output", "--compress-program"),
    "tree": ("-o",),
    "rg": ("--pre",),
    "file": ("-C", "--compile"),
    "date": ("-s", "--set"),
    "journalctl": ("--vacuum-size", "--vacuum-time", "--vacuum-files", "--rotate", "--flush",
                   "--sync", "--relinquish-var", "--smart-relinquish-var", "--update-catalog",
                   "--setup-keys"),
    "nginx": ("-s", "-g"),
}

_IP_CHANGES = ("add", "del", "delete", "set", "change", "replace", "flush", "append",
               "prepend", "save", "restore", "exec", "monitor")
_DPKG_READING = ("-l", "--list", "-L", "--listfiles", "-s", "--status", "-S", "--search",
                 "-p", "--print-avail", "--print-architecture", "--version")


def _opt(part: str) -> str:
    return part.split("=", 1)[0] if part.startswith("--") else part


def _refuse_stage(first: str, parts: list[str]) -> str | None:
    """The per-command rules: only commands that read, and none of the options that
    would make one of them do more (task 139, finding S1)."""
    if first in NOT_READ_ONLY:
        return (f"Refused. `{first}` is not allowed here: {NOT_READ_ONLY[first]}. Anything "
                "that changes something goes to delegate_task, which starts a background "
                "job and leaves a log.")
    if first not in READ_ONLY_COMMANDS:
        return (
            f"Refused. `{first}` is not one of the read-only commands. Anything that "
            f"changes something goes to delegate_task, which starts a background "
            f"job and leaves a log."
        )
    args = parts[1:]
    opts = {_opt(p) for p in args}
    bad = [o for o in _REFUSED_OPTIONS.get(first, ()) if o in opts]
    if bad:
        return f"Refused. `{first} {bad[0]}` does more than read."
    if first == "systemctl" and not (args and args[0] in _SYSTEMCTL_VERBS):
        return ("Refused. Only the read-only systemctl verbs are allowed: "
                + ", ".join(_SYSTEMCTL_VERBS) + ".")
    if first == "nginx" and not any(f in args for f in ("-t", "-T")):
        return "Refused. Only `nginx -t` and `nginx -T` are allowed."
    if first == "git":
        i, verb = 0, ""
        while i < len(args):
            o = _opt(args[i])
            if o in _GIT_GLOBAL_REFUSED or args[i].startswith("-c"):
                return "Refused. That git option runs a program or changes a setting."
            if not args[i].startswith("-"):
                verb = args[i]
                break
            i += 2 if args[i] in _GIT_GLOBAL_VALUE else 1
        if any(_opt(p) in _GIT_REFUSED for p in args[i + 1:]):
            return "Refused. That git option runs a program or writes a file."
        if verb not in _GIT_VERBS:
            return "Refused. Only git's reading verbs are allowed: " + ", ".join(_GIT_VERBS) + "."
    if first == "find" and any(p in _FIND_REFUSED for p in args):
        return "Refused. `find` may look, not run things, write files or delete them."
    if first == "ip" and any(p in _IP_CHANGES for p in args):
        return "Refused. Only `ip ... show` and listing are allowed."
    if first == "dpkg" and not (args and args[0] in _DPKG_READING):
        return "Refused. Only dpkg's reading options are allowed: -l, -L, -s, -S."
    if first == "hostname" and any(not p.startswith("-") for p in args):
        return "Refused. `hostname NAME` changes the machine's name."
    if first == "uniq" and any(not p.startswith("-") and not p.isdigit() for p in args):
        return "Refused. `uniq` reads its input from the pipeline here: `sort x | uniq -c`."
    if first == "openssl":
        sub = args[0] if args else ""
        if sub not in ("version", "x509") or (sub == "x509" and "-noout" not in args) \
                or any(_opt(p) in ("-out", "-keyout", "-writerand") for p in args):
            return "Refused. Only `openssl version` and `openssl x509 -noout ...` are allowed."
    if first == "jq" and any(re.search(r"\benv\b", p) for p in args):
        return "Refused. `jq` may read its input here, not this process's environment."
    return None


def _split_pipes(command: str) -> list[str]:
    """Cut a command at every `|` that is not inside quotes or escaped.

    Cutting at every `|` first and reading the quotes afterwards broke any
    search for alternatives, `grep -E "livekit|vapi"`, into a stage with an open
    quote: 20 commands were refused that way on 14 September 2026, all "No
    closing quotation". A `|` inside quotes, or after a backslash, is part of
    its word; only a bare one joins two stages.
    """
    pieces: list[str] = []
    word: list[str] = []
    quote = ""
    i = 0
    while i < len(command):
        ch = command[i]
        if ch == "\\" and quote != "'" and i + 1 < len(command):
            word.append(command[i:i + 2])
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "|":
            pieces.append("".join(word))
            word = []
            i += 1
            continue
        word.append(ch)
        i += 1
    pieces.append("".join(word))
    return pieces


def plan_pipeline(command: str) -> tuple[list[list[str]], str | None]:
    """Split a command into pipeline stages, or say why it is refused.

    Returns the stages as argument lists, ready to run without a shell.
    """
    import shlex

    if not command:
        return [], "Refused. There was no command."
    bad = [c for c in FORBIDDEN_ANYWHERE if c in command]
    if bad:
        return [], (
            "Refused. Redirection, chaining, command substitution and shell variables "
            f"are not allowed, and this contains {', '.join(repr(c) for c in bad)}. "
            "A pipeline of read-only commands is fine: `grep -rn x /path | head -20`."
        )
    stages: list[list[str]] = []
    for piece in _split_pipes(command):
        try:
            parts = shlex.split(piece)
        except ValueError as exc:
            return [], f"Refused. That command could not be read: {exc}."
        if not parts:
            return [], "Refused. One stage of that pipeline was empty."
        refusal = _refuse_stage(parts[0], parts)
        if refusal:
            return [], refusal
        stages.append(parts)
    if len(stages) > 6:
        return [], "Refused. That is more pipeline than anything here needs."
    return stages, None


#: The whole environment a command gets: none of Rouh's own, which holds its keys.
_COMMAND_ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": os.environ.get("HOME", "/tmp"),
                "SYSTEMD_PAGER": "",
                "PAGER": "cat", "GIT_PAGER": "cat"}


def run_pipeline(stages: list[list[str]], *, cwd: str = "/var/www/rouh",
                 timeout: int = 20, limit: int = 4000) -> str:
    """Run already-checked stages, wired together without a shell.

    Each stage goes inside the sandbox if there is one (`rouh/sandbox.py`):
    the filesystem read-only and the network gone, held by the kernel rather
    than by the pattern rules above. The rules stay where they are. Two locks
    on one door is the point, and the rules are what make a refusal say
    something a person can act on.
    """
    import subprocess

    from . import sandbox as sandboxing

    box = sandboxing.current
    refused = box.refusal()
    if refused:
        return refused

    try:
        procs: list[subprocess.Popen] = []
        for i, parts in enumerate(stages):
            procs.append(subprocess.Popen(
                box.wrap(parts, cwd=cwd), cwd=cwd, text=True, env=_COMMAND_ENV,
                stdin=procs[-1].stdout if procs else None,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ))
            if i:
                # The writer owns its end; closing it here lets an upstream
                # command see the broken pipe when `head` stops reading.
                procs[-2].stdout.close()
        out, err = procs[-1].communicate(timeout=timeout)
        for proc in procs[:-1]:
            proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        for proc in procs:
            proc.kill()
        return f"Timed out after {timeout} seconds."
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"
    text = out or err or worklabel.NO_OUTPUT
    if len(text) > limit:
        return text[:limit] + f"\n... cut off at {limit} characters."
    return text


def _his_own_words(chat_id: str, **kw) -> list[str]:
    """What the person themselves said in a chat, newest first (`memory.his_own_words`)."""
    from .memory import his_own_words

    return his_own_words(chat_id, **kw)


def _turns_chat() -> str:
    """The conversation the turn calling a tool is answering, or "" outside a turn.

    Never the chat on the screen (`memory.answering_chat` falls back to that),
    which is somebody else's question whenever the person has moved on.
    """
    from .memory import ANSWERING

    return ANSWERING.get()


def _with_his_words(d: dict) -> dict:
    """A tool's definition with `his_words` added, in scheduled work, when it takes them
    (`protected.TAKES_HIS_WORDS`); any other unchanged."""
    if d.get("name") not in protected.TAKES_HIS_WORDS:
        return d
    schema = d.get("input_schema") or {}
    props = schema.get("properties") or {}
    if "his_words" in props:
        return d
    return {**d, "input_schema": {**schema, "properties": {**props,
                                                           "his_words": protected.HIS_WORDS}}}


#: Tools only the Rouh that makes Rouh's releases can use: rouh.land takes their calls only from a
#: release maker's key. Not offered on any other Rouh, and refused there if named anyway (185-07,
#: item 3: until 15 December 2026 every Rouh's chat and jobs were offered them).
RELEASE_MAKER_ONLY = frozenset({"hosted_rouhs", "launch_room"})


class ToolRegistry(IntegrationTools, ClockworkTools, GoogleMailReadTools, GoogleMailSendTools, GoogleMailTools,
                   GoogleDriveTools, GoogleDocsTools, GoogleCalendarTools, ContactTools, JobTools, OneProgramTools,
                   SharingTools, GrantedTools, CardTools, TaskTools, DecisionTools, ChatTools, EvolutionTools,
                   MemoryTools, NoteTools, IncubatorTools, TrialTools, MessagingTools, WorkTools, WebTools, ShopTools,
                   MachineTools, SlackTools, TeamsTools, DeviceTools, CanvasTools, ServerStateTools):
    def __init__(self, cfg, memory, crew=None, *, one: OneClient | None = None,
                 google=None, shares: sharing.Shares | None = None, contacts=None):
        self.cfg = cfg
        self.memory = memory
        self.crew = crew
        #: Which of the person's pages are public (`rouh/sharing.py`). The same
        #: store the Share button's routes use, handed in by runtime.py, so
        #: saying "make task 56 public" and pressing Share on its page are one
        #: thing done two ways.
        self.shares = shares if shares is not None else sharing.Shares()
        #: Who each task and page is shared with by email, and what each may
        #: do (`check_task_sharing`).
        self.guests = sharing.Guests()
        #: The one program beside Rouh (task 30, step 10). Its tools exist
        #: only once Rouh has been paired with it.
        self.one = one if one is not None else OneClient()
        #: The connected Google account, or None on an install without the
        #: encryption this feature needs. The tools are declared whenever it is
        #: here, even before anybody has connected anything, so the assistant
        #: can say what is missing instead of pretending mail does not exist.
        self.google = google
        #: The person's iCloud contacts (`rouh/apple_contacts.py`), or None on
        #: an install that cannot keep a password encrypted. Declared whenever
        #: it is here, connected or not, for the same reason Google's are.
        self.contacts = contacts
        #: New mail read as it arrives and sent to the phone when it matters
        #: (`rouh/mail_alerts.py`). Made after this registry, because it asks
        #: the brain's client, so runtime.py hands it in once it exists; its
        #: tool is declared with Google's and says so while it is missing.
        self.mail_alerts = None
        #: The Live browser (`rouh/browsing.py`): the browser Rouh drives for
        #: errands and the person watches. Made after this registry, because it
        #: talks to the tabs, so runtime.py hands it in; the tool is declared
        #: whenever it is switched on and says so while it is missing.
        self.browsing = None
        #: Reminders and goals (`rouh/timekeeper.py`): made, changed and said
        #: through the one object the two pages use too, handed in by
        #: runtime.py because saying something at a time is a turn.
        self.timekeeper = None
        #: The card each contact looked at before saving is on, by thread and
        #: by which contact (`apple_contacts.Said.key`), so the save revises
        #: that card rather than drawing the same person twice.
        self._contact_cards: dict[tuple[str, str], int] = {}
        #: Every new contact saved in the last few minutes, by thread and name,
        #: with the card it is on and when. A yes can arrive twice - the card's
        #: button and then the model saying yes as well - and a second new
        #: contact of the same person is the one mistake here that sticks.
        self._contact_added: dict[tuple[str, str], tuple[int, float]] = {}
        #: One save at a time, so the button and a spoken yes cannot both get
        #: past that check in the same moment.
        self._contact_saving = asyncio.Lock()
        #: The owner's phone (`rouh/telegram.py`). Declared whether or not there
        #: is a bot configured, for the same reason Google's tools are: a
        #: machine with nothing set up should be able to say so out loud rather
        #: than behave as though the phone did not exist.
        self.telegram = telegram.Telegram(
            getattr(cfg, "telegram_file", None),
            api_base=getattr(cfg, "telegram_api_base", None),
        )
        self._defs: list[dict] = []
        self._handlers: dict[str, callable] = {}
        #: Where a tool sits in the catalogue and its one line there, for a tool
        #: that says so where it is declared. The rest are read off the
        #: definition and `toolsearch.AREA_OF` (`rouh/toolsearch.py`).
        self._meta: dict[str, dict] = {}
        #: The tools that have to be asked about first, and the questions
        #: waiting on an answer. Empty unless `confirm_tools` names something,
        #: and empty means every tool behaves exactly as it always has.
        self.gated = permissions.gated(cfg)
        self.gate = permissions.Gate(
            timeout=float(getattr(cfg, "confirm_timeout", permissions.TIMEOUT)))
        #: The MCP servers this process opened, if any. Filled by
        #: `add_mcp_servers` at start-up and emptied by `close_mcp`.
        self.mcp: list = []
        #: Each MCP server by its name: where it came from, whose it is, whether its tools ask
        #: first, its tools, and why it is failing if it is (`mcp_attach`, `rouh/mcp_servers.py`).
        self.mcp_live: dict[str, dict] = {}
        #: The draft card standing in each thread: its number, the Gmail draft
        #: behind it and enough of what it says to know a later "send it" is
        #: about this very draft (`_draft_card_for`). One per thread, because
        #: the one on the screen is the one that is meant.
        self._draft_cards: dict[str, dict] = {}
        #: Each chat whose browser refused its location, and how, so the card
        #: asking for it is not drawn there again (`_ask_for_location`).
        self._location_refused: dict[str, str] = {}
        #: Every message `send_mail` has sent from this process, by the id
        #: Gmail gave it, and who it went to. What `worker_outbox` checks before
        #: it calls a job's note sent: the id has to be a message that really
        #: went, and to the person's own address (`rouh/outbox.py`).
        self._sent_mail: dict[str, str] = {}
        #: What the inbox card's buttons act with (`rouh/inbox.py`), once the
        #: Google tools are declared.
        self.mailroom: inbox.Mailroom | None = None
        #: LinkedIn research (`rouh/linkedin.py`): HarvestAPI's scrapers on
        #: Apify, with this machine's own token. None without one, and then
        #: the two tools are not declared: there is nothing they could do.
        token = getattr(cfg, "apify_api_token", "") or ""
        self.apify = (linkedin.Apify(token, getattr(cfg, "apify_url", "") or linkedin.APIFY_URL)
                      if token and getattr(cfg, "enable_linkedin", True) else None)
        self._build()

    # --- declaration --------------------------------------------------------

    def _own(self, name: str, description: str, schema: dict, handler, *,
             area: str | None = None, brief: str | None = None) -> None:
        # A name declared twice makes Anthropic refuse every chat request
        # ("tools: Tool names must be unique"), as the containers did on 31
        # October 2026 with run_command. So the first declaration stands and a
        # second is left out, loudly, instead of reaching the provider.
        if name in self._handlers or any(d.get("name") == name for d in self._defs):
            log.warning("the tool %s was declared twice; the second is left out", name)
            return
        self._defs.append({"name": name, "description": description, "input_schema": schema})
        self._handlers[name] = handler
        if not brief:
            # Its line in the tool catalogue would be its first sentence, which is what made the catalogue
            # twice its size until 25 November 2026 (FAMILY above; `rouh/selfcheck/own.py` holds it).
            log.warning("the tool %s was declared with no brief; give it a few plain words", name)
        if area or brief:
            self._meta[name] = {"area": area, "brief": brief}

    def _build(self) -> None:
        """Every tool declared, in the order the model is sent them. Each part (`toolsets/`) says its own run
        of them; what is written out here belongs to no part, or is read in this file by a check."""
        self._card_tools()
        self._task_tools()
        self._decision_tools()
        self._chat_name_tool()
        self._evolution_tools()
        # Approve, Approve and edit, or Decline on a guest's larger request in a page's shared room
        # (`rouh/guest_requests.py`).
        from . import guest_requests

        guest_requests.register()
        self._screen_tools()
        self._memory_tools()
        self._thought_tools()
        self._incubator_tools()
        self._trial_tools()
        self._kept_tools()
        self._message_tools()
        self._case_tools()
        self._running_tools()
        if getattr(self.cfg, "subagents", True):
            self._subagent_tool()
        if self.one.configured():
            self._one_tools()
            self._program_jobs()

        self._outbox_tool()

        if self.google is not None:
            self._google_tools()

        if self.contacts is not None:
            self._contact_tools()

        if self.google is not None and self.contacts is not None:
            self._meeting_people_tool()

        if getattr(self.cfg, "enable_youtube", True):
            self._youtube_tools()

        self._lookup_tools()
        self._shop_tool()
        if self.apify is not None:
            self._linkedin_tools()

        if imaging.router(self.cfg).ready():
            self._picture_tools()
        self._video_tool()
        self._file_tools()

        # Video clips, on fal: Kling for quick ones, Veo for premium ones with dialogue (`rouh/video.py`).
        from . import video

        if video.ready(self.cfg):
            self._clip_tool()

        if getattr(self.cfg, "enable_browser", True):
            self._browser_tool()
        self._your_browser_tool()

        self._clock_tools()
        self._heartbeat_tools()
        self._declare_job_status()

        if self.cfg.enable_delegate and self.crew is not None:
            # The person's own assistant, in their workspace, when this machine
            # has a copy of it. Everything they ask for as work goes there.
            workspace_jobs = bool(getattr(self.cfg, "assistant_repo", "")) and "assistant" in (
                getattr(self.crew, "profiles", None) or {}
            )
            self._own(
                "delegate_task",
                "Fix or change this server or Rouh itself, and nothing else: a "
                "service, a setting, a fault or a log to dig through on this machine. "
                "It starts a run of the one program, which works unattended to the end, "
                "and returns an id and how the job is. " + HAND_OVER + " In the "
                "containers that run has no sudo on this machine; it reaches the person's own "
                "servers by ssh where they are set up for it, with whatever access "
                "each one gives its key. For a change to Rouh's own code, improve_myself is the "
                "better route."
                + (
                    " The person's own work never goes here, however technical it "
                    "sounds: pages, documents, drafts, plans and code for them go to "
                    "assistant_job."
                    if workspace_jobs else ""
                ),
                {
                    "type": "object",
                    "properties": {
                        "model": RUN_MODEL_PROPERTY,
                        "agent": RUN_AGENT_PROPERTY,
                        "task": {
                            "type": "string",
                            "description": HAND_OVER_BRIEF,
                        },
                        "title": {"type": "string", "description": "Four or five words for the card."},
                        "repo": {
                            "type": "string",
                            "description": "Absolute path to the repository, if the job is about one.",
                        },
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": 'The files or folders the job is expected to touch, as paths inside the repository, when you can name them. A job that says where its work is waits for another job working in the same place instead of both starting and one of them finding at the end that its work will not go onto main. Leave it out when you do not know.',
                        },
                        "boxes": BOXES_PROPERTY,
                    },
                    "required": ["task"],
                },
                self._delegate_task,
                brief="Fix or change this server or Rouh itself, and nothing else",
            )
            if workspace_jobs:
                self._declare_assistant_job()
            self._declare_check_tasks()
            self._worker_tools()

        if self.cfg.enable_self_update and self.crew is not None:
            self._declare_improve_myself()
        # Deploying needs no worker: it is one detached script and a restart.
        # It used to sit inside the block above and so was only offered when
        # background jobs were on, which is why nothing could deploy on a
        # machine that delegates its changes to the one program instead.
        if self.cfg.enable_self_update:
            self._own(
                "deploy_myself",
                "Deploy: put both services on this machine - the one program and "
                "Rouh itself - on the newest committed version. The one program "
                "goes first and Rouh last, so you will be restarted: say what you "
                "are about to do BEFORE calling this; the browser reconnects on its "
                "own within a few seconds. Either half that does not come up healthy "
                "is rolled back automatically, and the card on the task list says "
                "which of the two moved.",
                {
                    "type": "object",
                    "properties": {
                        "to": {
                            "type": "string",
                            "description": "A commit or branch. Leave empty for the latest on main.",
                        }
                    },
                },
                self._deploy_myself,
                brief="Deploy both services onto the newest commit",
            )

        # In the containers the shell's commands run in the worker, through the one program,
        # so it is offered only once the program is paired (`_one_tools` is that moment).
        if self.cfg.enable_shell and "run_command" not in self._handlers \
                and not (getattr(self.cfg, "shell_in_worker", False) and not self.one.configured()):
            self._declare_run_command()

        # Always on, unlike run_command above. Reading four numbers off this box
        # changes nothing and touches nothing, and "how is the server doing" is a
        # question that should never depend on a flag being set.
        self._own(
            "server_health",
            "How this server itself is doing right now: free and total disk space, "
            "memory used and free, load average, how long it has been up, which "
            "build of yourself is running, and when the newest copy of your database "
            "was made, nightly and off the machine, and what the owner has opened for "
            "the runs from their own machine and until when (GitHub as them, more of the "
            "internet, their own servers' logins such as rouh-land and relay). Takes no "
            "arguments. Use it whenever you are asked about the machine, the box or the "
            "server, which version or build you are on, your backups, or what access or "
            "grants the runs have now, and say the human-readable strings rather than "
            "the raw ones.",
            {"type": "object", "properties": {}},
            self._server_health,
            brief="This server's disk, memory, load and uptime",
        )

        # Why a connection stopped working, answered from the core itself (19 November 2026):
        # Rouh's own log, and each connection's state with the evidence of its last refusal.
        self._own(
            "read_rouh_log",
            "Read Rouh's own log - the core's, which run_command cannot see from the worker - by "
            "words, time range and level, with every password, token, Authorization header, "
            "cookie and API key masked. Use it when the person asks why something failed and wants "
            "the answer from you: a connection that stopped working, a sync, a job, an error they saw. "
            "When it is going to be fixed or changed by a job (improve_myself, delegate_task, "
            "assistant_job), do not read the log first: start the job, which reads it itself. "
            "words: every one must "
            "be in the entry (case does not matter), e.g. 'icloud 401' or 'rouh.contacts'. "
            "since/until: '2h', '30m', '1d', or a time like 2026-11-19T14:00 on the person's "
            "clock. level: the lowest level wanted (INFO, WARNING, ERROR). logger: a logger's "
            "name or its start, e.g. rouh.contacts. limit: how many entries, newest kept, "
            "said oldest first (40 unless said, at most 300). Say what you found in plain words; "
            "never read a whole log line out loud.",
            {
                "type": "object",
                "properties": {
                    "words": {"type": "string", "description": "Words every entry must have."},
                    "since": {"type": "string", "description": "From: '2h', '1d', or an ISO time."},
                    "until": {"type": "string", "description": "To: same forms; now when empty."},
                    "level": {"type": "string", "enum": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]},
                    "logger": {"type": "string", "description": "A logger's name or its start."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 300},
                },
            },
            self._read_rouh_log,
            area="self", brief="Rouh's own log, secrets masked",
        )
        self._own(
            "connection_status",
            "Every one of the person's connections - iCloud contacts, Google and the mailboxes "
            "read with it, Slack, Hue, the Dreame robot, Telegram, Cloudflare - with its state "
            "(connected, needs_new_password, needs_reconnect, lapsed, suspected), when it was last "
            "tried and last synced or reached, its last error, when it last failed and what the "
            "service answered then (method, host, path, status, the WWW-Authenticate, Retry-After "
            "and x-apple-* headers, the start of the body, and which part of Rouh asked), and "
            "the addresses it was found at. Never a credential. Use it whenever the person asks "
            "why a connection stopped working, or whether one works. action list (the default): "
            "the connections; connection narrows it to one (apple_contacts, google, slack, hue, "
            "dreame, telegram, cloudflare); incidents: how many of each one's recent refusals to "
            "include (0 to 50). action test (connection): ask the service once now with the "
            "kept credential - for iCloud one PROPFIND on the principal - and say the status and "
            "those headers; it changes nothing. Only when the person asked to reconnect, add "
            "reconnect true: if the test is accepted, a connection marked as needing a new "
            "password is cleared and synced again.",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["list", "test"]},
                    "connection": {"type": "string"},
                    "incidents": {"type": "integer", "minimum": 0, "maximum": 50},
                    "reconnect": {"type": "boolean"},
                },
            },
            self._connection_status,
            area="self", brief="Each connection's state and why it last failed; test one",
        )

        self._machine_tools()
        self._slack_tools()
        self._teams_tools()
        self._device_tools()
        self._rouh_mail_tool()
        self._home_tools()
        # MCP servers: another program's tools plugged into Rouh (`rouh/mcp_servers.py`). Petar,
        # 15 November 2026: "make sure I can say connect an MCP server". Connecting is done on
        # the page, where a token is typed and never said in a conversation; this says what is
        # connected and points there.
        self._own(
            "mcp_servers",
            "The MCP servers connected to Rouh: MCP (Model Context Protocol) is a standard way to plug "
            "another program's tools into Rouh, such as GitHub, Notion or Linear, and once a server is "
            "connected its tools are your tools, named mcp__<server>__<tool>. Returns each server, "
            "whether it is connected or failing and why, and its tools. When ‹owner› asks to connect, "
            "add or set up an MCP server, call this and tell ‹him› to open Anatomy, Connections, MCP "
            "servers (/anatomy/connections/mcp) and press Connect a server, where a well-known server "
            "fills the form in and ‹he› pastes ‹his› own token. Never ask for a token in the "
            "conversation. Turning a server off or removing it is done on that page too.",
            {"type": "object", "properties": {}},
            self._mcp_servers, area="self",
            brief="MCP servers: what is connected, their tools, how to connect one",
        )

        # The person's assistant workspace, read-only, for answers that take
        # seconds. Offered whenever this machine has a copy, with or without
        # the worker layer: reading a file needs no worker.
        if getattr(self.cfg, "assistant_repo", ""):
            self._workspace_tools()
            self._sharing_tools()

        self._provider_tools()
        # Synapse's lab (task 85): tools that act on the dataset whose own chat
        # this is, and are offered nowhere else (`rouh/synapse/chat.py`).
        from .synapse import chat as synapse_chat
        synapse_chat.declare(self)
        # The meeting library's meetings, kept in Synapse Master, read with the
        # person's own readers (`rouh/synapse/meetings.py`). Read only.
        from .synapse import meetings as synapse_meetings
        synapse_meetings.declare(self)

    def _case_tools(self) -> None:
        """The tools of a turn about somebody else's message: its report, and what its writer was granted.

        What runs most of them is in `toolsets/contacts.py` and `toolsets/sharing_people.py`."""
        # Offered only in a turn about an email's case - everybody's email but
        # the owner's own (`mail_turn.MailTurn.mode`, `rouh/mail_cases.py`):
        # hidden from, and refused in, every other turn.
        self._own(
            mail_turn.OUTCOME_TOOL,
            "Report what this message asks, or what you started for it. Call it exactly once, "
            "at the end of the turn, whatever happened. When reading, you map each ask to a "
            "grant and write the friendly words of the answer; Rouh's own code decides from the "
            "grants what starts now and what waits for ‹owner›, and adds where each ask stands "
            "to the answer. When starting, you say what each ask was started as. You never "
            "send anything yourself.",
            {
                "type": "object",
                "properties": {
                    "outcome": {
                        "type": "string",
                        "enum": ["asks", "no_action", "junk", "started"],
                        "description": (
                            "When reading: asks, when it asks for anything or needs an answer; "
                            "no_action when nothing in it does (only for information, a "
                            "thank-you, not written to Rouh); junk for a newsletter, "
                            "marketing, bulk mail, an automated notification or spam from "
                            "somebody not on the Trusted contacts (moved to Gmail's Spam, never "
                            "deleted). When starting the work: started, with each ask in asks."),
                    },
                    "addressed_to_rouh": {
                        "type": "boolean",
                        "description": "Whether the message is written to you, Rouh (or a "
                                       "misspelling of the name, or Jarvis).",
                    },
                    "summary": {"type": "string",
                                "description": "What they want, in one or two sentences, "
                                               "in your words."},
                    "language": {"type": "string",
                                 "description": "When reading: the two-letter code of the "
                                                "language they wrote in, such as en or bg."},
                    "asks": {
                        "type": "array",
                        "description": (
                            "When reading: the message split into what it asks, one entry per "
                            "ask, every ask in it, each with its capability (or hard_limit, or "
                            "unsupported), the resources it names and the values it asks. When "
                            "starting the work: one entry per ask you were "
                            "given, by its id: started with work, done with evidence, or "
                            "started false with why."),
                        "items": {"type": "object", "properties": {
                            "ask": {"type": "string",
                                    "description": "When reading: the ask, quoted in the "
                                                   "sender's own words, exactly as written."},
                            "label": {"type": "string",
                                      "description": "When reading: what it is in a few "
                                                     "words, to them, in their language: how "
                                                     "Rouh names it when it says where it "
                                                     "stands."},
                            "do": {"type": "string",
                                   "description": "When reading: what Rouh would do for it."},
                            "capability": {"type": "string",
                                           "description": "When reading: the id of the one "
                                                          "capability that does it, from the "
                                                          "list you were given (or its action "
                                                          "word); hard_limit for an effect only "
                                                          "‹owner› decides; unsupported when "
                                                          "nothing Rouh has does it."},
                            "resource": {"type": "array", "items": {"type": "string"},
                                         "description": "When reading, for a capability that "
                                                        "acts on things: exactly what their "
                                                        "words name - each task's number, or "
                                                        "each calendar's id. Never all."},
                            "values": {"type": "object",
                                       "description": "When reading: what they ask within the "
                                                      "capability's limits, only those it "
                                                      "lists, such as {\"to\": \"them\"}."},
                            "also": {"type": "array", "items": {"type": "string"},
                                     "description": "When reading, with clockwork.item: every other "
                                                    "grant it needs as well. clockwork does at "
                                                    "a time what these allow: a reminder or "
                                                    "message to them is communicate, a note in "
                                                    "‹owner›'s memory memory, work for them use, "
                                                    "adding to a shared task shared_task."},
                            "hard_limit": {
                                "type": "string",
                                "enum": ["", "money", "accounts", "as_owner", "delete_mail",
                                         "forward_outside", "third_party", "time", "publish",
                                         "irreversible", "identity_doubt"],
                                "description": "When reading: the hard limit doing it would "
                                               "itself need. It waits for ‹owner›."},
                            "task": {"type": "string",
                                     "description": "When reading: the number of ‹owner›'s "
                                                    "existing task it is about, such as 90."},
                            "task_needs": {
                                "type": "string", "enum": ["read", "edit", "access"],
                                "description": "When reading, with task: read when it only "
                                               "reads the task - research, a timeline, "
                                               "priorities, a summary, an answer about it - "
                                               "edit (the default) when it adds to or "
                                               "changes it, and access when what they ask "
                                               "is the permission itself: to be let in to "
                                               "the task, to change it, to talk to Rouh in "
                                               "it."},
                            "id": {"type": "string",
                                   "description": "When starting the work: the ask's id, as "
                                                  "you were given it."},
                            "started": {"type": "boolean",
                                        "description": "When starting the work: true when it "
                                                       "was started as work that goes on by "
                                                       "itself (a job, a Clockwork item); "
                                                       "false when it could not be started."},
                            "work": {"type": "string",
                                     "description": "With started: what it was started as, by "
                                                    "id: \"job <id>\", \"clockwork <id>\", "
                                                    "\"task <number>\"."},
                            "done": {"type": "boolean",
                                     "description": "When starting the work: true when it was "
                                                    "done at once (a note kept, an entry "
                                                    "added, a page shared, a question "
                                                    "answered)."},
                            "evidence": {"type": "string",
                                         "description": "With done: what it is, with ids - task "
                                                        "numbers, page paths, item ids."},
                            "why": {"type": "string",
                                    "description": "With started false: why it could not "
                                                   "start."},
                        }},
                    },
                    "inbox_scope": {
                        "type": "string",
                        "enum": ["search", "thread", "senders", "read", "write"],
                        "description": "When an ask names the grant inbox: the narrowest reach "
                                       "of ‹owner›'s inbox that answers it.",
                    },
                    "inbox_from": {
                        "type": "array", "items": {"type": "string"},
                        "description": "For inbox_scope senders: each exact address, @domain "
                                       "or label:Name it needs.",
                    },
                    "inbox_search": {
                        "type": "string",
                        "description": "For inbox_scope search or thread: the one Gmail search "
                                       "it needs.",
                    },
                    "checked": {"type": "string",
                                "description": "What you looked at and found."},
                    "reply": {"type": "string",
                              "description": "The friendly words of the answer to them, plain, "
                                             "in their language. Never what waits for ‹owner›, "
                                             "what ‹he› approved or declined, or what was started: "
                                             "Rouh's code adds that. When starting: the answer, "
                                             "with any result already in hand, or empty to keep "
                                             "the one written when reading."},
                    "status_only": {"type": "boolean",
                                    "description": "When reading: true when all they ask is "
                                                   "where their own requests stand. Rouh's code "
                                                   "answers it from its records."},
                    "same_request_as": {"type": "string",
                                        "description": "When reading, and you were given their "
                                                       "other open requests: the key of the one "
                                                       "this message is the same request as, "
                                                       "or empty."},
                    "reply_by_email": {"type": "boolean",
                                       "description": "Only for a message that came on "
                                                      "Telegram: true when they ask to get the "
                                                      "answer by email too."},
                    "reply_email": {"type": "string",
                                    "description": "With reply_by_email: which of their own "
                                                   "addresses they mean, when they say."},
                    "reply_subject": {"type": "string",
                                      "description": "With reply_by_email: the email's subject, "
                                                     "a few words."},
                    "leaves_open": {"type": "string",
                                    "description": "When the answer asks them something or "
                                                   "leaves something open: what, in a sentence. "
                                                   "Empty when it closes the matter."},
                    "needs": {
                        "type": "array",
                        "description": "When starting the work: each thing an ask needs that "
                                       "was not let through - a grant they do not hold, a hard "
                                       "limit, a task of ‹owner›'s they may not change, or "
                                       "something nothing they hold names. It is not done, and it "
                                       "is never a new ask: Rouh's code puts it on the ask it "
                                       "stops, which waits for ‹owner› until ‹he› gives it, and "
                                       "the work carries on once ‹he› does.",
                        "items": {"type": "object", "properties": {
                            "what": {"type": "string",
                                     "description": "Precisely what is needed, in a "
                                                    "sentence."},
                            "ask": {"type": "string",
                                    "description": "The id of the ask it stops."},
                            "need": {"type": "string",
                                     "description": "The id of the grant it needs, or the hard "
                                                    "limit (money, accounts, as_owner, "
                                                    "delete_mail, forward_outside, third_party, "
                                                    "time, publish, irreversible), or \"task\" "
                                                    "and its number (\"task 90\") for a task of "
                                                    "‹owner›'s they may not change, or empty "
                                                    "when nothing they hold names it: then say "
                                                    "it precisely in what, and ‹owner› decides "
                                                    "whether to allow it once."},
                        }, "required": ["what"]},
                    },
                    "reply_files": {
                        "type": "array",
                        "description": "When starting the work: every file already made to go "
                                       "with the answer, each in the workspace or the case's "
                                       "own folder. Rouh attaches exactly these.",
                        "items": {"type": "object", "properties": {
                            "path": {"type": "string",
                                     "description": "The file's path, whole or relative to "
                                                    "the workspace."},
                            "name": {"type": "string",
                                     "description": "What it is called in the email, if not "
                                                    "its own name."},
                        }, "required": ["path"]},
                    },
                },
                "required": ["outcome"],
            },
            self._case_report,
            brief="Report what this message asks, or what you started for it",
        )
        # What a capability is, read only, for a case's reading before it names one
        # (CAPABILITIES.md): its contract, its tools' schemas and their own documentation.
        self._own(
            "read_capability",
            "Read one capability Rouh's code declares, by its id or action word: what it does, "
            "the kind of thing it acts on, the limits it takes, its effects, and each tool that "
            "carries it out with that tool's input schema and its own documentation. Read-only; "
            "nothing is changed, and it says nothing about who may have it done.",
            {"type": "object", "properties": {
                "capability": {"type": "string", "description": "Its id, such as memory.note, "
                                                               "or its action word."}},
             "required": ["capability"]},
            self._read_capability,
            brief="One capability Rouh's code declares, by id or action word",
        )
        # A trusted contact's own two, which reach exactly what the owner granted
        # them (`trusted.Grants`) and nothing else; offered in no other turn.
        self._own(
            "read_granted_tasks",
            "Read the tasks ‹owner› granted the person who wrote this email: with nothing, "
            "the list of them; with task (its number or id), that task's notes and the "
            "files and pages in it; with task and path, one file inside it; with page (its path "
            "from the list, or the link they were sent), one page shared with them by itself. Only "
            "those can be read: anything else of ‹owner›'s cannot. Read-only.",
            {"type": "object", "properties": {
                "task": {"type": "string", "description": "The task's number or id."},
                "path": {"type": "string",
                         "description": "A file inside the task, as the task lists it."},
                "page": {"type": "string",
                         "description": "A page shared with them by itself: its path or its link."}}},
            self._read_granted_tasks,
            brief="The tasks and pages ‹owner› shared with this message's writer",
        )
        # The comments on the pages shared with the person who wrote, read only, in their own case
        # (`rouh/shared_comments.py`).
        self._own(
            shared_comments.TOOL_NAME, shared_comments.DESCRIPTION, shared_comments.SCHEMA,
            self._shared_page_comments,
            brief="Comments on the pages shared with this message's writer",
        )
        # A Slack case's reading of the owner's meetings, tasks and files: only what everybody who
        # reads its answer may see (`rouh/slack_team.py`); offered on a Slack case alone.
        self._own(
            mail_turn.TEAM_FIND,
            "Find what the person who wrote on Slack may see of ‹owner›'s work: their meetings in "
            "the meeting library, the tasks they may read, and the files in those tasks. In a "
            "channel, only what everybody in it may see. With words, the items that hold every one "
            "of them; with item (an id from a find), that item whole, a meeting with its "
            "decisions and transcript. Nothing else of ‹owner›'s - mail, ‹his› own messages, notes, "
            "calendar, money, health - is ever found. Read-only.",
            {"type": "object", "properties": {
                "words": {"type": "string", "description": "Words the item must hold, as it "
                                                           "would say them."},
                "item": {"type": "string", "description": "One item's id, from a find, to read "
                                                          "it whole."}}},
            self._find_for_them,
            brief="What this Slack writer may see of ‹owner›'s work",
        )
        self._own(
            "share_granted_page",
            "Share one page with the person who wrote this email, at their own address, "
            "so they can open it: a page of a task ‹owner› granted them, or of a task done "
            "for them. They get a letter with the link. Nothing else can be shared, and "
            "with nobody else.",
            {"type": "object", "properties": {
                "path": {"type": "string",
                         "description": "The page's path in the workspace, ending .html."}},
             "required": ["path"]},
            self._share_granted_page,
            brief="Share one page with this email's writer",
        )
        # The tools a grant adds (`rouh/grants.py`, Petar, 11 October 2026): each reaches
        # only what is the contact's own, and only in the work of a case whose contact
        # holds the grant, or whose ask the owner passed once (`mail_turn.GRANT_TOOLS`).
        self._own(
            "clockwork_for_contact",
            "Put things on Clockwork for the person who wrote this email, under their Clockwork "
            "grant, and change them. Clockwork is a time modifier: it does at a time, or on a "
            "repeat, what their other grants already allow, and tells ‹owner› at a time about what "
            "they told ‹him›. to: owner (telling ‹owner›, Clockwork alone), them (to them, which "
            "needs Communication: their own email or their linked Telegram, channel), or both. "
            "kind remind: a reminder; for them, message is the exact words they get, written to "
            "them in their language. kind do: work done at that time with the tools of the "
            "grants named in uses (use for work for them, memory for a note in ‹owner›'s memory, "
            "shared_task for adding to a task shared with them), its answer to them when to is "
            "them or both. Each item is checked against the grants they hold when it runs, and "
            "stops if one was taken away. Every item is owned by them and shows them as its "
            "owner and who it goes to; only items they own can be listed, changed, paused or "
            "resumed, never ‹owner›'s own and never another contact's. Time: at, on THEIR clock, "
            "the zone they live in (2026-10-24T09:00 for nine that morning where they are, a "
            "date alone for the morning of that day, or 09:00 for the next nine o'clock), or "
            "in_minutes; repeat once, daily, weekdays, weekly (with days) or monthly. To remind "
            "of a plan, give the day before it, or that morning. Rouh moves any time that would "
            "land in the night where ‹owner› is to the evening before, and says both clocks back.",
            {"type": "object", "properties": {
                "action": {"type": "string",
                           "enum": ["list", "add", "change", "pause", "resume"]},
                "id": {"type": "integer", "description": "For change, pause, resume: the "
                                                         "item's id, from list."},
                "kind": {"type": "string", "enum": ["remind", "do"]},
                "to": {"type": "string", "enum": ["owner", "them", "both"],
                       "description": "Who it goes to. owner when not given."},
                "uses": {"type": "array", "items": {"type": "string"},
                         "description": "For kind do: the grants its work uses, by id."},
                "message": {"type": "string",
                            "description": "For a reminder to them or both: the words they get."},
                "channel": {"type": "string", "enum": ["email", "telegram"],
                            "description": "Where they get it; the channel they wrote on when "
                                           "not given."},
                "title": {"type": "string", "description": "Its one line."},
                "what": {"type": "string", "description": "The rest, if any."},
                "at": {"type": "string"},
                "in_minutes": {"type": "number"},
                "repeat": {"type": "string",
                           "enum": ["once", "daily", "weekdays", "weekly", "monthly"]},
                "days": {"type": "array", "items": {"type": "string"}}},
             "required": ["action"]},
            self._clockwork_for_contact,
            brief="Put things on Clockwork for this email's writer, under their grant",
        )
        self._own(
            "remember_for_contact",
            "Add a note the person who wrote this email gave you to ‹owner›'s memory in Synapse "
            "Master, under their Memory grant, marked as theirs: it is kept as from them, by "
            "name and address, and dated. Only what they supplied, in their words or "
            "faithfully summarised. It never writes a rule for Rouh and never changes or "
            "removes anything already kept.",
            {"type": "object", "properties": {
                "text": {"type": "string", "description": "The note, in their words."},
                "title": {"type": "string", "description": "A few words it is found by."}},
             "required": ["text"]},
            self._remember_for_contact,
            brief="A note from this email's writer into ‹owner›'s memory, under their grant",
        )
        self._own(
            "shared_task",
            "Tasks of ‹owner›'s the person who wrote this email may change. add: one dated "
            "entry, attributed to them, added to a task they may edit - one they started, one "
            "shared with them to edit - or one ‹owner› allowed for this ask (task: its number or "
            "id). list: the tasks they may edit, and those they may only read, which cannot be "
            "added to. create, only under their Shared task grant: a new task in ‹owner›'s "
            "Personal column, named by title, theirs to edit, with text as its first entry. No "
            "other task of ‹owner›'s is reached.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["list", "create", "add"]},
                "title": {"type": "string", "description": "For create: the task's name."},
                "task": {"type": "string", "description": "For add: its number or id."},
                "text": {"type": "string", "description": "What to add, in their words."}},
             "required": ["action"]},
            self._shared_task,
            brief="The tasks of ‹owner›'s this email's writer may change",
        )
        # A trusted contact's authority over a goal, quest or task (`rouh/delegation.py`):
        # offered only in a case's turn whose contact holds some, and it checks the sender,
        # their words and the scope itself, every time.
        self._own(
            "delegate_act",
            "Carry out what the person who wrote this message decided, inside the authority "
            "‹owner› gave them over a goal, a quest or a task. Call action list first: it says "
            "what they decide for and the decisions open there, with handles. Then one call "
            "per thing they decided. Always pass `words`: the sentence of theirs that decides "
            "it, copied exactly from their message (not from what it quotes); without their "
            "own words nothing is done.\n\n"
            "decide: decision (its handle), choice (option ids) and/or text. step: goal, step "
            "(its place, 2 or 2.1), do complete|approve|answer|reject|reopen|note, choice, note; "
            "reject has Rouh do the step again with their words. plan: goal, change "
            "add (steps [{title, who rouh|owner|together, how, stream}]) | remove | reword | who "
            "(step and the fields: title, who, how, ask, options, outcome) | move (step, stream, "
            "after, first) | deadline (deadline). quest: quest (its number), do "
            "goal|rules|plan|notebook (text, whole) | pause | resume | beat. research: goal or "
            "quest, ask - more research, which Rouh starts at once.\n\n"
            "Money, deleting, publishing, sending, committing ‹owner› or ‹company› to anybody "
            "(signing, filing, registering, applying, paying), and Rouh itself are never "
            "theirs: such a thing is held for ‹owner› with their recommendation, and the tool "
            "says so. If the tool says not done because of who sent it, do nothing and ask "
            "them in the reply to write from their own address.",
            {"type": "object", "properties": {
                "action": {"type": "string",
                           "enum": ["list", "decide", "step", "plan", "quest", "research"]},
                "words": {"type": "string",
                          "description": "Their own sentence that decides this, exactly."},
                "decision": {"type": "string"},
                "choice": {"description": "Option ids, or for a step the option chosen."},
                "text": {"type": "string"},
                "goal": {"type": "string"}, "quest": {"type": "string"},
                "step": {"type": "string"}, "do": {"type": "string"},
                "note": {"type": "string"}, "change": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"}, "who": {"type": "string"},
                "how": {"type": "string"}, "ask": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "outcome": {"type": "string"}, "kind": {"type": "string"},
                "stream": {"type": "string"}, "after": {"type": "string"},
                "first": {"type": "boolean"}, "deadline": {"type": "string"}},
             "required": ["action"]},
            self._delegate_act,
            brief="Carry out what this writer decided, within the authority ‹owner› gave them",
        )

    def _sharing_tools(self) -> None:
        """A task's pages made public or taken down, shared with one person, and who can see them; run in
        `toolsets/sharing.py`."""
        # A task's pages, public. The same sharing the Share button in the
        # top bar does, one page at a time, done for a whole task because
        # the person asked for it out loud (`rouh/sharing.py`). The rules
        # are written here and in the system prompt both, because the one
        # that is forgotten is the one that publishes somebody's runway.
        self._own(
            "publish_task",
            "Make a task's pages public, or take them down again. Public means "
            "exactly that: anybody who is sent the link can read the page without "
            "signing in, including anybody they forward it to, and a copy they "
            "save cannot be taken back.\n"
            "- Only ever on the person's own words, \"make task 56 public\", "
            "\"share that page\". Never because something looks shareable, and "
            "never offer to.\n"
            "- Before calling this with access on, call check_task_sharing, then say "
            "out loud which task and which pages are about to be public and that "
            "anyone with the link can read them without signing in, and wait for "
            "their yes. The same standing rule as sharing a file in their Drive.\n"
            "- Money, runway, burn, revenue, personal health detail and anybody's "
            "private contact details are never published without their own yes. "
            "check_task_sharing says which of those the task's notes or pages hold, "
            "and this refuses until agreed_to names each one. Say the specific "
            "point out loud first - \"its page lists the ticket prices\" - and pass "
            "it only once they have said yes to that point itself.\n"
            "- access off takes the task down at once and is always allowed: do it "
            "when asked, without asking first.\n"
            "It puts the links on the screen itself. Never read one out.\n"
            "What goes public is the task's built pages, as they are on disk, "
            "each with a link of its own and no Ask AI on it; never its notes, "
            "its chat or anything else in the workspace. A step written as notes "
            "on Rouh has no built page and cannot be published this way.\n"
            "A testing run (its address /evolution/testing/63, or \"testing run 63\") is "
            "published the same way, as task: its one link, read only, showing the run as it "
            "is each time it is opened: its steps, screenshots and problems.",
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": ("The task, as the person named it: its "
                                        "number \"56\", a step's number \"56-01\" "
                                        "for that step alone, or its path in the "
                                        "workspace."),
                    },
                    "access": {
                        "type": "string",
                        "enum": ["on", "off"],
                        "description": ("on makes it public, off takes it down again. "
                                        "Default on."),
                    },
                    "pages": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": ("Only these pages of it, each by its step's "
                                        "number \"56-01\" or by the page's path. "
                                        "Leave it out for the whole task: every page "
                                        "it has."),
                    },
                    "agreed_to": {
                        "type": "array",
                        "items": {"type": "string",
                                  "enum": list(sharing.KINDS)},
                        "description": ("Which of money, health and contact details "
                                        "the person has said yes to publishing, after "
                                        "you named each one out loud. Leave it out "
                                        "until they have."),
                    },
                },
                "required": ["task"],
            },
            self._publish_task,
            brief="Make a task's pages public, or take them down",
        )
        self._own(
            "check_task_sharing",
            "Whether a task's pages are public right now, and the link of each one "
            "that is, and who the task or its pages are shared with by email, each "
            "with what they can do: view or edit. People shared with by email sign in "
            "with rouh.land as that address to open it. It reads; it changes nothing. Use "
            "it for \"is that public\", \"who can see this page\", \"can my brother "
            "edit it\", and before publish_task, because it also "
            "says what publishing would put out and whether the task's notes or "
            "pages hold money, health detail or private contact details, each of "
            "which needs its own yes. If the person wants a link, put it on the "
            "screen with show_on_screen; never read it out. A testing run is checked "
            "the same way: pass its address, /evolution/testing/63, as task.",
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": ("The task: its number \"56\", a step's "
                                        "number \"56-01\", or its path in the "
                                        "workspace."),
                    },
                },
                "required": ["task"],
            },
            self._check_task_sharing,
            brief="Whether a task's pages are public, and who they are shared with",
        )
        # A task, or one page of it, shared with one person by email, the
        # way the Share panel's Invite does it, and always with the email
        # (fr_55056f9ffcc2): asked from a chat or done by something
        # scheduled, there is no box to untick, so the person is told.
        self._own(
            "share_with_person",
            "Share a task, or one page of it, with one person by their email address, "
            "and email them the link. It is not public: only that person, signed in "
            "with that address, can open it. What they may do is role, and role "
            "follows what the person asked: \"editable\", \"so he can edit\", \"let "
            "her change it\", \"edit access\" is edit; anything else is view. A whole "
            "task shared with edit lets them change every page of it and of its "
            "subtasks with Ask AI, and read its notes; with view they read it all. "
            "This is how a task is shared to be edited: never make a copy of it "
            "anywhere else, such as a Google Doc, unless the person asks for one. "
            "The email always goes, from Rouh's own address and in the person's name, "
            "and says what they can do, with the link. They sign in with rouh.land as "
            "that address (an email link, no password), or create a rouh.land account "
            "themselves if they have none, then open what was shared; opening the link "
            "never makes an account anywhere. No account is made on this Rouh, and only what was "
            "shared with that address opens to them. Only a Connected Rouh can do this: "
            "a Rouh On its own answers that it cannot share privately, and then the way "
            "is a public link (publish_task). Sharing it again with "
            "the same address changes what they may do and sends the email again. "
            "It writes the one permission record every check reads (DELEGATION.md): "
            "a share of a task reaches its subtasks and pages, a share of a quest its "
            "goals too, and a share on something under it says what that one is. "
            "decide (only for one of the person's trusted contacts, only over a task, "
            "goal, quest or step) lets them decide there for the person as well; the "
            "same as delegate grant.\n"
            "- Only on the person's own words naming what and who: \"share task 56 "
            "with sam@example.org\". In something scheduled, only what their own "
            "words stored with it asked for. Never because somebody seems to want it.\n"
            "- Use the address they said, or the one on that contact's card. If you "
            "are not sure which address, ask; never guess one.\n"
            "- For a link anybody can open, use publish_task instead.\n"
            "- A testing run is shared the same way: pass its address, "
            "/evolution/testing/63 (or \"testing run 63\"), as task. They see the run live, "
            "never a copy: its steps, screenshots and problems. view reads it; edit also "
            "lets them add notes to its problems, which appear in each problem's "
            "discussion. Sharing it again changes what they may do; taking it away is the "
            "Share panel on the run's own page.\n"
            "Say in your reply that the email went, and to whom. Never read a link out.",
            {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": ("The task, as the person named it: its "
                                        "number \"56\", a subtask's number "
                                        "\"56-01\", or its path in the workspace."),
                    },
                    "page": {
                        "type": "string",
                        "description": ("Only this one page of it, by its step's "
                                        "number \"56-01\" or by the page's path. "
                                        "Leave it out to share the whole task: its "
                                        "pages, its notes and its subtasks."),
                    },
                    "email": {
                        "type": "string",
                        "description": "The one address to share it with.",
                    },
                    "message": {
                        "type": "string",
                        "description": ("A few words from the person to put in the "
                                        "email, in their own voice, when they said "
                                        "something to pass on. Leave it out "
                                        "otherwise."),
                    },
                    "role": {
                        "type": "string",
                        "enum": ["view", "edit", "decide"],
                        "description": ("What they may do, as the person asked: "
                                        "edit when they said editable, edit, change "
                                        "or the like; otherwise view. For one page, "
                                        "view reads it and asks Ask AI about it, and "
                                        "edit changes it with Ask AI too. For a whole "
                                        "task, view reads it, and edit changes every "
                                        "page of it and of its subtasks with Ask AI. "
                                        "decide only when they said the contact "
                                        "decides for it. Default view."),
                    },
                },
                "required": ["task", "email"],
            },
            self._share_with_person,
            brief="Share a task or page with one person by email",
        )

    # --- Google: mail, Drive and Docs, for the connected account -------------

    def _google_tools(self) -> None:
        """Everything Rouh can do with the connected Google account.

        Reading and writing, both. Fourteen of these write: they send mail,
        change mail, edit a document, write or upload a file, make a folder,
        change who can open one, put an event on a calendar, change one or
        delete one, or add a shared calendar to the account's list. There is
        no confirmation prompt anywhere near them on purpose: Rouh is a voice
        assistant, so it asks the person out loud before it calls one and says
        what it did afterwards. Deleting an event is the one that makes it do
        so in two calls rather than trusting a sentence to (`delete_calendar_event`).
        What makes that safe to do is the sentence in each description - every
        tool that writes says so in its first line, because the assistant
        decides which one to call and the person hears only that sentence - and
        the audit trail underneath, which records every write as it happens.

        Declared as soon as the Google pieces are wired in, even before
        anybody has connected an account, so the assistant can say what is
        missing rather than behaving as though mail does not exist.
        """
        self._mail_reading_tools()
        self._mail_sending_tools()
        self._mail_changing_tools()
        self._inbox_card_tools()
        self._drive_tools()
        self._docs_tools()
        self._calendar_blocks_tool()
        self._people_mail_tools()
        self._contact_lookup_tools()
        self._open_mail_tools()
        self._calendar_lookup_tools()
        self._docs_writing_tools()
        self._calendar_tools()

    async def add_mcp_servers(self) -> list[str]:
        """Open the MCP servers and put their tools in the list.

        Two kinds: the servers the installation's setting names (`ROUH_MCP_SERVERS`,
        `ROUH_MCP_CONFIG`), offered to everybody as they always were, and the servers people
        connected on Anatomy, Connections, MCP servers (`rouh/mcp_servers.py`), each offered
        only in its own person's turns. Called once at start-up rather than in `_build`,
        because talking to a server is asynchronous and the registry is built while the
        process is still coming up. A server that will not open is written down with why
        (`mcp_live`) and left out, so this can never stop Rouh starting.

        Returns the names it added, for the start-up log.
        """
        from . import mcp, mcp_servers

        added: list[str] = []
        for server in mcp.configured(self.cfg):
            got = await self.mcp_attach(server, source="settings")
            added += got.get("names") or []
        try:
            saved = await asyncio.to_thread(mcp_servers.all_enabled)
        except Exception:
            log.exception("the saved MCP servers could not be read")
            saved = []
        for row, server in saved:
            got = await self.mcp_attach(server, source="saved", owner=(row.org_id, row.user_id),
                                        ask_first=row.ask_first, row_id=row.id)
            await asyncio.to_thread(mcp_servers.note_opened, row.id, got)
            added += got.get("names") or []
        return added

    def _mcp_lock(self) -> asyncio.Lock:
        lock = getattr(self, "_mcp_attach_lock", None)
        if lock is None:
            lock = self._mcp_attach_lock = asyncio.Lock()
        return lock

    async def mcp_attach(self, server, *, source: str, owner: tuple | None = None,
                         ask_first: bool = False, row_id: int = 0) -> dict:
        """Open one MCP server and put its tools in the list, live, with no restart.

        A server already open under the same name is shut first, so this is also how a
        changed server takes effect. What happened is kept in `mcp_live` for the page:
        connected with its tools, or failing with why, in plain words. Returns that entry.
        """
        from . import mcp, mcp_servers

        key = mcp.safe_name(server.name)
        async with self._mcp_lock():
            await self._mcp_drop(key)
            connection = mcp.Connection(server)
            entry = {"name": key, "source": source, "owner": tuple(owner) if owner else None,
                     "ask_first": bool(ask_first), "row_id": row_id, "connection": None,
                     "tools": [], "names": [], "error": "", "at": time.time(), "kind": server.kind}
            try:
                tools = await asyncio.wait_for(connection.open(mcp.START_TIMEOUT),
                                               mcp.START_TIMEOUT + 5)
            except BaseException as exc:
                if isinstance(exc, asyncio.CancelledError):
                    with contextlib.suppress(Exception):
                        await connection.close()
                    raise
                entry["error"] = mcp_servers.plain_error(exc, server)
                log.warning("the MCP server %r would not start (%s: %s)", server.name,
                            type(exc).__name__, exc)
                with contextlib.suppress(Exception):
                    await connection.close()
                self.mcp_live[key] = entry
                return entry
            entry["connection"] = connection
            entry["tools"] = [{"name": mcp.plain_name(d["name"]),
                               "description": mcp_servers.own_description(d.get("description", ""))}
                              for d in tools]
            for definition in tools:
                name = definition["name"]
                if name in self._handlers:
                    log.warning("two tools are both called %s; the second is left out", name)
                    continue
                self._defs.append(definition)
                self._handlers[name] = self._mcp_caller(connection, name)
                entry["names"].append(name)
            self.mcp.append(connection)
            self.mcp_live[key] = entry
            log.info("MCP server %r (%s): %d tool%s", server.name, source, len(entry["names"]),
                     "" if len(entry["names"]) == 1 else "s")
            return entry

    async def mcp_detach(self, name: str) -> None:
        """Take one MCP server's tools out of the list and shut it, live."""
        from . import mcp

        async with self._mcp_lock():
            await self._mcp_drop(mcp.safe_name(name))

    async def _mcp_drop(self, key: str) -> None:
        entry = self.mcp_live.pop(key, None)
        if not entry:
            return
        gone = set(entry.get("names") or [])
        if gone:
            self._defs = [d for d in self._defs if d.get("name") not in gone]
            for name in gone:
                self._handlers.pop(name, None)
        connection = entry.get("connection")
        if connection is not None:
            self.mcp = [c for c in self.mcp if c is not connection]
            try:
                await connection.close()
            except Exception:
                log.warning("the MCP server %s did not shut down cleanly", key, exc_info=True)

    def _mcp_entry_of(self, name: str) -> dict | None:
        from . import mcp

        if not mcp.is_mcp(name):
            return None
        entry = self.mcp_live.get(mcp.server_of(name))
        return entry if entry and name in (entry.get("names") or []) else None

    def _mcp_theirs(self, name: str) -> bool:
        """Whether this turn may see an MCP tool: a server a person connected is theirs alone.

        A server from the installation's setting is everybody's, as it always was. A turn with
        nobody speaking (one Rouh started itself) is the installation's own and sees them all.
        """
        entry = self._mcp_entry_of(name)
        if entry is None or not entry.get("owner"):
            return True
        who = tenancy.speaker()
        if who is None:
            return True
        return (str(who.org_id), str(who.user_id)) == tuple(entry["owner"])

    def _mcp_asks_first(self, name: str) -> bool:
        entry = self._mcp_entry_of(name)
        return bool(entry and entry.get("ask_first"))

    def _program_jobs(self) -> None:
        """The person's work and Rouh's own changes, where there is no crew to start them.

        On the server these are the crew's tools, and `starting.start` hands every one of them
        to the one program anyway. In the containers every Rouh instance runs there is no crew
        (`ROUH_DELEGATE=0`), so until 29 October 2026 Rouh there could start no job for the
        person at all but by `one_start`, which is only for runs asked for by name, and could
        not change its own code (CONTAINERS.md, `crew.tools`, `self.improve`). So they are
        declared here too, once the program is paired: `assistant_job` and `check_tasks`, and
        `improve_myself` where a protected core checks what a run proposes (guard/README.md).
        `delegate_task`, which administers the machine itself, stays the server's.
        """
        if getattr(self.cfg, "shell_in_worker", False) and self.cfg.enable_shell \
                and "run_command" not in self._handlers:
            self._declare_run_command()
        if self.crew is not None or "assistant_job" in self._handlers:
            return
        if getattr(self.cfg, "assistant_repo", ""):
            self._declare_assistant_job()
        self._declare_check_tasks()
        from . import guardface

        if guardface.expected():
            self._declare_improve_myself()

    def _declare_run_command(self) -> None:
        self._own(
            "run_command",
            "Run a command on the server and read the answer straight back, without starting a "
            "worker. What it may run depends on the owner's Permissions mode, which your "
            "instructions say. In Unrestricted, in the owner's own chat: any command, whole, "
            "through bash - it may write, chain, redirect, pipe and use the network, the way the "
            "owner's own runs do, and it is written into What Rouh did; only what deletes their "
            "data for good, or gives an outsider access, waits for their yes. In a chat it is for a "
            "quick look or one quick command; work goes to a job. Otherwise "
            "it is read-only, for looking: disk space, services, logs, what is in a directory. "
            "The read-only commands: ls, cat, head, tail, wc, grep, "
            "rg, find (no -exec), jq, sort, uniq, cut, tr, diff, stat, tree, file, df, du, "
            "free, ps, uptime, systemctl status and its other reading verbs, journalctl, "
            "git's reading verbs (log, show, status, diff, blame, grep ...), ip and ss to "
            "look, dpkg -l/-L/-s/-S, openssl x509 -noout, nginx -t, piped together with | "
            "(`grep -rn x /path | head -20`). Not awk, sed, curl or env, and no network; "
            "anything that writes goes to delegate_task or a job. timeout is in seconds "
            "(Unrestricted only, default 60, at most 300). Every message Rouh sent to somebody "
            "other than ‹owner› - a "
            "case's reply, acknowledgement or update, on Telegram or by email - is one "
            "JSON line, whole text, channel, recipient, the provider's message id and "
            f"the case key, in {os.path.join(getattr(self.cfg, 'logs_path', '') or '.', 'sent.log')} (grep "
            "it for a case key or message id), and a 'rouh.sent' line in Rouh's own "
            "log, rouh.log in its logs folder (/var/www/rouh/logs on a server, /data/rouh/logs in the "
            "containers, where commands run in the worker and cannot read it).",
            {
                "type": "object",
                "properties": {"command": {"type": "string"},
                               "timeout": {"type": "number"}},
                "required": ["command"],
            },
            self._run_command,
            brief="Run a command on the server",
        )

    def _declare_assistant_job(self) -> None:
        self._own(
            "assistant_job",
            "Hand a job to the person's own assistant: Claude Code running as a "
            "worker on this server, in its own checkout of their assistant "
            "workspace, under that workspace's own rules. All of the person's "
            "real work goes here: anything that makes or changes something (a "
            "page, a document, a draft, a plan, code, a file), anything with "
            "several steps or longer than about a minute, and anything that "
            "needs the workspace's skills. Research and comparisons always come "
            "here, however quick, and come back as a task or a subtask, never "
            "as a card. You decide this, never the person: "
            "they never name this tool and are never asked to choose. Returns "
            "an id and how the job is. When the job finishes, its result comes back "
            "to the screen by itself, whether a page, changed files or only an "
            "answer, and you are told so you can say it, in the conversation it "
            "was asked in, General included. Say in one short "
            "sentence what became of it. " + HAND_OVER + " You do not need to know "
            "where the file or the code is: the job finds it, so do not search for it or ask the "
            "person where it is. Keep only a quick answer or one quick single action. "
            + ("Fixing this server is delegate_task" if "delegate_task" in self._handlers
               else "Fixing this server comes here too")
            + ", and changing Rouh's own code is improve_myself.",
            {
                "type": "object",
                "properties": {
                    "model": RUN_MODEL_PROPERTY,
                    "request": {
                        "type": "string",
                        "description": HAND_OVER_BRIEF,
                    },
                    "title": {
                        "type": "string",
                        "description": "Four or five words for the card.",
                    },
                    "agent": {
                        "type": "string",
                        "enum": ["claude", "codex"],
                        "description": (
                            "Which agent does the work. Leave it out: it "
                            "is Claude Code, unless the person asks for "
                            "Codex or an OpenAI model. Asking for an "
                            "OpenAI model by name counts as asking for "
                            "Codex: Astra (gpt-6-astra), Sol (gpt-6.1-sol), "
                            "Luna, Terra, or 'with OpenAI'. Send \"codex\" "
                            "then, and pass the named model id in model. The run is Codex on the ChatGPT "
                            "subscription with that model; a request that "
                            "names one becomes Codex by itself when you "
                            "leave this out. Never start Claude Code to call "
                            "codex exec inside the job. Send \"claude\" only "
                            "when the OpenAI model is what the work is about "
                            "rather than who does it."
                        ),
                    },
                    "billing": BILLING_PROPERTY,
                    "files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "The files or folders in the workspace the job is "
                            "expected to touch, such as a task folder, when you "
                            "can name them. A job that says where its work is "
                            "waits for another job working in the same place "
                            "instead of both starting and colliding at the end. "
                            "Leave it out when you do not know."
                        ),
                    },
                    "boxes": BOXES_PROPERTY,
                },
                "required": ["request"],
            },
            self._assistant_job,
            brief="Hand real work and research to a job in the person's workspace",
        )

    def _declare_check_tasks(self) -> None:
        self._own(
            "check_tasks",
            "What the background workers are doing right now, and what they have "
            "finished. A worker marked 'waiting' has stopped and is asking a "
            "question; the question itself is included. A job marked "
            "'needs_a_decision' has finished good work that will not go onto main "
            "because something landed there that collides with it: its question and "
            "its four choices are on the row, and answer_conflict is how it is "
            "answered. A run marked 'idle' has finished its turn and is still open, "
            "not done: it waits at its prompt, and reply_to_task carries it on. "
            "A run marked 'queued' has not started: waiting_for says what it waits for "
            "and behind names the runs ahead of it; it starts by itself. "
            "A job marked 'stopped' was stopped on purpose before it finished, for the reason in "
            "stopped_because: never call it done or finished. "
            "actual_model is confirmed by the Codex session; model is the requested choice. "
            "Never say a job is stuck without saying what it is stuck on.",
            {
                "type": "object",
                "properties": {"id": {"type": "string", "description": "One worker, or omit for all."}},
            },
            self._check_tasks,
            brief=FAMILY["workers"],
        )

    def _declare_job_status(self) -> None:
        """Declared on every Rouh: the register of runs is there whether or not a crew is."""
        self._own(
            "job_status",
            "Everything about one job or one-program run in one call: its state with the times, "
            "a question it waits on word for word with its choices, the last lines of its screen, "
            "its commits with their messages and whether they are on main and in the build "
            "running, the files it touched, its final report, and whether a 'called over' or "
            "died notice about it was wrong. Use it first for 'what is going on with job X', "
            "instead of check_tasks, look_at_task, read_task_log and what_task_changed.",
            {
                "type": "object",
                "properties": {"job": {"type": "string", "description": (
                    "The job's id, its first few characters, or words of its title. Leave it "
                    "out for the newest job started from this chat, or the newest anywhere.")}},
            },
            self._job_status,
            brief="One job or run in one call: state, question, screen, commits, report",
        )

    def _declare_improve_myself(self) -> None:
        self._own(
            "improve_myself",
            "Change Rouh's own code. Use this when asked to add, fix or alter "
            "something about how you yourself work. The person's own code and files, any file or "
            "folder they name that is not said to be Rouh's, are assistant_job's. It starts a worker on your "
            "repository that makes the change, proves it in a real browser, and "
            "lands it, which puts it live (on main through land.sh where Rouh runs from a "
            "checkout; through the protected core's checks, as a new undo point, where Rouh "
            "runs in containers). Do NOT "
            "call deploy_myself afterwards: a change that landed is already live or "
            "is already reported as not live, and outside General you are told "
            "which and what was pushed. When the person rejects a gene (a feature in Mutations) "
            "and says why, call reject_gene instead. " + HAND_OVER,
            {
                "type": "object",
                "properties": {
                    "model": RUN_MODEL_PROPERTY,
                    "agent": RUN_AGENT_PROPERTY,
                    "change": {
                        "type": "string",
                        "description": HAND_OVER_BRIEF,
                    },
                    "title": {"type": "string", "description": "Four or five words."},
                    "files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": 'The files or folders the change is expected to touch, as paths inside the repository, when you can name them. A job that says where its work is waits for another job working in the same place instead of both starting and one of them finding at the end that its work will not go onto main. Leave it out when you do not know; a guess that is wrong costs a wait, and naming half the repository says nothing.',
                    },
                },
                "required": ["change"],
            },
            self._improve_myself,
            brief="Change Rouh's own code",
        )

    def _mcp_caller(self, connection, name: str):
        """One handler for one namespaced MCP tool.

        A failing server comes back as a sentence rather than an exception, the
        same as any other tool here: a turn that can say "that server is not
        answering" is better than a turn that ends.
        """
        async def call(args, emit):
            try:
                return await connection.call(name, args or {})
            except Exception as exc:
                log.warning("the MCP tool %s failed: %s", name, exc)
                return (f"The MCP server {connection.server.name!r} could not answer "
                        f"that: {type(exc).__name__}: {exc}")

        return call

    async def close_mcp(self) -> None:
        """Shut down every MCP server this process started, and only those."""
        for key in list(getattr(self, "mcp_live", {})):
            await self._mcp_drop(key)
        for connection in getattr(self, "mcp", []):
            try:
                await connection.close()
            except Exception:
                log.warning("an MCP server did not shut down cleanly", exc_info=True)
        self.mcp = []

    def definitions(self) -> list[dict]:
        """The tools this turn may call.

        All of them, except in a turn about somebody else's email, which is
        held to the few that email may reach (`mail_turn.MAY_USE`). The model
        is not shown the rest, and `call` refuses them anyway.
        """
        turn = mail_turn.now()
        # A guest's message, in a shared page's room: only their grant's tools, and nothing else is even named
        # (`rouh/senders.py`). First, so no other rule below can add one back.
        from . import senders

        if senders.guest() is not None:
            return [d for d in senders.tool_definitions(self) if d.get("name") != "web_search"]
        defs = self._defs
        # A person's own MCP servers only in their own turns (`_mcp_theirs`).
        if self.mcp_live:
            defs = [d for d in defs if self._mcp_theirs(d.get("name", ""))]
        # Synapse's tools only in a Synapse dataset's own chat.
        from .synapse import chat as synapse_chat
        # And the meeting library's two only where this Rouh has a library (`synapse/sources/meetings.py`).
        from .synapse.sources import meetings as library
        defs = [d for d in defs if synapse_chat.visible(d.get("name", "")) and library.visible(d.get("name", ""))]
        if protected.away():
            # A turn time started, with nobody watching: the tools of the two
            # groups it may never use are not offered, and `call` refuses them
            # and the arguments that reach into those groups anyway
            # (`rouh/protected.py`).
            defs = [d for d in defs if protected.offered(d.get("name", ""))]
            # What goes on the person's own words stored with the scheduled work takes
            # them as his_words (`protected.OWN_WORDS`).
            defs = [_with_his_words(d) for d in defs]
        elif turn is not None and turn.from_owner:
            # The person's own email: a rule is changed on words quoted from it
            # (`protected.rule_held`), so the rule tools take them.
            defs = [_with_his_words(d) if d.get("name") == "agent_instructions" else d
                    for d in defs]
        # A beat of the heartbeat, or a note answered in its chat: only what it may do by
        # itself is offered, and `call` refuses the rest (`rouh/heartbeat.py`). Outside
        # one, its own tools are not offered at all.
        defs = [d for d in defs if heartbeat.offered(d.get("name", ""))]
        # The tools only the Rouh that makes Rouh's releases can use (`RELEASE_MAKER_ONLY`), read
        # without asking its protected core: on every other Rouh they are not even named.
        from . import base_patches
        if not base_patches.known_to_make_releases():
            defs = [d for d in defs if d.get("name") not in RELEASE_MAKER_ONLY]
        # The gap tracker only where it runs (`rouh/lean.py`), read without the database.
        from . import lean
        if not lean.peek_runs("gap_tracker"):
            defs = [d for d in defs if d.get("name") != "show_the_gaps"]
        # A turn on the stage in demo mode: only the tools that see nothing of the person's but
        # what was approved, and `call` refuses the rest (`rouh/demo.py`).
        if demo.on_stage():
            defs = [d for d in defs if demo.tool_allowed(d.get("name", ""))]
        if turn is None:
            defs = [d for d in defs if d.get("name") not in mail_turn.CASE_ONLY]
        else:
            defs = [d for d in defs if turn.may_use(d.get("name", ""))]
        return _unique_by_name(defs)

    def names(self) -> list[str]:
        return [d.get("name", "") for d in self.definitions()]

    def entries(self) -> list:
        """The tools this turn may call, as `toolsearch.Tool`s: each with its area
        and its one line for the catalogue, whichever provider is asked.

        The same tools as `definitions`, in the same order, which is the order
        the catalogue lists them in and the order a request declares them in.
        """
        from . import toolsearch

        return [toolsearch.tool_from(d, **self._meta.get(d.get("name", ""), {}))
                for d in self.definitions()]

    def all_entries(self) -> list:
        """Every tool this Rouh has, as `toolsearch.Tool`s, whatever this turn may call: the
        list Anatomy, Behaviour, Permission gates switches gates on (`rouh/gates.py`)."""
        from . import toolsearch

        return [toolsearch.tool_from(d, **self._meta.get(d.get("name", ""), {}))
                for d in _unique_by_name(self._defs)]

    def _side_off(self, name: str) -> str:
        """Why this tool cannot be called in the chat being answered, or "": its side of Chat Options, Rouh
        Tools or LLM Tools, is off there (`rouh/toolsides.py`). Such a tool is only ever declared for the
        calls already in the history, and this is what stops it being called again."""
        from . import reading, toolsides

        chat = self.memory.answering_chat() if self.memory is not None else ""
        if not chat:
            return ""
        try:
            reads = reading.switches(chat)
        except Exception:  # noqa: BLE001 - a tool is never lost to its settings
            log.exception("the tool switches of chat %s could not be read", chat)
            return ""
        side = toolsides.side_of(name, self._meta.get(name, {}).get("area"))
        if not side or reads.get(side + "_tools", True):
            return ""
        return (f"{toolsides.NAMES[side]} are turned off in this chat's Chat Options, so {name} cannot be "
                "called here. Answer without it, and say so if it was needed.")

    async def _unrestricted_passes(self, name: str, args, emit) -> int | None:
        """Whether a tool the owner's own gates (or an MCP server's Ask first) would stop runs at
        once instead, because this is the owner's own chat and their mode is Unrestricted
        (`rouh/unrestricted.py`). The server's ROUH_CONFIRM_TOOLS always asks, and so does what
        every mode still asks (`unrestricted.STILL_ASKS`). Written into What Rouh did: the row's
        id (0 when it could not be written), or None when the gate asks."""
        from . import gates
        from .tenancy import SPEAKER

        if {name, mail_sends.as_send(name, args)[0]} & gates.from_server(self.cfg):
            return None
        who = SPEAKER.get()
        try:
            if not await asyncio.to_thread(unrestricted.for_chat, who):
                return None
            if await asyncio.to_thread(unrestricted.still_asks, name, args, who):
                return None
            chat = self.memory.answering_chat() if self.memory is not None else ""
            return await asyncio.to_thread(
                unrestricted.record, who, via="chat", where=chat, title="", tool=name,
                args=args or {}, what=(worklabel.describe_step(name, args).get("what") or name),
                why="Your own chat, in Unrestricted: its gate was not asked.", result="Run in the chat.")
        except Exception:  # noqa: BLE001 - the gate asks as before
            log.exception("whether %s passes under Unrestricted could not be read", name)
            return None

    def _asked_as(self, name: str, args, judged: set[str]) -> dict:
        """What the person is asked about a held call: what it would do, and the one true reason it is
        asked - what every mode asks, this server's own settings, the connection's Ask first, or the
        person's own switch on Permission gates."""
        from . import gates
        from .tenancy import SPEAKER

        who, label = SPEAKER.get(), name.replace("_", " ")
        kept = unrestricted.still_asks(name, args, who) if unrestricted.for_chat(who) else ""
        if kept:
            why, at = unrestricted.WHY_ASKED[kept], "/anatomy/behaviour/permissions"
        elif judged & gates.from_server(self.cfg):
            why, at = f"This server's own settings make Rouh ask before {label}.", "/anatomy/behaviour/gates"
        elif self._mcp_asks_first(name):
            why, at = "This connection is set to ask you first.", "/anatomy/connections/mcp"
        else:
            why, at = f"You set {label} to ask you first, on Permission gates.", "/anatomy/behaviour/gates"
        return permissions.ask_about(worklabel.describe_step(name, args),
                                     unrestricted.deletion_title(name, args), why, at)

    async def call(self, name: str, args, emit, *, call_id: str = ""):
        # A guest's turn calls its grant's tools and nothing else, however it was asked to (`rouh/senders.py`).
        # Before anything else is looked up, so a refused call has no effect of any kind.
        from . import senders

        if not senders.may_use(name):
            log.warning("a guest's turn was refused %s", name)
            return untrusted.ours(senders.refused(name))
        handler = self._handlers.get(name)
        if handler is None:
            return f"There is no tool called {name}."
        if not self._mcp_theirs(name):
            return f"There is no tool called {name}."
        off = await asyncio.to_thread(self._side_off, name)
        if off:
            return untrusted.ours(off)
        if demo.on_stage():
            if not demo.tool_allowed(name):
                return untrusted.ours(demo.refused(name))
            asked = args.get("path") if isinstance(args, dict) else ""
            if name in ("read_workspace", "show_workspace_page") and (
                    not asked or not demo.readable(str(asked))):
                return untrusted.ours(
                    "In demo mode only the tasks approved for the demo can be read or shown: "
                    "give the path of a file inside one of them. Searching the whole workspace "
                    "is not available while it is on.")
        # An incognito chat writes nothing to the person's memory, thoughts or tasks (`rouh/incognito.py`).
        from . import incognito

        quiet = "" if name not in incognito.WRITES else await asyncio.to_thread(
            lambda: incognito.refuses(name, self.memory.answering_chat() if self.memory is not None else ""))
        if quiet:
            return untrusted.ours(quiet)
        turn = mail_turn.now()
        if turn is not None and not turn.may_use(name):
            return untrusted.ours(mail_turn.refused(name))
        if turn is not None and turn.dry and name not in mail_turn.DRY_READS:
            # A Test of the case (`rouh/case_dry_run.py`): written down, never done.
            return untrusted.ours(turn.record_dry(name, args))
        if turn is None and name in mail_turn.CASE_ONLY:
            return untrusted.ours(f"{name} is only for a turn about a trusted "
                                  "contact's email.")
        # The heartbeat's rules first: stricter than the two groups below, and a
        # refusal names the approval queue (`rouh/heartbeat.py`).
        held_back = heartbeat.check(name, args)
        if held_back:
            log.info("a heartbeat turn was refused %s: %s", name, held_back)
            heartbeat.refused(name)
            return untrusted.ours(held_back)
        held_back = protected.check(name, args)
        if held_back:
            log.info("an unattended turn was refused %s: %s", name, held_back)
            return untrusted.ours(held_back)
        # A turn started by a message Mini Me sent by itself does nothing only the owner can say yes to (`rouh/chief_guess.py`).
        from . import chief_guess

        held_back = chief_guess.refused(name, args)
        if held_back:
            log.info("a turn Mini Me started was refused %s", name)
            return untrusted.ours(held_back)
        from .synapse import chat as synapse_chat
        if not synapse_chat.visible(name):
            return untrusted.ours(f"{name} works only in a Synapse dataset's own chat.")
        if name in RELEASE_MAKER_ONLY:
            from . import base_patches
            if not await asyncio.to_thread(base_patches.makes_releases):
                return untrusted.ours(f"{name} works only on the Rouh that makes Rouh's releases.")
        # Named tools stop here and ask. Nothing is asked about unless it is
        # named, so with nothing configured the behaviour below is what it
        # always was (rouh/permissions.py). The names are the server's
        # (ROUH_CONFIRM_TOOLS) and the owner's own, from Anatomy, Behaviour,
        # Permission gates, read for every call so a switch there takes effect
        # on the next one (rouh/gates.py).
        # And the tools of an MCP server a person connected with Ask first on, which is how
        # it starts (`rouh/mcp_servers.py`).
        from . import gates
        free_row = None
        # A gate on send_mail holds a send from Rouh's rouhmail.com address too (`rouh/mail_sends.py`).
        judged = {name, mail_sends.as_send(name, args)[0]}
        if (judged & set(await gates.live(self.gated)) or self._mcp_asks_first(name)) and \
                (free_row := await self._unrestricted_passes(name, args, emit)) is None:
            said = await asyncio.to_thread(self._asked_as, name, args, judged)
            verdict = await self.gate.ask(name, said, emit, call_id=call_id,
                                          args=args if isinstance(args, dict) else None)
            if verdict != permissions.ALLOW:
                # An answer, not a failure. A tool that reports an error gets
                # tried again; one that reports "they said no" gets talked
                # about.
                return untrusted.ours(self.gate.refusal(name, said, verdict))
        # The work of somebody else's message: checked again on these very arguments, against
        # what Rouh's code authorised for the asks it does, immediately before it runs, and
        # claimed, so a retry of the same call is never done twice (CAPABILITIES.md).
        use_id = 0
        if turn is not None and turn.mode and not turn.dry:
            from . import capability_grants

            gate = await asyncio.to_thread(capability_grants.check_turn_call, turn, name,
                                           args or {})
            if not gate.get("ok"):
                return untrusted.ours(gate.get("reason") or "Not done.")
            if gate.get("done"):
                return untrusted.ours(gate.get("result") or "Done already.")
            use_id = int(gate.get("use_id") or 0)
        made = turn.made if turn is not None else 0
        # No tool call can switch the owner's mode, whatever it runs (`unrestricted.CALLING`).
        from . import unrestricted as _unres

        calling = _unres.CALLING.set(name or "a tool")
        # A job started by this call is looked at before it is answered (`rouh/start_check.py`).
        looked = start_check.LOOK.set(True)
        # A gate not asked under Unrestricted: what the tool keeps to undo goes on its row.
        steps: list = []
        collecting = _unres.UNDO.set(steps) if free_row else None
        try:
            if asyncio.iscoroutinefunction(handler):
                out = await handler(args or {}, emit)
            else:
                out = await asyncio.to_thread(handler, args or {}, emit)
            if free_row:
                await asyncio.to_thread(_unres.ran, tenancy.SPEAKER.get(), free_row,
                                        result=str(out), steps=steps)
        except BaseException:
            if use_id:
                from . import capability_grants

                await asyncio.to_thread(capability_grants.finish, capability_grants._turn_who(
                    turn), use_id, ok=False, result="It stopped with an error.")
            raise
        finally:
            _unres.CALLING.reset(calling)
            start_check.LOOK.reset(looked)
            if collecting is not None:
                _unres.UNDO.reset(collecting)
        if use_id:
            from . import capability_grants

            # It did what it was claimed for when it made something (`mail_cases.note_work`):
            # otherwise the claim is freed, and a grant allowed once may be used again.
            await asyncio.to_thread(capability_grants.finish, capability_grants._turn_who(turn),
                                    use_id, ok=turn.made > made, result=str(out)[:4000])
        # In a turn a reminder started, what it did goes on the reminder's
        # row for the list to show (`reminders.HANDLING`); nothing otherwise.
        reminders.noted(name, args, out)
        # And in a beat, what it started and made is its own (`heartbeat.noted`).
        heartbeat.noted(name, args, out)
        # Google missing, and somebody watching: Settings, Google, opened for them (`rouh/google_needed.py`).
        await self._google_needed(name, out, emit)
        # Somebody else's words go back in a box of their own, with the
        # standing rule about them in the system prompt (rouh/untrusted.py).
        # Here rather than in each handler on purpose: a handler is a place to
        # forget, and the one that is forgotten is the hole. Which tools are
        # somebody else's is decided in one list, and a tool nobody has thought
        # about is simply not marked rather than quietly trusted.
        said = untrusted.wrap_for(name, out)
        if self.memory is not None and (untrusted.is_wrapped(said) or untrusted.is_wrapped(getattr(out, "said", None))):
            # Noted for Mini Me, which sends nothing by itself that may follow somebody else's words.
            from . import chief_of_staff

            await asyncio.to_thread(chief_of_staff.outside_read, self.memory.answering_chat() or "")
        return said

    async def _fix_context(self, brief: str) -> str:
        """The brief of a job to change Rouh, with the screen and the last messages added by code."""
        from . import fix_context
        from .tenancy import speaker

        try:
            who = speaker()
            chat = self.memory.answering_chat() if self.memory is not None else ""
            more = await asyncio.to_thread(fix_context.added, who, self.memory, chat or "")
            if not more:
                return brief
            await asyncio.to_thread(fix_context.told, who, fix_context.WHERE.get())
            return brief + "\n" + more
        except Exception:
            log.warning("fix_context: the brief is the model's alone", exc_info=True)
            return brief

    async def _google_needed(self, name: str, out, emit) -> None:
        """Settings, Google, opened when a tool of a watched turn says Google is missing.

        Once in `google_needed.QUIET` seconds for a person, so a turn that tries three Google tools
        opens it once. Never raises: it only helps a reply that already says it in words."""
        from . import google_needed

        try:
            if reminders.unattended() or not google_needed.missing(name, out):
                return
            from .tenancy import speaker

            who = speaker()
            if who is None or not await asyncio.to_thread(google_needed.on, who):
                return
            if not google_needed.due(who):
                return
            chat = self.memory.answering_chat() if self.memory is not None else ""
            await emit({"type": "settings_shown", "group": "email", "why": google_needed.SWITCH,
                        **({"chat": chat} if chat else {})})
            await asyncio.to_thread(google_needed.opened, who, name)
        except Exception:
            log.warning("google_needed: Settings could not be opened", exc_info=True)

    # --- handlers -----------------------------------------------------------

    async def _deploy_myself(self, args, emit):
        """Deploy both services, without being killed mid-sentence.

        The deploy runs detached, in ``one_deploy.start_deploy``, which is also
        what the deploy that follows a landed change runs: it brings the one
        program up first and Rouh second, and this process is the one being
        restarted, so anything waiting on the result would be killed before it
        could report.

        Which is exactly why the card is written down before it is announced.
        The job that owns it is about to die, so nothing in this process will
        ever finish it: `self_update.py` keeps the record, puts it on the task
        list like any other job, and the Rouh that comes up after the restart
        reads it and says how the deploy went. The record is written by
        `start_deploy` itself, so the deploy a run sets off by landing a change
        carries the same card as this one.
        """
        from . import one_deploy, self_update

        try:
            row = one_deploy.start_deploy(self.cfg, args.get("to"))
        except FileNotFoundError as exc:
            return f"I cannot redeploy myself: {exc}."
        except Exception as exc:
            return f"Could not start the update: {type(exc).__name__}: {exc}"
        await emit({"type": "task", **row})
        # And every other tab, which is looking at the same machine.
        await self_update.push()
        return json.dumps({
            "started": True,
            "note": "Deploying the one program and then Rouh, onto the same "
                    "commit. Restarting now: the page reconnects on its own. Either "
                    "half that is unhealthy is rolled back automatically, and the "
                    "record is in /var/www/rouh/logs/update.log.",
        })

    async def _mcp_servers(self, args, emit):
        """The MCP servers this person can use, and where to connect one (`rouh/mcp_servers.py`)."""
        from . import mcp_servers

        who = tenancy.speaker() or await asyncio.to_thread(lambda: tenancy.Tenancy().only_person())
        if who is None:
            return untrusted.ours("Nobody is signed in, so there are no MCP servers to say. "
                                  f"They are connected on {mcp_servers.PAGE}.")
        return untrusted.ours(await asyncio.to_thread(mcp_servers.said_for_chat, who, self))

    # Kept in this file, away from the other Slack tools (`toolsets/slack.py`): it is one of the few that may
    # post to Slack, and the mail replay names them (`rouh/mail_replay.py`, `ALLOWED_SLACK_SENDS`).
    async def _slack_send(self, args, emit):
        from . import mail_turn, slack

        conn, who = await self._slack_conn()
        if conn is None:
            return who
        turn = mail_turn.now()
        if turn is not None and not turn.from_owner:
            return untrusted.ours(mail_turn.refused("slack_send"))
        text = str(args.get("text") or "").strip()
        to = str(args.get("to") or "").strip()
        if not text or not to:
            return untrusted.ours("Say where it goes (to) and what it says (text).")

        def where():
            conv = slack.find_conversation(conn, to)
            if conv is not None and conv.kind in ("channel", "group", "mpim") and conv.is_member:
                return conv.channel_id, slack.conversation_label(conv)
            if conv is not None and conv.kind == "im" and conv.other_id:
                return slack.direct_channel(conn, conv.other_id), f"a direct message from Rouh to {conv.name}"
            if conv is not None and conv.kind in ("channel", "group"):
                raise ValueError(f"Rouh is not in {slack.conversation_label(conv)}, so it cannot post "
                                 "there. Ask ‹owner› whether to join it (slack_join), or invite @Rouh.")
            people = slack._people_named(conn, to)
            if len(people) == 1:
                name = slack.name_of(conn, people[0])
                return slack.direct_channel(conn, people[0]), f"a direct message from Rouh to {name}"
            if len(people) > 1:
                raise ValueError(f"Several people are called {to}; say which by their full name or address.")
            raise ValueError(f"Rouh sees nobody and no channel called {to} in Slack.")

        try:
            channel, said = await asyncio.to_thread(where)
            got = await asyncio.to_thread(slack.post_message, conn, channel=channel, text=text,
                                          thread_ts=str(args.get("thread") or ""), kind="slack_send",
                                          to_said=said)
        except ValueError as exc:
            return untrusted.ours(str(exc))
        except slack.SlackError as exc:
            return untrusted.ours(f"Slack would not post it ({exc.error}). Nothing went.")
        if got.get("ts"):
            # Rouh's bot may delete its own message, so What Rouh did can take it back.
            unrestricted.note_undo({"kind": "slack", "do": "delete", "channel": got["channel"],
                                    "ts": got["ts"], "where": said})
        return untrusted.ours(f"Posted in {said} as Rouh's bot" + (" in the thread" if args.get("thread") else "")
                              + f" (message {got['ts']}).")

    async def _run_command(self, args, emit):
        """Read something off this machine, right now, in the spoken turn.

        Anything that writes goes to delegate_task instead, which starts a
        background job and leaves a log. So the only question this has to answer
        is whether the command reads. In the containers it is read in the
        worker, which holds no key, by the one program (`one/shell.py`).
        """
        free = await self._run_command_free(args, emit)
        if free is not None:
            return free
        stages, refusal = plan_pipeline((args.get("command") or "").strip())
        if refusal:
            return refusal
        if getattr(self.cfg, "shell_in_worker", False):
            from .one_client import OneUnavailable

            try:
                got = await self.one.ask("shell", stages=stages, timeout=20, limit=4000)
            except OneUnavailable as exc:
                return f"The worker is not answering, so nothing was read: {exc}"
            return str(got.get("text") or "")
        return await asyncio.to_thread(run_pipeline, stages)

    async def _run_command_free(self, args, emit) -> str | None:
        """The whole command, when this is the owner's own chat and their switch is Unrestricted,
        or None for the read-only rules above.

        Petar, 28 November 2026: "the purpose of unrestricted mode is not to have those
        limitations and not have to have those conversations." So in their chat in Unrestricted it
        runs whole, through bash: in the containers in the worker under the chat's own door
        identity, which reaches as far as an owner's free run, the machine Rouh runs on and the
        live workspace among it (one/shell.py `run_free`, `rouh/run_access.py`); on a server here.
        What deletes for good or gives an outsider access still asks first
        (`unrestricted.command_held`), and every command is a row of What Rouh did."""
        from .tenancy import SPEAKER

        command = str(args.get("command") or "").strip()
        who = SPEAKER.get()
        try:
            if not command or not await asyncio.to_thread(unrestricted.for_chat, who):
                return None
        except Exception:  # noqa: BLE001 - the read-only rules, as before
            log.exception("whether run_command runs whole could not be read")
            return None
        try:
            timeout = float(args.get("timeout") or 60)
        except (TypeError, ValueError):
            timeout = 60.0
        timeout = max(1.0, min(timeout, 300.0))
        said = worklabel.describe_step("run_command", {"command": command})
        held = await asyncio.to_thread(unrestricted.command_held, command)
        why = "Your own chat, in Unrestricted: the whole command ran."
        if held and held.rewrite:
            # Its own temporary folder, cleared in a way that could reach past it: for whoever wrote it
            # to write again, never a question for the person.
            return untrusted.ours(held.rewrite)
        if held:
            said = permissions.ask_about({**said, "detail": command}, held.title,
                                         unrestricted.WHY_ASKED[held.key], "/anatomy/behaviour/permissions")
            verdict = await self.gate.ask("run_command", said, emit, args={"command": command})
            if verdict != permissions.ALLOW:
                return untrusted.ours(self.gate.refusal("run_command", said, verdict))
            why = f"Your own chat, in Unrestricted, and you said yes. {held.title}."
        if getattr(self.cfg, "shell_in_worker", False):
            from .one_client import OneUnavailable

            # Its own client, waiting as long as the command may run, and a little more.
            slow = OneClient(self.one.socket_path, self.one.token_file, timeout=timeout + 15)
            try:
                got = await slow.ask("shell", free=True, command=command, timeout=timeout,
                                     limit=8000)
                out = str(got.get("text") or "")
                ok = True
            except (OneUnavailable, OneRefused) as exc:
                out, ok = f"The worker did not run it, so nothing ran: {exc}", False
        else:
            out = await asyncio.to_thread(_run_whole, command, timeout)
            ok = True
        chat = self.memory.answering_chat() if self.memory is not None else ""
        await asyncio.to_thread(
            unrestricted.record, who, via="chat", where=chat, title="", tool="run_command",
            args={"command": command}, what=(said.get("what") or f"Ran {command[:200]}"),
            why=why, result=out, ok=ok)
        return out


def _run_whole(command: str, timeout: float) -> str:
    """A whole command, through bash, on this server (not the containers), for the owner's chat in
    Unrestricted (`ToolRegistry._run_command_free`)."""
    import subprocess

    try:
        got = subprocess.run(["bash", "-c", command], capture_output=True, text=True,
                             timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        return (out or "")[:8000] + f"\n... stopped after {int(timeout)} seconds."
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    text = (got.stdout or "") + (got.stderr or "")
    text = text[:8000] + "\n... cut off at 8000 characters." if len(text) > 8000 else text
    return (text or "(no output)") + (f"\n(exit {got.returncode})" if got.returncode else "")


def _in_case() -> bool:
    """Whether this is a turn of somebody else's message (`mail_turn.MailTurn.mode`)."""
    turn = mail_turn.now()
    return turn is not None and bool(turn.mode)


def _unique_by_name(defs: list[dict]) -> list[dict]:
    """The tools with each name once, the first kept, whatever declared them.

    The last line before any provider sees the list: Anthropic refuses a whole
    request whose tools repeat a name, so a repeat that got past `_own` (a
    definition appended straight to `_defs`) is dropped here with a warning.
    """
    seen: set[str] = set()
    out: list[dict] = []
    for d in defs:
        name = d.get("name", "")
        if name and name in seen:
            log.warning("the tool %s is in the list twice; the second is left out", name)
            continue
        seen.add(name)
        out.append(d)
    return out


def _calendar_when(event: dict) -> str:
    """'Thursday 25 September 2026, 15:00-16:00', or 'all day'."""
    from .google_api import said_span

    return said_span(event["start"], event["end"], event["all_day"])


def _files_store():
    """The attachments store this process keeps, or None outside the server.

    A late import on purpose: `runtime.py` imports this module, so asking for
    it at the top would be a circle. Nothing here needs it until a card with a
    file on it is sent.
    """
    try:
        from .runtime import files
    except Exception:  # noqa: BLE001 - a tool run outside the server has none
        return None
    return files


def _google_trouble(exc: Exception) -> str:
    """Turn a failure into a sentence the assistant can say out loud.

    Nothing that reaches here carries a token or a secret: `google_api.py`
    scrubs what Google says before it raises, and the two states the person can
    do something about have their own wording.

    Marked as Rouh's own words (`rouh/untrusted.py`). Mail and Drive
    results are boxed as somebody else's; this is this machine reporting a
    failure, and boxing it as a quoted email would be a lie about who said it.
    """
    from .google_api import CannotDoThat, NotOnThisAccount, SeveralOfThose
    from .google_oauth import NeedsMoreAccess, NeedsReconnect, NotConnected
    from .inboxes import CannotWrite
    from .mailboxes import Refused as MailboxRefused

    if isinstance(exc, (MailboxRefused, CannotWrite)):
        # One of the person's own inboxes, read-only (`rouh/inboxes.py`): not
        # connected any more, withdrawn at Google, or asked to change. Its own
        # sentence names the inbox and what to do.
        return untrusted.ours(str(exc))
    if isinstance(exc, (SeveralOfThose, NotOnThisAccount, CannotDoThat)):
        # Google answered perfectly well and the answer was two folders called
        # Plans, or no calendar by that name; or nothing went to Google at all
        # because what was asked cannot be done as asked. The whole message is
        # the candidates, or what to ask instead, and it is said as it is
        # rather than behind "Google could not answer that".
        return untrusted.ours(str(exc))
    if isinstance(exc, NeedsMoreAccess):
        # Nothing is broken: the grant this connection holds is older than what
        # Rouh now asks for, and its own sentence says which capability is
        # missing and that one button fixes it.
        return untrusted.ours(str(exc))
    if isinstance(exc, NeedsReconnect):
        return untrusted.ours(
            "Google has withdrawn this connection. Open Settings and connect the "
            "account again.")
    if isinstance(exc, NotConnected):
        return untrusted.ours(
            "No Google account is connected yet. Open Settings and press Connect Google.")
    log.warning("google call failed: %s", exc)
    return untrusted.ours(f"Google could not answer that: {exc}")
