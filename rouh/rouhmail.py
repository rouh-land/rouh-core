"""This Rouh's own email address on rouhmail.com, such as dignified.cumulus@rouhmail.com.

Petar, 1 December 2026: "we are going with @rouhmail.com - build that". So a new Rouh needs no Google
Workspace mailbox of its own to have an address: rouh.land gives every Connected Rouh one, made from
its own name, and the Rouh keeps its mail in its own database, here.

1. **The address.** `POST <ROUH_MAIL_URL>address`, signed with the daily key the way the relay's claim
   is (`relay._signed`, PROTOCOL.md, "Rouh's own email address"). rouh.land answers the address and how
   it stands, or `{"state": "off"}` while its service is off (it is, until rouhmail.com is live). A
   fresh wake token goes with every ask; only its hash is kept here (`RouhMailbox.wake_hash`).
2. **In.** Mail to the address reaches Cloudflare, whose Email Worker hands it straight to rouh.land,
   which keeps it only until this Rouh takes it (five days at most). rouh.land nudges a Connected Rouh
   at its own phone address (`POST /api/rouhmail/wake`, with the wake token) and the Rouh takes what
   waits at once (`take`): the list, each message whole, then "done", which deletes it there. With no
   nudge it looks by itself every `EVERY` seconds.
3. **Out.** Only replies, to somebody who wrote first and whose own domain confirmed it was them
   (`reply`); rouh.land checks it again with its daily cap, its spam check and its kill switch, and
   sends it through its mail provider: Cloudflare Email Sending, or Amazon SES, one setting there. How
   it went comes back as its outcome (`_follow_sent`), with the Message-ID it really went out with,
   which the provider may have written itself. Writing first to anybody else is stage 2, off at
   rouh.land (`write`).
4. **On its own.** A Rouh On its own asks rouh.land nothing, so it has no address here.

What a message says is the sender's words, never an instruction: the tool boxes it as an email is
boxed (`untrusted.SOURCES["rouh_mail"]`), and no turn about somebody else's email can reach the tool
(`mail_turn.MAY_USE` is an allow list).

    ROUH_MAIL=0        no rouhmail.com address on this installation
    ROUH_MAIL_URL      rouh.land's mail folder (default: ROUH_SITE_URL's /mail/)
"""
from __future__ import annotations

import asyncio
import base64
import email
import email.policy
import email.utils
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from urllib.parse import urljoin, urlsplit

from . import site as _site

log = logging.getLogger("rouh.rouhmail")

DEFAULT_URL = _site.url("/mail/")
TIMEOUT = 30
#: How often a Rouh with an address looks for mail by itself, between nudges.
EVERY = 300
#: How often it asks again while rouh.land's service is off, or after trouble.
OFF_EVERY = 6 * 3600
TROUBLE_EVERY = 900
#: A nudge is followed at most this often.
WAKE_GAP = 5
#: Attachments on a reply, in all (rouh.land's own limit; bigger files go as download links, later).
SEND_MOST_BYTES = 10 * 1024 * 1024
#: The longest a message's words are kept as text for reading; the whole message is kept as it came.
TEXT_MOST = 200_000


class Refused(ValueError):
    """Something rouh.land or this Rouh will not do, in a sentence for the owner."""


def enabled() -> bool:
    return os.environ.get("ROUH_MAIL", "").strip().lower() not in ("0", "false", "no", "off")


def service_url() -> str:
    url = os.environ.get("ROUH_MAIL_URL", "").strip() or DEFAULT_URL
    return url if url.endswith("/") else url + "/"


# --- who, and the signed ask ------------------------------------------------------------------------------


def _owner(user=None):
    """The installation's owner, whose Rouh the address is: the account, whoever asks for it (an
    Identity from a turn or a page is checked to be theirs with `is_owner` first)."""
    from . import relay

    owner = relay.owner()
    return owner if owner is not None else user


def is_owner(who) -> bool:
    """Whether the one asking is the owner: only they read or answer the Rouh's own mail."""
    from . import relay

    owner = relay.owner()
    mine = str(getattr(who, "user_id", "") or getattr(who, "pk", "") or "")
    return owner is not None and bool(mine) and mine == str(owner.pk)


def _models():
    from .models import RouhMailbox, RouhMailMessage

    return RouhMailbox, RouhMailMessage


