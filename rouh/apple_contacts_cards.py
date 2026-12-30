"""The contact on the screen: a card of one `contact` block, as it is, as it would be, or as iCloud kept it.

`contact_card` is a contact a save is about, before and after; `profile_card` is one shown as it is, with
who they are to the person and what is known of them; `pet_card` is a pet's. Each `_with_...` adds one part
of the card: Rouh's own fields, the addresses, the relationships, Also known as, the pets, a new picture.
The rows of its fields are `apple_contacts_fields.py`. One part of `apple_contacts.py`.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from . import vcard
from .apple_contacts_fields import _fields, _Org, _rows
from .apple_contacts_words import _many

#: The contacts' own log, whichever of their files a line is written from.
log = logging.getLogger("rouh.contacts")

#: Where the contact on the screen is: looked at and not written yet, written
#: and read back from iCloud, or turned down with the card's own button.
UNSAVED, SAVED, DECLINED = "unsaved", "saved", "declined"

#: A contact shown as it is, with nothing being changed (`show_contact`).
SHOWN = "shown"

#: What Rouh's own two fields are called on the card, in Petar's words.
RELATIONSHIP_LABEL = "my relationship"
RESEARCH_LABEL = "online research"
SILOS_LABEL = "silos"


@dataclass
class Said:
    """What `look` and `save` answer: the words for the model, and the contact
    as the screen should show it, when there is one to show.

    `key` says which contact the card is about - its id for a change, its name
    for somebody new - so the look before a save and the save itself are one
    card on the screen, revised, and never two.
    """

    text: str
    card: dict | None = None
    key: str = ""


def declined(card: dict) -> dict:
    """A contact card whose Don't save was pressed: the same contact, marked not saved."""
    blocks = []
    for b in card.get("blocks") or []:
        if isinstance(b, dict) and b.get("block") == "contact":
            b = dict(b, state=DECLINED, status="Not saved",
                     foot="You chose not to save this. Nothing was written to iCloud.")
        blocks.append(b)
    title = str(card.get("title") or "")
    for was, now in (("Contact to add: ", "Contact not added: "),
                     ("Contact to change: ", "Contact not changed: ")):
        if title.startswith(was):
            title = now + title[len(was):]
    description = str(card.get("description") or "").replace(", shown before saving",
                                                              ", and not saved")
    return dict(card, title=title, description=description, blocks=blocks)


def _profile_rows(person) -> list[dict]:
    """The addresses Rouh knows beyond the card, and Rouh's two fields.

    Rows like any other field, so a card filed as a step carries them and the
    task page draws them (`steps.block_text`, `docview`), and the page draws
    the two fields as sections of their own (`contactBlock`).
    """
    rows = [{"kind": "email", "label": "known to Rouh", "value": one}
            for one in person.own_emails]
    if person.linkedin_url:
        rows.append({"kind": "linkedin", "label": "LinkedIn", "value": person.linkedin_url})
    if person.relationship:
        rows.append({"kind": "relationship", "label": RELATIONSHIP_LABEL,
                     "value": person.relationship})
    if person.research:
        rows.append({"kind": "research", "label": RESEARCH_LABEL, "value": person.research})
    if person.id and not person.is_me:
        # Its silos (`rouh/silos.py`): Rouh's own, like the two above, and changed on the card. `value` is
        # the words, for a card filed as a step; the page draws the chips and the choices.
        from . import silos

        uid, oid = person.account()
        if uid:
            rows.append({"kind": "silos", "label": SILOS_LABEL, "value": silos.said(uid, oid, person.silos),
                         "keys": silos.ordered(uid, oid, person.silos),
                         "chips": silos.chips(uid, oid, person.silos),
                         "choices": [s.chip() for s in silos.of(uid, oid)],
                         "said": person.silos_said().split(": ", 1)[-1] if person.silos else
                         "In no silo yet: press the ones they belong to."})
    return rows


def _with_profile(block: dict, person) -> dict:
    """A contact block that says which contact it is, and what Rouh knows of them."""
    if person is None or not person.id:
        return block
    block["rows"] = list(block.get("rows") or []) + _profile_rows(person)
    block["contact"] = person.id
    block["research_said"] = person.research_said()
    if person.is_me:
        block["me"] = True
    if person.photo:
        block["photo"] = person.photo
    return block


