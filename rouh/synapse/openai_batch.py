"""Memory's calls that can wait, asked through OpenAI's Batch API at half the price.

Petar, 20 December 2026 (task 182, step 182-34, cut D): "Dreaming and the self-test answers go through
OpenAI's Batch API, which costs half." A batch is answered within 24 hours, usually in minutes, so only
work nobody waits for goes this way: a night of dreaming (`dreaming.py`) and the self-test's answers
(`evalbench.py`). Live mail, chats and lookups never do.

- **The same request.** Each is the very body `ai.generate` sends at once (`ai.openai_body`), as one
  line of a JSONL file sent to `/v1/files`, and the batch asks `/v1/responses` for every line.
- **Written into the cost log.** A batch's answers never pass through the recording client, so each is
  written as a row of its own when the batch is read (`_row`): endpoint `ENDPOINT`, the batch's id in
  `request_id`, and `cost_usd` at `DISCOUNT` of the list price, so the stats screen and the spending limit
  count it like any other call. A line that failed is a row in error, at $0.
- **The spending limit** is asked before a batch goes out (`spending_limit.gate`), as for any call.
- **When a batch cannot finish** (failed, expired, cancelled, or not back in the time its caller gives it),
  what it did answer is kept and the rest is answered at once by the caller, at the full price: a night
  is never lost to the batch road.

`Lane` gathers the calls of many threads into one batch, for work whose calls are deep inside code that
asks one at a time (the self-test's `recall.run`): a thread in the lane that asks blocks, and the batch goes
out the moment every thread in the lane is waiting on it (or after `FLUSH_AFTER`), then each gets its own
answer.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from decimal import Decimal

log = logging.getLogger("rouh.synapse.openai_batch")

#: What a batched call costs against the same call sent at once (OpenAI's Batch API: half).
DISCOUNT = 0.5
#: Where a batched call is written in the cost log.
ENDPOINT = "/v1/batches"
#: How long a batch has to answer, as OpenAI takes it.
WINDOW = "24h"
#: How often a running batch is looked at, in seconds.
POLL_S = 20.0
#: A batch's states that end it.
DONE = ("completed", "failed", "expired", "cancelled")
#: The most lines one batch holds (OpenAI's limit is 50,000; a night of dreaming is about 400).
MOST_LINES = 5000


class Request:
    """One structured answer to be asked in a batch: what `ai.generate` would have sent, and what its
    row in the cost log says it was for (`said`: purpose, subject, org_id, user_id, source, source_key)."""

    def __init__(self, *, model: str, instructions: str, text: str, schema: dict, name: str, effort: str,
                 max_tokens: int, cache_key: str = "", said: dict | None = None, key: str = "") -> None:
        self.key = key or uuid.uuid4().hex
        self.model, self.instructions, self.text, self.schema = model, instructions, text, schema
        self.name, self.effort, self.max_tokens, self.cache_key = name, effort, int(max_tokens), cache_key
        self.said = dict(said or {})

    def body(self) -> dict:
        from . import ai

        return ai.openai_body(self.model, self.instructions, self.text, self.schema, self.name, self.effort,
                              self.max_tokens, self.cache_key)


class Answer(dict):
    """One line's answer: `ok`, `parsed`, `usage`, `served`, `cost`, `error`."""


def usable(model: str) -> bool:
    """Whether a model's call can go through OpenAI's Batch API here: an OpenAI model, with a key."""
    from . import ai

    m = str(model or "")
    return bool(m) and ai.backend_of(m) == "openai" and not ai.is_claude(m) \
        and not m.startswith(("gemini-", "grok-")) and ai.have_key()


def _client():
    from . import ai

    return ai._openai()


async def _gate(org: str, purpose: str) -> str | None:
    try:
        from rouh import spending_limit

        return await spending_limit.gate(org, b"", purpose)
    except Exception:  # noqa: BLE001 - as for any call: never the reason one is not made
        log.exception("the spending limit could not be checked before a batch")
        return None


def submit(reqs: list[Request], *, org: str, purpose: str) -> str:
    """Send the requests as one batch. Returns its id. Raises when it cannot go out (the spending limit,
    no key, OpenAI refused it)."""
    from . import ai

    if not reqs:
        raise ValueError("an empty batch")
    if len(reqs) > MOST_LINES:
        raise ValueError(f"a batch of {len(reqs)} lines, over {MOST_LINES}")

    async def go() -> str:
        refused = await _gate(org, purpose)
        if refused:
            raise RuntimeError(refused)
        lines = "\n".join(json.dumps({"custom_id": r.key, "method": "POST", "url": "/v1/responses",
                                      "body": r.body()}, ensure_ascii=False) for r in reqs)
        client = _client()
        f = await client.files.create(file=("memory-batch.jsonl", lines.encode("utf-8")), purpose="batch")
        b = await client.batches.create(input_file_id=f.id, endpoint="/v1/responses", completion_window=WINDOW,
                                        metadata={"rouh": purpose[:500], "lines": str(len(reqs))})
        return str(b.id)

    got = ai.run(go(), 180.0)
    log.info("a batch of %d %s calls went out: %s", len(reqs), purpose, got)
    return got


