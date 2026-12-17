"""Chats, the home of Rouh: every conversation in one plain list, and what waits on the person.

Petar, 17 December 2026, after Maria, the first person other than him with a Rouh of her own, got lost
in one General chat that forked by itself and in chats that moved into tasks without her seeing it:
the first screen on a phone and at a desk is the list of chats, newest first, one topic per chat,
nothing hidden and nothing moving (designs/chats-first/).

`read(who)` is the whole of what that screen draws, read when the screen is open (`GET /api/chathome`,
`app/chathome.js`) and again when the chats change:

- `chats`: every chat a person can open, General among them as an ordinary chat by its own title, and
  every sub-chat (a fork, `rouh/forks.py`) with `parent`, the chat it came off, so the list can draw it
  under that chat. A chat filed in a task carries the task's number and name: it is never taken out of
  the list for being filed. Each carries `last`, its last line, and `jobs`, the jobs started from it
  that are still going (how many, and since when), and `state`: `needs` when something of it waits on
  the person, `working` while a job of it runs, `done` when its last job finished in the last day, or
  "". `color` is its project's colour (a sub-chat's parent's when it has none). The page adds the
  chats being answered this instant (`answering` on `chats`), which are working too.

What waits on the person is no section of its own (Petar, 17 December 2026: "Needs you definitely
shouldn't exist as a section ... a chat that needs me, can have a yellow tag"): it is only each chat's
`needs` state.

Read only: nothing here writes, and a part that fails leaves its field empty rather than the screen.
"""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("rouh.chathome")

#: The most chats the list carries. A busy Rouh has a few hundred; the list is newest first, so the
#: oldest are the ones left for Search.
MOST = 300

#: How long a chat whose last job finished says done.
DONE_FOR = 24 * 3600.0

#: How much of a last line is sent: one line on a phone, never a whole answer.
LINE = 160

_RUNNING = frozenset({"starting", "running", "queued", "saving"})


#: Markdown's own marks, which a row shows as plain words: bold and italic stars, headings, quotes,
#: bullets and code ticks (Petar, 17 December 2026: rows said "**✅ Done: ...**" with the stars).
_MARKS = re.compile(r"(\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)|`+|^\s*(#{1,6}|>|[-*+]\s)\s*)")


def _line(text: str) -> str:
    """The first line of a message that has words on it, as plain words: the row says how it begins,
    never the whole of it run together."""
    first = ""
    for part in str(text or "").splitlines():
        part = _MARKS.sub("", part).strip()
        if part:
            first = part
            break
    words = " ".join(first.split())
    return words if len(words) <= LINE else words[: LINE - 1].rstrip() + "…"


def _last_lines(ids: list[str]) -> dict[str, dict]:
    """Each chat's last line, who said it and when, in one query (`messages`, live rows only, never a
    note the page does not draw)."""
    if not ids:
        return {}
    from .memory import _words
    from .models.memory import TranscriptMessage

    out: dict[str, dict] = {}
    rows = (TranscriptMessage.objects.filter(session_id__in=ids, live=True, note=False)
            .order_by("session_id", "-id").distinct("session_id")
            .values_list("session_id", "role", "content", "ts"))
    for chat, role, content, ts in rows:
        try:
            blocks = json.loads(content) if content and content[:1] in "[{\"" else content
        except ValueError:
            blocks = content
        try:
            words = _words(role, blocks)
        except Exception:  # noqa: BLE001 - a line that cannot be read is left out, not the list
            words = ""
        out[chat] = {"text": _line(words), "role": role, "at": ts}
    return out


def _forks() -> list[dict]:
    """Every sub-chat, as the list draws it: the chat's own row with `parent`. A fork made a task's chat
    was cut from where it came off and is an ordinary chat of its task (`forks.cut`), already listed."""
    from . import conversations, freechat, incognito
    from .models.objects import ChatFork
    from .models.objects import Chat as ChatTable
    from .objects import _chat

    parents = dict(ChatFork.objects.filter(cut_at__isnull=True).values_list("chat_id", "parent_id"))
    if not parents:
        return []
    hidden = incognito.ids() | freechat.ids()
    rows = (ChatTable.objects.filter(id__in=list(parents)).exclude(state="archived")
            .order_by("-last_activity", "id").values())
    st = conversations.store()
    said = st.message_counts(list(parents))
    out = []
    for row in rows:
        if row["id"] in hidden:
            continue
        item = conversations._as_row(_chat(row), said=int(said.get(row["id"], 0)))
        item["parent"] = parents.get(row["id"]) or ""
        out.append(item)
    return out


def _jobs(chat_ids: set[str]) -> tuple[dict[str, dict], list[dict]]:
    """The jobs of each chat (running ones counted, the oldest start kept, whether one waits on the person,
    and when the last one finished), and every job that waits on the person."""
    from . import runs

    out: dict[str, dict] = {}
    waiting: list[dict] = []
    rows = runs.all_runs(limit=runs.LIMIT, parent=None)
    chats = runs.chats_of([r.id for r in rows])
    now = time.time()
    for row in rows:
        word = runs.status_of(row)
        chat = chats.get(row.id, "")
        if word == "waiting":
            waiting.append({"run": row.id, "name": row.title or "A job", "chat": chat,
                            "at": row.updated_at or row.started_at})
        if not chat or chat not in chat_ids:
            continue
        mine = out.setdefault(chat, {"n": 0, "since": None, "waiting": False, "done_at": None})
        if word in _RUNNING:
            mine["n"] += 1
            start = row.started_at or now
            mine["since"] = start if mine["since"] is None else min(mine["since"], start)
        elif word == "waiting":
            mine["waiting"] = True
        elif word == "done" and row.ended_at:
            mine["done_at"] = max(mine["done_at"] or 0.0, float(row.ended_at))
    return out, waiting


