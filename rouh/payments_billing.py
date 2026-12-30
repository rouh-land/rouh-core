"""Who a card's purchases are billed to: the billing entities, and the address and details an invoice carries.

Each entity (`BillingEntity`) is checked as it is typed (`entity_from`), and kept, changed and taken
out here, with the cards moved under another. What it says on an invoice, in a message and to Rouh
after a fill is here too, and `billing_wrong`, which says why an order may not be placed as the page
bills it. `carry_over` gives an entity to each card saved before there were any. The account of it is
in `rouh/payments.py`.
"""
from __future__ import annotations

import json
import logging
import re
import time

from .encryption import box as _box
from .payments_limits import Refused, _models, _refuse_any, _whose

log = logging.getLogger("rouh.payments")

#: A billing address's parts, as a card's seal and a checkout name them.
ADDRESS = ("line1", "line2", "city", "postal_code", "state", "country")
#: The company details an invoice carries when they are set, in the order they are said.
INVOICE = (("company", "Legal name"), ("vat", "VAT number"), ("reg_number", "Registration number"),
           ("email", "Invoice email"))
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _line(value, most: int = 120) -> str:
    return " ".join(str(value or "").split())[:most]


def entity_from(form: dict) -> dict:
    """A billing entity as the owner typed it, checked; a Refused names each field that is wrong."""
    wrong = {}
    label = _line(form.get("label"), 80)
    if not label:
        wrong["label"] = "Give the entity a trading name, the one you pick it by in Rouh, such as Personal."
    out = {"label": label, "company": _line(form.get("company"), 200),
           "vat": _line(form.get("vat"), 40), "reg_number": _line(form.get("reg_number"), 40),
           "email": _line(form.get("email"), 200)}
    if out["email"] and not _EMAIL.fullmatch(out["email"]):
        wrong["email"] = "That is not an email address. Leave it empty if invoices need none."
    address = form.get("address") if isinstance(form.get("address"), dict) else {}
    out.update({k: _line(address.get(k)) for k in ADDRESS})
    out["country"] = out["country"].upper()
    for key, said in (("line1", "Give the street."), ("city", "Give the city."),
                      ("postal_code", "Give the postcode."),
                      ("country", "Give the country, as its two letters, such as BG.")):
        if not out[key]:
            wrong[key] = said
    if out["country"] and not re.fullmatch(r"[A-Z]{2}", out["country"]):
        wrong["country"] = "The country is its two letters, such as BG or GB."
    _refuse_any(wrong)
    return out


def entities_of(who) -> list:
    """This person's billing entities, the first made first."""
    # bounded: one person's billing entities, each typed by hand on the Payments page
    return list(_models().BillingEntity.objects.filter(**_whose(who)).order_by("created_at", "id"))


def entity_of(who, entity_id):
    """One of this person's entities by its id, or None."""
    try:
        entity_id = int(entity_id)
    except (TypeError, ValueError):
        return None
    return _models().BillingEntity.objects.filter(**_whose(who), id=entity_id).first()


def save_entity(who, form: dict):
    """A billing entity added, or the one named by `form["id"]` changed; the row."""
    fields = entity_from(form)
    now = time.time()
    if form.get("id") not in (None, ""):
        row = entity_of(who, form.get("id"))
        if row is None:
            raise Refused("That billing entity is not one of yours.")
        _models().BillingEntity.objects.filter(**_whose(who), id=row.id).update(
            **fields, updated_at=now)
        return entity_of(who, row.id)
    return _models().BillingEntity.objects.create(**_whose(who), **fields, created_at=now,
                                                  updated_at=now)


def delete_entity(who, entity_id):
    """An entity with no cards taken out; the row it was, or None if there is no such one.
    Refused while cards are under it: they are moved or removed first."""
    row = entity_of(who, entity_id)
    if row is None:
        return None
    held = _models().PaymentCard.objects.filter(**_whose(who), entity_id=row.id).count()
    if held:
        raise Refused(f"{row.label} still has {held} card{'' if held == 1 else 's'}. Move "
                      f"{'it' if held == 1 else 'them'} to another entity or remove "
                      f"{'it' if held == 1 else 'them'} first.")
    _models().BillingEntity.objects.filter(**_whose(who), id=row.id).delete()
    return row


def set_card_entity(who, card_id, entity_id):
    """One card moved under another of this person's entities; the card, or None if there
    is no such card of theirs."""
    entity = entity_of(who, entity_id)
    if entity is None:
        raise Refused("That billing entity is not one of yours.")
    try:
        card_id = int(card_id)
    except (TypeError, ValueError):
        return None
    done = _models().PaymentCard.objects.filter(**_whose(who), id=card_id).update(
        entity_id=entity.id)
    return _models().PaymentCard.objects.filter(**_whose(who), id=card_id).first() if done else None


def invoice_lines(entity) -> list[str]:
    """What an invoice to this entity carries, only what is set: the company details and
    the address in one line."""
    if entity is None:
        return []
    lines = [f"{label}: {getattr(entity, key)}" for key, label in INVOICE if getattr(entity, key)]
    lines.append(address_line(entity))
    return lines