def look(batch_id: str) -> dict:
    """The batch as OpenAI has it now: status, output and error files, counts."""
    from . import ai

    async def go():
        b = await _client().batches.retrieve(batch_id)
        return b.model_dump() if hasattr(b, "model_dump") else dict(b)

    return ai.run(go(), 120.0)


def cancel(batch_id: str) -> None:
    from . import ai

    async def go():
        await _client().batches.cancel(batch_id)

    try:
        ai.run(go(), 120.0)
    except Exception:  # noqa: BLE001 - what it answered is still read
        log.warning("batch %s could not be cancelled", batch_id, exc_info=True)


def _file_lines(file_id: str) -> list[dict]:
    from . import ai

    if not file_id:
        return []

    async def go() -> str:
        got = await _client().files.content(file_id)
        return got.text if hasattr(got, "text") else bytes(got.read()).decode("utf-8")

    out = []
    for line in (ai.run(go(), 300.0) or "").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def _words_of(body: dict) -> str:
    """The answer's text, from a Responses API body as JSON (the SDK's `output_text`)."""
    if body.get("output_text"):
        return str(body["output_text"])
    out = []
    for item in body.get("output") or []:
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    out.append(part.get("text") or "")
    return "".join(out)


def _row(req: Request, ans: Answer, *, batch_id: str, began: float, ended: float) -> None:
    """One batched call written into the cost log (`llm_requests`), at `DISCOUNT` of its list price.
    Never raises."""
    try:
        from rouh import llmlog
        from rouh.models import LLMRequest

        said = {**llmlog.current(), **{k: v for k, v in req.said.items() if v}}
        u = ans.get("usage") or {}
        LLMRequest.objects.create(
            started_at=began, finished_at=ended,
            org_id=str(said.get("org_id") or "")[:80], user_id=str(said.get("user_id") or "")[:80],
            purpose=str(said.get("purpose") or "")[:120], subject=str(said.get("subject") or "")[:300],
            source=str(said.get("source") or "")[:80], source_key=str(said.get("source_key") or "")[:300],
            caller="rouh/synapse/openai_batch.py:read", provider="openai", endpoint=ENDPOINT, model=req.model,
            max_tokens=req.max_tokens, effort=str(req.effort or ""),
            status="ok" if ans.get("ok") else "error", http_status=ans.get("http_status"),
            request_id=batch_id, message_id=str(ans.get("response_id") or ""),
            served_model=str(ans.get("served") or req.model), error_type="" if ans.get("ok") else "batch",
            error=str(ans.get("error") or "")[:2000], text=str(ans.get("words") or "")[:llmlog.ANSWER_MAX],
            input_tokens=int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0),
            output_tokens=int(u.get("output_tokens") or 0), cache_read_tokens=int(u.get("cache_read_input_tokens") or 0),
            usage={**u, "batch": batch_id, "discount": DISCOUNT, "list_usd": round(float(ans.get("list_usd") or 0), 8)},
            # A failed line costs nothing; an answer on a model priced nowhere is left unpriced, for `llmlog.reprice`.
            cost_usd=None if ans.get("cost") is None else Decimal(f"{float(ans['cost']):.8f}"),
            duration_ms=int((ended - began) * 1000))
    except Exception:  # noqa: BLE001 - the log is never why an answer is lost
        log.warning("a batched call could not be written into the cost log", exc_info=True)


