"""The lists beside My list: making, naming and deleting one, and which titles are on which.

A list is a row (`WatchList`), each title on it a `WatchEntry`, and My list a tick on the title itself.
Who a list is shared with, and what each of them sees, is `watchlist_people`.
"""
from __future__ import annotations

import time

from .watchlist_kinds import Member, NotFound, _int, _norm, _owners


def _in_list(rows, list_id):
    """None: every list; 0: My list; else one shared list."""
    if list_id is None:
        return rows
    return rows.filter(on_my_list=True) if not list_id else rows.filter(entries__wlist_id=int(list_id)).distinct()


def list_named(who, words) -> int | None:
    """The list the words name: None when none was named, 0 for My list, else a shared list's id."""
    words = _norm(str(words or ""))
    if not words:
        return None
    if words in ("my list", "mine", "my own", "personal", "my watch list", "just me"):
        return 0
    rows = list(_lists(who))
    for l in rows:
        if _norm(l.name) == words:
            return l.id
    hits = [l for l in rows if words in _norm(l.name) or _norm(l.name) in words or
            any(words in _norm(n) for n in (l.names or {}).values()) or any(words in e for e in (l.names or {}))]
    if len(hits) == 1:
        return hits[0].id
    raise NotFound(f"There is no list called \"{words}\". The lists: My list"
                   + "".join(f", {l.name}" for l in rows) + ".")


# --- shared lists (step 202-03) ---------------------------------------------------------------------
#
# The owner, 28 November 2026: "let's make a shared list with another person". A shared list is a row
# of its own (`WatchList`) holding its name; who may open it is the one permission record every
# share in Rouh is (`PageGuest`, path `_watch/<id>`), opened with a rouh.land sign-in like a shared
# page (`rouh/web/guests.py`, `rouh/landshare.py`), so nobody is given an account here. A title is on
# one list: My list (`list_id` None) or one shared list. On a shared list its status and episodes are
# the list's, watched together; each person keeps their own rating, notes and whether they had seen
# it before (`WatchMark`).
#
# Step 202-04 (the owner: "shall we have multiple lists?"): a list need not be shared. New list makes
# one that is the owner's alone ("With the kids"); inviting someone shares it, and Stop sharing takes
# everybody off and keeps the list. A title is still on one list, because a list is who it is watched
# with and carries that order and that progress; tags (`clean_tags`) are what cut across lists.
#
# Replaced (step 202-08, the owner: "I should have an add to list controller and I should be able to
# select the playlist. and vice versa"): a title is on any number of lists. My list is a tick of its own
# (`WatchItem.on_my_list`) and each other list a `WatchEntry`. A title stays one title: its progress, its
# place in Up next and the owner's rating and notes are the same on every list it is on, and each other
# person keeps their own rating and notes (`WatchMark`), seen on every shared list the title is on.

PREFIX = "_watch/"
NAME_MOST = 80
LISTS_MOST = 20


def is_watch(rel) -> bool:
    """Whether a share's path is a shared watch list's."""
    return str(rel or "").startswith(PREFIX)


def list_id_of(rel) -> int | None:
    return _int(str(rel or "")[len(PREFIX):], 1) if is_watch(rel) else None


def rel_of(list_id) -> str:
    return f"{PREFIX}{int(list_id)}"


def _lists(who):
    from .models import WatchList

    return WatchList.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))


def _list_for(who, value, moving: bool = False) -> int | None:
    """The list a title goes on: a shared list of the owner's by its id, or None for My list.
    The person a list is shared with always adds to theirs, and never moves a title off it."""
    if isinstance(who, Member):
        if moving:
            raise ValueError("Only whoever made the list can move a title to another list.")
        return who.list_id
    lid = _int(value, 0)
    if not lid:
        return None
    if not _lists(who).filter(id=lid).exists():
        raise ValueError("There is no such list.")
    return lid


def _targets(who, one=None, many=None, moving: bool = False) -> tuple[bool, list[int]]:
    """Which lists a title goes on: (on My list, the other lists' ids). `many` is every list it is to be
    on (0 is My list); `one` the one list of before step 202-08 (0 or None: My list alone). With neither,
    My list; for the person a list is shared with, always their list alone."""
    if isinstance(who, Member):
        if moving:
            raise ValueError("Only whoever made the list can move a title to another list.")
        return False, [who.list_id]
    if many is not None:
        if not isinstance(many, (list, tuple)):
            raise ValueError("Give the lists as a list.")
        want = [_int(x, 0) for x in many]
        if any(x is None for x in want):
            raise ValueError("There is no such list.")
        ids = sorted({x for x in want if x})
        have = set(_lists(who).filter(id__in=ids).values_list("id", flat=True))
        if set(ids) - have:
            raise ValueError("There is no such list.")
        return 0 in want, ids
    lid = _list_for(who, one, moving=False)
    return (lid is None), ([lid] if lid else [])


