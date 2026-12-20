"""Twenty genes for knowing where you are in the first hours (night 79 of the ledger, 20 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from a place where testers stopped, as the code stands today
(the problem numbers are in `GENES` and beside the code), and none adds a button to a screen's head
(‹owner›'s "that ai slop line", 14 December 2026), explains a part of Rouh in general terms (15 December
2026), takes over a gesture the device already uses (16 December 2026), or pushes a screen's words down
with a notice (19 December 2026).

No model is asked and nothing new is kept in the database. The page is told which are on in
`#rouhFirstKnown` (`for_page`), and reports each use through ``POST /api/first-known``
(`rouh/web/first_known.py`). The few that the server draws (`chat_setup_words` and the off-site copy's
password line) ask `on` themselves.
"""
from __future__ import annotations

#: Each gene's switch: its title, its kind, the problems it came from, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "name_beside": ("OpenAI named with ChatGPT where a key is asked", ("saved",)),
    "home_calm": ("The home-screen offer waits while you write", ("sent",)),
    "video_plays": ("A video sent in a chat plays where it is", ("played",)),
    "password_named": ("The copies' password said plainly", ("opened",)),
    "copy_works": ("Copy all works on a phone", ("copied",)),
    # Shows up by itself.
    "refusal_kept": ("A refused key is still said when you come back", ("saved",)),
    "still_working": ("A long answer says it is still being written", ("waited",)),
    "chat_busy_for": ("A working chat says for how long", ("opened",)),
    "idea_needs_chat": ("An idea says first when chat is not set up", ("setup",)),
    "day_said": ("A day the box did not take is said", ("fixed",)),
    # You ask for it.
    "side_close": ("Close a side chat from its parent", ("closed",)),
    "table_open": ("Open a table from a chat at full size", ("opened",)),
    "table_csv": ("A table from a chat as a spreadsheet", ("saved",)),
    "key_check_says": ("Check again says what it found", ("checked",)),
    "keys_all": ("The list of keys names every key", ("opened",)),
    # Changes how you work.
    "guide_enter_screen": ("Enter in the Guide opens the screen it names", ("entered",)),
    "escape_notice": ("Escape puts the newest notice away", ("closed",)),
    "back_words": ("Back and Forward say where they go", ("went",)),
    "chats_top": ("Chats pressed again goes to the top of the list", ("topped",)),
    "new_chat_key": ("A key for a new chat from anywhere", ("started",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_org(org_id: str | None, name: str) -> bool:
    """For what the server draws with only an organisation at hand (the chat setup card's words)."""
    from . import switches

    return name in GENES and switches.on(name, org_id or None)


def on_for(who) -> list[str]:
    """The switches of tonight's genes that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


#: The chat app each company is known for, said beside its name where a key is asked (name_beside,
#: problem 25896: a newcomer knows ChatGPT and has never heard of OpenAI).
KNOWN_FOR = {"openai": "ChatGPT", "anthropic": "Claude", "google": "Gemini", "xai": "Grok"}


def chat_setup_words(said: str, org_id: str | None) -> str:
    """The chat setup card's first line, with the companies named by their chat apps (name_beside)."""
    if not on_org(org_id, "name_beside"):
        return said
    return said.replace(
        "Rouh needs an AI service to answer you in the chat,",
        "Rouh needs an AI service, such as OpenAI (ChatGPT), Anthropic (Claude) or Google (Gemini), "
        "to answer you in the chat,")


def password_line(made: str) -> dict:
    """What the off-site copy's tile says of its password (password_named, problem 13800): which one,
    and why it matters, rather than "A password"."""
    return {"value": "The password you saved when you set this up",
            "sub": ("made " + made + "; " if made else "")
            + "you need it to bring the copies back, and Rouh never shows it again"}


def for_page(who) -> dict:
    """What `#rouhFirstKnown` tells the page: which are on, and the chat apps' names."""
    return {"on": on_for(who), "known_for": KNOWN_FOR}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "name_beside":
        evolution.used("name_beside", "saved", who=who, detail=detail)
    elif switch == "home_calm":
        evolution.used("home_calm", "sent", who=who, detail=detail)
    elif switch == "video_plays":
        evolution.used("video_plays", "played", who=who, detail=detail)
    elif switch == "password_named":
        evolution.used("password_named", "opened", who=who, detail=detail)
    elif switch == "copy_works":
        evolution.used("copy_works", "copied", who=who, detail=detail)
    elif switch == "refusal_kept":
        evolution.used("refusal_kept", "saved", who=who, detail=detail)
    elif switch == "still_working":
        evolution.used("still_working", "waited", who=who, detail=detail)
    elif switch == "chat_busy_for":
        evolution.used("chat_busy_for", "opened", who=who, detail=detail)
    elif switch == "idea_needs_chat":
        evolution.used("idea_needs_chat", "setup", who=who, detail=detail)
    elif switch == "day_said":
        evolution.used("day_said", "fixed", who=who, detail=detail)
    elif switch == "side_close":
        evolution.used("side_close", "closed", who=who, detail=detail)
    elif switch == "table_open":
        evolution.used("table_open", "opened", who=who, detail=detail)
    elif switch == "table_csv":
        evolution.used("table_csv", "saved", who=who, detail=detail)
    elif switch == "key_check_says":
        evolution.used("key_check_says", "checked", who=who, detail=detail)
    elif switch == "keys_all":
        evolution.used("keys_all", "opened", who=who, detail=detail)
    elif switch == "guide_enter_screen":
        evolution.used("guide_enter_screen", "entered", who=who, detail=detail)
    elif switch == "escape_notice":
        evolution.used("escape_notice", "closed", who=who, detail=detail)
    elif switch == "back_words":
        evolution.used("back_words", "went", who=who, detail=detail)
    elif switch == "chats_top":
        evolution.used("chats_top", "topped", who=who, detail=detail)
    elif switch == "new_chat_key":
        evolution.used("new_chat_key", "started", who=who, detail=detail)
    else:
        return False
    return True


__all__ = ["GENES", "KNOWN_FOR", "chat_setup_words", "for_page", "on", "on_for", "on_org", "password_line", "used"]
