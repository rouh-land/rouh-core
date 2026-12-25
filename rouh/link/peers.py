"""Connecting two Rouhs, and how far each trusts the other.

Three ways in, each ending in a connection on each side with what the other Rouh may do there and in
which of that person's silos (`trust.py`: abilities and silos, the person's own choice; five named
levels until 11 December 2026):

1. **A link or a QR code.** One person makes a connect link (`invite`): ``<address>/link/join/<secret>``,
   good once, for a month unless the person picks another length, a date or no expiry, optionally for
   one Rouh only (``for_label``). The other person brings it
   to their own Rouh (`accept`), which fetches the first Rouh's card, checks it, and says ``hello``
   with the secret; the first Rouh checks the secret and the card and connects. The QR code is the
   same link.
2. **A contact.** A contact's "their Rouh" line names their Rouh's address. Saying ``hello`` to it
   with no secret asks to connect; the other side connects at once if its person put this Rouh on
   that person's contact too, and otherwise asks its person (a request on the Live page).
3. **A stranger's Rouh** (phase 4), only while the owner's strangers switch is on.

Changing what a connection may do or where, or cutting it, is one press (`set_access`, `cut`), takes effect at once
here (every message is checked against the row as it is now), and the other side is told.
"""
from __future__ import annotations

import functools
import hashlib
import logging
import secrets
import time
from urllib.parse import urlsplit

from . import card as _card
from . import forms, limits, log, trust, wire

log_ = logging.getLogger(__name__)



class Problem(ValueError):
    """Something the person can fix, said in plain words."""


