"""Twenty genes for a newcomer's first hour (night 85 of the ledger, 26 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "Improve Rouh so that a new comer has
better experience in hte first hour. Wording, connections, guidance, usefulness, becoming one with rouh etc."
Connections says what each one is for, whether it works and what it needs, takes the person through its
steps, and offers the first things to ask once it works. Rouh learns who the person is from their own
words, answers are easier to act on, and the message box writes what the person would type again.

The page is told which are on in `#rouhFirstHour` (`for_page`), reads how each connection stands from
``GET /api/first-hour/connections`` (`states`), and reports each use through ``POST /api/first-hour``
(`rouh/web/first_hour.py`). The work is the page's own (app/new_here.js). No model is asked, and nothing
is sent anywhere.
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.first_hour")

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "conn_plain": ("Connections say what you can do with them", ("opened",)),
    "name_case": ("Your name is written as a name", ("fixed",)),
    "pill_words": ("How much a message sends, said in words", ("opened",)),
    "prompt_copy": ("A copied command runs as it is", ("copied",)),
    "code_wrap": ("A long command can be read whole", ("read",)),
    # Shows up by itself.
    "conn_state": ("Each connection says if it works, or what it needs", ("opened",)),
    "conn_ready": ("Just connected: the first things to ask", ("shown", "tried",)),
    "call_me": ("Tell Rouh your name once", ("shown", "saved",)),
    "copy_blanks": ("Copy says which blanks are still empty", ("seen",)),
    "other_tongue": ("An answer in another language says so", ("seen", "asked",)),
    # You ask for it.
    "asks_you": ("Answer Rouh's questions one by one", ("opened",)),
    "my_intro": ("Introduce yourself to Rouh", ("opened",)),
    "timer_press": ("Press a time in the steps to start a timer", ("started",)),
    "numbers_sum": ("Select numbers for their total and average", ("shown", "copied",)),
    "conn_help": ("Rouh takes you through a connection", ("opened",)),
    # Changes how you work.
    "begin_again": ("Begin a message you wrote before, and Tab writes the rest", ("written",)),
    "time_typed": ("Type in 45 minutes, and get the clock time", ("written",)),
    "fence_enter": ("Enter makes a new line inside code", ("written",)),
    "emoji_typed": ("Type :smile and Tab for an emoji", ("written",)),
    "mine_typed": ("Type my email is, and Tab writes it", ("written",)),
}

#: Each row of Connections, by its section: what Rouh can do for the person with it, what setting it up
#: needs, and two things to ask once it works. No needs: a list or a search, which nothing connects.
CONNECTIONS: dict[str, dict] = {
    "email": {"does": "Rouh reads your Gmail and calendar when you ask, writes replies and adds events",
              "needs": "Takes a while the first time: a Google account, and a free app you make at Google",
              "ask": ("What is on my calendar this week?", "Which emails from this week still wait for my answer?")},
    "keys": {"does": "Every service's key (its long password for Rouh) in one list, with which ones are set"},
    "devices": {"does": "Rouh's notifications on your phone, and Rouh's hands in your browser or on your Mac",
                "needs": "Quick: your phone, to scan a code"},
    "telegram": {"does": "Write to Rouh from Telegram on your phone, and hear from it there",
                 "needs": "Quick, and free: Telegram on your phone",
                 "ask": ("Send me a Telegram message to say hello.", "Every weekday at 8, send me my day on Telegram.")},
    "discord": {"does": "Write to Rouh from Discord, and read its answer there",
                "needs": "Some steps, and free: a Discord account",
                "ask": ("How do I write to you on Discord?",)},
    "signal": {"does": "Write to Rouh from Signal, and read its answer there",
               "needs": "Takes a while: a phone number of Rouh's own, and a small program beside Rouh",
               "ask": ("How do I write to you on Signal?",)},
    "whatsapp": {"does": "Write to Rouh from WhatsApp, and read its answer there",
                 "needs": "Takes a while, and Meta charges for it: a Meta business account and a number of Rouh's own",
                 "ask": ("How do I write to you on WhatsApp?",)},
    "imessage": {"does": "Write to Rouh from Messages on your iPhone, and have it send iMessages for you",
                 "needs": "Takes a while: a Mac that stays on, and an Apple ID of Rouh's own",
                 "ask": ("How do I write to you on iMessage?",)},
    "slack": {"does": "Rouh answers in your team's Slack, and finds what was said there",
              "needs": "Some steps: permission to add an app to your team's Slack",
              "ask": ("What did I miss in Slack since yesterday?", "Find where we last talked about [a subject] in Slack.")},
    "teams": {"does": "Rouh reads your Teams chats when you ask, and sends a message once you say yes",
              "needs": "Some steps: an administrator of your Microsoft 365, once",
              "ask": ("What did I miss in Teams since yesterday?", "Find where we last talked about [a subject] in Teams.")},
    "calls": {"does": "Rouh answers a phone number of its own, takes messages and tells you",
              "needs": "Takes a while, and costs money: an account with Twilio, who rents the number",
              "ask": ("What did callers say today?",)},
    "apple": {"does": "Rouh finds a person in your iPhone's contacts, and adds or changes one when you ask",
              "needs": "Quick: a password for Rouh only, which Apple makes for you",
              "ask": ("What is [a person]'s phone number?", "Whose birthday is next, in my contacts?")},
    "hue": {"does": "Ask Rouh to turn your lights on, dim them or change their colour",
            "needs": "Some steps: a Philips Hue bridge at home, and a free app you make at Hue",
            "ask": ("Which lights are on now?", "Dim the living room to 30 percent.")},
    "dreame": {"does": "Ask Rouh to start the robot vacuum, or to clean one room",
               "needs": "Quick: the email and password of the robot's app",
               "ask": ("Where is the vacuum, and how full is its battery?", "Vacuum the kitchen.")},
    "cloudflare": {"does": "Rouh changes your website's addresses and settings at Cloudflare when you ask",
                   "needs": "Some steps: a website of yours at Cloudflare",
                   "ask": ("Which addresses does my website have at Cloudflare?",)},
    "mcp": {"does": "Rouh works in other apps you use, such as GitHub, Notion or Linear",
            "needs": "Some steps for each app: a key you make in that app",
            "ask": ("What can you do now in the app I just connected?",)},
    "skills": {"does": "Look for something Rouh cannot do yet, and add it"},
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def for_page(who) -> dict:
    """What `#rouhFirstHour` tells the page: which are on, and the words of Connections."""
    names = [name for name in GENES if on(who, name)]
    if not any(name.startswith("conn_") for name in names):
        return {"on": names}
    return {"on": names, "connections": {k: {"does": v["does"], "needs": v.get("needs", ""), "ask": list(v.get("ask", ()))}
                                         for k, v in CONNECTIONS.items()}}


def states(who) -> dict:
    """How each connection stands: {section: {kind, words}}, kind live, attention, off or unknown.
    The Guide's own badges (`handholding.status`), and the ones it has no badge for. Never a credential."""
    from . import handholding

    out = {}
    badge = handholding.status(who)
    for section, key in (("email", "google"), ("apple", "apple_contacts"), ("telegram", "telegram"), ("slack", "slack"),
                         ("hue", "hue"), ("dreame", "dreame"), ("cloudflare", "cloudflare"), ("mcp", "mcp")):
        out[section] = badge.get(key) or {"kind": "unknown", "words": "Status unknown"}
    for section, read in (("discord", _chat_app), ("signal", _chat_app), ("whatsapp", _chat_app), ("imessage", _chat_app),
                          ("teams", _teams), ("calls", _calls), ("devices", _devices)):
        try:
            out[section] = read(who, section)
        except Exception:  # noqa: BLE001 - one connection never hides the others
            log.exception("first_hour: %s could not be read", section)
            out[section] = {"kind": "unknown", "words": "Status unknown"}
    return {k: {"kind": v["kind"], "words": v.get("said") if v["kind"] == "attention" and v.get("said") else v["words"]}
            for k, v in out.items()}


