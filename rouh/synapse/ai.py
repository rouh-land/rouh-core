"""Everything Synapse asks of a model, all of it written down.

Three kinds of call, as the spec has them (D64):

- **embeddings**, for search by meaning (D37): Voyage AI's `voyage-4` at
  1,024 dimensions since 3 October 2026, with the query asked as a `query` and
  everything stored as a `document`. Datasets made before then keep OpenAI's
  `text-embedding-3-large` until their vectors are moved (`vectors.py`): a
  dataset's vectors are all one space's, and a question is embedded in that
  space, because two spaces' numbers mean nothing to each other. Since
  20 December 2026 voyage-4-nano, run on this machine (`localembed.py`),
  makes voyage-4's vectors when there is no Voyage key, in the same space
  (`SPACES`), so a Rouh needs no key to search by meaning;
- **generative** calls, all of them OpenAI's, for the X-ray and judgement links (D9), layers (D54),
  the map's words (D16), the checkpoint and the answer (D50) and the judge (D77);
- **decisions** (D66): one interface, `decide`, in the spec's Choice, Score and
  Noul shape, with the backend a setting per purpose.

The decision backends:

- `openai_decisions`: OpenAI's Decisions API, announced at DevDay on 29 September
  2026, on GPT-6 Luna. Asked of this key on 3 October 2026 it answered `403
  Decision API is not enabled for this user.`; on 23 October 2026 it answered.
  It is asked through the one Decisions client (`llm.decide_model`), in the shape
  OpenAI's reference gives. The status is checked again every hour and on
  request, and while it refuses, the generative backend answers and every
  answer says so.
- `generative`: a normal OpenAI model asked the same questions with its answer
  forced to the allowed labels by structured output, with the probability of
  each label read off the log probabilities of the answer's token. gpt-4.1-mini
  by default, because it returns the other labels' log probabilities; GPT-6
  Luna and GPT-5.4 were measured returning only the chosen token's.
- `off`: the point takes its fallback (D69).

Every request goes through `llmlog.openai_client`, so it is a row of
`llm_requests` like every other model request in Rouh, and every call is also
a `synapse.call` row on the operation it was part of, with its backend, model,
version, tokens, time and the items it held.

All of it runs on one event loop of its own, in a thread, so the rest of
Synapse can be plain synchronous code on a thread and still make many calls at
once (`run`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import threading
import time
from concurrent.futures import TimeoutError as FutureTimeout

from .. import costs, llmlog
from ..config import config, takes_effort as config_takes_effort
from . import db

log = logging.getLogger("rouh.synapse.ai")

EMBED_DIMS = 1024
#: The embedding models, by who answers them: Voyage's API, OpenAI's, and this machine itself
#: (voyage-4-nano, `localembed.py`, since 20 December 2026).
VOYAGE_MODELS = ("voyage-4",)
OPENAI_EMBED_MODELS = ("text-embedding-3-large", "text-embedding-3-small")
LOCAL_MODELS = ("voyage-4-nano",)
#: Models whose vectors are one space, each listed with every model it can be compared with. Voyage's
#: fourth family was trained into one space (its model card); the vectors of a passage made by each
#: point the same way (cosine well above any two different passages'), checked on 20 December 2026.
#: So a dataset's vectors are named by its space's model (`synapse.dataset.vec_model`, `voyage-4`), each
#: passage says which member made it (`embed_model`), and search reads every member's
#: (`search.py`). Any other model is a space of its own.
SPACES = {"voyage-4": ("voyage-4", "voyage-4-nano"), "voyage-4-nano": ("voyage-4", "voyage-4-nano")}
#: The choices of which member makes a dataset's vectors (`numbers.py`, `embed_documents_with` and
#: `embed_queries_with`): `auto` is hosted voyage-4 when this machine has a Voyage key, and
#: voyage-4-nano on this machine when it has none.
EMBED_WITH = ("auto", "voyage-4", "voyage-4-nano")
PROBE_EVERY = 3600

_loop: asyncio.AbstractEventLoop | None = None
_loop_lock = threading.Lock()
_client = None
_client_key = ""
_claude = None
_claude_key = ""
_voyage = None


class NoKey(RuntimeError):
    """This machine has no key for the provider asked."""


class Unanswered(RuntimeError):
    """The model was asked, and its answer cannot be used: cut off while it thought (`cut`), refused
    (`refused`), empty (`empty`) or in no shape that was asked for (`unreadable`). Never a success: until
    28 December 2026 such an answer was taken as one that said nothing, so 8,119 items of one memory were
    marked read with no fact on them (task 182, step 182-44). What the call used is kept (`usage`), so its
    cost is written down all the same."""

    SAID = {"cut": "{model} ran out of room before it had answered",
            "refused": "{model} declined to answer",
            "empty": "{model} gave an empty answer",
            "unreadable": "{model} gave an answer that could not be read"}

    def __init__(self, why: str, model: str = "", *, usage: dict | None = None, served: str = "", more: str = ""):
        super().__init__(self.SAID[why].format(model=model or "the model") + (f" ({more})" if more else ""))
        self.why, self.usage, self.served = why, dict(usage or {}), served


#: What each provider says of an answer it stopped for want of room, and of one its safeguards stopped.
_CUT = ("max_tokens", "max_output_tokens", "length", "model_context_window_exceeded")
_REFUSED = ("refusal", "content_filter")


def answered(words: str, schema: dict, *, model: str, stopped: str = "", usage: dict | None = None,
             served: str = "", hold: bool = False) -> dict:
    """The one JSON object an answer is, on every road, or `Unanswered` saying why there is none. `stopped` is
    why the provider says it ended; `hold` puts it in its schema's shape first, for an answer the provider did
    not hold to it itself."""
    def no(why: str, more: str = "") -> Unanswered:
        return Unanswered(why, served or model, usage=usage, served=served, more=more)

    if stopped in _REFUSED:
        raise no("refused")
    words = (words or "").strip()
    if not words:
        raise no("cut" if stopped in _CUT else "empty")
    try:
        parsed = _json_in(words) if hold else json.loads(words)
    except ValueError:
        parsed = None
    needs = list(schema.get("required") or [])
    # An answer that leaves an empty list out is still one; one that leaves out most of what it was asked is not.
    if not isinstance(parsed, dict) or (needs and sum(1 for k in needs if k in parsed) * 2 < len(needs)):
        raise no("cut" if stopped in _CUT else "unreadable")
    if hold:
        try:
            return held_to(schema, parsed)
        except (TypeError, ValueError) as exc:
            raise no("cut" if stopped in _CUT else "unreadable", str(exc)[:200]) from exc
    return parsed


class VoyageError(RuntimeError):
    """Voyage AI said no, or could not be reached; `status` is its HTTP status."""

    def __init__(self, message: str, status: int | None = None, retry_after: float = 0.0):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def have_key() -> bool:
    return bool(getattr(config, "openai_api_key", ""))


def have_voyage() -> bool:
    return bool(getattr(config, "voyage_api_key", ""))


def is_local(model: str) -> bool:
    return str(model or "") in LOCAL_MODELS


def is_voyage(model: str) -> bool:
    """Asked of Voyage's API (voyage-4-nano is Voyage's too, and runs here)."""
    return str(model or "").startswith("voyage-") and not is_local(model)


def can_embed(model: str) -> bool:
    """Whether this machine can make that model's vectors: its key, or for one run here, not turned off."""
    if is_local(model):
        from . import localembed

        return localembed.enabled()
    return have_voyage() if is_voyage(model) else have_key()


def space(model: str) -> tuple[str, ...]:
    """Every model whose vectors can be compared with `model`'s, itself included."""
    return SPACES.get(str(model or ""), (str(model or ""),))


_again = threading.local()


@contextlib.contextmanager
def rereading(paid: bool, within: bool = False):
    """Old items read again on this thread (`reread.py`): their questions go only on a plan with room for them
    beside new readings, or on the paid key once the owner has said so (`paid`); until then nothing here is paid
    for, their vectors and small decisions included (`free_only`). `within`: inside the day's limit on the key their
    owner chose for all of memory's reading (`reads_road.waits`)."""
    was = getattr(_again, "on", None)
    _again.on = {"paid": bool(paid), "within": bool(within)}
    try:
        yield
    finally:
        _again.on = was


def is_reread() -> bool:
    """Whether this thread is reading an old item again."""
    return getattr(_again, "on", None) is not None


