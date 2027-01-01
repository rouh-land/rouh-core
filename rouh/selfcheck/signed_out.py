"""Somebody who is not signed in gets nothing of this Rouh but what is written down (`rouh/open_doors.json`).

Petar, 26 December 2026, after a visitor could download every file of a Rouh's page, its own changes
in them: "People's content, code and everything should not be seen, downloadable on the login page."

These ask the real application, signed out, for every address it has and every file it ships. A new
route, a new file or a gate changed by hand that answers a visitor without being written down there,
with why, stops the change before it goes live.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re

from . import check, expect


def addresses() -> list[str]:
    """Every address of `rouh/project/urls.py`, as it is spelled there, the admin's own included."""
    from django.urls import get_resolver

    def walk(patterns, before=""):
        for one in patterns:
            here = before + str(one.pattern)
            if hasattr(one, "url_patterns"):
                yield from walk(one.url_patterns, here)
            else:
                yield here
    return sorted(set(walk(get_resolver().url_patterns)))


def example(pattern: str) -> str:
    """One address the pattern matches: "x" for a word, 1 for a number."""
    said = re.sub(r"<int:\w+>", "1", pattern)
    said = re.sub(r"(?<!\?P)<(?:\w+:)?\w+>", "x", said)
    if "(" in said or "\\" in said or said.startswith("^"):
        said = re.sub(r"\(.*\)\??", "x", said.strip("^$"))
        said = re.sub(r"\\d\+?|\\", lambda m: "1" if "d" in m.group() else "", said).replace("$", "").replace("^", "")
    return "/" + said


def _refused(got) -> bool:
    """The gate's own refusal: sign in first, as JSON, as a page's four words, or as the way to the sign-in."""
    if got.status_code == 401:
        return True
    return got.status_code in (302, 303) and got.headers.get("Location", "").split("?")[0] in ("/login", "/shared/in")


@contextlib.contextmanager
def _visitor():
    """A browser from outside, with no sign-in."""
    from django.conf import settings
    from django.test import Client

    # As the server runs (`project/asgi.py`): some views ask the database from the event loop.
    os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

    host = next((h for h in settings.ALLOWED_HOSTS if h and h[0] not in "*.["), "127.0.0.1")
    quiet = logging.getLogger("rouh.gate"), logging.getLogger("django.request")
    was = [one.level for one in quiet]
    for one in quiet:
        one.setLevel(logging.CRITICAL)
    try:
        yield Client(raise_request_exception=False, HTTP_HOST=host, HTTP_X_FORWARDED_FOR="203.0.113.9",
                     HTTP_ACCEPT="text/html")
    finally:
        for one, level in zip(quiet, was):
            one.setLevel(level)


@check("signed_out", "every address refuses somebody not signed in, but those written down",
       "asked signed out, every address Rouh has answers only with the sign-in, except the ones "
       "rouh/open_doors.json lists with why; a new one that is open and not listed stops the change", needs_db=True)
def only_the_listed_addresses() -> None:
    from rouh.web import gate

    listed = gate.DOORS["routes"]
    all_of_them = addresses()
    gone = sorted(set(listed) - set(all_of_them))
    expect(not gone, f"rouh/open_doors.json lists addresses Rouh does not have: {', '.join(gone[:5])}")
    unsaid = sorted(p for p, why in listed.items() if len(str(why).split()) < 3)
    expect(not unsaid, f"rouh/open_doors.json does not say why these are open: {', '.join(unsaid[:5])}")
    opened = []
    with _visitor() as visitor:
        # The one address that is open in part: a run's question is, the program's pages are not.
        opened += [p for p in ("/one/x", "/one/healthz", "/one/static/one.js") if not _refused(visitor.get(p))]
        for pattern in all_of_them:
            path = example(pattern)
            if pattern in listed or gate.file_asked(path) is not None:
                continue
            for ask in (lambda: visitor.get(path), lambda: visitor.post(path),
                        lambda: visitor.get(path, HTTP_AUTHORIZATION="Bearer nobody")):
                got = ask()
                if not _refused(got):
                    opened.append(f"/{pattern} ({got.status_code})")
                    break
    expect(not opened, f"{len(opened)} addresses answer somebody not signed in and rouh/open_doors.json does not "
                       f"list them with why: {'; '.join(opened[:6])}")