OFF = {"kind": "off", "words": "Not connected"}
LIVE = {"kind": "live", "words": "Connected"}


def _chat_app(who, app: str) -> dict:
    from . import chat_apps

    if not chat_apps.configured(app):
        return OFF
    trouble = str((chat_apps._STATUS.get(app) or {}).get("trouble") or "").strip()
    return {"kind": "attention", "words": trouble[:160]} if trouble else LIVE


def _teams(who, _section: str) -> dict:
    from . import teams

    conn = teams.connection(who.user_id, who.org_id)
    if conn is None:
        return OFF
    return {"kind": "attention", "words": "Needs signing in again"} if conn.lapsed_at else LIVE


def _calls(who, _section: str) -> dict:
    from .models import PhoneSetup

    row = PhoneSetup.objects.filter(org_id=str(who.org_id or "")).values("answering", "number").first()
    return LIVE if row and row["answering"] and row["number"] else OFF


def _devices(who, _section: str) -> dict:
    from . import mobile

    here = [p for p in mobile.listed(str(who.user_id), str(who.org_id)).get("phones") or []
            if p.get("state") == mobile.PAIRED]
    if not here:
        return OFF
    return {"kind": "live", "words": "One device" if len(here) == 1 else f"{len(here)} devices"}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "conn_plain":
        evolution.used("conn_plain", "opened", who=who, detail=detail)
    elif switch == "name_case":
        evolution.used("name_case", "fixed", who=who, detail=detail)
    elif switch == "pill_words":
        evolution.used("pill_words", "opened", who=who, detail=detail)
    elif switch == "prompt_copy":
        evolution.used("prompt_copy", "copied", who=who, detail=detail)
    elif switch == "code_wrap":
        evolution.used("code_wrap", "read", who=who, detail=detail)
    elif switch == "conn_state":
        evolution.used("conn_state", "opened", who=who, detail=detail)
    elif switch == "conn_ready" and event == "shown":
        evolution.used("conn_ready", "shown", who=who, detail=detail)
    elif switch == "conn_ready" and event == "tried":
        evolution.used("conn_ready", "tried", who=who, detail=detail)
    elif switch == "call_me" and event == "shown":
        evolution.used("call_me", "shown", who=who, detail=detail)
    elif switch == "call_me" and event == "saved":
        evolution.used("call_me", "saved", who=who, detail=detail)
    elif switch == "copy_blanks":
        evolution.used("copy_blanks", "seen", who=who, detail=detail)
    elif switch == "other_tongue" and event == "seen":
        evolution.used("other_tongue", "seen", who=who, detail=detail)
    elif switch == "other_tongue" and event == "asked":
        evolution.used("other_tongue", "asked", who=who, detail=detail)
    elif switch == "asks_you":
        evolution.used("asks_you", "opened", who=who, detail=detail)
    elif switch == "my_intro":
        evolution.used("my_intro", "opened", who=who, detail=detail)
    elif switch == "timer_press":
        evolution.used("timer_press", "started", who=who, detail=detail)
    elif switch == "numbers_sum" and event == "shown":
        evolution.used("numbers_sum", "shown", who=who, detail=detail)
    elif switch == "numbers_sum" and event == "copied":
        evolution.used("numbers_sum", "copied", who=who, detail=detail)
    elif switch == "conn_help":
        evolution.used("conn_help", "opened", who=who, detail=detail)
    elif switch == "begin_again":
        evolution.used("begin_again", "written", who=who, detail=detail)
    elif switch == "time_typed":
        evolution.used("time_typed", "written", who=who, detail=detail)
    elif switch == "fence_enter":
        evolution.used("fence_enter", "written", who=who, detail=detail)
    elif switch == "emoji_typed":
        evolution.used("emoji_typed", "written", who=who, detail=detail)
    elif switch == "mine_typed":
        evolution.used("mine_typed", "written", who=who, detail=detail)
    return True


__all__ = ["CONNECTIONS", "GENES", "for_page", "on", "states", "used"]
