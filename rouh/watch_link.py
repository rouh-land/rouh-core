"""A shared watch list that arrives by itself in the other person's own Rouh (step 202-10 of task 202).

The owner, 28 November 2026, in the task's side chat: "shouldn't they get the shared list automatically
in their rouh system?" Until now a list was shared person to person only: the other person got a link,
signed in through rouh.land at `/shared/<token>` and saw that one list there. Now, when the person a list
is shared with has a Rouh of their own that this Rouh is connected to, the list shows up in their Rouh's
Watch list by itself, next to their own lists, with no link to open, and stays the same on both sides.
Anyone without a Rouh still gets the link and the rouh.land sign-in, as before.

**One list, kept where it was made.** The list stays in the Rouh of the person who shared it (the
"keeper"): its titles, its order, its progress and everybody's own ratings and notes are the rows they
always were (`watch_items`, `watch_marks`). The other Rouh keeps no copy to merge: it keeps where the
list is (`WatchAway`) and the list as it was last read, shown read only while the keeper's Rouh is off.
Every press there is passed to the keeper as one signed call and answered as the very routes a person
opening `/shared/<token>` uses (`web.watchlist.route`), as that one list (`watchlist.Member`), so it
can never reach the keeper's other titles, other lists or anything else. Both sides always agree,
because there is only one side.

**How one Rouh finds and trusts the other: Rouh Link** (LINK.md). Nothing new is trusted here:

- *Found by the contact, or by the invite.* The email the owner types is looked up in their own contacts; a
  contact whose card notes their Rouh, connected on Live (`LinkPeer.contact_id`, `peers.for_contact`), is that
  person's Rouh. So is the Rouh that connected with the connect link this Rouh emailed to that very address
  (`_invited`), which notes no contact: until 2 January 2027 it was not recognised, and the person got a link. A connection that is cut, blocked or not made yet, or one on the Work side (a watch
  list is Personal), is not used, and the person gets the link as before. rouh.land's look-up by
  email (the open network) is not used: it only ever gives a stranger's request to connect.
- *Trusted by the connection.* Every message is Rouh Link's envelope: locked to the other Rouh, signed
  by this one's daily key, checked on the way in by signature, by the connection's trust level
  (`watch.*` come with its Propose ability, `trust.py`) and by its fixed form (`forms.py`), before anything here
  reads it. The share there names the connection it was given to (`PageGuest.via` is
  ``rouh:<label>``), so a call is answered only for the share given to the Rouh that makes it.
- *Never read by a model.* What the other Rouh sends is data: the keeper reads a call against a fixed
  form and a short list of routes; the other side shows the list it gets back to its person, with
  every address in it held to ``https://`` or to its own routes (`_clean`), and gives it to no model.

**The messages** (all `watch.*`, `forms.FORMS`):

    watch.offer    keeper -> theirs   "this list is shared with you": its name, who keeps it, the share
    watch.move     keeper -> theirs   the same, of a list they have from a link already: nobody is told (`rouh/shared_home.py`)
    watch.call     theirs -> keeper   one press or one read of the list, answered at once
    watch.changed  keeper -> theirs   the list changed: an open page reads it again (live only, never queued)
    watch.ended    keeper -> theirs   taken off, or sharing stopped, or the list deleted: it goes at once
    watch.left     theirs -> keeper   they left it: their share goes there too

An offer, an end and a leave wait in Rouh Link's mailbox when the other Rouh is off, for up to 30 days,
and arrive when it is back. A call does not wait: a press while the keeper's Rouh is off is not saved,
and the page says so and puts it back.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time

log = logging.getLogger("rouh.watch_link")

#: The job gene's id on the Rouh card (`link/jobs.py`).
SKILL = "watch-list-together"
VIA = "rouh:"
#: The routes a call may name, as `/shared/<token>/watch/<rest>` names them (`web.watchlist.route`).
_REST = re.compile(r"^(|search|tonight|new|restore|logo/[a-z0-9][a-z0-9_.-]{0,60}|\d{1,6}(/(tick|front|again|refresh|delete|poster|where))?)$")
QUERY_KEYS = ("q", "minutes", "kind", "skip")
#: How long a call may take before the page is told the keeper's Rouh is not answering.
CALL_TIMEOUT = 10.0
#: A picture handed over a call (a poster or a service's logo), at most.
PICTURE_MOST = 1_400_000
PICTURE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def _now() -> float:
    return time.time()


class Problem(Exception):
    """Said to the person in plain words."""

    def __init__(self, said: str, status: int = 400):
        super().__init__(said)
        self.said, self.status = said, status


# --- finding the other person's Rouh ----------------------------------------------------------------


def _contact_ids(user_id: str, org_id: str, email: str) -> list[str]:
    """Every id a contact card with this email may be noted under on a connection: its person's id, with
    and without the c in front, and its old numbers."""
    from rouh import sharing

    email = sharing.clean_email(email)
    if not email:
        return []
    try:
        from rouh.synapse import db
        from rouh.synapse.sources import contacts

        ds = contacts.master_of(str(user_id), str(org_id), make=False)
        if ds is None:
            return []
        rows = db.rows("SELECT id, meta FROM synapse.item WHERE dataset_id = %s AND kind = 'person' AND deleted_at IS NULL "
                       "AND ((meta->'emails') ? %s OR lower((meta->'icloud'->'emails')::text) LIKE %s) LIMIT 20",
                       (ds["id"], email, f"%{email}%"))
    except Exception:  # noqa: BLE001 - no contacts here: nobody is found, and the link goes as before
        log.exception("watch list: the contacts could not be read for a share")
        return []
    out: list[str] = []
    for r in rows:
        meta = r.get("meta") or {}
        have = {str(e).lower() for e in meta.get("emails") or []}
        have |= {str((e or {}).get("address") or "").lower() for e in (meta.get("icloud") or {}).get("emails") or []}
        if email not in have:
            continue
        pid = str(r["id"])
        out += [pid, "c" + pid, "p" + pid]
        for old in meta.get("old") or []:
            if isinstance(old, dict):
                if old.get("card_id"):
                    out.append(f"c{old['card_id']}")
                if old.get("profile_id"):
                    out.append(f"p{old['profile_id']}")
    return out


def usable(peer) -> bool:
    """A connection a list may go to: connected, may propose, and given the Personal silo."""
    from rouh.link import trust

    return bool(peer is not None and peer.state == "connected" and "propose" in trust.can_of(peer)
                and trust.reaches(peer, "personal") and peer.label)


def _invited(org: str, labels=None) -> dict[str, str]:
    """{connection: the address its connect link was emailed to}, for each that no contact is noted on. The link it used
    last says it, and one that was handed over in another way says nothing."""
    from rouh import sharing
    from rouh.models import LinkInvite, LinkPeer

    blank = LinkPeer.objects.filter(org_id=str(org), state="connected", contact_id="")
    blank = list((blank if labels is None else blank.filter(label__in=labels)).values_list("label", flat=True)[:200])
    out: dict[str, str] = {}
    for label, to, sent in LinkInvite.objects.filter(org_id=str(org), used_by__in=blank, used_at__isnull=False).order_by("used_at", "id") \
            .values_list("used_by", "sent_to", "sent_at")[:500] if blank else []:
        out[label] = sharing.clean_email(to) if to and sent else ""
    return {label: email for label, email in out.items() if email}


def rouh_for(who, email: str):
    """The connection to the Rouh of the person this email is, or None: by the contact card that holds it, or by the
    connect link that was emailed to it."""
    from rouh import sharing
    from rouh.models import LinkPeer

    org, email = str(who.org_id), sharing.clean_email(email)
    if not email:
        return None
    ids = _contact_ids(str(who.user_id), org, email)
    for peer in LinkPeer.objects.filter(org_id=org, contact_id__in=ids).order_by("-last_seen_at") if ids else []:
        if usable(peer):
            return peer
    invited = [label for label, to in _invited(org).items() if to == email]
    for peer in LinkPeer.objects.filter(org_id=org, label__in=invited).order_by("-last_seen_at") if invited else []:
        if usable(peer):
            return peer
    return None


def rouh_by_contact(who, contact_ids) -> dict:
    """{contact id: its Rouh's name} for the contacts whose own Rouh a list could go to, for the person box."""
    from rouh.models import LinkPeer

    ids = [str(i) for i in contact_ids if i]
    if not ids:
        return {}
    # A contact card's "Their Rouh" line notes the card's own id on the connection (`peers.note_contact`).
    # bounded: the connections of the contacts in hand
    out = {p.contact_id: rouh_name(p) for p in LinkPeer.objects.filter(org_id=str(who.org_id), contact_id__in=ids)
           if usable(p)}
    invited = _invited(str(who.org_id))
    for p in LinkPeer.objects.filter(org_id=str(who.org_id), label__in=list(invited)) if invited else []:
        if usable(p):   # whose it is, by the address its connect link went to
            out.update({i: rouh_name(p) for i in _contact_ids(str(who.user_id), str(who.org_id), invited[p.label]) if i in ids and i not in out})
    return out


def connected(org: str) -> int:
    """How many Rouhs a list could go to straight from here: connected, may propose, given the Personal silo."""
    from rouh.models import LinkPeer

    return sum(1 for p in LinkPeer.objects.filter(org_id=str(org), state="connected") if usable(p))


def rouh_name(peer) -> str:
    """A Rouh's name as a person reads it, "Still Heron": its hidden tag (" ·ab12") left off (`rouh/birth.py`)."""
    return re.sub(r"\s*·[a-z0-9]{4}$", "", (peer.name or peer.label or "").strip()) if peer is not None else ""


def peer_words(peer) -> dict:
    return {"label": peer.label, "name": rouh_name(peer)}


# --- the keeper's side ------------------------------------------------------------------------------


def _offer_body(who, guest_row, list_row, owner_name: str) -> dict:
    from rouh.models import WatchEntry

    return {"token": guest_row.token, "list_name": list_row.name[:80], "owner_name": (owner_name or "")[:80],
            "role": "view" if guest_row.role == "view" else "edit",
            "titles": min(9999, WatchEntry.objects.filter(wlist_id=list_row.id).count())}


async def offer(who, token: str, peer, owner_name: str, person: str = "") -> dict:
    """Give the share to the other person's Rouh. Said back: delivered, waiting for it, or refused (then
    the share is an ordinary one again, opened from the link)."""
    from rouh import watchlist
    from rouh.link import wire
    from rouh.models import PageGuest

    def rows():
        g = PageGuest.objects.filter(token=token, user_id=str(who.user_id), org_id=str(who.org_id)).first()
        if g is None:
            raise Problem("That share is not there any more.", 404)
        return g, watchlist.find_list(who, watchlist.list_id_of(g.rel))
    guest_row, list_row = await asyncio.to_thread(rows)
    body = await asyncio.to_thread(_offer_body, who, guest_row, list_row, owner_name)
    await asyncio.to_thread(lambda: PageGuest.objects.filter(token=token).update(via=VIA + peer.label))
    name = rouh_name(peer)
    person = (person or "").strip() or guest_row.email
    try:
        await wire.ask(str(who.org_id), peer, "watch.offer", body, timeout=8)
        return {"rouh": peer_words(peer), "delivered": True,
                "said": f"It is in {person}'s Watch list now, in their Rouh, {name}. No link or email was needed."}
    except wire.Refusal as exc:
        # Their Rouh does not take shared lists (an older one): the share is the link, as before.
        await asyncio.to_thread(lambda: PageGuest.objects.filter(token=token).update(via=""))
        log.info("watch list: %s refused a shared list (%s)", peer.label, exc.said)
        return {"rouh": None, "delivered": False,
                "said": f"{person}'s Rouh, {name}, does not take shared lists yet, so the list opens from the link below."}
    except wire.Unreachable:
        await asyncio.to_thread(wire.queue, str(who.org_id), peer, "watch.offer", body)
        return {"rouh": peer_words(peer), "delivered": False,
                "said": f"{person}'s Rouh, {name}, is not answering now; the list reaches their Watch list when it is back."}


async def move(who, token: str, peer) -> bool:
    """A list shared by a link goes into its person's own Rouh, quietly (`rouh/shared_home.py`); the link opens it still.
    False, with nothing changed, while that Rouh is off or from before this."""
    from rouh import watchlist
    from rouh.link import wire
    from rouh.models import PageGuest

    def read():
        g = PageGuest.objects.filter(token=token, user_id=str(who.user_id), org_id=str(who.org_id), via="").first()
        if g is None:
            return None
        try:
            return _offer_body(who, g, watchlist.find_list(who, watchlist.list_id_of(g.rel)), watchlist._owner_name(who))
        except watchlist.NotFound:
            return None
    body = await asyncio.to_thread(read)
    if body is None:
        return False
    try:
        got = await wire.ask(str(who.org_id), peer, "watch.move", body, timeout=8)
    except (wire.Refusal, wire.Unreachable, asyncio.TimeoutError):
        return False
    if not (isinstance(got, dict) and got.get("ok")):
        return False
    return bool(await asyncio.to_thread(lambda: PageGuest.objects.filter(token=token, via="").update(via=VIA + peer.label)))


def rouh_members(who, list_ids=None) -> list[tuple[str, str]]:
    """(token, connection label) of every share of these lists (all the owner's, with None) held by a Rouh."""
    from rouh import watchlist
    from rouh.models import PageGuest

    rows = PageGuest.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), rel__startswith=watchlist.PREFIX,
                                    via__startswith=VIA)
    if list_ids is not None:
        rows = rows.filter(rel__in=[watchlist.rel_of(i) for i in list_ids if i])
    return [(r.token, r.via[len(VIA):]) for r in rows]


