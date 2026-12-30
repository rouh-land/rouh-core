"""The card vault: a card as it is typed and checked, saved, taken out, picked for a purchase, and opened.

`card_from` checks what the owner typed, and never says a value back; `save_card` seals the whole
card. `card_in_use` picks the one to fill: the one named by its last four, else the one of the
purchase's silo (`silos_for`), else the default. `_open_card` is where a card is opened to be
filled into a checkout, and nothing else opens one for that. `billing_values` is what a checkout's
billing address is filled with, from the entity of the card that will pay. The account of it all is
in `rouh/payments.py`.
"""
from __future__ import annotations

import json
import logging
import re
import time

from . import clock
from .encryption import box as _box
from .payments_billing import ADDRESS, INVOICE, address_line, billed_to, entity_for, entity_of
from .payments_limits import Refused, _models, _refuse_any, _whose, caps_from

log = logging.getLogger("rouh.payments")

NO_CARD = "No card is in the vault. ‹owner› adds one on the Payments page in Settings."
NO_SUCH_CARD = "No card in the vault ends in those four digits."
NO_ENTITY = "Pick the billing entity this card is for, or add one first."


# --- a card as it is typed ------------------------------------------------------------------


def _digits(text) -> str:
    return re.sub(r"\D", "", str(text or ""))


def luhn(number: str) -> bool:
    total, odd = 0, False
    for ch in reversed(number):
        d = int(ch)
        if odd:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        odd = not odd
    return total % 10 == 0


def brand_of(number: str) -> str:
    n = number
    if n.startswith("4"):
        return "Visa"
    if re.match(r"^(5[1-5]|222[1-9]|22[3-9]\d|2[3-6]\d\d|27[01]\d|2720)", n):
        return "Mastercard"
    if re.match(r"^3[47]", n):
        return "American Express"
    if re.match(r"^(6011|65|64[4-9])", n):
        return "Discover"
    if re.match(r"^35(2[89]|[3-8]\d)", n):
        return "JCB"
    if re.match(r"^3(0[0-5]|[68])", n):
        return "Diners Club"
    return "Card"


def card_from(form: dict) -> dict:
    """The card as the owner typed it, checked; a Refused names each field that is wrong, never
    its value."""
    wrong = {}
    number = _digits(form.get("number"))
    if not number:
        wrong["number"] = "Type the card number."
    elif not 12 <= len(number) <= 19 or not luhn(number):
        wrong["number"] = "That card number is not a valid one. Check it and type it again."
    month = year = None
    exp = str(form.get("expiry") or "").strip()
    # MM/YY as the page writes it, or the bare digits if the slash never reached it.
    found = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{2}|\d{4})", exp) or re.fullmatch(r"(\d{2})(\d{2}|\d{4})", exp)
    if found:
        month, year = int(found.group(1)), int(found.group(2))
    else:
        try:
            month, year = int(form.get("exp_month")), int(form.get("exp_year"))
        except (TypeError, ValueError):
            pass
    if year is not None and year < 100:
        year += 2000
    now = clock.now()
    if month is None or not 1 <= month <= 12 or not 2000 <= year <= 2100:
        wrong["expiry"] = "The expiry is the month and year, such as 08/29."
    elif (year, month) < (now.year, now.month):
        wrong["expiry"] = "That card has expired."
    cvc = _digits(form.get("cvc"))
    want = 4 if brand_of(number) == "American Express" else 3
    if len(cvc) != want:
        wrong["cvc"] = f"The security code is {want} digits."
    name = " ".join(str(form.get("name") or "").split())[:120]
    if not name:
        wrong["name"] = "Give the name on the card."
    _refuse_any(wrong)
    return {"number": number, "exp_month": month, "exp_year": year, "cvc": cvc, "name": name}


# --- the vault ------------------------------------------------------------------------------


def _silo_said(who, value) -> str:
    """A silo key as picked: one of the account's, or "" for none; Refused otherwise."""
    from . import silos

    key = str(value or "").strip()
    if not key:
        return ""
    if key not in silos.keys(who.user_id, who.org_id):
        raise Refused("That silo is not one of yours. Pick one from the list, or no silo.")
    return key


def save_card(who, form: dict):
    """A new card added to the vault beside the others; the saved row, which holds no digits
    but its last four."""
    wrong = {}
    try:
        silo = _silo_said(who, form.get("silo"))
    except Refused as exc:
        wrong["silo"] = str(exc)
    entity = entity_of(who, form.get("entity"))
    if entity is None:
        wrong["entity"] = NO_ENTITY
    try:
        caps = caps_from(form)
    except Refused as exc:
        wrong.update(exc.fields)
    try:
        card = card_from(form)
    except Refused as exc:
        wrong.update(exc.fields)
    _refuse_any(wrong)
    row = _models().PaymentCard.objects.create(
        **_whose(who), sealed=_box().seal(json.dumps(card)), brand=brand_of(card["number"]),
        last4=card["number"][-4:], name=card["name"], exp_month=card["exp_month"],
        exp_year=card["exp_year"], saved_at=time.time(), silo=silo, entity_id=entity.id,
        **caps)
    card = None
    log.info("a card was saved to the vault for user %s (%s ending %s)", who.user_id,
             row.brand, row.last4)
    return row


def delete_card(who, card_id):
    """One card out of the vault; the row it was, or None if there is no such card of theirs."""
    try:
        card_id = int(card_id)
    except (TypeError, ValueError):
        return None
    row = _models().PaymentCard.objects.filter(**_whose(who), id=card_id).first()
    if row is None:
        return None
    _models().PaymentCard.objects.filter(**_whose(who), id=card_id).delete()
    log.info("a card was deleted from the vault for user %s (%s ending %s)", who.user_id,
             row.brand, row.last4)
    return row


