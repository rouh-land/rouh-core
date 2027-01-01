"""Every request Rouh makes of a model, written down.

Petar, 26 September 2026 (fr_c2ebaf6fa3e0): "Could you build me a new
database model - full log of every single LLM request we do, including cost,
reasoning etc. We have it build in [another project] ... feel free to copy the
model/implementation if you like it. Any improvements you see on the fly are
welcome."

So every request any part of Rouh sends to a model is a row of
`llm_requests` (`rouh/models/llmlog.py`): what was asked, what came back, the
reasoning the model returned, the four token counts and the web searches, the
cost at list price, how long it took to the first word and to the end, what it
was for, and whose it was - the person, their organisation, the chat and the
turn.

What the earlier one does, and what this does differently
---------------------------------------------------------

The earlier project's `LLMInteraction` (`automation/models.py`), written through
`usage.api.record_event`, is where this started, and everything it keeps is
kept here: the provider and model, the prompt and the response, the settings
sent and the metadata that came back, the token counts with both cache
figures, the estimated cost, the purpose and the object it was for, the
status and error, the duration, the user and the organisation. Four things are
done differently, each because it is a way the original loses a request or a
cost:

- **It is written where the bytes go out, not where the code asks.** The earlier
  project records from each wrapper that remembers to, and a call retried to success
  leaves only its success. Here every Anthropic client in Rouh is made by
  `client()`, whose HTTP client writes a row for every request it sends: each
  retry, the SDK's own included (`attempt`), a request stopped half way
  because the person interrupted or the answer turned out not to be wanted, a
  request that failed before a byte came back, and one the process went away
  in the middle of, whose row still says "sent". A client made any other way
  is the one way past this, so there is no other way in this repository.
- **What was asked is kept once.** A turn sends the whole conversation again
  with every request, and every turn sends the same system prompt and tools:
  in a week in September that was about twelve million tokens a day, most of
  it sent before. Kept whole in every row that is gigabytes a month; kept as
  pieces (`llm_pieces`), each system prompt, tool list and message once, it is
  about what the transcripts take. `request_of` puts one back together.
- **The reasoning and the answer have columns of their own** (`reasoning`,
  `text`), rather than being dug out of a metadata blob. Readable reasoning
  summaries are kept there; encrypted reasoning credentials and provider
  signatures are removed from the request and response copies in the log.
- **Nothing waits for the database.** Rows are written by one thread of their
  own, in the order things happened, so a spoken turn is never slower for being
  written down, and a database that is down costs a warning in the log and
  never a turn.

What is said about a request
----------------------------

The code making a request says what it is for with `about(...)`, which holds
for every request made inside it and every task started inside it:
`about(purpose="chat_title", session_id=chat_id)`. The person comes from the
context the socket already sets for a turn (`tenancy.speaker`); a request made
with nobody speaking - a background job - belongs to the install's one person
when it has exactly one, as everything else in Rouh does, and to nobody named
when it has more. A request nobody said anything about is still written down,
under the name of the code that sent it (`caller`).

Prompts and answers are kept as the transcripts in `messages` are, in plain
text: they are the same words, and a log nobody can read is not the log that
was asked for. Credentials never reach it: the API key travels in a header,
and no header is written down but Anthropic's request id.

A request that is stopped before it finishes has the output tokens the API
had reported by then, which is fewer than it was billed for: the true count
only arrives at the end, and nobody was reading any more.

Where each part is
------------------

Here: the clients every model is asked with, the addresses they ask at, and the guard that refuses
any other client; the rows written without a client (`plan_call`, `paid_claude_code`), what a restart
asks (`in_flight`, `mark_lost`), pricing old calls again (`reprice`) and putting a request back
together (`request_of`). The rest is beside it, and what other code uses of it is read from here:

- `llmlog_context.py`: the companies' names, and what a request is for (`about`).
- `llmlog_recording.py`: one request, from going out to its answer's end (`_Recording`, `Entry`).
- `llmlog_requests.py`: what was asked, kept once, and the short words of it.
- `llmlog_answers.py`, `llmlog_images.py`, `llmlog_events.py`: what came back, read.
- `llmlog_prices.py`: what a call cost. `llmlog_counts.py`: the counts of a stopped answer, asked later.
- `llmlog_writer.py`: the one thread that writes. `llmlog_history.py`: old rows cleaned.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from decimal import Decimal

import anthropic
import httpx

from .llmlog_context import (_ABOUT, _case_use, FAL, FIELDS, GOOGLE, LOCAL, OPENAI, OPENROUTER,  # noqa: F401
                             PROVIDER, VOYAGE, XAI, about, current, priced_by_caller)
from .llmlog_history import scrub_historical_reasoning  # noqa: F401
from .llmlog_prices import priced
from .llmlog_recording import (_caller, _FLIGHT, _flight_lock, _HERE, _Recording, _tee_on, Entry, said)  # noqa: F401
from .llmlog_requests import ANSWER_MAX, ASKED_MAX, answered_of, asked_of  # noqa: F401
from .llmlog_writer import WRITER

log = logging.getLogger("rouh.llmlog")

#: Their OpenAI-compatible endpoints (ai.google.dev/gemini-api/docs/openai, docs.x.ai), kept
#: here as every provider's address is (`rouh/llmguard.py`). `config.google_base_url` and
#: `config.xai_base_url` put a stand-in in front of them.
COMPAT_URLS = {GOOGLE: "https://generativelanguage.googleapis.com/v1beta/openai/",
               XAI: "https://api.x.ai/v1", OPENROUTER: "https://openrouter.ai/api/v1"}

#: fal's two addresses, for its pictures and its queue (`FAL`, in `rouh/llmlog_context.py`).
FAL_DEFAULT = "https://fal.run"
FAL_QUEUE = "https://queue.fal.run"

#: Where Voyage AI answers when nothing says otherwise. A key made in MongoDB
#: Atlas, where Voyage's keys are made since MongoDB bought it, answers only
#: at `ai.mongodb.com` and refuses this address with a 403; the server says
#: which in `VOYAGE_ENDPOINT` (`Config.voyage_endpoint`).
VOYAGE_DEFAULT = "https://api.voyageai.com"

#: When this process began to write the log. A row still "sent" from before it was never answered
#: in this process, and is marked "lost" when Rouh starts (`mark_lost`).
STARTED = time.time()

#: What a row says when the process it was sent from went away before its answer came: the new
#: status of 18 November 2026 (task 182, step 182-05), so no call stays "sent" for good.
LOST = "lost"


def in_flight(now: float | None = None) -> list[dict]:
    """Each model call sent and not yet ended in this process: what it is for, its model and since when."""
    with _flight_lock:
        entries = list(_FLIGHT.values())
    out = []
    for e in entries:
        purpose = str(e.about.get("purpose") or "") or (
            os.path.splitext(os.path.basename(e.caller.split(":")[0]))[0] if e.caller else "")
        out.append({"id": f"call-{id(e):x}", "purpose": purpose, "model": e.model_named(),
                    "provider": e.provider, "since": e.started})
    return out


def mark_lost(before: float | None = None) -> int:
    """Every row still "sent" from before this process began, marked "lost": the process it was sent
    from went away (a restart, a crash) before its answer came, so none stays "sent" for good. A call
    of another process that is still going (a `manage.py` command) is written over by its own end."""
    from .models import LLMRequest

    before = STARTED if before is None else before
    n = LLMRequest.objects.filter(status="sent", started_at__lt=before).update(
        status=LOST, error="Rouh stopped (a restart, most likely for an update) before the answer came")
    if n:
        log.info("%d model call(s) sent before this start never heard back: marked lost in a restart", n)
    return n


#: The endpoint a question asked of Claude Code on the subscription is written down under
#: (`plan_call`): it went to no API endpoint, and its cost is the plan's, so $0.
PLAN_ENDPOINT = "claude_code"
#: And a question asked of Codex on the owner's ChatGPT plan when the Claude plan could not answer
#: (`codex_plan`, task 182, 20 December 2026): its cost is that plan's, so $0 too.
CODEX_ENDPOINT = "codex"


def plan_call(*, model: str, effort: str = "", began: float, said: dict | None = None, usage: dict | None = None,
              served: str = "", text: str = "", ms: int = 0, error: str = "", route: str = "claude_code") -> None:
    """One question asked of Claude Code on the subscription (`llm.ask_claude_code`), written into the
    cost log at $0 (Petar, 20 December 2026, task 182: Rouh's background uses moved onto the plan should
    show there as plan calls, not vanish): endpoint `PLAN_ENDPOINT`, `usage["plan"]` "claude_code" and
    `usage["list_usd"]` what the same call would have cost per use. A call that failed (the plan's limit,
    no sign-in) is written as an error, still at $0. Never raises: the log is never why a call fails.

    `route` "codex" is the same for a question asked of Codex on the ChatGPT plan instead (`codex_plan`):
    provider openai, endpoint `CODEX_ENDPOINT`, `usage["plan"]` "codex"."""
    try:
        from .models import LLMRequest

        about = {**current(), **{k: v for k, v in (said or {}).items() if v}}
        now = time.time()
        tokens = usage or {}
        codex = route == "codex"
        LLMRequest.objects.create(
            started_at=began, finished_at=now,
            org_id=str(about.get("org_id") or "")[:80], user_id=str(about.get("user_id") or "")[:80],
            session_id=str(about.get("session_id") or ""), turn_id=str(about.get("turn_id") or ""),
            purpose=str(about.get("purpose") or "")[:120], subject=str(about.get("subject") or "")[:300],
            source=str(about.get("source") or "")[:80], source_key=str(about.get("source_key") or "")[:300],
            caller=_caller(), provider="openai" if codex else "anthropic",
            endpoint=CODEX_ENDPOINT if codex else PLAN_ENDPOINT, model=str(model or ""),
            effort=str(effort or ""), status="error" if error else "ok",
            served_model=str(served or model or ""), stop_reason=str(tokens.get("stop_reason") or ""),
            error_type=(route if codex else "claude_code") if error else "", error=str(error or "")[:2000],
            text=str(text or "")[:ANSWER_MAX], answered={"text": str(text or "")[:ANSWER_MAX]} if text else None,
            input_tokens=int(tokens.get("input_tokens") or 0), output_tokens=int(tokens.get("output_tokens") or 0),
            usage={**{k: v for k, v in tokens.items() if k != "refusal"}, "plan": "codex" if codex else "claude_code"},
            cost_usd=Decimal("0"), duration_ms=int(ms or (now - began) * 1000))
    except Exception:  # noqa: BLE001 - the log is never why a call fails
        log.warning("a call on Claude Code could not be written into the cost log", exc_info=True)


#: The endpoint of an answer of Claude Code's that was paid on the API key: beside the guests' larger requests
#: (`guest_requests._record_cost`), and never `PLAN_ENDPOINT`, which every split reads as $0 on the plan.
KEY_ENDPOINT = "claude-code"


def paid_claude_code(who, *, model: str, effort: str = "", began: float, usd: float, usage: dict, calls: int = 0,
                     session: str = "", status: str = "ok", error: str = "", text: str = "") -> None:
    """One chat answer of Claude Code on the installation's API key, written into the log at what it cost, so
    today, the month and the spending limit count it (`rouh/claude_code_paid.py`). One row an answer, however
    many calls it made (`calls`, in its usage). Raises like any write: the caller says it in Rouh's log."""
    from .models import LLMRequest

    about, now = current(), time.time()
    LLMRequest.objects.create(
        started_at=began, finished_at=now,
        org_id=str(getattr(who, "org_id", "") or about.get("org_id") or "")[:80],
        user_id=str(getattr(who, "user_id", "") or about.get("user_id") or "")[:80],
        session_id=str(about.get("session_id") or session), turn_id=str(about.get("turn_id") or ""),
        purpose=str(about.get("purpose") or "turn")[:120], subject=str(about.get("subject") or "")[:300],
        caller=_caller(), provider=PROVIDER, endpoint=KEY_ENDPOINT, model=str(model or ""), effort=str(effort or ""),
        status=status, served_model=str(model or ""), error=str(error or "")[:2000],
        text=str(text or "")[:ANSWER_MAX], answered={"text": str(text or "")[:ANSWER_MAX]} if text else None,
        input_tokens=int(usage.get("input") or 0), output_tokens=int(usage.get("output") or 0),
        cache_read_tokens=int(usage.get("cache_read") or 0), cache_write_tokens=int(usage.get("cache_write") or 0),
        usage={"input_tokens": int(usage.get("input") or 0), "output_tokens": int(usage.get("output") or 0),
               "cache_read_input_tokens": int(usage.get("cache_read") or 0),
               "cache_creation_input_tokens": int(usage.get("cache_write") or 0),
               "plan": "api", "list_usd": round(float(usd), 6), "calls": int(calls)},
        cost_usd=Decimal(str(round(float(usd), 6))), duration_ms=int((now - began) * 1000))


