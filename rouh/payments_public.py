"""What the Payments page draws, and the one line a tool may read of it: never a card's number or code.

`public` is the whole page: the billing entities, each card's brand, last four, name, expiry, silo,
entity and caps, the masked Stripe key, the webhook, the purchases and the money in. `status_line` is
the brand, the last four and the caps in words.
"""
from __future__ import annotations

import time
from decimal import Decimal

from . import clock, purchase_cards, quests
from .payments_billing import ADDRESS, carry_over, entities_of, invoice_lines
from .payments_cards import _pick, _silo_of, cards_of
from .payments_limits import (
    CAPS, DEFAULT_PER_DAY, DEFAULT_PER_PURCHASE, _models, _whose, card_spent, settings_of)

#: The permissions the restricted key is made with, as the page lists them.
STRIPE_PERMISSIONS = {
    "write": ["Products", "Prices", "Payment Links", "Checkout Sessions", "Webhook Endpoints",
              "Issuing Cards", "Issuing Cardholders"],
    "read": ["Balance", "Charges", "Payment Intents", "Customers", "Events"],
    "none": ["Payouts", "Transfers", "Account settings", "everything else"],
}


def _day(ts: float) -> str:
    return clock.moment(ts).strftime("%-d %b %Y, %H:%M")


def _expiry(card) -> str:
    return f"{card.exp_month:02d}/{card.exp_year % 100:02d}" if card.exp_month else ""


def _caps_public(who, card) -> dict:
    """A card's own caps as the Payments page draws them: each "100.00" or None, and what
    is spent against the day's and the month's so far."""
    out = {key: (f"{Decimal(getattr(card, key)):.2f}" if getattr(card, key) is not None else None)
           for key, _what, _said in CAPS}
    if card.per_day is not None:
        out["spent_day"] = f"{card_spent(who, card, 'day'):,.2f}"
    if card.per_month is not None:
        out["spent_month"] = f"{card_spent(who, card, 'month'):,.2f}"
    return out


def public(who) -> dict:
    """Everything the Payments page shows: the billing entities, each card's brand, last
    four, name, expiry, silo, entity and caps, never its number or code; and the account's silos
    to pick from."""
    from . import silos

    m = _models()
    row = settings_of(who)
    carry_over(who)
    entities = entities_of(who)
    cards = cards_of(who)
    known = {e.id for e in entities}
    every_silo = silos.of(who.user_id, who.org_id)
    have = {s.key: s for s in every_silo}
    default = _pick(cards, have) if cards else None
    now = time.time()
    charges = list(m.CardCharge.objects.filter(**_whose(who)).order_by("-at")[:60])
    money_in = list(m.LongWorkLedger.objects.filter(**_whose(who), by="stripe").order_by("-at")[:60])
    every = quests.all_of(who)
    titles = {w.id: f"Quest {w.task_number} {w.title}" for w in every}
    hrefs = {w.id: quests.address(w) for w in every}
    return {
        "cards": [{"id": c.id, "brand": c.brand, "last4": c.last4, "name": c.name,
                   "expiry": _expiry(c), "saved": _day(c.saved_at) if c.saved_at else "",
                   "silo": have[_silo_of(c, have)].chip() if _silo_of(c, have) else None,
                   "default": c is default,
                   "caps": _caps_public(who, c),
                   "entity": c.entity_id if c.entity_id in known else None} for c in cards],
        "new_caps": {"per_purchase": f"{DEFAULT_PER_PURCHASE:.2f}",
                     "per_day": f"{DEFAULT_PER_DAY:.2f}", "per_month": None},
        "entities": [{"id": e.id, "label": e.label, "company": e.company, "vat": e.vat,
                      "reg_number": e.reg_number, "email": e.email,
                      "address": {k: getattr(e, k) for k in ADDRESS},
                      "lines": invoice_lines(e),
                      "cards": sum(1 for c in cards if c.entity_id == e.id)} for e in entities],
        "silos": [s.chip() for s in every_silo],
        "stripe": ({"hint": row.stripe_hint, "mode": row.stripe_mode,
                    "saved": _day(row.stripe_saved_at) if row.stripe_saved_at else ""}
                   if row.stripe_sealed else None),
        "webhook": ({"url": row.hook_url, "id": row.hook_id,
                     "saved": _day(row.hook_saved_at) if row.hook_saved_at else ""}
                    if row.hook_sealed else None),
        "permissions": STRIPE_PERMISSIONS,
        "issuing": purchase_cards.public(who),
        "charges": [{"id": c.id, "merchant": c.merchant, "amount": f"{c.amount:,.2f}",
                     "currency": c.currency, "reason": c.reason, "state": c.state,
                     "work": titles.get(c.work_id, "") if c.work_id else "",
                     "work_href": hrefs.get(c.work_id, "") if c.work_id else "",
                     "card": f"{c.brand} ····{c.last4}", "billed_to": c.billed_to,
                     "own_card": c.issued_last4,
                     "own_card_open": bool(c.issued_id) and c.issued_retired_at is None,
                     "placed": bool(c.placed_at), "bought": c.bought, "words": c.words,
                     "submitted": bool(c.submitted_at), "task": c.task_ref,
                     "pressed": bool(c.pressed_at), "outcome": c.outcome,
                     "billing_address": c.billing_address, "delivered_to": c.delivered_to,
                     "when": quests._when(c.at, now)}
                    for c in charges],
        "money_in": [{"id": e.id, "amount": f"{e.amount:,.2f}", "currency": e.currency,
                      "what": e.what, "work": titles.get(e.work_id, "") if e.work_id else "",
                      "when": quests._when(e.at, now)} for e in money_in],
    }


