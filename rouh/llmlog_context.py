"""What the requests made of a model are for, whose they are, and which company each goes to.

The names every row's provider has, which addresses of theirs are a question to a model, and what
the code making a request says about it (`about`, `priced_by_caller`), held for everything asked
inside it. The addresses themselves stay with the clients, in `rouh/llmlog.py`, where the guard
looks for them (`rouh/llmguard.py`).
"""
from __future__ import annotations

import contextlib
import contextvars

import httpx

#: What this names every row's provider: Anthropic's Messages API, and since
#: 26 September 2026 OpenAI's Responses API as well, for Luna (`rouh/luna.py`).
PROVIDER = "anthropic"
OPENAI = "openai"
#: And since 3 October 2026 Voyage AI's embeddings, which Synapse searches by
#: meaning with (`rouh/synapse/ai.py`, spec D37).
VOYAGE = "voyage"
#: Google's Gemini API and xAI's, asked through their OpenAI-compatible Chat Completions
#: endpoints with OpenAI's SDK (`compat_client`) since 24 October 2026.
GOOGLE = "google"
XAI = "xai"
#: And since 25 November 2026 (G23) OpenRouter and a server of the organisation's own (Ollama,
#: LM Studio, vLLM), which speak the same Chat Completions (`rouh/providerkeys.py`).
OPENROUTER = "openrouter"
LOCAL = "local"
COMPAT = (GOOGLE, XAI, OPENROUTER, LOCAL)

#: And since 5 December 2026 fal (fal.ai), one key for many companies' media models, asked by
#: plain HTTP in two ways, each at its own address. `config.fal_base_url` puts one stand-in in
#: front of both (`rouh/testing/fake_fal.py`).
#:
#: - Pictures (Google's Nano Banana, Black Forest Labs' FLUX) at once, at one address a model
#:   each (`rouh/imaging_fal.py`): priced by the picture (`costs.fal_image_cost`).
#: - Video clips (Kling, Veo, `rouh/video.py`) through its queue (`rouh/fal.py`): a request is
#:   submitted, then its status read and its result fetched, and only the submit is the billed
#:   call, so only it is a row. fal says no price in its answer: the caller prices the call
#:   (`priced_by_caller`).
FAL = "fal"

#: What the requests made in this context are for, and whose they are.
_ABOUT: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "rouh_llm_about", default=None)

#: The price of the requests made in this context, worked out by the code asking, for a provider
#: that says none in its answer (fal): written as the row's cost, and checked against the spending
#: limit before the request goes out (`priced_by_caller`).
_PRICED: contextvars.ContextVar[float | None] = contextvars.ContextVar("rouh_llm_priced",
                                                                      default=None)

#: What `about` may say.
FIELDS = ("purpose", "subject", "session_id", "turn_id", "user_id", "org_id", "attempt", "asked",
          # Which source fed a memory call, and the item's own key (`rouh/synapse/feeds.py`, since
          # 23 November 2026).
          "source", "source_key",
          # True for a request whose words are nobody's but the person's (the dream journal's pictures): its
          # cost, time and size are written down, and never a word of what was asked, answered or gone wrong.
          "private")


@contextlib.contextmanager
def about(who=None, **said):
    """Say what the requests made inside this block are for, and whose they are.

    `who` is an `Identity`, for a request made on somebody's behalf with no
    socket in between (Ask AI, from a page). Everything else is one of
    `FIELDS`. A block inside another adds to what the outer one said, and a
    task started inside it keeps what it said after the block has ended, which
    is how a turn's own tasks carry its name.
    """
    unknown = set(said) - set(FIELDS)
    if unknown:
        raise TypeError(f"llmlog.about does not take {', '.join(sorted(unknown))}")
    now = dict(_ABOUT.get() or {})
    if who is not None:
        now["user_id"] = str(getattr(who, "user_id", "") or "")
        now["org_id"] = str(getattr(who, "org_id", "") or "")
    now.update({k: v for k, v in said.items() if v not in (None, "")})
    token = _ABOUT.set(now)
    try:
        yield now
    finally:
        _ABOUT.reset(token)


@contextlib.contextmanager
def priced_by_caller(usd: float | None):
    """Say what the requests made inside this block cost, for a provider whose answer says no
    price (fal, `rouh/fal.py`). The row is written with it, and the spending limit is checked
    with it before the request goes out, so a dear clip is refused before it is paid for."""
    token = _PRICED.set(None if usd is None else float(usd))
    try:
        yield
    finally:
        _PRICED.reset(token)


def current() -> dict:
    """What `about` says for requests made here: the purpose, the chat, the turn."""
    return dict(_ABOUT.get() or {})


def _case_use() -> str:
    """"case_read" while a case's turn asks (`chatkinds.of_case`), else ""."""
    try:
        from . import chatkinds

        return "case_read" if chatkinds.of_case() else ""
    except Exception:  # noqa: BLE001 - the record never stops a request
        return ""


def _speaker():
    """Who is talking in this context, if anybody is."""
    try:
        from .tenancy import speaker
        return speaker()
    except Exception:                               # noqa: BLE001 - never worth a request
        return None


#: OpenAI's two endpoints that draw a picture (`rouh/imaging_openai.py`).
IMAGE_ENDPOINTS = ("/images/generations", "/images/edits")

#: OpenAI's endpoints that are neither an answer nor a picture, and are still
#: asked of a model and billed: the vectors Synapse's lab searches by meaning
#: with, and the Decisions API it asks typed questions of (`rouh/synapse/ai.py`).
OTHER_ENDPOINTS = ("/embeddings", "/decisions")


def _is_model_call(request: httpx.Request, provider: str = PROVIDER) -> bool:
    """A request for an answer: `POST /v1/messages`, beta or not, or OpenAI's
    `POST /v1/responses`, or one of OpenAI's for a picture."""
    path = request.url.path.rstrip("/")
    if provider == FAL:
        # A picture asked at once, or a submit to the queue: never a status, a result or a
        # cancel, which are all under `/requests/`.
        return request.method == "POST" and "/requests/" not in path + "/"
    if provider == VOYAGE:
        return request.method == "POST" and path.endswith("/embeddings")
    if provider == LOCAL and path.endswith("/embeddings"):
        return request.method == "POST"
    if provider in COMPAT:
        return request.method == "POST" and path.endswith("/chat/completions")
    if provider == OPENAI:
        return request.method == "POST" and (path.endswith("/responses")
                                             or path.endswith(IMAGE_ENDPOINTS)
                                             or path.endswith(OTHER_ENDPOINTS))
    return request.method == "POST" and path.endswith("/v1/messages")


def is_image_endpoint(endpoint: str) -> bool:
    return str(endpoint or "").rstrip("/").endswith(IMAGE_ENDPOINTS)