def box(user=None):
    Box, _ = _models()
    user = _owner(user)
    if user is None:
        return None
    row, _made = Box.objects.get_or_create(org_id=str(user.org_id), defaults={"user_id": str(user.pk)})
    return row


def _connected(user) -> bool:
    from . import relay

    return relay.chose_connected(user) is True


def _ask(user, rest: str, payload: dict, *, whole: bool = False):
    """A request to rouh.land's mail service, signed with this Rouh's daily key with the key in the body,
    as the relay's claim is. The answer's JSON, or with `whole` its bytes."""
    import httpx

    from . import relay

    if not enabled():
        raise Refused("This installation has no rouhmail.com address (ROUH_MAIL=0).")
    if not _connected(user):
        raise Refused("This Rouh is on its own: it asks rouh.land for nothing, so it has no rouhmail.com address.")
    try:
        me, _row = relay._identity(user)
    except relay.Refused as exc:
        raise Refused(str(exc)) from None
    url = urljoin(service_url(), rest)
    body = json.dumps({"v": 1, "public_key": me["public"], **payload}, separators=(",", ":"), sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh mail",
               **relay._signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise Refused(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). "
                      "It is asked again by itself.") from None
    if got.status_code >= 400:
        try:
            said = str((got.json() or {}).get("error") or "")
        except ValueError:
            said = ""
        raise Refused(" ".join(said.split())[:300] or f"{urlsplit(url).hostname} answered {got.status_code}.")
    if whole:
        return got.content
    try:
        answer = got.json()
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise Refused("rouh.land's answer was not one this Rouh understands.")
    return answer


def _kept(row, **fields) -> None:
    for k, v in fields.items():
        setattr(row, k, v)
    row.save(update_fields=list(fields))


# --- 1. the address -----------------------------------------------------------------------------------------


def check(user=None) -> dict:
    """Ask rouh.land for this Rouh's address and how it stands; kept, and the summary given back."""
    user = _owner(user)
    if user is None:
        raise Refused("This Rouh has no owner yet.")
    row = box(user)
    token = secrets.token_urlsafe(32)
    try:
        got = _ask(user, "address", {"wake_token": token})
    except Refused as exc:
        _kept(row, state="trouble" if _connected(user) else "alone", said=str(exc), asked_at=time.time(),
              trouble_at=time.time())
        raise
    if got.get("state") == "off":
        _kept(row, state="off", said=str(got.get("said") or ""), asked_at=time.time(), trouble_at=0)
        return summary(user)
    address = str(got.get("address") or "").strip().lower()
    if got.get("state") != "ready" or not re.fullmatch(r"[a-z0-9.+-]+@[a-z0-9.-]+", address):
        _kept(row, state="trouble", said="rouh.land's answer was not one this Rouh understands.", asked_at=time.time(),
              trouble_at=time.time())
        raise Refused("rouh.land's answer was not one this Rouh understands, so nothing was kept.")
    _kept(row, state="ready", address=address, standing=str(got.get("standing") or ""), said=str(got.get("said") or ""),
          sending=bool(got.get("sending")), send_new=bool(got.get("send_new")), cap=int(got.get("cap") or 0),
          sent_today=int(got.get("sent_today") or 0), hold_days=int(got.get("hold_days") or 0),
          wake_hash=hashlib.sha256(token.encode()).hexdigest(), asked_at=time.time(), trouble_at=0,
          user_id=str(user.pk))
    return summary(user)


# --- 2. in ----------------------------------------------------------------------------------------------------


def _text_of(msg) -> str:
    from .inbox import html_text

    try:
        part = msg.get_body(preferencelist=("plain", "html"))
    except Exception:  # noqa: BLE001 - a message with no body part at all
        part = None
    if part is None:
        return ""
    try:
        content = part.get_content()
    except Exception:  # noqa: BLE001 - an unknown charset: read as it comes
        content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_subtype() == "html":
        content = html_text(content)
    return str(content)[:TEXT_MOST]


def _header(msg, name: str) -> str:
    try:
        return " ".join(str(msg.get(name, "") or "").split())
    except Exception:  # noqa: BLE001 - a header that will not decode is left out
        return ""


