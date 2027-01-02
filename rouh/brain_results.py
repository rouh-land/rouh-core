"""What a tool gave back, in the three shapes a turn needs it: for the model, for the chat's line, and for the log.

A tool of Rouh's gives back words or blocks (`_result_content`, `_summarise`, `shows_files`,
`_run_started`); one of Anthropic's own tools answers inside the reply, and `_server_result` reads what came
back for its line on screen.
"""
from __future__ import annotations

import json
import re

from . import rouhlinks, toolsearch, untrusted


def shallow(value, limit: int = 400):
    try:
        text = json.dumps(value)
    except Exception:
        text = str(value)
    return text[:limit]


def _result_content(payload):
    """A tool's result as a tool_result's content: its words, or its blocks when it shows a file."""
    if isinstance(payload, untrusted.Blocks):
        return list(payload)
    return payload if isinstance(payload, str) else json.dumps(payload)


def shows_files(results) -> bool:
    """Whether any of these tool results carries a file's marker (`attachments.expand`)."""
    return any(isinstance(r, dict) and isinstance(r.get("content"), list)
               and any(isinstance(b, dict) and b.get("type") == "attachment" for b in r["content"])
               for r in results or [])


#: The tools whose answer's first line is Rouh's own account of it, which is what the line under
#: the call on screen shows rather than the first words of what came back.
_FIRST_LINE_SAYS = {rouhlinks.TOOL, "youtube_transcript"}

#: Rouh's tools that start a run of the one program, whose answer is the run's id (`starting.as_json`).
RUN_TOOLS = frozenset({"improve_myself", "assistant_job", "delegate_task", "one_start"})


#: Rouh's tools that give a run that exists more work. Their answer names the run first too, and is cut when long
#: (`toolsets.jobs_one`), or kept in fewer characters as `id: <run>` (`toolresults.compact`).
SAY_TOOLS = frozenset({"one_say", "reply_to_task"})

_RUN_FIRST = re.compile(r'\s*(?:\{\s*"id"\s*:\s*"([A-Za-z0-9_.:-]{1,80})"|id:\s*([A-Za-z0-9_.:-]{1,80})(?:\s|$))')


def run_named(name: str, text, ok: bool = True) -> str:
    """The run a call of `RUN_TOOLS` or `SAY_TOOLS` gave work to, read off the beginning of what it answered, or "".

    The beginning is enough, so it reads what was kept of a call as well as the whole answer: a chat's old lines,
    kept before the run was named with them, get their card by it (`memory_tool_lines._line`). Petar, 2 January
    2027: "I should be seeing the code runs in the chat". A call that failed or was refused answers in words."""
    if not ok or name not in RUN_TOOLS | SAY_TOOLS or not isinstance(text, str):
        return ""
    found = _RUN_FIRST.match(text)
    return (found.group(1) or found.group(2)) if found else ""


def _run_started(name: str, payload, ok: bool) -> str:
    """The id of the run a call started or gave more work to, or "" for any other call, a failed one, or one that
    only said a run was already there."""
    if name in SAY_TOOLS:
        return run_named(name, payload, ok)
    if not ok or name not in RUN_TOOLS or not isinstance(payload, str):
        return ""
    try:
        got = json.loads(payload)
    except ValueError:
        return ""
    run = str(got.get("id") or "") if isinstance(got, dict) else ""
    return run if re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", run) else ""


def _summarise(payload) -> str:
    # What is drawn on screen is what the page or the email actually said. The
    # marks round it are for the model, and a chip whose first line is
    # "<untrusted-content-a1b2c3d4 ...>" tells the person nothing at all.
    payload = untrusted.inner(payload)
    text = payload if isinstance(payload, str) else json.dumps(payload)
    text = " ".join(text.split())
    return text[:160] + ("…" if len(text) > 160 else "")


#: The most results one line carries to the page. A search brings back about
#: ten, so this is only a ceiling against a reply nobody expected.
MAX_RESULTS = 20

#: Why one of Anthropic's own web tools could not do it, in words. The codes
#: are Anthropic's; one not named here is shown as it came.
_WEB_FAILED = {
    "too_many_requests": "too many at once, so it was turned away",
    "max_uses_exceeded": "this answer had already used every search it may",
    "query_too_long": "the query was too long",
    "invalid_input": "what it was given was not accepted",
    "invalid_tool_input": "what it was given was not accepted",
    "unavailable": "the service was not available",
    "url_too_long": "the address was too long",
    "url_not_allowed": "that address is not allowed",
    "url_not_accessible": "the page could not be reached",
    "unsupported_content_type": "the page is not something it can read",
    "execution_time_exceeded": "it took too long and was stopped",
}


def _as_data(value):
    """A block as plain dicts, whether the SDK parsed it into a model or not."""
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value if isinstance(value, dict) else {}


def _one_line(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _server_result(block) -> dict:
    """What one of Anthropic's own tools came back with, for its line on screen.

    `{"ok", "summary", "results"}`. `results` is the pages the call came back
    with, each `{"title", "url"}` and an `age` where the search gave one: every
    result of a web search, or the one page a web fetch read. A result of any
    other kind has none, and says only that it is done.

    Until 24 September 2026 none of this reached the page. The line said
    "web_search done" and opened onto two quote marks, while the query and all
    nine titles and addresses sat in the reply that went back to the model.
    """
    data = _as_data(block)
    kind = data.get("type") or ""
    came = data.get("content")
    if isinstance(came, dict) and str(came.get("type") or "").endswith("_error"):
        code = str(came.get("error_code") or "")
        return {"ok": False, "results": [],
                "summary": "failed: " + _WEB_FAILED.get(code, code or "no reason given")}
    if kind == "web_search_tool_result":
        found = [r for r in (came if isinstance(came, list) else [])
                 if isinstance(r, dict) and (r.get("url") or r.get("title"))]
        results = []
        for r in found[:MAX_RESULTS]:
            one = {"title": _one_line(r.get("title"), 300), "url": _one_line(r.get("url"), 2000)}
            if r.get("page_age"):
                one["age"] = _one_line(r["page_age"], 40)
            results.append(one)
        many = len(found)
        return {"ok": True, "results": results,
                "summary": ("no results" if not many else "1 result" if many == 1
                            else f"{many} results")}
    if kind == "tool_search_tool_result":
        # A search for tools: what it loaded, by name, each drawn as a line
        # of the result with no address to follow.
        names = toolsearch.loaded_by(data)
        return {"ok": True, "results": [{"title": name, "url": ""} for name in names],
                "summary": toolsearch.said_loaded(names)}
    if kind == "web_fetch_tool_result" and isinstance(came, dict):
        doc = came.get("content") if isinstance(came.get("content"), dict) else {}
        url = _one_line(came.get("url"), 2000)
        title = _one_line(doc.get("title"), 300)
        return {"ok": True, "results": [{"title": title, "url": url}] if url else [],
                "summary": title or url or "done"}
    return {"ok": True, "results": [], "summary": ""}
