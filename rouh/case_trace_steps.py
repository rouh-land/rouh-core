"""What one step of an email case shows: its report's fields, its approval, its files, its route,
its word review, its ledger and the messages that went to the sender.

Each takes the rows kept for the step and gives the plain values the case page draws. Used by
`rouh/case_trace_collect.py`, which puts the steps in order.
"""
from __future__ import annotations

import json

from . import case_files, grants, mail_attachments, mail_turn
from . import case_history as old
from . import trusted as trust
from .case_trace_checks import _conclude, _explain, every_check, grouped
from .case_trace_words import GLOSSARY, PIPELINE, RULES, _clock, _risk_name

#: A report's fields, in the order the page shows them, with what each is.
REPORT_FIELDS = (
    ("outcome", "Verdict", ""),
    ("verified", "Verified", "verified"),
    ("summary", "What they want, as read", ""),
    ("needs", "What it takes", "levels"),
    ("inbox_scope", "How far into your inbox", ""),
    ("inbox_from", "Senders or labels", ""),
    ("inbox_search", "The search it needs", ""),
    ("risks", "Risks it named", ""),
    ("addressed_to_rouh", "Written to Rouh", ""),
    ("checked", "What it looked at", ""),
    ("evidence", "Evidence", ""),
    ("blocker", "What stops it", "blocked"),
    ("proposed_action", "Proposed action", ""),
    ("job_id", "Job", ""),
    ("reply", "The reply", ""),
    ("decline_reply", "The polite decline", ""),
    ("prepares", "Make it first", ""),
    ("reply_files", "Files for the reply", ""),
)


def _need_said(need) -> dict:
    """One of a report's needs as the page shows it.

    Until 11 October 2026 a need was a grant's word ("inbox"); since the mail ledger a work
    report's need is {"what", "ask", "need"}: a sentence, the ask it serves, and the grant or
    hard limit it needs, empty for the owner's own decision (`mail_cases.CaseDesk._report_of`).
    """
    if isinstance(need, str):
        return {"key": need, "name": old.need_name(need), "tip": GLOSSARY.get(need, "")}
    key = str(need.get("need") or "")
    return {"key": key, "what": " ".join(str(need.get("what") or "").split()),
            "name": (f"Hard limit: {key}" if key in grants.HARD_LIMITS else
                     old.need_name(key) if key else "Your own decision"),
            "tip": grants.HARD_LIMITS.get(key) or GLOSSARY.get(key, "")}


def _annotate(step: dict) -> None:
    """Names and explanations the page shows beside a step's raw values."""
    report = step.get("report")
    if isinstance(report, dict) and report:
        rows = []
        for key, label, tip in REPORT_FIELDS:
            value = report.get(key)
            if value in (None, "", []) and key not in ("outcome",):
                continue
            if key == "needs":
                value = [_need_said(v) for v in value or [] if isinstance(v, (str, dict))]
            elif key == "risks":
                value = [{"key": v, "name": v.replace("_", " "),
                          "tip": old.RISKS.get(v, "") or ", ".join(
                              old.RISKS.get(p, p) for p in old.RISK_ALIASES.get(v, ()))}
                         for v in value or []]
            elif key == "inbox_scope":
                value = trust.INBOX_SCOPES.get(value, (value,))[0]
            elif key == "inbox_from":
                value = ", ".join(value or [])
            elif key == "reply_files":
                value = [{"key": v.get("sha256", ""), "name": v.get("name") or v.get("path"),
                          "tip": v.get("rel") or v.get("path") or ""}
                         for v in value or [] if isinstance(v, dict)]
            elif isinstance(value, bool):
                value = "yes" if value else "no"
            if key == "outcome":
                tip = str(value or "")
            rows.append({"key": key, "label": label, "value": value,
                         "tip": GLOSSARY.get(tip, "") if tip else "", "tip_key": tip,
                         "list": isinstance(value, list),
                         "lines": isinstance(value, list) and any(v.get("what") for v in value),
                         "long": key in (
                             "checked", "evidence", "blocker", "proposed_action", "reply",
                             "decline_reply")})
        step["report_rows"] = rows
        step["report_json"] = json.dumps(report, indent=2, ensure_ascii=False)
    outcome = str((report or {}).get("outcome") or "") if isinstance(report, dict) else ""
    step["verdict_key"] = "verified" if step.get("kind") == "verify" else outcome
    step["verdict_tip"] = GLOSSARY.get(step["verdict_key"], "")
    for key in ("trail", "replay"):
        for rule in step.get(key) or []:
            name = str(rule.get("rule") or "")
            rule["name"] = (RULES.get(name) or
                            (_risk_name(name) if name.startswith(("risk:", "ask:", "reply:"))
                             else "Ask " + name[4:] if name.startswith("ask#") else name))
            rule["mark"] = {True: "pass", False: "stop", None: "note"}[rule.get("ok")]
    if step.get("kind") == "route":
        step["route_tip"] = GLOSSARY.get(step.get("route") or "", "")
    kept = step.get("kept") or {}
    contact = kept.get("contact") or {}
    if contact:
        step["levels_then"] = [{"key": k, "name": trust.LEVELS.get(k, (k,))[0],
                                "tip": GLOSSARY.get(k, "")} for k in contact.get("levels") or []]
    level_tools = set(kept.get("level_tools") or [])
    step["tools"] = [{"name": n, "level": n in level_tools,
                      "case": n in mail_turn.CASE_ONLY}
                     for n in step.get("tools_offered") or []]
    if step.get("approval"):
        step["approval"]["tip"] = GLOSSARY.get(step["approval"]["status"], "")