def client(api_key: str, **options) -> anthropic.AsyncAnthropic:
    """The Anthropic client every part of Rouh asks a model with.

    The SDK's own client, with the SDK's own defaults, over an HTTP client
    that writes down every request it sends. `options` go to the SDK, which is
    where `max_retries=0` goes for a caller that retries by itself.
    """
    return anthropic.AsyncAnthropic(api_key=api_key, http_client=Recording(), **options)


def openai_client(api_key: str, **options):
    """The OpenAI client Luna is asked with, written down the same way.

    The one way an OpenAI client is made in Rouh, for the same reason as
    `client`: a request made any other way is a request nobody can see.
    """
    import httpx2
    import openai

    class OpenAIRecording(_Recording, openai.DefaultAsyncHttpxClient):
        provider = OPENAI
        tee = _tee_on(httpx2.AsyncByteStream)

    guard()
    return openai.AsyncOpenAI(api_key=api_key, http_client=OpenAIRecording(), **options)


def compat_client(provider: str, api_key: str, base_url: str = "", **options):
    """OpenAI's SDK pointed at Google's or xAI's OpenAI-compatible endpoint, written down the
    same way as OpenAI's own, under that provider (`GOOGLE`, `XAI`)."""
    import httpx2
    import openai

    class CompatRecording(_Recording, openai.DefaultAsyncHttpxClient):
        tee = _tee_on(httpx2.AsyncByteStream)

    CompatRecording.provider = provider
    guard()
    if not (base_url or COMPAT_URLS.get(provider)):
        raise ValueError(f"no address to ask {provider} at")
    return openai.AsyncOpenAI(api_key=api_key, base_url=base_url or COMPAT_URLS[provider],
                              http_client=CompatRecording(),
                              **options)


