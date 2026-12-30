"""The vault's card filled into a checkout: the one open in the live browser, and the one in a run's own.

`fill_card` is the live browser's, for work in a chat or a beat, and `fill_card_in_run` the nightly
feature run's, which presses the button that pays as well. Both check every cap first, write the
purchase down before the card is opened, take it back when nothing was filled, and say the brand and
the last four, never the card. The order button of a purchase the owner asked for is
`rouh/payments_orders.py`.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from decimal import Decimal
from urllib.parse import urlsplit

from . import purchase_cards, quests
from .payments_billing import NO_BILLING, address_line, billed_to, billing_said, entity_for
from .payments_cards import NO_CARD, _digits, card_in_use, card_said, silos_for
from .payments_limits import COUNTED, UNPRESSED, Refused, _models, _whose, check_card_caps, check_purchase
from .payments_unpaid import tell, void_charge

log = logging.getLogger("rouh.payments")


def task_ref(said) -> str:
    """A workspace task a purchase is for, as kept with it: "122", or "122-04" for a step;
    "" when nothing that reads as one was said."""
    m = re.search(r"\b(\d{1,5})(?:-(\d{1,3}))?\b", str(said or ""))
    if not m:
        return ""
    return m.group(1) + (f"-{int(m.group(2)):02d}" if m.group(2) else "")


# --- the live browser -----------------------------------------------------------------------


async def fill_card(who, desk, chat: str, args: dict, *, work_id=None,
                    phone=None, public_url: str = "") -> str:
    """Fill the checkout page open in the live browser with the vault's card.

    Checked against every cap first, written down before the fill, and told to the owner
    after it. What comes back says the brand, the last four, the merchant and the
    amount, never the card itself.
    """
    from . import untrusted

    purchase = desk.purchase_here(who) if desk is not None else None
    reason = " ".join(str(args.get("reason") or "").split())[:400] or (
        purchase.what if purchase is not None else "")
    if not reason:
        return untrusted.ours("Say why: the step of the work's plan this purchase is for.")
    currency = (str(args.get("currency") or (purchase.currency if purchase else "USD"))
                .strip().upper() or "USD")[:8]
    if purchase is not None and currency != purchase.currency:
        return untrusted.ours(f"The purchase ‹owner› authorized here is in {purchase.currency}, "
                              f"not {currency}. Fill the card in {purchase.currency}.")
    said_work = args.get("quest") or args.get("work")
    task = task_ref(args.get("task"))
    try:
        work, task = await _card_fill_work(who, said_work, task, work_id)
        own, chosen, entity, amount = await _checked_card_fill(who, purchase, args, work, chat)
    except Refused as exc:
        return untrusted.ours(str(exc))
    except ValueError as exc:
        return untrusted.ours(str(exc))
    where = desk.where(who)[0] if desk is not None else ""
    merchant = " ".join(str(args.get("merchant") or "").split())[:120] or (
        urlsplit(where).hostname or "")
    if desk is None or not where:
        return untrusted.ours("The live browser is not open on a checkout page. Open the page "
                              "first, then fill the card.")
    charge, was = await _record_card_fill(
        who, own, work, chosen, entity, amount, currency, merchant, reason, task)

    if work is not None and own is None:
        await asyncio.to_thread(
            quests.ledger_add, who, work.id, direction="out", amount=amount, currency=currency,
            what=f"Card at {charge.merchant}: {reason}"[:300], by="card", ref=f"card-{charge.id}")
    try:
        card, own_card = await purchase_cards.card_for_charge(
            who, charge, chosen, entity, amount=amount, currency=currency)
        filled = await desk.fill_card(who, chat, card)
    except Exception as exc:  # noqa: BLE001 - never says the card, only what went wrong
        log.warning("the card could not be filled for user %s: %s", who.user_id,
                    type(exc).__name__)
        await _undo_card_fill(who, charge, was)
        return untrusted.ours("The card could not be filled on that page"
                              + (f": {exc}" if isinstance(exc, Refused) else ".")
                              + (" The order is still submitted and waits to be paid."
                                 if was == "submitted" else
                                 " Nothing was recorded against the caps."))
    finally:
        card = None
    if not filled:
        await _undo_card_fill(who, charge, was)
        return _card_fill_without_fields(purchase, was)
    said = await _card_fill_finished(
        who, desk, purchase, chosen, entity, charge, was, filled, amount, currency,
        work, reason, phone, public_url)
    return said + own_card if own_card else said


async def _card_fill_work(who, said_work, task: str, work_id):
    """Resolve the quest and task before choosing a card or inspecting a charge."""
    work = None
    if said_work not in (None, "") or work_id is not None:
        work = await asyncio.to_thread(
            (lambda: quests.find(who, said_work)) if said_work not in (None, "")
            else (lambda: quests.get(who, work_id)))
        if work is None and work_id is None:
            # Not a quest: a workspace task's number, such as 122, said where a quest's
            # goes. It is kept with the purchase as the task it is for, not refused
            # (the BerryBase checkout, 17 October 2026).
            task = task or task_ref(said_work)
        elif work is None:
            raise Refused("There is no such quest. Name it by its number.")
        else:
            why_not = quests.running(work)
            if why_not and work_id is not None:
                raise Refused(f"“{work.title}”: {why_not}")
    return work, task


async def _checked_card_fill(who, purchase, args: dict, work, chat: str):
    """Reuse the purchase's card when present, then check its billing and caps."""
    # A purchase the owner asked for has one charge, whatever happens: an order submitted at
    # a shop that takes the card afterwards, or an earlier fill on this checkout, is
    # filled into again rather than written down a second time.
    own = (await asyncio.to_thread(
        lambda: _models().CardCharge.objects.filter(
            **_whose(who), id=purchase.charge_id, placed_at__isnull=True,
            state__in=COUNTED).first())
        if purchase is not None and purchase.charge_id is not None else None)
    if own is not None and own.state not in UNPRESSED:
        raise Refused("The payment for this order was already pressed and is "
                      + ("waiting for ‹owner›'s bank approval" if own.state == "bank" else
                         "awaiting the page's confirmation") + f" (charge #{own.id}). "
                      "Nothing was filled: a second payment could pay it twice.")
    if own is not None:
        if _digits(args.get("card")) and _digits(args.get("card"))[-4:] != own.last4:
            raise Refused(f"This order was submitted to be paid with the card ending "
                          f"{own.last4}, so that card is the one filled.")
        chosen = await asyncio.to_thread(
            lambda: _models().PaymentCard.objects.filter(**_whose(who), id=own.card_id).first())
        if chosen is None:
            raise Refused("The card this order was submitted with is no longer in the "
                          "vault. Nothing was filled.")
    else:
        in_silos = ([] if _digits(args.get("card")) else
                    await asyncio.to_thread(silos_for, who, work=work, chat=chat))
        chosen = await asyncio.to_thread(card_in_use, who, args.get("card"), in_silos)
    entity = await asyncio.to_thread(entity_for, who, chosen)
    if own is not None:
        amount = quests.money_of(args.get("amount"), "amount", least="0.01")
        await asyncio.to_thread(check_card_caps, who, chosen, amount, besides=own.id)
    else:
        amount = await asyncio.to_thread(check_purchase, who, amount=args.get("amount"),
                                         work=work, card=chosen)
    return own, chosen, entity, amount


