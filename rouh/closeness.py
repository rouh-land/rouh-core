"""Who the person is close to, worked out from what Rouh already holds: their family, the people they really
meet and write with, and everybody else.

The owner, 27 December 2026: the very important people are "direct related nucleus family and significant other
and kids", then "the people I talk to on a daily basis", and "I don't think I have time to go through my 1,500
contacts". So nobody is asked to sort anybody: `people` reads it, and one press on a person overrules it
(`GreetingPerson`, `rouh/greetings.py`).

**Close** is points. Each thing of the last `DAYS` days with a contact on it (an event, a meeting, a mail, a chat,
a task) counts for as much as it was between the two of them: a coffee is one, a course of forty is a fortieth.
It fades by half every `HALF` days. A mention in a chat or a task counts half. A card Rouh made itself from a
calendar invitation counts a quarter, because the person never chose to keep it. What the person wrote about them,
a rule they made about them and a birthday they saved each add. `CLOSE` points on two days or more is somebody to write to; `KNOWN` is
somebody to name before the others.

**Family** is what the person wrote: a contact's relationship ("My brother", "Alex's mother", "майка ми"), the
company field where people keep nicknames ("Sam, my son"), or a link on the contact card (`relationships.py`). Only
words that say whose: "her mother", "Mia's dog" and "the assistant of my brother" are nobody's family here.
In-laws are not the nucleus. The other parent of a child is.

**A birthday in the calendar** ("Sam Rivera Bday", "Мама РД") is tied to a contact by the whole name, or by a first
name or nickname only when one person the owner knows has it (`Known.named`).

A contact is one of the address book or one kept in Rouh alone (`people.write`), so it works with no address book
connected. All of it is the person's own Synapse Master, read by the database in one query each; no model is asked.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field

from . import vcard

log = logging.getLogger("rouh.closeness")

DAYS, HALF = 400, 180
CLOSE, KNOWN = 0.5, 0.15
#: A card Rouh made from a calendar invitation starts its note so (`meeting_contacts.NOTE_HEAD`).
MADE_BY_ROUH = 0.25
WRITTEN, RULE, SAVED_BIRTHDAY = 1.5, 0.5, 0.35

#: The nucleus, and what Rouh calls each when it says why.
KIN = {"mother": "mother", "mom": "mother", "mum": "mother", "mama": "mother", "father": "father", "dad": "father",
       "papa": "father", "brother": "brother", "sister": "sister", "son": "son", "daughter": "daughter",
       "child": "child", "kid": "child", "wife": "wife", "husband": "husband", "partner": "partner",
       "girlfriend": "girlfriend", "boyfriend": "boyfriend", "fiancé": "fiancé", "fiancée": "fiancée",
       "fiance": "fiancé", "fiancee": "fiancée", "spouse": "partner", "stepson": "stepson",
       "stepdaughter": "stepdaughter",
       "майка": "mother", "мама": "mother", "баща": "father", "татко": "father", "брат": "brother", "сестра": "sister",
       "син": "son", "дъщеря": "daughter", "дете": "child", "съпруга": "wife", "жена": "wife", "съпруг": "husband",
       "мъж": "husband", "приятелка": "girlfriend", "гадже": "partner", "годеница": "fiancée", "годеник": "fiancé"}
_CHILD = r"(?:son|daughter|child|children|kids?|boy|girl)"
_KIN_EN = "|".join(sorted((k for k in KIN if k.isascii() or "é" in k), key=len, reverse=True))
_KIN_BG = "|".join(sorted((k for k in KIN if not k.isascii() and "é" not in k), key=len, reverse=True))
#: Where a sentence says what somebody is, rather than who they know.
_START = r"(?:^|[.;,:(\n]\s*|\bis\s+|\be\s+|\bе\s+)"
#: Nobody is reminded to congratulate somebody who has died.
_GONE = re.compile(r"(?i)\b(?:deceased|passed away|late (?:father|mother|brother|sister|husband|wife|son|daughter|uncle|aunt|friend)"
                   r"|r\.?i\.?p\.?)\b|\b(?:почина\w*|покойн\w*)\b")
_PET = re.compile(r"(?i)\b(?:dog|cat|puppy|kitten|parrot|куче\w*|котка\w*|котарак)\b")


def fold(text: str) -> str:
    """A name in small Latin letters, so Мария and Maria are one."""
    return " ".join(re.findall(r"[^\W\d_]+", vcard.latin(unicodedata.normalize("NFC", text or ""))))


@dataclass
class Person:
    """One contact, as closeness sees them."""

    id: str
    name: str
    uid: str = ""
    nick: str = ""
    company: str = ""
    relationship: str = ""
    note: str = ""
    birthday: str = ""
    #: What they are to the person, in English ("mother"), "" for nobody of the family.
    kin: str = ""
    points: float = 0.0
    days: int = 0
    times: int = 0
    latest: str = ""
    made_by_rouh: bool = False
    #: The person made a rule about them.
    ruled: bool = False
    phones: list = field(default_factory=list)
    emails: list = field(default_factory=list)
    #: Where the birthday is from: "card" or "calendar".
    birthday_from: str = ""

    @property
    def is_close(self) -> bool:
        return bool(self.kin) or (self.points >= CLOSE and (
            self.days >= 2 or self.ruled or bool(self.relationship) or bool(self.birthday)))


# --- family ----------------------------------------------------------------------------------


def kin_of(text: str, owner: str = "") -> str:
    """What this text says somebody is to the person themselves, or "": see the module."""
    said = unicodedata.normalize("NFC", " ".join((text or "").split()))
    if not said:
        return ""
    whose = r"my" + (rf"|{re.escape(owner)}['’]s" if owner else "")
    after = r"(?!['’]s|-in-law|\s+in[\s-]law|\s+of\b)\b"
    between = r"(?:(?:own|only|big|little|elder|older|younger|eldest|oldest|youngest|twin|dear|beloved|current)\s+)?"
    found = re.search(rf"(?i){_START}(?:{whose})\s+{between}(?P<kin>{_KIN_EN}){after}", said)
    if found:
        return KIN[found["kin"].lower()]
    # The other parent of a child: "Alex's ex-partner and the mother of his son", "the mother of my daughter".
    ours = rf"(?:{whose})" if not re.search(rf"(?i)(?:{whose})\s+ex\b", said) else rf"(?:{whose}|his|her|their)"
    parent = re.search(rf"(?i)\b(?P<kin>mother|mom|mum|father|dad)\s+of\s+{ours}\s+{between}{_CHILD}\b(?!['’]s)", said)
    if parent:
        return "child's " + KIN[parent["kin"].lower()]
    bg = re.search(rf"(?i){_START}(?:(?P<a>{_KIN_BG})\s+ми\b|мо(?:я|ят|ята|ето)\s+(?P<b>{_KIN_BG})\b)", said)
    if bg:
        return KIN[(bg["a"] or bg["b"]).lower()]
    bg = re.search(r"(?i)\b(?P<kin>майка|баща)(?:та)?\s+на\s+(?:сина|дъщеря|детето|децата)\s+ми\b", said)
    return "child's " + KIN[bg["kin"].lower()] if bg else ""


#: A link on the contact card, by what the contact is to the person.
_LINKED = {"partner of": "partner", "wife of": "wife", "husband of": "husband", "mother of": "mother",
           "father of": "father", "parent of": "parent", "child of": "child", "brother of": "brother",
           "sister of": "sister", "sibling of": "sibling", "son of": "son", "daughter of": "daughter",
           "girlfriend of": "girlfriend", "boyfriend of": "boyfriend"}


def _links(who) -> dict[str, str]:
    from .models import ContactRelation

    out: dict[str, str] = {}
    rows = ContactRelation.objects.filter(org_id=str(who.org_id or ""), user_id=str(who.user_id))
    for row in list(rows.filter(b="me")[:500]) + list(rows.filter(a="me")[:500]):
        other, label = (row.a, row.a_is) if row.b == "me" else (row.b, row.b_is)
        if label.lower() in _LINKED:
            out[str(other)] = _LINKED[label.lower()]
    return out


# --- everybody -------------------------------------------------------------------------------

_PEOPLE = """
WITH mine AS (
  SELECT l.src, l.dst, bool_and(l.type = 'about') AS mention FROM synapse.link l
  JOIN synapse.item p ON p.id = l.dst AND p.dataset_id = %s AND p.kind = 'person' AND p.deleted_at IS NULL
  WHERE l.type IN ('from', 'to', 'cc', 'about', 'attended', 'spoke') GROUP BY 1, 2),
