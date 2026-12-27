"""Twenty genes for a newcomer's first hour, that their first set-up and first answers can be relied on
(night 86 of the ledger, 27 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has
better experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc."
A connection says what Rouh can see through it, its steps open their pages and can be ticked off, and a key
lands in its own box. An answer that promised work, spoke from memory, skipped a day or named the wrong
weekday says so. The message box puts right what was typed with the wrong keyboard or Caps Lock on, and works
out nights, ages and weeks.

The page is told which are on in `#rouhFirstFair` (`for_page`), with what each connection sees
(`SEES`), and reports each use through ``POST /api/first-fair`` (`rouh/web/first_fair.py`). The work is
the page's own (app/new_here.js, app/cardblocks.js). No model is asked, no key leaves the page but by its
own Save, and nothing is sent anywhere.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "link_whole": ("Links in an answer lead where they should", ("opened",)),
    "tags_drawn": ("Small raised letters and marks are drawn", ("read",)),
    "stars_right": ("A sum keeps its signs", ("read",)),
    "google_links": ("Each step of connecting Google opens its page", ("opened",)),
    "token_found": ("Paste the whole message, and only the key goes in", ("cleaned",)),
    # Shows up by itself.
    "later_truth": ("Later, said and not started", ("seen", "asked",)),
    "from_memory": ("An answer from memory says so", ("seen", "asked",)),
    "wrong_box": ("A key in the wrong box is noticed", ("seen", "moved",)),
    "days_check": ("A plan that skips a day says which", ("seen", "asked",)),
    "weekday_said": ("A date on the wrong day is caught", ("seen", "asked",)),
    # You ask for it.
    "conn_sees": ("What Rouh can see there", ("opened",)),
    "setup_ticks": ("Tick off the steps of a set-up", ("ticked",)),
    "conn_pick": ("Which connection first?", ("opened",)),
    "google_json": ("Use the file Google gives you", ("filled",)),
    "text_open": ("Open a drafted text in Messages", ("opened",)),
    # Changes how you work.
    "wrong_keys": ("Typed with the wrong keyboard on", ("written",)),
    "caps_typed": ("Typed with Caps Lock on", ("written",)),
    "nights_typed": ("Type the dates of a stay, and get the nights", ("written",)),
    "age_typed": ("Type born and a date, and get the age", ("written",)),
    "week_typed": ("Type week 7, and get its dates", ("written",)),
}

#: What each connection lets Rouh see and do, and how it ends, by its section on Connections. Each line is
#: what the code does (`google_oauth.SCOPES`, `apple_contacts`, `slack`, `teams.PERMISSIONS`,
#: `telegram_chat`, `telegram_account`, `discord_chat`, `hue`): change it when that changes.
SEES: dict[str, dict[str, str]] = {
    "email": {
        "sees": "All the mail, calendars, Drive files and Google Docs of the account you connect.",
        "does": "Reads, labels and archives mail, writes drafts and sends. Adds and changes events. "
                "Makes, changes and shares files.",
        "ends": "Press Disconnect on this page, or remove Rouh in your Google Account, under Security.",
        "asks": "yes"},
    "apple": {
        "sees": "Your iCloud contacts, and nothing else of yours at Apple. Rouh keeps a copy, renewed every "
                "15 minutes.",
        "does": "Finds people for you. Adds or changes a contact when you ask.",
        "ends": "Press Disconnect on this page, or delete the password you made for Rouh at "
                "account.apple.com. The people stay in your Rouh's memory."},
    "telegram": {
        "sees": "What you write to Rouh's bot. Not your other chats, even with your own account connected: "
                "that only opens a group for each chat you split off.",
        "does": "Answers you there, and sends you the messages you asked for.",
        "ends": "Press Remove on this page. In Telegram, /revoke at BotFather makes the token useless."},
    "discord": {
        "sees": "What you, and the contacts you link here, write to Rouh's bot in private. Not the servers "
                "it is in.",
        "does": "Answers there.",
        "ends": "Press Remove on this page."},
    "slack": {
        "sees": "The channels you add Rouh to, from 90 days back, and what people write to Rouh. Your own private "
                "messages only if you fill in Your user token, which may stay empty. Rouh keeps a copy.",
        "does": "Answers you and the people you allow. Writes as Rouh, never as you.",
        "ends": "Press Disconnect on this page. What Rouh copied until then stays in your Rouh. To close "
                "one channel, take Rouh out of it in Slack.",
        "asks": "yes"},
    "teams": {
        "sees": "Your teams, channels and chats, read when you ask. Rouh keeps no copy.",
        "does": "Writes in your name.",
        "ends": "Press Disconnect on this page.",
        "asks": "yes"},
    "hue": {
        "sees": "Your lights and rooms, and which are on.",
        "does": "Turns lights on and off, dims them and changes their colour when you ask.",
        "ends": "Press Disconnect on this page."},
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstFair` tells the page: which are on, what each connection sees, and whether Rouh asks
    before it sends."""
    names = [name for name in GENES if on(who, name)]
    if "conn_sees" not in names:
        return {"on": names}
    from . import unrestricted

    # Said as it is on Permissions now: Unrestricted sends at once, Restricted asks first.
    return {"on": names, "sees": SEES, "asks": not unrestricted.current(who).unrestricted}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "link_whole" and event == "opened":
        evolution.used("link_whole", "opened", who=who, detail=detail)
    elif switch == "tags_drawn" and event == "read":
        evolution.used("tags_drawn", "read", who=who, detail=detail)
    elif switch == "stars_right" and event == "read":
        evolution.used("stars_right", "read", who=who, detail=detail)
    elif switch == "google_links" and event == "opened":
        evolution.used("google_links", "opened", who=who, detail=detail)
    elif switch == "token_found" and event == "cleaned":
        evolution.used("token_found", "cleaned", who=who, detail=detail)
    elif switch == "later_truth" and event == "seen":
        evolution.used("later_truth", "seen", who=who, detail=detail)
    elif switch == "later_truth" and event == "asked":
        evolution.used("later_truth", "asked", who=who, detail=detail)
    elif switch == "from_memory" and event == "seen":
        evolution.used("from_memory", "seen", who=who, detail=detail)
    elif switch == "from_memory" and event == "asked":
        evolution.used("from_memory", "asked", who=who, detail=detail)
    elif switch == "wrong_box" and event == "seen":
        evolution.used("wrong_box", "seen", who=who, detail=detail)
    elif switch == "wrong_box" and event == "moved":
        evolution.used("wrong_box", "moved", who=who, detail=detail)
    elif switch == "days_check" and event == "seen":
        evolution.used("days_check", "seen", who=who, detail=detail)
    elif switch == "days_check" and event == "asked":
        evolution.used("days_check", "asked", who=who, detail=detail)
    elif switch == "weekday_said" and event == "seen":
        evolution.used("weekday_said", "seen", who=who, detail=detail)
    elif switch == "weekday_said" and event == "asked":
        evolution.used("weekday_said", "asked", who=who, detail=detail)
    elif switch == "conn_sees" and event == "opened":
        evolution.used("conn_sees", "opened", who=who, detail=detail)
    elif switch == "setup_ticks" and event == "ticked":
        evolution.used("setup_ticks", "ticked", who=who, detail=detail)
    elif switch == "conn_pick" and event == "opened":
        evolution.used("conn_pick", "opened", who=who, detail=detail)
    elif switch == "google_json" and event == "filled":
        evolution.used("google_json", "filled", who=who, detail=detail)
    elif switch == "text_open" and event == "opened":
        evolution.used("text_open", "opened", who=who, detail=detail)
    elif switch == "wrong_keys" and event == "written":
        evolution.used("wrong_keys", "written", who=who, detail=detail)
    elif switch == "caps_typed" and event == "written":
        evolution.used("caps_typed", "written", who=who, detail=detail)
    elif switch == "nights_typed" and event == "written":
        evolution.used("nights_typed", "written", who=who, detail=detail)
    elif switch == "age_typed" and event == "written":
        evolution.used("age_typed", "written", who=who, detail=detail)
    elif switch == "week_typed" and event == "written":
        evolution.used("week_typed", "written", who=who, detail=detail)
    return True


__all__ = ["GENES", "SEES", "for_page", "on", "used"]