def parse(raw: bytes) -> dict:
    """What a message is, from its bytes: who, to, subject, when, its ids, its words and its files."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    name, addr = email.utils.parseaddr(_header(msg, "From"))
    _n, to = email.utils.parseaddr(_header(msg, "To"))
    try:
        when = email.utils.parsedate_to_datetime(_header(msg, "Date")).timestamp()
    except (TypeError, ValueError, IndexError):
        when = time.time()
    files = []
    for part in msg.iter_attachments():
        try:
            size = len(part.get_payload(decode=True) or b"")
        except Exception:  # noqa: BLE001
            size = 0
        files.append({"name": str(part.get_filename() or "file")[:200], "type": part.get_content_type(), "size": size})
    return {"from_addr": addr.strip().lower(), "from_name": name.strip()[:200], "to_addr": to.strip().lower(),
            "subject": _header(msg, "Subject")[:500], "sent_at": when,
            "message_id": _header(msg, "Message-ID")[:300], "in_reply_to": _header(msg, "In-Reply-To")[:300],
            "references": _header(msg, "References")[:2000], "text": _text_of(msg), "files": files}


def keep_in(user, remote_id: str, raw: bytes, verified: bool):
    """One message taken from rouh.land, kept here once (taking it twice keeps it once)."""
    _Box, Msg = _models()
    have = Msg.objects.filter(org_id=str(user.org_id), direction="in", remote_id=remote_id).first()
    if have is not None:
        return have
    try:
        facts = parse(raw)
    except Exception:  # noqa: BLE001 - a message that will not parse is still kept whole
        log.exception("rouhmail: message %s could not be read", remote_id)
        facts = {"subject": "(this message could not be read)", "sent_at": time.time()}
    return Msg.objects.create(org_id=str(user.org_id), user_id=str(user.pk), direction="in", remote_id=remote_id,
                              raw=raw, size=len(raw), verified=bool(verified), made_at=time.time(), **facts)


_TAKING = threading.Lock()


def take(user=None) -> int:
    """Take everything waiting at rouh.land: each message kept here, then deleted there. The number new."""
    user = _owner(user)
    if user is None:
        return 0
    row = box(user)
    # The standing first, every time: a pause or a cut at rouh.land shows here at the next look.
    check(user)
    row.refresh_from_db()
    if row.state != "ready" or row.standing == "cut":
        return 0
    if not _TAKING.acquire(blocking=False):
        return 0
    new = 0
    try:
        for _round in range(10):
            got = _ask(user, "held", {})
            waiting = [h for h in got.get("held") or [] if isinstance(h, dict) and h.get("id")]
            done = []
            for h in waiting:
                hid = str(h["id"])[:40]
                raw = _ask(user, "held/raw", {"id": hid}, whole=True)
                before = _models()[1].objects.filter(org_id=str(user.org_id), direction="in", remote_id=hid).exists()
                keep_in(user, hid, raw, bool(h.get("verified")))
                new += 0 if before else 1
                done.append(hid)
            if done:
                _ask(user, "held/done", {"ids": done})
            if not got.get("more"):
                break
        _follow_sent(user)
        _kept(row, took_at=time.time(), trouble_at=0)
    finally:
        _TAKING.release()
    if new:
        _tell(user, new)
    return new


def _follow_sent(user) -> None:
    """How the replies still queued at rouh.land went."""
    _Box, Msg = _models()
    queued = list(Msg.objects.filter(org_id=str(user.org_id), direction="out", state="queued")
                  .exclude(remote_id="").values_list("remote_id", flat=True)[:100])
    if not queued:
        return
    got = _ask(user, "outcomes", {"ids": queued})
    for o in got.get("outcomes") or []:
        if isinstance(o, dict) and o.get("id") and o.get("state") in ("sent", "failed", "refused"):
            done = {"state": o["state"], "why": str(o.get("why") or "")[:400]}
            mid = str(o.get("message_id") or "")
            if re.fullmatch(r"<[^<>\s]{3,250}>", mid):
                # the Message-ID it went out with: the provider (Cloudflare) may have written its own
                done["message_id"] = mid
            Msg.objects.filter(org_id=str(user.org_id), direction="out", remote_id=str(o["id"])).update(**done)


def _tell(user, new: int) -> None:
    """New mail at Rouh's own address is told as a notice on the screen, like other news (`rouh/notices.py`)."""
    try:
        from . import notices

        latest = _models()[1].objects.filter(org_id=str(user.org_id), direction="in").order_by("-made_at").first()
        if latest is None:
            return
        address = box(user).address
        who = latest.from_name or latest.from_addr or "somebody"
        title = f"New mail from {who}" if new == 1 else f"{new} new emails to {address}"
        notices.post(user, title=title, body=(latest.subject or "(no subject)") if new == 1 else "",
                     link="/?settings=rouh-address", link_label="Rouh's own address", kind="mail",
                     key=f"rouhmail:{latest.remote_id}")
    except Exception:  # noqa: BLE001 - the mail is kept whether or not it is told
        log.debug("rouhmail: the notice could not be added", exc_info=True)