things AS (
  SELECT i.id, i.said_at FROM synapse.item i WHERE i.dataset_id = %s AND i.deleted_at IS NULL
  AND i.kind IN ('event', 'meeting', 'mail', 'chat_turn', 'task')
  AND i.said_at BETWEEN now() - make_interval(days => %s) AND now()),
crowd AS (SELECT src, count(*) FILTER (WHERE dst::text <> %s) AS n FROM mine GROUP BY src),
together AS (
  SELECT m.dst, sum((CASE WHEN m.mention THEN 0.5 ELSE 1 END) / greatest(c.n, 1)
                    * power(0.5, extract(epoch FROM now() - t.said_at) / 86400 / %s)) AS w,
         count(DISTINCT t.said_at::date) AS days, count(*) FILTER (WHERE NOT m.mention) AS times,
         max(t.said_at) FILTER (WHERE NOT m.mention) AS latest
  FROM mine m JOIN things t ON t.id = m.src JOIN crowd c ON c.src = m.src GROUP BY m.dst)
SELECT p.id, coalesce(nullif(p.meta->>'name', ''), p.title) AS name, p.meta->>'organisation' AS company,
       p.meta->>'relationship' AS relationship, left(p.meta->>'note', 400) AS note, p.meta->>'birthday' AS birthday,
       p.meta->'icloud'->>'uid' AS uid, p.meta->'phones' AS phones, p.meta->'emails' AS emails, g.w, g.days, g.times, g.latest,
       EXISTS (SELECT 1 FROM synapse.link r WHERE r.dst = p.id AND r.type = 'rule_for') AS ruled
