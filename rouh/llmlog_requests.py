"""What was asked, kept once, and what the cost page says of a call.

The pieces a request is kept as (`_piece`, `_keep`), the copy of it that leaves a provider's private
reasoning out (`_log_safe`), and the short words of what was asked and what came back (`asked_of`,
`answered_of`). `llmlog.request_of` puts a request back together from its pieces.
"""
from __future__ import annotations

import hashlib
import json
import time

from .llmlog_context import OPENAI, PROVIDER

#: How much of what was asked and of what came back each row keeps for the cost page's "What was asked
#: and what came back" (`asked_of`, `answered_of`), kept whatever the words' own setting says, as the
#: cost is: the request as a person put it, never the page or the conversation it came with.
ASKED_MAX = 4000
ANSWER_MAX = 8000


def _capped(text, most: int) -> tuple[str, bool]:
    """The text with anything credential-shaped masked (`rouh_log.redact`), and cut at `most`."""
    from .rouh_log import redact

    text = redact(str(text or "")).strip()
    if len(text) > most:
        return text[:most].rstrip(), True
    return text, False


def _words_in(content) -> str:
    """The words a person wrote in one message, in any provider's shape, without tool results,
    pictures or documents."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    out = []
    for block in content:
        if isinstance(block, str):
            out.append(block)
        elif isinstance(block, dict) and block.get("type") in ("text", "input_text", "output_text"):
            out.append(str(block.get("text") or ""))
    return "\n\n".join(w for w in out if w.strip())


def asked_of(messages, said=None) -> dict:
    """What a call was asked, as a person would put it, for the cost page.

    Where the code making the call said it (`about(asked={...})`: Ask AI says the asker's own words,
    who they are and what they pointed at), that; else the last message of the conversation sent
    that a person wrote words in, never the instructions or the page sent with it."""
    if isinstance(said, dict) and str(said.get("words") or "").strip():
        words, cut = _capped(said.get("words"), ASKED_MAX)
        out = {"words": words, "truncated": cut, "from": "asker"}
        for key in ("who", "pointed_at"):
            value = " ".join(str(said.get(key) or "").split())
            if value:
                out[key] = _capped(value, 600)[0]
        return out
    for message in reversed(messages if isinstance(messages, list) else []):
        if isinstance(message, str):
            words = message
        elif isinstance(message, dict) and message.get("role", "user") == "user":
            words = _words_in(message.get("content"))
        else:
            continue
        if words.strip():
            words, cut = _capped(words, ASKED_MAX)
            return {"words": words, "truncated": cut, "from": "conversation"}
    return {}


def answered_of(text: str, blocks) -> dict:
    """What came back, for the cost page: the answer's words (never its thinking), and the names of
    the tools it called."""
    words, cut = _capped(text, ANSWER_MAX)
    tools = []
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind in ("tool_use", "server_tool_use", "function_call") and block.get("name"):
            tools.append(str(block["name"])[:80])
        elif kind == "web_search_call":
            tools.append("web_search")
    out: dict = {"words": words, "truncated": cut}
    if tools:
        out["tools"] = tools
    return out


def _dump(value) -> str:
    """The JSON a piece is kept as, and its digest taken of: compact, every key
    in the order it was sent, and every character as itself."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _log_safe(value, provider: str, parent_type: str = ""):
    """Copy a model payload without turn-only or provider-private reasoning data.

    This affects only the database copy. The SDK sends and receives the
    original values, so reasoning can still be handed back within a turn.
    """
    if isinstance(value, list):
        return [_log_safe(item, provider, parent_type) for item in value]
    if not isinstance(value, dict):
        return value
    kind = str(value.get("type") or parent_type)
    clean = {}
    for key, item in value.items():
        if provider == OPENAI and key == "encrypted_content":
            continue
        if provider == PROVIDER and ((kind == "thinking" and key == "signature")
                                     or (kind == "redacted_thinking" and key == "data")):
            continue
        clean[key] = _log_safe(item, provider, kind)
    return clean


def _piece(pieces: dict, kind: str, value) -> str:
    """The digest of one piece, noted to be kept. "" for a piece not sent."""
    if value is None:
        return ""
    text = _dump(value)
    digest = hashlib.sha256(f"{kind}\n{text}".encode()).hexdigest()
    pieces.setdefault(digest, (kind, text))
    return digest


def _keep(pieces: dict) -> None:
    """Write down the pieces nobody has sent before. The rest are there."""
    from .models import LLMPiece

    if not pieces:
        return
    # bounded: the pieces of this one request, by their hashes already in hand
    there = set(LLMPiece.objects.filter(hash__in=list(pieces)).values_list("hash", flat=True))
    now = time.time()
    fresh = [LLMPiece(hash=digest, kind=kind, body=text, size=len(text.encode()), created_at=now)
             for digest, (kind, text) in pieces.items() if digest not in there]
    if fresh:
        LLMPiece.objects.bulk_create(fresh, ignore_conflicts=True)