def _with_addresses(block: dict, person) -> dict:
    """Every address of the contact as one list (`rouh/person_addresses.py`): its label from the card, where
    it comes from, its silo and, for the person's own, whether it is a connected mailbox. The page draws
    it in place of the card's email rows, which stay in `rows` for a card filed as a step."""
    if person is None or not person.id:
        return block
    try:
        from . import person_addresses

        uid, oid = person.account()
        if uid:
            # The person's own card shows which of their addresses receive shares, as rouh.land last
            # said it, with the same actions as About You (`rouh/landemails.py`).
            # His own is his picked card, the contact marked his, or Master's own person, the same test the
            # list's own routes use (`rouh/web/people.py`, `_is_mine`).
            mine = bool(block.get("me")) or _is_own(uid, oid, person)
            land = None
            if mine:
                from . import landemails

                land = landemails.for_account(uid, oid)
            block["addresses"] = person_addresses.view(uid, oid, person, land, mine=mine)
    except Exception:  # noqa: BLE001 - the card's own rows still say the addresses
        log.exception("contacts: the addresses of %s could not be listed", person.id)
    return block


def _is_own(user_id: str, org_id: str, person) -> bool:
    from types import SimpleNamespace

    from .web.people import _is_mine

    try:
        return _is_mine(SimpleNamespace(user_id=str(user_id), org_id=str(org_id)), person)
    except Exception:  # noqa: BLE001 - not known to be theirs is not theirs
        return False


def _with_relationships(block: dict, person) -> dict:
    """The contact's relationships with other contacts and with the person (`rouh/relationships.py`), each
    worded from this contact's side, and the types to pick from. The page draws them with Add, Change and
    Remove (`personrelations.js`)."""
    if person is None or not person.id:
        return block
    try:
        from . import relationships

        uid, oid = person.account()
        if uid:
            block["relationships"] = relationships.view(uid, oid, person)
    except Exception:  # noqa: BLE001 - the card is still the card
        log.exception("contacts: the relationships of %s could not be read", person.id)
    return block


def _with_aka(block: dict, person) -> dict:
    """The contact's "Also known as" (`rouh/synapse/aka.py`): every identifier they hold beyond the iCloud
    card - Slack members, names written in mail and notes, the addresses Rouh knows - each with Unlink, and a
    search to link another one in. The addresses that are Rouh's own are drawn there, with their Unlink,
    instead of as rows of the card (`in_aka`); the rows keep them for a card filed as a step."""
    ds_id = str((person.profile or {}).get("dataset_id") or "") if person is not None else ""
    if not ds_id or not person.id:
        return block
    try:
        from .synapse import aka, db

        ds = db.row("SELECT * FROM synapse.dataset WHERE id = %s::uuid", (ds_id,))
        if ds is None:
            return block
        block["aka"] = aka.view(ds, person.id)
        block["people_ds"] = ds_id
        for row in block.get("rows") or []:
            if row.get("kind") == "email" and (person.card is None or row.get("label") == "known to Rouh"):
                row["in_aka"] = True
    except Exception:  # noqa: BLE001 - the card is still the card
        log.exception("contacts: what %s is also known as could not be read", person.id)
    return block


