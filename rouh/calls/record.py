"""The phone setup and the normalized call record (`rouh/models/calls.py`).

Every function names the organisation it reads or writes. The brain's secret is sealed with this
instance's key and opened only to check a vendor's request or to sign a call's socket address.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time

log = logging.getLogger("rouh.calls")

PAGE = "/anatomy/connections/calls"
KEEPS = {"transcript": "the transcript, no recording", "recording": "the transcript and the recording",
         "summary": "a short summary only"}
JOBS = ("inbound", "outbound", "sms")
#: The routing a new setup starts with: the only vendor built so far.
DEFAULT_ROUTING = {"inbound": ["twilio"], "outbound": ["twilio"], "sms": ["twilio"]}
DEFAULT_CAP = 50.0
TRANSCRIPT_MOST = 400


def clean_number(text) -> str:
    """A phone number as +digits (8 to 15), or "" when it is not one."""
    raw = re.sub(r"[\s().\-]", "", str(text or "").strip())
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    return raw if re.fullmatch(r"\+[1-9]\d{7,14}", raw) else ""


def setup(org_id: str):
    """This organisation's setup, made the first time it is asked for."""
    from rouh.models import PhoneSetup

    row = PhoneSetup.objects.filter(org_id=str(org_id)).first()
    if row is None:
        row, _ = PhoneSetup.objects.get_or_create(
            org_id=str(org_id), defaults={"routing": dict(DEFAULT_ROUTING),
                                          "caps": {"twilio": DEFAULT_CAP}})
    return row


def org_of_number(number: str) -> str:
    """The organisation whose Rouh number this is, or ""."""
    from rouh.models import PhoneSetup

    n = clean_number(number)
    row = PhoneSetup.objects.filter(number=n).first() if n else None
    return row.org_id if row is not None else ""


def brain_secret(org_id: str) -> str:
    """The secret every vendor's brain request carries, made once and sealed."""
    from rouh.encryption import box

    row = setup(org_id)
    if row.brain_secret_sealed:
        try:
            return box().open_(row.brain_secret_sealed)
        except Exception:  # noqa: BLE001 - a new key on this machine: make a new secret
            log.warning("the phone brain's secret could not be opened; a new one is made")
    plain = "rph_" + secrets.token_urlsafe(32)
    row.brain_secret_sealed = box().seal(plain)
    row.save(update_fields=["brain_secret_sealed"])
    return plain


def socket_token(org_id: str, call_id: str) -> str:
    """The token in one call's socket address: only that call, signed with the brain's secret."""
    return hmac.new(brain_secret(org_id).encode(), f"ws:{call_id}".encode(), hashlib.sha256).hexdigest()[:40]


def socket_token_ok(org_id: str, call_id: str, token: str) -> bool:
    return bool(token) and hmac.compare_digest(socket_token(org_id, call_id), str(token))


def new_call_id() -> str:
    return "pc_" + secrets.token_hex(10)


def open_call(*, org_id: str, user_id: str, vendor: str, vendor_ref: str, direction: str,
              from_number: str, to_number: str, caller: dict, mode: str = "A", lab: bool = False,
              scenario: str = ""):
    """A call's record, made as the vendor first says it rings. One per vendor call id."""
    from rouh.models import PhoneCall

    if vendor_ref:
        old = PhoneCall.objects.filter(org_id=str(org_id), vendor=vendor, vendor_ref=vendor_ref).first()
        if old is not None:
            return old
    now = time.time()
    return PhoneCall.objects.create(
        org_id=str(org_id), user_id=str(user_id or ""), call_id=new_call_id(), vendor=vendor,
        vendor_ref=vendor_ref, mode=mode, direction=direction, from_number=from_number,
        to_number=to_number, caller_kind=caller.get("kind", "stranger"),
        caller_name=caller.get("name", ""), contact_id=str(caller.get("contact_id", "") or ""),
        lab=lab, scenario=scenario, started_at=now, made_at=now, updated_at=now)


def call(call_id: str):
    from rouh.models import PhoneCall

    return PhoneCall.objects.filter(call_id=str(call_id)).first()


def call_by_ref(vendor: str, ref: str):
    from rouh.models import PhoneCall

    return PhoneCall.objects.filter(vendor=vendor, vendor_ref=str(ref)).first() if ref else None


def change(call_id: str, **fields) -> None:
    from rouh.models import PhoneCall

    fields["updated_at"] = time.time()
    PhoneCall.objects.filter(call_id=str(call_id)).update(**fields)