def _put_on(who, item, ids, by=None) -> None:
    """Put a title on these lists of the owner's, as well as any it is on."""
    from .models import WatchEntry

    by = (who.email if isinstance(who, Member) else "") if by is None else by
    now = time.time()
    for lid in ids:
        WatchEntry.objects.get_or_create(item=item, wlist_id=int(lid), defaults={"added_by": by, "added_at": now})


def _set_entries(who, item, ids) -> None:
    """Exactly these lists of the owner's, besides My list."""
    item.entries.exclude(wlist_id__in=list(ids)).delete()
    _put_on(who, item, ids, by="")


def put_titles(who, list_id, add=(), remove=()) -> dict:
    """Titles put on one list, or taken off it, from that list's own picker (step 202-08: "for every
    playlist I should be able to select all the movies"); 0 is My list. Answers how many each way."""
    from .models import WatchEntry

    if isinstance(who, Member):
        raise ValueError("Only whoever made the list can pick its titles.")
    lid = _int(list_id, 0) or 0
    if lid and not _lists(who).filter(id=lid).exists():
        raise NotFound("There is no such list.")
    on = [n for n in (_int(x, 1) for x in add or ()) if n]
    off = [n for n in (_int(x, 1) for x in remove or ()) if n]
    now = time.time()
    rows_on = _owners(who).filter(number__in=on)
    rows_off = _owners(who).filter(number__in=off)
    if not lid:
        a = rows_on.filter(on_my_list=False).update(on_my_list=True, updated_at=now)
        r = rows_off.filter(on_my_list=True).update(on_my_list=False, updated_at=now)
    else:
        a = 0
        for item in rows_on:
            _, made = WatchEntry.objects.get_or_create(item=item, wlist_id=lid, defaults={"added_by": "", "added_at": now})
            a += 1 if made else 0
        r, _ = WatchEntry.objects.filter(item__in=list(rows_off), wlist_id=lid).delete()
    return {"added": a, "removed": r}


def new_list(who, name: str, titles=()) -> dict:
    """A new list of the owner's, with these titles of My list moved onto it. It is theirs alone until
    they share it (step 202-04: "shall we have multiple lists?"); sharing it is inviting someone."""
    from .models import WatchList

    name = " ".join(str(name or "").split())[:NAME_MOST]
    if not name:
        raise ValueError("Give the list a name.")
    if any(_norm(l.name) == _norm(name) for l in _lists(who)):
        raise ValueError(f"You have a list called {name} already: give this one another name, or invite them "
                         "to that one with People and invites.")
    if _lists(who).count() >= LISTS_MOST:
        raise ValueError(f"You have {LISTS_MOST} lists already.")
    now = time.time()
    row = WatchList.objects.create(org_id=str(who.org_id), user_id=str(who.user_id), name=name,
                                   created_at=now, updated_at=now)
    nums = [n for n in (_int(t, 1) for t in titles or ()) if n]
    if nums:
        # Step 202-08: put on the new list too; nothing leaves the lists it was on.
        put_titles(who, row.id, add=nums)
    return {"id": row.id, "name": row.name}


def rename_list(who, list_id, name: str) -> dict:
    name = " ".join(str(name or "").split())[:NAME_MOST]
    if not name:
        raise ValueError("Give the list a name.")
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    row.name, row.updated_at = name, time.time()
    row.save(update_fields=["name", "updated_at"])
    return {"id": row.id, "name": row.name}


def find_list(who, list_id):
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    return row


def unshare_list(who, list_id) -> int:
    """Stop sharing a list: everybody's access goes at once, and the list stays, the owner's alone
    (step 202-04: a list need not be shared). The others' own marks stay on the titles' rows. Returns
    how many people lost it."""
    from .models import PageGuest

    row = find_list(who, list_id)
    gone, _ = PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel=rel_of(row.id)).delete()
    row.updated_at = time.time()
    row.save(update_fields=["updated_at"])
    return gone


def stop_list(who, list_id) -> int:
    """Delete a list: everybody's access goes at once, its titles go back to My list with the
    owner's ratings and notes, and the list is gone. The others' own marks stay on the titles' rows
    until a title is removed. Returns how many titles came back."""
    from django.db import transaction

    from .models import PageGuest

    row = find_list(who, list_id)
    with transaction.atomic():
        PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel=rel_of(row.id)).delete()
        # Titles on no other list come back to My list, so nothing is left on no list by it.
        alone = [i.pk for i in _owners(who).filter(entries__wlist_id=row.id, on_my_list=False)
                 if not i.entries.exclude(wlist_id=row.id).exists()]
        moved = _owners(who).filter(pk__in=alone).update(on_my_list=True, updated_at=time.time())
        row.delete()
    return moved