def ended(who, members, why: str) -> None:
    """Tell each Rouh its share is gone (taken off, sharing stopped, the list deleted); by the mailbox if off."""
    from rouh.link import wire
    from rouh.models import LinkPeer

    for token, label in members:
        peer = LinkPeer.objects.filter(org_id=str(who.org_id), label=label).first()
        if peer is None or peer.state in ("blocked",):
            continue
        try:
            wire.queue(str(who.org_id), peer, "watch.ended", {"token": token, "why": why[:200]})
        except Exception:  # noqa: BLE001 - its next call is answered "not shared any more" anyway
            log.exception("watch list: %s could not be told its list is gone", label)


_LAST_PING: dict[str, float] = {}


async def changed(who, number=None) -> None:
    """The list changed (a press here, theirs, or by voice): every Rouh holding it is told, so a page open
    there reads it again. Live only: a Rouh that is off reads the list when its person opens it."""
    from rouh import watchlist
    from rouh.link import wire
    from rouh.models import LinkPeer, WatchEntry

    def which():
        if isinstance(who, watchlist.Member):
            ids = [who.list_id]
        elif number:
            # A title is on any number of lists (step 202-08): every one of them is told.
            item = watchlist._owners(who).filter(number=int(number)).first()
            ids = list(WatchEntry.objects.filter(item=item).values_list("wlist_id", flat=True)) if item is not None else []
        else:
            ids = None
        members = rouh_members(who, ids)
        peers = {p.label: p for p in LinkPeer.objects.filter(org_id=str(who.org_id), label__in=[m[1] for m in members])}
        return [(t, peers[l]) for t, l in members if l in peers and usable(peers[l])]
    try:
        targets = await asyncio.to_thread(which)
    except Exception:  # noqa: BLE001
        log.exception("watch list: who holds the list could not be read")
        return
    for token, peer in targets:
        if _now() - _LAST_PING.get(token, 0) < 1.0:
            continue
        _LAST_PING[token] = _now()

        async def ping(token=token, peer=peer):
            try:
                await wire.ask(str(who.org_id), peer, "watch.changed", {"token": token}, timeout=6)
            except Exception:  # noqa: BLE001 - live only
                pass
        asyncio.ensure_future(ping())


