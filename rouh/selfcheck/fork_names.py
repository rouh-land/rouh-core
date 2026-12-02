"""A fork names the chat it really came off.

Petar, 2 December 2026: a chat he had forked from General said "Forked from 🚀 Deploy service restart
issue · parent chat left out", and its "What this chat reads" panel listed "🚀 Deploy service restart
issue" as its parent. The fork's row was right - its parent was General - but the strip and the panel
named a parent chat by its stored title, and General's stored title is the model's summary of the latest
talk in it (`ChatNames`), that week "Deploy service restart issue". The page has always called General by
its place, General Chat (`threadName` in rouh/static/app/runs.js); the panel now does too
(`reading.chat_name`).

These hold it, on throwaway chats of the check's own database:

- a fork of General, with General titled by the model, is written down as General's, and the strip
  under its title and the tree in its panel both say General Chat and never General's title;
- a fork of a plain chat names that chat by its own title, and a fork of that fork names both,
  nearest first in the strip and in order in the tree.
"""
from __future__ import annotations

import json
import time

from . import check, expect


def _say(chat_id: str, *lines: str) -> None:
    from rouh.models.memory import TranscriptMessage

    for i, text in enumerate(lines):
        mine = i % 2 == 0
        TranscriptMessage.objects.create(session_id=chat_id, ts=time.time(), role="user" if mine else "assistant",
                                         content=text if mine else json.dumps([{"type": "text", "text": text}]))


def _general_titled(title: str) -> str:
    from rouh import conversations

    general = conversations.GENERAL
    conversations.ensure_chat(general)
    _say(general, "Why did the deploy service restart twice?", "It was the health check timing out.")
    conversations.rename(general, title)
    return general


@check("fork_names", "a fork of General says it came off General",
       "a fork of General is written down as General's, and its strip and its panel's tree say General "
       "Chat, never the title the model last gave General", needs_db=True)
def fork_of_general() -> None:
    from rouh import conversations, forks, reading

    general = _general_titled("🚀 Deploy service restart issue")
    expect((conversations.store().get_chat(general).title or "").endswith("Deploy service restart issue"),
           "General could not be given a title for the check")
    fork = forks.make(general)
    expect(fork, "General could not be forked")
    expect(forks.parent_of(fork) == general, f"the fork says it came off {forks.parent_of(fork)!r}, not General")
    expect([p for p, _ in forks.carried_chain(fork)] == [general], "the fork does not carry General")
    said = reading.strip(fork)
    expect("General Chat" in said, f"the strip does not name General: {said!r}")
    expect("Deploy service" not in said, f"the strip names General by its title: {said!r}")
    rows = reading.tree(reading.items(fork)[1])
    expect(rows and rows[0]["id"] == general, f"the tree does not start at General: {rows!r}")
    expect("General Chat" in rows[0]["label"] and "Deploy service" not in rows[0]["label"],
           f"the tree names General {rows[0]['label']!r}")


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
    expect("Forked from 🏛 Venue deposit" in said, f"the strip does not name the nearest parent: {said!r}")
    rows = reading.tree(reading.items(c)[1])
    expect([r["id"] for r in rows[:2]] == [a, b], f"the tree is not the chats it came off, in order: {rows!r}")
    expect(rows[0]["label"] == "🧪 Budget for the offsite" and rows[1]["label"] == "🏛 Venue deposit",
           f"the tree names them {[r['label'] for r in rows[:2]]!r}")
