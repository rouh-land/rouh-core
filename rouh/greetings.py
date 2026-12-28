"""Birthdays and name days with a ready message: whose they are, what to send, and when to say so.

The owner, 27 December 2026, on Stefanovden: "for the very important people and the people I talk to on a daily
basis ... it should notify me and prepare a whole setup message", "all of those should be on the day of", except the
family: "3 day in advance and a page with present ideas", and "namedays don't need to have vip treatment, no
presents". And: "I will be copy pasting manually. Just store them somewhere so that I know where to find them. This
should be combined with the birthday notes in the morning brief somehow."

- **Whose.** `closeness.people` says who is family, who is close and who is only named in the morning brief. One
  press on a person overrules it (`choose`, `GreetingPerson`).
- **What.** `plan` keeps one row for every birthday and name day of somebody close in the next `AHEAD` days, with a
  plain message from the start, and `greetings_words.write` puts a better one there, on the person's own Claude plan.
  What the person typed is never written over.
- **When.** From `TELL_FROM` on their own clock, on the day: at most `A_DAY` notifications, birthdays before name
  days and the closest first; the others wait on the page and in the brief. Somebody whose last two were neither
  opened nor copied is not told about again (`_quiet`). `IDEAS_BEFORE` days before a family birthday, one with
  present ideas (`greetings_ideas.py`), looked for a day earlier.
- **Where.** `/birthdays` (`web/greetings.py`, `greetingspage.js`), and today's in the morning brief beside each
  name (`in_brief`).

Nothing here sends a message to anybody or buys anything. Only the owner has a Synapse Master, so only the owner
has any of this. Every row is asked for by organisation and account together.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import date, datetime, timedelta

from . import birthdays, clock, closeness, name_days

log = logging.getLogger("rouh.greetings")

BIRTHDAY, NAME_DAY = "birthday", "name_day"
FAMILY, CLOSE, BRIEF = "family", "close", "brief"
#: How many days ahead messages are ready, and how many a family birthday is on the page before.
AHEAD, FAMILY_AHEAD = 14, 35
#: Three days before a family birthday the person is told of the present ideas, looked for a day earlier.
IDEAS_BEFORE = 3
#: The hours of the person's own clock in which they are told, and how many are told of in a day.
TELL_FROM, TELL_UNTIL = 9, 21
A_DAY = 3
#: How long a message may be, and how far back Earlier goes.
LONGEST, EARLIER_DAYS, EARLIER_MOST = 1000, 60, 40


class Refused(ValueError):
    """Something asked for that cannot be done, in words for the person."""


def _mine(who) -> dict:
    return {"org_id": str(who.org_id or ""), "user_id": str(who.user_id)}


def _rows(who):
    from .models import Greeting

    return Greeting.objects.filter(**_mine(who))


def today_of(who) -> date:
    return datetime.now(clock.zone_of(who)).date()


# --- who ---------------------------------------------------------------------------------------


def picks(who) -> dict[str, str]:
    from .models import GreetingPerson

    # bounded: one short row for each contact the person has pressed a choice on by hand
    return dict(GreetingPerson.objects.filter(**_mine(who)).values_list("contact_id", "pick"))


def tier_of(person: closeness.Person, picked: dict[str, str]) -> str:
    return picked.get(person.id) or (FAMILY if person.kin else CLOSE if person.is_close else BRIEF)


def why(person: closeness.Person, picked: dict[str, str]) -> str:
    """Why Rouh does what it does for somebody, in one sentence."""
    if person.id in picked:
        return "You picked this."
    if person.kin:
        kin = person.kin
        said = f"The {kin.split()[-1]} of your child" if kin.startswith("child's") else f"Your {kin}"
        return f"{said}, as you wrote on the contact."
    parts = []
    if person.times:
        many = "once" if person.times == 1 else f"{person.times} times"
        parts.append(f"You were in touch {many} in the last year")
    if person.ruled:
        parts.append("you made a rule about them")
    if person.relationship:
        parts.append("you wrote down who they are to you")
    if person.birthday_from == "calendar":
        parts.append("their birthday is in your calendar")
    elif person.birthday:
        parts.append("their birthday is on the contact")
    said = ", and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts) or "Seldom in touch in the last year"
    return said[:1].upper() + said[1:] + "."


def _person(p: closeness.Person, picked: dict[str, str]) -> dict:
    return {"key": p.id, "name": p.name, "as": tier_of(p, picked), "why": why(p, picked)}


def faces(who, ids) -> dict[str, str]:
    """Where the photo of each of these contacts is drawn from, for those who have one."""
    from . import meeting_people
    from .synapse import contacts, db

    ds, ids = contacts.master_of(str(who.user_id), who.org_id or "", make=False), sorted({str(i) for i in ids if i})[:250]
    if ds is None or not ids:
        return {}
    rows = db.rows("SELECT id, meta FROM synapse.item WHERE dataset_id = %s AND kind = 'person' AND id::text = ANY(%s) LIMIT 250",
                   (ds["id"], ids))
    return {str(r["id"]): url for r in rows if (url := meeting_people.photo_url(str(r["id"]), r["meta"] or {}))}


def _faced(who, rows: list[dict], key: str = "key") -> list[dict]:
    """The rows, each with its person's photo or ""."""
    found = faces(who, [r[key] for r in rows])
    for r in rows:
        r["photo"] = found.get(r[key], "")
    return rows