def _member_of(ctx, token: str):
    """The share this connection holds under this token, as the reader of that one list, or None."""
    from rouh import share_ends, sharing, watchlist
    from rouh.models import PageGuest, WatchList

    share_ends.before_open(token)
    g = PageGuest.objects.filter(token=token, org_id=str(ctx.org), via=VIA + ctx.peer.label).first()
    if g is None or not watchlist.is_watch(g.rel):
        return None
    row = WatchList.objects.filter(id=watchlist.list_id_of(g.rel) or 0, org_id=str(g.org_id), user_id=str(g.user_id)).first()
    if row is None:
        return None
    if not g.guest_id:
        # Their Rouh opened it: they have joined, as a person who signs in has.
        PageGuest.objects.filter(token=token).update(guest_id=VIA + ctx.peer.label)
    return watchlist.Member(g.org_id, g.user_id, row.id, g.email, name=(row.names or {}).get(g.email, ""),
                            can_change=sharing.can_edit(g.role), token=g.token)


def _request(method: str, query: dict, body):
    from django.http import HttpRequest, QueryDict

    req = HttpRequest()
    req.method = method
    q = QueryDict(mutable=True)
    for k in QUERY_KEYS:
        if k in (query or {}):
            q[k] = str(query[k])[:200]
    req.GET = q
    req._body = json.dumps(body if isinstance(body, dict) else {}).encode()
    req.META = {"REQUEST_METHOD": method, "CONTENT_TYPE": "application/json", "SERVER_NAME": "rouh-link",
                "SERVER_PORT": "443"}
    return req


