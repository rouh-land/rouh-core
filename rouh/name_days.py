"""Name days in the morning brief, beside the birthdays: whose name day it was yesterday, is
today and is tomorrow, among the person's contacts.

Petar, 27 December 2026, on Stefanovden, when Rouh had said nothing about the Stefans he
knows: "we already have birthdays in the morning brief. We should have name days too, in the
same spot." And the same day: "this should be done for everybody, not just for me ... I'm from
Bulgaria, but I might live somewhere else. I still have Bulgarian people, so the equivalent of
that should be considered for other people in other countries."

**A country is a file.** `namedays/<code>.json` holds one country's calendar and how to know its
people; a new country is a new file and no code. In it: `days` and `from_easter` (days counted
from its Easter), each with its names and, where the day has a name of its own, the `feast`;
`not_before_easter`, days that move to after Easter when Easter is later (Saint George in
Greece); `spelling`, `also` and `not`, how its names are written in Latin letters; `signs`, what
on a contact says they are from there; and `sources`. Every name is on **one** day of a
calendar. A name its sources do not agree on is left out rather than guessed. `elsewhere.json`
is the countries with no calendar here whose people look like those of one that has (a Russian
Ivanov beside a Bulgarian one), so that nobody is given another country's day.

**Whose name it is.** Only a card's first name is read, never its surname, company or note, so
Stefanova, San Stefano and Stefan's garage are nobody's name day. A title or a family word in
front (Dr, uncle) is passed over. A card saved as Dad has the name its relationship starts with
("Alex's father, Boris Petrov").

**Which calendar a contact keeps** (`country_of`). Where they are from, before where they live:
their letters and surname first; when several countries share those (-ov, -ova), their phone or
address decides between them, then where the person is from, then which of them the person knows
most people in. With no such sign it is the country of their phone or address, and a card that
is a first name and nothing else goes by the person's own (`homes`). Where the person is today
is never asked. Somebody whose contacts have no name days sees none.

**Who is said first.** Nobody has to mark anything: the closest to the person come first, by what the
two of them really had in common (`closeness.py`), at most `MOST` of the ones they know; with fewer
than `LEAST` the others fill up to that, and the rest are only counted and folded away.

**Whose.** The contacts are read by the person's `user_id` and `org_id`, through their Master.
"""
from __future__ import annotations

import itertools
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from . import vcard

#: The countries' files.
FOLDER = Path(__file__).with_name("namedays")

#: The most people named on a day, and how many are named when nobody is in touch.
MOST = 5
LEAST = 3

#: How long ago somebody last in touch still counts as in touch, in days.
IN_TOUCH_DAYS = 365

#: How much of an address book a country is before a bare first name in it is taken for one of
#: its people: this much, or less when the person is from there themselves.
HOME = 1 / 3
HOME_OWN = 1 / 10

#: How much of it a country is before a surname several countries share is taken for its.
SHARED = 1 / 20

#: Words in front of a first name that are not it.
_TITLES = {"dr", "mr", "mrs", "ms", "miss", "prof", "adv", "advokat", "eng", "ing", "dj", "sir", "father", "uncle",
           "aunt", "chicho", "lelya", "lelia", "lelq", "bate", "bai", "baba", "babi", "dyado", "diado", "vuicho",
           "kaka", "gospodin", "д-р", "др", "г-н", "г-жа", "проф", "адв", "инж", "чичо", "леля", "бате", "бай",
           "баба", "дядо", "вуйчо", "кака", "отец"}


# --- the countries ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def countries() -> dict[str, dict]:
    """Every country with a calendar, by its code."""
    return {one.stem: json.loads(one.read_text(encoding="utf-8")) for one in sorted(FOLDER.glob("*.json"))
            if one.stem != "elsewhere"}


@lru_cache(maxsize=1)
def _signs() -> dict[str, dict]:
    """What says somebody is from a country, for those with a calendar and those without."""
    known = {code: one["signs"] for code, one in countries().items()}
    elsewhere = json.loads((FOLDER / "elsewhere.json").read_text(encoding="utf-8"))
    return known | {one["country"]: one["signs"] for one in elsewhere}


# --- the days --------------------------------------------------------------------------------


