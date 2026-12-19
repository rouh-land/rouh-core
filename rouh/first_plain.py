"""Eight genes for plain going in the first hours (night 78 of the ledger, 19 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from where testers stopped, as the code stands today, and none
adds a button to a screen's head (‹owner›'s "that ai slop line", 14 December 2026), explains a part of
Rouh in general terms (15 December 2026) or takes over a gesture the device already uses (16 December
2026).

- **Search finds a screen by its everyday words** (`search_everyday`, invisible). The full Search
  also finds a screen by the words people use for it (alarm or timer for Schedule, key for Models,
  phone for Mobile), when nothing is named by its own words, and its hint says it finds screens too
  (problems 20003, 24411).
- **The Guide's search finds a screen by its everyday words** (`guide_everyday`, invisible). The same
  words put the screen first in the Guide's search, where "alarm" found nothing (problem 20003).
- **A page slow to load says how long, with Try again** (`page_wait`, shows up by itself). The bare
  "Loading…" where a page will be counts the seconds after a few, and after twelve says it is taking
  longer than usual, with Try again (problem 21545, seen 12 times; 21339, 25582).
- **A refused key says what you pasted** (`key_seen`, shows up by itself). Under a key the Models page
  refused, one line says how many characters were pasted and how it starts and ends, so a key cut
  short is seen at a glance; a key its company does not know adds that a key made a minute ago can
  take a minute (problems 24430, 24462, 24471). Worked out in the page: the key never leaves the box.
- **What is a key? answered on the setup card** (`key_what`, you ask for it). "A key is paid per use"
  gets a press that says, in one line, what a key is and where it comes from (problem 24391).
- **Show the key you pasted** (`key_show`, you ask for it). A key box on the Models page has Show,
  which shows what was pasted, and Hide (problem 24430).
- **Typing on the Chats list searches** (`chats_type`, changes how you work). On a chat of the list, a
  letter typed opens Search with it, so a chat is found by typing its name.
- **Alt and the arrows jump between your own messages** (`my_jumps`, changes how you work). Alt+Up and
  Alt+Down, outside a box being typed in, move the chat to your previous or next message.

No model is asked and nothing new is kept in the database. The page is told which are on in
`#rouhFirstPlain` (`for_page`), and reports each use through ``POST /api/first-plain``
(`rouh/web/first_plain.py`).
"""
from __future__ import annotations

import re

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "search_everyday": ("Search finds a screen by its everyday words", ("opened",)),
    "guide_everyday": ("The Guide's search finds a screen by its everyday words", ("opened",)),
    "page_wait": ("A page slow to load says how long, with Try again", ("retried",)),
    "key_seen": ("A refused key says what you pasted", ("shown",)),
    "key_what": ("What is a key? answered on the setup card", ("opened",)),
    "key_show": ("Show the key you pasted", ("shown",)),
    "chats_type": ("Typing on the Chats list searches", ("typed",)),
    "my_jumps": ("Alt and the arrows jump between your own messages", ("jumped",)),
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


def everyday_words(gene_id: str) -> tuple[str, ...]:
    """The everyday words people use for a screen, by its gene's id (`first_ready.EVERYDAY`, the
    same words the menu's Find a screen knows), or none."""
    from . import first_ready

    return tuple(_plain(w) for w in first_ready.EVERYDAY.get(gene_id, ()) if _plain(w))


def everyday_find(words, switch_on) -> list[dict]:
    """The screens whose everyday words begin with what was typed, best first (search_everyday): the
    words typed, together, begin one of a screen's everyday words ("alar" finds Schedule by "alarm"),
    or every word typed begins a word of one ("api" finds Models by "api key"). Three letters at the
    least, and only screens that are there for this person."""
    from . import genes

    asked = [w for w in (_plain(x) for x in words) if w]
    typed = " ".join(asked)
    if len(typed.replace(" ", "")) < 3:
        return []
    found = []
    for m in genes.GENES:
        said = everyday_words(m["id"])
        if not said or not genes.shown(m, switch_on):
            continue
        best = None
        for rank, word in enumerate(said):
            if word.startswith(typed) or all(any(p.startswith(a) for p in word.split()) for a in asked):
                best = (0 if word == typed else 1, rank)
                break
        if best is not None:
            found.append((best, m["name"], m))
    found.sort(key=lambda row: row[:2])
    return [row[-1] for row in found[:4]]


def everyday_word(gene_id: str, typed: str) -> str:
    """The everyday word of a screen that what was typed found, or ""."""
    want = _plain(typed)
    if not want:
        return ""
    asked = want.split()
    for word in everyday_words(gene_id):
        if word.startswith(want) or all(any(p.startswith(a) for p in word.split()) for a in asked):
            return word
    return ""


def for_page(who) -> dict:
    """What `#rouhFirstPlain` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "search_everyday":
        evolution.used("search_everyday", "opened", who=who, detail=detail)
    elif switch == "guide_everyday":
        evolution.used("guide_everyday", "opened", who=who, detail=detail)
    elif switch == "page_wait":
        evolution.used("page_wait", "retried", who=who, detail=detail)
    elif switch == "key_seen":
        evolution.used("key_seen", "shown", who=who, detail=detail)
    elif switch == "key_what":
        evolution.used("key_what", "opened", who=who, detail=detail)
    elif switch == "key_show":
        evolution.used("key_show", "shown", who=who, detail=detail)
    elif switch == "chats_type":
        evolution.used("chats_type", "typed", who=who, detail=detail)
    elif switch == "my_jumps":
        evolution.used("my_jumps", "jumped", who=who, detail=detail)
    else:
        return False
    return True


__all__ = ["GENES", "everyday_find", "everyday_word", "everyday_words", "for_page", "on", "on_for", "used"]