def _now() -> float:
    return time.time()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def dialable(address: str) -> str:
    """The address to post to, or "" when this Rouh must never dial it and reaches that Rouh through
    the mailbox only. Only https to a public name is dialled: never a private, loopback or link-local
    address, so a card cannot point this Rouh at its own machine or its network. Loopback is allowed
    only to a Rouh that is itself on loopback (a test world on this machine)."""
    import ipaddress
    import socket

    from . import me as _me

    p = urlsplit(str(address or ""))
    host = (p.hostname or "").lower()
    if not host:
        return ""
    mine = urlsplit(_me.own_address()).hostname or ""
    if mine in ("127.0.0.1", "localhost") and host in ("127.0.0.1", "localhost") and p.scheme in ("http", "https"):
        return f"{p.scheme}://{p.netloc}"
    if p.scheme != "https" or p.username or p.password:
        return ""
    try:
        ip = ipaddress.ip_address(host)
        infos = [ip]
    except ValueError:
        if "." not in host or host.endswith((".local", ".internal", ".localhost")):
            return ""
        try:
            infos = {ipaddress.ip_address(i[4][0]) for i in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
        except OSError:
            return f"https://{p.netloc}"   # not resolvable now: tried later, refused then if private
    if any(not i.is_global for i in infos):
        return ""
    return f"https://{p.netloc}"


def born_address(address: str, label: str) -> str:
    """The Rouh's born address, from its label and the relay domain of an address it was reached at:
    ``https://mgpepe.rouh.is`` of ``dignified-cumulus`` is ``https://dignified-cumulus.rouh.is``.
    A Rouh's label is its born name, which the relay keeps answering for good, while a name its owner
    chose may be changed and then stops working (`relay.change_name`). "" when it cannot be told."""
    p = urlsplit(str(address or ""))
    host = (p.hostname or "").lower()
    parts = host.split(".")
    if p.scheme != "https" or len(parts) < 3 or not forms.LABEL.match(str(label or "")):
        return ""
    return f"https://{label}.{'.'.join(parts[1:])}" + (f":{p.port}" if p.port and p.port != 443 else "")


async def label_at(address: str) -> str:
    """The label (born name) of the Rouh answering at an address, read from its card; "" if none."""
    try:
        _card_got, part = await _card.fetch(address)
    except Exception:  # noqa: BLE001 - not reachable now: the address's own first part is used
        return ""
    return str(part.get("label") or "")


def peer_row(org: str, label: str):
    from rouh.models import LinkPeer

    return LinkPeer.objects.filter(org_id=org, label=label).first()


def _access_shown(row) -> dict:
    """What a row may do and where, as the page shows it: its abilities, and its silos ([] with
    ``any_silo`` for a row made before, in no silo, which reaches every silo its level reached)."""
    silos = trust.silos_of(row)
    return {"can": trust.can_of(row), "silos": silos or [], "any_silo": silos is None,
            "legacy_level": "" if silos is not None else trust.valid(row.trust)}


def shown(row) -> dict:
    return {"label": row.label, "name": row.name, "address": row.address, "trust": row.trust,
            "trust_word": trust.WORDS.get(row.trust, row.trust), "silo": row.silo, **_access_shown(row), "state": row.state,
            "via": row.via, "contact_id": row.contact_id, "note": row.note,
            "since": row.created_at, "last_seen": row.last_seen_at}


def listing(org: str) -> list[dict]:
    from rouh.models import LinkPeer

    return [shown(r) for r in LinkPeer.objects.filter(org_id=org).order_by("-updated_at")]


# --- connect links --------------------------------------------------------------------------------


#: How long a connect link works unless the person picks another (Petar, 11 December 2026: "the
#: default should be 1m but also quick buttons for 3m 6m 1y"), and the choices the page offers.
INVITE_DAYS = 31
LENGTHS = {"1m": 31, "3m": 92, "6m": 183, "1y": 365}
#: The latest date a person can pick, so a typo cannot make one run for centuries.
MOST_DAYS = 5 * 366


def expiry(*, length: str = "", until: float | None = None, never: bool = False, now: float | None = None) -> float | None:
    """When a new link stops working: None for no expiry; a picked date (the end of that day); else
    one of `LENGTHS`, a month when nothing is said."""
    now = _now() if now is None else now
    if never or length == "never":
        return None
    if until:
        until = float(until)
        if until <= now:
            raise Problem("Pick a date after today for the link to stop working.")
        if until > now + MOST_DAYS * 86400:
            raise Problem("Pick a date within five years, or choose No expiry.")
        return until
    return now + LENGTHS.get(length or "1m", INVITE_DAYS) * 86400


def chosen_access(can=None, silos=None, *, trust_level: str = "", silo: str = "") -> dict:
    """The row fields for what the person ticked (`trust.access`). Abilities ticked with no silo are
    refused: a connection in no silo could only ever be in a space in no silo."""
    if can is not None and not [s for s in (silos or []) if str(s or "").strip()]:
        raise Problem("Choose at least one silo it may see.")
    return trust.access(can, silos, level=trust_level, silo=silo)


def invite(org: str, *, trust_level: str = "known", silo: str = "", can: list | None = None,
           silos: list | None = None, for_label: str = "", for_name: str = "",
           note: str = "", days: int | None = None, length: str = "", until: float | None = None,
           never: bool = False) -> dict:
    """A new connect link. The secret is in the link; its hash finds it, and it is kept sealed so its
    link and QR code can be shown again from Invites sent. A newer link for the same Rouh replaces an
    older one still waiting, so there are never two for one Rouh."""
    from rouh.encryption import box
    from rouh.models import LinkInvite

    from . import me as _me

    me = _me.me(org)
    if not me.address:
        raise Problem("This Rouh has no address other Rouhs can reach yet (Anatomy, Your Rouh, Your Rouh’s URL).")
    got = chosen_access(can, silos, trust_level=trust_level, silo=silo)
    token = secrets.token_urlsafe(24)
    now = _now()
    ends = now + days * 86400 if days else expiry(length=length, until=until, never=never, now=now)
    for_label = for_label[:80]
    if for_label:
        LinkInvite.objects.filter(org_id=org, for_label=for_label, used_at__isnull=True, withdrawn_at__isnull=True,
                                  replaced_at__isnull=True).update(replaced_at=now)
        # A link made for a Rouh this one asked and that has not answered takes the ask's place.
        from rouh.models import LinkPeer

        LinkPeer.objects.filter(org_id=org, label=for_label, state="waiting").update(
            state="cut", note="Replaced by a connect link made for it.", updated_at=now)
    row = LinkInvite.objects.create(org_id=org, token_hash=_hash(token), trust=got["trust"], silo=got["silo"],
                                    can=got["can"], silos=got["silos"], for_label=for_label, for_name=for_name[:120], note=note[:200],
                                    created_at=now, expires_at=ends, token_sealed=box().seal(token))
    link = f"{join_base(me.address)}/link/join/{token}"
    words = f"Made a connect link: its Rouh may {trust.says(row.can, row.silos)}"
    words += f", for {for_name or for_label} only" if for_label else ""
    words += (f", good until {time.strftime('%d %B %Y', time.gmtime(ends))}" if ends else ", with no expiry")
    log.write(org, "invite", words + ".", peer=for_label)
    return {**invite_row(row, me.address, now=now, with_qr=True), "link": link, "qr": qr_svg(link)}


def invite_state(r, now: float | None = None) -> str:
    now = _now() if now is None else now
    if r.used_at is not None:
        return "connected"
    if r.withdrawn_at is not None:
        return "withdrawn"
    if r.replaced_at is not None:
        return "replaced"
    if r.expires_at is not None and r.expires_at <= now:
        return "expired"
    return "waiting"


def invite_link(r, address: str = "", *, base: str = "") -> str:
    """The link of a kept invite, or "" for one made before links were kept. ``base`` is `join_base`
    already worked out, for a list of invites (`invites`)."""
    if not r.token_sealed:
        return ""
    from rouh.encryption import box

    from . import me as _me

    try:
        token = box().open_(r.token_sealed)
    except Exception:  # noqa: BLE001 - a seal that cannot be opened is a link that cannot be shown
        return ""
    return f"{base or join_base(address or _me.own_address())}/link/join/{token}"


def invite_row(r, address: str = "", *, now: float | None = None, with_qr: bool = False, base: str = "") -> dict:
    state = invite_state(r, now)
    link = invite_link(r, address, base=base) if state == "waiting" else ""
    return {"id": r.id, "kind": "link", "trust": r.trust, "trust_word": trust.WORDS.get(r.trust, r.trust),
            "silo": r.silo, **_access_shown(r), "sent_to": r.sent_to, "sent_at": r.sent_at,
            "send_failed": r.send_failed, "for_label": r.for_label, "for_name": r.for_name or r.for_label, "note": r.note,
            "created_at": r.created_at, "expires_at": r.expires_at, "used_at": r.used_at, "used_by": r.used_by,
            "withdrawn_at": r.withdrawn_at, "replaced_at": r.replaced_at, "state": state,
            "failed_at": r.failed_at if state == "waiting" else None, "failed_why": r.failed_why if state == "waiting" else "",
            "open": state == "waiting", "kept": bool(r.token_sealed), "link": link,
            "qr": qr_svg(link) if (link and with_qr) else ""}


def join_base(fallback: str = "") -> str:
    """Where this Rouh's connect links point: its current relay address, as every link it makes does
    (`relay.share_address`; Petar, 7 December 2026: one address for everything, the born name for
    backup only). A rename moves it; a link sent on the old chosen name is sent again. Before the
    relay, its own address."""
    from rouh import relay

    try:
        here = relay.share_address()
    except Exception:  # noqa: BLE001 - no relay state: the Rouh's own address
        here = ""
    return (here or fallback).rstrip("/")


def qr_svg(link: str) -> str:
    """The QR code of a link, as SVG. Drawn once per link and kept (`_qr_drawn`): Live reads every
    waiting invite with its code each time it opens and every 20 seconds after, and each code was
    7 ms of Python idle, ten times that behind a busy chat turn (11 December 2026, `GET /api/link`
    13.9 s on Live)."""
    return _qr_drawn(str(link or ""))


@functools.lru_cache(maxsize=256)
def _qr_drawn(link: str) -> str:
    try:
        import io

        import segno

        out = io.BytesIO()
        # A viewBox and no fixed size (omitsize), so the code scales whole into its box: with a fixed
        # 164 px and no viewBox, the page's narrower box cut off its right and bottom edges and no
        # phone could read it (task 189, 11 December 2026). A quiet zone of 4 modules, the
        # standard's minimum, inside the SVG.
        segno.make(link, error="m").save(out, kind="svg", scale=1, border=4, omitsize=True, dark="#111",
                                         light="#fff", xmldecl=False, svgns=True, nl=False)
        return out.getvalue().decode()
    except Exception:  # noqa: BLE001 - the link alone still works
        return ""


def invites(org: str) -> list[dict]:
    """Invites sent: every connect link (its link and QR code kept for one still waiting) and every
    Rouh this one asked to connect that has not answered yet, newest first."""
    from rouh.models import LinkInvite, LinkPeer

    from . import me as _me

    now = _now()
    address = _me.own_address()
    base = join_base(address)
    out = [invite_row(r, address, now=now, with_qr=True, base=base) for r in
           LinkInvite.objects.filter(org_id=org).order_by("-created_at")[:80]]
    for p in LinkPeer.objects.filter(org_id=org, state="waiting"):
        out.append({"id": f"ask:{p.label}", "kind": "ask", "trust": p.trust,
                    "trust_word": trust.WORDS.get(p.trust, p.trust), "silo": p.silo, **_access_shown(p),
                    "sent_to": "", "for_label": p.label,
                    "for_name": p.name, "created_at": p.updated_at or p.created_at, "expires_at": None,
                    "state": "waiting", "open": True, "kept": False, "link": "", "qr": "", "address": p.address})
    out.sort(key=lambda i: -(i.get("created_at") or 0))
    return out


def invite_for_token(org: str, token: str) -> dict | None:
    """One of this Rouh's own connect links, found by the secret in it, as its owner sees it on the
    link's own page (`web/link.join_page`); None when the secret is not one of this Rouh's."""
    from rouh.models import LinkInvite

    if not token or len(token) > 120:
        return None
    r = LinkInvite.objects.filter(org_id=org, token_hash=_hash(token)).first()
    if r is None:
        return None
    now = _now()
    state = {"connected": "used", "replaced": "withdrawn", "waiting": "open"}.get(invite_state(r, now), invite_state(r, now))
    return {"id": r.id, "trust": r.trust, "trust_word": trust.WORDS.get(r.trust, r.trust), "for_label": r.for_label,
            "note": r.note, "created_at": r.created_at, "expires_at": r.expires_at, "used_at": r.used_at,
            "used_by": r.used_by, "withdrawn_at": r.withdrawn_at, "state": state}


async def email_invite(who, invite_id: int, to: str) -> dict:
    """Email a connect link just made from the person's own mail (`invite_mail.py`), and write on it
    where it went, or why it could not go: {"emailed": address} or {"email_failed": why}."""
    import asyncio

    from rouh.models import LinkInvite

    from . import invite_mail

    org = str(who.org_id)
    row = await asyncio.to_thread(lambda: LinkInvite.objects.filter(org_id=org, id=invite_id).first())
    if row is None:
        raise Problem("That invite is gone.")
    link = await asyncio.to_thread(invite_link, row)
    names = await asyncio.to_thread(_silo_names, who, row.silos)
    try:
        if not link:
            raise invite_mail.NotSent("Its link could not be read back to send it.")
        went = await invite_mail.send(who, to, link=link, can_said=trust.says(row.can, names),
                                      expires_at=row.expires_at, for_name=row.for_name or "")
    except invite_mail.NotSent as exc:
        why = str(exc)
        await asyncio.to_thread(lambda: LinkInvite.objects.filter(id=row.id).update(
            send_failed=why[:300], sent_to=str(to)[:254]))
        await asyncio.to_thread(log.write, org, "invite", f"Could not email the connect link to {to}: {why}")
        return {"email_failed": why, "sent_to": "", "send_failed": why}
    now = _now()
    await asyncio.to_thread(lambda: LinkInvite.objects.filter(id=row.id).update(sent_to=went, sent_at=now, send_failed=""))
    await asyncio.to_thread(log.write, org, "invite", f"Emailed the connect link to {went}, from your own mail.")
    return {"emailed": went, "sent_to": went, "sent_at": now, "send_failed": ""}


def _silo_names(who, keys) -> list[str]:
    """The person's own names for these silo keys (Settings, Silos), in their order."""
    try:
        from rouh import silos as _silos

        mine = {x.key: x.name for x in _silos.of(who.user_id, who.org_id)}
    except Exception:  # noqa: BLE001 - the keys, written as words
        mine = {}
    return [mine.get(k) or str(k).capitalize() for k in (keys or [])]


def withdraw_invite(org: str, invite_id: int) -> None:
    from rouh.models import LinkInvite

    LinkInvite.objects.filter(org_id=org, id=invite_id, used_at__isnull=True, withdrawn_at__isnull=True).update(
        withdrawn_at=_now())


def parse_link(link: str) -> tuple[str, str]:
    """(address, secret) of a connect link, or Problem."""
    link = str(link or "").strip()
    parts = urlsplit(link)
    if parts.scheme not in ("https", "http") or not parts.netloc or "/link/join/" not in parts.path:
        raise Problem("That is not a Rouh connect link: it looks like https://<name>.rouh.is/link/join/...")
    token = parts.path.split("/link/join/", 1)[1].strip("/")
    if not token or len(token) > 120:
        raise Problem("That connect link has no secret in it.")
    if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "localhost"):
        raise Problem("A connect link must be https.")
    return f"{parts.scheme}://{parts.netloc}", token