FROM synapse.item p LEFT JOIN together g ON g.dst = p.id
WHERE p.dataset_id = %s AND p.kind = 'person' AND p.deleted_at IS NULL AND p.id::text <> %s
  AND (p.meta ? 'icloud' OR p.meta->>'made_why' = 'a contact of Rouh''s own') AND coalesce(p.meta->'pet', '{}') IN ('{}', 'null')
  AND coalesce(p.meta->'icloud'->>'kind', 'individual') = 'individual'
  AND (g.w >= 0.02 OR coalesce(p.meta->>'relationship', '') <> '' OR coalesce(p.meta->>'birthday', '') <> ''
       OR p.id::text = ANY(%s))
"""

_SAVED = """
SELECT title, meta->>'start' AS start, meta->'gcal'->>'calendar' AS calendar, meta->'gcal'->>'all_day' AS all_day,
       coalesce(nullif(meta->'gcal'->>'series', ''), meta->'gcal'->>'event_id') AS event_key,
       meta->'gcal'->>'calendar_id' AS calendar_id
FROM synapse.item WHERE dataset_id = %s AND kind = 'event' AND deleted_at IS NULL
  AND (meta->'gcal'->>'calendar' ~* '(b-?days?|birth ?days?|рожден)'
       OR title ~* '(b-?day|birth ?day|рожден|rozhden|\\mrd\\M|\\mрд\\M)')