def address_line(entity) -> str:
    town = " ".join(x for x in (entity.postal_code, entity.city) if x)
    return ", ".join(x for x in (entity.line1, entity.line2, town, entity.state, entity.country) if x)


def billed_to(entity) -> str:
    """An entity as a purchase and a message name it: its label, and its company if that
    says something more."""
    if entity is None:
        return ""
    company = entity.company
    return entity.label + (f" ({company})" if company and company.lower() != entity.label.lower()
                           else "")


def _sealed_address(row) -> dict:
    """A card's billing address as it was sealed with it before entities, for `carry_over`
    alone: the seal is opened, the address kept and the rest let go at once."""
    try:
        card = json.loads(_box().open_(row.sealed))
    except Exception:  # noqa: BLE001 - a seal that will not open has no address to carry
        log.warning("a card's seal could not be opened to carry its address over (card %s)", row.id)
        return {}
    address = card.get("address") if isinstance(card.get("address"), dict) else {}
    card = None
    return {k: _line(address.get(k)) for k in ADDRESS}


def carry_over(who) -> None:
    """Every card saved before billing entities given one: its sealed billing address made
    an entity, cards with the same address under the same one, so nothing typed is lost.
    A card whose seal holds no address is left for the owner to put under an entity."""
    m = _models()
    # bounded: one person's cards from before entities, each typed by hand, gone once carried over
    loose = list(m.PaymentCard.objects.filter(**_whose(who), entity_id__isnull=True)
                 .order_by("saved_at", "id"))
    if not loose:
        return
    have = entities_of(who)
    labels = {e.label for e in have}
    for card in loose:
        address = _sealed_address(card)
        if not address.get("line1"):
            continue
        address["country"] = address["country"].upper()[:2]
        found = next((e for e in have if not e.company and not e.vat
                      and all(getattr(e, k) == address[k] for k in ADDRESS)), None)
        if found is None:
            label, n = "Billing address", 2
            while label in labels:
                label, n = f"Billing address {n}", n + 1
            now = time.time()
            found = m.BillingEntity.objects.create(**_whose(who), label=label, **address,
                                                   created_at=now, updated_at=now)
            have.append(found)
            labels.add(label)
            log.info("a card's billing address was carried over into entity %s for user %s",
                     found.id, who.user_id)
        m.PaymentCard.objects.filter(**_whose(who), id=card.id).update(entity_id=found.id)


def entity_for(who, card):
    """The billing entity a card belongs to, carried over first if it has none yet; or None."""
    if card.entity_id is None:
        carry_over(who)
        card = _models().PaymentCard.objects.filter(**_whose(who), id=card.id).first() or card
    return entity_of(who, card.entity_id) if card.entity_id is not None else None


def billing_said(entity) -> str:
    """What Rouh is told after a fill about who it is billed to: never a card's digits."""
    if entity is None:
        return ""
    lines = invoice_lines(entity)
    said = f" Billed to {entity.label}: " + "; ".join(lines) + "."
    if entity.company or entity.vat or entity.reg_number:
        said += (" If the checkout asks for any of these where they were not filled, such as "
                 "behind a box for buying as a business, type them in exactly so the invoice "
                 "carries them; leave out what is not listed.")
    return said


#: Said when the card that pays has no billing address: Rouh asks rather than guess.
NO_BILLING = ("has no billing address in the vault, so whatever this page bills the order to "
              "would be a guess, and the delivery address is never used in its place. Ask ‹owner› "
              "for the billing address, or ask ‹him› to put the card under its billing entity on "
              "the Payments page, and do not place the order until it is there.")


def billing_wrong(entity, text: str, pay: dict, card_name: str = "the card") -> str:
    """Why an order may not be placed as the page bills it, or "" when it may: the card's
    billing entity has an address, and the billing address the page shows, in words or in
    its billing fields, is that address (fr_cd4ba48083df: BerryBase's "Billing address:
    Same as shipping address", under the office it was delivered to). A page that shows no
    billing address at all is not refused for it."""
    from . import purchases

    if entity is None or not entity.line1:
        return f"{card_name} " + NO_BILLING
    address = {k: getattr(entity, k) for k in ADDRESS}
    shown = purchases.billing_shown(text, address)
    typed = str((pay or {}).get("billed") or "")
    if shown in ("", "yes") and re.search(r"\d", typed) and not purchases.place_shown(typed, address):
        shown = "no"
    if shown not in ("no", "delivery"):
        return ""
    return ((f"the page bills the order to the delivery address (it says the billing address "
             f"is the same as the shipping address), and that is not the billing address of "
             f"{billed_to(entity)}, {address_line(entity)}." if shown == "delivery" else
             f"the billing address on this page is not the one of {billed_to(entity)}, "
             f"{address_line(entity)}.")
            + " Change the page's billing address to it: the shop's own Change billing address "
              "(or its box for a billing address of its own), then browser fill_billing, and "
              "come back to this page. If the page will not take it, tell ‹owner› and hand the "
              "browser over. An order is billed to the delivery address only when that is the "
              "billing address.")