def add_line(call_id: str, who: str, text: str, *, cut: bool = False) -> None:
    row = call(call_id)
    if row is None:
        return
    lines = list(row.transcript or [])[-TRANSCRIPT_MOST:]
    lines.append({"who": who, "text": str(text)[:2000], "at": time.time(), **({"cut": True} if cut else {})})
    change(call_id, transcript=lines)


def cut_last(call_id: str, heard: str) -> None:
    """The caller spoke over Rouh: its last line is what they heard before they did."""
    row = call(call_id)
    if row is None or not row.transcript:
        return
    lines = list(row.transcript)
    for line in reversed(lines):
        if line.get("who") == "rouh":
            line["text"] = (heard or "").strip() or line["text"][:0]
            line["cut"] = True
            break
    change(call_id, transcript=lines)


def add_action(call_id: str, kind: str, **what) -> dict:
    row = call(call_id)
    if row is None:
        return {}
    done = {"kind": kind, "at": time.time(), **what}
    change(call_id, actions=list(row.actions or []) + [done])
    return done


def add_error(call_id: str, code: str) -> None:
    row = call(call_id)
    if row is not None:
        change(call_id, errors=(list(row.errors or []) + [str(code)[:300]])[-20:])


def add_latency(call_id: str, ms: int, *, first: bool = False) -> None:
    row = call(call_id)
    if row is None:
        return
    fields = {"turn_ms": (list(row.turn_ms or []) + [int(ms)])[-200:]}
    if first and not row.first_audio_ms:
        fields["first_audio_ms"] = int(ms)
    change(call_id, **fields)


def percentile(values, p: float) -> int:
    vals = sorted(int(v) for v in values or [])
    if not vals:
        return 0
    k = min(len(vals) - 1, max(0, int(round(p / 100.0 * (len(vals) - 1)))))
    return vals[k]


def said_name(row) -> str:
    """The name a caller gave on the call (the brain's `name` tool): what they said, never checked."""
    names = [a.get("said", "") for a in (row.actions or []) if a.get("kind") == "name"]
    return names[-1] if names else ""


def public(row, *, whole: bool = False) -> dict:
    """One call as the Phone page shows it."""
    messages = [a for a in (row.actions or []) if a.get("kind") == "message"]
    out = {
        "id": row.call_id, "vendor": row.vendor, "mode": row.mode, "direction": row.direction,
        "from": row.from_number, "to": row.to_number, "caller_kind": row.caller_kind,
        "caller_name": row.caller_name, "said_name": said_name(row), "lab": row.lab, "scenario": row.scenario,
        "started_at": row.started_at, "answered_at": row.answered_at, "ended_at": row.ended_at,
        "outcome": row.outcome or ("live" if not row.ended_at else ""),
        "duration_s": row.duration_s, "cost_usd": row.cost_usd, "first_audio_ms": row.first_audio_ms,
        "p50_ms": percentile(row.turn_ms, 50), "p95_ms": percentile(row.turn_ms, 95),
        "turns": len(row.turn_ms or []), "transferred": row.transferred,
        "recording": bool(row.recording_url), "summary": row.summary,
        "message": messages[-1].get("gist", "") if messages else "",
        "errors": list(row.errors or [])[-5:],
    }
    if whole:
        out["transcript"] = list(row.transcript or [])
        out["actions"] = list(row.actions or [])
        out["turn_ms"] = list(row.turn_ms or [])
        out["recording_url"] = row.recording_url
    return out


def recent(org_id: str, *, lab: bool | None = None, most: int = 30) -> list:
    from rouh.models import PhoneCall

    q = PhoneCall.objects.filter(org_id=str(org_id))
    if lab is not None:
        q = q.filter(lab=lab)
    return list(q.order_by("-started_at")[:most])


def forget_old(org_id: str) -> int:
    """Calls older than the setup keeps are taken off: transcripts and recordings alike."""
    from rouh.models import PhoneCall

    row = setup(org_id)
    days = max(1, int(row.keep_days or 90))
    gone, _ = PhoneCall.objects.filter(org_id=str(org_id), started_at__lt=time.time() - days * 86400).delete()
    return gone


def owner_of(org_id: str) -> str:
    """Whose line this organisation's number is: its first administrator."""
    from rouh.models import User

    user = (User.objects.filter(is_active=True, is_org_admin=True, org_id=str(org_id)).order_by("id").first())
    return str(user.pk) if user is not None else ""


def default_org() -> str:
    from rouh.tenancy import DEFAULT_ORG_ID

    return DEFAULT_ORG_ID