def _picture(path, kind: str) -> dict:
    raw = path.read_bytes()
    if len(raw) > PICTURE_MOST:
        return {"status": 404, "error": "The picture is too big to hand over."}
    return {"status": 200, "type": kind if kind in PICTURE_TYPES else "image/png", "b64": base64.b64encode(raw).decode()}


async def _call(ctx, form: dict) -> dict:
    from rouh import watchlist
    from rouh.web import watchlist as web

    member = await asyncio.to_thread(_member_of, ctx, form["token"])
    if member is None:
        return {"status": 410, "error": "This list is not shared with you any more."}
    method, rest = form["method"], form.get("rest") or ""
    if not _REST.match(rest):
        return {"status": 404, "error": "Not found."}
    # A picture is a file: read it here, rather than through a response meant for a browser.
    m = re.match(r"^(\d+)/poster$", rest)
    if m and method == "GET":
        try:
            got = await asyncio.to_thread(watchlist.poster_path, member, int(m.group(1)))
        except watchlist.NotFound as exc:
            return {"status": 404, "error": str(exc)}
        return await asyncio.to_thread(_picture, *got) if got else {"status": 404, "error": "It has no poster."}
    m = re.match(r"^logo/(.+)$", rest)
    if m and method == "GET":
        path = await asyncio.to_thread(watchlist.logo_path, m.group(1))
        return await asyncio.to_thread(_picture, path, "image/png") if path else {"status": 404, "error": "No such logo."}
    req = _request(method, form.get("query") or {}, form.get("body"))
    resp = await web.route(req, member, rest)
    try:
        doc = json.loads(resp.content or b"null")
    except ValueError:
        doc = None
    return {"status": int(resp.status_code), "json": doc if isinstance(doc, dict) else {}}