def fal_settled(request_id: str, *, error: str = "") -> None:
    """A fal request submitted earlier has ended: on a failure, its row says so, and costs
    nothing, because fal bills only what it made. Nothing to do when it worked."""
    if not request_id or not error:
        return

    def write() -> None:
        from .models import LLMRequest

        LLMRequest.objects.filter(provider=FAL, message_id=str(request_id)).update(
            status="error", error=str(error)[:4000], error_type="fal_failed", cost_usd=Decimal("0"))

    WRITER.put(write)


def voyage_client(**options) -> httpx.AsyncClient:
    """The HTTP client Voyage AI's embeddings are asked with, written down the
    same way.

    Voyage has no SDK in Rouh: its API is one POST (`rouh/synapse/ai.py`), so
    this is a plain `httpx` client whose requests to `/embeddings` each become
    a row of `llm_requests`. The key goes in the caller's `Authorization`
    header, which is never written down.
    """
    return VoyageRecording(**options)


def local_embed_client(transport, **options) -> httpx.AsyncClient:
    """The HTTP client Synapse asks the embedding model on this machine with (voyage-4-nano,
    `rouh/synapse/localembed.py`): its transport answers in the process, in Voyage's shape, so each
    request is a row of `llm_requests` like a hosted embedding's, provider `local`, priced at nothing."""
    return LocalEmbedRecording(transport=transport, **options)