async def accept(org: str, link: str, *, trust_level: str = "known", silo: str = "", can: list | None = None,
                 silos: list | None = None, contact_id: str = "") -> dict:
    """Bring another Rouh's connect link here: connect to it."""
    import asyncio

    from . import me as _me

    address, token = parse_link(link)
    if not dialable(address):
        raise Problem("That link does not point at a Rouh's public address.")
    got = chosen_access(can, silos, trust_level=trust_level, silo=silo)
    return await _say_hello(org, address, token=token, got=got,
                            contact_id=contact_id, via="link", me_mod=_me, asyncio=asyncio)


async def connect_address(org: str, address: str, *, trust_level: str = "known", silo: str = "",
                          can: list | None = None, silos: list | None = None,
                          contact_id: str = "", via: str = "contact") -> dict:
    """Ask the Rouh at this address to connect, with no link: from a contact's "their Rouh" line."""
    import asyncio

    from . import me as _me

    address = normal_address(address)
    if not dialable(address):
        raise Problem("That is not a Rouh's public address.")
    got = await _say_hello(org, address, token="", got=chosen_access(can, silos, trust_level=trust_level, silo=silo),
                           contact_id=contact_id, via=via, me_mod=_me, asyncio=asyncio)
    if got.get("label"):
        # Asking it replaces a link made for it and not used yet: one waiting invite to one Rouh.
        from rouh.models import LinkInvite

        await asyncio.to_thread(lambda: LinkInvite.objects.filter(
            org_id=org, for_label=got["label"], used_at__isnull=True, withdrawn_at__isnull=True,
            replaced_at__isnull=True).update(replaced_at=_now()))
    return got


