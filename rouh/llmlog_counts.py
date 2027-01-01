"""The token counts of an OpenAI answer Rouh stopped reading, asked for later and written onto its row."""
from __future__ import annotations

import contextlib
import logging
import threading
import time
from decimal import Decimal

import httpx

from .llmlog_answers import _openai_message
from .llmlog_prices import priced

log = logging.getLogger("rouh.llmlog")


def _note_on_row(row: int | None, words: str) -> None:
    from .models import LLMRequest

    if row is None:
        return
    with contextlib.suppress(Exception):
        LLMRequest.objects.filter(pk=row, error="").update(error=words[:4000])


class _Counts:
    """Asks OpenAI, a while after an answer was stopped, for that answer's token counts, on one thread
    of its own; each row is asked about at most a few times, and then left with its response id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: list[tuple[float, int, str, str, str, str, str, list[float]]] = []
        self._thread: threading.Thread | None = None
        self._wake = threading.Event()

    def start(self, row: int, base: str, response_id: str, auth: str, provider: str, endpoint: str,
              after: list[float]) -> None:
        if not after:
            return
        with self._lock:
            self._jobs.append((time.time() + after[0], row, base, response_id, auth, provider, endpoint,
                               after[1:]))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="rouh-llmlog-counts", daemon=True)
                self._thread.start()
        self._wake.set()

    def _run(self) -> None:
        while True:
            with self._lock:
                now = time.time()
                due = [j for j in self._jobs if j[0] <= now]
                self._jobs = [j for j in self._jobs if j[0] > now]
                soonest = min((j[0] for j in self._jobs), default=now + 3600) - now
            for job in due:
                try:
                    again = self._ask(*job[1:7])
                except Exception:  # noqa: BLE001 - only tidiness; never anybody's problem
                    log.warning("OpenAI could not be asked for the counts of a stopped answer", exc_info=True)
                    again = True
                rest = job[7]
                if again and rest:
                    with self._lock:
                        self._jobs.append((job[0] + rest[0], *job[1:7], rest[1:]))
                elif again:
                    _note_on_row(job[1], "Rouh stopped reading before OpenAI's last part, which carries the "
                                         "token counts, and OpenAI did not give them when asked later; the "
                                         "response id is kept")
            self._wake.wait(max(1.0, min(soonest, 3600)))
            self._wake.clear()

    def _ask(self, row: int, base: str, response_id: str, auth: str, provider: str, endpoint: str) -> bool:
        """True when it is worth asking again later."""
        from .models import LLMRequest

        with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0)) as http:
            got = http.get(f"{base}/responses/{response_id}", headers={"authorization": auth})
        if got.status_code == 404:
            _note_on_row(row, "OpenAI no longer has this answer, so its token counts cannot be asked for; "
                              "the response id is kept")
            return False
        if got.status_code >= 400:
            return True
        body = got.json() if got.content else {}
        if not isinstance(body, dict):
            return True
        message = _openai_message(body, "")
        usage = message.get("usage") or {}
        if not usage:
            return str(body.get("status") or "") in ("in_progress", "queued", "")
        from . import costs

        took = costs.tokens_of(usage)
        model = str(message.get("model") or "")
        cost = priced(usage, model, provider, endpoint)
        fields = dict(input_tokens=took["input"], output_tokens=took["output"],
                      cache_read_tokens=took["cache_read"], cache_write_tokens=took["cache_write"],
                      usage=usage, cost_usd=None if cost is None else Decimal(f"{cost:.6f}"),
                      error="The token counts were asked of OpenAI after Rouh stopped reading")
        if model:
            fields["served_model"] = model
        LLMRequest.objects.filter(pk=row).update(**fields)
        log.info("the counts of stopped OpenAI answer %s came later: %s tokens out, $%s", response_id,
                 took["output"], "?" if cost is None else f"{cost:.4f}")
        return False


_COUNTS = _Counts()
