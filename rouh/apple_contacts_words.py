"""The words about Apple Contacts: what iCloud's refusals are said as, and a contact as the model is told of them.

`refused_said` and `suspected_said` say a refused password as it happened: when, during what, and whether
it kept on. `_known_said` is a contact as Rouh knows them, for a search and for `show_contact`: the card
(`_person_said`), then Rouh's own two fields, their pets and their relationships. What the screen draws is
`apple_contacts_cards.py`. One part of `apple_contacts.py`.
"""
from __future__ import annotations

import logging

from . import connection_incidents as incidents
from . import vcard
from .apple_contacts_fields import _Org

#: The contacts' own log, whichever of their files a line is written from.
log = logging.getLogger("rouh.contacts")

NOT_ACCEPTED = (
    "iCloud did not accept that Apple ID and app-specific password. Check that the "
    "Apple ID is the one you sign in to iCloud with and that the password was copied "
    "exactly. If it was revoked, or you are not sure, make a new one at "
    "account.apple.com. Nothing was saved.")

#: Said only when nothing better is known: a row marked before 19 November 2026 kept no evidence.
REVOKED = (
    "iCloud refused the app-specific password on more than one try. Ask Rouh to test the "
    "connection now; if iCloud still refuses it, make a new one at account.apple.com and enter "
    "it in Settings, under Apple Contacts.")


def _during(part: str) -> str:
    return {"sync": "a sync", "save": "saving a contact", "delete": "deleting a contact",
            "discover": "finding the address book", "photo fetch": "fetching a contact's picture",
            "test": "a test"}.get(part or "", part or "a request")


def refused_said(first_at: float, first_part: str, again_at: float = 0, again_part: str = "",
                 failures: int = 0) -> str:
    """What happened, said as it happened: when iCloud refused, during what, and that it kept on."""
    out = (f"iCloud refused the app-specific password at {incidents.said_at(first_at)}, during "
           f"{_during(first_part)}")
    if again_at and again_at != first_at:
        out += (f", and was still refusing it at {incidents.said_at(again_at)}, during "
                f"{_during(again_part)}")
        if failures > 2:
            out += f" ({failures} refusals in all)"
    return out + (". That happens when the password is revoked at account.apple.com or the Apple "
                  "ID's own password is changed; if neither happened, ask Rouh to test the "
                  "connection now, which asks iCloud once and reconnects if it is accepted. "
                  "Otherwise make a new app-specific password and enter it in Settings, under "
                  "Apple Contacts.")


def suspected_said(at: float, part: str) -> str:
    return (f"iCloud refused us at {incidents.said_at(at)}, during {_during(part)}, and Rouh is "
            "retrying. Until it accepts again, contacts are read from Rouh's own copy.")


UNREADABLE = (
    "The stored app-specific password cannot be opened with this server's encryption "
    "key, so it has to be entered again in Settings, under Apple Contacts.")

#: The field names of `vcard.Person`, said the way a person says them.
FIELD_WORDS = {"name": "name", "organisation": "organisation", "birthday": "birthday",
               "note": "note", "title": "job title"}

#: What the model is told after a look. The read-back out loud is the part
#: Petar asked to keep exactly as it was; the card is beside it.
ASK_FIRST = (
    "Read the details back out loud as well, the way you always do - the card is beside "
    "what you say, never instead of it - and ask whether to save it. Only when they say "
    "yes, call save_contact again with the same fields and confirmed true. If they change "
    "anything, call it again without confirmed and the card is drawn again. The card also "
    "has a Save button: if they press it instead, you are told, and it is saved without "
    "you calling anything.")

#: And after a save.
SHOWN_SAVED = "The card on the screen now shows it as iCloud kept it, marked saved."


def _labelled(value: str, label: str) -> str:
    return f"{label} {value}" if label else value