def normal_address(text: str) -> str:
    """https://still-heron.rouh.is from "still-heron.rouh.is", "Still Heron", or a link."""
    from rouh import relay

    t = str(text or "").strip().rstrip("/")
    if not t:
        raise Problem("Which Rouh? Its address looks like still-heron.rouh.is.")
    if "://" not in t:
        if "." not in t:
            t = relay.label_for(t.split("·")[0]) + (("-" + t.split("·")[1].strip().lower()) if "·" in t else "")
            t = f"{t}.{relay.domain()}"
        t = "https://" + t
    p = urlsplit(t)
    if not p.hostname:
        raise Problem("That is not a Rouh's address.")
    host = p.hostname.lower()
    if relay.on_relay_domain(host) and not relay.is_address(host):
        # A link from before the relay's domain changed (rouh.page): the same name, where it is now.
        return f"{p.scheme}://{relay.plain_name(host)}.{relay.domain()}"
    return f"{p.scheme}://{p.netloc}"


async def _say_hello(org, address, *, token, got, contact_id, via, me_mod, asyncio) -> dict:
    from rouh.models import LinkPeer

    me = await asyncio.to_thread(me_mod.me, org)
    try:
        theirs, part = await _card.fetch(address)
    except _card.Bad as exc:
        raise Problem(f"That Rouh's card did not pass the check: {exc}.") from None
    except wire.Unreachable:
        raise Problem("That Rouh did not answer. It may be off; try again later.") from None
    if part["label"] == me.label:
        raise Problem("That is this Rouh's own link.")
    now = _now()
    existing = await asyncio.to_thread(peer_row, org, part["label"])
    if existing is not None and existing.state == "blocked":
        raise Problem("You blocked that Rouh. Unblock it on its connection first.")

    def keep():
        LinkPeer.objects.update_or_create(org_id=org, label=part["label"], defaults=dict(
            name=f"{part['name']} ·{part['tag']}", address=dialable(part["address"] or address), card=part,
            daily_key=part["daily_key"], link_key=part["link_key"], trust=got["trust"], silo=got["silo"],
            can=got["can"], silos=got["silos"], state="waiting" if not token else "connected", via=via,
            contact_id=contact_id or (existing.contact_id if existing else ""),
            created_at=existing.created_at if existing else now, updated_at=now))
        return peer_row(org, part["label"])

    row = await asyncio.to_thread(keep)
    my_card = await asyncio.to_thread(_card.build, org)
    try:
        said = await wire.ask(org, row, "hello", {"invite": token, "card": my_card,
                                                  "trust_offered": row.trust})
    except wire.Refusal as exc:
        await asyncio.to_thread(lambda: LinkPeer.objects.filter(id=row.id).update(state="refused", note=str(exc.said)[:200]))
        raise Problem(f"{row.name} said no: {exc.said}") from None
    except wire.Unreachable:
        raise Problem("That Rouh did not answer. It may be off; try again later.") from None
    state = "connected" if said.get("state") == "connected" else "waiting"
    await asyncio.to_thread(lambda: LinkPeer.objects.filter(id=row.id).update(state=state, note="", updated_at=_now()))
    await asyncio.to_thread(log.write, org, "connect",
                            (f"Connected to {row.name}, by {via}: it may {trust.says(trust.can_of(row), row.silos)}." if state == "connected"
                             else f"Asked {row.name} to connect; waiting for its person."), peer=row.label)
    return shown(await asyncio.to_thread(peer_row, org, row.label))


