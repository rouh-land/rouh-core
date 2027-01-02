"""What one page from Notion becomes, where, and why, said before anything is done (/notion).

‹owner›, 1 January 2027: "I want to be able to see and understand the details of what's going to happen: if it is going to
join ... what Rou already has, how, where, which pages are going to go in Task Browser, and which pages are going to go
in something else. I need to see an explanation of why."

`gives` is worked out by the very code that carries a choice out (`notion_doing._entries`), from the page itself, so what
it says is what happens: the tasks by name, the contact with what is on it, that somebody is in the contacts already, or
that there is nothing on this page for that. `why` says where a reason comes from: from a word in a title, from where the
page was in Notion, or from Claude's reading of it, and never one for the other."""
from __future__ import annotations

from . import notion_import as ni
from . import notion_plan as np
from . import notion_sorting as sorting
from .wording import w

#: Why a group of each kind would do well that way: a reason from what such pages are, not from these ones.
WHY_WAY = {
    "app": "You come back to things like these, and an app makes that easier than pages do.",
    "goals": "In Rouh they are beside your work, where you and Rouh can go on with them.",
    "people": "Then they are on your phone too.",
    "tasks": "Then what is left to do stands beside your other tasks.",
    "meetings": "Then Rouh can tell you who said what, when you ask.",
    "lookup": "Then you can look them up in Rouh, and so can Rouh.",
    "keep": "Nothing in the titles says that you need them in Rouh.",
    "freed": "You took them out of the lock, so nothing is suggested.",
}


def why_way(topic: str) -> str:
    way = np._suggest(topic)
    return WHY_WAY["app"] if way == "app" else w(WHY_WAY.get(topic) or "") or WHY_WAY["keep"]


def why_group(topic: str, name: str) -> str:
    """Why these are a group."""
    if topic == "freed":
        return ""
    if topic == "few":
        return "They were on their own in Notion, and their titles do not say what they are."
    if topic not in np.TOPICS:
        return f"They were together in Notion, inside “{name}”."
    return "They are together because of words in their titles."


def _word(topic: str, title: str) -> str:
    """The word in a title that put it in its group, or ""."""
    for _, why, pattern in sorting.GROUPED:
        if np.OF_WHY.get(why) == topic and (m := pattern.search(title)):
            return m[0]
    return ""


def above(imp, rows: list, key: bytes) -> dict[int, list[tuple[int, str]]]:
    """The open pages each of these is inside of in Notion, nearest first: {n: [(n, title), …]}."""
    known: dict[int, tuple[int, str]] = {}
    want = {r.up for r in rows if r.up >= 0}
    for _ in range(12):
        want -= set(known)
        if not want:
            break
        got = list(ni._others(imp).filter(apart=False, n__in=list(want)).only("id", "n", "up", "key", "about", "made_from"))   # bounded: those one list's rows are in
        for p in got:
            known[p.n] = (p.up, ni._about(imp, p, ni._open_key(imp, p, key))["t"])
        want = {p.up for p in got if p.up >= 0}
    out = {}
    for r in rows:
        at, line = r.up, []
        while at in known and len(line) < 12:
            line.append((at, known[at][1]))
            at = known[at][0]
        out[r.n] = line
    return out


def why_page(topic: str, title: str, over: list[tuple[int, str]]) -> str:
    """Why one page is in its group, by titles alone."""
    if topic == "freed":
        return "You took it out of the lock."
    if topic in np.TOPICS and topic != "few":
        if word := _word(topic, title):
            return f"Its title says “{word}”."
        for _, t in over:
            if word := _word(topic, t):
                return f"It was inside “{t}” in Notion." if word.lower() == t.lower() else f"It was inside “{t}” in Notion, which says “{word}”."
        return ""
    if over:
        return f"It was inside “{over[-1][1]}” in Notion."
    return "It was on its own in Notion, and its title does not say what it is." if topic == "few" else ""


def _names(some: list[str]) -> str:
    shown = ", ".join(f"“{s}”" for s in some[:3])
    return shown + (f" and {len(some) - 3:,} more" if len(some) > 3 else "")


class Gives:
    """What pages of one import become, asked a page at a time."""

    def __init__(self, imp, all_, who, parents: set[int]):
        self.imp, self.all, self.who, self.parents = imp, all_, who, parents
        self._cards = None

    def in_contacts(self, card: dict) -> bool:
        from . import known_contact
        from .synapse.sources import contacts

        if self._cards is None:
            self._cards = contacts.all_cards(self.who.user_id, self.who.org_id)
        return bool(known_contact.matches(self._cards, card))

    def of(self, row, way: str, name: str) -> dict:
        """{"what": in words, "none": nothing would come of it}."""
        from . import notion_doing as doing

        if way in ("", "keep", "out"):
            return {"what": "", "none": False}
        title = self.all.titles[row.n]
        if row.kind in ("database", "folder") and way not in ("copy", "app"):
            return {"what": "Each page in it goes by itself.", "none": False}
        if way in ("copy", "app"):
            if row.kind == "folder":
                return {"what": "What is in it goes along.", "none": False}
            if row.kind in ("image", "file") and row.size > doing.BIG:
                return {"what": "It is bigger than 25 MB, so it stays here.", "none": True}
            return {"what": "", "none": False}
        text = self.all.text(row.n)
        if way == "task":
            some, done = doing._tasks_in(row, title, text, row.n in self.parents)
            if some:
                return {"what": "" if len(some) == 1 and not some[0].get("of") else
                        f"{doing._n(len(some), 'new task')}: {_names([t['title'] for t in some])}", "none": False}
            return {"what": w("Everything on it is done, so there is no task to make.") if done else
                    "What is inside it goes page by page." if row.n in self.parents else w("There is nothing to do on it, so no task."), "none": True}
        if way == "people":
            card = doing._person(title, text)
            if card is None:
                return {"what": "It has no phone number, email address or birthday, so no contact is made.", "none": True}
            if self.in_contacts(card):
                return {"what": "Somebody with this name, number or address is in your contacts already, and is left alone.", "none": True}
            has = doing._and(doing._n(len(card["add_phones"]), "number") if card["add_phones"] else "", doing._n(len(card["add_emails"]), "email address", "email addresses") if card["add_emails"] else "",
                             "a birthday" if card.get("birthday") else "")
            return {"what": f"A new contact with {has}", "none": False}
        if len(text.strip()) < 20:
            return {"what": "There are too few words on it for a note.", "none": True}
        return {"what": "", "none": False}


__all__ = ["Gives", "above", "why_group", "why_page", "why_way"]