def read(batch: dict, reqs: list[Request], *, began: float) -> dict[str, Answer]:
    """Every answered or failed line of a batch that has ended, by its request's key, each written into the
    cost log. A line the batch never reached is not in it."""
    from . import ai

    by_key = {r.key: r for r in reqs}
    ended = float(batch.get("completed_at") or batch.get("failed_at") or batch.get("expired_at")
                  or batch.get("cancelled_at") or time.time())
    out: dict[str, Answer] = {}
    for line in _file_lines(str(batch.get("output_file_id") or "")) + _file_lines(str(batch.get("error_file_id") or "")):
        key = str(line.get("custom_id") or "")
        req = by_key.get(key)
        if req is None or key in out:
            continue
        resp = line.get("response") or {}
        body = resp.get("body") or {}
        status = resp.get("status_code")
        ans = Answer(http_status=status, response_id=str(body.get("id") or ""))
        if line.get("error") or not isinstance(status, int) or status >= 400 or body.get("status") == "failed":
            err = line.get("error") or body.get("error") or {"message": f"HTTP {status}"}
            ans.update(ok=False, error=str(err.get("message") if isinstance(err, dict) else err)[:500], cost=0.0,
                       usage=ai._usage_of(body.get("usage")) if body.get("usage") else {})
        else:
            words = _words_of(body)
            usage = ai._usage_of(body.get("usage"))
            from rouh import costs

            listed = costs.request_cost(usage, req.model) if usage else None
            try:
                parsed = json.loads(words) if words else {}
            except ValueError:
                parsed = {}
            ans.update(ok=bool(parsed) or body.get("status") == "completed", parsed=parsed if isinstance(parsed, dict) else {},
                       usage=usage, served=str(body.get("model") or req.model), words=words,
                       list_usd=listed, cost=None if listed is None else float(listed) * DISCOUNT)
            if body.get("status") == "incomplete":
                ans["ok"] = bool(parsed)
                ans["error"] = f"incomplete: {(body.get('incomplete_details') or {}).get('reason') or 'no reason'}"
        out[key] = ans
        _row(req, ans, batch_id=str(batch.get("id") or ""), began=began, ended=ended)
    return out


def ask_many(reqs: list[Request], *, org: str, purpose: str, batch_id: str = "", began: float | None = None,
             on_submitted=None, beat=None, give_up_after: float | None = None, stop=None) -> tuple[dict, str, str]:
    """Ask every request in one batch and wait for it: `(answers by key, the batch's id, how it ended)`.

    `batch_id` carries on with a batch already sent (a night picked up after a restart) rather than sending
    and paying again; `on_submitted(batch_id, began)` is told the new one's id the moment it is sent. `beat()`
    is called on every look, `stop()` ends the wait early (the batch is cancelled), and after `give_up_after`
    seconds the batch is cancelled too. Whatever the batch answered is in the answers; a request not in them is
    the caller's to ask at once. Raises only when the batch could not be sent at all."""
    began = float(began or time.time())
    if not batch_id:
        batch_id = submit(reqs, org=org, purpose=purpose)
        if on_submitted:
            on_submitted(batch_id, began)
    batch: dict = {}
    ended = ""
    while True:
        try:
            batch = look(batch_id)
        except Exception as exc:  # noqa: BLE001 - looked at again; OpenAI keeps the batch either way
            log.warning("batch %s could not be looked at: %s", batch_id, exc)
            batch = batch or {"id": batch_id, "status": "unknown"}
        status = str(batch.get("status") or "")
        if status in DONE:
            ended = status
            break
        if beat:
            beat(batch)
        too_long = give_up_after is not None and time.time() - began > give_up_after
        if too_long or (stop and stop()):
            ended = "gave up" if too_long else "stopped"
            cancel(batch_id)
            # Cancelling takes up to minutes; what it answered by then is in its output file.
            for _ in range(30):
                time.sleep(POLL_S / 2)
                try:
                    batch = look(batch_id)
                except Exception:  # noqa: BLE001
                    continue
                if str(batch.get("status") or "") in DONE:
                    break
            break
        time.sleep(POLL_S)
    answers = read(batch, reqs, began=began) if batch.get("output_file_id") or batch.get("error_file_id") else {}
    log.info("batch %s %s: %d of %d answered", batch_id, ended, sum(1 for a in answers.values() if a.get("ok")), len(reqs))
    return answers, batch_id, ended


# --- a lane: many threads' calls gathered into one batch -------------------------------------------------

#: A lane sends what it has once its oldest waiting call has waited this long, in seconds, even when not every
#: thread in it is waiting (one may be held up by something other than a model).
FLUSH_AFTER = 45.0

_here = threading.local()


