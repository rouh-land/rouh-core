"""The people a list is shared with: who they are, and each title as each of them sees it.

Everybody on a list from the one permission record, their own ratings and notes (`WatchMark`), the whole
page for the owner or for a person it is shared with (`listing_for`), the contacts the Share box offers,
and the reader a share opens as (`member_for`). The lists themselves are `watchlist_lists`.
"""
from __future__ import annotations

import logging
import time

from .watchlist_kinds import KINDS, OWNER, STATUSES, TEXT_MOST, Member, NotFound, _get, _int, _mine, _rating
from .watchlist_lists import LISTS_MOST, _lists, is_watch, list_id_of, rel_of
from .watchlist_views import view

log = logging.getLogger("rouh.watchlist")


def _mark(item, person: str, own: dict) -> None:
    from .models import WatchMark

    row, _ = WatchMark.objects.get_or_create(item=item, person=person, defaults={"updated_at": time.time()})
    if "my_rating" in own:
        row.my_rating = _rating(own["my_rating"])
    if "notes" in own and own["notes"] is not None:
        row.notes = str(own["notes"]).strip()[:TEXT_MOST]
    if "seen_before" in own:
        row.seen_before = bool(own["seen_before"]) and own["seen_before"] not in ("false", "0")
    row.updated_at = time.time()
    row.save()


def _owner_name(who) -> str:
    from .models import User

    u = User.objects.filter(pk=_int(who.user_id, 1) or 0).first()
    if u is None:
        return "The owner"
    return (u.first_name or u.username or "The owner").strip()


def _people(who, list_ids) -> dict:
    """Everybody each list is shared with, from the one permission record: {list id: [person]}."""
    from .models import PageGuest

    want = {rel_of(i): int(i) for i in list_ids}
    out: dict = {i: [] for i in want.values()}
    if not want:
        return out
    names = {l.id: (l.names or {}) for l in _lists(who).filter(id__in=list(want.values()))}
    # bounded: the people of the lists asked for, invited one by one, and there are at most `LISTS_MOST` lists
    rows = list(PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel__in=list(want))
                .order_by("created_at", "token"))
    # Step 202-10: a person whose own Rouh holds the list, by the name of their Rouh (`watch_link`).
    from .models import LinkPeer

    held = {r.via[5:] for r in rows if (r.via or "").startswith("rouh:")}
    from .watch_link import rouh_name

    # bounded: only the Rouhs named on the rows just read, one for each
    rouhs = {p.label: rouh_name(p) for p in LinkPeer.objects.filter(org_id=str(who.org_id), label__in=held)} if held else {}
    for r in rows:
        lid = want[r.rel]
        label = r.via[5:] if (r.via or "").startswith("rouh:") else ""
        out[lid].append({"token": r.token, "email": r.email, "name": names.get(lid, {}).get(r.email, ""),
                         "joined": bool(r.guest_id), "role": "edit" if r.role in ("edit", "decide") else "view",
                         "mailed": bool(r.mailed_at), "mail_error": r.mail_error or "",
                         "rouh": rouhs.get(label, label) if label else ""})
    return out


def lists_of(who, link=None) -> list[dict]:
    """The owner's shared lists, each with its people (and, with `link`, the link each person opens)."""
    rows = list(_lists(who).order_by("created_at", "id")[:LISTS_MOST])
    people = _people(who, [l.id for l in rows])
    me = _owner_name(who)
    out = []
    for l in rows:
        ppl = people.get(l.id, [])
        if link:
            for p in ppl:
                p["link"] = link("/shared/" + p["token"])
        out.append({"id": l.id, "name": l.name, "people": ppl, "owner_name": me})
    return out