def _left(ctx, form: dict) -> dict:
    from rouh import watchlist
    from rouh.models import PageGuest

    g = PageGuest.objects.filter(token=form["token"], org_id=str(ctx.org), via=VIA + ctx.peer.label).first()
    if g is None:
        return {"ok": True, "left": False}
    PageGuest.objects.filter(token=g.token).delete()
    log.info("watch list: %s's Rouh left list %s", ctx.peer.label, watchlist.list_id_of(g.rel))
    return {"ok": True, "left": True, "_who": _Keeper(g.org_id, g.user_id)}


# --- the other person's side --------------------------------------------------------------------------


def _offered(ctx, form: dict) -> dict:
    from rouh.link import trust
    from rouh.models import WatchAway

    if not trust.reaches(ctx.peer, "personal"):
        return {"ok": False, "error": "This connection was not given the Personal silo; a watch list is Personal."}
    now = _now()
    row, made = WatchAway.objects.get_or_create(org_id=str(ctx.org), peer_label=ctx.peer.label, token=form["token"],
                                                defaults={"created_at": now, "updated_at": now})
    row.name = str(form["list_name"]).strip()[:80] or "A shared list"
    row.owner_name = str(form.get("owner_name") or "").strip()[:80]
    row.role = form.get("role") or "edit"
    row.updated_at = now
    row.save()
    log.info("watch list: %s shared a list with this Rouh (%s)", ctx.peer.label, "new" if made else "again")
    return {"ok": True, "id": row.id, "_new": made, "_name": row.name, "_owner": row.owner_name or ctx.peer.name}