def _approval(a, key: str = "") -> dict:
    return {"id": a.id, "status": a.status, "asked": _clock(a.asked_at),
            "decided": _clock(a.decided_at), "asked_at": a.asked_at, "decided_at": a.decided_at, "why_invalid": a.why_invalid,
            "instruction": a.instruction, "action": a.proposed_action,
            "reply": a.decided_reply or a.proposed_reply, "edited": a.edited,
            "immediate": getattr(a, "immediate_reply", "") or "",
            "files": files_shown(a.files or [], key)}


def files_shown(files, key: str) -> list[dict]:
    """A step's files as one line each, with a link that opens the file while it is the same."""
    out = []
    for one in case_files.now([f for f in files or [] if isinstance(f, dict)]):
        out.append({"name": one.get("name"), "path": one.get("rel") or one.get("path"),
                    "kind_said": mail_attachments.kind_said(one.get("type"), one.get("name")),
                    "size_said": mail_attachments.size_said(one.get("size")),
                    "url": case_files.link(key, one), "removed": bool(one.get("removed")),
                    "gone": one["missing"] or one["changed"]})
    return out


def _reply_check_view(row: dict | None, check_turns: list) -> dict | None:
    """The reply check that fed a route, with its model call, for the Route card."""
    if row is None:
        return None
    check = (row.get("data") or {}).get("check") or {}
    turn = max((t for t in check_turns if t["started"] <= row["at"] + 1),
               key=lambda t: t["started"], default=None)
    if turn is not None and row["at"] - turn["started"] > old.REPLY_CHECK_SECONDS + 30:
        turn = None
    return {"model": (turn or {}).get("model") or check.get("model") or "",
            "effort": check.get("effort") or "", "error": check.get("error") or "",
            "calls": (turn or {}).get("calls") or [], "cost": (turn or {}).get("cost") or 0,
            "applied": [k for k, v in (check.get("risks") or {}).items()
                        if isinstance(v, dict) and v.get("applies")]}


def _review_call(row: dict, turns: list) -> dict | None:
    """The model call one word review made, from the request log."""
    turn = max((t for t in turns if t["started"] <= row["at"] + 1),
               key=lambda t: t["started"], default=None)
    if turn is not None and row["at"] - turn["started"] > old.REVIEW_SECONDS + 30:
        return None
    return turn


def _review_view(row: dict, turns: list) -> dict:
    """One word review as its step shows it: each flag with its verdict, and its call."""
    data = row.get("data") or {}
    review = data.get("review") or {}
    verdicts = review.get("flags") if isinstance(review.get("flags"), dict) else None
    flags = []
    for f in data.get("flags") or []:
        risk = str(f.get("risk") or "")
        got = (verdicts or {}).get(risk) if verdicts is not None else None
        risky = got.get("risky") if isinstance(got, dict) else None
        flags.append({"risk": risk, "name": _risk_name(risk), "words": f.get("words") or [],
                      "sentences": f.get("sentences") or [],
                      "verdict": ("false alarm" if risky is False else "still risky" if risky
                                  else "not judged"),
                      "tone": "good" if risky is False else "bad" if risky else "warn",
                      "why": str((got or {}).get("why") or "")})
    turn = _review_call(row, turns)
    upheld = [f for f in flags if f["tone"] != "good"]
    return {"flags": flags, "upheld": upheld, "overruled": len(flags) - len(upheld),
            "model": review.get("model") or "", "model_name": review.get("model_name") or "",
            "effort": review.get("effort") or "", "custom": bool(review.get("custom")),
            "prompt": review.get("prompt") or "", "error": review.get("error") or "",
            "raw": review.get("raw") or "", "calls": (turn or {}).get("calls") or [],
            "cost": (turn or {}).get("cost") or 0, "when": _clock(row["at"]),
            "ms": (turn or {}).get("ms") or 0}