def dress(who, views: list[dict], people: dict | None = None) -> list[dict]:
    """Titles as this person sees them: their own rating, notes and whether they had seen it before;
    on a shared list, everybody else's, named; who added it; whether they may take it off."""
    from .models import WatchMark

    member = isinstance(who, Member)
    if member:
        # The person a list is shared with sees only that list: never which other lists of the owner's it is on.
        for v in views:
            v["lists"], v["list"], v["my_list"] = [who.list_id], who.list_id, False
    numbers = [v["number"] for v in views if v.get("lists")]
    lids = sorted({x for v in views for x in v.get("lists") or []})
    if people is None:
        people = _people(who, lids)
    marks: dict = {}
    if numbers:
        # bounded: the titles already in hand, one small row for each person who rated or noted one
        for m in WatchMark.objects.filter(item__org_id=str(who.org_id), item__user_id=str(who.user_id),
                                          item__number__in=numbers).select_related("item"):
            marks.setdefault(m.item.number, {})[m.person] = m
    me = who.email if member else OWNER
    owner = _owner_name(who)
    # What the owner calls each person, kept on the list even after they leave it.
    called = {l.id: (l.names or {}) for l in _lists(who).filter(id__in=lids)} if lids else {}
    out = []
    for v in views:
        v = dict(v)
        ms = marks.get(v["number"], {})
        added = v.pop("added_by", "")
        entries = v.pop("_entries", {}) or {}
        on = v.get("lists") or []
        ppl_all = {}
        for lid in on:
            for p in people.get(lid, []):
                ppl_all.setdefault(p["email"], p)
        names = {}
        for lid in on:
            names.update(called.get(lid, {}))
        names.update({e: p["name"] or e for e, p in ppl_all.items()})
        if member:
            mine = ms.get(me)
            v["my_rating"] = mine.my_rating if mine else None
            v["notes"] = mine.notes if mine else ""
            v["poster"] = v["poster"].replace("/api/watch/", f"/shared/{who.token}/watch/", 1) if v["poster"] else ""
            for c in v.get("where_to_watch") or []:
                for o in c["offers"]:
                    if o.get("logo_src"):
                        o["logo_src"] = o["logo_src"].replace("/api/watch/", f"/shared/{who.token}/watch/", 1)
        v["seen_before"] = bool(ms.get(me) and ms[me].seen_before)
        v["added_by_name"] = "" if added == (who.email if member else "") else (names.get(added, added) if added else owner)
        others = []
        if on:
            if member:
                own = ms.get(OWNER)
                # The owner's own rating and notes are on the title itself.
                others.append({"name": owner, "rating": v.get("_owner_rating"), "note": v.get("_owner_notes") or "",
                               "seen_before": bool(own and own.seen_before)})
            for p in ppl_all.values():
                if not p["joined"] or p["email"] == me:
                    continue
                m = ms.get(p["email"])
                others.append({"name": p["name"] or p["email"], "rating": m.my_rating if m else None,
                               "note": m.notes if m else "", "seen_before": bool(m and m.seen_before)})
        v["others"] = others
        v["can_remove"] = (not member) or entries.get(who.list_id) == who.email
        out.append(v)
    return out


def listing_for(who, link=None) -> dict:
    """Everything the page draws, for the owner or for a person a list is shared with."""
    member = isinstance(who, Member)
    rows = list(_mine(who).order_by("rank", "number").prefetch_related("entries"))
    views = []
    for i in rows:
        v = view(i)
        v["_owner_rating"], v["_owner_notes"] = i.my_rating, i.notes
        views.append(v)
    if member:
        l = _lists(who).filter(id=who.list_id).first()
        if l is None:
            raise NotFound("This list is not shared any more.")
        ls = [x for x in lists_of(who) if x["id"] == who.list_id]
        for x in ls:
            for p in x["people"]:
                p.pop("token", None)
                p.pop("mail_error", None)
                p["you"] = p["email"] == who.email
            x["people"] = [p for p in x["people"] if p["joined"] or p["you"]]
    else:
        ls = lists_of(who, link)
    people = {x["id"]: x["people"] for x in ls}
    items = dress(who, views, people if not member else None)
    for v in items:
        v.pop("_owner_notes", None)
        v.pop("_owner_rating", None)
    return {"items": items, "lists": ls, "kinds": KINDS, "statuses": STATUSES,
            "me": {"name": (who.name or who.email) if member else _owner_name(who)},
            "guest": member, "list": who.list_id if member else 0,
            "read_only": member and not who.can_change}


def dressed(who, item_view: dict) -> dict:
    """One title as this person sees it, after a change."""
    item = _get(who, item_view["number"])
    v = dict(item_view)
    v["_owner_rating"], v["_owner_notes"] = item.my_rating, item.notes
    out = dress(who, [v])[0]
    out.pop("_owner_rating", None)
    out.pop("_owner_notes", None)
    return out


