"""A goal's streams: which steps follow one another, and which go on at the same time.

Reading them (`streams_of`), the person's own arrangement of them (`arrange`,
`put_in_stream`, `rename_stream`), splitting a plan into them by the model or
without it (`split`), and taking the chats streams once had out of the chat list.

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path


# --- streams ---------------------------------------------------------------------
#
# Which steps follow one another and which go on at the same time. Only the
# top-level steps are placed: a step's parts are the step's own, in its order.


def _stream_id() -> str:
    import secrets

    return "s" + secrets.token_hex(3)


def _saved_streams(block: dict) -> list[dict]:
    """The streams as the goal block keeps them, each checked for shape."""
    out = []
    for one in (block.get(STREAMS) if isinstance(block.get(STREAMS), list) else []):
        if not isinstance(one, dict):
            continue
        steps = [str(i) for i in (one.get("steps") or []) if isinstance(i, str) and i]
        out.append({"id": str(one.get("id") or "") or _stream_id(),
                    "name": _one_line(one.get("name"), MAX_STREAM_NAME),
                    "steps": steps})
    return out


def _placed_in(streams: list[dict], placed: list[tuple[str, str]]) -> list[dict]:
    """New steps put into the streams they were named for, in order.

    A name already there is that stream; a new name is a new stream beside the
    others; no name at all is the stream the step before it went into, or the
    last one, or the first stream of a goal that has none yet.
    """
    streams = [dict(s, steps=list(s["steps"])) for s in streams]
    last = streams[-1] if streams else None
    for ident, name in placed:
        into = None
        if name:
            into = next((s for s in streams if s["name"].lower() == name.lower()), None)
            if into is None and len(streams) < MAX_STREAMS:
                into = {"id": _stream_id(), "name": name, "steps": []}
                streams.append(into)
        into = into or last
        if into is None:
            into = {"id": _stream_id(), "name": FIRST_STREAM, "steps": []}
            streams.append(into)
        into["steps"].append(ident)
        last = into
    return streams


def streams_of(block: dict, top_ids: list[str]) -> list[dict]:
    """The streams as they stand: every top-level step in exactly one, in order.

    What was saved, less steps that are not there any more; a step in none of
    them (made before streams were, or by hand) goes at the end of the last
    one, so nothing of the plan is ever off the page. A goal nobody has split
    is one stream.
    """
    here = set(top_ids)
    seen: set[str] = set()
    out = []
    for one in _saved_streams(block):
        steps = [i for i in one["steps"] if i in here and i not in seen]
        seen.update(steps)
        if steps:
            out.append(dict(one, steps=steps))
    left = [i for i in top_ids if i not in seen]
    if left:
        if out:
            out[-1]["steps"].extend(left)
        else:
            # Always the same id, so a page and a press agree on it before
            # anything has been saved.
            out.append({"id": "s000000", "name": FIRST_STREAM, "steps": left})
    return out


def arrange(goal, said) -> list[dict]:
    """The person's arrangement of the steps into streams, kept.

    `said` is the streams in order, each {"id", "name", "steps"}, as the page
    sends them. Only this goal's own top-level steps are kept, each once; an
    empty stream is dropped; a step left out is put back at the end, so a
    change on the page can move steps and never lose one. Returns the streams
    kept."""
    if not isinstance(said, list) or not said:
        raise Refused("Give the streams, in order.")
    if len(said) > MAX_STREAMS:
        raise Refused(f"At most {MAX_STREAMS} streams side by side.")
    folder = _folder(goal)
    if folder is None:
        raise Refused("That goal has no folder to keep its streams in.")
    top = [row.id for row in _parts(goal.id)]
    here = set(top)
    seen: set[str] = set()
    kept = []
    for n, one in enumerate(said):
        if not isinstance(one, dict):
            continue
        steps = []
        for ident in one.get("steps") or []:
            ident = str(ident or "")
            if ident in here and ident not in seen:
                steps.append(ident)
                seen.add(ident)
        if not steps:
            continue
        name = _one_line(one.get("name"), MAX_STREAM_NAME) or f"Stream {n + 1}"
        ident = str(one.get("id") or "")
        kept.append({"id": ident if re.fullmatch(r"s[0-9a-f]{6}", ident) else _stream_id(),
                     "name": name, "steps": steps})
    meta = _meta(folder)
    block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
    block[STREAMS] = streams_of({STREAMS: kept}, top)
    meta["goal"] = block
    _write_meta(folder, meta)
    return block[STREAMS]


# --- splitting a plan into streams ---------------------------------------------
#
# Petar, 27 September 2026, looking at a goal planned before streams, drawn as
# one: "the streams should be split by itself. anything that can be done in
# parallel should be done in parallel ... every task or list of tasks in a
# stream ends with completion or request for my interaction." So Rouh splits a
# plan into streams when it plans (each step's `stream`), and when the model
# planning it named none, splits it at once, before the tool call returns
# (`tools._plan_goal`). After that the streams are the person's: moved and
# renamed by hand on the goal's page, or rearranged by Rouh the way the person
# says in their own words (`split` with `ask`).
#
# Petar, 27 September 2026 (fr_f9eb62fe270a), on goal 67, planned into five
# streams that a deploy then took away: "It was supposed to be split in
# streams from the get-go ... we shouldn't have a button Split into streams.
# But I should be able to: 1) be able to manage streams on this screen
# naturally. 2) be able to tell ai how to reorder streams and tasks in
# there." So the page has no Split button: it has the streams, which move,
# rename and reorder by hand, and a line to tell Rouh how to arrange them.
#
# Never by itself. Until 27 September 2026 the page split any plan with no
# streams saved the moment it opened, and every deploy put the server's
# copy of its plan back to main's, which had none: so the next time the page was
# open the person's own arrangement was split over again, six times in half
# an hour on goal 67 (fr_48647091affa, "once plan is made it shouldn't be
# changed on its own all the time"). The page no longer splits on its own,
# and since 22 October 2026 what it keeps is the goal's row, which no deploy
# touches (`rouh/taskmeta.py`).

SPLIT_SYSTEM = (
    "You split the steps of a plan into streams. A stream is steps that must happen "
    "one after another; different streams go on at the same time. Put every step that "
    "does not wait on another in a stream of its own, so as much as possible happens "
    "in parallel, and keep a step after the step it needs. A stream should end where "
    "it needs the person - a decision or an action only they can take - or where its "
    "part of the goal is complete. When the person says how they want the streams or "
    "the steps in them arranged, do exactly that and nothing more: every stream and "
    "step they did not mention stays as it is now, with its name, in its order. The "
    "streams are listed top to bottom in the order you give them. Use every step id "
    "exactly once. Name each stream in one to three words. Never use the em dash. "
    "Answer with one JSON object and nothing else: "
    "{\"streams\": [{\"name\": ..., \"steps\": [step ids in order]}]}.")

SPLIT_TIMEOUT = 60.0

#: What the steps to split are introduced with, a line each as `id | who | title`.
SPLIT_STEPS = "The steps to split, one a line, as id | who | title:"


#: What the streams as they stand are introduced with, a line each as `name: ids`.
SPLIT_NOW = "The streams as they are now, top to bottom, as name: step ids in order:"
#: And what the person asked for, in their own words.
SPLIT_ASK = "What the person asked:"


def split_text(v: dict, ask: str = "") -> str:
    lines = [f'{s["id"]} | {s["who"]} | {s["title"]}' for s in v["steps"]]
    out = f"{detail_for_model(v)}\n\n{SPLIT_STEPS}\n" + "\n".join(lines)
    if ask:
        now = [f'{lane["name"]}: {", ".join(lane["steps"])}' for lane in v["streams"]]
        out += f"\n\n{SPLIT_NOW}\n" + "\n".join(now) + f"\n\n{SPLIT_ASK} {ask}"
    return out


def unsplit(goal) -> bool:
    """Whether a goal's plan has more than one step and none of them is in a
    stream kept for it: none saved, or only streams of steps not there now."""
    folder = _folder(goal)
    block = _meta(folder).get("goal") if folder is not None else None
    block = block if isinstance(block, dict) else {}
    top = {row.id for row in _parts(goal.id)}
    kept = {i for one in _saved_streams(block) for i in one["steps"]}
    return len(top) > 1 and not (top & kept)


def split_guess(v: dict) -> list[dict]:
    """Streams without a model: each ends at the first step that needs the person.

    The plan is read in order, and a step the person does, or does with Rouh,
    closes the stream it is in; the next step starts another beside it."""
    out: list[dict] = []
    current: list[dict] = []
    for s in v["steps"]:
        current.append(s)
        if s["who"] != "rouh":
            out.append({"name": _one_line(current[-1]["title"], MAX_STREAM_NAME),
                        "steps": [x["id"] for x in current]})
            current = []
    if current:
        out.append({"name": _one_line(current[-1]["title"], MAX_STREAM_NAME),
                    "steps": [x["id"] for x in current]})
    return out


def read_split(said: str, v: dict) -> list[dict] | None:
    """The streams out of what the model wrote, or None when they cannot be used."""
    found = re.search(r"\{.*\}", said or "", re.S)
    try:
        body = json.loads(found.group(0)) if found else None
    except ValueError:
        return None
    streams = body.get("streams") if isinstance(body, dict) else None
    if not isinstance(streams, list) or not streams:
        return None
    ids = {s["id"] for s in v["steps"]}
    named = [i for one in streams if isinstance(one, dict)
             for i in (one.get("steps") or []) if i in ids]
    return streams if named else None


async def split(goal, ask: str = "", *, org_id: str | None = None) -> tuple[list[dict], bool]:
    """Split the plan into streams and keep them. Returns them, and whether
    Rouh split it (False: the guess, because Rouh could not be asked or read).

    With `ask`, the person's own words for how to arrange them, Rouh changes
    the streams as they stand the way they said. There is no guess for that:
    when Rouh cannot be asked or read, nothing changes and it is refused.

    Asked of the model the Models page has for splitting a goal, whichever
    company's it is (`rouh/llm.py`)."""
    from . import llm

    ask = _words(ask, 2000)
    v = await asyncio.to_thread(view, goal)
    if not v["steps"]:
        raise Refused("There is no plan to arrange yet.")
    streams = None
    try:
        got = await llm.ask("goal_split", system=SPLIT_SYSTEM,
                            messages=[{"role": "user", "content": split_text(v, ask)}],
                            max_tokens=2000, org_id=org_id, subject=str(goal.id),
                            timeout=SPLIT_TIMEOUT)
        streams = read_split(got.text, v)
    except asyncio.CancelledError:
        raise
    except Exception as exc:                      # noqa: BLE001 - the guess instead
        log.warning("a goal's plan could not be split by Rouh: %s", exc)
    by_rouh = streams is not None
    if ask and not by_rouh:
        raise Refused("Rouh could not be asked just now, so nothing was changed. "
                      "Try again in a moment.")
    if ask:
        # A stream kept under its name keeps its id, so what is open on the
        # page stays open.
        was = {lane["name"].lower(): lane["id"] for lane in v["streams"]}
        streams = [dict(one, id=was.get(str(one.get("name") or "").lower(), ""))
                   for one in streams if isinstance(one, dict)]
    kept = await asyncio.to_thread(arrange, goal, streams or split_guess(v))
    return kept, by_rouh


