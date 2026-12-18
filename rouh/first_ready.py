"""Eight genes for a ready start in the first hours (night 77 of the ledger, 18 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from where testers stopped, as the code stands today, and none
adds a button to a screen's head (‹owner›'s "that ai slop line", 14 December 2026), explains a part of
Rouh in general terms (15 December 2026) or takes over a gesture the device already uses (16 December
2026).

- **A chat no model could name is named from your first words** (`words_name`, invisible). While chat
  is not set up, or when the call that names a chat fails, a new chat is named from the first few
  words the person wrote, so the list is not a column of "New chat" (problem 21045, seen 14 times).
  The model's name, when one comes later, is never overwritten by it: a chat with a name is not
  named again, so this only fills a chat that would otherwise have none.
- **A date pasted into a date box is taken** (`date_pasted`, invisible). A date pasted or dropped as
  text into any date box (18/12/2026, 18.12.2026, 2026-12-18, 18 Dec 2026) is put in it, where the
  browser's own box takes nothing (problem 18558).
- **The Models page starts with the key, while chat is not set up** (`key_first`, shows up by itself).
  Set up chat lands on Models, where the modes came first: while chat cannot answer, the Providers
  card comes first, with one line saying one key is enough (problems 11628 and 11630).
- **The cost beside the circle says what was just spent** (`cost_rise`, shows up by itself). When the
  day's cost goes up, the pill says "+$0.04 just now" for a few seconds, then the day's total again
  (problems 51 and 16003: the tester subtracted to know what one answer cost).
- **Fold "Chat is not set up yet" to one line** (`setup_fold`, you ask for it). Pressing the card's
  heading folds it to its heading and Set up chat; pressing again opens it (problems 14237, 21088).
- **Ask whoever set up Rouh to set up chat** (`ask_setter`, you ask for it). The card's line "If
  someone else set up Rouh for you, ask them" gets the words to send them, with the exact page,
  copied in one press.
- **Find a screen knows everyday words** (`find_everyday`, changes how you work). The menu's Find a
  screen also finds a screen by the words its gene says people use for it (reminders for Schedule,
  alarm for Schedule, notices for Notifications), and says which word matched (problems 19491, 20594, 13339).
- **Up and down arrows move through the chats** (`chat_arrows`, changes how you work). On a row of
  the Chats list, the arrows move to the next and the previous chat, Home and End to the ends.

No model is asked and nothing new is kept in the database. The page is told which are on, and the
words Find a screen may use, in `#rouhFirstReady` (`for_page`), and reports each use through
``POST /api/first-ready`` (`rouh/web/first_ready.py`).
"""
from __future__ import annotations

import re

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "words_name": ("A chat no model could name is named from your first words", ("named",)),
    "date_pasted": ("A date pasted into a date box is taken", ("pasted",)),
    "key_first": ("The Models page starts with the key, while chat is not set up", ("shown",)),
    "cost_rise": ("The cost beside the circle says what was just spent", ("shown",)),
    "setup_fold": ("Fold Chat is not set up yet to one line", ("folded",)),
    "ask_setter": ("Ask whoever set up Rouh to set up chat", ("copied",)),
    "find_everyday": ("Find a screen knows everyday words", ("opened",)),
    "chat_arrows": ("Up and down arrows move through the chats", ("moved",)),
}

#: Everyday words for screens that their genes do not list, which testers typed and found nothing
#: with: by the gene's id, the words (problems 19491, 13339, 18415).
EVERYDAY: dict[str, tuple[str, ...]] = {
    "notifications": ("notices", "what happened", "messages from rouh"),
    "clockwork": ("alarm", "timer", "later", "every day", "every week"),
    "payments": ("cost", "costs", "spend", "bill", "price", "daily limit"),
    "models": ("key", "api key", "keys", "ai", "set up chat", "chatgpt", "openai", "gemini", "anthropic"),
    "mobile": ("phone", "iphone", "android", "pair", "app"),
    "account": ("password", "email", "profile"),
}

