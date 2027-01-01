"""One request, from the moment it goes out to the moment its answer ends.

`_Recording` is the HTTP client under every model client in Rouh: it asks the spending limit, puts the
owner's name in, and makes an `Entry` of each request, which keeps the bytes as they arrive and is
written down by the writer's thread.

`said`, `_Recording.send`, `Entry` and `_caller` are in one file on purpose: `_caller` names the first
function of Rouh's on the way to a request that is not in its own file, so what opens, sends and records
a request has to be here with it, or a row would name the log instead of the code that asked.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import sys
import threading
import time
from decimal import Decimal

import httpx

from .llmlog_answers import read_answer, read_chat_answer, read_openai_answer, read_openai_other
from .llmlog_context import (_ABOUT, _PRICED, COMPAT, FAL, LOCAL, OPENAI, OTHER_ENDPOINTS, PROVIDER, VOYAGE, _case_use,
                             _is_model_call, _speaker, about, is_image_endpoint)
from .llmlog_counts import _COUNTS, _note_on_row
from .llmlog_events import _number
from .llmlog_images import (_fal_request, _image_request, is_fal_submit, read_fal_images, read_fal_submit,
                            read_openai_images)
from .llmlog_prices import priced
from .llmlog_requests import _keep, _log_safe, _piece, answered_of, asked_of
from .llmlog_writer import WRITER

log = logging.getLogger("rouh.llmlog")

#: This package's folder, for naming the code that sent a request.
_HERE = os.path.dirname(os.path.abspath(__file__))

#: The requests sent and not yet ended, in this process, from every caller (a chat's turn, Memory,
#: Ask AI, anything): what a restart waits for (`rouh/answers_now.py`, `in_flight`).
_FLIGHT: dict[int, "Entry"] = {}
_flight_lock = threading.Lock()


class said:
    """A stream from the SDK, opened with this said about it.

    For an async generator, which `about` must not span: what a generator sets
    in its context is set in whoever is reading it until the generator ends,
    and a generator closed by a reader who went away is closed in another
    context altogether. The request goes out when the stream is opened, so the
    opening is the only part that needs saying anything.

        async with llmlog.said(client.messages.stream(...), purpose="askai") as stream:
    """

    def __init__(self, stream, who=None, **fields) -> None:
        self.stream = stream
        self.who = who
        self.fields = fields

    async def __aenter__(self):
        with about(self.who, **self.fields):
            return await self.stream.__aenter__()

    async def __aexit__(self, *exc):
        return await self.stream.__aexit__(*exc)


class _Recording:
    """An SDK's HTTP client, writing down every request made of a model."""

    provider = PROVIDER
    #: The body wrapper for this SDK's HTTP library (`_tee_on`); `httpx`'s
    #: when this says nothing.
    tee = None
    #: A model that costs nothing per call, which the spending limit never holds back.
    free = False

    async def send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        if not _is_model_call(request, self.provider):
            return await super().send(request, **kwargs)
        request = _owner_said(request)
        # Rouh's own spending limit (`rouh/spending_limit.py`): at the limit, set to stop, the call
        # is answered here with a refusal and never leaves this machine. A model run in Rouh's own
        # process costs nothing and is never held back by it (`LocalEmbedRecording`).
        refused = None if self.free else await _over_limit(request, self.provider)
        if refused is not None:
            return refused
        entry = Entry(request, provider=self.provider)
        try:
            response = await super().send(request, **kwargs)
        except BaseException as exc:
            entry.end(exc)
            raise
        entry.answered(response)
        if kwargs.get("stream"):
            # Read as the caller reads it, and written down when the caller
            # stops reading, however that happens.
            response.stream = (self.tee or _Tee)(response.stream, entry)
        else:
            entry.headers = {}          # read whole, and so already decoded
            entry.took(response.content)
            entry.end()
        return response