def _decisions(who, chat_of_run: dict[str, str]) -> tuple[list[dict], int]:
    """The decisions waiting on the person, newest first, each with where it is answered."""
    from . import decisions as dmod
    from .models.rest import Decision

    now = time.time()
    try:
        skip = dmod.delegated(who)
    except Exception:  # noqa: BLE001
        skip = set()
    rows = (Decision.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                    status__in=dmod.ANSWERABLE)
            .order_by("-id").values("id", "number", "title", "source", "source_id", "status",
                                    "snoozed_until", "kind"))
    out = []
    for r in rows:
        if r["id"] in skip or r["kind"] == "action":
            continue
        if r["status"] == dmod.SNOOZED and (r["snoozed_until"] or 0) > now:
            continue
        chat = chat_of_run.get(str(r["source_id"] or ""), "") if r["source"] == "run" else ""
        out.append({"decision": r["id"], "name": str(r["title"] or "A decision").strip(),
                    "chat": chat, "href": f"/decisions/{r['number']}" if r["number"] else "/decisions",
                    "run": str(r["source_id"] or "") if r["source"] == "run" else ""})
    return out, len(out)


def _colours(rows: list[dict]) -> None:
    """Each chat's colour, as its task's or project's mark has it everywhere else: the colour of the
    nearest project above the task it is filed in, or above the project it sits in (`project_colors`),
    a name of the palette or a hex; a sub-chat with none of its own takes its parent's (Petar, 17
    December 2026: "consider using the color of the chat, which I believe usually comes from the project
    color"). "" for a chat in nothing coloured. One read of the tree for them all."""
    from . import conversations
    from .objectindex import _Tree, project_colors

    st = conversations.store()
    tree = _Tree(st)
    colours = project_colors(tree, st.colors())
    for r in rows:
        colour, up, depth = "", r.get("task_id") or r.get("folder_id") or "", 0
        while up and depth < 24:
            if up in colours:
                colour = colours[up]
                break
            up, depth = tree.owner.get(up), depth + 1
        r["color"] = colour
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if not r["color"] and r.get("parent") in by_id:
            r["color"] = by_id[r["parent"]].get("color", "")


def read(who) -> dict:
    """The whole of the Chats screen (the module's own words say what each part is)."""
    from . import conversations

    try:
        conversations.store()
    except Exception:  # noqa: BLE001
        pass
    try:
        top = conversations.all_chats(limit=MOST)
    except Exception:  # noqa: BLE001
        log.exception("the chats could not be read for the home")
        top = []
    try:
        subs = _forks()
    except Exception:  # noqa: BLE001
        log.exception("the sub-chats could not be read for the home")
        subs = []
    rows = top + subs
    ids = [r["id"] for r in rows]
    for r in rows:
        r.setdefault("parent", "")
        r["general"] = r["id"] == conversations.GENERAL
    try:
        _colours(rows)
    except Exception:  # noqa: BLE001
        log.exception("the colours could not be read for the home")
        for r in rows:
            r.setdefault("color", "")
    try:
        lines = _last_lines(ids)
    except Exception:  # noqa: BLE001
        log.exception("the last lines could not be read for the home")
        lines = {}
    try:
        jobs, waiting_runs = _jobs(set(ids))
    except Exception:  # noqa: BLE001
        log.exception("the jobs could not be read for the home")
        jobs, waiting_runs = {}, []
    chat_of_run = {w["run"]: w["chat"] for w in waiting_runs}
    try:
        decided, _count = _decisions(who, chat_of_run)
    except Exception:  # noqa: BLE001
        log.exception("the decisions could not be read for the home")
        decided = []
    # A job's question is a decision as well (`decision_desk`): it is named once.
    asked = {d["run"] for d in decided if d.get("run")}
    loose = [{"run": w["run"], "name": w["name"], "chat": w["chat"], "href": "",
              "decision": None} for w in waiting_runs if w["run"] not in asked]
    needs = loose + decided
    waits = {n["chat"] for n in needs if n.get("chat")}
    now = time.time()
    for r in rows:
        line = lines.get(r["id"]) or {}
        r["last"] = line.get("text", "")
        r["last_role"] = line.get("role", "")
        job = jobs.get(r["id"]) or {}
        r["jobs"] = {"n": job["n"], "since": job["since"]} if job.get("n") else None
        if r["id"] in waits or job.get("waiting"):
            r["state"] = "needs"
        elif job.get("n"):
            r["state"] = "working"
        elif job.get("done_at") and now - job["done_at"] < DONE_FOR:
            r["state"] = "done"
        else:
            r["state"] = ""
    rows.sort(key=lambda r: -(r.get("updated_at") or 0.0))
    return {"chats": rows, "general": conversations.GENERAL, "now": now}


__all__ = ["read"]
