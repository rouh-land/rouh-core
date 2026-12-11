"""The invite box: one exact match for what the person typed, or nothing.

Petar, 11 December 2026: "I should be able to invite by persons email, or thor or full name
'dignified-cumulus-3485'. Essentially this should be like gmail. if you nail a person it shows a
dropdown with this person/rouh to be selected. if not, nothing appears."

So `find` takes an email, a chosen address name ("thor", "thor.rouh.is"), a born name
("dignified-cumulus", "dignified-cumulus-y5q6", "Dignified Cumulus ·y5q6") or an address, and gives
back at most one Rouh. Only an exact match counts: no partial matches, no list to browse, and the
answer for an email nobody matches is the same empty answer as for anything else, so it never hints
that an address exists. An email is matched against the person's own contacts (a contact whose
"their Rouh" is known), their connections, and rouh.land's opt-in finding when the open network is on.
A name is matched against their connections, then the relay is asked for that exact name's card,
which is checked like every card. Lookups are limited per organisation (`MOST`, `PER`)."""

from __future__ import annotations

import asyncio
import re
import time
from urllib.parse import urlsplit

from . import card as _card

#: At most this many lookups per organisation in `PER` seconds; more answer nothing.
MOST = 30
PER = 60.0
_SEEN: dict[str, list[float]] = {}

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,253}\.[a-z]{2,}$", re.I)


def _allowed(org: str) -> bool:
    now = time.monotonic()
    got = [t for t in _SEEN.get(org, []) if now - t < PER]
    if len(got) >= MOST:
        _SEEN[org] = got
        return False
    got.append(now)
    _SEEN[org] = got
    return True


def _row(peer, *, person: str = "", how: str = "") -> dict:
    name = str(peer.name or peer.label)
    if "·" not in name:  # a contact's Rouh only noted, never met: its label in words
        name = " ".join(w.capitalize() for w in str(peer.label).split("-"))
    return {"label": peer.label, "name": name, "address": str(peer.address or ""), "person": person,
            "state": peer.state, "connected": peer.state == "connected", "how": how}


def _peer_by(org: str, **kw):
    from rouh.models import LinkPeer

    return LinkPeer.objects.filter(org_id=org, **kw).exclude(state="blocked").first()


def _by_email(org: str, user_id, email: str) -> dict | None:
    """A contact with exactly this email whose Rouh is known, or a connection noted from one."""
    from rouh.models import LinkPeer

    try:
        from rouh.synapse.sources import contacts

        found = contacts.search(str(user_id), org, email, 5)
    except Exception:  # noqa: BLE001 - no contacts readable: nothing from them
        found = []
    for c in found:
        have = [str(e.get("address") if isinstance(e, dict) else e or "").strip().lower() for e in (c.get("emails") or [])]
        if email not in have:
            continue
        peer = LinkPeer.objects.filter(org_id=org, contact_id=str(c.get("id") or "")).exclude(state="blocked").first()
        if peer is not None:
            return _row(peer, person=str(c.get("name") or ""), how="contact")
    return None


def _strip(q: str) -> str:
    """"thor" from "https://thor.rouh.is/", "thor.rouh.is" or "thor"; a born name kept whole."""
    from rouh import relay

    t = q.strip().rstrip("/").lower()
    if "://" in t:
        t = urlsplit(t).hostname or ""
    for d in relay.domains():
        if t.endswith("." + d):
            t = t[: -len(d) - 1]
            break
    if "·" in t:
        name, tag = t.split("·", 1)
        t = relay.label_for(name) + "-" + tag.strip()
    return t.replace(" ", "-")


async def _by_name(org: str, name: str) -> dict | None:
    """A connection or the relay's Rouh at exactly this name (a chosen name or a born name, alone or
    with its tag)."""
    from rouh import relay
    from rouh.models import LinkPeer

    from . import peers

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
        return None

    def known():
        for p in LinkPeer.objects.filter(org_id=org).exclude(state="blocked"):
            host = (urlsplit(str(p.address or "")).hostname or "").split(".")[0]
            tag = str(p.name or "").split("·")[-1].strip().lower() if "·" in str(p.name or "") else ""
            if name in (p.label, host) or (tag and name == f"{p.label}-{tag}"):
                return _row(p, how="connection")
        return None

    got = await asyncio.to_thread(known)
    if got:
        return got
    tries = [name]
    m = re.fullmatch(r"(.+)-([a-z0-9]{4})", name)
    if m:
        tries.append(m.group(1))
    for t in tries:
        address = f"https://{t}.{relay.domain()}"
        try:
            _c, part = await asyncio.wait_for(_card.fetch(address), 8)
        except Exception:  # noqa: BLE001 - nobody answers at that name: no match, said as nothing
            continue
        label, tag = str(part.get("label") or ""), str(part.get("tag") or "").lower()
        # Asked at the very name typed (a chosen name or a born name the relay answered), or the name
        # typed is exactly the born name with its tag.
        if t != name and name != f"{label}-{tag}":
            continue
        peer = await asyncio.to_thread(_peer_by, org, label=label)
        if peer is not None:
            return _row(peer, how="connection")
        return {"label": label, "name": f"{part.get('name')} ·{part.get('tag')}", "address": peers.dialable(address) or address,
                "person": "", "state": "", "connected": False, "how": "relay"}
    return None


async def find(org: str, user_id, q: str) -> dict:
    """{"match": one Rouh} or {"match": None}; never anything that says why there is none."""
    q = str(q or "").strip()
    none = {"match": None}
    if len(q) < 2 or len(q) > 254 or not _allowed(org):
        return none
    from . import me as _me

    if not await asyncio.to_thread(_me.born, org):
        return none
    if "@" in q:
        email = q.lower()
        if not _EMAIL.match(email):
            return none
        got = await asyncio.to_thread(_by_email, org, user_id, email)
        if got:
            return {"match": got}
        try:
            from . import open_network

            found = await open_network.find(org, email)
        except Exception:  # noqa: BLE001 - the open network off, or rouh.land not answering: nothing
            return none
        if found.get("found") and found.get("address"):
            host = (urlsplit(found["address"]).hostname or "").split(".")[0]
            got = await _by_name(org, host)
            if got:
                got["how"] = "email"
                return {"match": got}
        return none
    got = await _by_name(org, _strip(q))
    return {"match": got} if got else none