def limited() -> bool:
    """Whether what this thread reads on a key stays inside the day's limit: everything but a pile of old items whose
    owner started it by itself."""
    on = getattr(_again, "on", None)
    return not on or on["within"]


def free_only() -> bool:
    """Whether what this thread asks must cost nothing."""
    on = getattr(_again, "on", None)
    return bool(on) and not on["paid"]


def embedder(model: str, input_type: str, choice: str = "auto") -> str:
    """Which model makes a vector for a dataset whose vectors are `model`'s: a question (`query`) or a
    stored passage (`document`). Within a space of several models, `choice` (a dataset's
    `embed_queries_with` or `embed_documents_with`) if this machine can make it; else, `auto`, the
    hosted model when its key is here and the one on this machine when not. Outside one, `model`."""
    members = space(model)
    if len(members) == 1:
        return model
    if free_only():
        choice = next((m for m in members if is_local(m)), choice)
    if choice in members and can_embed(choice):
        return choice
    for m in (model, *members):
        if not is_local(m) and can_embed(m):
            return m
    for m in members:
        if is_local(m) and can_embed(m):
            return m
    return model


def _ensure_loop() -> asyncio.AbstractEventLoop:
    global _loop
    with _loop_lock:
        if _loop is None or _loop.is_closed():
            loop = asyncio.new_event_loop()
            thread = threading.Thread(target=loop.run_forever, name="synapse-ai", daemon=True)
            thread.start()
            _loop = loop
        return _loop


def run(coro, timeout: float = 300.0):
    """Run a coroutine on Synapse's own event loop and wait for it, from a thread."""
    future = asyncio.run_coroutine_threadsafe(coro, _ensure_loop())
    try:
        return future.result(timeout)
    except FutureTimeout:
        future.cancel()
        raise TimeoutError("the model did not answer in time")


def _openai():
    global _client, _client_key
    key = getattr(config, "openai_api_key", "")
    if not key:
        raise NoKey("This machine has no OPENAI_API_KEY, so Synapse cannot ask OpenAI anything.")
    if _client is None or key != _client_key:
        _client = llmlog.openai_client(key, max_retries=1, timeout=120.0)
        _client_key = key
    return _client


# How long Memory waits for a model to read something (Petar, 18 November 2026, task 182, step
# 182-05: "lets not stop waiting at 2 and 3 minutes"). Until then OpenAI's connection gave up at
# 120 s and `generate` at 180 s, and the SDK's own second try after a time-out was always cut off
# about 60 s in: 1,060 X-ray reads on gpt-6-luna timed out at 2 minutes, most likely charged, and
# 144 second tries were cut off. In the live log for the 30 days to 18 November the reads that did
# finish took 40 s at the median, 62 s at the 90th percentile and 77 s at the 99th (X-ray, 127,892
# calls), so the long tail past 2 minutes is the one that was being thrown away.
#: The longest a generative call may wait for its answer (httpx's read timeout: the whole answer, as
#: these calls are not streamed).
READ_TIMEOUT = 600.0
#: The longest it may take to reach the provider at all, so a dead network still fails fast.
CONNECT_TIMEOUT = 15.0
#: A failure that came this soon is tried once more, and only then: a time-out never is, so the
#: second try always has its whole `READ_TIMEOUT` inside `GENERATE_LIMIT`.
RETRY_WITHIN = 60.0
#: The most a second try waits before it goes (a rate limit's own retry-after, capped).
RETRY_PAUSE_MOST = 20.0
#: The outer limit of one `generate`: one failed first try that came within `RETRY_WITHIN`, the
#: pause, a whole second try, and a margin. Always longer than all of them together.
GENERATE_LIMIT = RETRY_WITHIN + RETRY_PAUSE_MOST + READ_TIMEOUT + 10.0

_long = None
_long_key = ""


def _openai_long():
    """OpenAI's client for Memory's generative calls: `READ_TIMEOUT` to answer, `CONNECT_TIMEOUT` to
    connect, and no retry of the SDK's own (`_generate` retries what is worth it, never a time-out)."""
    global _long, _long_key
    key = getattr(config, "openai_api_key", "")
    if not key:
        raise NoKey("This machine has no OPENAI_API_KEY, so Synapse cannot ask OpenAI anything.")
    if _long is None or key != _long_key:
        import openai

        _long = llmlog.openai_client(key, max_retries=0,
                                     timeout=openai.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT))
        _long_key = key
    return _long


def is_claude(model: str) -> bool:
    return str(model or "").startswith("claude-")


def _anthropic():
    """Anthropic's client, for whichever of Synapse's model jobs the Models page has on a Claude model."""
    global _claude, _claude_key
    key = getattr(config, "anthropic_api_key", "")
    if not key:
        raise NoKey("This machine has no ANTHROPIC_API_KEY, so Synapse cannot ask Claude anything.")
    if _claude is None or key != _claude_key:
        import anthropic

        _claude = llmlog.client(key, max_retries=0,
                                timeout=anthropic.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT))
        _claude_key = key
    return _claude


def _usage_of(usage) -> dict:
    """OpenAI's usage, in the names `costs` reads."""
    if usage is None:
        return {}
    if not isinstance(usage, dict):
        usage = usage.model_dump() if hasattr(usage, "model_dump") else dict(usage)
    details = usage.get("input_tokens_details") or {}
    sent = int(usage.get("input_tokens", usage.get("prompt_tokens", 0)) or 0)
    read = int((details or {}).get("cached_tokens") or 0)
    return {"input_tokens": max(0, sent - read), "output_tokens": int(usage.get("output_tokens") or 0),
            "cache_read_input_tokens": read, "cache_creation_input_tokens": 0}


def price(usage: dict, model: str) -> float:
    got = costs.request_cost(usage, model) if usage else None
    return float(got or 0.0)


def _about(trace, purpose: str, owner: dict | None):
    """What a memory call is for and whose it is, said on its row. The source that fed it (`feeds.py`) is
    read here, on the thread that asks: the call itself is sent from Synapse's own event loop, on another
    thread, which does not see what this one was told."""
    from . import feeds

    owner = owner or {}
    here = llmlog.current()
    return llmlog.about(purpose=f"synapse_{purpose}",
                        subject=f"synapse/{trace.dataset_id}/{trace.id}" if trace else "synapse",
                        user_id=owner.get("user_id") or None, org_id=owner.get("org_id") or None,
                        source=here.get("source") or feeds.of_purpose(purpose) or None,
                        source_key=here.get("source_key") or None, private=here.get("private") or None)


# --- embeddings ------------------------------------------------------------------------

async def _embed(texts: list[str], model: str, about, input_type: str) -> tuple[list[list[float]], dict, str]:
    if is_local(model):
        return await _embed_voyage(texts, model, about, input_type, local=True)
    if is_voyage(model):
        return await _embed_voyage(texts, model, about, input_type)
    client = _openai()
    with about:
        got = await client.embeddings.create(model=model, input=texts, dimensions=EMBED_DIMS)
    vectors = [d.embedding for d in got.data]
    usage = {"input_tokens": int(getattr(got.usage, "prompt_tokens", 0) or 0), "output_tokens": 0}
    return vectors, usage, str(getattr(got, "model", model) or model)


def voyage_url(endpoint: str | None = None) -> str:
    """Voyage's embeddings address, from `VOYAGE_ENDPOINT` however it was
    written: a host (MongoDB's, for an Atlas key), a base ending in `/v1`, or
    the whole address. Nothing said is Voyage's own address. `endpoint` is one
    being checked in Settings before it is kept (`rouh/service_keys.py`)."""
    said = (getattr(config, "voyage_endpoint", "") if endpoint is None else endpoint) or ""
    said = said.strip().strip('"').strip("'").rstrip("/")
    base = said or llmlog.VOYAGE_DEFAULT
    if "://" not in base:
        base = "https://" + base
    if base.endswith("/embeddings"):
        return base
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/embeddings"


def _voyage_client():
    global _voyage
    if _voyage is None:
        import httpx
        _voyage = llmlog.voyage_client(timeout=httpx.Timeout(120.0, connect=15.0))
    return _voyage


_local = None


def _local_client():
    global _local
    if _local is None:
        import httpx

        from . import localembed
        _local = llmlog.local_embed_client(localembed.Transport(), timeout=httpx.Timeout(900.0))
    return _local