def name_person(who, list_id, email: str, name: str) -> None:
    """What the owner calls the person a list is shared with."""
    row = _lists(who).filter(id=_int(list_id, 1) or 0).first()
    if row is None:
        raise NotFound("There is no such list.")
    names = dict(row.names or {})
    name = " ".join(str(name or "").split())[:80]
    if name:
        names[email] = name
    else:
        names.pop(email, None)
    row.names = names
    row.save(update_fields=["names"])


def people_for(who, query: str, limit: int = 8) -> dict:
    """The person's own contacts (their iCloud cards, the ones on the iPhone) that a few typed words
    or letters of an address find, for Share a list's person box (step 202-08): one row for each email
    address, best first, each with the face Rouh keeps for the contact, or none. Cards with no email
    are left out, since a list is shared by email. {"people": [...], "contacts": bool}, `contacts`
    false when no card is kept at all, so the box says it takes an address only."""
    from . import meeting_people
    from .synapse import db
    from .synapse.sources import contacts

    text = " ".join(str(query or "").split())[:80]
    user_id, org_id = str(who.user_id), str(who.org_id)
    try:
        have = contacts.count(user_id, org_id) > 0
    except Exception:  # noqa: BLE001 - no contacts store here: the box takes an address only
        log.exception("watch list: the contacts could not be counted")
        return {"people": [], "contacts": False}
    if not have or len(text) < 2:
        return {"people": [], "contacts": have}
    mine = str(getattr(who, "email", "") or "").strip().lower()
    low = text.lower()
    if "@" in low:
        # Part of an address: the cards whose address holds it, a name search would find nothing.
        cards = [c for c in contacts.search(user_id, org_id, low.split("@")[0], 40, most=40)
                 if any(low in str(e.get("address") or "").lower() for e in c.get("emails") or [])]
    else:
        cards = contacts.search(user_id, org_id, text, 24, most=40)
    cards = [c for c in cards if c.get("emails")]
    metas = {}
    if cards:
        ds = contacts.master_of(user_id, org_id, make=False)
        if ds is not None:
            metas = {str(r["id"]): r.get("meta") or {} for r in db.rows(
                "SELECT id, meta FROM synapse.item WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
                (ds["id"], [c["id"] for c in cards]))}
    out, seen = [], set()
    for c in cards:
        try:
            face = meeting_people.photo_url(c["id"], metas.get(c["id"]) or {})
        except Exception:  # noqa: BLE001 - initials stand in
            face = ""
        for e in c.get("emails") or []:
            address = str(e.get("address") or "").strip()
            key = address.lower()
            if not address or key in seen or key == mine or ("@" in low and low not in key):
                continue
            seen.add(key)
            out.append({"id": c["id"], "name": c.get("name") or address, "email": address,
                        "label": str(e.get("label") or "")[:20], "organisation": c.get("organisation") or "",
                        "photo": face})
    out = out[:max(1, min(int(limit or 8), 12))]
    # Step 202-10: whose own Rouh is connected to this one, so the box can say a list goes straight into it.
    try:
        from . import watch_link

        rouhs = watch_link.rouh_by_contact(who, {p["id"] for p in out})
        for p in out:
            p["rouh"] = rouhs.get(p["id"], "")
    except Exception:  # noqa: BLE001 - the box works without it
        log.exception("watch list: which contacts have a Rouh could not be read")
    return {"people": out, "contacts": True}


def member_for(share: dict, user) -> Member | None:
    """The person a share names, signed in, as a reader of that one list; None when it is not a
    watch list's share, the list is gone, or the share is not theirs."""
    from . import sharing

    if not share or not is_watch(share.get("rel")) or not sharing.Guests.belongs_to(share, user):
        return None
    lid = list_id_of(share["rel"])
    from .models import WatchList

    row = WatchList.objects.filter(id=lid or 0, org_id=str(share["org_id"]), user_id=str(share["owner_id"])).first()
    if row is None:
        return None
    email = sharing.clean_email(getattr(user, "email", ""))
    return Member(share["org_id"], share["owner_id"], row.id, email, name=(row.names or {}).get(email, ""),
                  can_change=sharing.can_edit(share.get("role")), token=share["token"])
