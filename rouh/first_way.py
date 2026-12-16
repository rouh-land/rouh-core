"""Four genes for somebody new to Rouh (night 59 of the ledger, 30 November 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for a first-time user, technical or not. Each has its own switch:

- **Other ways in, in plain words** (`ways_plain`, invisible). The sign-in's help page showed a
  shell command and "an administrator can make a one-time sign-in link", which somebody who is
  not technical cannot act on. Now it says what to do in plain words, for the owner and for
  somebody invited apart, and the command is in a brown toggle for whoever looks after the machine.
- **Rouh's own words explained in an answer** (`rouh_words`, shows up by itself). A newcomer meets
  Synapse, Metabolism, Anatomy, Clockwork, Evolution or the canvas in an answer and does not know
  what they are. Now the first time each of Rouh's own words is in an answer it is marked, and a
  press says in one plain line what it is, with Open it where it is a page (`WORDS`).
- **One step at a time** (`steps_one`, you ask for it). Under an answer with three or more numbered
  steps, One at a time shows step 1 of N alone in large type, with Back and Next, and keeps the
  step reached on this device.
- **Reply to this answer** (`answer_reply`, changes how you work). Reply under an answer puts a
  short quote of it above the chat's box, with Take it off; the message is sent with the quote at
  its head, so Rouh knows which answer it follows.

The main page is told which are on, and the words, in `#rouhFirstWay` (`for_page`); the help page
by `{% first_way_on %}` (`for_signin`), because nobody is signed in there yet, and its use is kept
in the browser's session and sent by the main page once the person is in. Uses reach
``POST /api/first-way`` (`rouh/web/first_way.py`). No model is asked.
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.first_way")

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "ways_plain": ("Other ways in, in plain words", ("signed_in",)),
    "rouh_words": ("Rouh's own words explained in an answer", ("opened",)),
    "steps_one": ("One step at a time", ("opened",)),
    "answer_reply": ("Reply to this answer", ("sent",)),
}

#: The one that works on the pages in front of the sign-in.
SIGNIN = ("ways_plain",)

#: Rouh's own words, each with one plain line and the page it is, if it is one. Only whole words
#: are marked, the first of each in an answer.
WORDS: list[dict] = [
    {"word": "Synapse", "say": "Rouh's memory: everything it knows about you and your work, searchable.", "href": ""},
    {"word": "Metabolism", "say": "The work Rouh is doing in the background now, and what it did.", "href": "/metabolism"},
    {"word": "Anatomy", "say": "Rouh's settings: your account, your connections, how it behaves and what it costs.", "href": "/anatomy"},
    {"word": "Clockwork", "say": "Your reminders, and the work Rouh does at a set time.", "href": "/clockwork"},
    {"word": "Evolution", "say": "How Rouh grows: the new abilities it tries out, which you can keep or turn off.", "href": ""},
    {"word": "Mutations", "say": "The list of Rouh's new abilities on trial, each with its own on and off switch.", "href": ""},
    {"word": "Incubator", "say": "The list of ideas for what Rouh could learn to do next.", "href": ""},
    {"word": "Decisions", "say": "Everything waiting on your answer, in one place.", "href": "/decisions"},
    {"word": "Quests", "say": "Long-term projects that Rouh carries on by itself, a little at a time.", "href": "/quests"},
    {"word": "Heartbeat", "say": "Rouh's own turn that nobody asked for: it looks at what needs doing and does it.", "href": ""},
    {"word": "canvas", "say": "The wide part of the screen beside the chat, where pages and cards open.", "href": ""},
    {"word": "gene", "say": "One of Rouh's abilities, which can be switched on and off on its own.", "href": ""},
    {"word": "genes", "say": "Rouh's abilities, each of which can be switched on and off on its own.", "href": ""},
    {"word": "orb", "say": "The round button in the corner: the live picture of what Rouh is doing, and the button that opens the menu.", "href": ""},
]


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstWay` tells the page: which are on, and Rouh's own words while rouh_words is."""
    on = on_for(who)
    return {"on": on, "words": WORDS if "rouh_words" in on else []}


def on_signin(name: str) -> bool:
    """The sign-in gene, by the install's own switches (nobody is in yet)."""
    from . import switches

    if name not in SIGNIN:
        return False
    try:
        return bool(switches.on(name))
    except Exception:  # noqa: BLE001 - a sign-in page is never held back for this
        log.warning("first_way: the switch %s could not be read for a sign-in page", name, exc_info=True)
        return False


def for_signin() -> list[str]:
    """Which of the sign-in genes are on."""
    return [name for name in SIGNIN if on_signin(name)]


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "ways_plain":
        evolution.used("ways_plain", "signed_in", who=who, detail=detail)
    elif switch == "rouh_words":
        evolution.used("rouh_words", "opened", who=who, detail=detail)
    elif switch == "steps_one":
        evolution.used("steps_one", "opened", who=who, detail=detail)
    else:
        evolution.used("answer_reply", "sent", who=who, detail=detail)
    return True


__all__ = ["GENES", "SIGNIN", "WORDS", "for_page", "for_signin", "on_for", "on_signin", "used"]