def fal_client(**options) -> httpx.AsyncClient:
    """The HTTP client fal is asked with, for pictures and through its queue, written down the
    same way.

    fal has no SDK in Rouh: both are plain HTTP, so this is a plain `httpx` client whose POSTs
    each become a row of `llm_requests`. A picture is one POST to the model's own path
    (`rouh/imaging_fal.py`), kept without the pictures handed in or drawn (`_fal_request`,
    `read_fal_images`). A submit to the queue (`rouh/fal.py`) is a row priced by the caller
    (`priced_by_caller`); reading its status and fetching its result are not calls of their own
    and are not written down. The key goes in the caller's `Authorization` header, which is
    never written down.
    """
    return FalRecording(**options)


# --------------------------------------------------------------------------
# Nothing asks a model past the log
# --------------------------------------------------------------------------
#
# Petar, 3 October 2026 (fr_6b7d307db6eb): "Please make sure no LLM code runs
# outside of our service that tracks usage and pricing for statistics. Of
# course, excluding Claude Code and Codex sessions."
#
# Every request Rouh sends is already written down by the two clients above,
# so what is left is a client made some other way, which is the one request
# nobody would see, and nothing would say so. Two things refuse one:
#
# - **At run time** (`guard`): an SDK client made in this process without the
#   recording HTTP client is refused the moment it is made, with a sentence
#   naming the way in. It is made long before any request it would send, so
#   it is never a request half sent.
# - **Before a deploy** (`strays`, `deploy/rouh.sh`): Rouh's own source is read
#   for a client made anywhere but here, or a provider's address written into
#   it, and new code that has one is not deployed. That catches the code path
#   nobody exercised before it went out.
#
# Claude Code and Codex are programs of their own, started for a run (the one
# program, `rouh/crew.py`): they keep their own accounts and are not this.


