"""Stripe's webhook: Rouh's own endpoint made, and each signed event checked and read into the ledger.

`make_webhook` makes the endpoint at the address Rouh is served on and keeps its signing secret
sealed. Nothing is read from an event until `verify` has found Stripe's own signature on it, and a
payment is written down once, as money in against the quest whose product or link it came from.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import time
from decimal import Decimal

from .encryption import box as _box
from .payments_limits import Refused, _models, _save, settings_of
from .payments_public import public
from .payments_stripe import stripe_for

log = logging.getLogger("rouh.payments")

#: Where Stripe sends its events here; the rest of the address is a random token.
HOOK_ROUTE = "/hooks/stripe/"
#: The events the webhook asks for.
HOOK_EVENTS = ("checkout.session.completed", "payment_intent.succeeded", "charge.refunded")
#: How old a signed event may be before it is refused, as Stripe's own libraries do.
HOOK_TOLERANCE = 300


async def make_webhook(who, public_url: str) -> dict:
    """Rouh's own webhook endpoint in Stripe, at the address Rouh is served on, its signing
    secret sealed. Made again when it is pressed again."""
    if not public_url.startswith(("https://", "http://")):
        raise Refused("Rouh does not know the address it is served on, so Stripe has nowhere "
                      "to send its events.")
    row = await asyncio.to_thread(settings_of, who)
    stripe = await asyncio.to_thread(stripe_for, who)
    token = row.hook_token or secrets.token_urlsafe(24)
    url = public_url.rstrip("/") + HOOK_ROUTE + token
    if row.hook_id:
        try:
            await stripe.call("DELETE", f"webhook_endpoints/{row.hook_id}")
        except Refused:
            pass
    got = await stripe.call("POST", "webhook_endpoints", {
        "url": url, "enabled_events": list(HOOK_EVENTS),
        "description": "Rouh: payments for its quests"})
    secret = str(got.get("secret") or "")
    if not secret.startswith("whsec_"):
        raise Refused("Stripe made the endpoint but gave no signing secret.")
    await asyncio.to_thread(_save, row, hook_token=token, hook_id=str(got.get("id") or ""),
                            hook_url=url, hook_sealed=_box().seal(secret),
                            hook_saved_at=time.time())
    log.info("a Stripe webhook was made for user %s: %s", who.user_id, got.get("id"))
    return await asyncio.to_thread(public, who)


def verify(secret: str, payload: bytes, header: str, now: float | None = None) -> bool:
    """Whether the Stripe-Signature header is Stripe's own for this payload, and fresh."""
    now = time.time() if now is None else now
    parts: dict[str, list[str]] = {}
    for piece in str(header or "").split(","):
        if "=" in piece:
            k, v = piece.split("=", 1)
            parts.setdefault(k.strip(), []).append(v.strip())
    try:
        stamp = int(parts.get("t", [""])[0])
    except ValueError:
        return False
    if abs(now - stamp) > HOOK_TOLERANCE:
        return False
    signed = f"{stamp}.".encode() + payload
    want = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(want, sig) for sig in parts.get("v1", []))


def hook_owner(token: str):
    """Whose webhook this address is, or None."""
    if not token or len(token) > 100:
        return None
    return _models().PaymentSettings.objects.filter(hook_token=token).exclude(hook_sealed="").first()


def take_event(row, payload: bytes, header: str) -> tuple[int, dict | None]:
    """A webhook's event: (status for Stripe, the payment written down or None)."""
    try:
        secret = _box().open_(row.hook_sealed)
    except Exception:  # noqa: BLE001 - a secret that will not open is no secret
        return 400, None
    if not verify(secret, payload, header):
        log.warning("a Stripe event with a bad signature was refused (user %s)", row.user_id)
        return 400, None
    try:
        event = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, None
    kind = str(event.get("type") or "")
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed":
        if obj.get("payment_status") not in ("paid", "no_payment_required"):
            return 200, None
        return 200, _money_in(row, ref=str(obj.get("payment_intent") or obj.get("id") or ""),
                              amount=obj.get("amount_total"), currency=obj.get("currency"),
                              meta=obj.get("metadata") or {},
                              link=str(obj.get("payment_link") or ""),
                              who_paid=(obj.get("customer_details") or {}).get("email") or "")
    if kind == "payment_intent.succeeded":
        return 200, _money_in(row, ref=str(obj.get("id") or ""), amount=obj.get("amount_received")
                              or obj.get("amount"), currency=obj.get("currency"),
                              meta=obj.get("metadata") or {}, link="", who_paid="")
    return 200, None


def _money_in(row, *, ref: str, amount, currency, meta: dict, link: str, who_paid: str):
    """One payment written as money in, against the work whose product or link it came from."""
    from django.db import IntegrityError

    if not ref:
        return None
    m = _models()
    if m.LongWorkLedger.objects.filter(user_id=row.user_id, org_id=row.org_id, ref=ref).exists():
        return None
    work_id = None
    if str(meta.get("rouh_work") or "").isdigit():
        work_id = int(meta["rouh_work"])
    elif link:
        work_id = (m.StripeLink.objects.filter(user_id=row.user_id, org_id=row.org_id,
                                               stripe_id=link).values_list("work_id", flat=True)
                   .first())
    if work_id is not None and not m.LongWork.objects.filter(
            user_id=row.user_id, org_id=row.org_id, id=work_id).exists():
        work_id = None
    try:
        value = (Decimal(int(amount or 0)) / 100).quantize(Decimal("0.01"))
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    currency = str(currency or "usd").upper()[:8]
    what = "Stripe payment" + (f" via {link}" if link else "") + (f" from {who_paid}" if who_paid else "")
    try:
        entry = m.LongWorkLedger.objects.create(
            user_id=row.user_id, org_id=row.org_id, work_id=work_id, direction="in",
            amount=value, currency=currency, what=what[:300], by="stripe", ref=ref,
            at=time.time())
    except IntegrityError:
        return None
    log.info("a Stripe payment came in for user %s: %s %s (work %s)", row.user_id, value,
             currency, work_id or "-")
    return entry