def put_in_stream(goal, step, name: str = "", *, after=None, first: bool = False) -> None:
    """One step moved where the person said, and nothing else moved.

    Into the stream of this name, made if it is new, or with no name into the
    stream of the step it goes `after`; right after that step, at the start
    with `first`, or else at the end. Every other step stays where it is.
    """
    name = _one_line(name, MAX_STREAM_NAME)
    if not name and after is None:
        raise Refused("Name the stream, or the step it goes after.")
    top = [row.id for row in _parts(goal.id)]
    if step.id not in top:
        raise Refused("Only a step of the plan goes in a stream, not a part of one.")
    if after is not None and after.id not in top:
        raise Refused("A step goes after another step of the plan, not a part of one.")
    if after is not None and after.id == step.id:
        raise Refused("A step cannot go after itself.")
    block = _meta(_folder(goal) or Path("/-")).get("goal") or {}
    streams = [dict(s, steps=[i for i in s["steps"] if i != step.id])
               for s in streams_of(block, top)]
    if name:
        into = next((s for s in streams if s["name"].lower() == name.lower()), None)
        if into is None:
            if len([s for s in streams if s["steps"]]) >= MAX_STREAMS:
                raise Refused(f"At most {MAX_STREAMS} streams side by side.")
            into = {"id": _stream_id(), "name": name, "steps": []}
            streams.append(into)
        if after is not None and after.id not in into["steps"]:
            raise Refused(f"\u201c{after.title}\u201d is not in the stream \u201c{into['name']}\u201d.")
    else:
        into = next(s for s in streams if after.id in s["steps"])
    if after is not None:
        into["steps"].insert(into["steps"].index(after.id) + 1, step.id)
    elif first:
        into["steps"].insert(0, step.id)
    else:
        into["steps"].append(step.id)
    arrange(goal, streams)