async def _record_card_fill(who, own, work, chosen, entity, amount, currency: str,
                            merchant: str, reason: str, task: str):
    """Write the charge before the ledger and browser, keeping submitted totals."""
    if own is not None:
        charge, was = own, own.state
        await asyncio.to_thread(
            lambda: _models().CardCharge.objects.filter(id=own.id).update(
                state="filled",
                # A submitted order keeps the shop's total until it is paid.
                **({} if was == "submitted" else {"amount": amount}),
                **({"task_ref": task} if task and not own.task_ref else {})))
    else:
        was = ""
        charge = await asyncio.to_thread(
            lambda: _models().CardCharge.objects.create(
                **_whose(who), work_id=work.id if work else None,
                merchant=merchant or "a checkout", amount=amount, currency=currency,
                reason=reason, brand=chosen.brand, last4=chosen.last4, state="filled",
                at=time.time(), billed_to=billed_to(entity), card_id=chosen.id, task_ref=task,
                billing_address=address_line(entity)[:400] if entity is not None else ""))
    return charge, was


async def _undo_card_fill(who, charge, was: str) -> None:
    """Nothing filled: the charge as it was before, or off the caps if it is new."""
    if was:
        await asyncio.to_thread(
            lambda: _models().CardCharge.objects.filter(id=charge.id).update(state=was))
    else:
        await asyncio.to_thread(void_charge, who, charge.id)


