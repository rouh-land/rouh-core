"""A card for each purchase: a new virtual card, capped at that one order, in place of the vault's.

Petar, 7 December 2026, in task 222 (how Meta's Muse buys past captchas), choosing its
recommendation 4 with "do 1": pay each of Rouh's purchases with a single-use virtual card capped
at that order's amount, the way Muse pays with a single-use Stripe Link card, so that if anything
goes wrong - a shop that charges twice, a page that keeps the card, a mistake of Rouh's - the
damage stops at that one order.

**Where it fits.** Every way Rouh pays opens the vault's card in exactly one place, just after the
purchase is written down and every cap is checked: `payments.fill_card` (the live browser and
the Chrome extension, tasks 219 and 220), `payments.fill_card_in_run` (the nightly feature run)
and `shop_checkout` (Shopify's agent checkout). Each now asks `card_for_charge` instead. With the
switch off it is the vault's card, exactly as before. With it on, it is a card made for that
charge alone. Nothing else changes: the caps of the vault's card the purchase is counted
against, the quest's cap and budget, `authorize_purchase` on the owner's own words before any
order button is pressed, and the one notice. The card made stands in for the vault's card
picked for the purchase (its silo, its billing entity, its caps), and the charge keeps both.

**The provider.** Stripe Issuing, on the Stripe account whose restricted key is already on the
Payments page (TwoGears EOOD's). Stripe issues commercial cards locally in Bulgaria and the rest
of the EEA, Rouh already speaks its API, and its sandbox makes cards with no money, so all of
this is proved before Issuing is switched on for real. Revolut Business's card API was the
other candidate: it needs Revolut's API support to open it, an allow-list of addresses for
reading a card's number, and it makes no card in its sandbox (task 222, step 222-02).

**One card.** `POST /v1/issuing/cards`: virtual, active, in Issuing's own currency, for the
billing entity's cardholder (made once per entity and kept in `issuing_holders`), with one
spending limit over its whole life: the purchase's amount plus the 10% `place_order` already
allows for a total that moved, plus 3% when the purchase is in another currency, converted at
the European Central Bank's rate of the day. Its number and code are read once, with the
expand Stripe allows only on retrieving one card, go into the checkout's fields as the vault's
card did, and are kept nowhere: the charge keeps only Stripe's id for the card and its last four.

**Its end.** It is cancelled (`retire`) as soon as the purchase did not happen: the charge
voided, the payment failed, the order left unpaid. A paid one is left open for `KEEP_DAYS`, its
limit already spent, so a shop that captures at dispatch or refunds still can; then the sweep
(`retire_due`, run as Rouh starts and each time a card is made) cancels it. An order submitted
first and paid on its provider's page afterwards is filled again with the same card.

**Fail closed.** With the switch on, a purchase whose card cannot be made is not paid with the
vault's card instead: it is refused, with Stripe's words, and the owner can switch it off on
the Payments page. Funding is the owner's: Issuing pays from its own balance, topped up by bank
transfer in Stripe, and the page shows what is in it.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from decimal import Decimal, ROUND_CEILING

log = logging.getLogger("rouh.purchase_cards")

#: The share over the purchase's amount the card may be charged: the 10% `place_order` already
#: allows between what was authorized and the total the page shows.
ROOM = Decimal("0.10")
#: More room when the shop charges in another currency than the card's: the rate moves and the
#: conversion has a fee.
FX_ROOM = Decimal("0.03")
#: How long a paid purchase's card stays open, for a capture at dispatch or a refund.
KEEP_DAYS = 30
#: The European Central Bank's reference rates, a day's, in euros; read at most every 12 hours.
ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
_rates: dict = {"at": 0.0, "eur": {}}

NOT_ON = ("Issuing is not switched on for this Stripe account. Stripe turns it on after an "
          "application, from the Stripe dashboard (Issuing, Get started) or through Stripe's sales.")


def _models():
    from . import models

    return models


def _payments():
    from . import payments

    return payments


def is_on(who) -> bool:
    row = _payments().settings_of(who)
    return row.issuing == "stripe" and bool(row.stripe_sealed)


# --- Stripe's answers -------------------------------------------------------------------------

def _not_enabled(said: str) -> bool:
    low = said.lower()
    return any(w in low for w in ("issuing", "not enabled", "not activated", "unrecognized request",
                                  "does not have access", "not have the required permissions"))


async def check(who) -> dict:
    """Whether this Stripe account can make cards now, said in Stripe's own words, and kept."""
    p = _payments()
    row = await asyncio.to_thread(p.settings_of, who)
    if not row.stripe_sealed:
        said, ready, currency, balance = p.NO_KEY, False, "", None
    else:
        stripe = await asyncio.to_thread(p.stripe_for, who)
        try:
            await stripe.call("GET", "issuing/cardholders", {"limit": 1})
            bal = await stripe.call("GET", "balance")
            issuing = (bal.get("issuing") or {}).get("available") or []
            currency = str((issuing[0] if issuing else {}).get("currency") or
                           row.issuing_currency or "eur").lower()
            balance = (f"{Decimal(int(issuing[0].get('amount') or 0)) / 100:,.2f} {currency.upper()}"
                       if issuing else None)
            said, ready = "ready", True
        except p.Refused as exc:
            said, ready, currency, balance = str(exc), False, row.issuing_currency, None
            if _not_enabled(said):
                said = NOT_ON + " " + said
    await asyncio.to_thread(_keep, who, issuing_said=said[:400], issuing_checked_at=time.time(),
                            **({"issuing_currency": currency} if currency else {}))
    return {"ready": ready, "said": said, "currency": currency, "balance": balance}


