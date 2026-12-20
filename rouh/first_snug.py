"""Four genes for somebody new to Rouh (night 67 of the ledger, 9 December 2026).

Built by the nightly feature run, task 94, for the person's guidance that half of what is built
makes Rouh easier for first-time users, technical or not. Each has its own switch, and each lives
in the page (the night 67 part of `rouh/static/app/new_here.js`):

- **A file in the chat opens in place** (`file_in_place`, invisible). Pressing a file's card in a
  chat (a document, a text, a PDF) opens it over the chat, anywhere on the card: a text as words, a
  PDF in a viewer, anything else with its name, size and Download; Close brings the chat back. A
  phone no longer hides it in a tab it does not show.
- **Rouh answered in the chat you left** (`left_chat`, shows up by itself). When an answer finishes
  in a chat you have left for another, a notice says so, with the chat's name and Open it.
- **Go to a day in this chat** (`chat_days`, you ask for it). Over a chat whose messages span more
  than one day, the Days tab of Find in this chat lists each day with how many messages; a day
  picked is scrolled to and marked.
- **Carry this chat to your phone** (`phone_qr`, changes how you work). At a desk, QR code for your phone in the chat's three dots menu
  shows a QR code of this chat's address (`qr`), drawn here, which a phone's camera opens.

The page is told which are on in `#rouhFirstSnug` (`for_page`) and reports each use through
``POST /api/first-snug`` (`rouh/web/first_snug.py`), which also draws the QR code
(``GET /api/first-snug/qr``). No model is asked, and nothing is kept in the database.
"""
from __future__ import annotations

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "file_in_place": ("A file in the chat opens in place", ("opened",)),
    "left_chat": ("Rouh answered in the chat you left", ("opened",)),
    "chat_days": ("Go to a day in this chat", ("went",)),
    "phone_qr": ("Carry this chat to your phone", ("shown",)),
}

#: The longest address a QR code is drawn for.
QR_MOST = 600


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on_for(who) -> list[str]:
    """The switches of the four that are on for this person's organisation, for the page."""
    from . import switches

    if who is None:
        return []
    return [name for name in GENES if switches.on(name, _org(who))]


def for_page(who) -> dict:
    """What `#rouhFirstSnug` tells the page: which are on."""
    return {"on": on_for(who)}


def qr(who, address: str) -> str | None:
    """This Rouh's address as a QR code (an SVG, as a data address an <img> shows), or None while phone_qr is off for this person or the
    address is not one of this Rouh's own."""
    from . import switches

    if who is None or not switches.on("phone_qr", _org(who)):
        return None
    address = str(address or "")
    if not address.startswith(("http://", "https://")) or len(address) > QR_MOST:
        return None
    from .web.codex_signin import qr_svg

    return qr_svg(address)


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the four used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution, switches

    if switch not in GENES or event not in GENES[switch][1] or who is None:
        return False
    if not switches.on(switch, _org(who)):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    if switch == "file_in_place":
        evolution.used("file_in_place", "opened", who=who, detail=detail)
    elif switch == "left_chat":
        evolution.used("left_chat", "opened", who=who, detail=detail)
    elif switch == "chat_days":
        evolution.used("chat_days", "went", who=who, detail=detail)
    else:
        evolution.used("phone_qr", "shown", who=who, detail=detail)
    return True


__all__ = ["GENES", "for_page", "on_for", "qr", "used"]