def rename_stream(goal, step, name: str) -> str:
    """The stream this step is in, given a new name. Returns the name it had."""
    name = _one_line(name, MAX_STREAM_NAME)
    if not name:
        raise Refused("Give the stream its new name.")
    top = [row.id for row in _parts(goal.id)]
    if step.id not in top:
        raise Refused("Only a step of the plan is in a stream, not a part of one.")
    block = _meta(_folder(goal) or Path("/-")).get("goal") or {}
    streams = streams_of(block, top)
    into = next(s for s in streams if step.id in s["steps"])
    was = into["name"]
    into["name"] = name
    arrange(goal, streams)
    return was


def retire_stream_chats() -> list[str]:
    """Take the chats streams were worked in out of the chat list, and forget them.

    From the afternoon of 27 September 2026, when every stream of a goal had a
    chat of its own (`STREAM_CHATS`). Nothing is deleted: each chat is marked
    archived, which the chat list leaves out (`conversations.all_chats`), and
    stays owned by the goal's task, so its history is read on the task's page
    and at its own address. The goal forgets which stream it was. Returns the
    chats taken out; a no-op once done."""
    st = _store()
    if st is None:
        return []
    gone = []
    for goal in _goal_tasks():
        folder = _folder(goal)
        if folder is None:
            continue
        meta = _meta(folder)
        block = meta.get("goal") if isinstance(meta.get("goal"), dict) else {}
        if STREAM_CHATS not in block:
            continue
        chats = block.get(STREAM_CHATS) if isinstance(block.get(STREAM_CHATS), dict) else {}
        for chat_id in chats.values():
            chat_id = str(chat_id or "")
            if chat_id and chat_id != block.get("chat") and st.get_chat(chat_id) is not None:
                st.update_chat(chat_id, state="archived")
                gone.append(chat_id)
        block.pop(STREAM_CHATS, None)
        meta["goal"] = block
        _write_meta(folder, meta)
    return gone


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import (  # noqa: E402
    FIRST_STREAM, MAX_STREAMS, MAX_STREAM_NAME, STREAMS, STREAM_CHATS, Refused, _folder, _meta,
    _one_line, _store, _words, _write_meta, log)
from .goals_finding import _goal_tasks, _parts  # noqa: E402
from .goals_views import view  # noqa: E402
from .goals_words import detail_for_model  # noqa: E402