def note_contact(org: str, contact_id: str, address: str, label: str = "") -> dict:
    """A contact's "their Rouh" line: this contact's Rouh is at that address. Kept as a connection
    that is only noted until one side says hello; a hello from it then connects at once (both people
    said so: one by noting it here, the other by asking from their contact). ``label`` is the label
    its card gives (`label_at`): an address its owner chose is not its label, and the hello comes in
    under the label."""
    from rouh.models import LinkPeer

    address = normal_address(address)
    host = urlsplit(address).hostname or ""
    label = label if forms.LABEL.match(str(label or "")) else host.split(".")[0]
    if not forms.LABEL.match(label):
        raise Problem("That is not a Rouh's address.")
    now = _now()
    row = peer_row(org, label)
    if row is None:
        LinkPeer.objects.create(org_id=org, label=label, name=label, address=address, state="noted",
                                trust="known", via="contact", contact_id=str(contact_id)[:80],
                                created_at=now, updated_at=now)
    else:
        LinkPeer.objects.filter(id=row.id).update(contact_id=str(contact_id)[:80], updated_at=now)
    log.write(org, "contact", f"Noted {label} as a contact's Rouh.", peer=label)
    return shown(peer_row(org, label))


def contact_line(org: str, contact_id: str) -> dict | None:
    """What a contact card shows on its "Their Rouh" line."""
    row = for_contact(org, contact_id)
    return shown(row) if row is not None else None