def people(who) -> dict:
    """Who Rouh writes for, the closest first, and whoever the person set to the brief only."""
    picked = picks(who)
    known = closeness.people(who, also=picked)
    rows = [_person(p, picked) for p in known.people if tier_of(p, picked) != BRIEF or p.id in picked]
    order = {FAMILY: 0, CLOSE: 1, BRIEF: 2}
    return {"people": _faced(who, sorted(rows, key=lambda r: order[r["as"]])[:200])}


def find(who, query: str) -> dict:
    """The contacts a few words find, whoever they are, each with what Rouh does for them."""
    from .people import People
    from .synapse import contacts

    if not query.strip():
        return {"people": []}
    found = [str(r["id"]) for r in contacts.search(str(who.user_id), who.org_id or "", query[:80], limit=12)]
    # And those kept in Rouh alone, in nobody's address book.
    found += [p.id for p in People().search(str(who.user_id), who.org_id or "", query[:80])[:12] if p.id not in found]
    picked = picks(who)
    known = closeness.people(who, also=found)
    return {"people": _faced(who, [_person(known.by_id[i], picked) for i in found if i in known.by_id])}


def choose(who, contact_id: str, pick: str) -> None:
    """What the person wants for one contact, over what Rouh worked out."""
    from .models import GreetingPerson
    from .synapse import contacts

    if pick not in (FAMILY, CLOSE, BRIEF):
        raise Refused("Pick Family, Message or No message.")
    if contacts.person_by_id(str(who.user_id), who.org_id or "", contact_id) is None:
        raise Refused("That contact is not in your contacts any more.")
    GreetingPerson.objects.update_or_create(**_mine(who), contact_id=str(contact_id),
                                            defaults={"pick": pick, "at": time.time()})
    if pick == BRIEF:
        _rows(who).filter(contact_id=str(contact_id), day__gte=today_of(who)).update(tier=BRIEF)
    else:
        plan(who)


# --- what is coming ----------------------------------------------------------------------------


def next_birthday(birthday: str, today: date) -> date | None:
    """The next day a birthday falls on, today included."""
    md = birthdays.month_day(birthday)
    if md is None:
        return None
    for year in (today.year, today.year + 1):
        try:
            day = date(year, *md)
        except ValueError:
            day = date(year, 2, 28)
        if day >= today:
            return day
    return None


