"""What the real API would refuse in a request, and what its prompt cache would bill for one.

The refusals are the real API's own 400s, in its own words: settings a model does not take
(`refuses`), a prompt past the context window (`too_long`), breakpoints (`cache_refusal`), system
messages inside the conversation (`system_message_refusal`), a server tool's call that lost its result
(`server_call_refusal`) and a citation sent back short (`citation_refusal`). The cache is one for the
process (`_cached`), kept by the prefix rule (`cache_usage`).

Used by `fake_model.build_app`, which asks the refusals first and works out the usage only for a
request it answers.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from .fake_model_reading import _flat

#: The generation of a model id, by family: "claude-sonnet-5" is 5.
#:
#: Searched rather than anchored, because a Bedrock or Vertex id puts the
#: vendor in front of the same name.
_GENERATION = re.compile(r"(?:sonnet|opus|fable|haiku)-(\d{1,2})(?!\d)")


def _generation(model: str) -> int:
    found = _GENERATION.search((model or "").lower())
    return int(found.group(1)) if found else 0


def refuses(body: dict) -> str:
    """Why the real API would answer this request with a 400, or "" if it would not.

    The rules a test cannot afford to take on trust. The models Rouh runs on
    now - Sonnet 5, which answers out loud, and Opus 5.5 - dropped the sampling
    parameters and the hand-sized thinking budget that every model before them
    took, and they do not ignore them: the request fails outright, every turn,
    and the person gets no answer at all.

    That is the whole failure this stands in for. A temperature left on a
    request, or extended thinking turned on by hand, is a one-line change that
    passes every unit test, answers nothing in front of the person, and is
    indistinguishable here from the model simply not replying. So this says no,
    in the shape the API says it, and a browser test that asks for an answer
    out loud catches it on the way past.

    Left deliberately narrow: only what Anthropic documents as rejected. A
    stand-in that invents a rule is worse than one that misses it.
    """
    # The real API refuses the whole request when two tools share a name. The
    # containers sent run_command twice on 31 October 2026 and every chat there
    # failed with exactly this, while the stand-in went on answering.
    names = [t.get("name") for t in body.get("tools") or [] if isinstance(t, dict)]
    if len(names) != len(set(names)):
        return "tools: Tool names must be unique."
    model = body.get("model") or ""
    thinking = body.get("thinking")
    if _generation(model) < 5:
        # The other way round, and the one nobody looks for: Haiku 4.5 is in
        # the picker beside the other two and takes neither an effort level nor
        # adaptive thinking. A request built for the model that answers most of
        # the time is a 400 here and the person gets silence.
        if (body.get("output_config") or {}).get("effort"):
            return ("output_config.effort: Extra inputs are not permitted. "
                    "This model does not support effort.")
        if isinstance(thinking, dict) and thinking.get("type") == "adaptive":
            return ("thinking.type: Input should be 'enabled' or 'disabled'. "
                    "Adaptive thinking arrived with the 4.6 generation.")
        return ""                       # everything else 4.5 and earlier takes
    for name in ("temperature", "top_p", "top_k"):
        if body.get(name) is not None:
            return (f"{name}: Extra inputs are not permitted. "
                    "This model does not support sampling parameters.")
    if isinstance(thinking, dict):
        if thinking.get("budget_tokens") is not None:
            return ("thinking.budget_tokens: Extra inputs are not permitted. "
                    "Use `output_config.effort` instead.")
        if thinking.get("type") == "enabled":
            return ("thinking.type: Input should be 'adaptive' or 'disabled'. "
                    "Extended thinking is not configured by hand on this model.")
        # Opus 5.5 thinks whether it is asked to or not: turned off, at any
        # effort, is a 400. Effort is the only dial it has.
        if thinking.get("type") == "disabled" and _thinks_always(model):
            return ("thinking.type: Input should be 'adaptive'. "
                    "Thinking cannot be disabled on this model; lower the effort instead.")
        # Opus 5 takes thinking turned off, but only up to effort high. Asked
        # to think its hardest with thinking off, it refuses the pair rather
        # than choosing one of them.
        effort = (body.get("output_config") or {}).get("effort")
        if (thinking.get("type") == "disabled" and "opus" in model.lower()
                and effort in ("xhigh", "max")):
            return f"thinking: Thinking may not be disabled at effort {effort}."
    # Nor will it be made to call a tool: it chooses, and a request that
    # chooses for it is refused.
    if (_thinks_always(model)
            and (body.get("tool_choice") or {}).get("type") in ("any", "tool")):
        return 'tool_choice: type "tool" and "any" are not supported for this model.'
    return ""


def _thinks_always(model: str) -> bool:
    """Opus 5.5, which took thinking-off and forced tool use away from Opus 5."""
    return "opus-5-5" in (model or "").lower()


#: About how many bytes of a request make one token. The real count is the
#: tokenizer's and is often nearer three for HTML; four keeps this stand-in
#: from refusing anything the real API would take, and a request made to be
#: too long is too long by far more than the difference.
BYTES_A_TOKEN = 4


def _attached_bytes(value) -> int:
    """The bytes of pictures and documents sent inline, which the real API
    counts by what they are and not by their length."""
    if isinstance(value, dict):
        if value.get("type") == "base64" and isinstance(value.get("data"), str):
            return len(value["data"])
        return sum(_attached_bytes(v) for v in value.values())
    if isinstance(value, list):
        return sum(_attached_bytes(v) for v in value)
    return 0


def context_window(model: str) -> int:
    """How many tokens the model reads at once: a million for Opus 5.5, Opus 5
    and Sonnet 5, two hundred thousand for Haiku 4.5."""
    return 1_000_000 if _generation(model) >= 5 else 200_000


def too_long(raw: bytes, body: dict) -> str:
    """The real API's refusal of a request past the model's context window, or "".

    Its own words, "prompt is too long: 1052341 tokens > 1000000 maximum",
    because those are what a reader of the refusal looks for
    (`askai.overflowed`). A page too big for the model is how a test gets
    here: nothing typed asks for it.
    """
    window = context_window(body.get("model") or "")
    tokens = (len(raw) - _attached_bytes(body)) // BYTES_A_TOKEN
    if tokens <= window:
        return ""
    return f"prompt is too long: {tokens} tokens > {window} maximum"


# --------------------------------------------------------------------------
# Standing in for the prompt cache.
# --------------------------------------------------------------------------

#: The most breakpoints the real API takes in one request. A fifth is a 400.
MOST_BREAKPOINTS = 4

#: How many blocks back a breakpoint looks for a prefix an earlier request
#: wrote. The real API counts a run of tool calls, or of tool results, as one
#: block; here every block is one, which only ever finds less than it would.
LOOKBACK = 20

#: The shortest prefix the real API writes, in tokens. Shorter, a breakpoint
#: writes nothing and says nothing about it. Opus 5 writes from 512 and Haiku
#: 4.5 from 4096; this is between, and far below any prompt of Rouh's.
MIN_CACHED = 1024

#: How long a prefix is kept, in seconds, from the request that last wrote or
#: read it, by the `ttl` its breakpoint named.
TTL_SECONDS = {"5m": 300, "1h": 3600}

#: The prefixes written so far: digest of the prompt up to a breakpoint ->
#: (when it goes, how long it lives). One for the whole server, as the real
#: one is one for a whole workspace.
_cached: dict[str, tuple[float, int]] = {}


def _ttl_of(block) -> int:
    """How long the breakpoint on this block keeps its prefix, or 0 for none."""
    mark = block.get("cache_control") if isinstance(block, dict) else None
    if not isinstance(mark, dict):
        return 0
    return TTL_SECONDS.get(mark.get("ttl") or "5m", TTL_SECONDS["5m"])


def _positions(body: dict) -> list[tuple[str, int, int]]:
    """The prompt the way the API reads it, one block at a time, in its order:
    the tools, the system prompt, then the messages.

    For each block: a digest of everything up to and including it, its size
    in tokens, and how long its breakpoint keeps it (0 for none). The digest
    leaves `cache_control` out, because a mark says where to cache and is not
    part of what is cached; and it starts from the model, because a cache is
    the model's own. A message whose content is a string is the one text
    block it is on the wire.
    """
    digest = hashlib.sha256(("model " + str(body.get("model") or "")).encode())
    out: list[tuple[str, int, int]] = []

    def take(lead: str, block) -> None:
        plain = ({k: v for k, v in block.items() if k != "cache_control"}
                 if isinstance(block, dict) else block)
        text = lead + json.dumps(plain, sort_keys=True, ensure_ascii=False)
        digest.update(text.encode())
        size = max(1, (len(text) - _attached_bytes(plain)) // BYTES_A_TOKEN)
        out.append((digest.hexdigest(), size, _ttl_of(block)))

    for tool in body.get("tools") or []:
        take("tool ", tool)
    system = body.get("system")
    if isinstance(system, str):
        system = [{"type": "text", "text": system}] if system else []
    for block in system or []:
        take("system ", block)
    # Thinking and effort are read ahead of the messages: changing either
    # misses the conversation's cache and keeps the prompt's.
    digest.update(json.dumps([body.get("thinking"),
                              (body.get("output_config") or {}).get("effort")],
                             sort_keys=True).encode())
    for message in body.get("messages") or []:
        content = message.get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for n, block in enumerate(content or []):
            take(("\n" + str(message.get("role")) + " ") if n == 0 else " ", block)
    return out


#: The fields of a citation the real API wants back even when they are null,
#: by the citation's type (the SDK's `Required[Optional[str]]`).
CITATION_NULLABLE = {
    "char_location": "document_title", "page_location": "document_title",
    "content_block_location": "document_title",
    "web_search_result_location": "title", "search_result_location": "title",
}


def citation_refusal(body: dict) -> str:
    """The real API's 400 about a citation sent back without a field it needs, or "".

    Learned from the real API on 16 November 2026 (`llm_requests` 766893): a
    page fetched with no title of its own is cited with `document_title:
    null`, and the citation sent back in a later turn without that key is
    refused, in these very words.
    """
    for n, message in enumerate(body.get("messages") or []):
        content = message.get("content")
        for b, block in enumerate(content if isinstance(content, list) else []):
            cites = block.get("citations") if isinstance(block, dict) else None
            for c, cite in enumerate(cites if isinstance(cites, list) else []):
                kind = cite.get("type") if isinstance(cite, dict) else None
                need = CITATION_NULLABLE.get(kind)
                if need and need not in cite:
                    return (f"messages.{n}.content.{b}.text.citations.{c}."
                            f"{kind}.{need}: Field required")
    return ""


def server_call_refusal(body: dict) -> str:
    """The real API's 400 about a call of its own that lost its result, or "".

    Learned from the real API on 5 and 6 October 2026 (`llm_requests` 41425,
    51597, 53144, 53216, and the chats that went on fine around them): a
    `server_tool_use` is answered by a result block naming it in the same
    reply, or, asked for beside a tool of the caller's, by the reply after the
    tool results it waited for. A call still waiting in the newest reply is
    run when the request goes out, but only when nothing but tool results
    follows it; a line of text after them, or a new question after them in a
    later turn, is refused. Messages of one role next to each other are read
    as one, as the API reads them; the index said is the request's own, which
    is not always the one the API says (its numbering is its own).
    """
    merged: list[tuple[str, list]] = []
    first: list[int] = []
    for n, message in enumerate(body.get("messages") or []):
        content = message.get("content")
        blocks = ([{"type": "text", "text": content}] if isinstance(content, str)
                  else list(content or []))
        if merged and merged[-1][0] == message.get("role"):
            merged[-1][1].extend(blocks)
        else:
            merged.append((message.get("role"), blocks))
            first.append(n)

    def results(blocks) -> set:
        return {b.get("tool_use_id") for b in blocks
                if str(b.get("type", "")).endswith("_tool_result")
                and b.get("type") not in ("tool_result", "mcp_tool_result")}

    def only_results(blocks) -> bool:
        return bool(blocks) and all(b.get("type") == "tool_result" for b in blocks)

    for i, (role, blocks) in enumerate(merged):
        if role != "assistant":
            continue
        later = set()
        if (i + 2 < len(merged) and merged[i + 1][0] == "user"
                and only_results(merged[i + 1][1])):
            later = results(merged[i + 2][1])
        waiting = (i == len(merged) - 1
                   or (i == len(merged) - 2 and only_results(merged[-1][1])))
        for b in blocks:
            if b.get("type") != "server_tool_use" or waiting:
                continue
            if b.get("id") in results(blocks) or b.get("id") in later:
                continue
            name = b.get("name") or ""
            kind = "tool_search" if name.startswith("tool_search") else name
            return (f"messages.{first[i]}: `{name}` tool use with id `{b.get('id')}` was found "
                    f"without a corresponding `{kind}_tool_result` block")
    return ""


def as_read(body: dict) -> dict:
    """The request the way the model reads it: each `{"role": "system"}` message inside
    `messages` (a turn's own context, `brain.turn_context`) is more of the system prompt,
    after what the top-level `system` says, and is not in the conversation."""
    messages = body.get("messages") or []
    told = [m for m in messages if isinstance(m, dict) and m.get("role") == "system"]
    if not told:
        return body
    system = body.get("system")
    if isinstance(system, str):
        system = [{"type": "text", "text": system}] if system else []
    more = [{"type": "text", "text": m["content"] if isinstance(m.get("content"), str)
             else _flat(m.get("content"))} for m in told]
    return {**body, "system": list(system or []) + more,
            "messages": [m for m in messages if not (isinstance(m, dict) and m.get("role") == "system")]}


#: The models of the list that refuse a system message inside `messages`, in the real
#: API's words (`config.takes_system_messages`).
NO_SYSTEM_MESSAGES = ("claude-sonnet-5", "claude-haiku-4-5", "claude-opus-4-7", "claude-sonnet-4-6")


def system_message_refusal(body: dict) -> str:
    """The real API's 400 about a system message inside `messages`, or "": refused by a
    model that takes none, first in the list, and wherever it does not follow a user
    message or is followed by something other than the model's reply."""
    messages = body.get("messages") or []
    for n, message in enumerate(messages):
        if not isinstance(message, dict) or message.get("role") != "system":
            continue
        if str(body.get("model") or "") in NO_SYSTEM_MESSAGES:
            return "role 'system' is not supported on this model"
        after = messages[n + 1].get("role") if n + 1 < len(messages) else None
        if n == 0 or messages[n - 1].get("role") != "user" or after not in (None, "assistant"):
            return f"messages.{n}: a system message must follow a user message and be last or before an assistant turn"
    return ""


def cache_refusal(body: dict) -> str:
    """The real API's 400 about this request's breakpoints, or "".

    Two rules, both of them Anthropic's own: four breakpoints at most, and a
    prefix kept an hour never after one kept five minutes.
    """
    ttls = [ttl for _digest, _size, ttl in _positions(body) if ttl]
    if len(ttls) > MOST_BREAKPOINTS:
        return (f"A maximum of {MOST_BREAKPOINTS} blocks with cache_control may be "
                f"provided. Found {len(ttls)}.")
    shorter = 0
    for ttl in ttls:
        if shorter and ttl > shorter:
            return ("A cache_control block with ttl='1h' must not come after one "
                    "with ttl='5m'.")
        shorter = ttl if not shorter else min(shorter, ttl)
    return ""


def cache_usage(body: dict, now: float | None = None) -> dict:
    """What the real API would bill this request's input as, and its cache left
    as the request would leave it.

    Each breakpoint looks for a prefix already written at itself or up to
    `LOOKBACK` blocks before it, and the longest one found is read. Every
    breakpoint past that is written, and what is written is billed once, from
    the end of what was read to the last breakpoint. The rest is sent at the
    full price. A read keeps its prefix as long again.

    `{"input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
    "cache_creation"}`, the names the real usage has, the last of them how the
    writes split between the two lifetimes.
    """
    now = time.time() if now is None else now
    positions = _positions(body)
    upto, total = [], 0
    for _digest, size, _ttl in positions:
        total += size
        upto.append(total)
    marks = [n for n, (_digest, _size, ttl) in enumerate(positions) if ttl]
    hit = -1
    for mark in marks:
        for n in range(mark, max(-1, mark - LOOKBACK - 1), -1):
            kept = _cached.get(positions[n][0])
            if kept and kept[0] > now:
                hit = max(hit, n)
                break
    read = upto[hit] if hit >= 0 else 0
    if hit >= 0:
        _cached[positions[hit][0]] = (now + _cached[positions[hit][0]][1],
                                      _cached[positions[hit][0]][1])
    # Each stretch written is billed at the lifetime of the breakpoint that
    # ends it, and the usage says how the writes split between the two.
    split = {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0}
    end = read
    for mark in marks:
        if mark > hit and upto[mark] >= MIN_CACHED:
            ttl = positions[mark][2]
            _cached[positions[mark][0]] = (now + ttl, ttl)
            key = ("ephemeral_1h_input_tokens" if ttl >= TTL_SECONDS["1h"]
                   else "ephemeral_5m_input_tokens")
            split[key] += upto[mark] - end
            end = upto[mark]
    written = end - read
    return {"input_tokens": total - end, "cache_read_input_tokens": read,
            "cache_creation_input_tokens": written, "cache_creation": split}


def usage_file(record_dir: str) -> str:
    """Where every request's usage is written down, a line of JSON each, beside
    the directory the requests themselves are written to: the file it was
    written under, its model, how many breakpoints it carried, and its usage."""
    return record_dir.rstrip("/") + "-usage.jsonl"
