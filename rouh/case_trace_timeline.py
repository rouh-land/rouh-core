"""An email case's Step by step table: what each step was given, decided and put out, as kept.

`timeline` reads the case's trace rows (`mail_case_traces`) alone and rebuilds nothing. Used by
`rouh/case_trace_collect.py`.
"""
from __future__ import annotations

from . import case_history as old
from .case_trace_words import MODES

#: Who does each kind of step, when the row itself does not say.
_WHO = {"route": "Rouh's code", "route_first": "Rouh's code", "files": "Rouh's code",
        "ledger": "Rouh's code", "decided": "You", "merged": "Rouh's code",
        "sent": "Rouh's code", "trouble": "Rouh's code", "word_check": "Word check"}

#: What each kind of kept row is called in the table.
_STEP_NAMES = {"reply_check": "Reply check", "status_check": "Reply status check",
               "word_review": "Word review", "route_first": "Route, first pass",
               "route": "Route", "files": "Files for the reply", "trouble": "Trouble",
               "sent": "Sent", "word_check": "Word check on the message",
               "ledger": "The ledger, ask by ask", "decided": "Your choices",
               "merged": "The same request again",
               "authorised": "What code allowed, ask by ask", "authority": "A call, checked"}

#: The purposes of the model calls that are checks, not a case's own turns.
_CHECKS = ("reply_check", "reply_status", old.REVIEW_PURPOSE)


def _model_at(turns: list, at: float, purposes=(), *, before: float = 1200) -> str:
    """The model of the request log's turn that ran just before `at`: of these purposes, or
    with none named, one of the case's own turns (not a check)."""
    got = [t for t in turns if (t.get("purpose") in purposes if purposes else
                                t.get("purpose") not in _CHECKS)
           and t["started"] <= at + 1 and at - t["started"] <= before]
    return max(got, key=lambda t: t["started"])["model"] if got else ""


def _decided_of_report(report: dict) -> dict:
    """What a report decided, in its own fields: the verdict and what it said came of it."""
    keep = ("outcome", "verified", "summary", "needs", "asks", "risks", "blocker")
    return {k: report[k] for k in keep if report.get(k) not in (None, "", [])}


def _word_check_rows(trail: list) -> dict:
    """The word check's matched words in one route's trail, by risk: {risk: [words]}."""
    out: dict = {}
    for t in trail or []:
        key = str(t.get("rule") or "")
        if key.startswith(("ask:", "risk:")) and "words in the email" in (t.get("where") or []):
            out[key.split(":", 1)[1]] = list(t.get("words") or [])
    return out