def orthodox_easter(year: int) -> date:
    """Orthodox Easter Sunday, in today's calendar (Meeus's Julian rule, right for 1900 to 2099)."""
    d = (19 * (year % 19) + 15) % 30
    e = (2 * (year % 4) + 4 * (year % 7) - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return date(year, month, day + 1) + timedelta(days=13)


def western_easter(year: int) -> date:
    """Easter Sunday in the western churches (the Gregorian rule of Meeus, Jones and Butcher)."""
    a, (b, c) = year % 19, divmod(year, 100)
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    month, day = divmod(h + k - 7 * ((a + 11 * h + 22 * k) // 451) + 114, 31)
    return date(year, month, day + 1)


def feasts(code: str, day: date) -> list[tuple[str, tuple[str, ...]]]:
    """A country's name days on a date: what each is called ("" when it is only a day in the
    calendar) and its names."""
    country = countries()[code]
    sunday = (orthodox_easter if country.get("easter") == "orthodox" else western_easter)(day.year)
    found = [country["days"].get(f"{day:%m-%d}"), country.get("from_easter", {}).get(str((day - sunday).days))]
    for one in country.get("not_before_easter", []):
        month, on = map(int, one["day"].split("-"))
        kept = date(day.year, month, on)
        if day == (kept if kept > sunday else sunday + timedelta(days=one["then"])):
            found.append(one)
    return [(f.get("feast", ""), tuple(dict.fromkeys(f["names"].split()))) for f in found if f]


@lru_cache(maxsize=2048)
def spellings(code: str, name: str) -> frozenset[str]:
    """A name of a country as it is written there and in Latin letters, all in lower case."""
    country = countries()[code]
    rules = country.get("spelling", {})
    low = name.lower()
    # Read with its accents off, but for a letter the country has a rule for (й, å).
    plain = "".join(c if c in rules else "".join(p for p in unicodedata.normalize("NFD", c)
                                                 if not unicodedata.combining(p)) for c in low)
    ways, n = [], 0
    while n < len(plain):
        size = next((k for k in (3, 2, 1) if plain[n:n + k] in rules and n + k <= len(plain)), 0)
        ways.append(rules[plain[n:n + size]].split() if size else [vcard.latin(plain[n])])
        n += size or 1
    out = {"".join(one) for one in itertools.product(*ways)}
    out |= {low, vcard.latin(low)} | set(country.get("also", {}).get(name, "").split())
    # A contact's name is read with its marks off, which makes й an и, so both are here.
    return frozenset((out | {vcard.normalise(one) for one in out}) - set(country.get("not", {}).get(name, "").split()))


# --- whose name ------------------------------------------------------------------------------

#: "Alex's father, Boris (Bobby) Petrov. He calls him Dad.": the name a relationship starts with.
_CALLED = re.compile(r"^[^,.;]*,\s+([^\W\d_]{2,})(?:\s+\([^)]*\))?((?:\s+[^\W\d_a-zа-яα-ω][^\W\d_]+){1,2})\s*(?:[.,;(]|$)")


def _split(name: str) -> list[str]:
    """A card's name as words in lower case, its first name first: titles are passed over, and
    "Petrov, Stefan" is Stefan Petrov."""
    if name.count(",") == 1:
        last, first = name.split(",")
        name = f"{first} {last}" if first.strip() else last
    words = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", unicodedata.normalize("NFC", name.lower()))
    while len(words) > 1 and vcard.normalise(words[0]) in _TITLES:
        words.pop(0)
    return words


def words_of(name: str) -> list[str]:
    """The same words with their accents off, which is how they are compared."""
    return [vcard.normalise(w) for w in _split(name)]


def called(card: dict) -> str:
    """The name in a card's relationship, when the card itself is only what the person calls them."""
    found = _CALLED.match(card.get("relationship") or "") if len(_split(card.get("name") or "")) == 1 else None
    return f"{found[1]}{found[2]}" if found else ""


def _by_reach(card: dict, among) -> set[str]:
    """The countries of these a card's numbers and addresses are in."""
    phones = [re.sub(r"^00", "+", re.sub(r"[^\d+]", "", str(p))) for p in card.get("phones") or []]
    ends = [str(e).lower().rstrip("> ").rpartition(".")[2] for e in card.get("emails") or []]
    return {c for c in among if any(p.startswith(tuple(_signs()[c]["phones"])) for p in phones)
            or any(e in _signs()[c]["domains"] for e in ends)}


def _by_name(name: str) -> tuple[set[str], set[str]]:
    """The countries a name can only be from, and those it may be from."""
    words = _split(name)
    whole, last = " ".join(words), words[1:]
    only, maybe = set(), set()
    for code, signs in _signs().items():
        if ("letters" in signs and re.search(signs["letters"], whole)) or (
                "surnames" in signs and any(re.search(signs["surnames"], w) for w in last)):
            only.add(code)
        elif ("letters_shared" in signs and re.search(signs["letters_shared"], whole)) or (
                "shared" in signs and any(re.search(signs["shared"], w) for w in last)):
            maybe.add(code)
    return only, maybe


def country_of(card: dict, book: dict[str, float], origin: str = "") -> str:
    """The country a contact is from, as far as their card says, or "" (the module says how).
    `book` is how much of the address book each country is, by the numbers in it."""
    only, maybe = _by_name(called(card) or card.get("name") or "")
    for among in (only, maybe):
        if len(among) == 1 and among is only:
            return next(iter(among))
        if among:
            reach = _by_reach(card, among)
            most = max(sorted(reach or among), key=lambda c: (c == origin, book.get(c, 0)))
            return most if reach or most == origin or book.get(most, 0) >= SHARED else ""
    reach = _by_reach(card, countries())
    return max(sorted(reach), key=lambda c: (c == origin, book.get(c, 0))) if reach else ""


def homes(book: dict[str, float], origin: str) -> list[str]:
    """The countries a bare first name in this address book is taken to be from."""
    return [c for c in countries() if book.get(c, 0) >= (HOME_OWN if c == origin else HOME)]


def in_touch(card: dict, day: date) -> bool:
    """Whether the person is really in touch with them: a relationship that is known, or
    something with both of them on it in the last year."""
    if card.get("relationship"):
        return True
    try:
        latest = datetime.fromisoformat(card.get("latest") or "")
    except ValueError:
        return False
    if latest.tzinfo is not None:
        latest = latest.astimezone(timezone.utc)
    return latest.date() >= day - timedelta(days=IN_TOUCH_DAYS)


def _shown(card: dict) -> dict:
    return {"name": card["name"], "company": called(card) or card.get("company") or "", "contact_id": card["id"]}


def keepers(day: date, cards: list[dict], book: dict[str, float], origin: str = "", points=None) -> list[tuple[dict, str, str]]:
    """Whose name day it is, the ones the person is closest to first (`points`, `closeness.py`): each
    card, the country whose calendar it keeps and what that day is called there."""
    found = {code: feasts(code, day) for code in countries()}
    spelled = {code: set().union(*(spellings(code, n) for _feast, names in on for n in names))
               for code, on in found.items() if on}
    own = homes(book, origin)
    theirs = []
    for card in cards:
        first = (words_of(called(card) or card.get("name") or "") or [""])[0].split("-")[0]
        keeps = [code for code, names in spelled.items() if first in names]
        if not keeps or vcard.normalise(card["name"]) == vcard.normalise(card.get("company") or ""):
            continue  # nobody's day, or a firm's own card
        code = country_of(card, book, origin)
        if not code and len(words_of(card["name"])) == 1 and not any(_by_name(card["name"])):
            abroad = any(str(p).strip().startswith(("+", "00")) for p in card.get("phones") or [])
            code = next((c for c in own if c in keeps and (not abroad or keeps == [c])), "")
        if code in keeps:
            feast = next((f for f, names in found[code] if any(first in spellings(code, n) for n in names)), "")
            theirs.append((card, code, feast))
    ordered = sorted(theirs, key=lambda one: (-(points(one[0]["id"]) if points else 0), not in_touch(one[0], day),
                                              vcard.normalise(one[0]["name"])))
    # Two cards of the same person, by the whole name, are one line.
    seen: set[str] = set()
    people = []
    for card, code, feast in ordered:
        key = " ".join(words_of(called(card) or card["name"]))
        if len(key.split()) > 1 and key in seen:
            continue
        seen.add(key)
        people.append((card, code, feast))
    return people


def of_day(day: date, people: list[tuple[dict, str, str]], abroad: bool, points=None) -> dict | None:
    """A day's name days as the brief says them: by the country whose day it is, who is named and
    who is folded away under them. `abroad` says the country, which goes without saying while all
    of them are the person's own."""
    if not people:
        return None
    from .closeness import KNOWN

    close = sum(1 for card, *_ in people if (points(card["id"]) >= KNOWN if points else in_touch(card, day)))
    named = max(min(close, MOST), min(LEAST, len(people)))
    groups: dict[str, dict] = {}
    for n, (card, code, feast) in enumerate(people):
        group = groups.setdefault(code, {"label": "", "feasts": [], "people": [], "more": []})
        group["people" if n < named else "more"].append(_shown(card))
        # Two feasts can meet on a date: only the ones somebody here keeps are said.
        if feast and feast not in group["feasts"]:
            group["feasts"].append(feast)
    for n, (code, group) in enumerate(groups.items()):
        if len(group["more"]) == 1:
            group["people"].append(group["more"].pop())  # a fold that holds one name costs more than the name
        country = countries()[code]["country"]
        # That these are name days is said once.
        said = "Name day" if not abroad else f"In {country}" if n else f"Name day in {country}"
        group["label"] = ": ".join([said, *filter(None, [" and ".join(group.pop("feasts"))])])
    return {"groups": list(groups.values())}


def whose(who, days: dict[str, date], points=None) -> tuple[dict, dict[str, float], str]:
    """Whose name day each of these days is (`keepers`), how much of the address book each country
    is, and where the person is from."""
    from .synapse.sources import contacts

    wanted = sorted({way for day in days.values() for code in countries() for _feast, names in feasts(code, day)
                     for name in names for way in spellings(code, name)})
    read = contacts.with_a_name_of(str(who.user_id), who.org_id or "", wanted,
                                   {code: (one["phones"], one["domains"]) for code, one in _signs().items()})
    book = {code: n / read["cards"] for code, n in read["from"].items()} if read["cards"] else {}
    origin = country_of(read["me"], book) if read["me"] else ""
    return {key: keepers(day, read["found"], book, origin, points) for key, day in days.items()}, book, origin


def gather(who, days: dict[str, date], points=None) -> dict:
    """The name days of the days given, by their keys, and whether they are for this person."""
    theirs, book, origin = whose(who, days, points)
    own = homes(book, origin)
    seen = {code for people in theirs.values() for _card, code, _feast in people}
    abroad = len(seen) > 1 or not seen <= {origin, *own}
    return {"on": bool(own), "days": {key: of_day(day, theirs[key], abroad, points) for key, day in days.items()}}
