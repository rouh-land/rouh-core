"""What a part of somebody's Notion can be, and what each would become in Rouh (`rouh/notion_read.py`).

‹owner›, 2 January 2027: "find all groups and types of data and label them, design a solution for each when they get
imported", and of the page: it is "about planning the import and recognizing what goes where and how". So each kind says
what it would become, where and how, and whether that works today or would have to be built: `today` is true only where
`rouh/notion_doing.py` does just that now, and `now` says what it can do meanwhile. `about` is what Claude is told a kind
is (`rouh/notion_method.py`), in words that fit any language and any person's Notion."""
from __future__ import annotations

from typing import NamedTuple


class Kind(NamedTuple):
    name: str
    about: str
    what: str
    where: str
    how: str
    today: bool
    now: str
    #: The way `notion_doing` has for it, or "" where it goes nowhere.
    way: str
    #: Its painted box (`static/notionart`).
    art: str


SHUT = "Behind your PIN"
PAGES = "Pages in Rouh"
BROWSER = "In the task browser, as one new task"
AS_THEY_ARE = "The pages as they are, with their pictures and tables, in the same order. Rouh can search them."

KINDS: dict[str, Kind] = {
    "journal": Kind("Journal", "a person's own entries over time (diary, day log, morning pages, gratitude), whatever it is called",
                    "A journal behind your PIN", "Beside the dream journal, under the same lock", "Every entry with its day, in order, for you alone.", False,
                    "Today it can only be locked here, on this page.", "", "freed"),
    "personal": Kind("Private notes", "therapy, relationships, letters, intimate or confessional notes, notes on how somebody feels",
                     SHUT, "On this page, locked", "They stay as they are. No AI reads them from then on.", True, "", "", "freed"),
    "health": Kind("Health", "symptoms, medication, test results, doctor's visits",
                   SHUT, "On this page, locked", "They stay as they are. No AI reads them from then on.", True, "", "", "freed"),
    "secrets": Kind("Passwords and codes", "passwords, codes, recovery phrases",
                    SHUT, "On this page, locked", "They stay locked. A password manager is the better place for them.", True, "", "", "freed"),
    "tasks": Kind("To-do list", "a to-do list",
                  "Tasks", "In the task browser", "A task for each thing that is not done. What is done stays behind.", True, "", "task", "tasks"),
    "projects": Kind("List of projects", "a list of several projects",
                     "A task for each project", "In the task browser", "One task for each row that is not finished, with its words.", True, "", "task", "tasks"),
    "project": Kind("Project", "everything of ONE piece of work that has an aim and an end (a renovation, a launch, a wedding, one client job), with its notes, tasks, "
                    "tables. Not a book or made-up world (writing), not a course (study), not a shop, home or job that goes on (area)",
                    "One task with everything in it", "In the task browser", "One task, its pages inside it in the same order, and its to-do list as steps.", False,
                    "Today its pages can be copied into one task, without the steps.", "copy", "other2"),
    "goals": Kind("Goals", "goals, resolutions, OKRs",
                  "Goals", "In Goals", "A goal for each, with what you wrote about it.", False, "Today they can only be copied as pages.", "copy", "goals"),
    "tracker": Kind("Habits and measures", "the same thing measured again and again: habits, workouts, sleep, weight, mood scores, a cleaning rota",
                    "An app that goes on counting", "In Apps", "Rouh builds one app from it, with what you have counted so far.", True, "", "app", "habits"),
    "meetings": Kind("Meeting notes", "meeting notes or agendas",
                     "Something Rouh can answer from", "In Rouh's memory", "One note for each page, so that you can ask who said what.", True, "", "memory", "meetings"),
    "people": Kind("People", "persons: contacts, friends, staff, candidates, students",
                   "Contacts", "In your contacts, so on your phone", "One for each page with a number, an address or a birthday. Your remarks stay here.", True, "", "people", "people"),
    "clients": Kind("Clients and companies", "customers, leads, companies, sponsors, deals",
                    "Contacts, and a page for each", "In your contacts and in the task browser", "The people as contacts. What you know of each company as a page beside them.", False,
                    "Today it is one or the other: contacts, or pages.", "copy", "people"),
    "library": Kind("Books, films and links", "things to read, watch, listen to or play; saved links; quotes",
                    "An app with your lists", "In Apps", "Rouh builds one app to pick from and to tick off. Films would go into your Watch list: that part has to be built.", True, "", "app", "watch"),
    "recipes": Kind("Recipes", "recipes and meals",
                    "An app to cook from", "In Apps", "Rouh builds one app from them, with the pictures.", True, "", "app", "cooking"),
    "trips": Kind("Trips", "travel plans, trips, packing",
                  "Trips", "In Travel", "Each trip with its days, its packing list and its notes.", False, "Today it can be an app of its own, or pages.", "app", "travel"),
    "places": Kind("Places", "restaurants, sights, hotels not of one trip",
                   PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "travel"),
    "money": Kind("Money", "budget, expenses, invoices, subscriptions, tax",
                  PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "other3"),
    "things": Kind("Things you own or want", "things owned, wanted or kept (inventory, wish list, plants, gifts)",
                   PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "other4"),
    "reference": Kind("To look up", "to look up again: how-to, house, documents, sizes, checklists, rules, settings",
                      PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "lookup"),
    "wiki": Kind("Team handbook", "a team's shared knowledge: handbook, policies, processes, technical docs",
                 PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "lookup"),
    "study": Kind("Courses", "courses, lectures, assignments, exams",
                  PAGES, BROWSER, AS_THEY_ARE + " Exam dates in the calendar would have to be built.", True, "", "copy", "research"),
    "writing": Kind("Writing", "drafts, scripts, content calendar; a book or made-up world with all its chapters, characters, places and notes",
                    PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "other1"),
    "notes": Kind("Notes on subjects", "knowledge notes, research, articles kept or summarised",
                  PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "research"),
    "events": Kind("Dates", "dates: calendar, birthdays, bookings, appointments",
                   "Dates in your calendar", "In your calendar", "One for each that is still to come, after you have looked at them.", False, "Today they can only be copied as pages.", "copy", "other3"),
    "ideas": Kind("Ideas", "a list of ideas",
                  PAGES, BROWSER, AS_THEY_ARE, True, "", "copy", "other1"),
    "records": Kind("A table of its own", "any other table of like things with a state: bugs, job applications, orders, requests, experiments",
                    "A page with its table", BROWSER, "The table as it is, and a page for each row that has words.", True, "", "copy", "other2"),
    "pile": Kind("Loose notes", "a heap of unrelated quick notes that do not belong together",
                 "Nothing for now", "On this page", "They stay here, where you can read them.", True, "", "keep", "few"),
    "template": Kind("A template, hardly used", "a template or Notion starter page hardly or never filled in",
                     "Left out", "On this page, out of the way", "Nothing is deleted.", True, "", "out", "other4"),
    "empty": Kind("Nothing in it", "nothing in it",
                  "Left out", "On this page, out of the way", "Nothing is deleted.", True, "", "out", "few"),
    "unknown": Kind("I cannot tell", "cannot be told",
                    "Nothing for now", "On this page", "It stays as it was, until you say what it is.", True, "", "keep", "few"),
}
#: What its owner would mind standing open.
PRIVATE = frozenset({"journal", "personal", "health", "secrets"})
#: How they are offered, and put in order.
GROUPS = (
    ("Yours alone", ("journal", "personal", "health", "secrets")),
    ("To do", ("tasks", "project", "projects", "goals", "tracker")),
    ("People", ("people", "clients", "meetings")),
    ("To enjoy, to go", ("library", "recipes", "trips", "places")),
    ("To keep and look up", ("reference", "notes", "writing", "ideas", "study", "wiki", "money", "things", "events", "records")),
    ("None of these", ("pile", "template", "empty")),
)
#: What each is most easily taken for, which is what is offered first when it was wrong.
NEAR = {
    "journal": ("personal", "notes", "tracker"), "personal": ("journal", "people", "health"), "health": ("personal", "tracker", "reference"), "secrets": ("reference", "personal", "pile"),
    "tasks": ("project", "projects", "records"), "projects": ("project", "tasks", "clients"), "project": ("projects", "writing", "notes"), "goals": ("tasks", "ideas", "journal"),
    "tracker": ("journal", "records", "health"), "meetings": ("notes", "project", "people"), "people": ("clients", "personal", "reference"), "clients": ("people", "projects", "records"),
    "library": ("notes", "records", "study"), "recipes": ("library", "reference", "notes"), "trips": ("project", "places", "events"), "places": ("trips", "library", "reference"),
    "money": ("records", "project", "reference"), "things": ("reference", "library", "records"), "reference": ("notes", "wiki", "things"), "wiki": ("reference", "notes", "study"),
    "study": ("notes", "project", "library"), "writing": ("project", "ideas", "notes"), "notes": ("reference", "ideas", "library"), "events": ("trips", "tasks", "records"),
    "ideas": ("notes", "writing", "tasks"), "records": ("tasks", "clients", "projects"), "pile": ("notes", "reference", "tasks"), "template": ("empty", "tasks", "notes"),
    "empty": ("template", "pile", "notes"), "unknown": ("notes", "reference", "project"),
}


def told() -> dict:
    """What the page needs of them."""
    return {"kinds": {k: {"name": v.name, "what": v.what, "where": v.where, "how": v.how, "today": v.today, "now": v.now, "art": v.art, "shut": k in PRIVATE, "near": list(NEAR[k])}
                      for k, v in KINDS.items()}, "groups": [[n, list(ks)] for n, ks in GROUPS]}


__all__ = ["GROUPS", "KINDS", "NEAR", "PRIVATE", "Kind", "told"]
