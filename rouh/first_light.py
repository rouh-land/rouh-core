"""Seven genes (eight until 19 December 2026) that make Rouh lighter to use in somebody's first hours (night 73 of the ledger, 15 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." The night before, ‹owner› rejected a row of small buttons on every
screen's head as "that ai slop line" and two more genes as heavier than what they saved, so none
of these draws a new button on a screen: each works through what is already there.

- **The circle and the cost step aside while you scroll a screen** (`float_aside`, invisible). While
  a screen beside the chat is being scrolled, the floating menu circle and the cost chip fade away,
  and come back a moment after the scrolling stops, so they never sit over the lines being read.
- Taken out: **Notices never sit over a screen's first lines** (`clear_top`), moved a screen down under
  the notice stack; it was taken out on 19 December 2026, ‹owner›: "The notifications are pushing the
  content down, notifications should be on top." The stack floats over the screen again.
- **How Rouh's own jobs went last time, at the top of the Schedule** (`jobs_how`, shows up by
  itself). The Schedule (Clockwork) opens with one line: all of Rouh's own scheduled jobs worked
  last time, or which did not and why, read from the same check the morning notice uses
  (`rouh/job_watch.py`), for this person only.
- **The Guide's search shows the words a tip was found by** (`guide_why`, shows up by itself). A
  tip found by words that are not in its title shows, under its title, the sentence they are in,
  with the words marked.
- **Press a screen's title to go back to its top** (`title_top`, you ask for it). As a phone's
  status bar does: a press on the title of a long screen beside the chat scrolls it back to its top.
- **Share into Rouh from any app on your phone** (`share_into`, you ask for it). Rouh, put on a
  phone's home screen, is offered in the phone's Share sheet; a link or words shared from another
  app arrive in Rouh's message box, ready to send (`GET /share-in`, the manifest's `share_target`).
- **Ctrl+Enter saves the form you are typing in** (`ctrl_enter_save`, changes how you work). In a
  field of a screen beside the chat, Ctrl+Enter (Cmd+Enter on a Mac) presses that form's own Save.
- **Shortcuts on Rouh's own icon** (`icon_shortcuts`, changes how you work). A long press (or a
  right click in the dock) on Rouh's installed icon offers New chat, Schedule and Guide.

Nothing is kept in the database and no model is asked. The page is told which are on in
`#rouhFirstLight` (`for_page`) and reports each use through ``POST /api/first-light``
(`rouh/web/first_light.py`), which also serves the Schedule's line and the installed app's manifest.
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import quote

#: Each gene's switch, its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    "float_aside": ("The circle and the cost step aside while you scroll a screen", ("read_clear",)),
    "jobs_how": ("How Rouh's own jobs went last time, at the top of the Schedule", ("seen",)),
    "guide_why": ("The Guide's search shows the words a tip was found by", ("opened",)),
    "title_top": ("Press a screen's title to go back to its top", ("top",)),
    "share_into": ("Share into Rouh from any app on your phone", ("shared",)),
    "ctrl_enter_save": ("Ctrl+Enter saves the form you are typing in", ("saved",)),
    "icon_shortcuts": ("Shortcuts on Rouh's own icon", ("opened",)),
}

#: The shortcuts on the installed icon: name, address. `?from=icon` says where it was opened from.
SHORTCUTS = (
    ("New chat", "/?from=icon"),
    ("Schedule", "/clockwork?from=icon"),
    ("Guide", "/guide/path?from=icon"),
)

#: How long shared words may be, in letters, once in the message box.
SHARED_MAX = 4000


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_for(who) -> list[str]:
    """The switches of the seven that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def for_page(who) -> dict:
    """What `#rouhFirstLight` tells the page: which are on, and whether the app's manifest is Rouh's own."""
    names = on_for(who)
    from . import first_files

    return {"on": names, "manifest": "share_into" in names or "icon_shortcuts" in names or first_files.own_manifest(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the seven used, as the page saw it: counted, nothing else. False for one not known, an
    event the page does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "float_aside":
        evolution.used("float_aside", "read_clear", who=who, detail=detail)
    elif switch == "jobs_how":
        evolution.used("jobs_how", "seen", who=who, detail=detail)
    elif switch == "guide_why":
        evolution.used("guide_why", "opened", who=who, detail=detail)
    elif switch == "title_top":
        evolution.used("title_top", "top", who=who, detail=detail)
    elif switch == "share_into":
        evolution.used("share_into", "shared", who=who, detail=detail)
    elif switch == "ctrl_enter_save":
        evolution.used("ctrl_enter_save", "saved", who=who, detail=detail)
    else:
        evolution.used("icon_shortcuts", "opened", who=who, detail=detail)
    return True


# --- jobs_how: the Schedule's line ----------------------------------------------------------------

def _extra(job: dict) -> bool:
    """A thing Rouh's jobs need that is not a row of the Schedule: the backups, the shared rules, a secret."""
    key = str(job.get("job") or "")
    return key in ("backup", "rules.defaults") or key.startswith("secret")


def jobs_line(who, now: float | None = None) -> dict | None:
    """How this person's Rouh's own scheduled jobs went the last time each was due: one line for the top
    of the Schedule, and each job's own last time for its row. None while the switch is off or there is
    nothing to say."""
    from . import job_watch

    if not on(who, "jobs_how"):
        return None
    result = job_watch.check(who, now)
    every = list(result.get("jobs") or [])
    rows = [j for j in every if not _extra(j)]
    ran = [j for j in rows if j.get("ok") is not None]
    not_yet = len(rows) - len(ran)
    failed = [j for j in ran if j.get("ok") is False]
    needs = [j for j in every if _extra(j) and j.get("ok") is False]
    if not ran and not needs:
        return None
    parts: list[str] = []
    if ran and not failed:
        parts.append((f"All {len(ran)}" if len(ran) > 2 else "Both") + " of Rouh's own jobs below that have run worked the last time."
                     if len(ran) > 1 else "Rouh's own job below that has run worked the last time.")
    elif failed:
        parts.append(f"{len(failed)} of Rouh's {len(ran)} own jobs below that have run did not work the last time: "
                     + "; ".join(f"{_name(j)} ({_plain_why(j)})" for j in failed[:4])
                     + ("; and more." if len(failed) > 4 else "."))
    if not_yet:
        if not ran:
            parts.append("None of Rouh's own jobs below has run yet: each runs first at the time on its row, and its row then says how it went." if not_yet > 1
                         else "Rouh's own job below has not run yet: it runs first at the time on its row, and its row then says how it went.")
        else:
            parts.append(f"{not_yet} more {'has' if not_yet == 1 else 'have'} not run yet.")
    if needs:
        parts.append("Not a job on this list, but Rouh's jobs need it: "
                     + "; ".join(f"{_name(j)} did not work ({_plain_why(j)})" for j in needs[:3]) + ".")
    each = [{"title": _name(j), "ok": j.get("ok"),
             "said": ("worked" if j.get("ok") else f"did not work: {_plain_why(j)}") if j.get("ok") is not None
             else "has not run yet"} for j in rows]
    return {"ok": not failed and not needs, "said": " ".join(parts), "failed": len(failed) + len(needs),
            "all": len(ran), "rows": each, "at": result.get("at") or ""}


def _name(job: dict) -> str:
    return str(job.get("title") or job.get("job") or "a job")


#: A reason in a machine's words that means one thing in plain ones.
_PLAIN_WHY = (
    (re.compile(r"connect(ion)?error|connection refused|errno 111|name or service not known|"
                r"getaddrinfo|no route to host", re.I), "it could not reach {host}"),
    (re.compile(r"timed? ?out|timeout", re.I), "{host} took too long to answer"),
    (re.compile(r"\b(401|403)\b|unauthori[sz]ed|forbidden", re.I), "{host} turned its sign-in away"),
)


def _plain_why(job: dict) -> str:
    """Why a job did not work, in plain words: a machine's error said as what it means, with the
    address it named by its host only; anything else as its first sentence, cut short."""
    why = " ".join(str(job.get("why") or "").split())
    if not why:
        return "it did not say why"
    found = re.search(r"https?://([^/\s:]+)", why)
    host = found.group(1) if found else "the service it needs"
    if host in ("127.0.0.1", "localhost") or host.startswith("127."):
        host = "the service it needs"
    for pattern, plain in _PLAIN_WHY:
        if pattern.search(why):
            return plain.format(host=host)
    why = re.sub(r"https?://\S+", host, why)
    why = re.split(r"(?<=[.!?])\s", why, maxsplit=1)[0].rstrip(".")
    return why if len(why) <= 120 else why[:117].rstrip() + "..."


# --- share_into and icon_shortcuts: the installed app's manifest ----------------------------------

def manifest(who) -> dict:
    """The installed app's manifest: the one in `rouh/static/manifest.webmanifest`, with its icons at
    their served addresses, and, where their switches are on, the Share sheet's entry and the icon's
    shortcuts."""
    from .web.assets import address

    here = os.path.join(os.path.dirname(__file__), "static", "manifest.webmanifest")
    with open(here, encoding="utf-8") as fh:
        got = json.load(fh)
    for icon in got.get("icons") or []:
        src = str(icon.get("src") or "")
        if src and not src.startswith("/"):
            icon["src"] = address(src)
    if on(who, "share_into"):
        got["share_target"] = {"action": "/share-in", "method": "GET",
                               "params": {"title": "title", "text": "text", "url": "url"}}
    if on(who, "icon_shortcuts"):
        icon192 = address("icon-192.png")
        got["shortcuts"] = [{"name": name, "short_name": name, "url": url,
                             "icons": [{"src": icon192, "sizes": "192x192", "type": "image/png"}]}
                            for name, url in SHORTCUTS]
    from . import first_files

    return first_files.manifest(who, got)


def shared_words(title: str, text: str, url: str) -> str:
    """What another app shared, as one message: its words, then its address when the words do not
    already carry it. The title only when there is nothing else."""
    title = " ".join(str(title or "").split())
    text = str(text or "").strip()
    url = str(url or "").strip()
    parts = [p for p in (text, url if url and url not in text else "") if p]
    if not parts and title:
        parts = [title]
    return "\n".join(parts)[:SHARED_MAX]


def share_address(who, title: str, text: str, url: str) -> str:
    """Where `/share-in` sends the phone: the chat with the shared words ready in the box, or Rouh's
    start when the switch is off or nothing came."""
    words = shared_words(title, text, url)
    from . import first_files

    if not words or not (on(who, "share_into") or first_files.on(who, "share_files")):
        return "/"
    return "/?shared=" + quote(words, safe="")


__all__ = ["GENES", "SHORTCUTS", "for_page", "jobs_line", "manifest", "on", "on_for", "share_address",
           "shared_words", "used"]