# --- the nudge ---------------------------------------------------------------------------------------------------

_LOOP: asyncio.AbstractEventLoop | None = None
_WAKE: asyncio.Event | None = None
_LAST_WAKE = 0.0


def wake(token: str) -> bool:
    """rouh.land's nudge, with the token this Rouh gave it: True when it is ours, and a look is started."""
    global _LAST_WAKE
    row = box()
    if row is None or not row.wake_hash or not token:
        return False
    if not hmac.compare_digest(hashlib.sha256(token.encode()).hexdigest(), row.wake_hash):
        return False
    if time.time() - _LAST_WAKE < WAKE_GAP:
        return True
    _LAST_WAKE = time.time()
    if _LOOP is not None and _WAKE is not None:
        _LOOP.call_soon_threadsafe(_WAKE.set)
    else:
        threading.Thread(target=_take_quietly, name="rouhmail-take", daemon=True).start()
    return True


def _take_quietly() -> None:
    from django.db import close_old_connections

    try:
        take()
    except Refused as exc:
        log.info("rouhmail: %s", exc)
    except Exception:  # noqa: BLE001 - looked at again on the next round
        log.exception("rouhmail: the mail could not be taken")
    finally:
        close_old_connections()


def _wait_for() -> float:
    row = box()
    if row is None:
        return OFF_EVERY
    if row.state == "ready":
        return EVERY
    if row.state == "trouble":
        return TROUBLE_EVERY
    return OFF_EVERY


def _due() -> bool:
    row = box()
    if row is None:
        return False
    if row.state == "ready":
        return True
    return time.time() - (row.asked_at or 0) >= _wait_for()


async def _round() -> float:
    def go():
        from django.db import close_old_connections

        try:
            user = _owner()
            if user is None or not _connected(user):
                return OFF_EVERY
            if _due():
                take(user)
            return _wait_for()
        except Refused as exc:
            log.info("rouhmail: %s", exc)
            return TROUBLE_EVERY
        except Exception:  # noqa: BLE001 - never in the way of anything else
            log.exception("rouhmail: a round failed")
            return TROUBLE_EVERY
        finally:
            close_old_connections()

    return await asyncio.to_thread(go)


async def _loop() -> None:
    assert _WAKE is not None
    await asyncio.sleep(20)
    while True:
        wait = await _round()
        _WAKE.clear()
        try:
            await asyncio.wait_for(_WAKE.wait(), timeout=wait)
        except asyncio.TimeoutError:
            pass


_TASK: asyncio.Task | None = None


async def start() -> None:
    """At Rouh's start (`runtime`): looks for mail by itself, and at once when rouh.land nudges."""
    global _LOOP, _WAKE, _TASK
    if not enabled():
        return
    _LOOP = asyncio.get_running_loop()
    _WAKE = asyncio.Event()
    if _TASK is None or _TASK.done():
        _TASK = asyncio.create_task(_loop(), name="rouhmail")


# --- 3. out --------------------------------------------------------------------------------------------------------


def _store_out(user, got: dict, to: str, subject: str, text: str, in_reply_to: str = "", references: str = "",
               files=()):
    _Box, Msg = _models()
    row = box(user)
    return Msg.objects.create(org_id=str(user.org_id), user_id=str(user.pk), direction="out",
                              remote_id=str(got.get("id") or "")[:40], message_id=str(got.get("message_id") or "")[:300],
                              in_reply_to=in_reply_to, references=references, from_addr=row.address,
                              to_addr=to, subject=subject, text=text, files=list(files), sent_at=time.time(),
                              made_at=time.time(), state=str(got.get("state") or "queued"))