ORDER BY said_at DESC LIMIT 2000
"""


class Known:
    """Everybody the person knows, as read now (`people`)."""

    def __init__(self, people: list[Person]) -> None:
        self.people = sorted(people, key=lambda p: (not p.kin, -p.points, p.name.lower()))
        self.by_id = {p.id: p for p in self.people}
        self._full: dict[str, list[Person]] = {}
        self._short: dict[str, list[Person]] = {}
        for p in self.people:
            words = fold(p.name).split()
            if len(words) > 1:
                self._full.setdefault(" ".join(sorted(words)), []).append(p)
            if p.kin or p.points >= KNOWN or p.relationship:
                for one in {words[0] if words else "", fold(p.nick), " ".join(words)} - {""}:
                    self._short.setdefault(one, []).append(p)

    def points(self, contact_id) -> float:
        p = self.by_id.get(str(contact_id))
        return 0.0 if p is None else p.points + (10 if p.kin else 0)

    def named(self, name: str) -> Person | None:
        """The one person this name can only mean, or None: the whole name, or a first name or nickname one
        person the owner knows has, or one of the family has."""
        words = fold(name).split()
        if len(words) > 1:
            found = self._full.get(" ".join(sorted(words)), [])
            if len(found) == 1:
                return found[0]
        found = self._short.get(" ".join(words), [])
        if len(found) > 1:
            found = [p for p in found if p.kin]
        return found[0] if len(found) == 1 else None


def nick_in(company: str) -> str:
    """The nickname kept in a company field: "Koko", "Sam, my son"; "" for what reads like a firm."""
    first = (company or "").split(",")[0].strip()
    return first if re.fullmatch(r"[^\W\d_]{2,14}", first) else ""


def _owner_name(who) -> str:
    from . import owner

    known = owner.resolve(who)
    return known.name if known else ""


def _own(who) -> set[str]:
    """The person's own addresses and their Rouh's: nobody to congratulate."""
    from . import inboxes, my_card

    out: set[str] = set()
    for read in (lambda: my_card.own_addresses(str(who.user_id), who.org_id or ""), lambda: [inboxes.rouh_address(who)]):
        try:
            out |= {str(a).lower() for a in read() if a}
        except Exception:  # noqa: BLE001 - one of them not read hides nobody else
            log.exception("the person's own addresses could not be read")
    return out


def people(who, also=()) -> Known:
    """Everybody the person knows, the closest first. `also` are contact ids to read whatever their points."""
    from .synapse import contacts, db

    ds = contacts.master_of(str(who.user_id), who.org_id or "", make=False)
    if ds is None:
        return Known([])
    from .meeting_contacts import NOTE_HEAD

    me, name, links = str(ds.get("me_id") or ""), _owner_name(who), _links(who)
    ours, out = _own(who), []
    more = sorted({*map(str, also), *links})
    for r in db.rows(_PEOPLE, (ds["id"], ds["id"], DAYS, me, HALF, ds["id"], me, more)):
        said, company, note = r["relationship"] or "", r["company"] or "", r["note"] or ""
        reach = {str(e).lower() for e in r["emails"] or []}
        if _GONE.search(f"{said} {note}") or _PET.search(said) or reach & ours:
            continue
        p = Person(id=str(r["id"]), name=r["name"] or "", uid=r["uid"] or "", company=company, relationship=said, note=note,
                   birthday=r["birthday"] or "", nick=nick_in(company), days=int(r["days"] or 0),
                   times=int(r["times"] or 0), latest=r["latest"].date().isoformat() if r["latest"] else "",
                   made_by_rouh=note.startswith(NOTE_HEAD), phones=r["phones"] or [], emails=r["emails"] or [], ruled=bool(r["ruled"]))
        p.birthday_from = "card" if p.birthday else ""
        p.kin = links.get(p.id) or kin_of(said, name) or kin_of(company.partition(",")[2], name)
        p.points = float(r["w"] or 0) * (MADE_BY_ROUH if p.made_by_rouh else 1) + (WRITTEN if said else 0) + (
            RULE if p.ruled else 0)
        out.append(p)
    known = Known(out)
    linked, by_uid = _linked_birthdays(who), {p.uid: p for p in out if p.uid}
    for one in saved_birthdays(ds):
        p = by_uid.get(linked.get(one["event_key"], "")) or known.named(one["name"])
        if p is not None and not p.birthday:
            p.birthday, p.birthday_from = one["birthday"], "calendar"
    for p in out:
        p.points += SAVED_BIRTHDAY if p.birthday else 0
    return Known(out)


def _linked_birthdays(who) -> dict[str, str]:
    """The calendar birthdays the person tied to a contact in the brief: the event, and the card's uid."""
    from .models import BirthdayLink

    return dict(BirthdayLink.objects.filter(user_id=str(who.user_id), org_id=who.org_id or "")
                .values_list("event_key", "contact_uid")[:2000])


def saved_birthdays(ds) -> list[dict]:
    """The birthdays in the person's own calendars, each its name and "--MM-DD": the year of an event is the
    year it was written down, not the year anybody was born."""
    from . import birthdays
    from .synapse import db

    out, seen = [], set()
    for r in db.rows(_SAVED, (ds["id"],)):
        day = re.match(r"\d{4}-(\d\d-\d\d)", r["start"] or "")
        title = r["title"] or ""
        if not day or NOT_ONE.search(title):
            continue
        if not birthdays.is_birthday({"title": title, "calendar": r["calendar"], "all_day": r["all_day"] != "false"}):
            continue
        name = birthdays.name_in(title)
        key = (fold(name), day[1])
        if not name or key in seen:
            continue
        seen.add(key)
        out.append({"name": name, "birthday": f"--{day[1]}", "event_key": r["event_key"] or ""})
    return out


#: What a birthday calendar also holds that is nobody else's birthday.
NOT_ONE = re.compile(r"(?i)^(?:my|baby|мо[яй]т?)\b|[+&]|\bимен ден\b|\bimen den\b|\bname ?day\b|annivers|godishnin|годишнин")