def profile_card(person, *, state: str = SHOWN, status: str = "") -> dict:
    """A contact as it is, with who they are to the person and what is known of them.

    What `show_contact` puts on the screen, and what a change to either field
    redraws: the card if there is one, and Rouh's own contact if there is not.
    """
    fields = _fields(person.card) if person.card is not None else {
        "name": person.name, "organisation": person.organisation, "phones": [], "emails": [
            {"address": one, "label": ""} for one in person.emails],
        "birthday": "", "note": ""}
    if person.is_pet and person.card is None:
        return pet_card(person, state=state)
    name = fields["name"] or "(no name)"
    rows = _rows(fields, None)
    block = {"block": "contact", "state": state, "new": False, "name": name,
             "status": status or ("You" if person.is_me else
                                  "In your iCloud contacts" if person.card is not None
                                  else "Known to Rouh, not in iCloud"),
             "rows": rows,
             "foot": ("Mail from any of these addresses is known to be you, once Gmail "
                      "confirms it came from there. Nothing here goes to iCloud."
                      if person.is_me else
                      "Who they are to you, the research and their silos are Rouh's "
                      "own, and never go to iCloud. Change any of them here, or tell Rouh.")}
    if person.card is None:
        # Rouh's own contact: its addresses are the contact itself, not extra ones.
        block["rows"] = rows + [r for r in _profile_rows(person) if r["kind"] != "email"]
        block["contact"] = person.id
        block["research_said"] = person.research_said()
        if person.is_me:
            block["me"] = True
        if person.photo:
            block["photo"] = person.photo
    else:
        _with_profile(block, person)
    _with_aka(block, person)
    _with_addresses(block, person)
    # Their pets (`rouh/pets.py`): each one press from its own card, and Add a pet.
    _with_pets(block, person)
    _with_relationships(block, person)
    from . import card_call, card_directions

    card_call.mark(block)
    # Directions from their contact card (night 43, `rouh/card_directions.py`): each address one press from Maps.
    card_directions.mark(block)
    # Send their contact card (night 44, `rouh/card_share.py`): the card itself one press from any app.
    from . import card_share

    card_share.mark(block, person)
    # Files they can open (night 47, `rouh/their_files.py`): which of the person's files they can open.
    from . import their_files

    their_files.mark(block, person)
    return {"title": f"{'You' if person.is_me else 'Contact'}: {name}",
            "description": (f"the contact {name}, with who they are to you and the online "
                            "research about them"),
            "blocks": [block]}


def contact_card(after, before, state: str, *, remark: str = "", person=None,
                 picture: bytes | None = None) -> dict:
    """A contact as the screen shows it: a card of one `contact` block.

    `after` is the contact as a save would leave it, or as iCloud kept it;
    `before` is how it read before this change, or None for somebody new.
    `person` is the contact as Rouh knows it (`people.Person`), once it is
    saved, which adds who they are to the person and the research, and makes
    both changeable on the card. The page draws the block (`contactBlock` in
    app.js), and a step it is filed into keeps it whole (`steps.block_text`).
    """
    had_picture = _has_picture(before)
    after = _fields(after)
    before = _fields(before) if before is not None else None
    name = after["name"] or "(no name)"
    new = before is None
    rows = _rows(after, before)
    was_name = before["name"] if before is not None and before["name"] != after["name"] else ""
    marked = sum(1 for row in rows if row.get("change")) + (1 if was_name else 0)
    counted = "" if new else f"{_many(marked, 'change')} marked. "
    if state == SAVED:
        title = f"Contact {'added' if new else 'changed'}: {name}"
        description = (f"the contact {name} as it was {'added to' if new else 'changed in'} "
                       "the iCloud contacts")
        status = "Saved to iCloud"
        foot = (f"{counted}This is what iCloud kept. It reaches the phone when the phone "
                "next syncs with iCloud.")
    else:
        title = f"Contact to {'add' if new else 'change'}: {name}"
        description = (f"the contact {name} as it would be "
                       f"{'added to' if new else 'changed in'} the iCloud contacts, shown "
                       "before saving")
        status = "Not saved yet"
        foot = f"{counted}Nothing is saved until you say yes."
    block = {"block": "contact", "state": state, "new": new, "name": name,
             "status": status, "rows": rows, "foot": foot}
    if was_name:
        block["was_name"] = was_name
    if remark:
        block["remark"] = remark
    if state == SAVED:
        _with_profile(block, person)
        if person is not None:
            _with_aka(block, person)
            _with_addresses(block, person)
            _with_pets(block, person)
            _with_relationships(block, person)
    if picture:
        _with_picture(block, picture, had_picture, state)
    # Call from their contact card (night 42, `rouh/card_call.py`): its numbers one press from ringing.
    from . import card_call, card_directions

    card_call.mark(block)
    # Directions from their contact card (night 43, `rouh/card_directions.py`): each address one press from Maps.
    card_directions.mark(block)
    # Send their contact card (night 44, `rouh/card_share.py`): the card itself one press from any app.
    from . import card_share

    card_share.mark(block, person)
    # Files they can open (night 47, `rouh/their_files.py`): which of the person's files they can open.
    from . import their_files

    their_files.mark(block, person)
    return {"title": title, "description": description, "blocks": [block]}


