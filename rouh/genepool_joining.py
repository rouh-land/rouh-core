"""Joining the Gene Pool: by itself, when this Rouh is registered on rouh.land (`join_at_birth`), or by
hand with an invitation from the Pool's staff (`join`, for `manage.py gene_pool join`).
"""
from __future__ import annotations

import base64
import logging

from .genepool_matching import refresh
from .genepool_review import sync
from .genepool_wire import DEFAULT_KEY, DEFAULT_URL, NAME, Refused, _admin, _box, _cut, _fail, _m, _now, call, membership, on

log = logging.getLogger("rouh.genepool")


def join(who, *, url: str, key_pem: str, invitation: str, name: str = "") -> dict:
    """Register this Rouh with the Pool by hand, for `manage.py gene_pool join`: a Rouh born and
    registered on rouh.land joins by itself (`join_at_birth`); any other needs an invitation its
    staff made, and joins as its own name if it is born, else as "A Rouh". The name is never typed
    and never the owner's or the organisation's (task 141, steps 141-10 and 141-11; 131-05, needed
    change 2)."""
    from . import birth

    _admin(who)
    org = str(who.org_id)
    me = birth.identity(org)
    invitation = str(invitation or "").strip()
    if not invitation and not (me and me["registry_id"]):
        raise Refused(f"Joining takes an invitation from the {NAME}'s staff. A Rouh born on rouh.land joins "
                      "by itself, without one.")
    _join(org, _cut(getattr(who, "name", "") or who.user_id, 80), url=url, key_pem=key_pem, invitation=invitation)
    mem = membership(org)
    said = [f"Joined the {NAME} as {mem.name}."]
    try:
        s = sync(org)
        if s["sent"]:
            said.append(f"Sent {s['sent']} node{'s' if s['sent'] != 1 else ''} you approved.")
        refresh(org)
    except Refused as exc:
        said.append(str(exc))
    return {"ok": True, "said": " ".join(said)}


def _join(org: str, by: str, *, url: str = "", key_pem: str = "", invitation: str = "") -> None:
    """The join itself: this Rouh's name and public key, and its rouh.land id when it is born there or
    an invitation when it is not. Nothing else, and nothing of the owner's."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from . import birth, genelab

    if not on(org):
        raise Refused(f"The {NAME} is switched off here (gene_pool, under Other switches in Evolution, Mutations).")
    me = birth.identity(org)
    if me and me["dead"]:
        raise Refused("rouh.land doesn't recognise this Rouh any more, so it cannot join the Gene Pool (Shared abilities).")
    born = bool(me and me["registry_id"])
    url = str(url or "").strip() or DEFAULT_URL
    genelab.url_ok(url)
    key = genelab.load_key(key_pem or DEFAULT_KEY)
    name = me["name"] if me else "A Rouh"
    if me:
        raw_private = me["seed"]
        raw_public = base64.b64decode(me["public"])
    else:
        private = Ed25519PrivateKey.generate()
        raw_private = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                            serialization.NoEncryption())
        raw_public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    M = _m().PoolMembership
    mem, _ = M.objects.get_or_create(org_id=org, defaults={"updated_at": _now()})
    if mem.status == "member":
        raise Refused(f"This Rouh is already in the {NAME}.")
    mem.url, mem.pool_key, mem.pool_key_id, mem.rouh_id = url, key_pem or DEFAULT_KEY, genelab.key_id(key), ""
    # No owner's name goes with it (131-05, needed change 2): the Pool knows a Rouh by its own name.
    body = {"name": name, "public_key": base64.b64encode(raw_public).decode()}
    if invitation:
        body["invitation"] = invitation
    if born:
        body["born"] = me["registry_id"]
    try:
        got = call(mem, "POST", "api/join", body, private_raw=raw_private)
    except Refused as exc:
        _fail(mem, str(exc))
        raise
    M.objects.filter(id=mem.id).update(
        url=url, pool_key=key_pem or DEFAULT_KEY, pool_key_id=genelab.key_id(key), status="member",
        rouh_id=str(got.get("rouh") or ""), name=str(got.get("name") or name),
        public_key=base64.b64encode(raw_public).decode(),
        # A born Rouh's key stays its birth's, and follows it when it is replaced: nothing is copied.
        private_key="" if me else _box().seal(base64.b64encode(raw_private).decode()),
        joined_by=by, joined_at=_now(), error="", error_at=None, updated_at=_now())
    log.info("%s joined the gene pool as %s (%s)", org, name, by)


#: How long a Rouh that could not join at its birth waits before the beat tries again.
JOIN_AGAIN = 3600


def pool_address(registry_url: str) -> str:
    """The Pool beside the birth service a Rouh was registered with: `.../registry/birth/` has its
    Pool at `.../registry/pool/`, as rouh.land and every test copy of it lay them out."""
    u = str(registry_url or "").strip()
    if not u:
        return DEFAULT_URL
    u = u if u.endswith("/") else u + "/"
    return u[:-len("birth/")] + "pool/" if u.endswith("/birth/") else DEFAULT_URL


def join_at_birth(org: str, *, now: bool = False) -> str:
    """A Rouh registered on rouh.land is in the Pool: joined by itself at its birth, at its
    registration, or on the beat when rouh.land could not be reached then (task 141, step 141-15).
    It sends its name and daily public key, which rouh.land already has, and exchanges no gene:
    what goes out and what comes in are their own settings, Manual unless a person chose otherwise.
    Never for a Rouh not born, not registered, with a dead key, or that left the Pool under this same
    key. Says what happened, in words, and never raises: a birth never fails because of the Pool."""
    from . import birth

    try:
        if not on(org):
            return "off"
        me = birth.identity(org)
        if me is None or not me["registry_id"] or me["dead"]:
            return "not registered"
        mem = membership(org)
        if mem is not None and mem.status == "member":
            return "member"
        if mem is not None and mem.status == "left" and mem.public_key == me["public"]:
            return "left"
        if not now and mem is not None and mem.error_at and _now() - mem.error_at < JOIN_AGAIN:
            return "waiting"
        _join(org, "at its birth", url=pool_address(me["registry_url"]), key_pem=me["registry_key"] or "")
        return "joined"
    except Exception as exc:  # noqa: BLE001 - kept on the row and said on the page; tried again on the beat
        log.warning("joining the gene pool at birth for %s: %s", org, exc)
        if not isinstance(exc, Refused):
            mem = membership(org)
            if mem is not None:
                _fail(mem, f"Joining the {NAME} failed ({type(exc).__name__}).")
        return "failed"