async def _embed_voyage(texts: list[str], model: str, about, input_type: str, local: bool = False):
    """One request to Voyage AI's embeddings API (docs.voyageai.com, "Text
    embeddings"; MongoDB's own address for an Atlas key): bearer key, the
    texts as `input`, `input_type` query or document, 1,024 numbers each.
    `local`: the same request answered by voyage-4-nano in this process
    (`localembed.py`), written down the same way, with no key."""
    body = {"input": texts, "model": model, "input_type": input_type, "output_dimension": EMBED_DIMS}
    if local:
        from . import localembed

        with about:
            r = await _local_client().post(localembed.URL, json=body)
        if r.status_code == 503:
            raise localembed.NotReady(str(r.json().get("detail") or "voyage-4-nano is not ready"))
        key = ""
    else:
        key = getattr(config, "voyage_api_key", "") or ""
        if not key:
            raise NoKey("There is no Voyage AI key, so Synapse cannot make voyage-4 vectors: the owner adds "
                        "one in Anatomy, Connections, Keys, never in a chat.")
        with about:
            try:
                r = await _voyage_client().post(voyage_url(), json=body,
                                                headers={"Authorization": "Bearer " + key})
            except Exception as exc:  # noqa: BLE001 - said as Voyage's, never with the key
                raise VoyageError(f"Voyage AI could not be reached ({type(exc).__name__})") from None
    if r.status_code >= 400:
        try:
            said = r.json().get("detail") or r.json().get("error") or r.text
        except ValueError:
            said = r.text
        said = (str(said).replace(key, "[key]") if key else str(said))[:300]
        try:
            after = float(r.headers.get("retry-after") or 0)
        except ValueError:
            after = 0.0
        raise VoyageError(f"Voyage AI answered {r.status_code}: {said}", r.status_code, after)
    got = r.json()
    data = sorted(got.get("data") or [], key=lambda d: d.get("index", 0))
    vectors = [d["embedding"] for d in data]
    if len(vectors) != len(texts) or any(len(v) != EMBED_DIMS for v in vectors):
        raise VoyageError(f"Voyage AI sent {len(vectors)} vectors of {len(vectors[0]) if vectors else 0} numbers "
                          f"for {len(texts)} texts at {EMBED_DIMS}")
    usage = {"input_tokens": int((got.get("usage") or {}).get("total_tokens") or 0), "output_tokens": 0}
    return vectors, usage, str(got.get("model") or model)


#: How long to wait before asking Voyage again after a 429 or a 5xx: a key with
#: no payment method behind it is held to 3 requests and 10,000 tokens a
#: minute (MongoDB's rate limit page), which a busy minute meets. A question
#: waits once, briefly, and then goes on with words alone; stored work waits
#: the minute out.
WAITS = {"query": (2.0,), "document": (5.0, 15.0, 30.0, 60.0)}
#: A request carries at most this many characters, so one request stays
#: inside the free tier's 10,000 tokens a minute (Bulgarian runs near three
#: characters a token).
VOYAGE_CHARS = 24000


def _chunks(texts: list[str], model: str) -> list[list[str]]:
    texts = [t[:24000] or " " for t in texts]
    if not (is_voyage(model) or is_local(model)):
        return [texts[i:i + 64] for i in range(0, len(texts), 64)]
    out, now, size = [], [], 0
    for t in texts:
        if now and (len(now) >= 64 or size + len(t) > VOYAGE_CHARS):
            out.append(now)
            now, size = [], 0
        now.append(t)
        size += len(t)
    if now:
        out.append(now)
    return out


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def embed(texts: list[str], *, model: str, trace=None, purpose: str = "embed", items=(),
          owner: dict | None = None, input_type: str = "document") -> list[list[float]]:
    """Vectors for these texts, written down on the trace.

    `input_type` is `query` for a question and `document` for anything
    stored: Voyage makes the two differently, so that a question lands near
    what answers it. OpenAI's models make no difference between them.
    """
    if input_type not in WAITS:
        raise ValueError("input_type is query or document")
    backend = "local" if is_local(model) else "voyage" if is_voyage(model) else "openai"
    if backend == "local" and input_type == "document":
        # Stored passages wait here, on their own thread, for the model to be put in place the first time;
        # a question never does (`localembed.embed`).
        from . import localembed

        localembed.prepare(wait=True)
    out: list[list[float]] = []
    for chunk in _chunks(texts, model):
        waits = list(WAITS[input_type])
        began = time.time()
        while True:
            try:
                vectors, usage, served = run(_embed(chunk, model, _about(trace, purpose, owner), input_type),
                                             900 if backend == "local" else 130)
                break
            except VoyageError as exc:
                if exc.status in (429, 500, 502, 503, 504) and waits:
                    _sleep(min(exc.retry_after or waits[0], 60.0))
                    waits.pop(0)
                    continue
                _failed(trace, purpose, backend, model, began, items, exc)
                raise
            except Exception as exc:
                _failed(trace, purpose, backend, model, began, items, exc)
                raise
        if trace is not None:
            trace.call(kind="embed", purpose=purpose, backend=backend, model=model, version=served,
                       ms=int((time.time() - began) * 1000), tokens_in=usage["input_tokens"],
                       cost=price(usage, model), items=items)
        out.extend(vectors)
    return out


def _failed(trace, purpose, backend, model, began, items, exc) -> None:
    if trace is not None:
        trace.call(kind="embed", purpose=purpose, backend=backend, model=model,
                   ms=int((time.time() - began) * 1000), items=items, ok=False,
                   error=f"{type(exc).__name__}: {exc}")


# --- generative ------------------------------------------------------------------------

async def _generate_claude(model: str, instructions: str, text: str, schema: dict,
                           effort: str, max_tokens: int, about, cache: bool = False) -> tuple[dict, dict, str]:
    """The same structured answer from Claude: JSON held to the schema by `output_config.format`.
    Thinking is adaptive on the 5 generation, so the output allowance covers it too; Haiku 4.5 takes no
    effort at all, and is not sent one. `cache` marks the instructions for the prompt cache, for a call
    whose instructions are the same many times over (automatic recall's reading)."""
    unheld = (model, _shape(schema)) in _TOO_LARGE
    room = max(int(max_tokens) + THINKING_ROOM, 16000)

    async def ask(unheld: bool):
        output = {} if unheld else {"format": {"type": "json_schema", "schema": schema}}
        if effort and config_takes_effort(model):
            output["effort"] = effort
        said = _with_schema(instructions, schema) if unheld else instructions
        system = [{"type": "text", "text": said, "cache_control": {"type": "ephemeral"}}] if cache else said
        # Streamed, because Anthropic takes an answer with this much room only so; it is read whole at its end.
        async with _anthropic().messages.stream(
                model=model, max_tokens=min(room, CLAUDE_ROOM_MOST), system=system,
                messages=[{"role": "user", "content": text}], **({"output_config": output} if output else {})) as stream:
            return await stream.get_final_message()

    with about:
        try:
            got = await ask(unheld)
        except Exception as exc:
            if unheld or not _schema_refused(exc):
                raise
            # Anthropic compiles a schema into a grammar, and refuses one as large as the X-ray's ("The compiled
            # grammar is too large"), at no cost. The schema is said in the instructions instead, and the answer
            # held to it here, from now on for this model and this schema.
            log.info("%s takes no schema of this size (%s), so it is asked for in words", model, str(exc)[:200])
            _TOO_LARGE.add((model, _shape(schema)))
            unheld = True
            got = await ask(True)
    u = got.usage
    usage = {"input_tokens": int(u.input_tokens or 0), "output_tokens": int(u.output_tokens or 0),
             "cache_read_input_tokens": int(getattr(u, "cache_read_input_tokens", 0) or 0),
             "cache_creation_input_tokens": int(getattr(u, "cache_creation_input_tokens", 0) or 0)}
    served = str(got.model or model)
    words = "".join(b.text for b in got.content if b.type == "text")
    return answered(words, schema, model=model, stopped=str(got.stop_reason or ""), usage=usage, served=served,
                    hold=unheld), usage, served


#: The models that refused a schema for its size, with the schema: asked for it in words from then on.
_TOO_LARGE: set = set()
#: The most a Claude call may write, its thinking included. It was 20,000 until 29 December 2026, which left the
#: second try of a reading that had thought its room away hardly more room than the first.
CLAUDE_ROOM_MOST = 64000
#: What a call may write beside its answer, for the thinking of a model that thinks: a ceiling, never a target.
#: Without it a reading's thinking used up the answer's own room (`Unanswered`). No provider lets the two be
#: limited apart, so this is kept well above what a reading was seen to think.
THINKING_ROOM = 20000


