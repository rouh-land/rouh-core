"""What a logged request of a model carried, part by part, for what a chat sends (`rouh/reading.py`).

The latest request of a chat (`_last_request`), and its instructions, its tool list and the context added
for its message, each counted once by its hash and kept. The size of the next message is worked out from
these (`rouh/reading_sent.py`).
"""
from __future__ import annotations

#: The context's stretches the strip already counts, row by row: the task's material (`block`).
_COUNTED_ABOVE = frozenset({"What this chat is reading"})


def _last_request(chat_id: str, org: str = ""):
    """The latest request a message of this chat sent, with its words kept; else this Rouh's latest of any chat,
    for the instructions and the tools, which are the same in every chat. (row, whether it is this chat's)."""
    import time

    from .models import LLMRequest

    held = _LAST.get((chat_id, org))
    if held and time.monotonic() - held[0] < 3:
        return held[1]
    fields = ("id", "org_id", "session_id", "started_at", "system_piece", "tools_piece", "message_pieces",
              "provider", "usage")
    q = LLMRequest.objects.filter(purpose="turn").exclude(status="sent").exclude(system_piece="")
    if org:
        # Only this organisation's requests: another's instructions are never anybody else's to see.
        q = q.filter(org_id=org)
    row = q.filter(session_id=chat_id).order_by("-started_at").values(*fields).first()
    got = (row, True) if row is not None else (q.order_by("-started_at").values(*fields).first(), False)
    if len(_LAST) > 200:
        _LAST.clear()
    _LAST[(chat_id, org)] = (time.monotonic(), got)
    return got


#: The latest request of each chat, for the few seconds one panel asks for it several times.
_LAST: dict[tuple, tuple] = {}


#: A logged tool list, by the hash of its piece: (its definitions, its row in the panel). Every turn sends the
#: same list until a tool changes, and it is some 470 KB of JSON: read and counted again for each new request,
#: it was most of a panel behind a busy server, because the latest request changes with every turn anywhere
#: (1 December 2026).
_TOOLS: dict[str, tuple[list, dict]] = {}

#: Rouh's instructions as a logged request sent them, by (the hash of their piece, the organisation): (the
#: instructions' row, the texts after the first, which older requests carried their context in).
_INSTRUCTIONS: dict[tuple, tuple[dict, list[str]]] = {}

#: The context a logged request added for its message, by (its instructions' hash, its messages' hashes, the
#: organisation).
_CONTEXT: dict[tuple, dict] = {}


def _kept(cache: dict, key, value, most: int = 20):
    if len(cache) > most:
        cache.clear()
    cache[key] = value
    return value


def _tools_of(h: str) -> tuple[list, dict]:
    """(the tool definitions, the tool list's row) of a logged tool list, by its piece's hash, worked out once."""
    from . import call_makeup, tokencount

    got = _TOOLS.get(h)
    if got is None:
        defs = call_makeup._bodies([h]).get(h) if h else []
        defs = defs if isinstance(defs, list) else []
        loaded = sum(1 for d in defs if isinstance(d, dict) and not d.get("defer_loading"))
        got = _kept(_TOOLS, h, (defs, {"tokens": tokencount.tools(defs), "loaded": loaded,
                                        "named": len(defs) - loaded, "parts": _tool_parts(defs)}))
    return got


def _instructions_of(h: str, org: str) -> tuple[dict, list[str]]:
    from . import call_makeup, tokencount

    got = _INSTRUCTIONS.get((h, org))
    if got is None:
        texts = call_makeup._system_texts(call_makeup._bodies([h]).get(h)) if h else []
        got = _kept(_INSTRUCTIONS, (h, org), (
            {"tokens": tokencount.instructions(texts[0]) if texts else 0,
             "parts": _instruction_parts(org, texts[0]) if texts else []}, list(texts[1:])))
    return got


def _context_of(row: dict, org: str, rest: list[str]) -> dict:
    from . import call_makeup

    hashes = tuple(row.get("message_pieces") or [])
    key = (row.get("system_piece") or "", hashes, org)
    got = _CONTEXT.get(key)
    if got is None:
        bodies = call_makeup._bodies(list(hashes))
        context = _context_parts(org, [""] + rest, [bodies.get(h) or {} for h in hashes])
        got = _kept(_CONTEXT, key, {"tokens": sum(p["tokens"] for p in context), "parts": context, "known": True},
                    100)
    return got


def _tools_hash(chat_id: str) -> str:
    """The hash of the tool list the next message of this chat declares, as its last message declared it."""
    row, _mine = _last_request(chat_id)
    return str((row or {}).get("tools_piece") or "")


def _defs(chat_id: str) -> list:
    """The tools the next message of this chat declares, as its last message declared them."""
    h = _tools_hash(chat_id)
    return _tools_of(h)[0] if h else []


def _context_parts(org: str, texts: list[str], msgs: list) -> list[dict]:
    """What the request added for its message alone, stretch by stretch, without what the strip counts above:
    the turn's context after the conversation (`brain.turn_context`), and on a request from before 23 November
    2026 the second block of the system prompt."""
    from . import call_makeup, tokencount

    said = [t for m in msgs if (t := call_makeup._turn_text(m)) is not None] + list(texts[1:])
    by: dict[str, int] = {}
    for words in said:
        for seg, part in call_makeup._segments(org, words):
            title = seg.get("title") or ""
            if title in _COUNTED_ABOVE:
                continue
            name = call_makeup.PARTS[call_makeup._turn_part(seg)][1]
            if name == "This message's context" and title:
                name = title
            by[name] = by.get(name, 0) + tokencount.text(part)
    return [{"label": k, "tokens": v} for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if v]


def _instruction_parts(org: str, text: str) -> list[dict]:
    """Rouh's instructions stretch by stretch (`prompting`, as `call_makeup` names them)."""
    from . import call_makeup, tokencount

    by: dict[str, int] = {}
    for seg, words in call_makeup._segments(org, text):
        name = call_makeup.PARTS[call_makeup._sys_part(seg)][1]
        by[name] = by.get(name, 0) + tokencount.instructions(words)
    return [{"label": k, "tokens": v} for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if v]


def _tool_parts(defs: list) -> list[dict]:
    """The tool list: each tool sent in full, the search tool, and the tools kept back to be searched for."""
    from . import tokencount

    out = []
    back = [d for d in defs if isinstance(d, dict) and d.get("defer_loading")]
    if back:
        out.append({"label": f"{len(back)} tools kept back until a search finds them", "tokens": tokencount.DEFERRED})
    for d in defs:
        if not isinstance(d, dict) or d.get("defer_loading"):
            continue
        if str(d.get("type") or "").startswith("tool_search_tool"):
            out.append({"label": "The tool search", "tokens": tokencount.TOOL_SEARCH})
        else:
            out.append({"label": str(d.get("name") or d.get("type") or "A tool"), "tokens": tokencount.definition(d)})
    if defs:
        out.append({"label": "What the model is told about using tools", "tokens": tokencount.TOOL_PREAMBLE})
    return sorted(out, key=lambda p: -p["tokens"])


def _org_of(who) -> str:
    """The organisation of whoever is asking, or of whoever this request speaks for (`tenancy.speaker`); "" for none."""
    if who is None:
        from .tenancy import speaker

        who = speaker()
    return str(getattr(who, "org_id", "") or "") if who is not None else ""