@wire.handles("hello")
def _hello(ctx, form) -> dict:
    """Another Rouh asks to connect, with a connect link's secret or from a contact. An attempt with a
    link that fails, for whatever reason, leaves the link unused and is written on it, so its person
    sees on Invites sent that it was tried and still works."""
    try:
        return _hello_once(ctx, form)
    except Exception as exc:
        token = str((form or {}).get("invite") or "") if isinstance(form, dict) else ""
        if token:
            try:
                from rouh.models import LinkInvite

                why = (str(exc).replace("Your Rouh's card", "its Rouh's card").replace("Your card", "its card")
                       if isinstance(exc, limits.No) else f"something went wrong on this side ({type(exc).__name__})")
                LinkInvite.objects.filter(org_id=ctx.org, token_hash=_hash(token), used_at__isnull=True).update(
                    failed_at=_now(), failed_why=why[:300])
            except Exception:  # noqa: BLE001 - noting the failure never hides it
                log_.exception("could not note a failed connect attempt")
        raise


def _hello_once(ctx, form) -> dict:
    from rouh.models import LinkInvite, LinkPeer

    try:
        part = _card.check(form["card"], label=ctx.head["from"])
    except _card.Bad as exc:
        raise limits.No(f"Your Rouh's card did not pass the check: {exc}.") from None
    if part["daily_key"] != ctx.head["from_key"]:
        raise limits.No("Your card names another key than the one that signed this.")
    now = _now()
    org = ctx.org
    existing = ctx.peer
    if existing is not None and existing.state == "blocked":
        raise limits.No("This Rouh does not connect to you.")
    if existing is None:
        existing = _noted_by_address(org, part)
    token = str(form.get("invite") or "")
    level, silo, via, state = "known", "", "contact", "asked"
    can, silos = None, None
    inv = None
    if token:
        inv = LinkInvite.objects.filter(org_id=org, token_hash=_hash(token)).first()
        # A link is spent only by a connection that completed (Petar, 11 December 2026: "a failed
        # attempt shouldn't be using up the link"): nothing above or below that refuses marks it, and
        # the same Rouh bringing it again after its answer was lost connects again.
        again = (inv is not None and inv.used_at is not None and inv.used_by == part["label"]
                 and existing is not None and existing.state == "connected")
        if inv is None or (inv.used_at is not None and not again) or inv.withdrawn_at is not None \
                or inv.replaced_at is not None or (inv.expires_at is not None and inv.expires_at < now and not again):
            raise limits.No("That connect link is used, withdrawn or out of date. Ask its person for a new one.")
        if inv.for_label and inv.for_label != part["label"]:
            raise limits.No("That connect link was made for another Rouh. Ask its person for one made for yours.")
        level, silo, via, state = inv.trust, inv.silo, "link", "connected"
        can, silos = trust.can_of(inv), trust.silos_of(inv) or []
    elif existing is not None and existing.state in ("waiting", "connected"):
        # Our person asked first (we said hello and are waiting), or this is a reconnect.
        level, silo, via, state = existing.trust, existing.silo, existing.via, "connected"
        can, silos = list(existing.can or []), list(existing.silos or [])
    elif existing is not None and existing.state == "noted":
        level, via, state = "known", "contact", "connected"
    else:
        from . import me as _me

        if not _me.settings(org)["strangers"]:
            raise limits.No("This Rouh connects only by a connect link from its person, or from a contact.")
        level, via = "stranger", "stranger"
    note = ""
    if via == "stranger":
        from . import identity

        note = identity.check(part)["said"][:600]
    from django.db import transaction

    keep_theirs = existing is not None and existing.state == "connected"
    if keep_theirs:
        # Connected already: what it may do stays what the person chose for it.
        access = {"trust": existing.trust, "can": list(existing.can or []), "silos": list(existing.silos or []),
                  "silo": existing.silo}
    else:
        access = {"trust": level, "can": list(can or []), "silos": list(silos or []),
                  "silo": existing.silo if existing is not None and existing.silo and not silos else silo}
    with transaction.atomic():
        LinkPeer.objects.update_or_create(org_id=org, label=part["label"], defaults=dict(
            name=f"{part['name']} ·{part['tag']}", address=dialable(part["address"]), card=part,
            daily_key=part["daily_key"], link_key=part["link_key"],
            trust=access["trust"], silo=access["silo"], can=access["can"], silos=access["silos"], state=state, via=via,
            **({"note": note} if note else {}),
            created_at=existing.created_at if existing is not None else now, updated_at=now, last_seen_at=now))
        if inv is not None and inv.used_at is None:
            # Spent last, with the connection, in one step: whatever failed before left it unused.
            spent = LinkInvite.objects.filter(id=inv.id, used_at__isnull=True).update(used_at=now, used_by=part["label"])
            if not spent:
                raise limits.No("That connect link was just used by another Rouh. Ask its person for a new one.")
    name = f"{part['name']} ·{part['tag']}"
    log.write(org, "hello", f"{name} connected, by a connect link: it may {trust.says(can or trust.FROM_LEVEL[trust.valid(level)])}."
              if state == "connected"
              else f"{name} asked to connect.", peer=part["label"])
    _tell_owner(org, f"{name} " + ("is connected now." if state == "connected" else "asks to connect."))
    return {"state": state}