def plan(who, today: date | None = None) -> int:
    """The rows for everybody close whose day is near: new ones made, ones that no longer hold taken away.
    Answers how many are waiting for their words."""
    from .models import Greeting

    today = today or today_of(who)
    picked = picks(who)
    known = closeness.people(who, also=picked)
    wanted: dict[tuple, dict] = {}
    country: dict[str, str] = {}
    days = {str(n): today + timedelta(days=n) for n in range(AHEAD + 1)}
    for key, found in name_days.whose(who, days, known.points)[0].items():
        for card, code, feast in found:
            country[card["id"]] = code
            p = known.by_id.get(card["id"])
            if p is not None and tier_of(p, picked) != BRIEF:
                wanted[(p.id, NAME_DAY, days[key])] = {"name": p.name, "feast": feast, "tier": tier_of(p, picked),
                                                       "country": code}
    for p in known.people:
        tier, day = tier_of(p, picked), next_birthday(p.birthday, today)
        if tier == BRIEF or day is None or (day - today).days > (FAMILY_AHEAD if tier == FAMILY else AHEAD):
            continue
        wanted[(p.id, BIRTHDAY, day)] = {"name": p.name, "age": birthdays.age_on(p.birthday, day), "tier": tier,
                                         "country": country.get(p.id) or country_of(p)}
    rows = {(r.contact_id, r.occasion, r.day): r for r in _rows(who).filter(day__gte=today)[:1000]}
    for key, r in rows.items():
        if key in wanted:
            Greeting.objects.filter(id=r.id).update(**wanted[key], **({"example": False} if r.example else {}))
        elif not (r.example or r.edited_at or r.copied_at or r.told_at):
            r.delete()
    for (contact_id, occasion, day), about in wanted.items():
        if (contact_id, occasion, day) not in rows:
            Greeting.objects.get_or_create(**_mine(who), contact_id=contact_id, occasion=occasion, day=day, defaults={
                **about, "text": plain(occasion, about["name"], about["country"]), "created_at": time.time()})
    return _to_write(who, today).count()


def _to_write(who, today: date):
    return _rows(who).filter(day__gte=today, written_at=0, edited_at=0, tries__lt=3).exclude(tier=BRIEF).order_by("day", "id")


def country_of(p: closeness.Person) -> str:
    """The country a contact is from as far as their card says, for the language of the plain words."""
    return name_days.country_of({"name": p.name, "relationship": p.relationship, "phones": p.phones,
                                 "emails": p.emails}, {})


def plain(occasion: str, name: str, country: str) -> str:
    """The words when no model wrote any. In Bulgarian without the name, which would need its own ending."""
    if country == "bg":
        return "Честит рожден ден! Много здраве и усмивки!" if occasion == BIRTHDAY else "Честит имен ден! Много здраве!"
    first = "" if name_days.called({"name": name}) else (name.split() or [""])[0]
    return f"Happy {'birthday' if occasion == BIRTHDAY else 'name day'}{', ' + first if first else ''}!"


# --- the page ----------------------------------------------------------------------------------


def when_words(day: date, today: date) -> str:
    gap = (day - today).days
    if gap in (0, 1, -1):
        return {0: "today", 1: "tomorrow", -1: "yesterday"}[gap]
    return f"{day:%A}, {day.day} {day:%B}" if gap > 0 else f"{day.day} {day:%B}"


def shown(row, today: date) -> dict:
    return {"id": row.id, "name": row.name, "occasion": row.occasion, "day": row.day.isoformat(),
            "when": when_words(row.day, today), "away": (row.day - today).days, "feast": row.feast, "age": row.age or 0, "text": row.text,
            "copied": bool(row.copied_at), "example": row.example}


def page(who) -> dict:
    """The list: today, the next two weeks, the family's birthdays, and what was."""
    today = today_of(who)
    near = list(_rows(who).filter(day__gte=today, day__lte=today + timedelta(days=AHEAD)).exclude(tier=BRIEF)
                .order_by("day", "-occasion", "id")[:200])
    picked = picks(who)
    known = closeness.people(who, also=[*picked, *{r.contact_id for r in near}])
    near.sort(key=lambda r: (r.day, r.occasion != BIRTHDAY, -known.points(r.contact_id)))
    ideas = {r.contact_id: r.id for r in _rows(who).filter(occasion=BIRTHDAY, day__gte=today).exclude(ideas={})[:50]}
    family = []
    photo = faces(who, [r.contact_id for r in near] + [p.id for p in known.people if tier_of(p, picked) == FAMILY])
    for p in known.people:
        if tier_of(p, picked) != FAMILY:
            continue
        day = next_birthday(p.birthday, today)
        family.append({"id": ideas.get(p.id, 0), "name": p.name, "ideas": p.id in ideas, "day": day, "photo": photo.get(p.id, ""),
                       "when": when_words(day, today) if day else "",
                       "age": birthdays.age_on(p.birthday, day) or 0 if day else 0})
    family.sort(key=lambda f: f.pop("day") or date.max)
    cards = [shown(r, today) | {"photo": photo.get(r.contact_id, "")} for r in near]
    return {"today": [c for c in cards if not c["away"]], "soon": [c for c in cards if c["away"]], "family": family,
            "earlier": [shown(r, today) for r in _rows(who).filter(
                day__lt=today, day__gte=today - timedelta(days=EARLIER_DAYS)).exclude(tier=BRIEF)
                .order_by("-day", "id")[:EARLIER_MOST]]}