def _has_picture(card) -> bool:
    """Whether a contact as it was had a picture: a row of the table, its card's text, or a `Person`."""
    if card is None:
        return False
    if isinstance(card, dict):
        if card.get("vcard"):
            try:
                return bool(vcard.photo_of(vcard.Card.parse(card["vcard"])))
            except vcard.BadField:
                return False
        return bool(card.get("photo"))
    return bool(getattr(card, "photo", None))


def _with_picture(block: dict, picture: bytes, had: bool, state: str) -> None:
    """The new picture drawn on the card, in the head and as a row of its own marked like any change,
    before it is saved and once it is (`rouh/contact_picture.py`)."""
    from . import contact_picture

    try:
        shown = contact_picture.data_url(picture)
    except Exception:  # noqa: BLE001 - the row still says a picture goes on the card
        log.exception("contacts: the new picture could not be drawn")
        shown = ""
    if state == SAVED:
        value = "Saved to iCloud" + (", in place of the old one" if had else "")
    else:
        value = "New picture" + (", in place of the old one" if had else "")
    row = {"kind": "photo", "label": "picture", "value": value}
    if block.get("new") is False:
        row["change"] = "changed" if had else "added"
    if shown:
        row["src"] = shown
        block["photo"] = shown
    block["rows"] = [row] + list(block.get("rows") or [])
    if row.get("change") and isinstance(block.get("foot"), str):
        # The count of changes in the foot counts the picture too.
        block["foot"] = re.sub(r"^(\d+) changes? marked",
                               lambda m: _many(int(m.group(1)) + 1, "change") + " marked",
                               block["foot"])


def _with_pets(block: dict, person) -> dict:
    """A pet's kind and who it belongs to, or a person's pets, on their contact card (`rouh/pets.py`).

    `pet` on a pet's card: {species, owners: [{id, name, photo}]}, drawn as its kind in the head and a
    Belongs to section, each owner one press from their own card. `pets` on a person's card: every pet of
    theirs, {id, name, species, photo}, drawn as a Pets section with Add a pet; an empty list still draws
    the section, so a pet can be added from there. Nothing is added while the switch is off."""
    if person is None or not person.id:
        return block
    from . import pets

    try:
        uid, oid = person.account()
        if not uid or not pets.on(_Org(oid)):
            return block
        if person.is_pet:
            block["pet"] = {"species": str(person.pet.get("species") or ""),
                            "owners": pets.owners(uid, oid, {"pet": person.pet}),
                            "kinds": list(pets.SPECIES)}
        else:
            block["pets"] = pets.of_owner(uid, oid, person.id)
            block["pet_kinds"] = list(pets.SPECIES)
    except Exception:  # noqa: BLE001 - the card is still the card
        log.exception("contacts: the pets of %s could not be read", person.id)
    return block


def pet_card(person, *, state: str = SHOWN) -> dict:
    """A pet's contact card: its name and face, its kind, who it belongs to, and who it is to the person.

    No numbers, addresses, silos, Also known as, research, Call, Text or Send their card: a pet is not
    rung, written to or passed on, and never goes to iCloud (`rouh/pets.py`)."""
    from . import pets

    name = person.name or "(no name)"
    kind = str(person.pet.get("species") or "")
    rows = []
    if person.relationship:
        rows.append({"kind": "relationship", "label": RELATIONSHIP_LABEL, "value": person.relationship})
    block = {"block": "contact", "state": state, "new": False, "name": name,
             "status": "Pet", "rows": rows, "contact": person.id,
             "foot": "A pet is Rouh's own contact: it never goes to iCloud or your phone. Change it here, or "
                     "tell Rouh."}
    if person.photo:
        block["photo"] = person.photo
    _with_pets(block, person)
    said = pets.said_species(kind)
    return {"title": f"Pet: {name}",
            "description": f"the contact {name}, {said}, with who it belongs to",
            "blocks": [block]}
