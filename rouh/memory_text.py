"""The words of a stored message: read off its content blocks, for the page, the chat's record and the model's window.

What is here takes blocks, or the JSON they are stored as, and touches no table:

- the plain words of a message as it is read on screen (`_words`, `_plain`);
- what a `user` row is: the person starting an exchange (`_begins_a_question`), or the answer to a tool call
  (`_is_a_reply_to_a_tool`);
- a question asked in Ask AI, and which page it was about (`askai_of`).

`memory` gives the names here that anything else uses, as `memory.<name>`.
"""
from __future__ import annotations

import json

from . import citing
from .stopping import STOP_NOTE


# --- Ask AI, in the conversation ---------------------------------------------
#
# Petar, 27 September 2026 (fr_dd4ac24658fa): "ask ai doesn't get included in
# the orb and it should". Ask AI kept its exchanges in rows of its own
# (`askai.Threads`), so the chat on the screen - the one the orb and the Rouh
# tab talk in - had never heard of them, and a follow-up said to the orb
# started from nothing. Each exchange the owner has in Ask AI is now written
# into that chat as well (`add_askai`), as one of their questions and its
# answer: they are drawn there, marked as Ask AI's, and the model reads them
# like any other turn.
#
# Which page it was about travels in the question's first block, in words the
# model reads as they are, and in the passage block after it when one was
# selected. `askai_of` is what takes them back off for the screen, so the
# person sees their own question under a small label rather than the note.

#: The first words of the block that says a question was asked in Ask AI.
ASKAI_MARK = "[Asked in Ask AI, the side of the conversation column that answers about the page on the canvas."
#: The first words of the block holding the passage selected on the page.
ASKAI_PASSAGE = "[The passage they selected on the page:"


def _askai_head(doc: str, title: str) -> str:
    return (f"{ASKAI_MARK}\npage: {title or doc}\naddress: {doc}\n"
            "The answer after this came from Ask AI, with the page and its working notes in "
            "front of it. If the person follows it up here, carry on from it.]")


def askai_of(content) -> dict | None:
    """What an Ask AI question was about, and the question itself, or None.

    ``{"title", "doc", "passage", "question"}`` for a row `add_askai` wrote,
    and None for every other row.
    """
    if isinstance(content, str) or not isinstance(content, list) or not content:
        return None
    first = content[0]
    if not (isinstance(first, dict) and first.get("type") == "text"
            and str(first.get("text", "")).startswith(ASKAI_MARK)):
        return None
    out = {"title": "", "doc": "", "passage": ""}
    for line in str(first.get("text", "")).splitlines():
        if line.startswith("page: "):
            out["title"] = line[len("page: "):].strip()
        elif line.startswith("address: "):
            out["doc"] = line[len("address: "):].strip()
    rest = list(content[1:])
    if (rest and isinstance(rest[0], dict)
            and str(rest[0].get("text", "")).startswith(ASKAI_PASSAGE)):
        passage = str(rest.pop(0).get("text", ""))[len(ASKAI_PASSAGE):]
        out["passage"] = passage.strip().removesuffix("]").strip()
    out["question"] = _plain(rest)
    return out


def _blocks_of_type(content, kind: str) -> list[dict]:
    if not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind]


def _begins_a_question(role: str, content: str) -> bool:
    """Whether a stored row is the person starting an exchange.

    Not every `user` row is. A turn writes its tool results down as user
    messages because that is the shape the API wants, and the note written when
    the person presses Stop (`stopping.STOP_NOTE`) is stored in their place so
    the next turn can read it. Neither is somebody asking something.
    """
    if role != "user":
        return False
    if _is_a_reply_to_a_tool(content):
        return False
    try:
        blocks = json.loads(content)
    except (TypeError, ValueError):
        return True
    return _plain(blocks) != STOP_NOTE


def _is_a_reply_to_a_tool(content: str) -> bool:
    """Whether a `user` row is the answer to a tool call rather than a question.

    A turn writes its tool results down as user messages, because that is the
    shape the API wants. They are not the person speaking, and an exchange does
    not end at one.
    """
    try:
        blocks = json.loads(content)
    except (TypeError, ValueError):
        return False
    return bool(_blocks_of_type(blocks, "tool_result"))


def _words(role: str, content) -> str:
    """A stored message as it is read on screen and kept in the chat's record.

    Rouh's own answers carry the numbers of the pages they were written from
    and the list of those pages under them, worked out from the citations the
    API hung on the text (`rouh/citing.py`), the same way the live stream
    wrote them. Everything else is its plain words.
    """
    if role == "assistant" and not isinstance(content, str):
        return citing.footnoted(content)
    asked = askai_of(content) if role == "user" else None
    if asked is not None:
        return asked["question"]
    if role == "user":
        from . import rooms

        said_by = rooms.room_of(content)
        if said_by is not None:
            return said_by["words"]
    return _plain(content)


def _plain(blocks) -> str:
    if isinstance(blocks, str):
        return blocks
    parts = []
    for b in blocks or []:
        if isinstance(b, dict) and b.get("type") == "text":
            parts.append(b.get("text", ""))
    return " ".join(p for p in parts if p).strip()