def status_line(who) -> str:
    """The payments status a tool may read: the brand, the last four and the caps, only."""
    p = public(who)
    labels = {e["id"]: e["label"] for e in p["entities"]}
    cards = [f"{c['brand']} ending {c['last4']}" + (f" ({c['silo']['name']})" if c["silo"] else "")
             + (f", billed to {labels[c['entity']]}" if c["entity"] in labels else "")
             + _caps_line(c["caps"]) for c in p["cards"]]
    default = next((cards[i] for i, c in enumerate(p["cards"]) if c["default"]), "")
    card = (f"Card: {cards[0]}." if len(cards) == 1
            else f"Cards: {'; '.join(cards)}. Unless another is named, a purchase in a silo fills "
                 f"that silo's card, and otherwise the {default}."
            if cards else "Card: none in the vault.")
    entities = " ".join(f"{e['label']}: " + "; ".join(e["lines"]) + "."
                        for e in p["entities"])
    stripe = (f"Stripe: a {p['stripe']['mode']} restricted key is set"
              + (", and its webhook is made." if p["webhook"] else ", with no webhook yet.")
              if p["stripe"] else "Stripe: no key is set.")
    return (f"{card} " + (f"Billing entities, whose details a checkout is filled with for "
                          f"their cards: {entities} " if entities else "")
            + f"A purchase over one of its card's caps is refused.{purchase_cards.said_line(who)} "
            + stripe)


def _caps_line(caps: dict) -> str:
    """A card's caps as the payments tool says them, from `_caps_public`."""
    said = []
    for key, _what, per in CAPS:
        if caps.get(key) is None:
            continue
        spent = caps.get({"per_day": "spent_day", "per_month": "spent_month"}.get(key, ""))
        when = "today" if key == "per_day" else "this month"
        said.append(f"${caps[key]} {per}" + (f" (${spent} spent {when})" if spent else ""))
    if not said:
        return ", no caps of its own: nothing limits what it is charged"
    return ", its caps at most " + (said[0] if len(said) == 1
                                    else ", ".join(said[:-1]) + " and " + said[-1])
