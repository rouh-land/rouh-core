"""Eight genes for a sure footing in the first hours (night 76 of the ledger, 17 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from where testers stopped, as the code stands today, and none
adds a button to a screen's head (‹owner›'s "that ai slop line", 14 December 2026) or explains a part
of Rouh in general terms (15 December 2026): each says something about the exact thing in front of
the person, through what is already there.

- **Everything above is from earlier says when** (`earlier_when`, invisible). The line under a chat's
  old messages says the day and time of the last of them ("from yesterday at 22:14"), in a calm grey
  rather than a warning orange (problem 11406, seen 26 times). Off, line and all, until a person turns it
  on, since Petar asked for the line to go on 22 December 2026 (`switches.OFF_UNTIL_CHOSEN`).
- **Ask Rouh in the Guide says when chat is not set up** (`guide_ask_unset`, invisible). Under a Guide
  search that found no tip, Ask Rouh no longer leads to a chat that cannot answer: it says chat is not
  set up yet and leads to setting it up (problems 20185 and 20186).
- **A message chat could not answer says so under it** (`unanswered_line`, shows up by itself). Sent
  while chat is not set up, a message is no longer left hanging: one quiet line under it says Rouh
  could not answer it and why, with Set up chat (problem 18754).
- **A message waiting to be sent says why** (`sending_said`, shows up by itself). A message held at
  "Sending…" because Rouh is not connected yet says so after a few seconds, and that it goes by itself
  the moment Rouh is (problem 12409, seen 6 times).
- **The Guide's search puts the screen for your word first** (`guide_screen_first`, you ask for it).
  A search whose words name one of Rouh's own screens ("reminders", "music", "morning brief") shows
  that screen first, with where it is, one press away (problems 20037, 20594, 20656).
- **Asking what the menu button is says what its red dot is for** (`dot_hold`, you ask for it). Its
  own (?) icon, or ? then a click at a desk, while it carries a red dot, names the places inside that
  want you, such as Decisions, under Now, before what the button is in general.
- **Find a screen that finds nothing searches the Guide** (`find_to_guide`, changes how you work).
  Under the menu's Find a screen with no screen for the words, one line offers the Guide's tips for
  them, carrying the words over (problem 16232).
- **Contents on a Guide tip lists the Guide's topics too** (`contents_topics`, changes how you work).
  On a tip, Contents lists the tip's parts and then the Guide's topics, each one press away
  (problem 20109).

Nothing is kept in the database and no model is asked. The page is told which are on, and the
screens the Guide's search may name, in `#rouhFirstSure` (`for_page`), and reports each use through
``POST /api/first-sure`` (`rouh/web/first_sure.py`).
"""
from __future__ import annotations

import re

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "earlier_when": ("Everything above is from earlier says when", ("seen",)),
    "guide_ask_unset": ("Ask Rouh in the Guide says when chat is not set up", ("set_up",)),
    "unanswered_line": ("A message chat could not answer says so under it", ("set_up",)),
    "sending_said": ("A message waiting to be sent says why", ("waited",)),
    "guide_screen_first": ("The Guide's search puts the screen for your word first", ("opened",)),
    "dot_hold": ("Asking what the menu button is says what its red dot is for", ("asked",)),
    "find_to_guide": ("Find a screen that finds nothing searches the Guide", ("searched",)),
    "contents_topics": ("Contents on a Guide tip lists the Guide's topics too", ("jumped",)),
}

def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_for(who) -> list[str]:
    """The switches of the eight that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s'-]", " ", str(text or "").lower()).split())


def screens(who=None) -> list[dict]:
    """The screens the Guide's search may put first: each gene with a page of its own that is there
    for this person, by its name, its route, the group it is under and the words a person types for
    it (its manifest's name and aliases, the same words Find a screen knows). Read from the gene
    manifests, so a screen taken out or switched off is never offered."""
    from . import first_plain, genes, switches

    org = _org(who)
    plain_on = switches.on("guide_everyday", org)
    groups = dict(genes.GROUPS)
    out = []
    for m in genes.GENES:
        route = str(m.get("route") or "")
        own = str(m.get("name") or "").strip()
        # Called by its plain name in the navigation (Schedule, not Clockwork), and found by both.
        name = genes.plain_name(m) if own else ""
        if not route.startswith("/") or not name or m["id"] == "handholding":
            continue
        if not genes.shown(m, lambda sw: switches.on(sw, org)):
            continue
        words = {_plain(name), _plain(own)} | {_plain(w) for w in (m.get("aliases") or [])}
        words.discard("")
        # And the everyday words people use for it, alarm for Schedule, while that gene is on
        # (`rouh/first_plain.py`, guide_everyday): kept apart, so the page knows a word found it.
        everyday = sorted(set(first_plain.everyday_words(m["id"])) - words) if plain_on else []
        out.append({"id": m["id"], "name": name, "route": route, **({"everyday": everyday} if everyday else {}),
                    "where": groups.get(genes.MOVED_GROUPS.get(str(m.get("group")), str(m.get("group"))), ""),
                    "words": sorted(words)})
    return out


def for_page(who) -> dict:
    """What `#rouhFirstSure` tells the page: which are on, and the screens the search may name."""
    names = on_for(who)
    return {"on": names, "screens": screens(who) if "guide_screen_first" in names else []}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "earlier_when":
        evolution.used("earlier_when", "seen", who=who, detail=detail)
    elif switch == "guide_ask_unset":
        evolution.used("guide_ask_unset", "set_up", who=who, detail=detail)
    elif switch == "unanswered_line":
        evolution.used("unanswered_line", "set_up", who=who, detail=detail)
    elif switch == "sending_said":
        evolution.used("sending_said", "waited", who=who, detail=detail)
    elif switch == "guide_screen_first":
        evolution.used("guide_screen_first", "opened", who=who, detail=detail)
    elif switch == "dot_hold":
        evolution.used("dot_hold", "asked", who=who, detail=detail)
    elif switch == "find_to_guide":
        evolution.used("find_to_guide", "searched", who=who, detail=detail)
    else:
        evolution.used("contents_topics", "jumped", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on", "on_for", "screens", "used"]
