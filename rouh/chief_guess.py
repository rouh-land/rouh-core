"""A turn that a message sent by Mini Me started: what it may do, and what it may not.

‹owner›, 26 December 2026, on letting drafts go by themselves: the option exists, off by default. Such a message is Rouh's guess of
‹his› words and never ‹his› yes, whatever it says and whatever the model makes of it. So this is held in code, where a call
is ruled on, and not only in what the model is told (`chief_of_staff.note_for`):

- **In the turn itself** (`refused`, asked by `tools.ToolRegistry.call` before anything runs or is asked for): what reads,
  what draws on ‹his› screen, what writes in Rouh's own work, and starting or steering work. Nothing else: no money, no message
  to anybody, nothing shared, published or deleted, no access, no decision, action or permission answered, no rule or setting. A tool
  nobody has classified is refused too.
- **In the work it starts or speaks to** (`touched`): a run whose newest direction was a guess has no words of ‹his› behind it, so
  neither ‹his› mode, nor a standing rule, nor the judge lets its risky calls through. Each waits for ‹his› own answer
  (`unsaid`, asked by `unrestricted.for_job` and `job_gateway._pend`), until ‹he› says something to it ‹himself›.
"""
from __future__ import annotations

import contextvars
import logging
import time

from . import chief_of_staff as chief

log = logging.getLogger("rouh.chief_guess")

#: The draft that started this turn, 0 in every other turn. Every tool call of the turn inherits it.
GUESSED: contextvars.ContextVar[int] = contextvars.ContextVar("rouh_chief_guessed", default=0)
#: The same for one call a job makes through Rouh (`job_gateway._run`): the guess its last direction was, so what it starts or
#: speaks to is marked as well. It refuses nothing: such a call was ruled on already, or ‹he› said yes to it.
STEERS: contextvars.ContextVar[int] = contextvars.ContextVar("rouh_chief_steers", default=0)

#: On ‹his› own screen, for ‹him› to look at: nothing leaves and nothing is lost.
_SCREEN = frozenset({"show_on_screen", "what_was_on_screen", "show_again", "revise_on_screen", "set_panels", "show_canvas",
                     "show_workspace_page", "rename_this_chat", "make_a_task", "look_into"})
#: Work begun or carried on. What that work then wants to do is ruled on again, call by call (`unsaid`).
_WORK = frozenset({"assistant_job", "one_start", "one_say", "reply_to_task", "improve_myself", "edit_page", "incubator_add",
                   "incubator_edit"})
#: Classed as the caller's own, and yet ‹his› voice: what Rouh asked ‹him›, and thoughts in ‹his› name.
_HIS_VOICE = frozenset({"owner_asks", "capture_thought"})
#: Looking for a tool (`toolsearch.CLIENT_SEARCH`), which does nothing.
_SEARCH = frozenset({"find_tools"})


def draft_of(chat: str, asked: str) -> int:
    """The draft behind a note that starts a turn, when Mini Me sent it by itself, else 0."""
    if not chief.sent_for(asked):
        return 0
    return int(chief._m().ChiefDraft.objects.filter(chat_id=chat, state="auto").order_by("-id").values_list("id", flat=True).first() or -1)


def refused(name: str, args) -> str:
    """Why this call is not done in a turn like that, or ""."""
    from . import his_word, job_policy as policy

    if not GUESSED.get() or name in _SCREEN or name in _SEARCH or name in _WORK:
        return ""
    if name not in _HIS_VOICE and policy.known(name) and policy.classify(name, args) in (policy.READ, policy.OWN) \
            and not (policy.classify(name, args) == policy.OWN and his_word.held(name, args)):
        return ""
    return ("Not done, and nothing was asked. The message this turn answers was drafted and sent by Rouh, not said by the owner, so it "
            "is no yes to anything that pays, sends, shares, publishes, deletes, gives access, answers a decision or "
            "changes a rule or a setting. Prepare what you can, say plainly in this chat what is ready and what you would do, and ask. "
            "Their own next message can say yes. Do not try another tool for it.")


#: Files that come from somewhere else more often than not.
_CAME_IN = (".pdf", ".doc", ".docx", ".eml", ".msg", ".txt", ".csv", ".xls", ".xlsx", ".ppt", ".pptx", ".html", ".htm", ".ics", ".vcf")


def reads_outside(name: str, args) -> bool:
    """Whether this call of Claude Code's own tools, in a chat it answers, may bring in words somebody else wrote. Rouh's own
    tools say so themselves (`untrusted.SOURCES`, `tools.ToolRegistry.call`)."""
    args = args if isinstance(args, dict) else {}
    if name in ("WebFetch", "WebSearch") or (name.startswith("mcp__") and not name.startswith("mcp__rouh__")):
        return True
    if name == "Read":
        return str(args.get("file_path") or "").lower().endswith(_CAME_IN)
    return name == "Bash" and any(w in str(args.get("command") or "") for w in ("http://", "https://", "curl", "wget", "gh "))


def touched(run_id: str) -> None:
    """This turn began or spoke to a run: it is written on the draft that started the turn. Never raises."""
    from django.db import transaction

    draft, run_id = GUESSED.get() or STEERS.get(), str(run_id or "")
    if draft <= 0 or not run_id:
        return
    try:
        with transaction.atomic():
            row = chief._m().ChiefDraft.objects.select_for_update().get(id=draft)
            row.steered = [*(row.steered or []), {"run": run_id, "at": time.time()}][-40:]
            row.save(update_fields=["steered"])
    except Exception:  # noqa: BLE001
        log.exception("that draft %s spoke to run %s could not be kept", draft, run_id)
        raise


def unsaid(chain: list[str]) -> int:
    """The draft, when the newest direction any of these runs was given is a guess of Mini Me's, else 0: the run itself or one above it was
    begun or spoken to by one, and ‹he› has said nothing to it since. For a chat's own job (`cc-<chat>`): the message it is
    answering is one."""
    from .freechat import chat_of

    M = chief._m()
    for run in [str(r) for r in chain or [] if r]:
        chat = chat_of(run)
        if chat:
            who = chief.owner()
            if who is not None and chief.sent_in_a_row(who, chat):
                return int(M.ChiefDraft.objects.filter(chat_id=chat, state="auto").order_by("-id").values_list("id", flat=True).first() or 0)
            continue
        at, draft = max(((s["at"], i) for i, steered in M.ChiefDraft.objects.filter(state="auto", steered__contains=[{"run": run}])
                         .order_by("-id").values_list("id", "steered")[:50] for s in steered if s.get("run") == run), default=(0, 0))
        if at and not M.RunWords.objects.filter(run_id=run, at__gt=at, from_run="").exists():
            return int(draft)
    return 0


#: Why such a call waits, on the decision ‹he› sees.
WHY = "Rouh's Mini Me gave this work its last direction by itself, so it waits for your own answer."

__all__ = ["GUESSED", "STEERS", "WHY", "draft_of", "reads_outside", "refused", "touched", "unsaid"]
