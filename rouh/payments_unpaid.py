"""What becomes of a purchase that was not simply paid: voided, left unpaid, or never confirmed, and the owner told.

`void_charge` takes one that never went through off the caps, and `paid_charge` is the owner saying
one did. An order submitted at a shop and then not paid is "unpaid" (`left_unpaid`), and what was
open when Rouh stopped is settled as it starts again (`tell_unpaid_after_restart`). `tell` is how
every purchase is told to the owner.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import owner, purchase_cards
from .payments_limits import COUNTED, PRESSED, UNPRESSED, _models, _whose

log = logging.getLogger("rouh.payments")


def unconfirmed_said(charge, why: str) -> str:
    return (f"\u26a0\ufe0f Payment not confirmed at {charge.merchant}: {charge.amount} "
            f"{charge.currency}\nRouh pressed Pay for {charge.bought or charge.reason}, but "
            f"{why} before the page said whether it went through. Check the shop's order or "
            "your bank, and mark it on the Payments page.")


async def left_unpaid(who, purchase, why: str) -> bool:
    """An order submitted at a shop and then not paid: its charge "unpaid", off the caps,
    and the owner told plainly that the shop has an unpaid order. Once: a charge already paid,
    voided or told is left alone."""
    from . import purchases

    m = _models()
    if purchase.charge_id is None:
        return False
    done = await asyncio.to_thread(
        lambda: m.CardCharge.objects.filter(
            **_whose(who), id=purchase.charge_id, placed_at__isnull=True,
            submitted_at__isnull=False, state__in=UNPRESSED).update(state="unpaid"))
    if not done:
        return False
    await asyncio.to_thread(purchase_cards.retire, who, purchase.charge_id, "it was left unpaid")
    log.warning("an order submitted at %s was left unpaid (charge %s): %s", purchase.site,
                purchase.charge_id, why)
    await tell(None, "\u26a0\ufe0f " + purchases.unpaid_said(purchase)
               + f" ({why[:1].upper() + why[1:]}.)"
               + (" If you paid it yourself while you had the browser, there is nothing to do."
                  if purchase.handed else ""), who=who, link="/settings/payments", at_once=True)
    return True


def unpaid_after_restart() -> list:
    """Orders submitted at a shop and not paid when Rouh last stopped: the purchase that
    would have paid them was in the browser's memory, which a restart empties. Each is
    "unpaid" now, and comes back for its owner to be told about (`tell_unpaid_after_restart`)."""
    m = _models()
    # bounded: only the orders in flight when Rouh stopped, each moved on here
    rows = list(m.CardCharge.objects.filter(submitted_at__isnull=False, placed_at__isnull=True,
                                            state__in=UNPRESSED))
    left = []
    for row in rows:
        if m.CardCharge.objects.filter(id=row.id, state__in=UNPRESSED).update(state="unpaid"):
            left.append(row)
    return left


def unconfirmed_after_restart() -> list:
    """Payments pressed and still awaiting the page's confirmation when Rouh last stopped:
    the watch on their pages went with it. Each is "unconfirmed" now. One waiting for
    the owner's bank stays "bank": they were told, and settle it on the Payments page."""
    m = _models()
    left = []
    # bounded: only the payments in flight when Rouh stopped, each moved on here
    for row in m.CardCharge.objects.filter(state="confirming"):
        if m.CardCharge.objects.filter(id=row.id, state="confirming").update(
                state="unconfirmed", outcome="Rouh restarted"):
            left.append(row)
    return left


async def tell_unpaid_after_restart() -> int:
    """Every order a restart left unpaid, and every payment it left unconfirmed, told to its
    owner plainly, once."""
    from types import SimpleNamespace

    for row in await asyncio.to_thread(unconfirmed_after_restart):
        log.warning("the payment at %s was left unconfirmed by a restart (charge %s)",
                    row.merchant, row.id)
        await tell(None, unconfirmed_said(row, "Rouh restarted"),
                   who=SimpleNamespace(org_id=row.org_id, user_id=row.user_id),
                   link="/settings/payments", at_once=True)
    left = await asyncio.to_thread(unpaid_after_restart)
    for row in left:
        log.warning("an order submitted at %s was left unpaid by a restart (charge %s)",
                    row.merchant, row.id)
        await tell(None, f"\u26a0\ufe0f Unpaid order at {row.merchant}\nRouh placed the order "
                         f"for {row.bought or row.reason} ({row.amount} {row.currency}), but it "
                         "was not paid, because Rouh restarted before paying. The shop has the "
                         "order and is waiting for the money: pay it from your account there, "
                         "or ask them to cancel it.",
                   who=SimpleNamespace(org_id=row.org_id, user_id=row.user_id),
                   link="/settings/payments", at_once=True)
    return len(left)


def paid_charge(who, charge_id) -> bool:
    """A payment the owner says went through, which the page never confirmed to Rouh: one
    waiting for their bank, or pressed and never confirmed either way."""
    done = _models().CardCharge.objects.filter(
        **_whose(who), id=charge_id, state__in=PRESSED + ("unconfirmed",)).update(
        state="paid", placed_at=time.time(), outcome=owner.say("Marked as paid by ‹owner›", who))
    return bool(done)


def void_charge(who, charge_id) -> bool:
    """A purchase that never went through: off the caps and out of its work's ledger."""
    m = _models()
    done = m.CardCharge.objects.filter(**_whose(who), id=charge_id,
                                       state__in=COUNTED).update(state="void")
    if done:
        m.LongWorkLedger.objects.filter(**_whose(who), ref=f"card-{charge_id}").delete()
        purchase_cards.retire(who, charge_id, "the purchase was voided")
    return bool(done)


async def tell(phone, text: str, *, who=None, link: str = "", at_once: bool = False,
               key: str = "") -> None:
    """The owner told: on their screen first, and on Telegram if it is left there
    (`rouh/notices.py`), or on Telegram at once too for what cannot wait (`at_once`: their
    bank's approval, a payment that failed or was left unpaid). Never a card's digits."""
    from . import notices

    if await notices.phone(text[:3500], kind="payment", who=who, link=link, key=key,
                           at_once=at_once) is None:
        log.warning("a payments message could not be given")
