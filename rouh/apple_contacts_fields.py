"""A contact's fields: what a tool's arguments ask to change, and every field as the rows of a card.

`_changes_from` turns the arguments of `save_contact` into a `vcard.Changes`, `key_for` says which contact
a save is about, and `_rows` is every field of a contact, each saying what the change did to it. A new
field of a contact is added here. One part of `apple_contacts.py`.
"""
from __future__ import annotations

from . import vcard


def _changes_from(args: dict) -> vcard.Changes:
    def maybe(key: str) -> str | None:
        return None if args.get(key) is None else str(args.get(key))

    def pairs(key: str, what: str) -> list[dict]:
        out = []
        for item in args.get(key) or []:
            if isinstance(item, str):
                item = {what: item}
            if isinstance(item, dict) and str(item.get(what) or "").strip():
                out.append({what: str(item[what]).strip(),
                            "label": str(item.get("label") or "").strip()})
        return out

    def plain(key: str) -> list[str]:
        return [str(v).strip() for v in (args.get(key) or []) if str(v or "").strip()]

    changes = vcard.Changes(
        name=maybe("name"), organisation=maybe("organisation"),
        birthday=maybe("birthday"), note=maybe("note"), title=maybe("title"),
        add_phones=pairs("add_phones", "number"), remove_phones=plain("remove_phones"),
        add_emails=pairs("add_emails", "address"), remove_emails=plain("remove_emails"))
    # A contact's postal address (night 43, `rouh/postal_address.py`); taken out of the arguments while off.
    from . import postal_address

    changes.add_addresses, changes.remove_addresses = postal_address.to_changes(args)
    # The people around a contact (night 44, `rouh/related_people.py`); taken out of the arguments while off.
    from . import related_people

    changes.add_related, changes.remove_related = related_people.to_changes(args)
    # A picture dropped into the chat, made square round the face (`rouh/contact_picture.py`): the tool
    # hands its JPEG in as `_photo`, never anything the model wrote.
    if isinstance(args.get("_photo"), (bytes, bytearray)) and args.get("_photo"):
        changes.photo = bytes(args["_photo"])
    if changes.birthday:
        vcard.check_birthday(changes.birthday)            # said before anything is sent
    for phone in changes.add_phones:
        if not vcard.digits_of(phone["number"]):
            raise vcard.BadField(f"\"{phone['number']}\" is not a phone number.")
    return changes


def new_key(name) -> str:
    """Which new contact a card is about: the name it is being added under."""
    return "new:" + vcard.normalise(str(name or ""))


def key_for(args: dict) -> str:
    """Which contact a save is about: its id for a change, its name for somebody new.

    From the call itself, so a spoken yes and a press on the card's button,
    which arrive by different roads, name the same contact the same way.
    """
    said = str(args.get("contact_id") or "").strip().lower()
    if said[:1] in ("c", "p") and said[1:].isdigit():     # an id from before Synapse Master: c685
        said = said[1:]
    return f"c{said}" if said else new_key(args.get("name"))


def _fields(person) -> dict:
    """A `vcard.Person` or a row of the table, as the fields a card shows."""
    def get(key: str):
        return person.get(key) if isinstance(person, dict) else getattr(person, key, None)

    from . import job_title, postal_address, related_people

    return {"name": str(get("name") or ""), "organisation": str(get("organisation") or ""),
            "phones": list(get("phones") or []), "emails": list(get("emails") or []),
            "birthday": str(get("birthday") or ""), "note": str(get("note") or ""),
            "title": job_title.of(person),
            # On the card an address says so, beside a work number and a work email: "work address".
            "addresses": [dict(a, label=a["label"] if "address" in a["label"].lower() else f"{a['label']} address")
                          for a in postal_address.of(person)],
            # The people around a contact (night 44, `rouh/related_people.py`): [] while its switch is off.
            "related": related_people.of(person)}


def _rows(after: dict, before: dict | None) -> list[dict]:
    """Every field of the contact, each saying what this change did to it.

    Nothing is marked on somebody new, because everything on them is. On a
    change, a number or an address taken off is kept in the list as a row of
    its own, marked removed, rather than simply missing: something that has
    quietly gone is exactly what a person would not notice.
    """
    rows: list[dict] = []
    had = before or {}

    def single(kind: str, label: str, now: str, was: str) -> None:
        if before is None or now == was:
            if now:
                rows.append({"kind": kind, "label": label, "value": now})
        elif now and was:
            rows.append({"kind": kind, "label": label, "value": now, "change": "changed",
                         "was": was})
        elif now:
            rows.append({"kind": kind, "label": label, "value": now, "change": "added"})
        else:
            rows.append({"kind": kind, "label": label, "value": was, "change": "removed"})

    def several(kind: str, key: str, now: list[dict], was: list[dict], same) -> None:
        for item in now:
            value, label = str(item.get(key) or ""), str(item.get("label") or "") or kind
            row = {"kind": kind, "label": label, "value": value}
            old = next((o for o in was if same(str(o.get(key) or ""), value)), None)
            if before is not None and old is None:
                row["change"] = "added"
            elif before is not None and (str(old.get("label") or "") or kind) != label:
                row.update(change="changed", was=str(old.get("label") or "") or kind)
            rows.append(row)
        if before is None:
            return
        for old in was:
            value = str(old.get(key) or "")
            if not any(same(str(item.get(key) or ""), value) for item in now):
                rows.append({"kind": kind, "label": str(old.get("label") or "") or kind,
                             "value": value, "change": "removed"})

    single("organisation", "company", after["organisation"], had.get("organisation", ""))
    # A contact's job title (night 42, `rouh/job_title.py`): "" while its switch is off.
    single("title", "job title", after.get("title", ""), had.get("title", ""))
    several("phone", "number", after["phones"], had.get("phones") or [], vcard.same_number)
    several("email", "address", after["emails"], had.get("emails") or [],
            lambda a, b: a.strip().lower() == b.strip().lower())
    # A contact's postal address (night 43, `rouh/postal_address.py`): [] while its switch is off.
    several("postal", "address", after.get("addresses") or [], had.get("addresses") or [], vcard.same_address)
    several("related", "name", after.get("related") or [], had.get("related") or [], vcard.same_person_name)
    single("birthday", "birthday", vcard.birthday_words(after["birthday"]),
           vcard.birthday_words(had.get("birthday", "")))
    single("note", "note", after["note"], had.get("note", ""))
    return rows


class _Org:
    """Just enough of a person for a switch: its organisation."""

    def __init__(self, org_id: str):
        self.org_id = org_id
