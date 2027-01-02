"""Rouh at midnight: the one look of every general screen of Rouh (the owner, 1 January 2027, task 259).

The look is one style sheet, `rouh/static/midnight.css`, loaded last by the page and only where its switch is on
(`midnight_look`, under Mutations' Other switches). Nothing else of a screen depends on it, so turning the switch off
puts every screen back as it was at the next load. The pages that stand alone load no app.css and get their own short
sheet in their head (`head`).

A screen made later has the look by itself when it draws with the names at the top of `rouh/static/app.css` and with no
fixed grey or black of its own. An app with a look of its own sets its own names inside itself and keeps it.

It is the Creator Rouh's owner's alone (`switches.CREATOR_OWN`) until they say that every Rouh may have it.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

NAME = "midnight_look"
#: The main button of a screen in yellow, Chats in the menu among them (the owner, 2 January 2027: "Yes, use the yellow buttons
#: for when it is important or primary"). Part of the look, with a switch of its own.
YELLOW = "midnight_yellow"
#: The same yellow for the pages that stand alone: what a main button draws with (midnight.css, part 3).
MAIN = ":root { --main: #ffd04a; --main-ink: #1d1402; }\n"
_STATIC = Path(__file__).resolve().parent / "static"


def on(request) -> bool:
    """Whether this page is drawn at midnight. In front of the sign-in nobody is known yet, so there it is the
    install's own switch. Anything that goes wrong is the look before."""
    kept = getattr(request, "_rouh_midnight", None)
    if kept is None:
        kept = _on(request)
        try:
            request._rouh_midnight = kept
        except AttributeError:
            pass
    return kept


def _on(request) -> bool:
    try:
        from . import creator_marks, switches
        from .web.common import who

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return creator_marks.here() and switches.on(NAME)
        me = who(request)
        org = getattr(me, "org_id", None) or None
        if not creator_marks.here(org):
            return False
        switches.register(NAME, switches.CREATOR_OWN[NAME], org_id=org)
        return switches.on_for(NAME, me)
    except Exception:  # noqa: BLE001 - a look is never worth a broken page
        return False


def yellow(request) -> bool:
    """Whether the main button of a screen is yellow on this page: at midnight only."""
    if not on(request):
        return False
    try:
        from . import switches
        from .web.common import who

        me = who(request)
        org = getattr(me, "org_id", None) or None
        switches.register(YELLOW, switches.CREATOR_OWN[YELLOW], org_id=org)
        return switches.on_for(YELLOW, me)
    except Exception:  # noqa: BLE001 - a look is never worth a broken page
        return False


@lru_cache(maxsize=8)
def _sheet(name: str, stamp: int) -> str:
    return (_STATIC / name).read_text(encoding="utf-8")


def head(request, signin: bool = False, both: bool = False, night: bool = False) -> str:
    """The style for the end of a stand-alone page's head, or "". `both` is a page that has a light set for a device
    that asks for one: it is at midnight only where it was black. `night` puts the drawn night behind it too."""
    if not on(request):
        return ""
    names = (["midnight_night.css"] if signin or night else []) + ["midnight_signin.css" if signin else "midnight_pages.css"]
    try:
        css = "".join(_sheet(name, (_STATIC / name).stat().st_mtime_ns) for name in names)
        if yellow(request):
            css += MAIN
    except OSError:
        return ""
    if both:
        css = "@media not all and (prefers-color-scheme: light) {\n" + css + "}\n"
    return f'<style id="rouhMidnight">{css}</style>'


def framed(request, body, kind: str):
    """A page Rouh draws itself for a frame (the task browser, a task's page), with the look at the end of its head."""
    put = head(request).encode() if kind.startswith("text/html") else b""
    if not put:
        return body
    raw = body if isinstance(body, bytes) else str(body).encode("utf-8", "surrogateescape")
    return raw.replace(b"</head>", put + b"</head>", 1)