def timeline(traces: list, turns: list = ()) -> list[dict]:
    """Every step a case kept, in order, one row each: {at, who, step, given, decided, raw}.

    Petar, 11 October 2026: the case page shows, verbatim, what each step was
    given, what it decided and what it put out - the model's case_report input as
    it called the tool, the reply check's and the status check's answers, the word
    check's matched words and the word review's verdict, the route rule by rule -
    read from `mail_case_traces` alone, never rebuilt. A turn is one row with the
    report it made; a report with no turn kept is a row of its own.
    """
    rows: list[dict] = []
    traces = sorted(traces or [], key=lambda t: t["at"])
    turn_rows = [t for t in traces if t["kind"] == "turn"]
    used: set[int] = set()
    for t in traces:
        kind, data, at = t["kind"], t.get("data") or {}, float(t["at"] or 0)
        mode = t.get("mode") or ""
        if kind == "turn":
            nxt = next((u["at"] for u in turn_rows if u["at"] > t["at"]), float("inf"))
            rep = next((r for r in traces if r["kind"] == "report" and r.get("mode") == mode
                        and t["at"] - 1 <= r["at"] < nxt and id(r) not in used), None)
            if rep is not None:
                used.add(id(rep))
            report = ((rep or {}).get("data") or {}).get("report") or {}
            name = MODES.get(mode, (mode or "Turn", ""))[0]
            rows.append({
                "at": at, "step": f"{name}" + (f" (try {t.get('attempt')})"
                                               if (t.get("attempt") or 0) > 1 else ""),
                "who": _model_at(turns, float((rep or t)["at"])) or "Rouh's reading",
                "given": data.get("brief") or "",
                "decided": _decided_of_report(report) if report else
                "It never called case_report.",
                "raw": ((rep or {}).get("data") or {}).get("raw") or report or ""})
            continue
        if kind == "report":
            if id(t) in used:
                continue
            report = data.get("report") or {}
            rows.append({"at": at, "step": MODES.get(mode, (mode, ""))[0] + " report",
                         "who": _model_at(turns, at) or "Rouh's reading", "given": "",
                         "decided": _decided_of_report(report), "raw": data.get("raw") or report})
        elif kind == "reply_check":
            check = data.get("check") or {}
            applied = {k: v.get("sentence") or True for k, v in (check.get("risks") or {}).items()
                       if isinstance(v, dict) and v.get("applies")}
            rows.append({"at": at, "step": _STEP_NAMES[kind],
                         "who": check.get("model") or _model_at(turns, at, ("reply_check",))
                         or "Reply check",
                         "given": data.get("reply") or "",
                         "decided": ("Could not be checked: " + check["error"]
                                     if check.get("error") else applied or
                                     "Nothing the reply gives away."),
                         "raw": check.get("raw") or check})
        elif kind == "status_check":
            check = data.get("check") or {}
            rows.append({"at": at, "step": _STEP_NAMES[kind] + (" (corrected reply)"
                                                                 if mode.endswith("_corrected")
                                                                 else ""),
                         "who": check.get("model") or "Status check",
                         "given": {"reply": data.get("reply") or "",
                                   "records": data.get("facts") or {}},
                         "decided": {"claims": check.get("claims"),
                                     "by_words": data.get("floor") or [],
                                     "against_the_records": data.get("wrong") or [],
                                     **({"corrected": check["corrected"]}
                                        if check.get("corrected") else {})}
                         if not check.get("error") else "Could not be checked: " + check["error"],
                         "raw": check.get("raw") or check})
        elif kind == "word_review":
            review = data.get("review") or {}
            rows.append({"at": at, "step": _STEP_NAMES[kind] + (" (a try)" if mode == "trial"
                                                                 else ""),
                         "who": review.get("model_name") or review.get("model") or "Word review",
                         "given": data.get("flags") or [],
                         "decided": review.get("flags") if review.get("flags") is not None
                         else "Could not decide: " + str(review.get("error") or "no answer"),
                         "raw": review.get("raw") or review})
        elif kind in ("route", "route_first"):
            trail = data.get("trail") or []
            words = _word_check_rows(trail)
            if words and kind == "route_first" or (words and not any(
                    r["step"] == _STEP_NAMES["word_check"] and abs(r["at"] - at) < 30
                    for r in rows)):
                rows.append({"at": at - 0.001, "step": _STEP_NAMES["word_check"],
                             "who": "Word check",
                             "given": "The message's subject and body, outside what it quotes.",
                             "decided": {k: f"flagged: {', '.join(v)}" if v else
                                         "flagged by Rouh's reading too" for k, v in words.items()},
                             "raw": words})
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": "Rouh's code",
                         "given": {k: data[k] for k in ("contact", "inbox_once", "flags")
                                   if data.get(k) not in (None, "", [])},
                         "decided": {"route": data.get("route") or "",
                                     "reasons": data.get("reasons") or []},
                         "raw": trail})
        elif kind == "files":
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": f"Rouh's code, from {mode}"
                         if mode else "Rouh's code", "given": "",
                         "decided": ", ".join(str(f.get("name") or f.get("path") or "")
                                              for f in data.get("files") or []
                                              if isinstance(f, dict)),
                         "raw": data.get("files") or []})
        elif kind == "authorised":
            # What code authorised for each ask before the start ran (CAPABILITIES.md): their
            # words, the model that read them, what they were read as, and the authority.
            reading = data.get("reading") or {}
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": "Rouh's code",
                         "given": {"read by": reading.get("served_model") or
                                   reading.get("model") or "",
                                   "asks": [{"words": a.get("quote"),
                                             "read as": a.get("capability"),
                                             "on": a.get("scope") or [],
                                             "values": a.get("values") or {}}
                                            for a in data.get("asks") or []]},
                         "decided": [{"capability": x.get("capability"),
                                      "version": x.get("version"),
                                      "authority": x.get("ref"),
                                      "scope": x.get("scope"), "limits": x.get("limits"),
                                      "why": x.get("reason")}
                                     for x in data.get("authorized") or []] or
                         "Nothing: no ask of it was allowed.",
                         "raw": data})
        elif kind == "authority":
            rows.append({"at": at, "step": _STEP_NAMES[kind] + f": {data.get('tool')}",
                         "who": "Rouh's code",
                         "given": {"arguments": data.get("args") or {},
                                   "capability": data.get("capability") or "",
                                   "authority": data.get("ref") or ""},
                         "decided": ("allowed" if data.get("allowed") else "refused")
                         + (f", {data.get('claim')}" if data.get("claim") else "")
                         + f": {data.get('reason') or ''}",
                         "raw": data})
        elif kind == "trouble":
            rows.append({"at": at, "step": _STEP_NAMES[kind] + (f" in {mode}" if mode else ""),
                         "who": "Rouh's code", "given": "",
                         "decided": data.get("trouble") or "", "raw": data})
        elif kind == "ledger":
            asks = [a for a in data.get("asks") or [] if isinstance(a, dict) and not a.get("gone")]
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": "Rouh's code",
                         "given": {"grants held": data.get("held") or [],
                                   "asks": [{"ask": a.get("quote"), "grant": a.get("grant"),
                                             "new_grant": (a.get("new_grant") or {}).get("name"),
                                             "hard_limit": a.get("hard_limit"),
                                             "your choice": a.get("choice")} for a in asks]},
                         "decided": {a.get("quote", "")[:120]: f"{a.get('status')}: {a.get('why')}"
                                     for a in asks},
                         "raw": data})
        elif kind == "decided":
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": "You",
                         "given": data.get("choices") or {},
                         "decided": "Run now" if data.get("run") else "Saved; Redo runs it",
                         "raw": data})
        elif kind == "merged":
            rows.append({"at": at, "step": _STEP_NAMES[kind], "who": "Rouh's code",
                         "given": data.get("why") or "", "decided": f"Part of {data.get('into')}",
                         "raw": data})
        elif kind == "sent":
            rows.append({"at": at, "step": _STEP_NAMES[kind] + (f": {mode}" if mode else ""),
                         "who": "Rouh's code",
                         "given": data.get("text") or "",
                         "decided": (f"Sent to {data.get('to_name') or data.get('to') or 'them'}"
                                     f" by {data.get('channel') or 'email'}" if data.get("ok")
                                     else "Not sent: " + str(data.get("error") or "")),
                         "raw": data})
        else:
            rows.append({"at": at, "step": kind.replace("_", " ").capitalize()
                         + (f" ({mode})" if mode else ""),
                         "who": _WHO.get(kind, "Rouh's code"), "given": "", "decided": "",
                         "raw": data})
    rows.sort(key=lambda r: r["at"])
    return rows
