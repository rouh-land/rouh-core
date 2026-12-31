"""The chats a chat carries and the cases handled in it, as rows of what it reads (`rouh/reading.py`).

What each parent chat of a fork comes to as it is sent (`_carried_tokens`, `_fork_items`), the cases that
were handled in the chat (`_case_items`), and what a chat is called in the panel (`chat_name`).
"""
from __future__ import annotations

import logging

from .reading_request import _defs, _tools_hash
from .reading_settings import marks, parent_on
from .reading_tasks import Item
from .reading_words import _plural

log = logging.getLogger("rouh.reading")

#: What a fork's carried conversation comes to, in tokens, by what it is made of (`_carried_tokens`): worked out
#: once, and again only when something is said or tried again in the fork or in what it carries.
_CARRIED: dict[tuple, int] = {}


def _runtime():
    """(the server's memory, its attachment store), or a memory of its own and no store outside the server."""
    try:
        from . import runtime

        return runtime.memory, getattr(runtime, "files", None)
    except Exception:  # noqa: BLE001 - sized without the files' places rather than not at all
        from .memory import Memory

        return Memory(), None


def _carried_tokens(chat_id: str, chain: list[tuple[str, int]]) -> dict[str, int]:
    """The tokens each parent chat comes to in what this fork is sent, and its own words under "": the
    very messages a turn sends (`memory.Memory.carried_sent`: for a fork of General its window of
    `history_turns` up to the fork, for any other chat all of it, each cut where the one below it was forked
    from it; repaired, earlier tool results as stubs and older pictures as lines), with the files that go
    whole read as they are sent, counted by `tokencount`. A parent chat is sized by itself, with every
    other left out, so its size is the same whether it is on or off. The running summary of earlier messages
    is told on its own (`brain._general_summary_block`), so it is not part of it."""
    from django.db.models import Count, Q

    from . import attachments, case_lines, chatkinds, context_editing, forks, objects, tokencount
    from .memory import repair_history
    from .models.memory import TranscriptMessage

    limit = chatkinds.profile(chat_id).history
    own = marks(chat_id)
    above = []
    for parent, at in chain:
        n = objects.held(("carried_live", parent, at), lambda p=parent, a=at: TranscriptMessage.objects.filter(
            session_id=p, id__lte=a).aggregate(live=Count("id", filter=Q(live=True))))
        above.append((parent, at, n["live"], chatkinds.profile(parent).history))
    key = (chat_id, own["last"], own["live"], limit, tuple(above), _tools_hash(chat_id))
    got = _CARRIED.get(key)
    if got is None:
        memory, store = _runtime()
        ids = [p for p, _at in chain]

        defs = _defs(chat_id)

        def counted(msgs: list) -> int:
            if store is not None:
                msgs = attachments.hydrate(msgs, store)
            # And the tools a search found in it, sent again whole each time it names them.
            return tokencount.messages(msgs) + tokencount.found(msgs, defs)

        got = {}
        for parent in ids:
            sent = memory.carried_sent(chat_id, limit, limit_of=lambda c: chatkinds.profile(c).history,
                                       files=store, off=frozenset(p for p in ids if p != parent))
            got[parent] = counted(sent)
        mine, _did = context_editing.lean(repair_history(memory._window(chat_id, limit, depth=forks.DEEP)),
                                          store=store)
        mine, _cases = case_lines.shorten(mine)
        mine, _calls = context_editing.short_calls(mine)
        got[""] = counted(mine)
        if len(_CARRIED) > 500:
            _CARRIED.clear()
        _CARRIED[key] = got
    return got


#: The chat's own messages as they are sent, by the chat and how far it has got: the cases are found in them.
_SENT_OWN: dict = {}


