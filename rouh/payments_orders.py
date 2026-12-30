"""The order button, pressed for a purchase the owner asked for, and what became of the payment.

`place_order` checks the page as it is about to be pressed and presses it; `_submit` is the first of
its two presses at a shop that takes the card only on its payment provider's page afterwards; and
`settle` writes down and tells, once each, what the page then says: paid, declined, waiting for the
owner's bank, or never confirmed. What authorizes a purchase and how a page is read is
`rouh/purchases.py`.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from decimal import Decimal
from urllib.parse import urlsplit

from . import purchase_cards, quests
from .payments_billing import address_line, billed_to, billing_wrong, entity_for
from .payments_cards import _digits, card_in_use, card_said, silos_for
from .payments_checkout import task_ref
from .payments_limits import PRESSED, UNPRESSED, Refused, _models, _whose, check_card_caps
from .payments_unpaid import tell, unconfirmed_said, void_charge

log = logging.getLogger("rouh.payments")


async def place_order(who, desk, chat: str, args: dict, *, phone=None,
                      public_url: str = "") -> str:
    """Press the order button of the purchase the owner authorized on the page open in the live
    browser, once everything `rouh/purchases.py` asks is true; then write it down and tell them.

    Checked here, against what the page shows when the button is about to be pressed
    (`browsing.Desk.place_order`): the card was filled from the vault for this purchase; the
    order total read off the page is inside the card's own caps and within 10% of what was
    expected for the basket; the delivery address shown is one of the owner's shipping
    options; and the billing address shown is the card's billing entity's, never the
    delivery address in its place (`billing_wrong`, fr_cd4ba48083df). Any of them not true
    is a refusal that says which, and nothing is pressed.

    At a shop that takes the card only on its payment provider's page, after its own order
    button, the first press is that button, before any card: the page must show a card
    picked as the way to pay and no card fields, and the caps are those of the card that
    will pay (`_submit`). The second is the provider's Pay, after fill_card there, with the
    same total and cap checks; the address was the shop's page's to show.
    """
    from . import browsing, purchases, shipping, silos, untrusted

    def stop(why: str) -> str:
        return untrusted.ours(f"{browsing.STOPPED} The next step, to place the order, is "
                              f"refused: {why}")

    if desk is None or not desk.where(who)[0]:
        return untrusted.ours("The live browser is not open on a checkout page.")
    purchase = desk.purchase_here(who)
    if purchase is None:
        return stop("no purchase ‹owner› asked for ‹himself› covers this site. If ‹he› asked for it in "
                    "‹his› own words, call authorize_purchase with them; if not, hand the browser "
                    "over, since the order button is ‹his›.")
    m = _models()
    options = await asyncio.to_thread(
        lambda: [shipping.view(r) for r in shipping.option_rows(who, silos.limit_now())])
    said_total = purchases.number(re.sub(r"[^\d.,\s']", "", str(args.get("total") or "")))
    if purchase.charge_id is None:
        return await _submit(who, desk, chat, args, purchase, options, said_total, stop,
                             public_url=public_url)
    charge = await asyncio.to_thread(
        lambda: m.CardCharge.objects.filter(**_whose(who), id=purchase.charge_id).first())
    if charge is not None and charge.state in PRESSED + ("unconfirmed",):
        return stop(f"its payment was already pressed (charge #{charge.id}) and is "
                    + ("waiting for ‹owner›'s bank approval" if charge.state == "bank" else
                       "awaiting the page's confirmation" if charge.state == "confirming" else
                       "not confirmed either way")
                    + ". Pressing again could pay it twice. Never say it is paid until the "
                      "page confirms it.")
    if charge is None or charge.state not in UNPRESSED or getattr(charge, "placed_at", None):
        return stop("the card fill for it was voided or has already been used for an order. "
                    "Fill the card again with fill_card.")
    if charge.state == "submitted":
        return stop(f"the order was already submitted at {purchase.site} and waits to be paid, "
                    "and the card is not in yet. Fill it with fill_card on the payment page the "
                    "shop sent the browser to, then press that page's Pay button with "
                    "place_order.")
    card = await asyncio.to_thread(
        lambda: m.PaymentCard.objects.filter(**_whose(who), id=charge.card_id).first())
    if card is None:
        return stop("the card it was filled with is no longer in the vault.")
    work = await asyncio.to_thread(
        lambda: m.LongWork.objects.filter(**_whose(who), id=charge.work_id).first()
        if charge.work_id else None)
    entity = await asyncio.to_thread(entity_for, who, card)
    named = await asyncio.to_thread(card_said, who, card)
    seen: dict = {}

    async def check(text: str, pay: dict) -> str:
        total, lines = purchases.total_of(text, charge.currency)
        if total is None:
            return stop(f"the order total in {charge.currency} could not be read off this page. "
                        + ("Read the payment page again; if it shows no amount to pay, hand the "
                           "browser over." if purchase.submitted_at else
                           "Go on to the page that shows the order's total and delivery address, "
                           "the last one before the order button, or hand the browser over."))
        where = "; ".join(f"\u201c{w[:80]}\u201d" for w in lines)
        if said_total is not None and abs(said_total - total) > Decimal("0.01"):
            return stop(f"the page's total reads {total} {charge.currency} ({where}), not "
                        f"{said_total}. Read the page again.")
        try:
            await asyncio.to_thread(check_card_caps, who, card, total, besides=charge.id)
        except Refused as exc:
            return stop(str(exc).replace("Nothing was filled.", "Nothing was pressed.")
                        + " Hand the browser over.")
        if work is not None and total > Decimal(work.spend_cap):
            return stop(f"{total} {charge.currency} is over “{work.title}”'s own cap of "
                        f"{quests.dollars(work.spend_cap)} a purchase.")
        if not purchases.close_enough(total, purchase.amount):
            return stop(f"the page's total, {total} {charge.currency} ({where}), is more than "
                        f"{int(purchases.CLOSE * 100)}% away from the {purchase.amount} "
                        f"{purchase.currency} expected for this basket. Check the basket; if "
                        "the price really changed, tell ‹owner› and ask, or hand the browser over.")
        if purchase.submitted_at:
            # The shop's own page showed both addresses when the order was submitted; a
            # payment provider's page shows only what is paid.
            seen.update(total=total, where=where, label=purchase.delivered_to)
            return ""
        option = purchases.address_shown(text, options)
        if option is None:
            return stop("the delivery address on this page is not one of ‹owner›'s shipping "
                        "options. Fill it with fill_shipping, or hand the browser over.")
        wrong = billing_wrong(entity, text, pay, f"the {named}")
        if wrong:
            return stop(wrong)
        seen.update(total=total, where=where, label=option.get("label") or "",
                    delivered=shipping.place_line(option))
        return ""

    try:
        got = await desk.place_order(who, chat, args.get("ref"), check)
    except browsing.CannotBrowse as exc:
        return untrusted.ours(f"Nothing was pressed: {exc}.")
    if not got.get("pressed"):
        said = str(got.get("said") or "Nothing was pressed.")
        if purchase.awaiting:
            said += (f" The order is submitted at {purchase.site} and still unpaid: if it cannot "
                     "be paid, tell ‹owner› plainly that an unpaid order exists there, and hand "
                     "the browser over.")
        return untrusted.ours(said)
    total, now = seen["total"], time.time()
    billing = address_line(entity) if entity is not None else ""
    delivered = seen.get("delivered") or charge.delivered_to or ""
    if purchase.submitted_at:
        billing = charge.billing_address or billing
    # Pressed, and not paid: paid is what the page confirms (`settle`), never the press.
    await asyncio.to_thread(
        lambda: m.CardCharge.objects.filter(id=charge.id).update(
            state="confirming", pressed_at=now, amount=total, bought=purchase.what[:400],
            words=purchase.words[:1000], billing_address=billing[:400],
            delivered_to=(delivered or seen.get("label") or "")[:400]))
    if work is not None:
        await asyncio.to_thread(
            lambda: m.LongWorkLedger.objects.filter(**_whose(who), ref=f"card-{charge.id}")
            .update(amount=total))
    purchase.pressed_at, purchase.outcome = now, ""
    log.info("the payment was pressed at %s for %s %s with the card ending %s (charge %s), on "
             "the person's words; awaiting the page's confirmation", charge.merchant, total,
             charge.currency, card.last4, charge.id)
    outcome, words = got.get("outcome") or "", got.get("words") or ""
    if outcome:
        await settle(who, purchase, outcome, words)
    if purchase.confirming:
        desk.watch(who, purchase)
        # The first answer, if the page gives one soon: most do within seconds.
        waited = time.time() + purchases.CONFIRM_WAIT
        while purchase.confirming and purchase.outcome == "" and time.time() < waited:
            await asyncio.sleep(0.5)
    page = got.get("page") or ""
    if not isinstance(page, untrusted.Ours):
        # The page as it is now, in its own box: only the sentences before it are Rouh's.
        page = untrusted.wrap(page, untrusted.SOURCES["browser"])
    head = (f"Pressed {got.get('name')} for {purchase.what} at {charge.merchant}, {total} "
            f"{charge.currency} (the page's total, {seen['where']}), with the {named}; charge "
            f"#{charge.id}. ")
    if purchase.placed_at is not None:
        billed = (charge.billed_to or "") + (f", {billing}" if billing else "")
        said = (head + "The page confirmed it: it is paid, recorded with ‹his› words, and ‹owner› "
                "was told in one notice. Say it in the chat in one short line: what was "
                "ordered, where, for how much, on which card, who it was billed to"
                + (f" ({billed})" if billed else "") + " and where it goes"
                + f" ({delivered or seen.get('label') or '‹his› shipping option'}).")
    elif purchase.outcome == "failed":
        said = (head + "The page says the payment did not go through: \u201c"
                + purchase.said_words.rstrip(". ") + "\u201d. It is recorded as failed, off the caps, and ‹owner› was told at once. Tell "
                "‹him› in one line exactly what the page says; do not press again unless ‹he› asks"
                + (f", and that the order is still at {purchase.site}, unpaid"
                   if purchase.submitted_at else "") + ".")
    elif purchase.outcome == "bank":
        said = (head + "Nothing is paid yet: the page now asks for ‹owner›'s bank approval "
                "(3-D Secure, ‹his› bank's app or a code), and ‹he› was sent it on Telegram with the "
                "amount and the link. Hand the browser over now with hand_over, saying so, and "
                "never type the code. Do not say it is paid: the browser keeps watching the "
                "page, and only its confirmation makes it paid; ‹he› gets one notice then.")
    else:
        said = (head + "It is pressed and awaiting confirmation: nothing is paid until the "
                "page confirms it. The browser keeps watching the page; ‹owner› gets one notice "
                "once it is confirmed, and is told at once if ‹his› bank asks for ‹him› or it "
                "fails. Say it is pressed and awaiting confirmation, never that it is paid; if "
                "the page asks for anything only ‹he› can do, hand the browser over.")
    return untrusted.ours(said + "\n\n" + page)


async def settle(who, purchase, outcome: str, words: str = "") -> bool:
    """What became of a purchase whose Pay was pressed, written down and told, once each
    (`rouh/purchases.py`, "Paid means confirmed"):

    - "paid": the page confirmed it. The charge "paid" with `placed_at`, and the owner's one
      notice for the order.
    - "failed": the page says it was declined. The charge "failed" with the page's words,
      off the caps and out of its quest's ledger, and the owner told at once.
    - "bank": the page asks for their bank's approval, a code or a captcha. The charge
      "bank", and the owner sent it on Telegram at once with the amount, the shop and the link.
    - "remind": their bank still waits after `purchases.REMIND_MINUTES`: one reminder.
    - "unconfirmed": nothing was seen either way before the browser closed or the
      authorization ran out. The charge "unconfirmed", and the owner told at once to check.

    True when it changed something."""
    from . import notices, purchases

    m = _models()
    if purchase.charge_id is None:
        return False
    cid, now = purchase.charge_id, time.time()
    words = " ".join(str(words or "").split())[:300]
    charge = await asyncio.to_thread(
        lambda: m.CardCharge.objects.filter(**_whose(who), id=cid).first())
    if charge is None:
        return False
    total, currency = charge.amount, charge.currency
    base = str(notices.hooks.public_url or "").rstrip("/")
    if outcome == "paid":
        done = await asyncio.to_thread(
            lambda: m.CardCharge.objects.filter(**_whose(who), id=cid, state__in=PRESSED,
                                                placed_at__isnull=True)
            .update(state="paid", placed_at=now, outcome=words))
        purchase.placed_at, purchase.outcome = now, "paid"
        if not done:
            return False
        card = await asyncio.to_thread(
            lambda: m.PaymentCard.objects.filter(**_whose(who), id=charge.card_id).first())
        named = (await asyncio.to_thread(card_said, who, card) if card is not None else
                 f"{charge.brand} ending {charge.last4}")
        billed = (charge.billed_to or "") + (f", {charge.billing_address}"
                                             if charge.billing_address else "")
        log.info("the payment at %s for %s %s was confirmed by the page (charge %s)",
                 charge.merchant, total, currency, cid)
        await tell(None, f"\U0001f6d2 Rouh ordered {purchase.what} at {charge.merchant} for "
                         f"{total} {currency} on your {named}, and "
                         + (f"Shopify confirmed it is paid ({words})" if words.startswith("Shopify order")
                            else "the page confirmed it is paid")
                         + (f".\nBilled to {billed}" if billed else "")
                         + f".\nDelivered to {charge.delivered_to or 'your address'}."
                         + f"\nYou asked: \u201c{purchase.words[:300]}\u201d"
                         + (f"\n\n{base}/settings/payments" if base else ""), who=who)
        return True
    if outcome == "failed":
        done = await asyncio.to_thread(
            lambda: m.CardCharge.objects.filter(**_whose(who), id=cid, state__in=PRESSED)
            .update(state="failed", outcome=words))
        purchase.outcome, purchase.said_words = "failed", words
        purchase.told_unpaid = True
        purchase.expires_at = min(purchase.expires_at, now)
        if not done:
            return False
        await asyncio.to_thread(
            lambda: m.LongWorkLedger.objects.filter(**_whose(who), ref=f"card-{cid}").delete())
        await asyncio.to_thread(purchase_cards.retire, who, cid, "the payment failed")
        log.warning("the payment at %s for %s %s failed (charge %s): %s", charge.merchant,
                    total, currency, cid, words)
        await tell(None, f"\u274c The payment at {charge.merchant} did not go through: {total} "
                         f"{currency}\nThe page says \u201c{words.rstrip('. ')}\u201d. "
                         "Nothing was paid"
                         + (f", and {purchase.site} still has the order, unpaid: pay it from "
                            "your account there, or ask them to cancel it."
                            if purchase.submitted_at else ".")
                         + (f"\n\n{base}/settings/payments" if base else ""),
                   who=who, at_once=True)
        return True
    if outcome == "bank":
        done = await asyncio.to_thread(
            lambda: m.CardCharge.objects.filter(**_whose(who), id=cid, state="confirming")
            .update(state="bank", outcome=words))
        purchase.outcome, purchase.said_words = "bank", words
        purchase.bank_at = purchase.bank_at or now
        if not done:
            return False
        log.info("the payment at %s for %s %s waits for the person's bank approval (charge %s)",
                 charge.merchant, total, currency, cid)
        await tell(None, purchases.bank_said(purchase, total, currency, words,
                                             f"{base}/browser" if base else ""),
                   who=who, link="/browser", at_once=True, key=f"bank:{cid}")
        return True
    if outcome == "remind":
        if purchase.outcome != "bank" or purchase.placed_at is not None:
            return False
        await tell(None, purchases.remind_said(purchase, total, currency,
                                               f"{base}/browser" if base else ""),
                   who=who, link="/browser", at_once=True, key=f"bank-remind:{cid}")
        return True
    if outcome == "unconfirmed":
        done = await asyncio.to_thread(
            lambda: m.CardCharge.objects.filter(**_whose(who), id=cid, state="confirming")
            .update(state="unconfirmed", outcome=words))
        purchase.outcome = "unconfirmed"
        if not done:
            return False
        log.warning("the payment at %s for %s %s was never confirmed (charge %s): %s",
                    charge.merchant, total, currency, cid, words)
        await tell(None, unconfirmed_said(charge, words), who=who, link="/settings/payments",
                   at_once=True)
        return True
    return False


async def _submit(who, desk, chat: str, args: dict, purchase, options: list, said_total,
                  stop, *, public_url: str = "") -> str:
    """The order button of a shop that takes the card on its payment provider's page after
    it, pressed before any card is filled (`rouh/purchases.py`, "Shops that take the card
    after the order button").

    Only when the page shows a card picked as the way to pay and no card fields: a page with
    card fields is fill_card's first. The card that will pay is picked now, as fill_card
    picks it, and the page's total is checked against its caps and the basket, the delivery
    address against the owner's options and the billing address against the card's billing
    entity (`billing_wrong`), exactly as for any order. Its one charge is written before the
    press, as "submitted", with both addresses, and filled into on the payment page afterwards.
    """
    from . import browsing, purchases, shipping, untrusted

    m = _models()
    try:
        in_silos = ([] if _digits(args.get("card")) else
                    await asyncio.to_thread(silos_for, who, chat=chat))
        chosen = await asyncio.to_thread(card_in_use, who, args.get("card"), in_silos)
        entity = await asyncio.to_thread(entity_for, who, chosen)
        named = await asyncio.to_thread(card_said, who, chosen)
    except Refused as exc:
        return stop(f"{exc} Nothing was pressed.")
    currency = purchase.currency
    seen: dict = {}

    async def check(text: str, pay: dict) -> str:
        if pay.get("card_fields"):
            return stop("the card was not filled for this purchase, and this page has card "
                        "fields. Fill them with fill_card first, then press the order button "
                        "with place_order.")
        card, method = purchases.card_method(pay.get("picked") or [], text)
        if not card:
            return stop("the card was not filled for this purchase, and this page does not show "
                        "a card picked as the way to pay"
                        + (f" (it shows {method!r})" if method else "")
                        + ". Pick the shop's credit or debit card payment and come back to this "
                          "page, or, where the page has card fields, fill them with fill_card. "
                          "Any other way to pay is ‹owner›'s: hand the browser over.")
        total, lines = purchases.total_of(text, currency)
        if total is None:
            return stop(f"the order total in {currency} could not be read off this page. Go on "
                        "to the page that shows the order's total and delivery address, the "
                        "last one before the order button, or hand the browser over.")
        where = "; ".join(f"\u201c{w[:80]}\u201d" for w in lines)
        if said_total is not None and abs(said_total - total) > Decimal("0.01"):
            return stop(f"the page's total reads {total} {currency} ({where}), not "
                        f"{said_total}. Read the page again.")
        try:
            await asyncio.to_thread(check_card_caps, who, chosen, total)
        except Refused as exc:
            return stop(str(exc).replace("Nothing was filled.", "Nothing was pressed.")
                        + " Hand the browser over.")
        if not purchases.close_enough(total, purchase.amount):
            return stop(f"the page's total, {total} {currency} ({where}), is more than "
                        f"{int(purchases.CLOSE * 100)}% away from the {purchase.amount} "
                        f"{purchase.currency} expected for this basket. Check the basket; if "
                        "the price really changed, tell ‹owner› and ask, or hand the browser over.")
        option = purchases.address_shown(text, options)
        if option is None:
            return stop("the delivery address on this page is not one of ‹owner›'s shipping "
                        "options. Fill it with fill_shipping, or hand the browser over.")
        wrong = billing_wrong(entity, text, pay, f"the {named}")
        if wrong:
            return stop(wrong)
        merchant = (" ".join(str(args.get("merchant") or "").split())[:120]
                    or urlsplit(desk.where(who)[0]).hostname or purchase.site)
        now = time.time()
        # Written before the press, so the caps count it whatever the shop does next.
        seen["charge"] = await asyncio.to_thread(
            lambda: m.CardCharge.objects.create(
                **_whose(who), merchant=merchant, amount=total, currency=currency,
                reason=purchase.what[:400], brand=chosen.brand, last4=chosen.last4,
                state="submitted", at=now, billed_to=billed_to(entity), card_id=chosen.id,
                submitted_at=now, bought=purchase.what[:400], words=purchase.words[:1000],
                task_ref=task_ref(args.get("task")),
                billing_address=address_line(entity)[:400] if entity is not None else "",
                delivered_to=shipping.place_line(option)[:400]))
        seen.update(total=total, where=where, option=option, method=method)
        return ""

    try:
        got = await desk.place_order(who, chat, args.get("ref"), check)
    except browsing.CannotBrowse as exc:
        got = {"pressed": False, "said": f"Nothing was pressed: {exc}."}
    charge = seen.get("charge")
    if not got.get("pressed"):
        if charge is not None:
            await asyncio.to_thread(void_charge, who, charge.id)
        said = str(got.get("said") or "Nothing was pressed.")
        return said if isinstance(said, untrusted.Ours) else untrusted.ours(said)
    total, option = seen["total"], seen["option"]
    purchase.submitted_at, purchase.submitted_total = charge.submitted_at, total
    purchase.charge_id, purchase.last4 = charge.id, chosen.last4
    purchase.delivered_to = option.get("label") or ""
    purchase.touched_at = time.time()
    log.info("an order was submitted at %s for %s %s, to be paid with the card ending %s on "
             "its payment page (charge %s), on the person's words", charge.merchant, total,
             currency, chosen.last4, charge.id)
    page = got.get("page") or ""
    if not isinstance(page, untrusted.Ours):
        page = untrusted.wrap(page, untrusted.SOURCES["browser"])
    site = got.get("site") or ""
    if got.get("bank"):
        nxt = (" The page now asks for the bank's approval, 3-D Secure or a code: that step is "
               "‹owner›'s. Hand the browser over now with hand_over, saying so, and that the order "
               "is submitted and not paid yet.")
    elif site and site != purchase.site and purchase.covers(site):
        nxt = (f" The shop sent the browser on to its payment page, on {site}. Fill the card "
               f"there with fill_card (amount {total}, currency {currency}), then press its Pay "
               "button with place_order and its ref.")
    else:
        nxt = (f" The page is still on {purchase.site}. If it shows a button that goes on to "
               "the payment, press it with click; on the payment page, fill the card with "
               f"fill_card (amount {total}, currency {currency}) and press its Pay button with "
               "place_order.")
    return untrusted.ours(
        f"Pressed {got.get('name')}: the order for {purchase.what} is submitted at "
        f"{charge.merchant} for {total} {currency} (the page's total, {seen['where']}), paid by "
        f"{seen['method'] or 'card'}, "
        + (f"billed to {billed_to(entity)}, {address_line(entity)}, " if entity is not None else "")
        + f"delivered to {shipping.place_line(option)}. "
        f"It is in the payments ledger once, as charge #{charge.id}, submitted and awaiting "
        f"payment with the {await asyncio.to_thread(card_said, who, chosen)}." + nxt
        + " Do not tell ‹owner› yet: ‹he› gets one notice once it is paid. If it cannot be paid, "
          f"tell ‹him› plainly that an unpaid order exists at {purchase.site}, and hand the "
          "browser over.\n\n" + page)