class Lane:
    """Calls of `purposes` from threads inside the lane, gathered into batches (module docstring).

    After the first batch that does not finish in `give_up_after` seconds, the lane stops batching and every
    later call is answered at once, so a slow day at OpenAI costs time once, never a whole night."""

    def __init__(self, purposes: tuple, *, org: str, label: str, give_up_after: float = 45 * 60) -> None:
        self.purposes, self.org, self.label, self.give_up_after = tuple(purposes), str(org or ""), label, give_up_after
        self._cond = threading.Condition()
        self._active = 0
        self._pending: list = []          # (Request, slot)
        self._oldest = 0.0
        self.off = ""                     # why the lane stopped batching, once it has
        self.batches: list[dict] = []     # each batch: id, lines, answered, ended
        self._timer = threading.Thread(target=self._tick, name="synapse-batch-lane", daemon=True)
        self._closed = False
        self._timer.start()

    # Each thread that does the lane's work goes in and out.
    def __enter__(self) -> "Lane":
        with self._cond:
            self._active += 1
        _here.lane = self
        return self

    def __exit__(self, *exc) -> None:
        _here.lane = None
        with self._cond:
            self._active -= 1
            self._maybe_send()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def takes(self, purpose: str, model: str) -> bool:
        return not self.off and purpose in self.purposes and usable(model)

    def ask(self, req: Request) -> Answer | None:
        """Block until this request's batch is read: its answer, or None to ask it at once."""
        slot: dict = {}
        with self._cond:
            if self.off:
                return None
            if not self._pending:
                self._oldest = time.time()
            self._pending.append((req, slot))
            self._maybe_send()
            while "answer" not in slot:
                self._cond.wait(5.0)
        return slot["answer"]

    def _maybe_send(self, force: bool = False) -> None:
        # Held under the lock. Every thread in the lane is waiting, or the oldest call has waited long enough.
        if not self._pending:
            return
        if not force and len(self._pending) < self._active and time.time() - self._oldest < FLUSH_AFTER:
            return
        took, self._pending = self._pending, []
        threading.Thread(target=self._send, args=(took,), name="synapse-batch-send", daemon=True).start()

    def _tick(self) -> None:
        while True:
            with self._cond:
                if self._closed:
                    return
                if self._pending and time.time() - self._oldest >= FLUSH_AFTER:
                    self._maybe_send(force=True)
                self._cond.wait(5.0)

    def _send(self, took: list) -> None:
        reqs = [r for r, _ in took]
        answers: dict = {}
        ended, batch_id = "", ""
        try:
            answers, batch_id, ended = ask_many(reqs, org=self.org, purpose=self.label,
                                                give_up_after=self.give_up_after)
        except Exception as exc:  # noqa: BLE001 - asked at once instead
            ended = f"not sent: {type(exc).__name__}: {str(exc)[:200]}"
            log.warning("%s: a batch of %d could not go out (%s); they are asked at once", self.label, len(reqs), ended)
        self.batches.append({"id": batch_id, "lines": len(reqs), "answered": sum(1 for a in answers.values() if a.get("ok")),
                             "ended": ended})
        with self._cond:
            if ended != "completed" and not self.off:
                self.off = f"a batch {ended}"
            for r, slot in took:
                a = answers.get(r.key)
                slot["answer"] = a if a is not None and a.get("ok") else None
            self._cond.notify_all()


def lane_for(purpose: str, model: str) -> Lane | None:
    """The lane this thread's call goes into, or None to ask it at once."""
    lane = getattr(_here, "lane", None)
    return lane if lane is not None and lane.takes(purpose, model) else None


def generate_in(lane: Lane, *, model: str, instructions: str, text: str, schema: dict, name: str, purpose: str,
                trace, items, effort: str, max_tokens: int, owner: dict | None, cache_key: str) -> dict | None:
    """`ai.generate`'s answer through the lane's batch, written on the trace like any call; None when the
    batch did not answer it, for the caller to ask it at once."""
    from . import ai, feeds

    owner = owner or {}
    from rouh import llmlog

    here = llmlog.current()
    said = {"purpose": f"synapse_{purpose}",
            "subject": f"synapse/{trace.dataset_id}/{trace.id}" if trace is not None and getattr(trace, "id", None) else "synapse",
            "user_id": str(owner.get("user_id") or ""), "org_id": str(owner.get("org_id") or ""),
            "source": here.get("source") or feeds.of_purpose(purpose) or "", "source_key": here.get("source_key") or ""}
    began = time.time()
    got = lane.ask(Request(model=model, instructions=instructions, text=text, schema=schema, name=name,
                           effort=effort, max_tokens=max_tokens, cache_key=cache_key, said=said))
    if got is None:
        return None
    usage, served, cost = got.get("usage") or {}, got.get("served") or model, float(got.get("cost") or 0.0)
    ms = int((time.time() - began) * 1000)
    if trace is not None:
        trace.call(kind="generate", purpose=purpose, backend="openai_batch", model=model, version=served, ms=ms,
                   tokens_in=usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
                   tokens_out=usage.get("output_tokens", 0), cost=cost, items=items)
    return {**dict(got.get("parsed") or {}), "_model": served, "_ms": ms, "_cost": cost, "_usage": usage}


__all__ = ["Request", "Answer", "Lane", "ask_many", "submit", "look", "read", "cancel", "lane_for", "generate_in",
           "usable", "DISCOUNT", "ENDPOINT"]