def _noted_by_address(org: str, part: dict):
    """A contact's Rouh noted under the first part of an address its owner chose (before its card was
    read), found by that address now that its hello names its real label: moved to that label."""
    from rouh.models import LinkPeer

    label = str(part.get("label") or "")
    ours = {a for a in (dialable(part.get("address") or ""), born_address(part.get("address") or "", label)) if a}
    for row in LinkPeer.objects.filter(org_id=org, state="noted").exclude(label=label):
        if dialable(row.address) in ours:
            LinkPeer.objects.filter(id=row.id).update(label=label)
            return peer_row(org, label)
    return None


def accept_request(org: str, label: str, trust_level: str = "known", silo: str = "", *, can: list | None = None,
                   silos: list | None = None) -> dict:
    """The person says yes to a Rouh that asked to connect: connected, and the other side told."""
    from rouh.models import LinkPeer

    row = peer_row(org, label)
    if row is None or row.state not in ("asked", "waiting"):
        raise Problem("There is no request from that Rouh.")
    got = chosen_access(can, silos, trust_level=trust_level, silo=silo or row.silo)
    LinkPeer.objects.filter(id=row.id).update(state="connected", updated_at=_now(), **got)
    row = peer_row(org, label)
    wire.queue(org, row, "hello", {"invite": "", "card": _card.build(org), "trust_offered": row.trust})
    log.write(org, "connect", f"Said yes to {row.name}: it may {trust.says(row.can, row.silos)}.", peer=label)
    return shown(row)


def set_access(org: str, label: str, can: list | None, silos: list | None, *, by: str = "the person") -> dict:
    """What a connection may do here, and in which silos: changed at once, every space it is in held to
    it again, and the other Rouh told the nearest level (`trust.level_of`)."""
    from rouh.models import LinkPeer

    row = peer_row(org, label)
    if row is None:
        raise Problem("No such connection.")
    got = chosen_access(can, silos)
    was = trust.says(trust.can_of(row), trust.silos_of(row))
    LinkPeer.objects.filter(id=row.id).update(updated_at=_now(), **got)
    log.write(org, "trust", f"{by.capitalize()} changed what {row.name} may do: {trust.says(got['can'], got['silos'])}"
              f" (was {was}).", peer=label)
    if row.state == "connected" and got["trust"] != row.trust:
        wire.queue(org, row, "trust.told", {"level": got["trust"]})
    from . import spaces

    spaces.connection_changed(org, label)
    return shown(peer_row(org, label))


