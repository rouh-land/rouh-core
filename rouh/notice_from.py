# SPDX-License-Identifier: Apache-2.0
"""Which chat or task a notification came from, by name, or what of Rouh's own made it.

The owner, 25 December 2026, of two notifications ("Shipped anyway: ..." and "The test install failed"):
"I can't figure out which chat those are from."

Read when a notification is drawn and never stored, so a renamed chat is said by its name now and every
notification ever kept says it too. In this order, the first that holds:

1. the chat it leads to, or the chat that started the run it is about (its key, its link, or the run a trial
   was a try of), a sub-agent's being its parent's. The heartbeat's own chats are nobody's conversation;
2. the task it leads to;
3. what of Rouh's own made it: the process that started its run, or the watch that wrote it (`MADE`).

A kind that says it by itself, such as Email or Morning brief, gets nothing more. The ones on screen are read
together, in a few queries however many there are.

A press on the notification goes there (`tap`), on the screen and on a phone. The owner, the same day: "can the
notification also take me to that chat when I click it? Knowing the name is good, but I don't want to go
searching for it." One whose press already has a purpose of its own keeps it (`OWN_PRESS`, and any that asks a
decision): its words still lead to the chat.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import unquote
from .wording import w

log = logging.getLogger("rouh.notice_from")

#: What made a notification no chat and no task is behind, by how its key begins, then by its kind.
MADE = (
    ("launch-install-", "From Rouh's test install"),
    ("launch-", "From the launch room"),
    ("trial-", "From a test of a change to Rouh"),
    ("relay-", "From Rouh's check of its own address"),
    ("codechange", "From Rouh's check of changes to its own code"),
    ("job-watch", "From Rouh's check of its scheduled jobs"),
    ("disk", "From Rouh's check of its disk"),
    ("tripwire", "From Rouh's permission switch"),
)
MADE_BY_KIND = {"apps": "From Rouh's check of your apps", "alarm": "From Rouh's check of itself", "rouh": "From Rouh itself"}

#: Kinds with something only the person can do, in a place that is not the chat: a step in the live browser, a
#: payment his bank asks about. A press on one opens the notification, with the way to that step.
OWN_PRESS = frozenset({"handoff", "browser", "payment"})

_RUN_KEY = re.compile(r"^(?:job|handoff):([^:]+):")
_TRIAL = re.compile(r"^/evolution/testing/(\d+)")
_STARTED_BY = re.compile(r"^(?:run|job) (\S+)$")
#: How far up a run's parents its chat is looked for, as `runs.chat_of` does.
DEPTH = 4


def _hrefs(row) -> list[str]:
    return [h for h in [str(row.link or "")] + [str(one.get("href") or "") for one in row.links or ()
                                                if isinstance(one, dict)] if h]


def _segment(href: str, start: str) -> str:
    return unquote(re.split(r"[/?#]", href[len(start):], maxsplit=1)[0]) if href.startswith(start) else ""


def _runs_of(who, rows) -> dict[int, str]:
    """The run each notification is about, by the notification's id."""
    out, trials = {}, {}
    for row in rows:
        got = _RUN_KEY.match(str(row.key or ""))
        run = got.group(1) if got else next((r for r in (_segment(h, "/run/") for h in _hrefs(row)) if r), "")
        if run:
            out[row.id] = run
        elif row.kind == "trials":
            number = next((m.group(1) for m in map(_TRIAL.match, _hrefs(row)) if m), "")
            if number:
                trials[row.id] = int(number)
    if trials:
        from .models import Trial

        by = dict(Trial.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id),
                                       number__in=set(trials.values())).values_list("number", "by"))
        for ident, number in trials.items():
            got = _STARTED_BY.match(str(by.get(number) or ""))
            if got:
                out[ident] = got.group(1)
    return out


