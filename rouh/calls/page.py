"""What the Phone page shows, and the changes it makes (`rouh/web/calls.py`, `callspage.js`).

One answer for the whole page, so every count agrees: the setup, each vendor with its maturity,
health, last real call, 7-day pass rate, latency and cost per minute, the routing lists, the recent
calls and messages, the lab, and the milestones with what proves each.
"""
from __future__ import annotations

import time

from . import lab, record, routing
from .adapters import ADAPTERS, VENDORS


class Refused(ValueError):
    """Not changed, with why in words."""


MILESTONES = (
    ("Contract and lab", "The lab places a real call to a plain answering message and records it."),
    ("First vendor: Twilio ConversationRelay", "Message, stranger and interruption scenarios pass 3 nights "
     "in a row; p95 under 1.5 s."),
    ("Tools and transfer", "All inbound scenarios pass 3 nights in a row; 10 owner test calls pass the checklist."),
    ("Second vendor: ElevenLabs Agents", "The same scenarios pass on ElevenLabs; a forced outage of vendor 1 "
     "routes calls to vendor 2."),
    ("SMS", "Round trip under 5 s; follow-up texts after calls arrive."),
    ("Outbound", "Outbound scenarios pass 3 nights in a row; no call goes outside its limits."),
    ("More vendors", "Vapi, Retell and Telnyx each pass the full lab before joining a routing list."),
)

WEEK = 7 * 86400
REAL_RECORDINGS = ("https://api.twilio.com/",)


def _vendor(org_id: str, vid: str, name: str, wire: str, order: int, setup) -> dict:
    from rouh.models import PhoneCall

    cls = ADAPTERS.get(vid)
    real = PhoneCall.objects.filter(org_id=str(org_id), vendor=vid, lab=False, answered_at__gt=0)
    last = real.order_by("-started_at").first()
    since = time.time() - WEEK
    labs = list(PhoneCall.objects.filter(org_id=str(org_id), vendor=vid, lab=True, started_at__gte=since))
    passed = sum(1 for r in labs if lab.verdict(r)["pass"])
    turns = [ms for r in labs for ms in (r.turn_ms or [])] + \
        [ms for r in real.filter(started_at__gte=since) for ms in (r.turn_ms or [])]
    minutes = sum(r.duration_s for r in real.filter(started_at__gte=since)) / 60.0
    cost = sum(r.cost_usd for r in real.filter(started_at__gte=since))
    h = (setup.health or {}).get(vid) or {}
    built = cls is not None
    return {
        "id": vid, "name": name, "wire": wire, "order": order, "built": built,
        "maturity": (cls.maturity if built else "planned"),
        "keys": bool(built and cls().configured()),
        "health": {"ok": bool(h.get("ok")), "said": h.get("said", ""), "at": h.get("at", 0)} if h else None,
        "last_real": ({"at": last.started_at, "id": last.call_id, "recording": bool(last.recording_url)}
                      if last else None),
        "lab_week": {"calls": len(labs), "passed": passed},
        "p50_ms": record.percentile(turns, 50), "p95_ms": record.percentile(turns, 95),
        "per_min": round(cost / minutes, 3) if minutes else None,
        "cap": float((setup.caps or {}).get(vid, record.DEFAULT_CAP) or 0) if built else None,
        "month_cost": round(routing.month_cost(org_id, vid), 2) if built else None,
        # The spec: no recording, no green.
        "green": bool(last and last.recording_url and labs and passed == len(labs)),
    }