def _gone(ctx, form: dict) -> dict:
    from rouh.models import WatchAway

    rows = list(WatchAway.objects.filter(org_id=str(ctx.org), peer_label=ctx.peer.label, token=form["token"]))
    WatchAway.objects.filter(id__in=[r.id for r in rows]).delete()
    return {"ok": True, "_rows": [(r.id, r.name, r.owner_name or ctx.peer.name) for r in rows]}


def _push(org: str, message: dict) -> None:
    from rouh.link import spaces

    try:
        spaces.push_owner(org, message)
    except Exception:  # noqa: BLE001 - a page reads it when it opens
        log.exception("watch list: the open pages could not be told")


def _away_of(org: str, aid: int):
    from rouh.models import LinkPeer, WatchAway

    row = WatchAway.objects.filter(org_id=str(org), id=int(aid)).first()
    if row is None:
        return None, None
    return row, LinkPeer.objects.filter(org_id=str(org), label=row.peer_label).first()


def away_lists(org: str) -> list[dict]:
    """The lists other people's Rouhs share with this Rouh, for the Watch list's strip."""
    from rouh.models import LinkPeer, WatchAway

    rows = list(WatchAway.objects.filter(org_id=str(org)).order_by("created_at", "id")[:20])
    peers = {p.label: p for p in LinkPeer.objects.filter(org_id=str(org), label__in=[r.peer_label for r in rows])}
    out = []
    for r in rows:
        p = peers.get(r.peer_label)
        if not usable(p):
            # A connection cut or blocked: the list is not shown, and comes back if it is connected again.
            continue
        items = (r.snapshot or {}).get("items") or []
        out.append({"id": r.id, "name": r.name, "owner_name": r.owner_name or (p.name if p else ""),
                    "rouh": rouh_name(p), "role": r.role, "new": r.fetched_at is None,
                    "titles": len(items) if r.fetched_at else None,
                    "up_next": sum(1 for t in items if t.get("status") in ("to_watch", "watching")) if r.fetched_at else None})
    return out


_URL_KEYS = re.compile(r"(url|href|link|src|poster)$", re.IGNORECASE)


