"""A slow reading, said exactly, and its fix aimed at the right code (`request_slow`).

Petar, 29 November 2026, of the notice "Loading your goals took 10 seconds. Fix it starts a run
to make it quick.": "when I get one of those, I want to know exactly which page, which call was
made. and the suggestion to fix what. because for repeating stuff like tasks and chats, it should
be optimizing all tasks and chats. for specific one off pages like the metabolism, it should be
fixing that specifically."

So the page sends what it saw (`POST /api/build-quick/slow`: the call, how long it took, the
answer's `Server-Timing`, `rouh/reqtiming.py`, and the screen it was on), and `describe` answers
with everything the notice and its Fix it need, decided here from the call's address:

- **The page**: the screen's name and address, and the one thing it shows when it shows one
  (task 58, the chat called Budget).
- **The call**: its method and address, what it was for in plain words, how long the browser
  waited, and where the server says the time went (before Rouh had it, waiting for a thread,
  the database, the slowest query).
- **The scope**: ``kind`` when the call reads one of many of a kind (a task, a chat, a run, a
  card, a quest ...), so the fix is aimed at the shared code every one of them goes through and
  makes all of them quick; ``page`` when it is a one-off page or list (Goals, Metabolism, the list
  of chats), so the fix is aimed at that page's own load path.
- **The target**: one key for the code to fix (``kind:/api/transcript``,
  ``page:/api/goals``), which is also the first line of the run's brief, so two slow chats are
  one notice and one run, and a run already going on it is offered instead of a second.

No model is asked, and nothing is kept.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs, unquote, urlsplit

log = logging.getLogger("rouh.slow_reads")

#: The kinds a reading can be one of many of: (one, all of them, what they share).
KINDS: dict[str, tuple[str, str]] = {
    "chat": ("this chat", "every chat"),
    "task": ("this task", "every task"),
    "project": ("this project", "every project"),
    "run": ("this run", "every run"),
    "card": ("this card", "every card"),
    "page": ("this page of a task", "every task's page"),
    "quest": ("this quest", "every quest"),
    "contact": ("this contact", "every contact"),
    "idea": ("this idea", "every idea in the Incubator"),
    "trial": ("this trial", "every trial"),
    "decision": ("this decision", "every decision"),
    "gene": ("this gene", "every gene"),
    "thought": ("this thought", "every thought"),
    "watch": ("this title", "every title on the watch list"),
    "item": ("this one", "every one of them"),
}

#: The query values that name one thing of a kind.
ITEM_PARAMS: dict[str, str] = {"chat": "chat", "thread": "chat", "rel": "task", "task": "task",
                               "doc": "page", "run": "run", "card": "card"}

#: Readings with one thing in their address, as (pattern, kind); the group is the thing.
ITEM_PATHS: list[tuple[re.Pattern, str]] = [
    (re.compile(p), k) for p, k in (
        (r"^/api/job/([^/]+)", "run"),
        (r"^/api/one/runs?/([^/]+)", "run"),
        (r"^/api/quests/(\d+)", "quest"),
        (r"^/api/incubator/(\d+)", "idea"),
        (r"^/api/trials/(?:jobs/|problems/|requests/)?(\d+)", "trial"),
        (r"^/api/decisions/(\d+)", "decision"),
        (r"^/api/(?:evolution/)?genes/(?:log/)?(\d+)", "gene"),
        (r"^/api/thoughts/(\d+)", "thought"),
        (r"^/api/watch/(\d+)", "watch"),
        (r"^/api/box/(\d+)", "item"),
        (r"^/api/people/([^/]+)", "contact"),
        (r"^/api/contact-(?:card|files)/([^/]+)", "contact"),
        (r"^/api/link/(?:peer|spaces|contact)/([^/]+)", "item"),
        (r"^/api/apps/(?:servers/|commands/)?(\d+)", "item"),
        (r"^/api/canvas/card$", "card"),
    )
]

#: What a reading was for, in the person's words (the page's own `WHAT`, said here once).
WHAT: list[tuple[re.Pattern, str]] = [
    (re.compile(p), w) for p, w in (
        (r"^/api/machine/load", "how busy this machine is, for the orb"),
        (r"^/api/reading", "which messages of this chat you have read"),
        (r"^/api/brief/one-thing", "the day's one thing"),
        (r"^/api/brief", "the morning brief"),
        (r"^/api/easy-start", "the getting-started tips"),
        (r"^/api/transcript", "a chat's earlier messages"),
        (r"^/api/threads", "the list of chats"),
        (r"^/api/canvas/cards", "a chat's cards on the canvas"),
        (r"^/api/canvas", "a card on the canvas"),
        (r"^/api/workspace/index", "the list of every task and project"),
        (r"^/api/workspace/task", "a task's page"),
        (r"^/api/workspace/step", "a step's page"),
        (r"^/api/workspace", "the tasks and their files"),
        (r"^/api/task-docs|^/api/task-time", "a task's files"),
        (r"^/api/offline", "this device's offline copy"),
        (r"^/api/settings", "your settings"),
        (r"^/api/reminders", "Clockwork's reminders"),
        (r"^/api/goals", "your goals"),
        (r"^/api/quests/\d", "a quest"),
        (r"^/api/quests", "the list of quests"),
        (r"^/api/decisions/\d", "a decision"),
        (r"^/api/decisions", "the decisions waiting on you"),
        (r"^/api/actions", "Your part"),
        (r"^/api/control", "Active and History"),
        (r"^/api/comments", "comments"),
        (r"^/api/usage|^/api/spend", "usage and costs"),
        (r"^/api/job/", "a run"),
        (r"^/api/one/", "the runs"),
        (r"^/api/share", "sharing"),
        (r"^/api/rules", "the rules"),
        (r"^/api/highlights", "highlights"),
        (r"^/api/notifications", "the notifications"),
        (r"^/api/page-pdf|^/api/page-gdoc", "a copy of a page"),
        (r"^/api/since-read", "what changed on a page since you read it"),
        (r"^/api/incubator/\d", "an idea in the Incubator"),
        (r"^/api/incubator", "the Incubator"),
        (r"^/api/evolution", "Evolution"),
        (r"^/api/genes", "the genes"),
        (r"^/api/trials", "the trials"),
        (r"^/api/thoughts", "your thoughts"),
        (r"^/api/watch", "the watch list"),
        (r"^/api/people|^/api/contact", "a contact"),
        (r"^/api/heartbeat", "the heartbeat"),
        (r"^/api/apps", "Apps"),
        (r"^/api/receipts", "receipts"),
        (r"^/api/agent-instructions", "the agent instructions"),
    )
]

#: The words for the parts of `Server-Timing`, by name.
PART_WORDS = {
    "lane": "waiting for the background lane",
    "start": "before its first database query (waiting for a thread, and for Python's lock behind other work)",
    "db": "in the database",
    "query": "the slowest single query",
}


def what_for(path: str) -> str:
    p = urlsplit(path).path
    for pat, words in WHAT:
        if pat.search(p):
            return words
    return "something this screen asked for (" + p + ")"


def endpoint_of(path: str) -> str:
    """The address with each thing in it put as its kind: the shared code path, as a key."""
    parts = urlsplit(path)
    p = parts.path
    for pat, kind in ITEM_PATHS:
        m = pat.search(p)
        if m and m.groups():
            p = p[:m.start(1)] + "{" + kind + "}" + p[m.end(1):]
            break
    p = re.sub(r"/\d+(?=/|$)", "/{n}", p)
    keys = sorted(k for k in parse_qs(parts.query, keep_blank_values=True) if k in ITEM_PARAMS)
    if keys:
        p += "?" + "&".join(f"{k}={{{ITEM_PARAMS[k]}}}" for k in keys)
    return p


def item_of(path: str) -> tuple[str, str]:
    """The kind and the one thing a reading is of, or ("", "") for a page or a list."""
    parts = urlsplit(path)
    for pat, kind in ITEM_PATHS:
        m = pat.search(parts.path)
        if m:
            if m.groups():
                return kind, unquote(m.group(1))
            ident = (parse_qs(parts.query).get("id") or [""])[0]
            if ident:
                return kind, ident
    query = parse_qs(parts.query)
    for key, kind in ITEM_PARAMS.items():
        value = (query.get(key) or [""])[0].strip()
        if value:
            return kind, value
    return "", ""


def name_item(kind: str, ident: str) -> str:
    """What the person calls one thing: task 58, Pricing; the chat called Budget."""
    ident = str(ident or "").strip().strip("/")[:300]
    if not ident:
        return ""
    if kind in ("task", "page", "project"):
        folder = ident.split("?")[0]
        bits = [b for b in folder.split("/") if b]
        for b in reversed(bits):
            m = re.match(r"^(\d+)(?:-(\d+))?\.(.+)$", b)
            if m:
                words = m.group(3).replace("-", " ").replace(".md", "")
                if m.group(2):
                    return f"step {m.group(1)}-{m.group(2)}, {words}"
                return f"task {m.group(1)}, {words}"
        return (bits[-1] if bits else ident) if kind != "page" else ident
    if kind in ("chat", "run", "card"):
        try:
            from . import addressing

            row = addressing.at({"card": "artifact"}.get(kind, kind), ident)
            title = str(getattr(row, "title", "") or "").strip() if row is not None else ""
        except Exception:  # noqa: BLE001 - a name is never worth failing the notice for
            log.debug("slow_reads: no name for %s %s", kind, ident, exc_info=True)
            title = ""
        one = {"chat": "the chat", "run": "the run", "card": "the card"}[kind]
        return f"{one} called {title}" if title else f"{one} {ident[:24]}"
    return f"{kind} {ident[:40]}"


def screen_item(screen: str) -> tuple[str, str]:
    """The one thing the screen's own address names, as (kind, name), or ("", "")."""
    p = urlsplit(screen or "/").path
    m = re.match(r"^/(chat|task|project|run|artifact)/(.+)$", p)
    if not m:
        return "", ""
    kind = {"artifact": "card"}.get(m.group(1), m.group(1))
    return kind, name_item(kind, unquote(m.group(2)))