class Untracked(RuntimeError):
    """A model client made past `client` or `openai_client`."""


#: The SDK clients that ask a model, by module: each refuses to be made
#: without a recording HTTP client once `guard` has seen its module.
GUARDED = {"anthropic": ("Anthropic", "AsyncAnthropic"),
           "openai": ("OpenAI", "AsyncOpenAI")}


def guard() -> None:
    """Refuse an SDK client made without the log, in every SDK imported so far.

    Called when this module is imported, which is before any client of
    Anthropic's is made, and again when OpenAI's SDK is first imported for
    Luna (`openai_client`), so OpenAI's import is never paid for at start-up.
    """
    for module, names in GUARDED.items():
        sdk = sys.modules.get(module)
        for name in names if sdk is not None else ():
            cls = getattr(sdk, name, None)
            if cls is not None and not getattr(cls.__init__, "_rouh_guarded", False):
                cls.__init__ = _guarded(cls.__init__, f"{module}.{name}")


def _guarded(init, name: str):
    def __init__(self, *args, **kwargs):
        if not isinstance(kwargs.get("http_client"), _Recording):
            raise Untracked(
                f"{name} made directly, so nothing it asks would be counted: make it "
                "with rouh.llmlog.client or rouh.llmlog.openai_client, which write "
                "every request down for the usage and cost screens")
        init(self, *args, **kwargs)

    __init__._rouh_guarded = True
    __init__.__wrapped__ = init
    return __init__


def strays(root: str = _HERE) -> list[str]:
    """Every place in Rouh's source that could ask a model past the log, ask one past
    the LLM service, or name one in code (`rouh/llmguard.py`, which has the rules)."""
    from . import llmguard

    return llmguard.strays(root)