def _clean(value, aid: int, token: str, key: str = ""):
    """What the keeper's Rouh answered, made safe to draw here: its own picture routes turned into this
    Rouh's, and every other address held to https (never javascript:, data: or another of this Rouh's)."""
    if isinstance(value, dict):
        return {str(k)[:80]: _clean(v, aid, token, str(k)) for k, v in list(value.items())[:400]}
    if isinstance(value, list):
        return [_clean(v, aid, token, key) for v in value[:2000]]
    if isinstance(value, str):
        if _URL_KEYS.search(key) and value:
            mine = f"/shared/{token}/watch/"
            if value.startswith(mine):
                rest = value[len(mine):].split("?")[0]
                return f"/api/watch/away/{aid}/{rest}" if re.match(r"^(\d+/poster|logo/[a-z0-9][a-z0-9_.-]{0,60})$", rest) else ""
            return value if re.match(r"^https://[A-Za-z0-9.-]+(/[^\s\"'<>]*)?$", value) else ""
        return value[:20000]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return None


def _offline_said(row, name: str) -> str:
    from rouh import evolution

    when = ""
    if row.fetched_at:
        try:
            when = evolution.when_words(row.fetched_at, None)
        except Exception:  # noqa: BLE001
            when = ""
    return (f"{name}'s Rouh is not answering, so this is the list as it was{' on ' + when if when else ' last read'}. " +
            "Changes can be made once it answers again.") if row.fetched_at else \
        f"{name}'s Rouh is not answering yet, so the list cannot be shown. Try again in a while."


async def call_away(org: str, aid: int, method: str, rest: str, query: dict | None = None, body=None) -> dict:
    """One read or press on a list another Rouh keeps, passed to it: {"status", "json"} or a picture's
    {"status", "type", "raw"}. While that Rouh is off, the list is answered as it was last read, read only."""
    from rouh.link import wire
    from rouh.models import WatchAway

    row, peer = await asyncio.to_thread(_away_of, org, aid)
    if row is None:
        return {"status": 410, "json": {"error": "This list is not shared with you any more."}}
    name = (row.owner_name or (peer.name if peer else "")) or "Its keeper"
    if not usable(peer):
        return {"status": 410, "json": {"error": f"The connection with {name}'s Rouh is cut, so this list is not here any more."}}
    msg = {"token": row.token, "method": method, "rest": rest}
    if query:
        msg["query"] = {k: str(v)[:200] for k, v in query.items() if k in QUERY_KEYS}
    if body is not None and method == "POST":
        msg["body"] = body
    try:
        got = await wire.ask(str(org), peer, "watch.call", msg, timeout=CALL_TIMEOUT)
    except (wire.Unreachable, asyncio.TimeoutError):
        if method == "GET" and rest == "":
            snap = dict(row.snapshot or {})
            if not snap:
                return {"status": 503, "json": {"error": _offline_said(row, name)}}
            snap.update({"read_only": True, "offline": _offline_said(row, name)})
            return {"status": 200, "json": snap}
        return {"status": 503, "json": {"error": f"{name}'s Rouh is not answering, so this was not saved."}}
    except wire.Refusal as exc:
        return {"status": 502, "json": {"error": f"{name}'s Rouh said: {str(exc.said)[:200]}"}}
    status = int(got.get("status") or 502) if isinstance(got, dict) else 502
    if status == 410:
        await asyncio.to_thread(lambda: WatchAway.objects.filter(id=row.id).delete())
        return {"status": 410, "json": {"error": f"{name} is not sharing {row.name} with you any more."}}
    if "b64" in got:
        kind = got.get("type") if got.get("type") in PICTURE_TYPES else "image/png"
        try:
            raw = base64.b64decode(str(got["b64"]), validate=True)
        except ValueError:
            return {"status": 502, "json": {"error": "That picture did not come over whole."}}
        return {"status": 200, "type": kind, "raw": raw[:PICTURE_MOST]}
    doc = _clean(got.get("json") if isinstance(got.get("json"), dict) else {}, row.id, row.token)
    if status == 200 and method == "GET" and rest == "":
        first = ((doc.get("lists") or [{}])[0] or {}) if isinstance(doc.get("lists"), list) else {}
        first = first if isinstance(first, dict) else {}

        def keep():
            WatchAway.objects.filter(id=row.id).update(snapshot=doc, fetched_at=time.time(), updated_at=time.time(),
                                                       name=(first.get("name") or row.name)[:80],
                                                       owner_name=(first.get("owner_name") or row.owner_name)[:80])
        await asyncio.to_thread(keep)
        doc = {**doc, "away": {"id": row.id, "rouh": rouh_name(peer), "owner_name": name}}
    return {"status": status, "json": doc}


