"""Where each thing out of Notion belongs (`rouh/notion_import.py`): a first guess, for the person to correct.

Made from titles and folder names alone, by the lists below, on this machine. No model is asked, so nothing of it costs
anything or goes anywhere. ‹owner›, 1 January 2027, agreed to look over four groups: what becomes an app (a moment in
life keeps sending the person back to it), what joins something Rouh has, what stays a page, and the archive.

**What is locked from the start** is what reads like therapy, health, the intimate or a password. It errs towards
locking: one press takes a page out of the lock, and nothing takes back that one was seen."""
from __future__ import annotations

import re

GROUPS = ("app", "joins", "page", "archive")


def _words(*starts: str, whole: tuple = ()) -> re.Pattern:
    """A word that starts with one of `starts`, or is one of `whole`, in any letters."""
    some = [re.escape(s) + r"\w*" for s in starts] + [re.escape(w) for w in whole]
    return re.compile(r"(?<!\w)(?:" + "|".join(some) + r")(?!\w)", re.I)


#: What is locked, and how the reason is said to its owner. Never the word "private": Notion's own export has a folder
#: called "Private & Shared" around everything.
APART = (
    ("therapy", _words("therap", "psychother", "psycholog", "psychiatr", "counsel", "терап", "психотер", "психолог", "психиат",
                       whole=("session notes", "session prep", "сесия", "сесии", "shrink", "emdr", "cbt", "ifs"))),
    ("feelings", _words("trauma", "depress", "anxiet", "grief", "addict", "травм", "депрес", "тревож", "зависимост",
                        whole=("mental health", "inner child", "childhood", "childhood memories", "attachment style", "shadow work",
                               "panic attacks", "детство", "вътрешно дете", "скръб", "burnout"))),
    ("a diary", _words("diar", "дневни", whole=("journal", "journals", "journaling", "journalling", "morning pages", "dream", "dreams",
                                            "сън", "сънища", "confessions", "letters to myself", "secret", "secrets", "лично"))),
    ("intimate life", _words("intima", "sexual", "divorc", "интим", "сексуал", "развод", "fantas",
                             whole=("sex", "секс", "relationship", "relationships", "dating", "love life", "marriage", "breakup", "ex",
                                    "връзка", "връзки", "връзката", "брак", "любов", "love letters"))),
    ("health", _words("medical", "medicat", "diagnos", "symptom", "медицин", "диагноз", "симптом", "лекарств", "изследвани",
                      whole=("health", "blood test", "blood tests", "doctor", "doctors", "здраве", "лекар", "лекари"))),
    ("passwords", _words("password", "passcode", "парол", whole=("pin codes", "pins", "seed phrase", "recovery codes", "logins", "credentials"))),
)

#: The rest, the first that fits: the group, the reason, the words.
GROUPED = (
    ("app", "travel", _words("travel", "packing", "luggage", "itinerar", "пътув", "багаж", "куфар", "екскурз",
                             whole=("trip", "trips", "vacation", "vacations", "holiday", "holidays", "почивка", "почивки"))),
    ("app", "training", _words("workout", "exercis", "трениров", "фитнес", whole=("training", "gym", "running", "yoga", "stretching"))),
    ("app", "habits", _words("habit", "routine", "навик", "навиц", "рутин", whole=("weekly review", "daily review", "monthly review"))),
    ("app", "cooking", _words("recipe", "рецепт", whole=("cooking", "meal plan", "meals", "готвене"))),
    ("app", "what to read or watch", _words(whole=("reading list", "books", "movies", "films", "watchlist", "watch list", "книги", "филми"))),
    ("joins", "goals", _words("goal", "resolution", "bucket list", "цел", whole=("okr", "okrs", "vision", "vision board", "life goals"))),
    ("joins", "people", _words("contact", "friend", "birthday", "gift", "контакт", "прияте", "рожден", "подар", "запознанств",
                               whole=("people", "family", "crm", "network", "хора", "семейство"))),
    ("joins", "tasks", _words("task", "todo", "project", "задач", "проект", whole=("to-do", "to do", "to-dos", "to do list", "inbox"))),
    ("joins", "meetings", _words("meeting", "срещ", whole=("1:1", "1-1", "one on one"))),
    ("page", "something to look up", _words("checklist", "template", "manual", "instruction", "warrant", "insuranc", "измерван", "инструкц",
                                            "застрахов", "списък",
                                            whole=("how to", "guide", "guides", "house", "home", "apartment", "car", "wifi", "documents", "sizes",
                                                   "measurements", "shopping list", "дом", "кола", "апартамент", "документи"))),
    ("archive", "research", _words("research", "article", "проучван", "стати", whole=("notes", "old", "archive", "course", "courses",
                                                                                  "бележки", "архив", "ideas", "идеи"))),
)


def apart(*names: str) -> str:
    """Why something with these names is locked, or ""."""
    said = " \n ".join(n for n in names if n)
    return next((why for why, pattern in APART if pattern.search(said)), "")


def group(*names: str) -> tuple[str, str]:
    """The group these names say, and why; two empty ones when they say none."""
    said = " \n ".join(n for n in names if n)
    return next(((g, why) for g, why, pattern in GROUPED if pattern.search(said)), ("", ""))