def _keep(who, **fields) -> None:
    p = _payments()
    p._save(p.settings_of(who), **fields)


async def switch(who, on: bool) -> dict:
    """The owner's switch on the Payments page. On only when Stripe says cards can be made."""
    p = _payments()
    if not on:
        await asyncio.to_thread(_keep, who, issuing="")
        return {"on": False}
    got = await check(who)
    if not got["ready"]:
        raise p.Refused("Not switched on: " + got["said"])
    await asyncio.to_thread(_keep, who, issuing="stripe")
    return {"on": True, **got}


def public(who) -> dict:
    """What the Payments page draws for it."""
    row = _payments().settings_of(who)
    return {"on": row.issuing == "stripe", "said": row.issuing_said,
            "currency": (row.issuing_currency or "").upper(),
            "checked": row.issuing_checked_at or 0, "keep_days": KEEP_DAYS,
            "room": int(ROOM * 100)}


def said_line(who) -> str:
    """For the payments tool's status line."""
    row = _payments().settings_of(who)
    if row.issuing == "stripe":
        return (" Each purchase is paid with a new Stripe Issuing virtual card made for it alone, "
                f"capped at its amount plus {int(ROOM * 100)}%, and cancelled once it is done.")
    return " Purchases are paid with the vault's own cards, not with a new card for each purchase."


# --- the limit -------------------------------------------------------------------------------

async def _eur_rates() -> dict:
    """Units of each currency to one euro, the ECB's of the day."""
    if _rates["eur"] and time.time() - _rates["at"] < 12 * 3600:
        return _rates["eur"]
    import httpx

    p = _payments()
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(ECB)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise p.Refused(f"The day's exchange rate could not be read ({type(exc).__name__}), so no "
                        "card was made for a purchase in another currency.") from None
    got = {m.group(1).upper(): Decimal(m.group(2))
           for m in re.finditer(r"currency=['\"]([A-Za-z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]",
                                r.text)}
    got["EUR"] = Decimal(1)
    _rates.update(at=time.time(), eur=got)
    return got


async def limit_minor(amount, currency: str, card_currency: str) -> int:
    """The card's whole-life limit, in the card currency's smallest unit."""
    p = _payments()
    value = Decimal(str(amount)) * (1 + ROOM)
    have, want = currency.upper(), card_currency.upper()
    if have != want:
        rates = await _eur_rates()
        if have not in rates or want not in rates:
            raise p.Refused(f"There is no exchange rate from {have} to {want}, so no card was made.")
        value = value / rates[have] * rates[want] * (1 + FX_ROOM)
    if want.lower() in p.ZERO_DECIMAL:
        return int(value.to_integral_value(ROUND_CEILING))
    return int((value * 100).to_integral_value(ROUND_CEILING))