def get(who, number: int):
    row = _rows(who).filter(id=number).first()
    if row is None:
        raise Refused("That day is no longer on the list.")
    return row


def one(who, number: int, *, opened: bool = False) -> dict:
    """One person's day, with who they are to the person and the present ideas."""
    row = get(who, number)
    if opened and not row.opened_at:
        _rows(who).filter(id=row.id).update(opened_at=time.time())
    picked = picks(who)
    p = closeness.people(who, also=[row.contact_id]).by_id.get(row.contact_id)
    out = shown(row, today_of(who)) | {"person": _person(p, picked) if p else None, "ideas": None,
                                       "photo": faces(who, [row.contact_id]).get(row.contact_id, "")}
    ideas = row.ideas or {}
    if ideas.get("state"):
        out["ideas"] = {"state": ideas["state"], "known": ideas.get("known") or "", "note": ideas.get("note") or "",
                        "items": [{**{k: i.get(k) or "" for k in ("title", "price", "shop", "url")}, **reason(i.get("why") or ""),
                                   "picture": f"/api/greetings/picture/{i['picture']}" if i.get("picture") else ""}
                                  for i in ideas.get("items") or []]}
    elif row.occasion == BIRTHDAY and out["person"] and out["person"]["as"] == FAMILY:
        out["ideas"] = {"state": "none", "known": "", "items": [], "note": ""}
    return out


#: How an idea that rests on nothing known starts (`greetings_ideas.BRIEF`), and one that says so further on.
_ONLY_A_GUESS = re.compile(r"(?i)^\s*(?:it(?:'|\u2019)?s |this is )?(?:only|just) a guess\s*[:,.;-]\s*")
_GUESS = re.compile(r"(?i)(?<!not )\ba guess\b|\b(?:I|we)(?:'m| am| are) guessing\b|\bguesswork\b")


def reason(why_: str) -> dict:
    """Why an idea fits, and whether it is a guess, which the page marks; the words then need not start with it."""
    said = _ONLY_A_GUESS.sub("", why_)
    return {"why": said[:1].upper() + said[1:], "guess": said != why_ or bool(_GUESS.search(why_))}


def edit(who, number: int, text: str) -> None:
    """The person's own words, kept as typed and never written over."""
    get(who, number)
    _rows(who).filter(id=number).update(text=str(text or "")[:LONGEST], edited_at=time.time(), copied_at=0)


def copied(who, number: int) -> None:
    get(who, number)
    _rows(who).filter(id=number).update(copied_at=time.time())


def in_brief(who, part: dict | None) -> None:
    """Today's ready messages put beside the names they are for in the brief's Birthdays part."""
    today = today_of(who)
    if part:
        part["messages"] = _rows(who).exists()
    day = next((d for d in (part or {}).get("days") or [] if d.get("date") == today.isoformat()), None)
    if day is None:
        return
    rows = list(_rows(who).filter(day=today).exclude(tier=BRIEF)[:200])
    ready = {(r.contact_id, r.occasion): shown(r, today) for r in rows}
    for person in day.get("people") or []:
        person["greeting"] = ready.get((str(person.get("contact_id") or ""), BIRTHDAY))
    nd = day.get("name_day") or {}
    for group in nd.get("groups") or []:
        for person in [*group.get("people", []), *group.get("more", [])]:
            person["greeting"] = ready.get((str(person.get("contact_id") or ""), NAME_DAY))


# --- telling the person ------------------------------------------------------------------------


def _quiet(who, row) -> bool:
    """Whether the last two times they were told of this person nothing came of it. Never for the family."""
    last = list(_rows(who).filter(contact_id=row.contact_id, told_at__gt=0, day__lt=row.day).order_by("-day")
                .values_list("opened_at", "copied_at")[:2])
    return row.tier != FAMILY and len(last) == 2 and not any(o or c for o, c in last)


