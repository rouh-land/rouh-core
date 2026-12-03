"""How many tokens a piece of a request comes to, counted on what is sent, without asking a provider.

Petar, 17 November 2026, of a fork of General whose "Parent chat history" said it came to over 500,000
tokens when its turns were about 110,000 in all: "let's fix the thing that counts so it counts correctly".
The old count was a quarter of the characters of what was stored. This counts the blocks a turn actually
sends (`memory.Memory.history`, `context_editing.lean`, `attachments.hydrate`), block by block:

- words by their kind of characters (`text`): Opus 5.5's tokenizer takes about two and a half letters of
  English to a token, a digit or a mark of punctuation to about one, and a letter of any other script to
  more than one;
- a tool call by its name and its arguments as JSON, and a tool result by its words, each with the few
  tokens the API puts round it;
- a picture by its pixels, as Anthropic counts them (width times height over 750, once it is made to fit
  1568 pixels on its long side), and a PDF by its pages.

It is an estimate, measured against Anthropic's own count (count_tokens) on real conversations: within a few
percent on a conversation, which is what a size in a panel needs. Asking the provider for each panel would
make opening it wait on the network, and the size shown has to be there the moment it is pressed.
"""
from __future__ import annotations

import base64
import json
import re

#: Tokens of a character, by kind: a letter of the Latin alphabet, a digit, a punctuation mark or symbol, and a
#: character of any other script; whitespace goes with the word beside it. Fitted on 42 pieces of a real
#: General (prose, tool arguments and results) against count_tokens for claude-opus-5-5 on 17 November 2026:
#: 7.5% off on a piece on average, half a percent over all of them.
LETTER = 0.385
DIGIT = 0.95
MARK = 0.78
OTHER = 1.2
#: A web search's or fetch's page, which comes back encrypted: tokens of one of its characters (measured the
#: same day: 0.351 and 0.355 on two windows).
ENCRYPTED = 0.35
#: The tokens round each message, each tool call and each tool result.
PER_MESSAGE = 4
PER_CALL = 12
PER_RESULT = 6
#: A picture's tokens: its pixels over this, once it fits `PICTURE_EDGE` on its long side.
PICTURE_PIXELS = 750
PICTURE_EDGE = 1568
PICTURE_MOST = 1_600
#: A PDF page, its words and its picture together.
PDF_PAGE = 1_800

#: The ASCII letters, digits and white space, deleted from a text's bytes to count them (`_count`).
_LETTERS = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_DIGITS = b"0123456789"
_ASCII_SPACE = b" \t\n\r\x0b\x0c\x1c\x1d\x1e\x1f"
#: White space beyond ASCII (a no-break space, an em space): rare, so found by a search only in a text that has
#: anything beyond ASCII at all.
_WIDE_SPACE = re.compile(r"[^\x00-\x7f\S]")


#: The count of each long text, by the text: the panel that sizes a chat counts every message of it again
#: after each new one (`reading`), and looking a text up is far quicker than counting it.
_COUNTED: dict[str, int] = {}
#: Texts shorter than this are counted every time; the most characters kept.
_COUNT_FROM = 256
_COUNTED_MOST = 30_000_000
_counted_chars = 0


def text(s: str) -> int:
    """About how many tokens these words are."""
    global _counted_chars
    if not s:
        return 0
    if len(s) >= _COUNT_FROM:
        got = _COUNTED.get(s)
        if got is None:
            got = _count(s)
            if _counted_chars + len(s) > _COUNTED_MOST:
                _COUNTED.clear()
                _counted_chars = 0
            _COUNTED[s] = got
            _counted_chars += len(s)
        return got
    return _count(s)


def _count(s: str) -> int:
    # Every count in C, by what deleting a kind of character takes away: a loop over every letter in Python was
    # most of a panel, and a search that listed every letter it found was 1.3 s of the panel for a task of 580
    # pages (3 December 2026). The same counts as `[A-Za-z]`, `[0-9]` and `\s` found.
    raw = s.encode("ascii", "ignore")
    ascii_ = len(raw)
    letters = ascii_ - len(raw.translate(None, _LETTERS))
    digits = ascii_ - len(raw.translate(None, _DIGITS))
    space = ascii_ - len(raw.translate(None, _ASCII_SPACE))
    other = len(s) - ascii_
    if other:
        space += len(_WIDE_SPACE.findall(s))
    marks = ascii_ - letters - digits - space
    return max(1, round(letters * LETTER + digits * DIGIT + marks * MARK + other * OTHER))


def _picture(block: dict) -> int:
    """A picture's tokens, from its own pixels when they can be read."""
    try:
        from . import attachments

        data = base64.b64decode(str((block.get("source") or {}).get("data") or ""))
        size = attachments._picture_size(data)
    except Exception:  # noqa: BLE001 - a picture that cannot be measured is taken at its most
        size = None
    if not size:
        return PICTURE_MOST
    w, h = size
    scale = min(1.0, PICTURE_EDGE / max(w, h, 1))
    return max(1, min(PICTURE_MOST, round((w * scale) * (h * scale) / PICTURE_PIXELS)))


def _pdf(block: dict) -> int:
    try:
        data = base64.b64decode(str((block.get("source") or {}).get("data") or ""))
    except Exception:  # noqa: BLE001
        return PDF_PAGE
    pages = len(re.findall(rb"/Type\s*/Page(?![a-z])", data))
    return PDF_PAGE * max(1, pages)