# --- making one ------------------------------------------------------------------------------

def _holder_name(name: str, entity) -> tuple[str, str, str]:
    """The cardholder's name as Stripe takes it (24 characters, letters and spaces), and its first
    and last parts."""
    plain = " ".join(re.sub(r"[^A-Za-z .'-]", " ", name or "").split())[:24].strip()
    if not plain and entity is not None:
        plain = " ".join(re.sub(r"[^A-Za-z .'-]", " ", entity.company or entity.label or "").split())[:24]
    plain = plain or "Rouh Purchase"
    parts = plain.split()
    return plain, parts[0], (" ".join(parts[1:]) or parts[0])


async def _holder(who, stripe, entity, name: str) -> str:
    """The Issuing cardholder for this billing entity, made the first time it is needed."""
    p = _payments()
    row = await asyncio.to_thread(p.settings_of, who)
    try:
        held = json.loads(row.issuing_holders or "{}")
    except ValueError:
        held = {}
    key = str(entity.id if entity is not None else 0)
    if held.get(key):
        return held[key]
    if entity is None or not entity.line1:
        raise p.Refused("The card's billing entity has no address, which a card made for a "
                        "purchase needs. Add it on the Payments page.")
    full, first, last = _holder_name(name, entity)
    made = await stripe.call("POST", "issuing/cardholders", {
        "type": "individual", "name": full, "status": "active",
        **({"email": entity.email} if entity.email else {}),
        "individual": {"first_name": first, "last_name": last},
        "billing": {"address": {k: v for k, v in {
            "line1": entity.line1, "line2": entity.line2, "city": entity.city,
            "postal_code": entity.postal_code, "state": entity.state,
            "country": (entity.country or "").upper()}.items() if v}},
        "metadata": {"rouh_entity": key, "rouh_entity_label": entity.label[:100]}})
    held[key] = str(made.get("id") or "")
    await asyncio.to_thread(_keep, who, issuing_holders=json.dumps(held))
    return held[key]


def _card_of(got: dict, holder_name: str, entity) -> dict:
    """The card as `browsing.Desk.fill_card` and the checkouts take it, as `payments._open_card`
    gives the vault's."""
    p = _payments()
    return {"number": str(got.get("number") or ""), "cvc": str(got.get("cvc") or ""),
            "exp_month": got.get("exp_month"), "exp_year": got.get("exp_year"),
            "name": holder_name,
            "address": {k: getattr(entity, k) for k in p.ADDRESS} if entity is not None else {},
            "invoice": ({k: getattr(entity, k) for k, _l in p.INVOICE} if entity is not None else {})}


async def card_for_charge(who, charge, chosen, entity, *, amount, currency: str) -> tuple[dict, str]:
    """The card to fill for this charge, and a sentence that says which, "" for the vault's own.

    With the switch off: the vault's card (`payments._open_card`), as always. With it on: the
    card already made for this charge, if it has one still open, else a new one."""
    p = _payments()
    if not await asyncio.to_thread(is_on, who):
        return await asyncio.to_thread(p._open_card, chosen, entity), ""
    stripe = await asyncio.to_thread(p.stripe_for, who)
    vault = await asyncio.to_thread(p._open_card, chosen, entity)
    holder_name = _holder_name(vault.get("name") or "", entity)[0]
    vault = None
    fresh = await asyncio.to_thread(
        lambda: _models().CardCharge.objects.filter(id=charge.id).first())
    if fresh is not None and fresh.issued_id and fresh.issued_retired_at is None:
        made_id = fresh.issued_id
    else:
        row = await asyncio.to_thread(p.settings_of, who)
        card_currency = (row.issuing_currency or "eur").lower()
        limit = await limit_minor(amount, currency, card_currency)
        holder = await _holder(who, stripe, entity, holder_name)
        made = await stripe.call("POST", "issuing/cards", {
            "cardholder": holder, "currency": card_currency, "type": "virtual", "status": "active",
            "spending_controls": {"spending_limits": [{"amount": limit, "interval": "all_time"}]},
            "metadata": {"rouh_charge": str(charge.id), "merchant": (charge.merchant or "")[:100],
                         "stands_in_for": f"{chosen.brand} {chosen.last4}"}})
        made_id = str(made.get("id") or "")
        await asyncio.to_thread(
            lambda: _models().CardCharge.objects.filter(id=charge.id).update(
                issued_id=made_id, issued_last4=str(made.get("last4") or ""),
                issued_retired_at=None))
        log.info("made card %s for charge %s, limit %s %s", made_id, charge.id, limit,
                 card_currency)
        asyncio.get_running_loop().create_task(_sweep_quietly(who))
    got = await stripe.call("GET", f"issuing/cards/{made_id}", {"expand": ["number", "cvc"]})
    if not got.get("number") or not got.get("cvc"):
        await asyncio.to_thread(retire, who, charge.id, "its number could not be read")
        raise p.Refused("Stripe made the card but did not give its number, so nothing was filled.")
    limits = ((got.get("spending_controls") or {}).get("spending_limits") or [{}])
    cap = Decimal(int(limits[0].get("amount") or 0)) / 100
    cur = str(got.get("currency") or "").upper()
    note = (f" It was paid with a card made for this purchase alone, {got.get('brand') or 'a card'} "
            f"ending {got.get('last4') or ''}, which can be charged at most {cap:,.2f} {cur} in all "
            f"and is cancelled once the purchase is done; it stands in for the "
            f"{chosen.brand} ending {chosen.last4}, whose caps it counts against.")
    return _card_of(got, holder_name, entity), note