async def _over_limit(request, provider: str):
    """The refusal for a call past the spending limit, or None to send it. Never raises."""
    try:
        from . import spending_limit

        about_now = dict(_ABOUT.get() or {})
        org = str(about_now.get("org_id") or "")
        if not org:
            who = _speaker()
            org = str(getattr(who, "org_id", "") or "") if who is not None else ""
        if not org:
            org = await spending_limit.only_org()
        try:
            body = bytes(request.content)
        except Exception:                           # noqa: BLE001 - a body sent as a stream
            body = b""
        known = _PRICED.get()
        said = await spending_limit.gate(org, body, str(about_now.get("purpose") or _case_use() or ""),
                                         known=None if known is None else
                                         (request.url.path.strip("/"), known))
        if said is None:
            return None
        log.info("a %s call for %s was not sent: the spending limit is reached", provider,
                 about_now.get("purpose") or "no purpose")
        return spending_limit.refusal(request, provider, said)
    except Exception:                               # noqa: BLE001 - never worth a request
        log.exception("the spending limit could not be checked; the call goes out")
        return None


def _owner_said(request):
    """The request with the owner's name and pronouns in place of the marks (`rouh/owner.py`).

    Every prompt, tool description and tool answer that is about the owner
    says `‹owner›` rather than a name written in the code, and this is where
    it becomes the name: every request made of a model passes through here,
    so a prompt reaches the model exactly as it was written before, in the
    owner's own name. A request with no mark in it goes out untouched.
    """
    try:
        from . import owner

        if "json" not in request.headers.get("content-type", ""):
            return request
        body = request.content
        said = owner.say_bytes(body)
        if said is body:
            return request
        headers = {k: v for k, v in request.headers.items() if k.lower() != "content-length"}
        return type(request)(request.method, request.url, headers=headers, content=said,
                             extensions=request.extensions)
    except Exception:                               # noqa: BLE001 - never worth a request
        log.exception("the owner's name could not be put into a request")
        return request


def _tee_on(stream_type):
    """The body wrapper, on the byte stream of the HTTP library an SDK uses.

    Anthropic's SDK is built on `httpx` and OpenAI's, since its 3.x, on
    `httpx2`, and each will only close a stream of its own library's kind:
    handed the other's, OpenAI's refused with "Attempted to call an async
    close on a sync stream" and the turn ended.
    """

    class Tee(stream_type):
        """A response body, passed on untouched and kept for the record."""

        def __init__(self, inner, entry: "Entry") -> None:
            self.inner = inner
            self.entry = entry

        async def __aiter__(self):
            try:
                async for chunk in self.inner:
                    self.entry.took(chunk)
                    yield chunk
            except (Exception, asyncio.CancelledError) as exc:
                self.entry.end(exc)
                raise
            # A reader that stopped early never gets here: `aclose` says so.
            self.entry.end()

        async def aclose(self) -> None:
            try:
                await self.inner.aclose()
            finally:
                self.entry.end(stopped=True)

    return Tee


_Tee = _tee_on(httpx.AsyncByteStream)