def _card_fill_without_fields(purchase, was: str) -> str:
    """Explain the next checkout step for the order's existing state."""
    from . import untrusted

    if was == "submitted":
        return untrusted.ours(
            f"No card fields were found on this page, so nothing was filled. The order is "
            f"submitted at {purchase.site} and waits to be paid by card: go on to the "
            "payment page the shop sends you to (press its button to go on to the "
            "payment if it shows one) and fill the card there.")
    if purchase is not None:
        return untrusted.ours(
            "No card fields were found on that page, so nothing was filled and nothing was "
            "recorded. If this is the shop's last page, with the total, the delivery "
            "address, a card picked as the way to pay and the order button, and the shop "
            "takes the card on its payment page after the order, press the order button "
            "with place_order now; otherwise open the checkout's payment step first.")
    return untrusted.ours("No card fields were found on that page, so nothing was filled "
                          "and nothing was recorded. Open the checkout's payment step first.")


async def _card_fill_finished(who, desk, purchase, chosen, entity, charge, was: str,
                              filled, amount, currency: str, work, reason: str,
                              phone, public_url: str) -> str:
    """Describe the fill, retaining one notice per owner-authorized purchase."""
    from . import untrusted

    log.info("card ending %s filled at %s for %s %s (charge %s, work %s)", chosen.last4,
             charge.merchant, amount, currency, charge.id, work.id if work else "-")
    named = await asyncio.to_thread(card_said, who, chosen)
    note = desk.bill_note(who)
    apart = (f" It {note}, so the order is billed to the card's billing address and not to "
             "where it is delivered." if note else "")
    if entity is None or not entity.line1:
        apart += f" The {named} " + NO_BILLING
    if purchase is not None:
        # A purchase the owner asked for: one notice for it, when the order is placed
        # (`place_order`), not one for the card and another for the order.
        purchase.charge_id, purchase.last4 = charge.id, chosen.last4
        if was == "submitted":
            return untrusted.ours(
                f"Filled the {named} into {', '.join(filled)} on the payment page of the order "
                f"submitted at {purchase.site}, for {amount} {currency}; it is charge "
                f"#{charge.id}, the same one, for the purchase ‹owner› asked for "
                f"({purchase.said()}). Now press this page's Pay button with place_order and its "
                "ref. Do not click it.")
        return untrusted.ours(
            f"Filled the {named} into {', '.join(filled)} at {charge.merchant}, for {amount} "
            f"{currency}; recorded as charge #{charge.id} for the purchase ‹owner› asked for "
            f"({purchase.said()})." + apart + billing_said(entity)
            + " Now tick the shop's own required terms, privacy and withdrawal boxes (never a "
              "newsletter, marketing or account box), go on to the page that shows the order "
              "total and the delivery address, and press the order button with place_order "
              "and its ref. Do not click it.")
    await tell(phone, f"\U0001f4b3 Rouh filled your {named} at "
                      f"{charge.merchant} for {amount} {currency}"
                      + (f", for “{work.title}”" if work else "")
                      + (f", billed to {charge.billed_to}" if charge.billed_to else "")
                      + f".\nWhy: {reason}"
                      + (f"\n\n{public_url}/settings/payments" if public_url else ""))
    return untrusted.ours(
        f"Filled the {named} into {', '.join(filled)} at "
        f"{charge.merchant}, for {amount} {currency}; recorded as charge #{charge.id}"
        + (f" against “{work.title}”" if work else "") + ", and ‹owner› was told." + apart
        + billing_said(entity) + " The last button is still to press, and no purchase "
        "‹owner› asked for covers this site, so it is ‹his›: hand the browser over (in a beat, "
        "queue it with heartbeat_ask). If ‹he› asked for this purchase in ‹his› own words, "
        "authorize_purchase with them first, and place_order presses it after its checks.")


# --- a run's own browser --------------------------------------------------------------------


def spent_by_run(who, run_id: str) -> Decimal:
    """What a run of the one program has had filled in with the card, voided purchases aside."""
    from django.db.models import Sum

    if not run_id:
        return Decimal(0)
    found = _models().CardCharge.objects.filter(
        **_whose(who), run_id=str(run_id), state="filled").aggregate(n=Sum("amount"))["n"]
    return Decimal(found or 0)