# --- its end ---------------------------------------------------------------------------------

def _cancel_sync(key: str, card_id: str) -> None:
    import httpx

    p = _payments()
    with httpx.Client(timeout=20.0) as client:
        r = client.post(f"{p.STRIPE_API}/v1/issuing/cards/{card_id}", auth=(key, ""),
                        data={"status": "canceled"})
    if r.status_code >= 400:
        try:
            said = str(((r.json() or {}).get("error") or {}).get("message") or r.status_code)
        except ValueError:
            said = str(r.status_code)
        if "already" not in said.lower() and "canceled" not in said.lower():
            raise p.Refused("Stripe said: " + said.replace(key, "[key]")[:300])


def retire(who, charge_id, why: str = "") -> bool:
    """Cancel the card made for this charge, if it has one still open. Never raises: a card that
    could not be cancelled is said in the log and tried again by the sweep."""
    p = _payments()
    m = _models()
    charge = m.CardCharge.objects.filter(**p._whose(who), id=charge_id).first()
    if charge is None or not charge.issued_id or charge.issued_retired_at is not None:
        return False
    row = p.settings_of(who)
    if not row.stripe_sealed:
        return False
    try:
        _cancel_sync(p._box().open_(row.stripe_sealed), charge.issued_id)
    except Exception as exc:  # noqa: BLE001 - the sweep tries again
        log.warning("card %s of charge %s could not be cancelled (%s): %s", charge.issued_id,
                    charge_id, why, exc)
        return False
    m.CardCharge.objects.filter(id=charge.id).update(issued_retired_at=time.time())
    log.info("cancelled card %s of charge %s: %s", charge.issued_id, charge_id, why)
    return True


#: The states in which a charge's card is done with at once.
OVER = ("void", "failed", "unpaid")


def retire_due(who=None, now: float | None = None) -> int:
    """Cancel every card whose purchase is over: failed, voided or left unpaid at once, and paid
    ones after `KEEP_DAYS`. For one person, or everyone's when `who` is None."""
    from types import SimpleNamespace

    from django.db.models import Q

    m = _models()
    now = time.time() if now is None else now
    rows = m.CardCharge.objects.filter(issued_retired_at__isnull=True).exclude(issued_id="").filter(
        Q(state__in=OVER) | Q(state="paid", at__lt=now - KEEP_DAYS * 86400))
    if who is not None:
        rows = rows.filter(org_id=who.org_id, user_id=who.user_id)
    done = 0
    for c in list(rows[:200]):
        done += retire(SimpleNamespace(org_id=c.org_id, user_id=c.user_id), c.id, f"it is {c.state}")
    return done


async def _sweep_quietly(who) -> None:
    try:
        await asyncio.to_thread(retire_due, who)
    except Exception as exc:  # noqa: BLE001 - the next one tries again
        log.warning("the card sweep stopped: %s", exc)