def _person_said(row: dict) -> str:
    head = row["name"] or "(no name)"
    if row.get("organisation"):
        head += f" - {row['organisation']}"
    lines = [head]
    from . import job_title

    title = job_title.of(row)
    if title:
        lines.append(f"  job title {title}")
    if row.get("phones"):
        lines.append("  " + "; ".join(_labelled(p["number"], p.get("label", ""))
                                      for p in row["phones"]))
    if row.get("emails"):
        lines.append("  " + "; ".join(e["address"] + (f" ({e['label']})" if e.get("label")
                                                      else "") for e in row["emails"]))
    from . import postal_address

    for one in postal_address.of(row):
        lines.append(f"  address{' (' + one['label'] + ')' if one.get('label') else ''}: {one['address']}")
    from . import related_people

    for one in related_people.of(row):
        lines.append(f"  {one['label']}: {one['name']}")
    if row.get("birthday"):
        lines.append(f"  birthday {vcard.birthday_words(row['birthday'])}")
    if row.get("note"):
        note = " ".join(row["note"].split())
        lines.append("  note: " + (note[:200] + "…" if len(note) > 200 else note))
    lines.append(f"  id {row['id']}")
    return "\n".join(lines)


def _known_said(person, *, whole: bool = False) -> str:
    """A contact as Rouh knows them, for the model: the card, then Rouh's own two fields.

    `whole` gives all of the research, for `show_contact`; a search gives the
    start of it, because one of those is a list of people.
    """
    if person.card is not None:
        said = _person_said(person.card)
        lines = said.split("\n")[:-1]                   # the id goes last, below
    else:
        lines = [f"{person.name or '(no name)'} - Rouh's own contact, not in iCloud"]
        if person.emails:
            lines.append("  " + "; ".join(person.emails))
    lines += _pets_said(person)
    if person.is_pet:
        lines.append("  my relationship, in the person's own words: "
                     + (person.relationship if person.relationship else "not said yet"))
        lines.append(f"  id {person.id}")
        return "\n".join(lines)
    if person.card is not None and person.own_emails:
        lines.append("  also known to Rouh: " + "; ".join(person.own_emails))
    if person.is_me:
        lines.append("  this is the person themselves: every address here is theirs")
    if person.linkedin_url:
        lines.append(f"  LinkedIn: {person.linkedin_url}")
    lines.append("  my relationship, in the person's own words: "
                 + (person.relationship if person.relationship else "not said yet"))
    if not person.is_me:
        lines.append("  silos: " + person.silos_said().split(": ", 1)[-1].rstrip("."))
    if person.research:
        lines.append(f"  online research ({person.research_said()}):")
        if whole:
            lines += ["    " + line for line in person.research.split("\n")]
        else:
            lines.append("    " + person.gist() + " (show_contact reads all of it)")
    else:
        lines.append("  online research: none yet")
    li = person.linkedin
    if li.get("status") == "unresolved" and li.get("candidates"):
        lines.append(f"  LinkedIn: not sure which profile is theirs ({li.get('why') or 'several people'}); "
                     f"{len(li['candidates'])} candidates wait for the person's pick, drawn with "
                     "show_contact, each with a Research button that keeps the one picked here")
    if person.photo:
        lines.append("  has a picture, drawn on their contact card")
    if whole:
        lines += _relationships_said(person)
    lines.append(f"  id {person.id}")
    return "\n".join(lines)


def _pets_said(person) -> list[str]:
    """A pet's kind and owners, or a person's pets, for the model (`rouh/pets.py`); none while it is off."""
    from . import pets

    try:
        uid, oid = person.account()
        if not uid or not pets.on(_Org(oid)):
            return []
        return pets.said(uid, oid, person)
    except Exception:  # noqa: BLE001 - the contact is still the contact
        log.exception("contacts: the pets of %s could not be read", person.id)
        return []


def _relationships_said(person) -> list[str]:
    """Their relationships with other contacts and with the person, as their card lists them."""
    try:
        from . import relationships

        uid, oid = person.account()
        rows = relationships.of(uid, oid, relationships.ME if person.is_me else person.id) if uid else []
    except Exception:  # noqa: BLE001 - the rest of what is known still reads
        log.exception("contacts: the relationships of %s could not be read", person.id)
        return []
    if not rows:
        return ["  relationships with other contacts: none yet (contact_relationships adds one)"]
    return ["  relationships with other contacts (contact_relationships changes them):"] + [
        f"    {r['is']}: {r['other']['name']} (relationship {r['id']}"
        + (f", contact id {r['other']['id']}" if not r["other"]["me"] else ", the person themselves") + ")"
        for r in rows]


def _many(count: int, thing: str) -> str:
    if count == 1:
        return f"1 {thing}"
    return f"{count} {'people' if thing == 'person' else thing + 's'}"