def _shape(schema: dict) -> int:
    return hash(json.dumps(schema, sort_keys=True))


def _schema_refused(exc: BaseException) -> bool:
    """Whether Anthropic refused the request for its schema: too large to compile, or a shape it does not take."""
    said = str(exc).lower()
    return getattr(exc, "status_code", None) == 400 and ("grammar" in said or "schema" in said)


def _with_schema(instructions: str, schema: dict) -> str:
    return (instructions + "\n\nAnswer with one JSON object and nothing else, no code fence, held to this "
            "JSON schema:\n" + json.dumps(schema, ensure_ascii=False))


async def _generate_compat(model: str, instructions: str, text: str, schema: dict, name: str,
                           effort: str, max_tokens: int, about) -> tuple[dict, dict, str]:
    """The same structured answer from Google's Gemini or xAI's Grok (24 October 2026), through
    their Chat Completions APIs, with the JSON held to the schema by `response_format`, asked
    through the LLM service's recording client with the organisation's key."""
    from .. import llm
    from ..config import config as _cfg, provider_of

    provider = provider_of(model)
    body = dict(model=model, messages=[{"role": "system", "content": instructions},
                                       {"role": "user", "content": text}],
                response_format={"type": "json_schema",
                                 "json_schema": {"name": name, "schema": schema, "strict": True}},
                max_completion_tokens=max(int(max_tokens), 4000) + THINKING_ROOM)
    level = llm.compat_effort(provider, model, effort)
    if level:
        body["reasoning_effort"] = level
    with about:
        got = await llm._client(provider, _cfg).chat.completions.create(**body)
    words = (got.choices[0].message.content or "") if got.choices else ""
    stopped = str(getattr(got.choices[0], "finish_reason", "") or "") if got.choices else ""
    u = getattr(got, "usage", None)
    details = getattr(u, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    usage = {"input_tokens": max(0, int(getattr(u, "prompt_tokens", 0) or 0) - cached),
             "output_tokens": int(getattr(u, "completion_tokens", 0) or 0),
             "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0}
    served = str(getattr(got, "model", model) or model)
    return answered(words, schema, model=model, stopped=stopped, usage=usage, served=served), usage, served


def _worth_again(exc: BaseException) -> float | None:
    """How long to wait before trying a failed generative call once more, or None when it is not
    worth it. A time-out never is (the provider most likely did the work, and charged for it); a
    refused request, a missing key or a malformed answer is not either. A connection that could not
    be made or was dropped, a rate limit and the provider's own failure (5xx) are."""
    names = {k.__name__ for k in type(exc).__mro__}
    # Either HTTP library's (`httpx` for Anthropic's SDK, `httpx2` for OpenAI's), by name.
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or names & {"APITimeoutError", "TimeoutException"}:
        return None
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        if status in (408, 409, 429) or status >= 500:
            after = 0.0
            response = getattr(exc, "response", None)
            try:
                after = float((response.headers.get("retry-after") if response is not None else 0) or 0)
            except (TypeError, ValueError):
                after = 0.0
            return min(RETRY_PAUSE_MOST, max(2.0, after))
        return None
    if names & {"APIConnectionError", "TransportError"}:
        return 2.0
    return None


async def _generate(model: str, instructions: str, text: str, schema: dict, name: str,
                    effort: str, max_tokens: int, about, cache_key: str = "") -> tuple[dict, dict, str]:
    """One generative call, tried once more when a failure that is worth it came quickly
    (`_worth_again`, `RETRY_WITHIN`). `about` is what `llmlog.about` said for the first try."""
    began = time.monotonic()
    said = {}
    try:
        with about as said:
            return await _generate_once(model, instructions, text, schema, name, effort, max_tokens,
                                        contextlib.nullcontext(), cache_key)
    except Exception as exc:
        pause = _worth_again(exc)
        if pause is None or time.monotonic() - began > RETRY_WITHIN:
            raise
        log.info("Synapse's %s call on %s failed after %.1f s (%s: %s); trying once more in %.0f s",
                 name, model, time.monotonic() - began, type(exc).__name__, str(exc)[:200], pause)
    await asyncio.sleep(pause)
    again = {k: v for k, v in (said or {}).items() if k in llmlog.FIELDS}
    again["attempt"] = int(again.get("attempt") or 1) + 1
    with llmlog.about(**again):
        return await _generate_once(model, instructions, text, schema, name, effort, max_tokens,
                                    contextlib.nullcontext(), cache_key)


def openai_body(model: str, instructions: str, text: str, schema: dict, name: str, effort: str,
                max_tokens: int, cache_key: str = "") -> dict:
    """The body of one structured answer asked of OpenAI's Responses API: the same whether it is sent at once
    (`_generate_once`) or in a batch at half the price (`openai_batch.py`)."""
    body = dict(model=model, instructions=instructions, input=text,
                text={"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
                max_output_tokens=max_tokens)
    if effort and effort != "none" and not model.startswith("gpt-4"):
        body["max_output_tokens"] += THINKING_ROOM
    if effort and not model.startswith("gpt-4"):
        body["reasoning"] = {"effort": effort}
        if effort != "none":
            body["reasoning"]["summary"] = "auto"
    if cache_key:
        # Requests with the same long start sent to the same cache, so it is read rather than paid again.
        body["prompt_cache_key"] = cache_key
    return body


async def _generate_once(model: str, instructions: str, text: str, schema: dict, name: str,
                         effort: str, max_tokens: int, about, cache_key: str = "") -> tuple[dict, dict, str]:
    if is_claude(model):
        return await _generate_claude(model, instructions, text, schema, effort, max_tokens, about,
                                      cache=bool(cache_key))
    if str(model or "").startswith(("gemini-", "grok-")):
        return await _generate_compat(model, instructions, text, schema, name, effort, max_tokens, about)
    client = _openai_long()
    body = openai_body(model, instructions, text, schema, name, effort, max_tokens, cache_key)
    with about:
        got = await client.responses.create(**body)
    usage, served = _usage_of(getattr(got, "usage", None)), str(getattr(got, "model", model) or model)
    return answered(getattr(got, "output_text", "") or "", schema, model=model, stopped=openai_stopped(got),
                    usage=usage, served=served), usage, served


def openai_stopped(got) -> str:
    """Why OpenAI ended an answer that is not whole (`incomplete_details.reason`), or "refusal" for one its
    model declined; "" for a whole one. Takes the SDK's object or a batch line's body."""
    def of(x, key):
        return x.get(key) if isinstance(x, dict) else getattr(x, key, None)

    if of(got, "status") == "incomplete":
        return str(of(of(got, "incomplete_details") or {}, "reason") or "max_output_tokens")
    for item in of(got, "output") or []:
        for part in of(item, "content") or []:
            if of(part, "type") == "refusal":
                return "refusal"
    return ""


#: The backend a call asked of Claude Code on the subscription is written down under on the trace.
PLAN_BACKEND = "claude_code"
#: And one asked of Codex on the owner's ChatGPT plan.
CODEX_BACKEND = "codex"
#: How many readings are on each plan at once: each is a process of its own in the worker, beside the owner's jobs.
#: One count a plan: a reading of 15 to 40 seconds on Codex kept the memory test's 5 second questions to Claude
#: Code waiting for it (28 December 2026).
_PLAN_AT_ONCE = {CODEX_BACKEND: threading.BoundedSemaphore(2), PLAN_BACKEND: threading.BoundedSemaphore(2)}


def roads(use: str, owner: dict | None, model: str) -> list[str]:
    """The plans this use's call may go on here, first asked first: "claude_code" (the owner's Claude plan) for a
    Claude model, then, for one of memory's readings, "codex" (their ChatGPT plan); "codex" alone where it is asked
    instead. Empty: the per-use API. Never raises: empty, when it cannot be told."""
    owner = owner or {}
    org, user = str(owner.get("org_id") or "") or None, str(owner.get("user_id") or "")
    try:
        from .. import codex_plan, modeldefaults

        reads = bool(getattr(modeldefaults.BY_ID.get(use), "plan_reads", False))
        out = [CODEX_BACKEND] if reads and codex_plan.instead(use, org, model, user) else []
        # A judge or a held-out test names its own use and is the creator's (`claude_code_on_own`), as before.
        if modeldefaults.on_claude_code(use, org, model, user if reads else ""):
            out.append(PLAN_BACKEND)
            if reads and CODEX_BACKEND not in out and codex_plan.reads_after(use, org, user):
                out.append(CODEX_BACKEND)
        return out
    except Exception:  # noqa: BLE001 - the per-use API, as before
        log.exception("whether %s runs on a plan could not be told", use)
        return []


def can_ask(use: str, owner: dict | None = None) -> bool:
    """Whether anything at all can answer this use here: a plan, or a key."""
    from .. import modeldefaults

    model = modeldefaults.use_model(use, str((owner or {}).get("org_id") or "") or None)
    return bool(model and model != modeldefaults.OFF) or bool(roads(use, owner, model))


def _reader(use: str, owner: dict | None, model: str) -> tuple[str, list[str]]:
    """The model and the plans one of memory's readings is asked on now (`Use.plan_reads`): what the worker says of
    the plans is asked first, so the first reading after a restart knows it."""
    from .. import llm, modeldefaults

    run(llm.plan_known(use), 60)
    org = str((owner or {}).get("org_id") or "") or None
    model = modeldefaults.use_model(use, org)
    if model == modeldefaults.OFF:
        raise RuntimeError(f"{modeldefaults.BY_ID[use].name} is off")
    out = roads(use, owner, model)
    if not out:
        # Not on a plan: no plan here, or somebody else's memory, which never goes on the owner's.
        model = modeldefaults.per_use_model(use, org)
        if model and _key_down.get((org or "", modeldefaults.company(model)), 0) > time.monotonic():
            model = modeldefaults.next_on_key(use, org, model) or model
    return model, out


#: The companies whose key could not answer memory a moment ago, by organisation, and until when the next company on
#: the use's list is asked first. In memory only: a restart asks the first one again.
_key_down: dict = {}
#: How long that is, in seconds.
KEY_REST = 300.0


def key_failed(exc: BaseException) -> bool:
    """Whether a company's key could not answer at all: refused, out of credit, over its rate, the company down, slow
    or out of reach. Never a request or an answer that was wrong in itself: another model would fail on it too."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status in (401, 402, 403, 408, 429) or status >= 500 or (
            status == 400 and any(w in str(exc).lower() for w in ("credit balance", "billing", "usage limit")))
    names = {k.__name__ for k in type(exc).__mro__}
    return isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or bool(
        names & {"APIConnectionError", "TransportError", "TimeoutException"})


def next_key(use: str, owner: dict | None, model: str, exc: BaseException) -> str:
    """The model that reads for memory instead when this one's key failed, or "": the next company with a key on the
    use's own list, on its key and never on a plan (Petar, 28 December 2026, task 182, step 182-45). The failed one
    is left alone for `KEY_REST`, so a pile of readings does not wait on it one by one."""
    from .. import modeldefaults

    if not key_failed(exc):
        return ""
    org = str((owner or {}).get("org_id") or "") or None
    other = modeldefaults.next_on_key(use, org, model)
    if other:
        _key_down[(org or "", modeldefaults.company(model))] = time.monotonic() + KEY_REST
        log.warning("memory's %s could not be read on %s's key (%s: %s), so %s reads it", use, model,
                    type(exc).__name__, str(exc)[:200], other)
    return other


def _key_room(owner: dict | None) -> None:
    """Raises `PlanBusy` once memory has read for the day's limit on a key its owner chose (`reads_road.waits`)."""
    from . import reads_road

    why = reads_road.waits(str((owner or {}).get("org_id") or "") or None)
    if why:
        raise PlanBusy(why)


def _on_a_plan(ways: list[str], model: str, instructions: str, text: str, schema: dict, effort: str, use: str,
               said: dict, timeout: float, level=None) -> tuple[dict, dict, str]:
    """One reading on the first of the owner's plans with room for it (`plan_state.room`) that answers. Raises
    `PlanBusy` when none can now, so the work waits: never the per-use API. `level(model)` is how deeply a model
    thinks over it, for the plan whose model is not `model`: Codex reads on OpenAI's (`codex_plan.model_for`)."""
    from .. import codex_plan, plan_state

    why: Exception | None = None
    for way in ways:
        provider = plan_state.CODEX if way == CODEX_BACKEND else plan_state.CLAUDE
        try:
            run(plan_state.look(provider), 60)
            full = plan_state.room(provider)
            if full:
                raise PlanBusy(full)
            _plan_room(use, way)
            if is_reread():
                from . import reread

                reread.spent(way)
            asked, deep = model, effort
            if way == CODEX_BACKEND and (not model or is_claude(model)):
                asked = codex_plan.model_for(model, said.get("org_id") or None, use) or model
                deep = effort if level is None else level(asked) or codex_plan.reads_level(use)
            with _PLAN_AT_ONCE[way]:
                return run(_generate_plan(asked, instructions, text, schema, deep, use, said, timeout, way),
                           timeout + 30)
        except Exception as exc:  # noqa: BLE001 - the next plan is asked; a real failure is said over a busy plan
            why = exc if why is None or isinstance(why, PlanBusy) else why
            # An error's own words can quote what was asked.
            log.info("memory's %s could not be read on %s: %s", use, way, type(exc).__name__ if said.get("private") else exc)
    raise why or PlanBusy("no plan can be asked here now")


def on_plan(use: str, org_id, model: str) -> bool:
    """Whether this use's call is asked of Claude Code on the subscription here (`modeldefaults.on_claude_code`).
    Never raises: no, when it cannot be told."""
    try:
        from .. import modeldefaults

        return modeldefaults.on_claude_code(use, str(org_id or "") or None, model)
    except Exception:  # noqa: BLE001 - the per-use API, as before
        log.exception("whether %s runs on Claude Code could not be told", use)
        return False


def _json_in(words: str) -> dict:
    """The one JSON object in an answer, fenced or not; {} when there is none."""
    words = (words or "").strip()
    if words.startswith("```"):
        words = words.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        got = json.loads(words)
    except ValueError:
        start, end = words.find("{"), words.rfind("}")
        try:
            got = json.loads(words[start:end + 1]) if start >= 0 < end else {}
        except ValueError:
            got = {}
    return got if isinstance(got, dict) else {}


_EMPTY = {"string": str, "array": list, "object": dict, "boolean": bool, "integer": int, "number": float}


def held_to(schema: dict, value):
    """An answer in its schema's shape, as the per-use API would have held it to: what is missing is empty, what is
    not in the schema goes, and an entry of a list that cannot be read (a word outside its choices) is left out.
    Raises ValueError for one that cannot be read at all."""
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError("not an object")
        needs = set(schema.get("required") or [])
        return {k: held_to(sub, value[k]) if value.get(k) is not None else _EMPTY.get(sub.get("type"), str)()
                for k, sub in (schema.get("properties") or {}).items() if value.get(k) is not None or k in needs}
    if kind == "array":
        out = []
        for one in value if isinstance(value, list) else [value]:
            try:
                out.append(held_to(schema.get("items") or {}, one))
            except (TypeError, ValueError):
                continue
        return out
    if schema.get("enum") and value not in schema["enum"]:
        raise ValueError(f"{value!r} is not one of its choices")
    if kind == "string":
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if kind == "boolean":
        return value if isinstance(value, bool) else str(value).strip().lower() == "true"
    if kind in ("integer", "number"):
        return (int if kind == "integer" else float)(value)
    return value


def _said(trace, purpose: str, owner: dict | None) -> dict:
    """What `_about` says of a memory call, as a dict, read on the thread that asks."""
    from . import feeds

    owner = owner or {}
    here = llmlog.current()
    return {"purpose": f"synapse_{purpose}", "subject": f"synapse/{trace.dataset_id}/{trace.id}" if trace else "synapse",
            "user_id": str(owner.get("user_id") or ""), "org_id": str(owner.get("org_id") or ""),
            "source": here.get("source") or feeds.of_purpose(purpose) or "", "source_key": here.get("source_key") or "",
            # What must leave no word in the log (`sleepdreams.py`), for the plans as for the keys.
            "private": bool(here.get("private"))}


class PlanBusy(RuntimeError):
    """Claude Code on the plan cannot answer now (its limit, no sign-in, the one program away): work that asked
    waits and is tried again later, never failed and never sent to the per-use API (task 85, item 4)."""


async def _generate_plan(model: str, instructions: str, text: str, schema: dict, effort: str, use: str,
                         said: dict, timeout: float, way: str = PLAN_BACKEND) -> tuple[dict, dict, str]:
    """The same structured answer, asked of Claude Code on the subscription (`llm.ask_claude_code`): Claude
    Code's print mode has no schema of its own, so the schema goes in the instructions and the one JSON object
    is read from the answer. Raises when Claude Code cannot answer (its plan's limit, no sign-in), and is never
    tried on the per-use API instead."""
    from .. import codex_plan, llm

    system = _with_schema(instructions, schema)
    try:
        if way == CODEX_BACKEND:
            got = await codex_plan.ask(model, system=system, messages=text, timeout=timeout, use=use,
                                       subject=said.get("subject") or "", said=said, effort=effort or "",
                                       why="memory's reading asks it")
        else:
            got = await llm.ask_claude_code(model, effort or "", system=system, messages=text, timeout=timeout,
                                            use=use, subject=said.get("subject") or "", said=said,
                                            codex=False)
    except llm.Cannot as exc:
        raise PlanBusy(str(exc)) from exc
    u = got.usage or {}
    usage = {"input_tokens": int(u.get("input_tokens") or 0), "output_tokens": int(u.get("output_tokens") or 0),
             "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
             "plan": u.get("plan") or way, "list_usd": float(u.get("list_usd") or 0)}
    served = str(got.model or model)
    stopped = "refusal" if llm.refused(got) else str(u.get("stop_reason") or "")
    return answered(got.text, schema, model=model, stopped=stopped, usage=usage, served=served, hold=True), \
        usage, served


#: Memory's questions to each of the owner's plans in a day, at most: past it, memory's work waits for the next day,
#: so it never crowds out the owner's own use of the plan (task 85, item 4), however little the plan says of its
#: limits. Fewer on the Claude plan, where chats and jobs run too; past it the readings go on to the ChatGPT plan. The
#: judge and the held-out test are not counted against it.
PLAN_CALLS_PER_DAY = {CODEX_BACKEND: 1500, PLAN_BACKEND: 300}
_plan_count: dict = {}


def _plan_room(use: str, way: str) -> None:
    """Raise `PlanBusy` when memory has asked this plan its ceiling of times in the last 24 hours."""
    ceiling = PLAN_CALLS_PER_DAY[way]
    if use in ("synapse_judge", "synapse_heldout") or ceiling <= 0:
        return
    now = time.time()
    count = _plan_count.setdefault(way, {"at": 0.0, "n": 0})
    if now - count["at"] > 300:
        from . import db as _db

        count["n"] = int(_db.value(
            "SELECT count(*) FROM llm_requests WHERE endpoint = %s AND purpose LIKE 'synapse%%' "
            "AND purpose NOT IN ('synapse_judge', 'synapse_heldout') AND started_at > %s", (way, now - 86400)) or 0)
        count["at"] = now
    if count["n"] >= ceiling:
        name = "ChatGPT" if way == CODEX_BACKEND else "Claude"
        raise PlanBusy(f"memory has asked the {name} plan {count['n']} times in a day, its ceiling of "
                       f"{ceiling}; its work waits so the owner's own use of the plan is not crowded out")
    count["n"] += 1


def backend_of(model: str) -> str:
    from ..config import provider_of

    return provider_of(model)


def generate(*, model: str, instructions: str, text: str, schema: dict, name: str,
             purpose: str, trace=None, items=(), effort: str | None = None, max_tokens: int = 4000,
             owner: dict | None = None, timeout: float | None = None, cache_key: str = "", use: str = "") -> dict:
    """One structured answer from a generative model, written down on the trace.

    `model` is the one the Models page has for the job asking (`numbers.MODEL_USES`): nothing here
    picks or swaps one. It thinks at the level that comes with it (`modelstandard.effort`) unless
    `effort` says otherwise.

    `use` is the Models page's use asking (`synapse_judge`), for one that may be asked of Claude Code
    on the subscription here rather than of the per-use API (`modeldefaults.on_claude_code`; Petar,
    20 December 2026, task 182): it then goes there, costs $0, and is never sent to the API instead
    when the plan cannot answer (`_generate_plan`)."""
    from .. import modeldefaults, modelstandard

    if not use:
        # The Models page's use for this purpose, so a use marked to run on the owner's plan does wherever it is
        # asked from (task 85, item 4).
        use = modeldefaults.use_of(f"synapse_{purpose}")
    began = time.time()

    def level(m: str) -> str:
        """How deeply a model thinks over this one, where the caller named no level."""
        if reads and not purpose.startswith("layer"):
            # Reading what an item says takes little thinking, on a plan and on a key alike; a summary of many
            # items (a layer) is written at its model's own level, which it lost on the plans on 28 December 2026
            # and was marked lower for (task 182, steps 182-43 and 182-44).
            return modeldefaults.reads_effort(m)
        own = modelstandard.effort(m)
        return "" if own == "none" and is_claude(m) else own

    reads = bool(use) and modeldefaults.BY_ID[use].plan_reads
    ways: list[str] = []
    if reads:
        given = model
        model, ways = _reader(use, owner, model)
        if not ways and not model:
            raise NoKey("no plan is signed in and there is no key here for memory to read with")
        if ways or model != given:
            effort = None
        if is_reread():
            from . import reread

            if ways:
                ways = reread.ways_now(ways)
                if not ways:
                    raise PlanBusy("your plans have no more room today for reading old items again")
            elif free_only():
                raise PlanBusy("reading old items again on a paid key waits for its owner to start it")
        if not ways and limited():
            _key_room(owner)
    elif use:
        ways = roads(use, owner, model)
    said_level, effort = effort, level(model) if effort is None else effort
    from . import openai_batch

    # A batch is a file its company holds and a row here with the words in it: nothing private goes in one.
    lane = openai_batch.lane_for(purpose, model) if not ways and not llmlog.current().get("private") else None
    if lane is not None:
        # Work nobody waits for, gathered into a batch at half the price (`openai_batch.Lane`, task 182);
        # what the batch does not answer is asked at once below.
        got = openai_batch.generate_in(lane, model=model, instructions=instructions, text=text, schema=schema,
                                       name=name, purpose=purpose, trace=trace, items=items, effort=effort or "",
                                       max_tokens=max_tokens, owner=owner, cache_key=cache_key)
        if got is not None:
            return got
    # Asked again when the answer cannot be used: once, and never for somebody who waits on a clock of their own.
    tries = 2 if timeout is None else 1
    timed, swapped = timeout is None, False
    timeout = GENERATE_LIMIT if timeout is None else timeout
    plan = bool(ways)
    while True:
        tries -= 1
        began = time.time()
        try:
            if plan:
                parsed, usage, served = _on_a_plan(ways, model, instructions, text, schema, effort or "", use,
                                                   _said(trace, purpose, owner), timeout,
                                                   level if said_level is None else None)
            else:
                parsed, usage, served = run(_generate(model, instructions, text, schema, name, effort, max_tokens,
                                                      _about(trace, purpose, owner), cache_key), timeout)
            break
        except Exception as exc:
            unanswered = isinstance(exc, Unanswered)
            if trace is not None:
                spent = exc.usage if unanswered else {}
                trace.call(kind="generate", purpose=purpose, backend=ways[0] if plan else backend_of(model),
                           model=model or "", ms=int((time.time() - began) * 1000), items=items, ok=False,
                           tokens_in=spent.get("input_tokens", 0) + spent.get("cache_read_input_tokens", 0),
                           tokens_out=spent.get("output_tokens", 0), cost=0.0 if plan else price(spent, model),
                           error=f"{type(exc).__name__}: {exc}")
            # A caller with a clock of its own has no time for a second company.
            other = next_key(use, owner, model, exc) if reads and not plan and not swapped and timed else ""
            if other:
                model, effort, tries, swapped = other, level(other), 2, True
                continue
            if not unanswered or exc.why == "refused" or not tries:
                raise
            if exc.why == "cut":
                # It thought its room away: twice the room, and little thinking.
                max_tokens, effort = max_tokens * 2 + THINKING_ROOM, modeldefaults.reads_effort(model)
            log.info("Synapse's %s on %s is asked once more: %s", name, model,
                     exc.why if llmlog.current().get("private") else exc)
    ms, cost = int((time.time() - began) * 1000), 0.0 if plan else price(usage, model)
    if trace is not None:
        trace.call(kind="generate", purpose=purpose,
                   backend=(usage.get("plan") or PLAN_BACKEND) if plan else backend_of(model), model=model or served,
                   version=served,
                   ms=ms, tokens_in=usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
                   tokens_out=usage.get("output_tokens", 0), cost=cost, items=items)
    parsed.update({"_model": served, "_ms": ms, "_cost": cost, "_usage": usage})
    return parsed


# --- decisions (D66) ---------------------------------------------------------------------

def Choice(qid: str, prompt: str, options: list[str]) -> dict:
    return {"id": qid, "type": "choice", "prompt": prompt, "options": list(options)[:255]}


def Score(qid: str, prompt: str, levels: list[str]) -> dict:
    return {"id": qid, "type": "score", "prompt": prompt, "levels": list(levels)[:10]}


def Noul(qid: str, prompt: str) -> dict:
    return {"id": qid, "type": "noul", "prompt": prompt}


RANK = {"normal": 0, "unlabelled": 1, "private": 1, "special": 2}

DECIDE_INSTRUCTIONS = (
    "You are a decision model. You are given a STATE and numbered questions. Answer every "
    "question with exactly one of its allowed labels and nothing else. Judge only from the "
    "STATE. For a yes or no question answer Y or N.")


def _labels(q: dict) -> list[str]:
    if q["type"] == "noul":
        return ["Y", "N"]
    count = len(q["options"] if q["type"] == "choice" else q["levels"])
    return [str(i + 1) for i in range(count)]


def _question_text(key: str, q: dict) -> str:
    if q["type"] == "noul":
        return f"{key} (Y or N): {q['prompt']}"
    names = q["options"] if q["type"] == "choice" else q["levels"]
    head = "pick one number" if q["type"] == "choice" else "pick one level, 1 is the lowest"
    return f"{key} ({head}): {q['prompt']}\n" + "\n".join(
        f"   {i + 1} = {name}" for i, name in enumerate(names))


def _read_probabilities(text: str, logprobs: list, keys: list[str], labels: dict) -> dict:
    """Each question's labels with their probabilities, from the answer's tokens."""
    spans, at = [], 0
    for tok in logprobs or []:
        token = tok.get("token", "") if isinstance(tok, dict) else getattr(tok, "token", "")
        spans.append((at, at + len(token), tok))
        at += len(token)
    out = {}
    for key in keys:
        marker = f'"{key}":"'
        pos = text.find(marker)
        if pos < 0:
            marker = f'"{key}": "'
            pos = text.find(marker)
        if pos < 0:
            continue
        start = pos + len(marker)
        found = None
        for begin, end, tok in spans:
            if begin <= start < end or (begin == start and end > begin):
                found = (begin, tok)
                break
        allowed = labels[key]
        probs = {label: 0.0 for label in allowed}
        if found is not None:
            begin, tok = found
            tops = tok.get("top_logprobs") if isinstance(tok, dict) else getattr(tok, "top_logprobs", None)
            tops = tops or [tok]
            for alt in tops:
                alt_token = alt.get("token", "") if isinstance(alt, dict) else getattr(alt, "token", "")
                alt_lp = alt.get("logprob", -100) if isinstance(alt, dict) else getattr(alt, "logprob", -100)
                piece = alt_token[start - begin:] if len(alt_token) > start - begin else ""
                label = piece.strip().strip('",}').strip()
                if label in probs:
                    probs[label] += math.exp(float(alt_lp))
        total = sum(probs.values())
        if total <= 0:
            # No alternatives were readable: the label written is taken as certain.
            chosen = text[start:start + 4].split('"')[0]
            if chosen in probs:
                probs[chosen] = 1.0
                total = 1.0
        if total > 0:
            probs = {k: v / total for k, v in probs.items()}
        out[key] = probs
    return out


def _shape_answer(q: dict, probs: dict, backend: str, version: str, ms: int, extra: dict) -> dict:
    labels = _labels(q)
    if q["type"] == "noul":
        p_yes = float(probs.get("Y", 0.0))
        return {"p_yes": p_yes, "probabilities": {"yes": p_yes, "no": 1 - p_yes},
                "confidence": max(p_yes, 1 - p_yes), "backend": backend, "version": version,
                "ms": ms, **extra}
    names = q["options"] if q["type"] == "choice" else q["levels"]
    named = {names[i]: float(probs.get(label, 0.0)) for i, label in enumerate(labels)}
    best = max(named, key=named.get) if named else ""
    answer = {"probabilities": named, "confidence": named.get(best, 0.0), "backend": backend,
              "version": version, "ms": ms, **extra}
    if q["type"] == "choice":
        answer["pick"] = best
    else:
        count = max(1, len(names) - 1)
        answer["score"] = sum(i * named[n] for i, n in enumerate(names)) / count
        answer["level"] = best
    return answer


async def _generative_decide(model: str, state: str, questions: list[dict], about) -> tuple[dict, dict, str]:
    keys = [f"q{i + 1}" for i in range(len(questions))]
    labels = {k: _labels(q) for k, q in zip(keys, questions)}
    schema = {"type": "object", "additionalProperties": False, "required": keys,
              "properties": {k: {"type": "string", "enum": labels[k]} for k in keys}}
    text = ("STATE:\n" + state + "\n\nQUESTIONS:\n" +
            "\n".join(_question_text(k, q) for k, q in zip(keys, questions)))
    client = _openai()
    body = dict(model=model, instructions=DECIDE_INSTRUCTIONS, input=text, temperature=0,
                text={"format": {"type": "json_schema", "name": "decisions", "schema": schema,
                                 "strict": True}},
                include=["message.output_text.logprobs"], top_logprobs=20,
                max_output_tokens=40 + 12 * len(keys))
    with about:
        got = await client.responses.create(**body)
    raw = got.model_dump() if hasattr(got, "model_dump") else dict(got)
    words, logprobs = "", []
    for item in raw.get("output") or []:
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    words += part.get("text") or ""
                    logprobs.extend(part.get("logprobs") or [])
    probs = _read_probabilities(words, logprobs, keys, labels)
    return probs, _usage_of(raw.get("usage")), str(raw.get("model") or model)


def _hosted_questions(questions: list[dict]) -> list[dict]:
    """The spec's questions (D66) as the Decisions API asks them (`llm.choice`, `llm.score`,
    `llm.predicate`): a Noul is a predicate, each named by its own id, which its answer
    comes back with."""
    from .. import llm

    out = []
    for q in questions:
        if q["type"] == "noul":
            out.append(llm.predicate(q["id"], q["prompt"]))
        elif q["type"] == "choice":
            out.append(llm.choice(q["id"], q["prompt"], q["options"]))
        else:
            out.append(llm.score(q["id"], q["prompt"], q["levels"]))
    return out


def _hosted_probabilities(got, questions: list[dict]) -> dict:
    """Each question's probabilities by the labels `_shape_answer` reads ("Y" and "N", or a
    choice's and a level's place from 1), from what the Decisions API said. A question it
    refused is left out, so its point takes its fallback (D69)."""
    probs = {}
    for i, q in enumerate(questions):
        a = got.answer(q["id"])
        if a is None or a.refused:
            continue
        if q["type"] == "noul":
            p = float(a.probability or 0.0)
            probs[f"q{i + 1}"] = {"Y": p, "N": 1 - p}
        else:
            names = q["options"] if q["type"] == "choice" else q["levels"]
            probs[f"q{i + 1}"] = {str(j + 1): float(a.probabilities.get(n, 0.0)) for j, n in enumerate(names)}
    return probs


async def _hosted_decide(model: str, state: str, questions: list[dict], purpose: str,
                         about) -> tuple[dict, dict, str]:
    """OpenAI's Decisions API, with the model the Models page has for it
    (`synapse_decisions_api`), through the one Decisions client (`llm.decide_model`): the
    state is its input, and each question is asked as its own kind. Until 23 October 2026
    this was its own request, written before OpenAI published the API, which sent the
    spec's `purpose`, `state` and `questions` as they were and read answers keyed by id."""
    from .. import llm

    with about:
        got = await llm.decide_model(model, input=state, questions=_hosted_questions(questions))
    return _hosted_probabilities(got, questions), got.usage, got.model


def decisions_status(org_id: str) -> dict:
    got = db.row("SELECT status, said, checked_at FROM synapse.backend_status "
                 "WHERE org_id = %s AND name = 'openai_decisions'", (org_id,))
    return got or {"status": "unknown", "said": "Not asked yet.", "checked_at": None}


def _set_status(org_id: str, status: str, said: str) -> None:
    db.run("INSERT INTO synapse.backend_status (org_id, name, status, said, checked_at) "
           "VALUES (%s, 'openai_decisions', %s, %s, now()) ON CONFLICT (org_id, name) DO UPDATE "
           "SET status = excluded.status, said = excluded.said, checked_at = now()",
           (org_id, status, said[:500]))


def probe_decisions(org_id: str, owner: dict | None = None) -> dict:
    """Ask the Decisions API one tiny question, to learn whether this key may use it, with the
    decision backend's model from the Models page."""
    from .. import modeldefaults

    if not have_key():
        _set_status(org_id, "no_key", "This machine has no OpenAI key.")
        return decisions_status(org_id)
    q = [Noul("q1", "Is this a greeting?")]
    try:
        model = modeldefaults.use_model("synapse_decisions_api", org_id or None)
        run(_hosted_decide(model, "Hello ‹owner›.", q, "probe", _about(None, "decisions_probe", owner)), 30)
        _set_status(org_id, "open", "The Decisions API answered.")
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        said = getattr(exc, "message", "") or str(exc)
        _set_status(org_id, "refused" if status in (401, 403, 404) else "error",
                    f"{status or type(exc).__name__}: {said}"[:500])
    return decisions_status(org_id)


def _hosted_open(org_id: str, owner: dict | None) -> tuple[bool, str]:
    st = decisions_status(org_id)
    checked = st.get("checked_at")
    stale = True
    if checked is not None:
        try:
            stale = (time.time() - checked.timestamp()) > PROBE_EVERY
        except Exception:  # noqa: BLE001
            stale = True
    if st.get("status") in ("unknown", None) or stale:
        st = probe_decisions(org_id, owner)
    return st.get("status") == "open", st.get("said") or ""


def _spent_today(org_id: str, backend: str) -> float:
    return float(db.value("SELECT usd FROM synapse.spend WHERE org_id = %s AND day = current_date "
                          "AND backend = %s", (org_id, backend)) or 0.0)


def _spend(org_id: str, backend: str, usd: float) -> None:
    db.run("INSERT INTO synapse.spend (org_id, day, backend, usd) VALUES (%s, current_date, %s, %s) "
           "ON CONFLICT (org_id, day, backend) DO UPDATE SET usd = synapse.spend.usd + excluded.usd",
           (org_id, backend, round(usd, 6)))


def backend_for(purpose: str, settings) -> str:
    if free_only():
        return "off"
    if not settings.get("decision_models", False):
        return "off"
    return str(settings.get("dm_" + purpose, "generative"))


def decide(purpose: str, state: str, questions: list[dict], *, ceiling: str, settings, trace=None,
           items=(), live: bool = False, owner: dict | None = None) -> dict:
    """Ask a decision model: `{"answers": {id: answer}, "backend", "asked", "why", ...}`.

    `ceiling` is the most sensitive item in the state (D67). An answer that
    cannot be had (the point is off, the call failed or timed out) comes back
    with `answers` empty and `fallback` saying why, and the caller takes its
    fallback (D69).
    """
    owner = owner or {}
    org_id = owner.get("org_id") or ""
    asked = backend_for(purpose, settings)
    meta = {"purpose": purpose, "asked": asked, "backend": asked, "why": "", "answers": {},
            "fallback": "", "questions": questions, "ceiling": ceiling}
    if asked == "off":
        meta["fallback"] = "This decision point is off, so the spec's fallback is used (D69)."
        return meta
    backend = asked
    if backend == "openai_decisions":
        reasons = []
        if RANK.get(ceiling, 1) > 0:
            reasons.append(f"the state holds a {ceiling} item, and only normal items may go to a "
                           "hosted decision model (D67)")
        elif not settings.get("hosted_allowed", True):
            reasons.append("hosted decision calls are not allowed (Q17)")
        elif _spent_today(org_id, "openai_decisions") >= float(settings.get("daily_cap_usd", 1.0)):
            reasons.append("today's hosted spend cap is reached (D69)")
        else:
            is_open, said = _hosted_open(org_id, owner)
            if not is_open:
                reasons.append(f"the Decisions API is not open to this key ({said})")
        if reasons:
            backend = "generative"
            meta["why"] = "Answered by the generative backend because " + "; ".join(reasons) + "."
    meta["backend"] = backend
    # The Models page's model for the decision backend (`numbers.MODEL_USES`), whichever backend asks.
    model = str(settings.decision_model)
    timeout = (float(settings.get("live_timeout_ms", 300)) / 1000.0 if live
               else float(settings.get("background_timeout_s", 10)))
    began = time.time()
    about = _about(trace, "decide_" + purpose, owner)
    try:
        if backend == "openai_decisions":
            model = str(settings.decisions_api_model)
            probs, usage, version = run(_hosted_decide(model, state, questions, purpose, about), timeout + 5)
            used_model = model
        else:
            if not model.startswith("gpt-4.1"):
                # Never another model instead: the point takes its fallback, and says why.
                raise ValueError(f"{model} gives no log probabilities for the other answers, which this "
                                 "backend reads: put Synapse's decision backend on GPT-4.1 Mini or Nano "
                                 "on the Models page")
            coro = _generative_decide(model, state, questions, about)
            probs, usage, version = run(asyncio.wait_for(coro, timeout), timeout + 5)
            used_model = model
    except Exception as exc:
        ms = int((time.time() - began) * 1000)
        timed = isinstance(exc, (asyncio.TimeoutError, TimeoutError))
        meta["fallback"] = (f"The call took longer than its {int(timeout * 1000)} ms limit, so the "
                            "point took its fallback (D69)." if timed else
                            f"The call failed ({type(exc).__name__}: {exc}), so the point took its "
                            "fallback (D69).")
        meta["ms"] = ms
        if trace is not None:
            trace.call(kind="decide", purpose=purpose, backend=backend,
                       model=model,
                       ms=ms, items=items, ok=False, error=meta["fallback"])
        return meta
    ms = int((time.time() - began) * 1000)
    # A decision is priced on its input alone (`costs.decision_cost`); the generative backend
    # as any other answer.
    cost = (float(costs.decision_cost(usage, used_model) or 0.0) if backend == "openai_decisions"
            else price(usage, used_model))
    if backend == "openai_decisions":
        _spend(org_id, backend, cost)
    if trace is not None:
        trace.call(kind="decide", purpose=purpose, backend=backend, model=used_model, version=version,
                   ms=ms, tokens_in=usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
                   tokens_out=usage.get("output_tokens", 0), cost=cost, items=items)
    extra = {"model": used_model}
    for i, q in enumerate(questions):
        meta["answers"][q["id"]] = _shape_answer(q, probs.get(f"q{i + 1}", {}), backend, version, ms, extra)
    meta["ms"] = ms
    meta["cost"] = cost
    meta["version"] = version
    meta["model"] = used_model
    return meta


def decide_many(purpose: str, state: str, questions: list[dict], *, per_call: int = 30, **kw) -> dict:
    """The same, in batches of `per_call` questions sent at once (D70: 100 in 4 calls)."""
    if len(questions) <= per_call:
        return decide(purpose, state, questions, **kw)
    chunks = [questions[i:i + per_call] for i in range(0, len(questions), per_call)]
    import concurrent.futures

    import contextvars

    # Each batch on a thread of its own, told what this one was (`_about` reads the source that fed it): a
    # copy of this thread's context for each, made here, since one context is never entered twice at once.
    told = [contextvars.copy_context() for _ in chunks]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(chunks))) as pool:
        parts = list(pool.map(lambda ct: ct[0].run(_decide_in_thread, purpose, state, ct[1], kw), zip(told, chunks)))
    merged = dict(parts[0])
    merged["answers"] = {}
    merged["calls"] = len(parts)
    merged["cost"] = sum(float(p.get("cost") or 0) for p in parts)
    merged["ms"] = max(int(p.get("ms") or 0) for p in parts)
    merged["questions"] = questions
    fallbacks = [p.get("fallback") for p in parts if p.get("fallback")]
    merged["fallback"] = fallbacks[0] if fallbacks and len(fallbacks) == len(parts) else ""
    merged["partial"] = bool(fallbacks) and len(fallbacks) < len(parts)
    for p in parts:
        merged["answers"].update(p.get("answers") or {})
    return merged


def _decide_in_thread(purpose, state, chunk, kw):
    from django.db import connection

    try:
        return decide(purpose, state, chunk, **kw)
    finally:
        connection.close()
