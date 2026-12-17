"""A fork names the chat it really came off.

Petar, 2 December 2026: a chat he had forked from General said "Forked from 🚀 Deploy service restart
issue · parent chat left out", and its "What this chat reads" panel listed "🚀 Deploy service restart
issue" as its parent. The fork's row was right - its parent was General - but the strip and the panel
named a parent chat by its stored title, and General's stored title is the model's summary of the latest
talk in it (`ChatNames`), that week "Deploy service restart issue". The page has always called General by
its place, General Chat (`threadName` in rouh/static/app/runs.js); the panel now does too
(`reading.chat_name`).

These hold it, on throwaway chats of the check's own database:

- there is no General since 17 December 2026: a new chat is a chat of the list on its own, no chat is
  answered on General's model but the long chat that was General, and a fork of that chat is an ordinary
  fork named by its title;
- a fork of a plain chat names that chat by its own title, and a fork of that fork names both,
  nearest first in the strip and in order in the tree.
"""
from __future__ import annotations

import json
import threading
import time

from . import check, expect


def _say(chat_id: str, *lines: str) -> None:
    from rouh.models.memory import TranscriptMessage

    for i, text in enumerate(lines):
        mine = i % 2 == 0
        TranscriptMessage.objects.create(session_id=chat_id, ts=time.time(), role="user" if mine else "assistant",
                                         content=text if mine else json.dumps([{"type": "text", "text": text}]))


@check("fork_names", "there is no General",
       "a new chat stands on its own, nothing but the old General answers on its model, a fork of the old "
       "General is an ordinary fork named by its title, and with no chat open Rouh opens a new one",
       needs_db=True)
def no_general() -> None:
    from rouh import chatkinds, conversations, forks, reading
    from rouh.memory import Memory

    fresh = conversations.fresh()
    expect(forks.parent_of(fresh) == "" and not forks.carried_chain(fresh),
           "a new chat still hangs off something")
    expect(not chatkinds.of_general(fresh), "a new chat answers on General's model")
    earlier = conversations.GENERAL
    conversations.ensure_chat(earlier)
    _say(earlier, "Why did the deploy service restart twice?", "It was the health check timing out.")
    conversations.rename(earlier, "🗂️ Earlier messages")
    fork = forks.make(earlier)
    expect(fork and forks.parent_of(fork) == earlier, "the old General could not be forked as any chat is")
    expect(not chatkinds.of_general(fork), "a fork of the old General still answers on its model")
    said = reading.strip(fork)
    expect("Earlier messages" in said and "General" not in said, f"the strip names it {said!r}")
    stand = conversations.standing("check", "🧪 Standing")
    expect(conversations.standing("check", "🧪 Standing") == stand, "a standing chat is made twice")
    mem = object.__new__(Memory)    # never Memory(): its first start folds a database's old sessions together
    mem._lock = threading.Lock()
    mem._set_state("active_chat", "gone-" + fresh)
    opened = mem.active_chat()
    expect(opened != earlier and conversations.draft(opened) is not None,
           f"with no chat open Rouh opened {opened!r}, not a new chat")


@check("fork_names", "a fork of a chat names that chat, and a fork of a fork names both",
       "a fork of a plain chat names it by its own title, and a fork of that fork lists both, the chat it "
       "all started in first", needs_db=True)
def fork_of_a_chat() -> None:
    from rouh import conversations, forks, reading

    a = conversations.new_chat("🧪 Budget for the offsite")
    _say(a, "What is left in the offsite budget?", "About 1,200 euros.")
    b = forks.make(a)
    expect(b and forks.parent_of(b) == a, "the chat could not be forked")
    _say(b, "And the venue deposit?", "400 euros.")
    conversations.rename(b, "🏛 Venue deposit")
    c = forks.make(b)
    expect(c and forks.parent_of(c) == b, "the fork could not be forked")
    said = reading.strip(c)
    expect("Sub-chat of 🏛 Venue deposit" in said, f"the strip does not name the nearest parent: {said!r}")
    rows = reading.tree(reading.items(c)[1])
    expect([r["id"] for r in rows[:2]] == [a, b], f"the tree is not the chats it came off, in order: {rows!r}")
    expect(rows[0]["label"] == "🧪 Budget for the offsite" and rows[1]["label"] == "🏛 Venue deposit",
           f"the tree names them {[r['label'] for r in rows[:2]]!r}")