async def fill_card_in_run(who, *, run_id: str, port: int, amount, currency: str = "USD",
                           merchant: str, reason: str, address: str = "", press: str = "",
                           phone=None, public_url: str = "", why_for: str = "") -> dict:
    """Fill the vault's card into the checkout open in a run's own browser, and press.

    For the nightly feature run (`rouh/nightly_feature.py`), which has checked its own cap
    a run and its two services before this. Here are the vault's caps, checked first; the
    purchase written down against the run before the card is opened; the card filled and
    the run's button pressed (`browsing.fill_card_over_cdp`); the owner told on Telegram. A
    fill that found no card fields voids the purchase again. Answers {"ok", "said",
    "charge"}; what is said names the brand and the last four, never the card.
    """
    from . import browsing

    reason = " ".join(str(reason or "").split())[:400]
    merchant = " ".join(str(merchant or "").split())[:120]
    currency = (str(currency or "USD").strip().upper() or "USD")[:8]
    press = " ".join(str(press or "").split())[:120]
    if not reason or not merchant:
        return {"ok": False, "said": "Say the merchant and why: the service and what it is for."}
    if not press:
        return {"ok": False, "said": "Say press: the words on the button that pays, such as "
                                     "Subscribe or Pay now. The card is filled in and that "
                                     "button pressed in one step, so the card is never left on "
                                     "the page for you to read."}
    try:
        try:
            in_silos = await asyncio.to_thread(silos_for, who, run_id=str(run_id))
            chosen = await asyncio.to_thread(card_in_use, who, None, in_silos)
            entity = await asyncio.to_thread(entity_for, who, chosen)
        except Refused:
            raise Refused(NO_CARD + " Write the service down as waiting for a card, and carry "
                          "on: a sign-up that needs no card does not wait for one.") from None
        value = await asyncio.to_thread(check_purchase, who, amount=amount, work=None,
                                        card=chosen)
    except (Refused, ValueError) as exc:
        return {"ok": False, "said": str(exc)}
    charge = await asyncio.to_thread(
        lambda: _models().CardCharge.objects.create(
            **_whose(who), work_id=None, merchant=merchant, amount=value, currency=currency,
            reason=reason, brand=chosen.brand, last4=chosen.last4, state="filled",
            at=time.time(), run_id=str(run_id), billed_to=billed_to(entity), card_id=chosen.id))
    own_card = ""
    try:
        card, own_card = await purchase_cards.card_for_charge(
            who, charge, chosen, entity, amount=value, currency=currency)
        got = await browsing.fill_card_over_cdp(port, card, address=address, press=press)
    except Exception as exc:  # noqa: BLE001 - never says the card, only what went wrong
        log.warning("the card could not be filled into run %s's browser: %s", run_id,
                    type(exc).__name__)
        await asyncio.to_thread(void_charge, who, charge.id)
        return {"ok": False, "said": "The card could not be filled in"
                + (f": {exc}" if isinstance(exc, (Refused, browsing.CannotBrowse)) else
                   f" ({type(exc).__name__}).")
                + " Nothing was recorded against the caps."}
    finally:
        card = None
    if not got["filled"]:
        await asyncio.to_thread(void_charge, who, charge.id)
        return {"ok": False, "said": "No card fields were found on that page, so nothing was "
                                     "filled and nothing was recorded. Open the checkout's "
                                     "payment step first."}
    if not got["pressed"]:
        await asyncio.to_thread(void_charge, who, charge.id)
        return {"ok": False, "said": f"No button or link saying “{press}” was found on that page, "
                                     "so nothing was pressed, the card's fields were emptied "
                                     "again and nothing was recorded. Say the button's words "
                                     "exactly as the page shows them."}
    log.info("card ending %s filled into run %s's browser at %s for %s %s (charge %s)",
             chosen.last4, run_id, merchant, value, currency, charge.id)
    named = await asyncio.to_thread(card_said, who, chosen)
    await tell(phone, f"\U0001f4b3 Rouh filled your {named} at "
                      f"{merchant} for {value} {currency}, for {why_for or 'run ' + run_id}"
                      + (f", billed to {charge.billed_to}" if charge.billed_to else "") + "."
                      f"\nWhy: {reason}"
                      + (f"\n\n{public_url}/anatomy/money/payments" if public_url else ""))
    said = (f"Filled the {named} into "
            f"{', '.join(got['filled'])} at {merchant}, for {value} {currency}, and pressed "
            f"“{press}”; recorded as charge #{charge.id}, and ‹owner› was told."
            + billing_said(entity) + " ")
    if got["cleared"]:
        said += ("The card's fields were still on the page afterwards, so they were emptied: "
                 "read the page for whether it went through. If it did not, void the charge "
                 "with nightly_pay, action void, so it is off the caps. ")
    said += f"The page is now {got['url']}" + (f" ({got['title']})" if got["title"] else "") + "."
    return {"ok": True, "said": said + own_card, "charge": charge.id}
