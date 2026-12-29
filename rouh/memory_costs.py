"""What each turn cost, written down as it ends and added up when somebody asks (`rouh/costs.py`).

`Costs` is one part of `memory.Memory`: its lock is that class's.
"""
from __future__ import annotations

import logging
import time

from django.db.models import Count, Sum
from django.db.models.functions import Coalesce

from .models.memory import Spend

log = logging.getLogger("rouh.memory")


class Costs:
    """The `spend` table."""

    # --- what it cost (rouh/costs.py) -------------------------------------

    def note_spend(self, session_id: str, summary: dict) -> None:
        """Write down what one turn cost. Never raises: it is a number on a
        screen, and a turn must not fail because it could not be counted."""
        try:
            with self._lock:
                Spend.objects.create(
                    ts=time.time(), session_id=session_id,
                    model=str(summary.get("model") or ""),
                    input_tokens=int(summary.get("input") or 0),
                    output_tokens=int(summary.get("output") or 0),
                    cache_read=int(summary.get("cache_read") or 0),
                    cache_write=int(summary.get("cache_write") or 0),
                    cost=summary.get("cost"),
                    calls=list(summary.get("calls") or []),
                    first_token_ms=summary.get("first_token_ms"),
                    first_text_ms=summary.get("first_text_ms"),
                    first_word_ms=summary.get("first_word_ms"),
                    tool_search=str(summary.get("tool_search") or ""),
                    tools_loaded=",".join(summary.get("tools_loaded") or []))
        except Exception:
            log.warning("a turn's cost could not be written down", exc_info=True)

    def spend(self, *, session_id: str = "", since: float = 0.0) -> dict:
        """What has been spent, added up.

        `session_id` narrows it to one chat and `since` to a stretch of time;
        neither narrows it by default, which is the whole-of-it answer.

        `priced` is how many of the turns had a price, so a person can tell
        "this cost nothing" from "nobody knows what this cost".
        """
        rows = Spend.objects.all()
        if session_id:
            rows = rows.filter(session_id=session_id)
        if since:
            rows = rows.filter(ts__gte=since)
        with self._lock:
            # Named with a prefix, because an aggregate may not share its name
            # with a column another aggregate in the same query reads.
            row = rows.aggregate(
                n_turns=Count("id"),
                n_input_tokens=Coalesce(Sum("input_tokens"), 0),
                n_output_tokens=Coalesce(Sum("output_tokens"), 0),
                n_cache_read=Coalesce(Sum("cache_read"), 0),
                n_cache_write=Coalesce(Sum("cache_write"), 0),
                n_cost=Coalesce(Sum("cost"), 0.0),
                n_priced=Count("cost"))
        out = {k: row["n_" + k] for k in ("turns", "input_tokens", "output_tokens", "cache_read",
                                          "cache_write", "cost", "priced")}
        out["turns"] = int(out["turns"])
        out["priced"] = int(out["priced"])
        for key in ("input_tokens", "output_tokens", "cache_read", "cache_write"):
            out[key] = int(out[key])
        out["cost"] = float(out["cost"] or 0.0)
        sent = out["input_tokens"] + out["cache_read"] + out["cache_write"]
        out["sent"] = sent
        out["cached"] = round(out["cache_read"] / sent, 3) if sent else 0.0
        return out