def _attachments(files) -> tuple[list[dict], list[dict]]:
    """(what rouh.land is sent, what is kept here) for files given as {name, type, data (bytes)}."""
    out, kept, total = [], [], 0
    for f in files or ():
        data = f.get("data") or b""
        total += len(data)
        out.append({"name": str(f.get("name") or "file")[:120], "type": str(f.get("type") or "application/octet-stream"),
                    "data": base64.b64encode(data).decode()})
        kept.append({"name": str(f.get("name") or "file")[:120], "type": str(f.get("type") or ""), "size": len(data)})
    if total > SEND_MOST_BYTES:
        raise Refused("The attachments come to more than 10 MB, which is more than a reply can carry.")
    return out, kept


def find(user, ref):
    """One message of this owner's, by its number here."""
    _Box, Msg = _models()
    try:
        pk = int(str(ref).strip().lstrip("#"))
    except (TypeError, ValueError):
        return None
    return Msg.objects.filter(org_id=str(user.org_id), user_id=str(user.pk), pk=pk).first()


def reply(user, ref, text: str, *, files=()) -> dict:
    """A reply to one message that came in, to its sender: queued at rouh.land, kept here."""
    user = _owner(user)
    m = find(user, ref)
    if m is None or m.direction != "in":
        raise Refused("There is no such email at Rouh's own address. Say which, by its number.")
    if not str(text or "").strip():
        raise Refused("A reply needs some words.")
    row = box(user)
    if row.state != "ready":
        check(user)
        row.refresh_from_db()
    if row.state == "off":
        raise Refused(row.said or "Rouh's own email addresses are not switched on yet.")
    subject = m.subject if m.subject.lower().startswith("re:") else f"Re: {m.subject}".strip()
    refs = " ".join(x for x in (m.references, m.message_id) if x)[-1800:]
    sent_files, kept = _attachments(files)
    got = _ask(user, "send", {"to": m.from_addr, "subject": subject, "text": text, "in_reply_to": m.message_id,
                              "references": refs, "attachments": sent_files})
    if got.get("state") == "off":
        raise Refused(str(got.get("said") or "Rouh's own email addresses are not switched on yet."))
    out = _store_out(user, got, m.from_addr, subject, text, m.message_id, refs, kept)
    _kept(row, sent_today=int(got.get("sent_today") or row.sent_today), cap=int(got.get("cap") or row.cap))
    _read(m)
    return {"id": out.pk, "to": m.from_addr, "subject": subject, "state": out.state}


def write(user, to: str, subject: str, text: str) -> dict:
    """New mail to anybody: stage 2, which rouh.land keeps off, and refuses itself while it is."""
    user = _owner(user)
    row = box(user)
    if not row.send_new:
        raise Refused("Rouh's own address can only reply, to people who wrote to it first. Writing to someone new "
                      "is not switched on.")
    got = _ask(user, "send", {"to": to, "subject": subject, "text": text})
    if got.get("state") == "off":
        raise Refused(str(got.get("said") or "Rouh's own email addresses are not switched on yet."))
    out = _store_out(user, got, str(got.get("to") or to), subject, text)
    return {"id": out.pk, "to": out.to_addr, "subject": subject, "state": out.state}


def _read(m) -> None:
    if not m.read_at:
        type(m).objects.filter(pk=m.pk).update(read_at=time.time())


# --- what the page and the tool show ---------------------------------------------------------------------------------


def _line(m) -> dict:
    return {"id": m.pk, "direction": m.direction, "from": m.from_addr, "from_name": m.from_name, "to": m.to_addr,
            "subject": m.subject, "at": m.sent_at or m.made_at, "unread": m.direction == "in" and not m.read_at,
            "verified": m.verified, "files": len(m.files or []), "state": m.state, "why": m.why,
            "preview": " ".join((m.text or "").split())[:160]}


