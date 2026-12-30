"""What a purchase is refused for: `Refused` itself, each card's own caps, and what has been spent against them.

The caps are each card's own (`CAPS`): the most one purchase on it may be, and the most all of its
purchases may be in a day and in a calendar month, set on the Payments page. `check_card_caps`
refuses a purchase that would cross one, and `check_purchase` asks the quest's own cap and budget
after it. The states of a charge the caps count are here too (`COUNTED`), and the two small helpers
every part of Payments reads its rows with, `_models` and `_whose`, and the person's own row
(`settings_of`). None of the other parts of `rouh/payments.py` is imported here.
"""
from __future__ import annotations

import time
from decimal import Decimal

from . import clock, quests

#: What a new card's caps start at on the Payments page: the vault's one pair of caps as
#: they were (100 dollars each since 6 October 2026, so the nightly feature run's 100 a
#: run is not stopped at 50).
DEFAULT_PER_PURCHASE = Decimal("100")
DEFAULT_PER_DAY = Decimal("100")
#: The states of a charge the caps count: filled into a checkout, an order submitted at a
#: shop that takes the card after it, its Pay pressed and awaiting the page's confirmation,
#: waiting for the owner's bank approval, paid, or pressed and never confirmed either way.
#: "void" never went through, "failed" was declined, and "unpaid" was an order submitted
#: and never paid.
COUNTED = ("filled", "submitted", "confirming", "bank", "paid", "unconfirmed")
#: The states of a charge whose Pay is not pressed yet.
UNPRESSED = ("filled", "submitted")
#: The states of a charge whose Pay was pressed and is not confirmed yet.
PRESSED = ("confirming", "bank")
#: A card's own caps: its field, what it is called where it is wrong, and how it is said.
CAPS = (("per_purchase", "The most a purchase", "a purchase"),
        ("per_day", "The most a day", "a day"),
        ("per_month", "The most a month", "a month"))


class Refused(ValueError):
    """A purchase or a Stripe call refused in code, with the reason, never with a card's digits.

    `fields`, when what is wrong belongs to fields of a form, maps each one's name to what
    is wrong with it, so the Payments page says each under its own field (fr_0bcd34587d67:
    "Errors should be field specific"). The reason is then all of them, one after another."""

    def __init__(self, message: str = "", fields: dict | None = None):
        self.fields = dict(fields or {})
        super().__init__(message or " ".join(self.fields.values()))


def _refuse_any(wrong: dict) -> None:
    """Refused naming every field in `wrong` at once, if there is any."""
    if wrong:
        raise Refused(fields=wrong)


# --- the rows -------------------------------------------------------------------------------


def _models():
    from . import models

    return models


def _whose(who) -> dict:
    return {"user_id": str(who.user_id), "org_id": str(who.org_id)}


def settings_of(who):
    """This person's row, made the first time. Never None."""
    row, _made = _models().PaymentSettings.objects.get_or_create(
        **_whose(who), defaults={"updated_at": time.time()})
    return row


def _save(row, **fields) -> None:
    fields["updated_at"] = time.time()
    _models().PaymentSettings.objects.filter(id=row.id).update(**fields)
    for key, value in fields.items():
        setattr(row, key, value)


# --- the caps -------------------------------------------------------------------------------


def caps_from(form: dict) -> dict:
    """A card's caps as typed, {per_purchase, per_day, per_month}, each dollars or None for
    no cap of that kind, when it is left empty. A Refused names each field that is wrong."""
    out, wrong = {}, {}
    for key, what, _said in CAPS:
        value = form.get(key)
        if value in (None, "") or not str(value).strip():
            out[key] = None
            continue
        try:
            out[key] = quests.money_of(value, what, least="0.01")
        except ValueError as exc:
            wrong[key] = str(exc)
    _refuse_any(wrong)
    return out


def set_card_caps(who, card_id, form: dict):
    """One card's own caps set, each to dollars or to none; the row, or None if there is no
    such card of theirs."""
    caps = caps_from(form)
    try:
        card_id = int(card_id)
    except (TypeError, ValueError):
        return None
    done = _models().PaymentCard.objects.filter(**_whose(who), id=card_id).update(**caps)
    return _models().PaymentCard.objects.filter(**_whose(who), id=card_id).first() if done else None


def _since(period: str) -> float:
    """When today, or this calendar month, began."""
    now = clock.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return (now.replace(day=1) if period == "month" else now).timestamp()


def card_spent(who, card, period: str, *, besides=None) -> Decimal:
    """What has been filled with this card today ("day") or this calendar month ("month"),
    voided purchases aside, and the purchase `besides` too when it is being checked again.
    A purchase from before purchases kept their card is counted by its brand and last four."""
    from django.db.models import Q, Sum

    found = _models().CardCharge.objects.filter(
        Q(card_id=card.id) | Q(card_id__isnull=True, brand=card.brand, last4=card.last4),
        **_whose(who), state__in=COUNTED, at__gte=_since(period))
    if besides is not None:
        found = found.exclude(id=besides)
    return Decimal(found.aggregate(n=Sum("amount"))["n"] or 0)


def caps_said(card) -> str:
    """A card's own caps as every message says them: "at most $100.00 a purchase and
    $100.00 a day", or "" for none."""
    said = [f"{quests.dollars(getattr(card, key))} {per}" for key, _what, per in CAPS
            if getattr(card, key) is not None]
    if not said:
        return ""
    return "at most " + (said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1])


def check_card_caps(who, card, amount: Decimal, *, besides=None) -> None:
    """Refused, saying which, if this purchase would cross one of the card's own caps.
    `besides` is the purchase's own charge when it is checked again at the order button."""
    named = f"the {card.brand} ending {card.last4}"
    if card.per_purchase is not None and amount > Decimal(card.per_purchase):
        raise Refused(f"{quests.dollars(amount)} is over {named}’s cap of "
                      f"{quests.dollars(card.per_purchase)} a purchase. Nothing was filled.")
    for key, period, when in (("per_day", "day", "today"), ("per_month", "month", "this month")):
        cap = getattr(card, key)
        if cap is None:
            continue
        spent = card_spent(who, card, period, besides=besides)
        if spent + amount > Decimal(cap):
            raise Refused(f"{quests.dollars(amount)} would take {named} to "
                          f"{quests.dollars(spent + amount)} {when}, over its cap of "
                          f"{quests.dollars(cap)} a {period} ({quests.dollars(spent)} spent "
                          f"{when}). Nothing was filled.")


def check_purchase(who, *, amount, work, card) -> Decimal:
    """The amount, if this purchase is inside every one of the card's own caps and the
    quest's; Refused saying which, if not."""
    amount = quests.money_of(amount, "amount", least="0.01")
    check_card_caps(who, card, amount)
    if work is not None:
        if amount > Decimal(work.spend_cap):
            raise Refused(f"{quests.dollars(amount)} is over “{work.title}”'s own cap of "
                          f"{quests.dollars(work.spend_cap)} a purchase. Nothing was filled.")
        if work.budget:
            cash = quests.money(work)
            if amount > cash["left"]:
                raise Refused(f"{quests.dollars(amount)} is more than is left of “{work.title}”'s "
                              f"budget ({quests.dollars(cash['left'])}). Nothing was filled.")
    return amount