#: The most words a chat is named with, and the longest the name may be.
NAME_WORDS = 7
NAME_CHARS = 48


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_here(name: str, org_id: str | None = None) -> bool:
    """For the server's own work, with no person to hand: the switch of this installation's
    organisation (or the one given)."""
    from . import switches

    return name in GENES and switches.on(name, org_id)


def on_for(who) -> list[str]:
    """The switches of the eight that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s'-]", " ", str(text or "").lower()).split())


def words_title(words: str) -> str:
    """A chat's name from the person's first message: its first line, its first few words, with no
    link, no code and no trailing punctuation, or "" when there are no words to name it with."""
    text = str(words or "")
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"`{1,3}[^`]*`{1,3}", " ", text)
    line = ""
    for candidate in text.replace("\r", "").split("\n"):
        candidate = " ".join(candidate.split()).strip(" -*#>")
        if re.search(r"\w", candidate):
            line = candidate
            break
    if not line:
        return ""
    picked = line.split(" ")[:NAME_WORDS]
    title = " ".join(picked)
    if len(title) > NAME_CHARS:
        title = title[:NAME_CHARS].rsplit(" ", 1)[0] or title[:NAME_CHARS]
    more = len(picked) < len(line.split(" ")) or len(title) < len(" ".join(picked))
    title = title.rstrip(" ,;:.!?-")
    if not re.search(r"\w", title):
        return ""
    title = title[0].upper() + title[1:]
    return title + ("…" if more else "")


def everyday(who=None) -> dict[str, dict]:
    """The screens Find a screen may find by their everyday words, by route: the screen's plain name
    and the words its gene says people use for it (its manifest's aliases, the same the Guide's search
    knows) with the everyday words above. Many of them are not rows of the menu themselves (Models is
    inside Behaviour, Notifications behind the bell), so the page offers them as rows of their own.
    Only screens that are there for this person: one switched off is never offered."""
    from . import genes, switches

    org = _org(who)
    out: dict[str, dict] = {}
    for m in genes.GENES:
        route = str(m.get("route") or "")
        if not route.startswith("/") or m["id"] == "handholding" or not m.get("name"):
            continue
        if not genes.shown(m, lambda sw: switches.on(sw, org)):
            continue
        words = {_plain(w) for w in (m.get("aliases") or [])} | {_plain(w) for w in EVERYDAY.get(m["id"], ())}
        words.discard("")
        if not words:
            continue
        row = out.setdefault(route, {"name": genes.plain_name(m), "words": set()})
        row["words"].update(words)
    return {route: {"name": row["name"], "words": sorted(row["words"])} for route, row in out.items()}


def for_page(who) -> dict:
    """What `#rouhFirstReady` tells the page: which are on, and Find a screen's everyday words."""
    names = on_for(who)
    return {"on": names, "words": everyday(who) if "find_everyday" in names else {}}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the eight used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    # words_name is reported by the server, where it names the chat (`named`).
    if switch == "date_pasted":
        evolution.used("date_pasted", "pasted", who=who, detail=detail)
    elif switch == "key_first":
        evolution.used("key_first", "shown", who=who, detail=detail)
    elif switch == "cost_rise":
        evolution.used("cost_rise", "shown", who=who, detail=detail)
    elif switch == "setup_fold":
        evolution.used("setup_fold", "folded", who=who, detail=detail)
    elif switch == "ask_setter":
        evolution.used("ask_setter", "copied", who=who, detail=detail)
    elif switch == "find_everyday":
        evolution.used("find_everyday", "opened", who=who, detail=detail)
    elif switch == "chat_arrows":
        evolution.used("chat_arrows", "moved", who=who, detail=detail)
    else:
        return False
    return True


def named(chat_id: str, title: str) -> None:
    """A chat was named from the person's own words (words_name), reported where it happened."""
    from . import evolution

    evolution.used("words_name", "named", detail=f"{chat_id}: {title}"[:120])


__all__ = ["EVERYDAY", "GENES", "everyday", "for_page", "named", "on", "on_for", "on_here", "used",
           "words_title"]
