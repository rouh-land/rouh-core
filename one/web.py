"""The program's two doors: its socket on the server, and its web address.

**The socket** (``/run/one/one.sock``) takes one JSON message per line. Only
root and the program's own user can open it, so whoever does has logged in to
the machine: it is a real keyboard, and what it sends needs no token. Rouh
and the laptop's ``one`` command, through ssh, come in here.

**The web address** is only on this machine; nginx is what faces the
internet, at the installation's public address (``ONE_PUBLIC_URL``). It serves:

``/one/``         the page, to a paired browser
``/one/pair``     where a browser is paired, with a code from a terminal
``/one/ws``       the same messages as the socket, for a paired browser
``/one/drop``     a file dropped on a run's terminal by a paired browser
``/one/q/<t>``    the phone's page for one question: shows it, answers on a button
``/one/hook``     where every run's Claude Code sends its hooks; this machine only
``/one/healthz``  whether the program is up
``/one/backup``   the worker's part of a copy of Rouh, to Rouh's core alone (one/backup.py)

The web address is a Django application since 23 September 2026 - the same
framework as Rouh beside it - built inside the program's own process
(`make_app`), with Channels for the socket, served by the uvicorn the program
already ran. It has no database, no sessions and no middleware, because it
never had any: a browser is known by the device token in its cookie, a phone
by the token in the question's address, and a hook by coming from this
machine. Each address answers exactly what it answered as a FastAPI route.

This file puts it together: the one program, Django's settings and the list of
addresses. What each address answers is in `web_http.py`, and the browser's
connection and the socket on the server are in `web_sockets.py`; every name of
theirs is still to be had from here.
"""
from __future__ import annotations

import os
import re
import secrets
import urllib.parse
from typing import TYPE_CHECKING

from .drops import MOST_FILES
from .web_http import (  # noqa: F401 - the names this file had before the split
    _ASSET, _PROXIED, COOKIE, STATIC, YEAR, _answered_html, _browser_device, _header_map, _headers, _json,
    _method, _page, _page_response, _pair_html, _question_html, _rouh_page_token, _safe_next, _secure,
    _versioned_index, backup, bare, came_from, drop, healthz, hook, index, log, pair, question, static)
from .web_sockets import SOCKET_LINE_LIMIT, Client, SocketServer, _Socket, serve_socket  # noqa: F401 - as above

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

#: The program whose web address this process serves. Set once, by
#: `make_app`, before Django is asked anything; the views read it.
_PROGRAM: "Program | None" = None


def _program() -> "Program":
    assert _PROGRAM is not None, "make_app has not been called"
    return _PROGRAM


def _allowed_hosts(program: "Program") -> list[str]:
    """The names a request may arrive under: this machine, and the public ones.

    Rouh's names, side by side (`ONE_PUBLIC_HOSTS`: two of them on one machine
    since 4 October 2026), the public URL's own, and any in ONE_ALLOWED_HOSTS.
    """
    public = urllib.parse.urlsplit(program.settings.public_url).hostname or ""
    extra = [h.strip() for h in os.environ.get("ONE_ALLOWED_HOSTS", "").split(",")]
    names = [h.strip() for h in program.settings.public_hosts.split(",")]
    return sorted({h.lower() for h in ("127.0.0.1", "localhost", "[::1]", "::1",
                                       public, *names, *extra) if h})


def _configure_django(program: "Program") -> None:
    """Django, for this process: no database, no sessions, no middleware.

    Nothing is signed with the secret key - there are no sessions and no CSRF
    tokens here - so it is made for the process and never kept. The program
    configures its own logging, so Django is told not to.
    """
    from django.conf import settings

    if settings.configured:
        return
    settings.configure(
        DEBUG=False,
        SECRET_KEY="one-" + secrets.token_urlsafe(40),
        ALLOWED_HOSTS=_allowed_hosts(program),
        ROOT_URLCONF="one.urls",
        MIDDLEWARE=[],
        INSTALLED_APPS=[],
        DATABASES={},
        USE_TZ=True,
        USE_I18N=False,
        LOGGING_CONFIG=None,
        # A drop carries up to ten files and 1 GB in all; files past a few megabytes
        # are spooled to disk while the form is read.
        DATA_UPLOAD_MAX_NUMBER_FILES=MOST_FILES + 1,
    )
    import django

    django.setup()


def urlpatterns_for(base: str) -> list:
    """Every address, under the path the program is served at."""
    from django.urls import path, re_path

    prefix = base.strip("/")
    at = (prefix + "/") if prefix else ""
    patterns = [
        path(at + "healthz", healthz),
        path(at, index),
        path(at + "runs", index),
        re_path(r"^" + re.escape(at) + r"static/(?P<name>.+)$", static),
        path(at + "pair", pair),
        path(at + "drop", drop),
        path(at + "q/<str:token>", question),
        path(at + "hook", hook),
        path(at + "backup", backup),
    ]
    if prefix:
        # The bare base, `/one`, sends a browser to `/one/`.
        patterns.insert(0, path(prefix, bare))
    return patterns


def make_app(program: "Program"):
    """The program's web address, as a Django application for uvicorn to serve."""
    global _PROGRAM
    _PROGRAM = program
    _configure_django(program)

    from channels.routing import ProtocolTypeRouter, URLRouter
    from django.core.asgi import get_asgi_application
    from django.urls import path, re_path

    from . import urls

    base = program.settings.base_path
    urls.urlpatterns = urlpatterns_for(base)
    prefix = base.strip("/")
    one_socket, elsewhere = _Socket.consumer()
    return ProtocolTypeRouter({
        "http": get_asgi_application(),
        "websocket": URLRouter([
            path((prefix + "/ws") if prefix else "ws", one_socket.as_asgi()),
            re_path(r"", elsewhere.as_asgi()),
        ]),
    })