def set_card_silo(who, card_id, silo):
    """One card made a silo's, or no silo's ("" for none); the row, or None if there is no
    such card of theirs."""
    silo = _silo_said(who, silo)
    try:
        card_id = int(card_id)
    except (TypeError, ValueError):
        return None
    done = _models().PaymentCard.objects.filter(**_whose(who), id=card_id).update(silo=silo)
    return _models().PaymentCard.objects.filter(**_whose(who), id=card_id).first() if done else None


def cards_of(who) -> list:
    """This person's cards, the most recently saved first."""
    # bounded: one person's cards, each typed by hand on the Payments page
    return list(_models().PaymentCard.objects.filter(**_whose(who)).order_by("-saved_at", "-id"))


# --- which card is filled -------------------------------------------------------------------


def _silo_of(card, have) -> str:
    """A card's silo, if it is still one of the account's: a silo deleted from under it
    leaves the card for none."""
    return card.silo if card.silo and card.silo in have else ""


def _pick(cards: list, have, silos=()):
    """Out of `cards` (most recent first): the most recent of the first of `silos` that has
    one, else the default (the most recent card for no silo, else the most recent)."""
    for key in silos or ():
        for c in cards:
            if _silo_of(c, have) == key:
                return c
    return next((c for c in cards if not _silo_of(c, have)), cards[0])


def card_in_use(who, last4=None, silos=()):
    """The card to fill: the one ending in `last4` if it is said, else the card of the first
    of `silos` that has one, else the default (`_pick`). Refused if there is none."""
    from . import silos as silo_store

    cards = cards_of(who)
    if not cards:
        raise Refused(NO_CARD)
    said = _digits(last4)
    if said:
        cards = [c for c in cards if c.last4 == said[-4:]]
        if not cards:
            raise Refused(NO_SUCH_CARD + " The vault holds "
                          + ", ".join(f"{c.brand} ending {c.last4}" for c in cards_of(who)) + ".")
        return cards[0]
    return _pick(cards, set(silo_store.keys(who.user_id, who.org_id)), silos)


def silos_for(who, *, work=None, chat: str = "", run_id: str = "") -> list[str]:
    """The silos a purchase is made in, for picking its card: its quest's task's, else its
    chat's, else its run's; [] when none says. Never stops a purchase: a lookup that fails
    is no silo."""
    from . import silos

    uid, oid = str(who.user_id), str(who.org_id)
    try:
        if work is not None and work.task_id:
            got = silos.of_owner(uid, oid, "task", work.task_id)[0]
            if got:
                return got
        if chat:
            got = silos.of_chat(uid, oid, chat)[0]
            if got:
                return got
        if run_id:
            return silos.run_silos(uid, oid, [run_id]).get(str(run_id), [])
    except Exception:  # noqa: BLE001 - the default card is filled instead
        log.warning("a purchase's silo could not be read for user %s", uid, exc_info=True)
    return []


def card_said(who, card) -> str:
    """A card as a tool or a message names it: its brand and last four, and its silo's name."""
    from . import silos

    info = silos.by_key(who.user_id, who.org_id).get(card.silo) if card.silo else None
    return f"{card.brand} ending {card.last4}" + (f" ({info.name})" if info else "")


def billing_values(who, last4=None, chat: str = "") -> tuple[dict | None, str]:
    """What a checkout's billing address is filled with (`browsing.Desk.fill_shipping`,
    `fill_billing`): the billing entity of the card that will pay, picked as fill_card picks
    it, with the owner's own name and phone as the person buying. Never the delivery address
    (fr_cd4ba48083df). (None, why) when there is no card, or its card has no billing entity
    with an address; a card's digits are never in it."""
    from . import shipping

    try:
        in_silos = [] if _digits(last4) else silos_for(who, chat=chat)
        card = card_in_use(who, last4, in_silos)
    except Refused as exc:
        return None, str(exc)
    entity = entity_for(who, card)
    if entity is None or not entity.line1:
        return None, (f"the {card_said(who, card)} has no billing entity with an address in the "
                      "vault")
    rec = shipping.recipient(who)
    first, _, last = (rec.get("name") or card.name or "").partition(" ")
    values = {k: getattr(entity, k) for k in ADDRESS}
    values.update({k: getattr(entity, k) for k, _label in INVOICE})
    values.update(given_name=first, family_name=last, phone=rec.get("phone") or "",
                  billed_to=billed_to(entity), address=address_line(entity),
                  card=card_said(who, card))
    return values, ""


def _open_card(row, entity=None) -> dict:
    """The card itself, for `fill_card` and `fill_card_in_run` and nothing else, with its
    billing entity's address and company details in place of anything sealed with it."""
    if row is None or not row.sealed:
        raise Refused(NO_CARD)
    card = json.loads(_box().open_(row.sealed))
    if entity is not None:
        card["address"] = {k: getattr(entity, k) for k in ADDRESS}
        card["invoice"] = {k: getattr(entity, k) for k, _label in INVOICE}
    # A card typed before the split (migration 0092 moved it as it was) names its parts
    # month, year and csc.
    card.setdefault("exp_month", card.get("month"))
    card.setdefault("exp_year", card.get("year"))
    card.setdefault("cvc", card.get("csc"))
    card.setdefault("address", {})
    return card
