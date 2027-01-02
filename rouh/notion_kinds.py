"""What a part of somebody's Notion can be, and what it can become in Rouh (`rouh/notion_tree.py`).

‹owner›, 2 January 2027: "find all groups and types of data and label them", and the same day, of what they become: "apps:
x, y, z. Things that go in tasks: x y z, things that go in archive". So a kind says what something is, in words that fit
any language and any person's Notion, as Claude is told it (`rouh/notion_method.py`); a destination says what becomes of
it, where, and whether Rouh can do that today (`rouh/notion_doing.py`) or it would have to be built."""
from __future__ import annotations

from typing import NamedTuple

from .wording import w


class Kind(NamedTuple):
    name: str
    about: str


KINDS: dict[str, Kind] = {
    "journal": Kind("Journal", "a person's own entries over time (diary, day log, morning pages, gratitude), whatever it is called"),
    "personal": Kind("Private notes", "therapy, relationships, letters, intimate or confessional notes, notes on how somebody feels"),
    "health": Kind("Health", "symptoms, medication, test results, doctor's visits"),
    "secrets": Kind("Passwords and codes", "passwords, codes, recovery phrases"),
    "tasks": Kind("To-do list", "a to-do list"),
    "projects": Kind("List of projects", "a list of several projects"),
    "project": Kind("Project", "everything of ONE piece of work that has an aim and an end (a renovation, a launch, a wedding, one client job), with its notes, tasks, tables. Not a book or made-up world (writing), not a course (study), not a shop, home or job that goes on (area)"),
    "goals": Kind("Goals", "goals, resolutions, OKRs"),
    "tracker": Kind("Habits and measures", "the same thing measured again and again: habits, workouts, sleep, weight, mood scores, a cleaning rota"),
    "meetings": Kind("Meeting notes", "meeting notes or agendas"),
    "people": Kind("People", "persons: contacts, friends, staff, candidates, students"),
    "clients": Kind("Clients and companies", "customers, leads, companies, sponsors, deals"),
    "library": Kind("Books, films and links", "things to read, watch, listen to or play; saved links; quotes"),
    "recipes": Kind("Recipes", "recipes and meals"),
    "trips": Kind("Trips", "travel plans, trips, packing"),
    "places": Kind("Places", "restaurants, sights, hotels not of one trip"),
    "money": Kind("Money", "budget, expenses, invoices, subscriptions, tax"),
    "things": Kind("Things you own or want", "things owned, wanted or kept (inventory, wish list, plants, gifts)"),
    "reference": Kind("To look up", "to look up again: how-to, house, documents, sizes, checklists, rules, settings"),
    "wiki": Kind("Team handbook", "a team's shared knowledge: handbook, policies, processes, technical docs"),
    "study": Kind("Courses", "courses, lectures, assignments, exams"),
    "writing": Kind("Writing", "drafts, scripts, content calendar; a book or made-up world with all its chapters, characters, places and notes"),
    "notes": Kind("Notes on subjects", "knowledge notes, research, articles kept or summarised"),
    "events": Kind("Dates", "dates: calendar, birthdays, bookings, appointments"),
    "ideas": Kind("Ideas", "a list of ideas"),
    "records": Kind("A table of its own", "any other table of like things with a state: bugs, job applications, orders, requests, experiments"),
    "pile": Kind("Loose notes", "a heap of unrelated quick notes that do not belong together"),
    "template": Kind("A template, hardly used", "a template or Notion starter page hardly or never filled in"),
    "empty": Kind("Nothing in it", "nothing in it"),
    "unknown": Kind("I cannot tell", "cannot be told"),
}
#: What its owner would mind standing open.
PRIVATE = frozenset({"journal", "personal", "health", "secrets"})


class Dest(NamedTuple):
    name: str
    #: What that means, in a line; where in Rouh; and whether Rouh can do it today, with what it can do meanwhile.
    line: str
    where: str
    today: bool
    now: str
    #: Whether it is among the choices. One that is not stays named where somebody had chosen it.
    offered: bool = True


#: What a page can become. ‹owner›, 2 January 2027: "That means apps: x, y, z. Things that go in tasks: x y z, things that
#: go in archive, etc". In the order they are offered.
DESTS: dict[str, Dest] = {
    "pages": Dest("Documents", "Saved for reference, same folder structure and text", "", False, "Today Rouh can only put them into one flat list inside a task. Real folders, in a place to read, come first."),
    "app": Dest("App", "An app of its own, from all of it", "In Apps", True, ""),
    "task": Dest("Tasks", "A list of what is still to do", "In the task browser", True, ""),
    "goals": Dest("Goals", "A goal for each", "In Goals", False, "Until then it can be kept as documents."),
    "people": Dest("Contacts", "The people in it, on your phone too", "In your contacts", True, "Only those with a number, an address or a birthday. What you wrote about them would be kept as documents, which has to be built."),
    "calendar": Dest("Calendar", "The dates in it", "In your calendar", False, "Until then it can be kept as documents."),
    "travel": Dest("Travel", "A trip for each", "In Travel", False, "Until then it can be an app of its own, or documents."),
    "memory": Dest("Memory", "What Rouh should know when you ask", "In Rouh's memory", True, "", False),
    "private": Dest("To lock", "For you alone, behind your PIN", "On this page, locked", True, "Nothing is locked from this page yet. A journal that opens beside your dreams has to be built."),
    "archive": Dest("Archive", "Out of the way, nothing deleted", "On this page", True, ""),
}
#: What each kind becomes where it stands by itself and its owner has not said otherwise. Nearly everything in a Notion is
#: a document to look up: ‹owner›, 2 January 2027, "All of those are in reality some documents that need to be saved for
#: reference. Same folder structure and text." What a whole section becomes is in `notion_tree.py`.
GOES = {
    "journal": "private", "personal": "private", "health": "private", "secrets": "private",
    "tasks": "task", "projects": "pages", "project": "pages", "goals": "goals", "tracker": "app", "meetings": "pages", "people": "people", "clients": "people",
    "library": "app", "recipes": "app", "trips": "travel", "places": "pages", "money": "pages", "things": "pages", "reference": "pages", "wiki": "pages", "study": "pages",
    "writing": "pages", "notes": "pages", "events": "calendar", "ideas": "pages", "records": "pages", "pile": "pages", "template": "archive", "empty": "archive", "unknown": "",
}


def told() -> dict:
    """What the page needs of them."""
    return {"dests": [[k, {"name": w(v.name), "line": w(v.line), "where": w(v.where), "today": w(v.today), "now": v.now, "offered": v.offered}] for k, v in DESTS.items()]}


__all__ = ["DESTS", "GOES", "KINDS", "PRIVATE", "Dest", "Kind", "told"]