def parse_timing(header: str) -> dict[str, dict]:
    """``Server-Timing`` as {name: {"ms": float, "desc": str}}."""
    out: dict[str, dict] = {}
    for part in str(header or "").split(","):
        bits = [b.strip() for b in part.split(";") if b.strip()]
        if not bits:
            continue
        name = re.sub(r"[^A-Za-z0-9_-]", "", bits[0])[:20]
        entry = {"ms": 0.0, "desc": ""}
        for b in bits[1:]:
            k, _, v = b.partition("=")
            if k == "dur":
                try:
                    entry["ms"] = max(0.0, float(v))
                except ValueError:
                    pass
            elif k == "desc":
                entry["desc"] = v.strip('"')[:120]
        if name:
            out[name] = entry
    return out


def _s(ms: float) -> str:
    return f"{ms / 1000:.1f} s" if ms >= 1000 else f"{ms:.0f} ms"


def where_time_went(ms: float, timing: dict[str, dict]) -> tuple[list[str], str]:
    """The time, part by part, in words, and the biggest part in one phrase."""
    total = timing.get("total", {}).get("ms")
    if total is None:
        return ([f"The browser waited {_s(ms)}; the answer did not say where the server spent it."],
                "")
    lines: list[str] = []
    before = max(0.0, ms - total)
    parts: list[tuple[float, str]] = [(before, "before Rouh's server had the request (network, proxy, or a server too busy to take it)")]
    lane = timing.get("lane", {}).get("ms", 0.0)
    start = timing.get("start", {}).get("ms")
    db = timing.get("db", {})
    db_ms = db.get("ms", 0.0)
    after = total - lane - (start or 0.0) - db_ms
    if lane:
        parts.append((lane, PART_WORDS["lane"]))
    if start is not None:
        parts.append((max(0.0, start - lane), PART_WORDS["start"]))
    parts.append((db_ms, f"in the database ({db.get('desc') or 'no queries'})"))
    parts.append((max(0.0, after), "in Python after that (the view's own work, files read, other waits)"))
    lines.append(f"The browser waited {_s(ms)}; Rouh's server spent {_s(total)} on it.")
    for part_ms, words in parts:
        if part_ms >= 1:
            lines.append(f"- {_s(part_ms)} {words}")
    q = timing.get("query")
    if q and q.get("ms", 0) >= 1:
        lines.append(f"- the slowest query took {_s(q['ms'])}: {q.get('desc') or 'a query'}")
    biggest = max(parts, key=lambda p: p[0])
    short = {
        PART_WORDS["lane"]: "waiting for the background lane",
        PART_WORDS["start"]: "waiting before its first query",
        parts[0][1]: "before the server got it",
    }.get(biggest[1], biggest[1].split(" (")[0])
    return lines, (f"{_s(biggest[0])} of it {short}" if biggest[0] >= 0.3 * ms else "")