def main() -> int:
    """`python -m rouh.llmlog`: what `deploy/rouh.sh` asks before a deploy."""
    found = strays()
    for one in found:
        print(one, file=sys.stderr)
    if found:
        print(f"{len(found)} place(s) ask a model past rouh/llmlog.py, so what they "
              "ask would not be counted", file=sys.stderr)
        return 1
    print("every model client in Rouh is made by rouh/llmlog.py")
    return 0


class Recording(_Recording, anthropic.DefaultAsyncHttpxClient):
    """Anthropic's SDK's HTTP client, writing down every request made of a model."""


class VoyageRecording(_Recording, httpx.AsyncClient):
    """A plain HTTP client for Voyage AI, writing down every embedding asked of it."""

    provider = VOYAGE


class LocalEmbedRecording(_Recording, httpx.AsyncClient):
    """voyage-4-nano in Rouh's own process (`rouh/synapse/localembed.py`), asked over a transport
    that never leaves it, written down as a `local` embedding at no cost."""

    provider = LOCAL
    free = True


class FalRecording(_Recording, httpx.AsyncClient):
    """A plain HTTP client for fal, writing down every picture asked of it and every clip
    submitted to its queue."""

    provider = FAL


def reprice(*, apply: bool = True, since: float | None = None) -> dict:
    """Price the calls that were logged with no price only because their model was on no list,
    now that the model standard may carry it (Petar, 18 November 2026: the template synced from
    rouh.land carries the prices, so a Rouh never needs its code changed to price a model).

    Only a call that said what it used is priced: one that failed, was stopped or never heard
    back before reporting any usage is left as it is, with no price. Gives back how many calls
    were priced and what that added, in all, by model and by month (`apply=False` only says
    it). Run after every fetch of the standard (`modelstandard.fetch`), and by hand as
    `manage.py reprice_calls`."""
    from collections import defaultdict
    from datetime import datetime, timezone

    from . import costs
    from .models import LLMRequest

    rows = (LLMRequest.objects.filter(cost_usd__isnull=True)
            .exclude(usage__isnull=True).exclude(usage={})
            .values_list("id", "model", "served_model", "provider", "endpoint", "usage", "started_at"))
    if since is not None:
        rows = rows.filter(started_at__gte=since)
    out = {"calls": 0, "dollars": 0.0, "models": defaultdict(lambda: {"calls": 0, "dollars": 0.0}),
           "months": defaultdict(lambda: {"calls": 0, "dollars": 0.0}), "applied": apply}
    for pk, model, served, provider, endpoint, usage, started in rows.iterator(chunk_size=2000):
        if not isinstance(usage, dict):
            continue
        if not any(costs.tokens_of(usage).values()):
            continue
        name = served or model
        cost = priced(usage, name, provider, endpoint)
        if cost is None:
            continue
        if apply:
            LLMRequest.objects.filter(pk=pk, cost_usd__isnull=True).update(cost_usd=Decimal(f"{cost:.6f}"))
        month = datetime.fromtimestamp(float(started or 0), timezone.utc).strftime("%Y-%m")
        for bucket in (out, out["models"][name], out["months"][month]):
            bucket["calls"] += 1
            bucket["dollars"] += cost
    out["models"], out["months"] = dict(out["models"]), dict(out["months"])
    return out


def request_of(row) -> dict:
    """One request as it was sent, put back together from its pieces."""
    from .models import LLMPiece

    wanted = [h for h in (row.system_piece, row.tools_piece, *(row.message_pieces or [])) if h]
    bodies = dict(LLMPiece.objects.filter(hash__in=wanted).values_list("hash", "body"))

    def back(digest):
        return json.loads(bodies[digest]) if digest in bodies else {"missing piece": digest}

    out = dict(row.settings or {})
    if row.system_piece:
        out["system"] = back(row.system_piece)
    out["messages"] = [back(h) for h in row.message_pieces or []]
    if row.tools_piece:
        out["tools"] = back(row.tools_piece)
    return out


guard()

if __name__ == "__main__":
    sys.exit(main())