def public(me, base: str) -> dict:
    org = str(me.org_id)
    setup = record.setup(org)
    calls = record.recent(org, lab=False, most=30)
    labs = record.recent(org, lab=True, most=10)
    messages = [record.public(r) for r in calls if any(a.get("kind") == "message" for a in r.actions or [])]
    vendors = [_vendor(org, v, n, w, o, setup) for v, n, w, o in VENDORS]
    lab_rows = []
    for r in labs:
        d = record.public(r)
        d["verdict"] = lab.verdict(r)
        lab_rows.append(d)
    # Proved only by a recording Twilio itself keeps: a stand-in's never counts (spec: "code, mocks and
    # vendor dashboards don't count").
    m1 = any(r.answered_at and r.recording_url.startswith(REAL_RECORDINGS) for r in labs)
    return {
        "admin": bool(me.is_admin),
        "setup": {
            "answering": setup.answering, "number": setup.number, "number_vendor": setup.number_vendor,
            "owner_numbers": list(setup.owner_numbers or []), "transfer_to": setup.transfer_to,
            "greeting": setup.greeting, "keep": setup.keep, "keep_days": setup.keep_days,
            "keeps": record.KEEPS, "test_number": (setup.lab or {}).get("test_number", ""),
        },
        "hooks": {"voice": base + "/hooks/phone/twilio/voice", "status": base + "/hooks/phone/twilio/status",
                  "brain": base + "/phone/brain/v1/chat/completions"},
        "keys_page": "/anatomy/connections/keys",
        "keys_set": bool(ADAPTERS["twilio"]().configured()),
        # The account's numbers to wire, never Rouh's own or the lab's caller.
        "numbers": [n for n in (setup.lab or {}).get("numbers") or []
                    if n.get("number") not in (setup.number, (setup.lab or {}).get("test_number"))],
        "vendors": vendors,
        "routing": {job: routing.order(org, job) for job in record.JOBS},
        "calls": [record.public(r) for r in calls],
        "messages": messages[:20],
        "lab": {"calls": lab_rows, "scenarios": {k: {"name": v["name"], "passes": v["passes"]}
                                                  for k, v in lab.SCENARIOS.items()}},
        "milestones": [{"n": i + 1, "name": n, "done_when": d,
                        "state": ("proved" if (i == 0 and m1) else "waiting" if i == 0 else "later")}
                       for i, (n, d) in enumerate(MILESTONES)],
        "now": time.time(),
    }


def call_detail(me, call_id: str) -> dict:
    row = record.call(call_id)
    if row is None or row.org_id != str(me.org_id):
        raise Refused("There is no such call.")
    d = record.public(row, whole=True)
    if row.lab:
        d["verdict"] = lab.verdict(row)
    return d


def save(me, body: dict) -> str:
    if not me.is_admin:
        raise Refused("Only an administrator of this Rouh changes the phone setup.")
    row = record.setup(me.org_id)
    if "owner_numbers" in body:
        raw = body.get("owner_numbers")
        items = raw if isinstance(raw, list) else str(raw or "").replace(";", ",").split(",")
        got, bad = [], []
        for x in items:
            if not str(x).strip():
                continue
            n = record.clean_number(x)
            (got if n else bad).append(n or str(x).strip())
        if bad:
            raise Refused(f"{bad[0]} is not a phone number. Write it with its country code, like +1 415 555 0100.")
        row.owner_numbers = sorted(set(got))
    for key in ("transfer_to", "test_number"):
        if key in body:
            v = str(body.get(key) or "").strip()
            n = record.clean_number(v)
            if v and not n:
                raise Refused(f"{v} is not a phone number. Write it with its country code.")
            if key == "transfer_to":
                row.transfer_to = n
            else:
                lab_ = dict(row.lab or {})
                lab_["test_number"] = n
                row.lab = lab_
    if "greeting" in body:
        row.greeting = " ".join(str(body.get("greeting") or "").split())[:300]
    if "keep" in body:
        k = str(body.get("keep") or "")
        if k not in record.KEEPS:
            raise Refused("Pick what is kept of a call from the list.")
        row.keep = k
    if "keep_days" in body:
        try:
            row.keep_days = max(1, min(3650, int(body.get("keep_days"))))
        except (TypeError, ValueError):
            raise Refused("Say how many days calls are kept, as a number.") from None
    if "answering" in body:
        if body.get("answering") and not row.number:
            raise Refused("Wire Rouh's own number first: until then there is nothing to answer.")
        row.answering = bool(body.get("answering"))
    if "routing" in body and isinstance(body["routing"], dict):
        r = dict(row.routing or record.DEFAULT_ROUTING)
        for job in record.JOBS:
            if isinstance(body["routing"].get(job), list):
                r[job] = [str(v) for v in body["routing"][job] if str(v) in {x[0] for x in VENDORS}][:6]
        row.routing = r
    row.saved_by, row.saved_at = str(me.user_id), time.time()
    row.save()
    return "Saved."
