"""The week check of the tiered built-in rules: the week since they were applied against the week before.

Task 182, the check after step 182-25 (2 December 2026). The rules went into three tiers on 25 November 2026;
Petar asked for a week later "Compare the week since with the week before, from Rouh's live database". A job
never reaches the database, and a scheduled job does not get ``database_read``, so this is the read the core
runs for it (`core_commands`, ``rule_tiers_week``; ``manage.py rule_tiers week``). It only reads, takes no
argument from the job, and sends back totals plus a few flagged turns cut short.

What it measures, for chat messages (``llm_requests`` with purpose ``turn`` on Anthropic):

- the cached instructions: the size of each call's ``system_piece`` in ``llm_pieces``;
- per call and per message: cache read and cache write tokens and cost, split cold (the call wrote more to the
  cache than it read from it) and warm;
- from ``rule_tier_turn`` since: messages with flags (a topic touched with none of its rules loaded), by topic,
  and the newest flagged turns with the person's words and the answer, so a reader can judge them.
"""
from __future__ import annotations

import json
import time
from collections import Counter

DAY = 86_400.0
#: Flagged turns sent back to be read, and how much of each side.
SAMPLES = 12
CUT = 360


def _text(content) -> str:
    """The words of a stored message: plain text, or the text blocks of Anthropic content."""
    try:
        got = json.loads(content) if isinstance(content, str) else content
    except (TypeError, ValueError):
        return str(content or "")
    if isinstance(got, str):
        return got
    if isinstance(got, list):
        return " ".join(str(b.get("text") or "") for b in got if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _short(s: str) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= CUT else s[:CUT - 1] + "…"


def _calls(cur, start: float, end: float) -> dict:
    cur.execute("""
        WITH c AS (
          SELECT r.turn_id, r.model, r.started_at, r.cache_read_tokens AS rd, r.cache_write_tokens AS wr,
                 r.input_tokens AS inp, r.output_tokens AS outp, COALESCE(r.cost_usd, 0) AS cost,
                 COALESCE(p.size, 0) AS sys_size, r.system_piece,
                 CASE WHEN r.cache_read_tokens < r.cache_write_tokens THEN 1 ELSE 0 END AS cold,
                 ROW_NUMBER() OVER (PARTITION BY r.turn_id ORDER BY r.started_at) AS n
          FROM llm_requests r LEFT JOIN llm_pieces p ON p.hash = r.system_piece
          WHERE r.purpose = 'turn' AND r.provider = 'anthropic' AND r.started_at >= %s AND r.started_at < %s
            AND (r.input_tokens + r.cache_read_tokens + r.cache_write_tokens) > 0)
        SELECT cold, COUNT(*), AVG(rd), AVG(wr), AVG(inp), AVG(outp), AVG(cost), SUM(cost), AVG(sys_size),
               COUNT(DISTINCT system_piece), COUNT(DISTINCT turn_id)
        FROM c GROUP BY cold""", [start, end])
    calls = {}
    for cold, n, rd, wr, inp, outp, cost, total, size, pieces, turns in cur.fetchall():
        calls["cold" if cold else "warm"] = {
            "calls": n, "messages": turns, "cache_read": round(float(rd or 0)), "cache_write": round(float(wr or 0)),
            "input": round(float(inp or 0)), "output": round(float(outp or 0)),
            "cost_per_call": round(float(cost or 0), 4), "cost": round(float(total or 0), 2),
            "system_chars": round(float(size or 0)), "system_pieces": pieces}
    # One message = one turn: its calls summed, called cold when its first call was.
    cur.execute("""
        WITH c AS (
          SELECT r.turn_id, r.cache_read_tokens AS rd, r.cache_write_tokens AS wr, COALESCE(r.cost_usd, 0) AS cost,
                 ROW_NUMBER() OVER (PARTITION BY r.turn_id ORDER BY r.started_at) AS n,
                 CASE WHEN r.cache_read_tokens < r.cache_write_tokens THEN 1 ELSE 0 END AS cold
          FROM llm_requests r
          WHERE r.purpose = 'turn' AND r.provider = 'anthropic' AND r.started_at >= %s AND r.started_at < %s
            AND r.turn_id <> '' AND (r.input_tokens + r.cache_read_tokens + r.cache_write_tokens) > 0),
        t AS (
          SELECT turn_id, MAX(CASE WHEN n = 1 THEN cold ELSE 0 END) AS cold, COUNT(*) AS calls,
                 SUM(rd) AS rd, SUM(wr) AS wr, SUM(cost) AS cost
          FROM c GROUP BY turn_id)
        SELECT cold, COUNT(*), AVG(calls), AVG(rd), AVG(wr), AVG(cost), SUM(cost) FROM t GROUP BY cold""",
                [start, end])
    messages = {}
    for cold, n, calls_n, rd, wr, cost, total in cur.fetchall():
        messages["cold" if cold else "warm"] = {
            "messages": n, "calls_each": round(float(calls_n or 0), 1), "cache_read": round(float(rd or 0)),
            "cache_write": round(float(wr or 0)), "cost_each": round(float(cost or 0), 4),
            "cost": round(float(total or 0), 2)}
    cur.execute("""
        SELECT r.model, COUNT(*), AVG(COALESCE(p.size, 0)), SUM(COALESCE(r.cost_usd, 0))
        FROM llm_requests r LEFT JOIN llm_pieces p ON p.hash = r.system_piece
        WHERE r.purpose = 'turn' AND r.provider = 'anthropic' AND r.started_at >= %s AND r.started_at < %s
        GROUP BY r.model ORDER BY COUNT(*) DESC""", [start, end])
    models = [{"model": m, "calls": n, "system_chars": round(float(s or 0)), "cost": round(float(c or 0), 2)}
              for m, n, s, c in cur.fetchall()]
    return {"from": start, "to": end, "days": round((end - start) / DAY, 2), "calls": calls,
            "messages": messages, "models": models}


def _flags(cur, start: float, end: float) -> dict:
    from .models.llmlog import TurnTiers

    rows = list(TurnTiers.objects.filter(at__gte=start, at__lt=end).order_by("at").values(
        "turn_id", "chat_id", "at", "topics", "tier3", "tier3_chars", "tier2", "touched", "flags"))
    flagged = [r for r in rows if r["flags"]]
    by_topic = Counter(t for r in flagged for t in r["flags"])
    spotted = Counter(t for r in rows for t in (r["topics"] or []))
    touched = Counter(t for r in rows for t in (r["touched"] or []))
    told = Counter(str(x.get("key") if isinstance(x, dict) else x) for r in rows for x in (r["tier3"] or []))
    samples = []
    for r in reversed(flagged[-SAMPLES:]):
        asked = answer = ""
        cur.execute("SELECT m.content FROM turn_records t JOIN messages m ON m.id = t.message_id "
                    "WHERE t.turn_id = %s", [r["turn_id"]])
        got = cur.fetchone()
        if got:
            asked = _text(got[0])
        cur.execute("SELECT id, text FROM llm_requests WHERE turn_id = %s AND purpose = 'turn' AND text <> '' "
                    "ORDER BY started_at DESC LIMIT 1", [r["turn_id"]])
        got = cur.fetchone()
        request = None
        if got:
            request, answer = got
        samples.append({"turn_id": r["turn_id"], "request": request,
                        "at": time.strftime("%Y-%m-%d %H:%M", time.gmtime(r["at"])) + " UTC",
                        "flags": r["flags"], "topics": r["topics"], "tier2": r["tier2"], "touched": r["touched"],
                        "asked": _short(asked), "answer": _short(answer)})
    chars = [r["tier3_chars"] for r in rows if r["tier3_chars"]]
    return {"messages": len(rows), "flagged": len(flagged), "flags_by_topic": dict(by_topic.most_common()),
            "topics_spotted": dict(spotted.most_common()), "topics_touched": dict(touched.most_common()),
            "tier3_told": dict(told.most_common()), "tier3_messages": len(chars),
            "tier3_chars_avg": round(sum(chars) / len(chars)) if chars else 0, "flagged_turns": samples}


def report(now: float | None = None) -> dict:
    """The week since the tiers were applied, and the week before it."""
    from django.db import connection

    from . import rule_tiers

    state = rule_tiers.status()
    at = float(state.get("at") or 0)
    if not at:
        return {"applied": state.get("applied"), "said": "The tiered rules are not applied here, so there is no week to compare."}
    now = float(now or time.time())
    end = min(now, at + 7 * DAY)
    with connection.cursor() as cur:
        before = _calls(cur, at - (end - at), at)
        after = _calls(cur, at, end)
        flags = _flags(cur, at, end)
    return {"applied": state.get("applied"), "at": at,
            "at_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime(at)) + " UTC",
            "before": before, "after": after, "flags": flags,
            "cold_is": "a call that wrote more to the cache than it read from it; a message is cold when its first call is"}