def _field(block, name: str):
    return block.get(name) if isinstance(block, dict) else getattr(block, name, None)


def _server(b) -> int:
    """A block of a server tool's result (a web search's or fetch's): its encrypted pages by their length,
    and its words, titles and addresses as words."""
    if isinstance(b, dict):
        total = 0
        for k, v in b.items():
            if k == "encrypted_content" and isinstance(v, str):
                total += round(len(v) * ENCRYPTED)
            elif isinstance(v, str):
                total += text(v) if k not in ("type",) else 1
            else:
                total += _server(v)
        return total
    if isinstance(b, list):
        return sum(_server(v) for v in b)
    return 0


def content(c) -> int:
    """A message's content: a string, or a list of blocks."""
    if isinstance(c, str):
        return text(c)
    total = 0
    for b in c if isinstance(c, list) else []:
        kind = _field(b, "type")
        if kind == "text":
            total += text(str(_field(b, "text") or ""))
        elif kind in ("tool_use", "server_tool_use"):
            args = _field(b, "input")
            total += PER_CALL + text(str(_field(b, "name") or "")) + text(
                json.dumps(args, ensure_ascii=False) if args is not None else "")
        elif kind == "tool_result":
            total += PER_RESULT + content(_field(b, "content"))
        elif kind == "image":
            total += _picture(b if isinstance(b, dict) else {})
        elif kind == "document":
            total += _pdf(b if isinstance(b, dict) else {})
        elif kind in ("thinking", "redacted_thinking"):
            continue                      # never sent back from the history (`brain`)
        else:
            try:
                total += _server(b if isinstance(b, dict) else b.model_dump())
            except Exception:  # noqa: BLE001
                total += text(str(b))
    return total


def messages(msgs: list) -> int:
    """A list of messages, as the API is sent them."""
    return sum(PER_MESSAGE + content(_field(m, "content")) for m in msgs or [])


# --- the parts of a request that are not the conversation's words -----------------------------------------
#
# Petar, 25 November 2026 (task 182, step 182-19): the strip's panel said a chat read about 31,000 tokens when
# its messages went out with about 64,000. Measured that day with count_tokens for claude-opus-5-5 on real
# requests (each the very request the log kept, which count_tokens put at the tokens the call was billed):
# Rouh's instructions, the list of tools, and the tools a search found in the conversation, which the API
# turns back into their whole definitions every time they are named. None of them is words of the
# conversation, so `messages` never counted them.

#: Rouh's instructions count this much of what `text` says (16,455 for 17,084 on the system prompt).
INSTRUCTIONS = 0.963
#: A tool's definition, as the API counts it, of what `text` says of it as JSON: 0.88 to 0.94 for tools sent in
#: full, 0.91 to 0.97 for those a search found (561 for 638, 2,778 for 2,952, 11,109 for 12,165, 7,210 for
#: 7,429).
DEFINITION = 0.92
#: The API's own words about tools, once a request has any (286), the tool search tool (292 on top), and the
#: catalogue of every tool kept back to be searched for (2,251, the same for 170 tools as for 183).
TOOL_PREAMBLE = 286
TOOL_SEARCH = 292
DEFERRED = 2_251


def instructions(s: str) -> int:
    """Rouh's instructions, the system prompt."""
    return round(text(s) * INSTRUCTIONS) if s else 0


#: Anthropic's own tools, which a request names in a line and the API sends as its own long description
#: (measured 25 November 2026, each alone, the preamble taken off): web search and web fetch.
SERVER_TOOLS = {"web_search": 2_440, "web_fetch": 1_483}


def definition(tool: dict) -> int:
    """One tool's definition, sent in full or found by a search."""
    kind = str((tool or {}).get("type") or "")
    for prefix, n in SERVER_TOOLS.items():
        if kind.startswith(prefix):
            return n
    body = {k: v for k, v in (tool or {}).items() if k not in ("defer_loading", "cache_control")}
    return round(text(json.dumps(body, ensure_ascii=False)) * DEFINITION)


def tools(defs: list) -> int:
    """The tool list of a request as the API counts it: what it says about tools, the search tool, the
    catalogue of tools kept back, and every tool sent in full."""
    defs = [d for d in defs or [] if isinstance(d, dict)]
    if not defs:
        return 0
    total = TOOL_PREAMBLE
    if any(d.get("defer_loading") for d in defs):
        total += DEFERRED
    for d in defs:
        if d.get("defer_loading"):
            continue
        if str(d.get("type") or "").startswith("tool_search_tool"):
            total += TOOL_SEARCH
        else:
            total += definition(d)
    return total


def found(msgs: list, defs: list) -> int:
    """The tools a search found in this conversation, which the API sends again as their whole definitions
    every time a search result names one (a tool named twice is counted twice)."""
    by = {str(d.get("name")): d for d in defs or [] if isinstance(d, dict) and d.get("name")}
    total = 0
    for m in msgs or []:
        for b in _field(m, "content") if isinstance(_field(m, "content"), list) else []:
            if _field(b, "type") != "tool_search_tool_result":
                continue
            body = _field(b, "content")
            refs = body.get("tool_references") if isinstance(body, dict) else None
            for r in refs or []:
                name = str(r.get("tool_name") or "") if isinstance(r, dict) else ""
                if name in by:
                    total += definition(by[name])
    return total