def _chats_of(runs: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    """The chat each run was started from, a parent's for a sub-agent, and the process of Rouh's that started
    each run no chat did."""
    from . import heartbeat
    from .models import Run
    from .models.objects import Chat, Link

    chats: dict[str, str] = {}
    made: dict[str, str] = {}
    at = {r: r for r in runs}                      # the run asked about -> the one of its line looked at now
    for _ in range(DEPTH):
        looked = set(at.values())
        if not looked:
            break
        # bounded: the runs of the notifications on screen, by id.
        links = list(Link.objects.filter(rel="from", src_type="run", src_id__in=looked, dst_type="chat")
                     .order_by("created_at", "id").values_list("src_id", "dst_id"))
        there = set(Chat.objects.filter(id__in={c for _, c in links}).values_list("id", flat=True))
        newest = {src: chat for src, chat in links if chat in there}
        facts = {i: (m or "", p or "") for i, m, p in
                 Run.objects.filter(id__in=looked).values_list("id", "made_by", "parent_run_id")}
        up = {}
        for asked, now in at.items():
            maker, parent = facts.get(now, ("", ""))
            if maker and asked not in made:
                made[asked] = maker
            if newest.get(now):
                if newest[now] not in heartbeat.CHATS:
                    chats[asked] = newest[now]
            elif parent:
                up[asked] = parent
        at = up
    return chats, made


def _made_words(row, maker: str) -> str:
    if maker.startswith("process:"):
        from . import task_origin

        return f"From {task_origin.process_words(maker[len('process:'):])}"
    key = str(row.key or "")
    for start, words in MADE:
        if key.startswith(start):
            return words
    if row.kind == "job":
        return "From a job no chat started"
    return MADE_BY_KIND.get(row.kind or "rouh", "")


def of(who, rows) -> dict[int, dict]:
    """Where each of these notifications came from, by its id: `kind` ("chat", "task" or "rouh"), `words` as
    the screen says them, `href`, the chat or the task it is, "" for Rouh's own, and `tap`, whether a press on
    the notification goes there. Never raises: a notification is drawn without it rather than not at all."""
    rows = list(rows or ())
    if not rows:
        return {}
    try:
        out = _of(who, rows)
        for row in rows:
            if row.id in out:
                out[row.id]["tap"] = bool(out[row.id]["href"]) and not row.decision_id and row.kind not in OWN_PRESS
        return out
    except Exception:  # noqa: BLE001
        log.exception("where %d notifications came from could not be read", len(rows))
        return {}


def _of(who, rows) -> dict[int, dict]:
    from . import conversations, notices
    from .models.objects import Chat

    run_of = _runs_of(who, rows)
    chat_of_run, made = _chats_of(set(run_of.values())) if run_of else ({}, {})
    chat_of = {}
    for row in rows:
        chat = next((c for c in (_segment(h, "/chat/") for h in _hrefs(row)) if c), "") \
            or chat_of_run.get(run_of.get(row.id, ""), "")
        if chat:
            chat_of[row.id] = chat
    names = dict(Chat.objects.filter(id__in=set(chat_of.values())).values_list("id", "title")) if chat_of else {}
    out = {}
    for row in rows:
        chat = chat_of.get(row.id, "")
        if chat in names:
            name = "" if conversations.is_untitled(names[chat]) else " ".join(names[chat].split())
            out[row.id] = {"kind": "chat", "words": f"From the chat “{name}”" if name else "From a chat with no name yet",
                           "href": f"/chat/{chat}"}
            continue
        tasks = notices._leads({"link": row.link, "links": row.links, "decision_id": row.decision_id})[1]
        if tasks:
            folder, name = next(iter(tasks.items()))
            out[row.id] = {"kind": "task", "words": f"{w("From the task “")}{name}”", "href": f"/task/{folder}"}
            continue
        words = _made_words(row, made.get(run_of.get(row.id, ""), ""))
        if words:
            out[row.id] = {"kind": "rouh", "words": words, "href": ""}
    return out


def put(who, rows, items: list[dict]) -> list[dict]:
    """`items`, these rows as drawn (`notices.as_dict`), each with its `from`, and with the chat or task it came
    from among the places it leads when it was not one already."""
    came = of(who, rows)
    for one in items:
        got = came.get(one["id"])
        one["from"] = got or None
        if not got or not got["href"]:
            continue
        links = [dict(x) for x in one.get("links") or () if isinstance(x, dict)]
        if got["href"] in [one.get("link")] + [x.get("href") for x in links]:
            continue
        if one.get("link") and not any(x.get("href") == one["link"] for x in links):
            # The column draws the list alone when there is one, so where it led goes in it first.
            links.insert(0, {"to": "", "label": one.get("link_label") or "Open it", "href": one["link"],
                             "title": one.get("link_label") or "Open it"})
        label = "Chat" if got["kind"] == "chat" else w("Task")
        links.append({"to": got["kind"], "label": label, "href": got["href"], "title": f"Open the {label.lower()} this came from"})
        one["links"] = links
    return items


__all__ = ["of", "put"]