def _case_items(chat_id: str) -> list[Item]:
    """The cases that were handled in this chat, as one row sized as they are sent (`case_lines`): a finished
    case's entry as its one line, an open one's whole (Petar, 25 November 2026: count them "in their shortened
    size, from now on, so nothing large in a chat is left uncounted"). [] when no case was handled here. Told
    by the chat's own history, so never in `block` and never against `BUDGET`."""
    from . import case_lines, chat_window, chatkinds, context_editing, forks
    from .memory import repair_history

    limit = chatkinds.profile(chat_id).history
    own = marks(chat_id)
    if not own["live"]:
        return []
    # On "Chat history: summary", only the cases still in the window are sent as cases; the rest are in the
    # summary (`chat_window`).
    win = chat_window.now(chat_id) if limit < 0 else None
    since = win.since if win else None
    key = (chat_id, own["last"], own["live"], limit, since)
    msgs = _SENT_OWN.get(key)
    if msgs is None:
        memory, store = _runtime()
        msgs, _did = context_editing.lean(repair_history(memory._window(chat_id, limit, depth=forks.DEEP,
                                                                        since=since)), store=store)
        if len(_SENT_OWN) > 50:
            _SENT_OWN.clear()
        _SENT_OWN[key] = msgs
    got = case_lines.sized(msgs)
    n = got["short"] + got["whole"]
    if not n:
        return []
    label = _plural(n, "case") + (", one line each" if not got["whole"] else
                                  f", {got['whole']} still being handled")
    # What the row says under its title: how each kind is sent.
    said = []
    if got["short"]:
        said.append(f"{got['short']} finished, each one line with a link to its whole record")
    if got["whole"]:
        said.append(f"{got['whole']} still being handled, sent whole")
    return [Item(id=f"cases:{chat_id}", kind="cases", label=label, group="cases", on=True, elsewhere=True,
                 words="; ".join(said).capitalize(),
                 tokens=max(1, got["short_tokens"] + got["whole_tokens"]))]


#: What the chat with a fixed place is called, whatever its own title says: the same words the page puts
#: on it (`threadName` in rouh/static/app/runs.js).
ROBOT_NAME = "\N{ROBOT FACE} Robot Chat"


def chat_name(chat_id: str) -> str:
    """A chat's name as the strip's panel says it: its title, with the chat mark when it has none.

    General is always General Chat and the Robot chat always Robot Chat, never their stored titles. Those are
    the model's own summary of the latest talk in them (`ChatNames`), and on 2 December 2026 a fork of General
    said "Forked from \N{ROCKET} Deploy service restart issue", General's title that week, and Petar read it
    as the fork having come off another chat."""
    from . import conversations, robotchat

    if robotchat.is_robot(chat_id):
        return ROBOT_NAME
    chat = conversations.store().get_chat(chat_id)
    name = (chat.title if chat and chat.title else "").strip()
    if not name or conversations.is_untitled(name):
        name = "Untitled chat"
    return name if not name[:1].isalnum() else f"\N{SPEECH BALLOON} {name}"


#: The words of the row for the chat itself, at the foot of the tree (Petar, 18 November 2026).
THIS_CHAT = "This chat - \N{SPOOL OF THREAD} Chat fork history"


def _fork_items(chat_id: str, s: dict) -> list[Item]:
    """The parent chats a fork carries above its own words (`memory.Memory._window`), nearest first, each
    with its own switch (`parent_on`) and sized as it is sent (`_carried_tokens`); [] when it carries none."""
    from . import forks

    chain = forks.carried_chain(chat_id)
    if not chain:
        return []
    try:
        sizes = _carried_tokens(chat_id, chain)
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("what chat %s carries could not be sized", chat_id)
        sizes = {}
    got = []
    for depth, (parent, _at) in enumerate(chain):
        got.append(Item(id=f"fork:{parent}", kind="fork", label=chat_name(parent),
                        tokens=max(1, sizes.get(parent, 0)), group="fork_history", owner=str(depth + 1),
                        on=parent_on(s, parent), elsewhere=True))
    got.append(Item(id=f"self:{chat_id}", kind="self", label=THIS_CHAT, tokens=sizes.get("", 0),
                    group="fork_self", on=True, elsewhere=True))
    return got
