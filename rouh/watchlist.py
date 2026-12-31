"""The watch list: the films and shows the person wants to watch, is watching and has watched.

The owner, 28 November 2026, of the list Rouh had kept for them as a task page the day before: "I
want the watch list to be a full feature in the navigation. with all the bells and whistles you
could have." So it is a screen of its own, at `/watch` (`watchlistpage.js`), one title at
`/watch/<number>`, and a tool of Rouh's, `watch_list`, so it is kept by voice as well:

- **A title is added by its name.** The page offers the matches as the person types, each with its
  poster, year, kind and cast, because one name is often several titles ("Ancient Apocalypse" is a
  2001, a 2021 and a 2022 series). Picking one looks its details up; a name with no match, or with
  the lookup out of reach, is added as it was typed, and its details are filled in by hand or looked
  up again later.
- **Details are looked up from public sources, with no account and no key**: the matches and the
  poster from IMDb's own search suggestions, a show's seasons, episodes, genres, runtime, rating and
  the service it was made for from TVmaze, and a film's length, genres and summary from Wikidata and
  Wikipedia. `ROUH_WATCH_LOOKUP` points all of them at one stand-in (`rouh/testing/fake_watch.py`).
  Nothing about the person is sent: only the words of a title, or its IMDb number.
- **The poster is kept here**, in the data directory, and served from Rouh's own address, so the
  page asks nothing of another site and a poster never breaks when its source moves.
- **Two switches** (step 202-06, the owner: "'watched' should not be opposed to 'to watch'. It can be
  watched and still want to watch it"): whether it is on Up next (`status`: to watch, watching, or
  off), and whether they have watched it (`watched`, on or off). Neither moves the other: a title can
  be watched and on Up next to see again. Ticking an episode starts a show and puts it on Up next;
  ticking its last episode turns Watched on. Each title keeps the person's own rating (1 to 10, step
  202-04), notes, free tags and who recommended it, and its place in Up next.
- **Rewatching** (step 202-04, "I rewatch stuff"): Watch again (`again`) puts a title first in Up next
  with its episodes unticked. Nothing counts how often, or when, it was watched any more (step 202-06:
  "this is not netflix where we know when it was watched"); the old dates stay in `watches`, unshown.
- **Where to watch** comes from JustWatch (`where_to_watch`, step 202-06: "I am not going to ever fill
  Where to watch myself"): each service that streams, rents or sells it, in the US and in Bulgaria,
  with its logo, kept here like the posters.
- **Tonight** is worked out in code, never by a model: the show they are in the middle of, with its
  next episode, first, then Up next in their order, each within the time they have (`tonight`).

Only the person's own titles, always asked for by their organisation and account together.

**Where it is kept.** This module is the way in: it reads the list (`counts`, `listing`, `find`, `tonight`)
and tells the open pages when it changed (`tell`). The rest is in a module for each subject, and what other
modules use of theirs is reached from here by its own name: `watchlist_kinds.py` (what a title is, and
whose), `watchlist_lookup.py` (what the public sources say), `watchlist_pictures.py` (posters and logos),
`watchlist_views.py` (a title as the page draws it), `watchlist_where.py` (JustWatch),
`watchlist_changes.py` (every change to a title), `watchlist_lists.py` (the lists beside My list),
`watchlist_people.py` (who a list is shared with, and what each sees) and `watchlist_words.py` (what the
model reads).
"""
from __future__ import annotations

import difflib
import logging
import re

# The parts. What this module does not use itself is here for the modules that name it as `watchlist`'s own.
from .watchlist_changes import add, again, change, delete, move, refresh, restore, step, tick, to_front  # noqa: F401
from .watchlist_kinds import (KINDS, SERIAL, STATUSES, UP_NEXT, Member, NotFound, Unreachable, _get,  # noqa: F401
                              _int, _mine, _norm, _owners, clean_tags, next_episode)
from .watchlist_lists import (PREFIX, _in_list, find_list, is_watch, list_id_of, list_named, new_list,  # noqa: F401
                              put_titles, rel_of, rename_list, stop_list, unshare_list)
from .watchlist_lookup import search  # noqa: F401
from .watchlist_people import (_owner_name, dressed, listing_for, lists_of, member_for, name_person,  # noqa: F401
                               people_for)
from .watchlist_pictures import logo_path, poster_path  # noqa: F401
from .watchlist_views import view
from .watchlist_where import where_to_watch  # noqa: F401
from .watchlist_words import dump, for_model, line, lists_for_model  # noqa: F401