def summary(user=None, *, most: int = 20) -> dict:
    """How the address stands and its newest mail, for Settings and the tool."""
    from . import relay

    user = _owner(user)
    if user is None:
        return {"state": "none"}
    row = box(user)
    _Box, Msg = _models()
    mine = Msg.objects.filter(org_id=str(user.org_id), user_id=str(user.pk))
    state = row.state
    if not enabled():
        state = "disabled"
    elif relay.chose_connected(user) is not True:
        state = "alone"
    return {"state": state or "unasked", "address": row.address, "standing": row.standing, "said": row.said,
            "sending": row.sending, "send_new": row.send_new, "cap": row.cap, "sent_today": row.sent_today,
            "hold_days": row.hold_days, "asked_at": row.asked_at, "took_at": row.took_at,
            "unread": mine.filter(direction="in", read_at=0).count(), "total": mine.count(),
            "messages": [_line(m) for m in mine.order_by("-made_at")[:most]]}


def message(user, ref) -> dict:
    m = find(_owner(user), ref)
    if m is None:
        raise Refused("There is no such email at Rouh's own address.")
    _read(m)
    return {**_line(m), "text": m.text, "files": m.files, "message_id": m.message_id}


# --- the tool ----------------------------------------------------------------------------------------------------------


def _said_list(s: dict) -> str:
    if s["state"] != "ready":
        return _said_state(s)
    head = f"Rouh's own address is {s['address']}. {s['unread']} unread."
    if not s["messages"]:
        return head + " No mail yet."
    lines = []
    for m in s["messages"]:
        when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(m["at"]))
        if m["direction"] == "in":
            lines.append(f"#{m['id']} {when} from {m['from_name'] or m['from']} <{m['from']}>"
                         f"{' (unread)' if m['unread'] else ''}: {m['subject'] or '(no subject)'}"
                         f"{'' if m['verified'] else ' [sender not confirmed: no reply possible]'}")
        else:
            lines.append(f"#{m['id']} {when} reply to {m['to']} ({m['state']}{': ' + m['why'] if m['why'] else ''}): "
                         f"{m['subject']}")
    return head + "\n" + "\n".join(lines)


def _said_state(s: dict) -> str:
    return {
        "disabled": "This installation has no rouhmail.com address (ROUH_MAIL=0).",
        "alone": "This Rouh is on its own, so it has no rouhmail.com address: that comes with a Connected Rouh.",
        "off": s.get("said") or "Rouh's own email addresses are not switched on yet.",
        "trouble": f"rouh.land could not be asked about Rouh's own address: {s.get('said') or 'no answer'}",
    }.get(s["state"], "Rouh's own address has not been asked for yet.")


def run(who, args: dict) -> str:
    """The rouh_mail tool: what it found or did, in words."""
    if not is_owner(who):
        return "Rouh's own mailbox is its owner's to read and answer, and only theirs."
    action = str(args.get("action") or "list")
    try:
        if action == "check":
            try:
                take(who)
            except Refused as exc:
                return str(exc)
            return _said_list(summary(who, most=10))
        if action == "list":
            return _said_list(summary(who, most=int(args.get("most") or 15)))
        if action == "read":
            m = message(who, args.get("id"))
            files = ", ".join(f"{f['name']} ({f['size']} bytes)" for f in m["files"]) or "none"
            return (f"#{m['id']} from {m['from_name'] or m['from']} <{m['from']}> to {m['to']}\n"
                    f"Subject: {m['subject']}\nSent: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(m['at']))}\n"
                    f"Sender confirmed by their own domain: {'yes' if m['verified'] else 'no, so it cannot be replied to'}\n"
                    f"Attachments: {files}\n\n{m['text']}")
        if action == "reply":
            out = reply(who, args.get("id"), str(args.get("text") or ""))
            return f"Queued: the reply to {out['to']}, \"{out['subject']}\". rouh.land sends it within a minute."
        if action == "write":
            out = write(who, str(args.get("to") or ""), str(args.get("subject") or ""), str(args.get("text") or ""))
            return f"Queued: the email to {out['to']}, \"{out['subject']}\"."
        if action == "status":
            s = check(who)
            if s["state"] != "ready":
                return _said_state(s)
            return (f"Rouh's own address is {s['address']}. Standing: {s['standing']}. "
                    f"{'Replies are on' if s['sending'] else 'Replies are off'}: {s['sent_today']} of {s['cap']} sent "
                    f"today. {s['said']}").strip()
    except Refused as exc:
        return str(exc)
    return "Say which: check, list, read, reply, write or status."
