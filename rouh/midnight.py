"""Rouh at midnight: the one look of every general screen of Rouh (the owner, 1 January 2027, task 259).

The look is one style sheet, `rouh/static/midnight.css`, loaded last by the page and only where its switch is on
(`midnight_look`, under Mutations' Other switches). Nothing else of a screen depends on it, so turning the switch off
puts every screen back as it was at the next load. The pages that stand alone load no app.css and get their own short
sheet in their head (`head`).

A screen made later has the look by itself when it draws with the names at the top of `rouh/static/app.css` and with no
fixed grey or black of its own. An app with a look of its own sets its own names inside itself and keeps it.

It is every Rouh's since 2 January 2027 (the owner: "And we want this for everybody, not just me"): on for a new one, and
on for an older one at its next update. Whoever turned it off themselves keeps it off: only an off that Rouh itself wrote,
while the look was the Creator Rouh's alone, is turned on again (`switches._no_longer_creator_only`).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

NAME = "midnight_look"
TITLE = "Rouh at midnight: the midnight blue look on every general screen (off is the black one)"
#: The main button of a screen in yellow, Chats in the menu among them (the owner, 2 January 2027: "Yes, use the yellow buttons
#: for when it is important or primary"). Part of the look, with a switch of its own.
YELLOW = "midnight_yellow"
YELLOW_TITLE = "At midnight, the one main button of a screen in yellow, and Chats in the menu"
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
        from . import switches
        from .web.common import who

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return switches.on(NAME)
        me = who(request)
        org = getattr(me, "org_id", None) or None
        switches.register(NAME, TITLE, org_id=org)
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

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return switches.on(YELLOW)
        me = who(request)
        org = getattr(me, "org_id", None) or None
        switches.register(YELLOW, YELLOW_TITLE, org_id=org)
        return switches.on_for(YELLOW, me)
    except Exception:  # noqa: BLE001 - a look is never worth a broken page
        return False


@lru_cache(maxsize=8)
def _sheet(name: str, stamp: int) -> str:
    return (_STATIC / name).read_text(encoding="utf-8")


@lru_cache(maxsize=2)
def face(stamp: int = 0) -> str:
    """The look's own letters inside a page drawn in a frame, which may fetch nothing."""
    import base64

    kept = base64.b64encode((_STATIC / "midnightart" / "display.woff2").read_bytes()).decode("ascii")
    return ('@font-face{font-family:"Rouh Display";font-weight:200 800;font-display:swap;'
            f'src:url(data:font/woff2;base64,{kept}) format("woff2")}}')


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


def framed(request, body, kind: str, letters: bool = False):
    """A page Rouh draws itself for a frame (the task browser, a task's page), with the look at the end of its head.
    `letters` puts the look's own letters on its headings too."""
    put = head(request).encode() if kind.startswith("text/html") else b""
    if not put:
        return body
    if letters:
        put += f'<style>{face()}h1,h2,.oname-big,.oinside .divider{{font-family:"Rouh Display",system-ui,sans-serif}}</style>'.encode()
    raw = body if isinstance(body, bytes) else str(body).encode("utf-8", "surrogateescape")
    return raw.replace(b"</head>", put + b"</head>", 1)