def _review_step(row: dict, turns: list, trials: list) -> dict:
    """The word review's step: what it was given, what it decided, its call, and the tries
    made since with the settings of the day."""
    view = _review_view(row, turns)
    flags, upheld = view["flags"], view["upheld"]
    if view["error"] and not any(f["tone"] != "warn" for f in flags):
        summary, status = "Could not decide, so every flag stands: " + view["error"], "warn"
    elif not upheld:
        summary, status = (f"{view['model_name']}: every flag a false alarm, so the word "
                           "check was overruled."), "good"
    else:
        summary = (f"{view['model_name']} upheld " + ", ".join(f["name"] for f in upheld)
                   + ("; overruled " + ", ".join(f["name"] for f in flags if f["tone"] ==
                                                  "good") if view["overruled"] else "") + ".")
        status = "warn"
    return {"status": status, "summary": summary, "review": view,
            "what": PIPELINE[[k for k, _n, _w in PIPELINE].index("word_review")][2],
            # A review costs a fraction of a cent, which the head's three places
            # would show as nothing; the call's own panel has it to five.
            "cost": round(view["cost"], 4) if view["cost"] >= 0.001 else 0,
            "trials": [_review_view(t, turns) for t in trials if t["at"] > row["at"]]}


def _first_route_step(case, report: dict, row: dict, contact_now, *,
                      check_row: dict | None = None, check_turns: list = ()) -> dict:
    """The route's first pass, with the word check's flags standing: what went to the word
    review. Kept as it ran; the route it went back to is the step after the review."""
    data = row.get("data") or {}
    trail = [dict(t) for t in data.get("trail") or []]
    flags = [str(f) for f in data.get("flags") or []]
    name = case.sender_name or case.sender
    implicit = contact_now.implicit if contact_now is not None else not case.contact_id
    _explain(trail, case, report, name, implicit)
    _conclude(trail, data.get("route") or "", report)          # takes its route row out
    for t in trail:
        if str(t.get("rule") or "").split(":", 1)[-1] in flags and \
                str(t.get("rule") or "").startswith("ask:") and t.get("ok") is False:
            t["then"] = "Raised by the word check alone, so the word review judges it next."
    others = [t for t in trail if t.get("ok") is False and not (
        str(t.get("rule") or "").startswith("ask:")
        and str(t.get("rule")).split(":", 1)[1] in flags)]
    names = ", ".join(_risk_name(f) for f in flags)
    conclusion = {
        "route": "word_review", "value": "To the word review", "means": "", "tone": "warn",
        "by": "What they ask",
        "why": (f"Only the word check flagged {names}, so the word review judges "
                f"{'them' if len(flags) > 1 else 'it'} and the route runs again with its "
                "verdicts.") + (" Other rules stopped it too, so it waits for you whatever the "
                                "review says." if others else "")}
    return {"status": "warn", "route": "word_review", "reasons": data.get("reasons") or [],
            "checks": data.get("checks") or [], "trail": trail, "replay": [],
            "route_now": "", "source": "kept", "first_pass": True,
            "trail_groups": grouped(every_check(trail, report, at=float(row.get("at") or 0))),
            "replay_groups": [], "reply_check": _reply_check_view(check_row, check_turns),
            "conclusion": conclusion, "conclusion_now": {},
            "summary": "First pass: the word check's own flags go to the word review."}


def _ledger_step(row: dict, case) -> dict:
    """The ledger as a reading left it, ask by ask (`mail_ledger`): each ask's words, the grant
    the reading mapped it to, and the status Rouh's code gave it from the grants, with why."""
    from . import mail_ledger as ledger

    asks = [ledger.Ask.of(a) for a in (row.get("data") or {}).get("asks") or []
            if isinstance(a, dict)]
    live = ledger.live(asks)
    waits = [a for a in live if a.status == ledger.WAITING]
    return {"status": "warn" if waits else "good", "route": "ledger",
            "summary": ledger.why_line(live),
            "asks": [{**a.as_dict(), "words": ledger.WORDS.get(a.status, a.status),
                      "tone": ledger.TONES.get(a.status, "")} for a in live],
            "held_grants": (row.get("data") or {}).get("held") or []}