@check("signed_out", "every file of the page refuses somebody not signed in, but those written down",
       "asked signed out, no file of rouh/static comes back but the few the sign-in page and the public "
       "pages need, nor the service worker, which names them all; and nothing between may keep one", needs_db=True)
def only_the_listed_files() -> None:
    from rouh.web import assets, gate

    missing = sorted(gate.GUEST_FILES - set(assets.FILES))
    expect(not missing, f"rouh/open_doors.json lists files that are not there: {', '.join(missing[:5])}")
    given, kept = [], []
    with _visitor() as visitor:
        for name in sorted(assets.FILES):
            for path in (assets.address(name), f"/a/x/{name}", f"/static/{name}"):
                got = visitor.get(path)
                if name in gate.OPEN_FILES:
                    expect(got.status_code == 200, f"{path} is for the pages in front of the sign-in and answered "
                                                   f"{got.status_code}")
                elif not _refused(got):
                    given.append(path)
                elif "no-store" not in got.headers.get("Cache-Control", ""):
                    kept.append(path)
        given += [p for p in ("/sw.js", "/static/admin/css/base.css") if not _refused(visitor.get(p))]
    expect(not given, f"{len(given)} files are given to somebody not signed in and rouh/open_doors.json does not "
                      f"list them with why: {', '.join(given[:6])}")
    expect(not kept, f"a refusal may be kept by a cache: {', '.join(kept[:3])}")


@check("signed_out", "the health answer says only that Rouh is up",
       "asked signed out, /healthz says ok or not and nothing else: no version, no tools, no accounts", needs_db=True)
def health_says_ok() -> None:
    with _visitor() as visitor:
        got = visitor.get("/healthz")
    said = json.loads(got.content)
    expect(got.status_code == 200 and set(said) == {"ok"}, f"/healthz said {sorted(said)} ({got.status_code})")


@check("signed_out", "the pages in front of the sign-in need no file that is shut",
       "every file named by a page a visitor or a guest can open, and every module those files import, is one "
       "they can have: none of those pages is drawn broken, and none names the rest of this Rouh's files")
def open_pages_have_their_files() -> None:
    from pathlib import Path

    from django.template.loader import get_template

    from rouh.web import assets, gate

    # The templates drawn only for somebody signed in: Rouh's own page and the owner's other pages.
    theirs = {"index.html", "gaps.html", "mail_case.html", "mail_case_missing.html", "mail_log.html",
              "link_livepage.html", "link_space.html", "link_money.html", "projector_setup.html", "subscriptions.html",
              "dream_journal.html", "notion_import.html"}
    guests = {"watch_shared.html", "shared.html"}
    brings = re.compile(r"""(?:^|[\s;>])(?:import|export)\s[^'"();]*?from\s*['"]([^'"]+)['"]|import\(\s*['"]([^'"]+)['"]"""
                        r"""|^\s*import\s*['"]([^'"]+)['"]""", re.M)
    short = []

    def look(where: str, text: str, may: frozenset, seen: set) -> None:
        names = re.findall(r"""\{%\s*asset\s+["']([^"']+)["']""", text) + re.findall(r"/a/[0-9a-f]+/([\w./-]+)", text)
        names += [next(n for n in found if n) for found in brings.findall(text)]
        names = [n for n in names if "." in n.lstrip("./")]   # a comment's import('./protocol') is a type
        if re.search(r"\{%\s*(?:importmap|modulepreload)\s*%\}", text):
            short.append(f"{where} names every file of this Rouh (give importmap the modules it uses)")
        for name in names:
            name = name.lstrip("./")
            if name in seen:
                continue
            seen.add(name)
            if name not in may:
                short.append(f"{where} needs {name}")
            elif name.endswith(".js"):
                look(name, Path(assets.FILES[name]).read_text(encoding="utf-8"), may, seen)

    for page in sorted(Path(assets.TEMPLATES).glob("*.html")):
        if page.name not in theirs and not page.name.startswith("_"):
            look(page.name, page.read_text(encoding="utf-8"),
                 gate.GUEST_FILES if page.name in guests else gate.OPEN_FILES, set())
    look("projector.html", get_template("rouh/projector.html").render({}), gate.OPEN_FILES, set())
    expect(not short, "a page a visitor can open needs a file only a signed-in person gets: " + "; ".join(short[:6]))