def set_trust(org: str, label: str, level: str, *, by: str = "the person") -> dict:
    """One of the five old levels, as an older caller names it: its abilities, in the silos it has."""
    row = peer_row(org, label)
    if row is None:
        raise Problem("No such connection.")
    return set_access(org, label, list(trust.FROM_LEVEL[trust.valid(level)]),
                      trust.silos_of(row) or [k for k in ("work", "personal")], by=by)


def cut(org: str, label: str, *, block: bool = False) -> dict:
    """One press: the connection is cut (or the Rouh blocked) here at once; the other side told."""
    from rouh.models import LinkPeer

    row = peer_row(org, label)
    if row is None:
        raise Problem("No such connection.")
    LinkPeer.objects.filter(id=row.id).update(state="blocked" if block else "cut", updated_at=_now())
    log.write(org, "block" if block else "cut", f"{'Blocked' if block else 'Cut the connection to'} {row.name}.",
              peer=label)
    if row.state == "connected" and not block:
        try:
            wire.queue(org, row, "cut", {"why": "Its person cut the connection."})
        except Exception:  # noqa: BLE001 - cut here whatever
            pass
    from . import spaces

    spaces.connection_changed(org, label)
    return shown(peer_row(org, label))


def unblock(org: str, label: str) -> dict:
    from rouh.models import LinkPeer

    LinkPeer.objects.filter(org_id=org, label=label, state="blocked").update(state="cut", updated_at=_now())
    log.write(org, "unblock", f"Unblocked {label}; it is not connected until a new link.", peer=label)
    return shown(peer_row(org, label))


def link_contact(org: str, label: str, contact_id: str) -> dict:
    from rouh.models import LinkPeer

    LinkPeer.objects.filter(org_id=org, label=label).update(contact_id=str(contact_id)[:80], updated_at=_now())
    return shown(peer_row(org, label))


def for_contact(org: str, contact_id: str):
    from rouh.models import LinkPeer

    return LinkPeer.objects.filter(org_id=org, contact_id=str(contact_id)).first()


@wire.handles("cut")
def _cut(ctx, form) -> dict:
    from rouh.models import LinkPeer

    LinkPeer.objects.filter(org_id=ctx.org, label=ctx.peer.label).exclude(state="blocked").update(
        state="cut", updated_at=_now())
    log.write(ctx.org, "cut", f"{ctx.peer.name} cut the connection.", peer=ctx.peer.label)
    from . import spaces

    spaces.connection_changed(ctx.org, ctx.peer.label)
    return {}


@wire.handles("trust.told")
def _told(ctx, form) -> dict:
    log.write(ctx.org, "trust", f"{ctx.peer.name} now trusts this Rouh as {trust.WORDS[form['level']]}.",
              peer=ctx.peer.label)
    return {}


@wire.handles("ping")
def _ping(ctx, form) -> dict:
    return {"pong": True}


@wire.handles("bye")
def _bye(ctx, form) -> dict:
    return {}


@wire.handles("log.ask")
def _log_ask(ctx, form) -> dict:
    """The other side's person reads what this Rouh logged about them: entries naming them only."""
    got = log.entries(ctx.org, peer=ctx.peer.label, since=int(form.get("since") or 0), most=300)
    return {"entries": [{k: e[k] for k in ("seq", "at", "kind", "plain", "space_id", "hash", "prev", "sig")}
                        for e in got], "key": ctx.me.daily_public}


async def their_log(org: str, label: str) -> list[dict]:
    """What the other Rouh logged about this one, each entry checked against its key."""
    import asyncio

    row = await asyncio.to_thread(peer_row, org, label)
    if row is None or row.state != "connected":
        return []
    got = await wire.ask(org, row, "log.ask", {"since": 0})
    try:
        form = forms.read_message("log.share", got)
    except forms.Refused:
        return []
    from . import me as _me

    me = await asyncio.to_thread(_me.me, org)
    return log.check_shared(form["entries"], row.daily_key, me.label)


def _tell_owner(org: str, words: str) -> None:
    """A quiet notice on the person's open pages (`spaces.push`)."""
    try:
        from . import spaces

        spaces.push_owner(org, {"type": "link_notice", "said": words})
    except Exception:  # noqa: BLE001
        pass