def due(who, now: datetime) -> list[tuple[str, object, int]]:
    """What to tell the person of at this moment: (what, the row, how many more there are today)."""
    if not TELL_FROM <= now.hour < TELL_UNTIL:
        return []
    today = now.date()
    out: list[tuple[str, object, int]] = []
    soon = _rows(who).filter(tier=FAMILY, occasion=BIRTHDAY, example=False, ideas_told_at=0, day__gt=today,
                             day__lte=today + timedelta(days=IDEAS_BEFORE)).order_by("day")[:10]
    out += [("ideas", r, 0) for r in soon if (r.ideas or {}).get("state") == "ready"]
    rows = list(_rows(who).filter(day=today).exclude(tier=BRIEF)[:200])
    left = A_DAY - sum(1 for r in rows if r.told_at)
    waiting = [r for r in rows if not r.told_at and not r.copied_at and not r.opened_at and not _quiet(who, r)]
    if left > 0 and waiting:
        known = closeness.people(who)
        waiting.sort(key=lambda r: (r.occasion != BIRTHDAY, r.tier != FAMILY, -known.points(r.contact_id)))
        more = len(waiting) - left
        out += [("day", r, more if n == left - 1 and more > 0 else 0) for n, r in enumerate(waiting[:left])]
    return out


async def tell(who, what: str, row, more: int, link) -> None:
    """One notification, its message whole, so it can be copied from the phone too."""
    from . import addressing, notices

    address = f"{addressing.BIRTHDAYS}/{row.id}"
    if what == "ideas":
        title = f"{row.name}: birthday on {row.day:%A}"
        body, label = f"Present ideas are ready, {len(row.ideas.get('items') or [])} of them.", "Present ideas"
    else:
        said = (f"turns {row.age} today" if row.age else "birthday today") if row.occasion == BIRTHDAY else (
            row.feast or "name day today")
        title = f"{row.name}: {said}"
        body, label = row.text, "Open the message"
    also = f"\n\nAnd {more} more today, on the same page." if more else ""
    await notices.notify(title=title, body=body + also, link=address, link_label=label, kind="birthday", who=who,
                         key=f"greeting:{what}:{row.id}", phone_text=f"{title}\n\n{body}{also}\n\n{link(address)}")
    field = "ideas_told_at" if what == "ideas" else "told_at"
    await asyncio.to_thread(lambda: _rows(who).filter(id=row.id).update(**{field: time.time()}))


class Greetings:
    """The loop: plans each hour, has the words written, looks for present ideas, and tells the person."""

    def __init__(self, *, tenancy, public_url: str) -> None:
        self.tenancy, self.public_url = tenancy, (public_url or "").rstrip("/")
        self._task: asyncio.Task | None = None
        self._planned: dict[str, tuple] = {}

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _run(self) -> None:
        await asyncio.sleep(45)
        while True:
            for who in await asyncio.to_thread(self._people):
                try:
                    await self.beat(who)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    log.exception("the greetings' beat failed for %s", who.user_id)
            await asyncio.sleep(60)

    def _people(self) -> list:
        """Everybody with contacts of their own: whoever has a Synapse Master."""
        from .models import User
        from .synapse import contacts

        out = []
        for user in User.objects.filter(is_active=True, is_guest=False).exclude(org_id="")[:100]:
            who = self.tenancy.identity_of(str(user.pk))
            if who is not None and contacts.master_of(str(who.user_id), who.org_id or "", make=False) is not None:
                out.append(who)
        return out

    async def beat(self, who) -> None:
        from . import greetings_ideas, greetings_words

        now = datetime.now(clock.zone_of(who))
        at = (now.date(), now.hour)
        if self._planned.get(str(who.user_id)) != at:
            await asyncio.to_thread(plan, who, now.date())
            self._planned[str(who.user_id)] = at
        await greetings_ideas.look(who, now.date())
        # The words first, so a notification carries the good ones: a few each minute.
        for row in await asyncio.to_thread(lambda: list(_to_write(who, now.date())[:3])):
            await greetings_words.write(who, row)
        for what, row, more in await asyncio.to_thread(due, who, now):
            if row.written_at or row.edited_at or row.tries or what == "ideas" or now.hour > TELL_FROM:
                await tell(who, what, row, more, lambda path: self.public_url + path)


__all__ = ["Greetings", "Refused", "choose", "copied", "due", "edit", "find", "in_brief", "one", "page", "people",
           "plain", "plan", "tell"]
