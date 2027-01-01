"""The rows written before private reasoning was left out of the log, cleaned in batches."""
from __future__ import annotations

import json
import time

from django.db import connection, transaction

from .llmlog_context import OPENAI, PROVIDER
from .llmlog_requests import _dump, _log_safe


def _as_json(value):
    """A jsonb value as Python: decoded when the cursor handed it back as text."""
    if isinstance(value, (str, bytes, bytearray)):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def scrub_historical_reasoning(batch_size: int = 2000, pause: float = 0.1,
                               after_request_id: int = 0, after_piece_hash: str = "",
                               progress=None) -> dict[str, int]:
    """Idempotently remove private reasoning fields from stored log batches.

    Each read and its updates share one short transaction. The keyset cursor
    and idempotent rewrite make an interrupted run safe to restart from the
    beginning. New rows already use the safe writer above.
    """
    if not 1 <= batch_size <= 5000:
        raise ValueError("batch_size must be between 1 and 5000")
    if pause < 0 or pause > 60:
        raise ValueError("pause must be between 0 and 60 seconds")
    if after_request_id < 0:
        raise ValueError("after_request_id must not be negative")
    report = {"request_rows": 0, "request_bytes": 0,
              "piece_rows": 0, "piece_bytes": 0}
    scanned = {"requests": 0, "pieces": 0}

    def say(stage: str, cursor_value: str, batch: int):
        if progress:
            progress(stage, cursor_value, batch, dict(scanned), dict(report))

    last_id = after_request_id
    while True:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""SELECT id, provider, settings, response FROM llm_requests
                    WHERE id > %s ORDER BY id LIMIT %s""", (last_id, batch_size))
                rows = cursor.fetchall()
                for row_id, provider, settings, response in rows:
                    # Django's PostgreSQL backend hands jsonb back as text to a raw cursor, so
                    # it is read here; left as text, nothing in it was ever scrubbed.
                    settings, response = _as_json(settings), _as_json(response)
                    safe_settings = _log_safe(settings or {}, provider)
                    safe_response = _log_safe(response, provider) if response is not None else None
                    before = len(_dump([settings, response]).encode())
                    after = len(_dump([safe_settings, safe_response]).encode())
                    if before == after:
                        continue
                    cursor.execute("UPDATE llm_requests SET settings = %s::jsonb, "
                                   "response = %s::jsonb WHERE id = %s",
                                   (json.dumps(safe_settings, ensure_ascii=False),
                                    None if safe_response is None else
                                    json.dumps(safe_response, ensure_ascii=False), row_id))
                    report["request_rows"] += 1
                    report["request_bytes"] += before - after
        if not rows:
            break
        scanned["requests"] += len(rows)
        last_id = int(rows[-1][0])
        say("requests", str(last_id), len(rows))
        if pause:
            time.sleep(pause)

    last_hash = after_piece_hash
    while True:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("""SELECT hash, body FROM llm_pieces
                    WHERE hash > %s ORDER BY hash LIMIT %s""", (last_hash, batch_size))
                rows = cursor.fetchall()
                for digest, body in rows:
                    try:
                        original = json.loads(body)
                    except (TypeError, ValueError):
                        continue
                    safe = _log_safe(_log_safe(original, OPENAI), PROVIDER)
                    new_body = _dump(safe)
                    if new_body == body:
                        continue
                    report["piece_bytes"] += len(body.encode()) - len(new_body.encode())
                    cursor.execute("UPDATE llm_pieces SET body = %s, size = %s WHERE hash = %s",
                                   (new_body, len(new_body.encode()), digest))
                    report["piece_rows"] += 1
        if not rows:
            break
        scanned["pieces"] += len(rows)
        last_hash = rows[-1][0]
        say("pieces", last_hash, len(rows))
        if pause:
            time.sleep(pause)
    return report