log = logging.getLogger("rouh.watchlist")


# --- reading -------------------------------------------------------------------------------------


def counts(who) -> dict:
    """How many are to watch, watching, off Up next; on Up next; watched; and all of them."""
    out = {k: 0 for k in STATUSES}
    out["watched"] = 0
    for status, watched in _mine(who).values_list("status", "watched"):
        out[status] = out.get(status, 0) + 1
        out["watched"] += 1 if watched else 0
    out["up_next"] = out["to_watch"] + out["watching"]
    out["all"] = sum(out[k] for k in STATUSES)
    return out


def listing(who) -> dict:
    """Every title of theirs, in Up next's order, and the counts."""
    every = [view(i) for i in _mine(who).order_by("rank", "number").prefetch_related("entries")]
    return {"items": every, "counts": counts(who), "kinds": KINDS, "statuses": STATUSES}


def one(who, number) -> dict:
    return view(_get(who, number))


def find(who, words: str):
    """The title of theirs the words name: its number ("3", "#3"), its name, or close to it."""
    words = str(words or "").strip()
    if not words:
        raise NotFound("Which title?")
    if re.fullmatch(r"#?\d+", words):
        return _get(who, words)
    want = _norm(words)
    items = list(_mine(who))
    for item in items:
        if _norm(item.title) == want:
            return item
    hits = [i for i in items if want and (want in _norm(i.title) or _norm(i.title) in want)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        hits.sort(key=lambda i: abs(len(_norm(i.title)) - len(want)))
        return hits[0]
    close = difflib.get_close_matches(want, [_norm(i.title) for i in items], n=1, cutoff=0.72)
    if close:
        return next(i for i in items if _norm(i.title) == close[0])
    raise NotFound(f"\"{words}\" is not on the watch list.")


# --- tonight -----------------------------------------------------------------------------------------


def tonight(who, minutes=None, kind: str = "", skip=None, most: int = 5, list_id=None) -> list[dict]:
    """What to put on now, best first, each with why: the show they are in the middle of and its next
    episode first, then Up next in their order; within `minutes` when given; a film or a show when
    `kind` says ("film", "show"); never the titles in `skip`."""
    minutes = _int(minutes, 1, 1000)
    skip = {int(s) for s in (skip or []) if str(s).isdigit()}
    rows = _in_list(_mine(who), list_id)
    items = [i for i in rows.filter(status__in=UP_NEXT).order_by("rank", "number") if i.number not in skip]
    if kind == "film":
        items = [i for i in items if i.kind == "film"]
    elif kind == "show":
        items = [i for i in items if i.kind in SERIAL]

    def fits(i):
        return minutes is None or not i.runtime or i.runtime <= minutes

    out = []
    watching = sorted((i for i in items if i.status == "watching" and fits(i)), key=lambda i: -i.updated_at)
    for i in watching:
        nxt = next_episode(i)
        why = (f"You are in the middle of it: next is season {nxt['season']}, episode {nxt['episode']}."
               if nxt else "You are in the middle of it.")
        out.append({"item": view(i), "why": why})
    for i in items:
        if i.status != "to_watch" or not fits(i):
            continue
        place = len([o for o in out if o["item"]["status"] == "to_watch"]) + 1
        why = "First in Up next." if place == 1 else f"Number {place} in Up next."
        if i.recommended_by:
            why += f" {i.recommended_by} recommended it."
        if i.watched:
            why += " Watched before: this is to see it again."
        out.append({"item": view(i), "why": why})
    return out[:most]


async def tell(who, number: int | None = None, opened: bool = False, chat: str = "") -> None:
    """Every open tab of this person's: the watch list changed, so an open page reads it again; with
    `opened`, the tab of that chat opens the page at that title."""
    import asyncio

    from . import runtime

    try:
        c = await asyncio.to_thread(counts, who)
        msg = {"type": "watchlist", "counts": c}
        if number:
            msg["number"] = int(number)
        if opened:
            msg["open"] = True
            if chat:
                msg["chat"] = chat
        await runtime.push_person(who, msg)
    except Exception:  # noqa: BLE001 - a page that missed it reads the list when opened
        log.exception("the watch list could not be told to the person's tabs")
    # Step 202-10: and every other person's own Rouh that holds the list, so a page open there reads it again.
    try:
        from . import watch_link

        await watch_link.changed(who, number)
    except Exception:  # noqa: BLE001 - live only: their page reads it when it opens
        log.exception("the watch list could not be told to the Rouhs that hold it")