class Entry:
    """One request, from the moment it goes out to the moment its answer ends.

    Everything that has to happen on the event loop happens here and is cheap:
    the time, the bytes as they arrive. Reading them, pricing them and the
    database are the writer's (`_begin`, `_finish`), in its own thread.
    """

    def __init__(self, request: httpx.Request, provider: str = PROVIDER) -> None:
        self.provider = provider
        self.started = time.time()
        self.clock = time.monotonic()
        self.endpoint = request.url.path
        self.content_type = request.headers.get("content-type", "")
        try:
            self.body = bytes(request.content)
        except Exception:                         # a body sent as a stream, in
            self.body = b""                       # either library's words
            if is_image_endpoint(self.endpoint):
                # A picture to be changed goes up as a form with files in
                # it, which neither library reads until it is sent. Read now,
                # it is sent from what was read; the pictures themselves are
                # never written down (`_image_request`).
                with contextlib.suppress(Exception):
                    self.body = bytes(request.read())
        try:
            self.sdk_retry = int(request.headers.get("x-stainless-retry-count") or 0)
        except ValueError:
            self.sdk_retry = 0
        self.about = dict(_ABOUT.get() or {})
        self.price = _PRICED.get()
        # A turn of a case is the use "case_read", which only the turn's own context says: the
        # record of the call is written later, on the writer's thread (`modeloutcomes`).
        self.use = _case_use()
        self.speaker = _speaker()
        self.caller = _caller()
        self.status: int | None = None
        self.request_id = ""
        self.headers: dict = {}
        self.chunks: list[bytes] = []
        self.first_ms: int | None = None
        self.done = False
        self.outcome = ""
        self.problem = ""
        self.duration_ms: int | None = None
        self.finished = 0.0
        self.row: int | None = None
        self.fields: dict = {}
        self.pieces: dict = {}
        # A request of a turn's answer is a bar on that turn's timeline (`rouh/turntrace.py`),
        # from now, through its first word, to its end and what it cost.
        from . import turntrace

        self.trace = turntrace.current() if self.about.get("purpose") == "turn" else None
        self.trace_lane = self.trace.request_started("turn") if self.trace is not None else ""
        self.phase = ""
        # Only in memory, never written down: the key, so OpenAI can be asked later for the counts of
        # an answer Rouh stopped reading (`_counts_later`).
        self._auth = request.headers.get("authorization", "") if provider == OPENAI else ""
        self._url = str(request.url)
        with _flight_lock:
            _FLIGHT[id(self)] = self
        WRITER.put(self._begin)

    def model_named(self) -> str:
        """The model asked, read from the body without the writer (cheap: its first `"model"`)."""
        if self.fields.get("model"):
            return str(self.fields["model"])
        at = self.body.find(b'"model"')
        if at < 0:
            return ""
        rest = self.body[at + 7:at + 200].lstrip(b" :")
        if rest[:1] != b'"':
            return ""
        return rest[1:].split(b'"', 1)[0].decode("utf-8", errors="replace")

    # --- on the event loop ------------------------------------------------

    def answered(self, response: httpx.Response) -> None:
        self.status = response.status_code
        self.request_id = response.headers.get("request-id", "")
        encoding = response.headers.get("content-encoding")
        self.headers = {"content-encoding": encoding} if encoding else {}

    def took(self, chunk: bytes) -> None:
        if not chunk:
            return
        if self.first_ms is None and (b"content_block_delta" in chunk
                                      or b"response.output_text.delta" in chunk
                                      or b"partial_image" in chunk
                                      or (self.provider in COMPAT and b'"content":"' in chunk)):
            self.first_ms = self._since()
            if self.trace_lane:
                self.trace.request_first(self.trace_lane)
        if self.trace_lane:
            self.trace.heard(self.trace_lane)
            self._phase_of(chunk)
        self.chunks.append(bytes(chunk))

    #: What a piece of a stream says the model is doing, the last of them winning: thinking,
    #: writing words, or writing a call to a tool. Anthropic's and OpenAI's words for each.
    _PHASES = ((b"thinking_delta", "thinking"), (b'"type":"thinking"', "thinking"),
               (b'"type":"redacted_thinking"', "thinking"), (b"response.reasoning", "thinking"),
               (b"text_delta", "writing"), (b"output_text.delta", "writing"),
               (b"input_json_delta", "calling"), (b'"type":"tool_use"', "calling"),
               (b'"type":"server_tool_use"', "calling"), (b"function_call_arguments", "calling"))

    def _phase_of(self, chunk: bytes) -> None:
        """Tell the turn's timeline when the model moves on to thinking, writing or a tool."""
        found, at = "", -1
        for marker, phase in self._PHASES:
            where = chunk.rfind(marker)
            if where > at:
                found, at = phase, where
        if found and found != self.phase:
            self.phase = found
            self.trace.request_phase(self.trace_lane, found)

    def end(self, exc: BaseException | None = None, *, stopped: bool = False) -> None:
        """The answer is over: read to the end, broken, or no longer read."""
        if self.done:
            return
        self.done = True
        with _flight_lock:
            _FLIGHT.pop(id(self), None)
        self.finished = time.time()
        self.duration_ms = self._since()
        if isinstance(exc, (asyncio.CancelledError, GeneratorExit)) or (exc is None and stopped):
            self.outcome = "stopped"
        elif exc is not None:
            self.outcome = "broken"
            self.problem = f"{type(exc).__name__}: {exc}"[:2000]
        else:
            self.outcome = "ended"
        if self.trace_lane:
            self.trace.request_ended(self.trace_lane, self.outcome)
        WRITER.put(self._finish)

    def _since(self) -> int:
        return int((time.monotonic() - self.clock) * 1000)

    # --- in the writer's thread -------------------------------------------

    def _begin(self) -> None:
        from .models import LLMRequest

        picture = is_image_endpoint(self.endpoint) or self.provider == FAL
        if self.provider == FAL:
            body = _fal_request(self.body, self.endpoint)
            self.fal_said = {"resolution": str(body.get("resolution") or ""),
                             "num_images": body.get("num_images") or 1}
        elif picture:
            body = _image_request(self.body, self.content_type)
        else:
            try:
                body = json.loads(self.body) if self.body else {}
            except ValueError:
                body = {}
        if not isinstance(body, dict):
            body = {}
        # fal's model is the endpoint asked (fal-ai/veo3.1), a clip's as a picture's
        # (`_fal_request`), and the words are its prompt (`picture`, below).
        pieces = self.pieces
        if self.provider in COMPAT and not self.endpoint.rstrip("/").endswith(OTHER_ENDPOINTS):
            # Chat Completions: the system prompt is the conversation's first message, and the
            # level is `reasoning_effort` (`rouh/compat.py`).
            said = body.get("messages") if isinstance(body.get("messages"), list) else []
            system_text = "\n\n".join(str(m.get("content") or "") for m in said
                                       if isinstance(m, dict) and m.get("role") == "system")
            body["messages"] = [m for m in said if not (isinstance(m, dict) and m.get("role") == "system")]
            if system_text:
                body["instructions"] = system_text
            body["input"] = body.pop("messages")
            if body.get("reasoning_effort"):
                body["reasoning"] = {"effort": body.get("reasoning_effort")}
            if body.get("max_completion_tokens") is not None:
                body["max_output_tokens"] = body.pop("max_completion_tokens")
        # Voyage's body is OpenAI's shape: its texts are its `input`.
        openai = self.provider in (OPENAI, VOYAGE) + COMPAT
        # The same three parts under OpenAI's names: its instructions are the
        # system prompt and its input the conversation (`rouh/luna.py`). A
        # picture's words are its one message, and the rest of what it was
        # asked with its settings.
        system = _piece(pieces, "system", _log_safe(
            body.pop("instructions" if openai else "system", None), self.provider))
        tools = _piece(pieces, "tools", _log_safe(body.pop("tools", None), self.provider))
        messages = body.pop("input" if openai else "messages", None)
        if (picture or self.provider == FAL) and body.get("prompt") is not None:
            messages = str(body.pop("prompt"))
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        message_pieces = [_piece(pieces, "message", _log_safe(m, self.provider))
                          for m in (messages if isinstance(messages, list) else [])]

        thinking = body.get("thinking")
        thought = ""
        if isinstance(thinking, dict):
            thought = str(thinking.get("type") or "")
            if thinking.get("display"):
                thought += "/" + str(thinking["display"])
        output = body.get("output_config") if isinstance(body.get("output_config"), dict) else {}
        if openai:
            output = body.get("reasoning") if isinstance(body.get("reasoning"), dict) else {}
            thought = "reasoning" if output.get("effort") not in (None, "none") else ""
        user_id, org_id = self._whose()
        # The words only where they are kept (`rouh/lean.py`, Anatomy's "Model calls: their full words");
        # cost, tokens and time are written either way, for the budgets.
        from . import lean

        self.words = lean.keeps("model_words", org_id or None)
        # An incognito chat's requests keep their tokens, cost and time, and never their words.
        from . import incognito

        self.quiet = bool(self.about.get("private")) or incognito.quiet(str(self.about.get("session_id") or ""))
        if self.quiet:
            self.words = False
        # What was asked, short, for the cost page (`asked_of`): kept with the cost, not with the
        # words, so a Rouh that keeps no words still says what each call was. Never an incognito chat's.
        asked = {"quiet": True} if self.quiet else asked_of(messages, self.about.get("asked"))
        if not self.words:
            pieces.clear()
            system = tools = ""
            message_pieces = []
        purpose = str(self.about.get("purpose") or "")
        if not purpose and self.caller:
            purpose = os.path.splitext(os.path.basename(self.caller.split(":")[0]))[0]
        most = body.get("max_output_tokens" if openai else "max_tokens")
        try:
            max_tokens = int(most) if most is not None else None
        except (TypeError, ValueError):
            max_tokens = None
        self.fields = dict(
            started_at=self.started,
            org_id=org_id, user_id=user_id,
            session_id=str(self.about.get("session_id") or ""),
            turn_id=str(self.about.get("turn_id") or ""),
            purpose=purpose,
            subject=str(self.about.get("subject") or ""),
            source=str(self.about.get("source") or "")[:80],
            source_key=str(self.about.get("source_key") or "")[:300],
            caller=self.caller,
            provider=self.provider,
            endpoint=self.endpoint,
            model=str(body.get("model") or ""),
            stream=bool(body.get("stream")),
            max_tokens=max_tokens,
            effort=str(output.get("effort") or ""),
            thinking=thought,
            settings=_log_safe(body, self.provider),
            system_piece=system,
            tools_piece=tools,
            message_pieces=message_pieces,
            request_hash="" if self.about.get("private") else hashlib.sha256(self.body).hexdigest(),
            request_bytes=len(self.body),
            attempt=_number(self.about.get("attempt"), 1) + self.sdk_retry,
            asked=asked,
        )
        if not self.words:
            self.fields["settings"] = {}
        _keep(pieces)
        self.row = LLMRequest.objects.create(status="sent", **self.fields).pk

    def _finish(self) -> None:
        from . import costs
        from .models import LLMRequest

        raw = b"".join(self.chunks)
        if self.headers and raw:
            with contextlib.suppress(Exception):
                raw = httpx.Response(self.status or 200, headers=self.headers,
                                     stream=httpx.ByteStream(raw)).read()
        picture = is_image_endpoint(self.endpoint)
        if self.provider == FAL and (self.price is not None or is_fal_submit(raw)):
            # A submit to fal's queue (`rouh/fal.py`): priced by the caller, never by the answer.
            message, error = read_fal_submit(raw, self.status)
            if self.price is not None and not error:
                message["usage"] = {"priced_by": "rouh", "usd": self.price}
        elif self.provider == FAL:
            # A picture asked at once (`rouh/imaging_fal.py`): priced by the picture.
            message, error = read_fal_images(raw)
            if message.get("usage"):
                message["usage"].update(resolution=getattr(self, "fal_said", {}).get("resolution", ""))
        elif picture:
            message, error = read_openai_images(raw)
        elif self.provider == VOYAGE or (self.provider in (OPENAI, LOCAL)
                                         and self.endpoint.rstrip("/").endswith(OTHER_ENDPOINTS)):
            message, error = read_openai_other(raw)
        elif self.provider == OPENAI:
            message, error = read_openai_answer(raw)
        elif self.provider in COMPAT:
            message, error = read_chat_answer(raw)
        else:
            message, error = read_answer(raw)
        blocks = [b for b in message.get("content") or [] if isinstance(b, dict)]
        usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
        took = costs.tokens_of(usage)
        model = str(message.get("model") or self.fields.get("model") or "")
        cost = priced(usage, model, self.provider, self.endpoint)
        if cost is None and usage and any(took.values()):
            # A call that said what it used, on a model priced nowhere: said once a day.
            costs.note_unpriced(model)
        tools = usage.get("server_tool_use")
        tools = tools if isinstance(tools, dict) else {}

        # An OpenAI stream that ended before its last part never said how the answer ended: its first
        # part says "in_progress", which until 18 November 2026 was taken for the ending and the call
        # marked "ok" with no counts (task 182, step 182-05). It was stopped (`read_openai_answer`).
        unfinished = bool(message.get("unfinished"))
        if (self.status is not None and self.status >= 400) or error or self.outcome == "broken":
            status = "error"
        elif (self.outcome == "stopped" and not message.get("stop_reason")) or unfinished:
            status = "stopped"
        else:
            status = "ok"
        error = error or {}
        said = str(error.get("message") or "") or self.problem
        if not said and status == "error" and self.status:
            said = f"HTTP {self.status}"
        if said and self.about.get("private"):
            said = f"It failed ({self.status or "no answer"}). Its words are not kept."

        done = dict(
            finished_at=self.finished,
            status=status,
            http_status=self.status,
            request_id=self.request_id,
            message_id=str(message.get("id") or ""),
            served_model=str(message.get("model") or ""),
            stop_reason=str(message.get("stop_reason") or ""),
            error_type=str(error.get("type") or ""),
            error=said[:4000],
            text=(str(message.get("text") or "") if self.provider in (OPENAI, VOYAGE) + COMPAT else
                  "".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text")),
            reasoning=(str(message.get("reasoning") or "") if self.provider in (OPENAI, VOYAGE) + COMPAT else
                       "\n\n".join(str(b.get("thinking") or "") for b in blocks
                                    if b.get("type") == "thinking" and b.get("thinking"))),
            response=_log_safe(message, self.provider) if message else None,
            input_tokens=took["input"],
            output_tokens=took["output"],
            cache_read_tokens=took["cache_read"],
            cache_write_tokens=took["cache_write"],
            web_searches=(_number(message.get("web_searches"), 0) if self.provider in (OPENAI, VOYAGE) + COMPAT
                          else _number(tools.get("web_search_requests"), 0)),
            usage=usage,
            cost_usd=None if cost is None else Decimal(f"{cost:.6f}"),
            first_token_ms=self.first_ms,
            duration_ms=self.duration_ms,
        )
        done["answered"] = ({"quiet": True} if getattr(self, "quiet", False)
                            else answered_of(done["text"], blocks))
        if not getattr(self, "words", True):
            done.update(text="", reasoning="", response=None)
        if self.trace_lane:
            self.trace.request_counted(self.trace_lane, tokens_in=took["input"] + took["cache_write"],
                                       tokens_out=took["output"], cache_read=took["cache_read"],
                                       cache_write=took["cache_write"], cost=cost, row=self.row)
        if self.row is not None:
            LLMRequest.objects.filter(pk=self.row).update(**done)
        elif self.fields:
            # Its first write failed and this one may not: the request is
            # written down whole, late, rather than not at all.
            _keep(self.pieces)
            self.row = LLMRequest.objects.create(**self.fields, **done).pk
        # And the call it was part of, for which model succeeds: its use, model,
        # level, cost and time, and never its words (`rouh/modeloutcomes.py`).
        from . import modeloutcomes

        modeloutcomes.request_done(self.fields, done, self.row, use=self.use)
        if status == "error":
            # A provider's spending limit, told to the person once (`rouh/spend_limits.py`).
            from . import spend_limits

            spend_limits.seen(self.provider, self.status, done["error_type"], said)
        if (status == "stopped" and self.provider == OPENAI and not usage and done["message_id"]
                and self.row is not None):
            self._counts_later(done["message_id"])
        self._auth = ""

    # --- the counts of an answer Rouh stopped reading -----------------------

    #: How long OpenAI is left before it is asked for an answer's counts, and between the asks after:
    #: one minute after it was stopped, then five, then twenty.
    COUNTS_AFTER = (60.0, 240.0, 900.0)

    def _counts_later(self, response_id: str) -> None:
        """OpenAI puts an answer's token counts only in the last part of its stream, so an answer Rouh
        stopped reading has none (task 182, step 182-05). The response id is kept on the row
        (`message_id`); OpenAI is asked for that response later, and its usage, once there, is
        written onto the row with its price. A request sent with `store: false` is not kept by
        OpenAI and cannot be asked for: the row says so, and keeps its id."""
        settings = self.fields.get("settings") if isinstance(self.fields.get("settings"), dict) else {}
        stored = True
        with contextlib.suppress(Exception):
            body = json.loads(self.body) if self.body else {}
            stored = not (isinstance(body, dict) and body.get("store") is False)
        if not stored or settings.get("store") is False:
            _note_on_row(self.row, "OpenAI was asked not to keep this answer (store: false), so its "
                                   "token counts cannot be asked for; the response id is kept")
            return
        if not self._auth or "/responses" not in self._url:
            return
        base = self._url.split("/responses", 1)[0]
        _COUNTS.start(self.row, base, response_id, self._auth, self.provider, self.endpoint,
                      list(self.COUNTS_AFTER))

    def _whose(self) -> tuple[str, str]:
        user_id = str(self.about.get("user_id") or "")
        org_id = str(self.about.get("org_id") or "")
        if user_id:
            return user_id, org_id
        who = self.speaker
        if who is None:
            with contextlib.suppress(Exception):
                from .tenancy import Tenancy
                who = Tenancy().only_person()
        if who is None:
            return "", org_id
        return str(who.user_id or ""), org_id or str(who.org_id or "")


def _caller() -> str:
    """The function in Rouh that is sending this request: `rouh/brain.py:pump`."""
    frame = sys._getframe(2)
    while frame is not None:
        path = frame.f_code.co_filename
        if path.startswith(_HERE + os.sep) and os.path.abspath(path) != os.path.abspath(__file__):
            where = os.path.relpath(path, os.path.dirname(_HERE))
            return f"{where}:{frame.f_code.co_name}"
        frame = frame.f_back
    return ""