def describe(method: str, path: str, ms: float, status: int, *, timing: str = "", screen: str = "/",
             screen_name: str = "", later: str = "") -> dict:
    """Everything the notice and its Fix it say, for one slow reading."""
    method = (method or "GET").upper()[:8]
    path = str(path or "")[:600]
    ms = max(0.0, float(ms or 0))
    screen = str(screen or "/")[:300]
    screen_name = str(screen_name or "").strip()[:80] or screen
    p = urlsplit(path).path
    endpoint = endpoint_of(path)
    what = what_for(path)
    kind, ident = item_of(path)
    scope = "kind" if kind else "page"
    item = name_item(kind, ident) if kind else ""
    s_kind, s_item = screen_item(screen)
    parts = parse_timing(timing)
    lines, biggest = where_time_went(ms, parts)
    if scope == "kind":
        one, every = KINDS.get(kind, KINDS["item"])
        target = f"kind:{endpoint.split('?')[0]}"
        fix = f"Fix it: one run speeds up {every}, not only {item or one}."
        fix_long = (f"One run that makes {what} quick for {every}, in the code they all go through "
                    f"(`{method} {endpoint}`), not only for {item or one}. Another {kind} that is slow "
                    "the same way is this same fix, so it starts no second run.")
        title = f"Make {what} load quickly for {every} (slow reading: {method} {endpoint})"
    else:
        every = ""
        target = f"page:{p}"
        on = screen_name if not s_item else "this screen"
        fix = f"Fix it: speeds up this reading of {on} only."
        fix_long = (f"A run that makes {what} quick on {on}: this page's own reading (`{method} {p}`), "
                    "its view, its queries and what it waits on, and nothing else.")
        title = f"Make {what} load quickly (slow reading: {method} {p})"
    where = screen_name + (f", {s_item}" if s_item else "")
    background = later in ("1", "now")
    named = (s_item[:1].upper() + s_item[1:]) if s_item else screen_name.rstrip(".")
    headline = f"{named} was slow to load." if not background else "A reading behind this screen was slow."
    body_lines = [
        f"{method} {p}" + (f" ({item})" if item else "") + f" took {ms / 1000:.1f} s"
        + (f", {biggest}." if biggest else "."),
        fix,
    ]
    details = [
        f"**The page:** {where} (`{screen}`)",
        f"**The call:** `{method} {path}` - {what}" + (f", for {item}" if item else "")
        + (", asked in the background for a row or a count, not for what you were looking at" if background else "")
        + f"; answered {status} after {ms / 1000:.1f} s.",
        "",
        "**Where the time went:**",
        "",
        *lines,
        "",
        "**What Fix it will fix:** " + fix_long,
    ]
    brief = [
        title,
        "",
        "A reading of Rouh's own page was slow, and the screen said so.",
        "",
        f"- The page: {where} (`{screen}`)",
        f"- The call: `{method} {path}` ({what}), answered {status} after {ms / 1000:.1f} s"
        + (" (asked in the background, `X-Rouh-Later: " + later + "`)" if background else ""),
        f"- The shared code path: `{method} {endpoint}`",
        "",
        "Where the time went, from the answer's `Server-Timing` (`rouh/reqtiming.py`):",
        "",
        *lines,
        "",
    ]
    if scope == "kind":
        brief += [
            f"Scope: {every}. This reading is one of many of the same kind: the same code answers it "
            f"for {every}. Fix that shared path so all of them are quick, not just {item or one}; "
            "measure on a world with several of them, some large, and show the time before and after "
            "for more than one.",
        ]
    else:
        brief += [
            f"Scope: this page. `{method} {p}` is one reading of one page ({screen_name}). Fix that "
            "reading's own load path (its view, its queries, the files it reads, anything it waits "
            "on), and leave the rest alone.",
        ]
    brief += [
        "",
        "Find where the time goes, make it answer in well under a second (behind a busy chat turn "
        "too, not only on an idle server), show the time before and after, and land it.",
    ]
    return {
        "target": target,
        "scope": scope,
        "kind": kind,
        "every": every,
        "item": item,
        "what": what,
        "call": {"method": method, "path": path, "endpoint": endpoint, "ms": round(ms), "status": status},
        "timing": parts,
        "page": {"address": screen, "name": screen_name, "item": s_item},
        "background": background,
        "headline": headline,
        "body": "\n".join(body_lines),
        "details": "\n".join(details),
        "fix": fix,
        "fix_long": fix_long,
        "title": title,
        "brief": "\n".join(brief),
    }