def _route_step(case, report: dict, row: dict | None, contact_now, r: dict, *,
                check_row: dict | None = None, check_turns: list = (),
                review_row: dict | None = None) -> dict:
    """The route a reading got before 11 October 2026, rule by rule, as kept or as stored on the
    case. Since then a case is judged from its ledger (`mail_ledger`), and these old rules are
    shown as they ran, never run again."""
    replay: list = []
    route_now = ""
    if row is not None:
        data = row["data"]
        route, reasons, checks, trail, source = (data.get("route"), data.get("reasons") or [],
                                                 data.get("checks") or [],
                                                 data.get("trail") or [], "kept")
    elif r.get("last_assess"):
        route, reasons, checks, trail, source = case.route, case.reasons or [], \
            case.checks or [], [], "case"
    else:
        route, reasons, checks, trail, source = (r.get("route_then", ""),
                                                 r.get("reasons_then") or [], [], [], "events")
    if not route and route_now:
        route = route_now
    # A request only beyond the grant, from a contact set to have those
    # declined, was declined after this route (`CaseDesk._decline`).
    declined_then = ((case.reasons or [""])[0] or "Beyond what you granted, and you set such "
                     "requests to be declined politely.") \
        if r.get("last_assess") and case.route in ("declined", "declined_quiet") else ""
    declined_now = ""
    name = case.sender_name or case.sender
    implicit = contact_now.implicit if contact_now is not None else not case.contact_id
    trail = trail or []
    _explain(trail, case, report, name, implicit)
    _explain(replay, case, report, name, implicit)
    conclusion = _conclude(trail, route or "", report, declined_why=declined_then)
    conclusion_now = _conclude(replay, route_now, report, declined_why=declined_now)
    status = conclusion.get("tone", "")
    return {"status": status, "route": route or "?", "reasons": reasons, "checks": checks,
            "trail": trail, "replay": replay, "route_now": route_now, "source": source,
            "trail_groups": grouped(every_check(trail, report, at=float(
                (row or {}).get("at") or report.get("at") or case.created_at or 0))),
            "replay_groups": grouped(every_check(replay, report)),
            "reply_check": _reply_check_view(check_row, check_turns),
            "conclusion": conclusion, "conclusion_now": conclusion_now,
            "summary": "" if route else "The route this reading got was not kept."}


def _sent_view(row: dict) -> dict:
    """One message to the sender as it went, from its trace row (`CaseDesk._sent`)."""
    d = row.get("data") or {}
    return {"kind": row.get("mode") or "", "kind_said": SENT_KINDS.get(row.get("mode") or "",
                                                                        row.get("mode") or ""),
            "channel": d.get("channel") or "", "to": d.get("to") or "",
            "to_name": d.get("to_name") or "", "text": d.get("text") or "",
            "message_id": d.get("message_id") or "", "ok": d.get("ok", True) is not False,
            "error": d.get("error") or "", "when": _clock(row["at"]), "log": d.get("log") or "",
            "source": "sent"}


#: What each kind of message to the sender is called on the page.
SENT_KINDS = {"reply": "The reply", "ack": "Accepted, being worked on",
              "waiting": "Waiting for your sign-off", "status": "Where their requests stand",
              "follow_up": "A follow-up"}


def _reply_sent(case, e: dict, sent_rows: list[dict]) -> list[dict]:
    """The reply as it went, word for word, with the id its provider gave it.

    From the message's own trace row, written as it went (since card 1315).
    Before those, from the case's row, which keeps the last reply's words and
    id: only for the reply step that wrote them.
    """
    rows = [r for r in sent_rows if r.get("mode") == "reply" and r["at"] <= e["at"] + 1
            and e["at"] - r["at"] < 600 and (r.get("data") or {}).get("ok", True) is not False]
    if rows:
        return [_sent_view(rows[-1])]
    if case.replied_at and abs(case.replied_at - e["at"]) < 5 and (case.sent_reply or "").strip():
        on_tg = str(case.message_id or "").startswith("tg:")
        return [{"kind": "reply", "kind_said": SENT_KINDS["reply"],
                 "channel": "telegram" if on_tg else "email", "to": case.sender,
                 "to_name": case.sender_name, "text": case.sent_reply,
                 "message_id": case.reply_message_id or "", "ok": True, "error": "",
                 "when": _clock(case.replied_at), "log": "", "source": "case"}]
    return []