async def leave_away(org: str, aid: int) -> dict:
    """Leave a list another Rouh keeps: it goes from here at once, and the keeper's Rouh is told (by the
    mailbox when it is off), which takes the share away there too."""
    from rouh.link import wire
    from rouh.models import WatchAway

    row, peer = await asyncio.to_thread(_away_of, org, aid)
    if row is None:
        return {"ok": True, "left": False}
    if peer is not None and peer.state not in ("blocked",):
        try:
            await asyncio.to_thread(wire.queue, str(org), peer, "watch.left", {"token": row.token})
        except Exception:  # noqa: BLE001 - gone from here anyway
            log.exception("watch list: the keeper's Rouh could not be told the list was left")
    await asyncio.to_thread(lambda: WatchAway.objects.filter(id=row.id).delete())
    return {"ok": True, "left": True, "name": row.name}


def connection_gone(org: str, label: str) -> int:
    """A connection cut or blocked here: the lists its Rouh shared go from this Watch list."""
    from rouh.models import WatchAway

    n, _ = WatchAway.objects.filter(org_id=str(org), peer_label=label).delete()
    return n


# --- the handlers, registered with Rouh Link's inbox -------------------------------------------------


def _register() -> None:
    from rouh.link import wire

    @wire.handles("watch.call")
    async def on_call(ctx, form):
        return await _call(ctx, form)

    @wire.handles("watch.left")
    async def on_left(ctx, form):
        got = await asyncio.to_thread(_left, ctx, form)
        who = got.pop("_who", None)
        if who is not None:
            from rouh import watchlist

            # The keeper's open pages read the list again: one person fewer on it.
            await watchlist.tell(who)
        return got

    @wire.handles("watch.offer")
    def on_offer(ctx, form):
        got = _offered(ctx, form)
        if got.get("ok"):
            new, name, owner = got.pop("_new"), got.pop("_name"), got.pop("_owner")
            _push(ctx.org, {"type": "watchlist", "away": got["id"]})
            if new:
                _push(ctx.org, {"type": "link_notice", "said": f"{owner} shared the watch list {name} with you. It is in your Watch list.",
                                "open": f"/watch/a{got['id']}"})
        return got

    @wire.handles("watch.move")
    def on_move(ctx, form):
        got = _offered(ctx, form)
        if got.get("ok"):
            _push(ctx.org, {"type": "watchlist", "away": got["id"]})   # an open page shows it, and nobody is told
        return {"ok": bool(got.get("ok"))}

    @wire.handles("watch.changed")
    def on_changed(ctx, form):
        from rouh.models import WatchAway

        row = WatchAway.objects.filter(org_id=str(ctx.org), peer_label=ctx.peer.label, token=form["token"]).first()
        if row is not None:
            _push(ctx.org, {"type": "watchlist", "away": row.id})
        return {"ok": True}

    @wire.handles("watch.ended")
    def on_ended(ctx, form):
        got = _gone(ctx, form)
        for aid, name, owner in got.pop("_rows"):
            _push(ctx.org, {"type": "watchlist", "away": aid, "gone": True})
            _push(ctx.org, {"type": "link_notice", "open": "/watch",
                            "said": f"{owner} stopped sharing the watch list {name} with you, so it is gone from your Watch list."})
        return got


class _Keeper:
    """The keeper themselves, for telling their own pages (`watchlist.tell`)."""

    def __init__(self, org_id, user_id):
        self.org_id, self.user_id = str(org_id), str(user_id)


_register()
