"""This Rouh's own email address on rouhmail.com, such as anna.petrova@rouhmail.com.

Petar, 1 December 2026: "we are going with @rouhmail.com - build that". So a new Rouh needs no Google
Workspace mailbox of its own to have an address: rouh.land gives a Connected Rouh one, once its owner
has picked the name, and the Rouh keeps its mail in its own database, here.

1. **The address.** `POST <ROUH_MAIL_URL>address`, signed with the daily key the way the relay's claim
   is (`relay._signed`, PROTOCOL.md, "Rouh's own email address"). rouh.land answers the address and how
   it stands, or `{"state": "off"}` while its service is off (it is, until rouhmail.com is live), or
   `{"state": "choose"}` until the owner has picked the name before the @ (Petar, 24 December 2026: "let
   people register names they like", "No changing ever for now", and that day "Some suggestions" under the
   box: `suggestions`). `look_name` says whether a name is free as it is typed, `look_names` does for the
   suggestions, and `choose_name` asks for one, once and for good; rouh.land alone decides who gets it,
   and which names are reserved. A fresh wake token goes with every ask; only its hash is kept here (`RouhMailbox.wake_hash`).
2. **In.** Mail to the address reaches Cloudflare, whose Email Worker hands it straight to rouh.land,
   which keeps it only until this Rouh takes it (30 days at most, five before 24 December 2026; a
   sender whose mail was never collected is told, when that is safe). rouh.land nudges a Connected Rouh
   at its own phone address (`POST /api/rouhmail/wake`, with the wake token) and the Rouh takes what
   waits at once (`take`): the list, each message whole, then "done" with the SHA-256 of what this database now holds,
   and rouh.land deletes its own. Free, nothing is left there then; with the upgrade a copy that this Rouh's mail
   recovery key opens (4). A message that could not be saved whole is never said done: it goes on waiting there. With no nudge it looks by itself every `EVERY` seconds. Each message is then
   filed in its conversation in Rmail, the inbox under Work (`rouh/rmail.py`).
3. **Out.** Who Rouh may write to from here, and when, is the one set of rules its other address has
   (`rouh/mail_sends.py`; Petar, 24 December 2026: "Those same rules should apply to rmail"): the tool's
   `reply` and `write` pass `send_mail`'s gate and checks first. rouh.land then has its own: a reply to
   somebody who wrote first and whose own domain confirmed it was them, or, where it has opened that for
   this Rouh (`send_new`), new mail to anyone; with its daily cap, its limit on new people a day, its
   spam check and its kill switch. It sends through its mail provider: Cloudflare Email Sending, or
   Amazon SES, one setting there. How it went comes back as its outcome (`_follow_sent`), with the
   Message-ID it really went out with, which the provider may have written itself.
4. **A lost machine.** Free, its mail comes back only from the owner's own backup of Rouh (Petar, 24 December 2026:
   "yes, delete after receiving on free"). With the upgrade this Rouh makes a mail recovery key (`rouh/rouhmail_key.py`)
   and gives rouh.land its public half; rouh.land locks each email collected from then on to it for 90 days and cannot
   open it. The owner saves the key somewhere else (`key_text`), and `restore` brings the mail back with it on a new or
   reinstalled Rouh, with whatever still waited for the lost one.
5. **An account first.** Petar, 25 December 2026: "rmail should not be possible without rouh.land account. only connected
   rouhs can get this. if you are not born you can't requrest rmail." rouh.land gives a name only to a Rouh in an account
   (`{"state": "account"}` until then), and the page says what is missing with the button that does it (`missing`). An
   address whose Rouh is in none any more, because its owner disconnected it here (`connected` in the ask) or the account
   was deleted, goes on for 30 days and then takes no new mail until it is in one again; its name stays.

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
import unicodedata
from datetime import datetime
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
#: Mail taken is said to be here after this many bytes, so one lost answer never costs a long fetch again.
DONE_BYTES = 20 * 1024 * 1024
#: The longest a message's words are kept as text for reading; the whole message is kept as it came.
TEXT_MOST = 200_000


#: How many names rouh.land looks at in one ask (its own limit is 6).
LOOKS_AT_ONCE = 6

SAID_AWAY = "rouh.land could not be reached."
SAID_REPLIES_ONLY = ("Rouh's own address can only reply, to people who wrote to it first. rouh.land has not opened "
                     "writing to someone new for this Rouh.")
SAID_NOT_YOURS = "Rouh's own mailbox is its owner's to read and answer, and only theirs."
SAID_ACCOUNT = ("Rouh has no email address yet: one needs a rouh.land account, which is free. Its owner connects this Rouh in "
                "Settings, Connections, Rmail, and then picks the name there.")
SAID_WHICH = "Say which: check, list, read, reply, write or status."
SAID_CHOOSE = "Rouh has no email address yet: its owner picks one in Settings, Connections, Rmail. The first one is free."
#: Where the page is: the notices open it, and Stripe's page comes back to it.
PAGE = "/anatomy/connections/rouh-address"
LATE = PAGE + "/rouh-address"  # the same page: a link of its own, so that notice alone goes when the payment is made
#: The page again, while the address needs a rouh.land account: so that notice goes once it has one.
NO_ACCOUNT = f"{PAGE}?account=no"
#: The page again, for an email that could not be saved here: a link of its own, so that notice goes once it is.
NOT_KEPT = f"{PAGE}?saved=no"


class Refused(ValueError):
    """Something rouh.land or this Rouh will not do, in a sentence for the owner."""


class Away(Refused):
    """rouh.land did not answer at all. The round asks again by itself; a page that waits says so itself. `asked` is
    whether the ask may have reached it, so that what was asked for may be done."""

    asked = False


class Limit(Refused):
    """A daily limit of rouh.land's is reached: the same message may go tomorrow."""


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
    """Whether rouh.land may be asked at all: a Rouh its owner connected, or one whose address is still there after
    they disconnected it, so nothing that waits for it is lost at once."""
    from . import birth, relay

    row = birth.current(str(user.org_id))
    return relay.chose_connected(user) is True or (row is not None and bool(row.registry_id or box(user).address))


def missing(user) -> str:
    """What this Rouh lacks for an address, as it knows itself: "connect" while rouh.land does not know it (not born, or
    disconnected), "confirm" while it is registered there in no account, or ""."""
    from . import birth

    row = birth.current(str(user.org_id))
    if row is None or not row.registry_id:
        return "connect"
    return "" if birth.in_account(row) else "confirm"


def state_of(user, row) -> str:
    """How the address stands, for every page. What is missing here counts before rouh.land's last word, which may be
    from before its owner disconnected this Rouh."""
    if not enabled():
        return "disabled"
    lacks = "" if row.address else missing(user)
    if lacks == "connect" or (lacks and row.state not in ("off", "trouble")):
        return "account"
    return row.state or "unasked"


def _link(user, row, state: str) -> dict | None:
    """What the page says of the account an address needs, or None when nothing is missing: the thing to do (`need`),
    the email rouh.land would write to or has written to, its door, and for an address there is, until when it works."""
    from . import birth, landaccount, signin

    here, said = missing(user), row.account or {}
    if row.address and (row.plan or {}).get("state", "free") != "free":
        return None  # with the upgrade, and in the days after it, nothing sleeps for this
    if state != "account" and not (row.address and state != "disabled" and (here == "connect" or said.get("ok") is False)):
        return None
    born = birth.current(str(user.org_id))
    return {"need": here, "email": signin.primary(user), "asked": birth.account_asked(born),
            "door": landaccount._door(born), "until": str(said.get("until") or ""), "asleep": bool(said.get("asleep"))}


def _ask(user, rest: str, payload: dict, *, whole: bool = False, prove=None):
    """A request to rouh.land's mail service, signed with this Rouh's daily key with the key in the body,
    as the relay's claim is. The answer's JSON, or with `whole` its bytes. `prove` is a mail recovery key
    and what for ("key" or "open"): its public halves go with the ask, proved."""
    import httpx

    from . import relay

    if not enabled():
        raise Refused("This installation has no rouhmail.com address (ROUH_MAIL=0).")
    if not _connected(user):
        raise Refused(SAID_ACCOUNT)
    try:
        me, _row = relay._identity(user)
    except relay.Refused as exc:
        raise Refused(str(exc)) from None
    url = urljoin(service_url(), rest)
    if prove is not None:
        payload = {**payload, "mail_key": prove[0].proof(prove[1], me["public"])}
    body = json.dumps({"v": 1, "public_key": me["public"], **payload}, separators=(",", ":"), sort_keys=True).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh mail",
               **relay._signed(me["seed"], "POST", url, body)}
    try:
        got = httpx.post(url, content=body, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        away = Away(f"{urlsplit(url).hostname} could not be reached ({type(exc).__name__}). "
                    "It is asked again by itself.")
        away.asked = not isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
        raise away from None
    if got.status_code >= 400:
        try:
            no = got.json() or {}
        except ValueError:
            no = {}
        said = str(no.get("error") or "")
        raise (Limit if no.get("limit") is True else Refused)(" ".join(said.split())[:300] or f"{urlsplit(url).hostname} answered {got.status_code}.")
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
    lacks = missing(user)
    if lacks == "connect" and not row.address:
        # Nothing is asked for a Rouh rouh.land does not know: it could only say no.
        _kept(row, state="account", said="", account={}, asked_at=time.time(), trouble_at=0)
        return summary(user)
    token = secrets.token_urlsafe(32)
    key = _key(row)
    about = {"wake_token": token, "names": 1, "connected": lacks != "connect"}
    try:
        got = _ask(user, "address", about, prove=(key, "key") if key else None)
        if key is None and got.get("state") == "ready" and got.get("copy_days"):
            # rouh.land keeps locked copies and this Rouh has no key yet: made once, and given at once.
            got = _ask(user, "address", about, prove=(_make_key(row), "key"))
    except Refused as exc:
        _kept(row, state="trouble", said=str(exc), asked_at=time.time(), trouble_at=time.time())
        raise
    _same_account(user, lacks, got)
    if got.get("state") == "off":
        _kept(row, state="off", said=str(got.get("said") or ""), asked_at=time.time(), trouble_at=0)
        return summary(user)
    if got.get("state") == "account":
        _kept(row, state="account", address="", said="", account={}, asked_at=time.time(), trouble_at=0, user_id=str(user.pk))
        return summary(user)
    if got.get("state") == "choose":
        _kept(row, state="choose", address="", said="", account={}, asked_at=time.time(), trouble_at=0, user_id=str(user.pk))
        # Told once, the day rouh.land has addresses to give: none is made until the owner picks one.
        _notice(user, title="Pick Rouh's email address", body="Choose the name people write to Rouh at.", key="rouhmail:choose")
        return summary(user)
    before, slept = row.said if row.state == "ready" else "", (row.account or {}).get("asleep") is True
    address = str(got.get("address") or "").strip().lower()
    if got.get("state") != "ready" or not re.fullmatch(r"[a-z0-9.+-]+@[a-z0-9.-]+", address):
        _kept(row, state="trouble", said="rouh.land's answer was not one this Rouh understands.", asked_at=time.time(),
              trouble_at=time.time())
        raise Refused("rouh.land's answer was not one this Rouh understands, so nothing was kept.")
    _kept(row, state="ready", address=address, standing=str(got.get("standing") or ""), said=str(got.get("said") or ""),
          sending=bool(got.get("sending")), send_new=bool(got.get("send_new")), cap=int(got.get("cap") or 0),
          sent_today=int(got.get("sent_today") or 0), hold_days=int(got.get("hold_days") or 0),
          wake_hash=hashlib.sha256(token.encode()).hexdigest(), asked_at=time.time(), trouble_at=0,
          user_id=str(user.pk), copy_days=int(got.get("copy_days") or 0), copies=int(got.get("copies") or 0),
          copies_earlier=_lacking(user, got.get("earlier")), addresses=_addresses(got), plan=_plan(got), account=_account(got))
    _tell_late(user, row)
    _tell_account(user, row, got.get("away"), slept)
    _tell_room(user, row, got.get("away"))
    _keep_missed(user, row, got.get("missed"))
    if told(row) and row.said != before and got.get("about") != "account":
        # A warning, a pause or a switch-off, with rouh.land's reason and where to object: told once.
        _notice(user, title="About Rouh's email address", body=row.said, key=f"rouhmail:said:{hashlib.sha256(row.said.encode()).hexdigest()[:16]}")
    return summary(user)


def _addresses(got: dict) -> list:
    """Every address in rouh.land's answer, the first one first. One that answers as it did before 24 December 2026
    names only the one."""
    out = []
    for a in (got.get("addresses") if isinstance(got.get("addresses"), list) else [got]):
        name = str(a.get("address") or "").strip().lower() if isinstance(a, dict) else ""
        if re.fullmatch(r"[a-z0-9.+-]+@[a-z0-9.-]+", name):
            grows = a.get("next") if isinstance(a.get("next"), dict) else None
            out.append({"address": name, "standing": str(a.get("standing") or ""), "awake": str(a.get("awake") or "on"),
                        "said": str(a.get("said") or "")[:600], "about": str(a.get("about") or "")[:20], "sending": bool(a.get("sending")),
                        "send_new": bool(a.get("send_new")), "cap": int(a.get("cap") or 0),
                        "sent_today": int(a.get("sent_today") or 0),
                        "next": {"cap": int(grows.get("cap") or 0), "at": str(grows.get("at") or "")[:40]} if grows else None})
    return out[:10]


def _plan(got: dict) -> dict:
    plan = got.get("plan")
    return {k: v for k, v in plan.items() if k != "ask"} if isinstance(plan, dict) else {}


def _account(got: dict) -> dict:
    said = got.get("account")
    if not isinstance(said, dict):
        return {}  # an answer of rouh.land's from before it asked for one
    return {"ok": said.get("ok") is not False, "until": str(said.get("until") or "")[:40], "asleep": said.get("asleep") is True}


def _same_account(user, lacks: str, got: dict) -> None:
    """rouh.land knows whether this Rouh is in an account; when what is kept here says otherwise, it is asked after at once
    rather than in a few hours, so the page never offers what is done already."""
    from . import birth

    here = "" if got.get("state") == "choose" or _account(got).get("ok") is True else (
        "confirm" if got.get("state") == "account" or _account(got).get("ok") is False else None)
    if lacks == "connect" or here is None or here == lacks:
        return
    try:
        birth.check(str(user.org_id), force=True)
    except birth.Refused as exc:
        log.info("rouhmail: %s", exc)


#: The owner is told again when this many days are left.
ACCOUNT_AGAIN_DAYS = 7


def _tell_account(user, row, away, slept: bool = False) -> None:
    """An address needs a rouh.land account: its owner is told once when this Rouh is in none, again a week before the
    address stops taking mail, and when it has (`slept`: it had at the last look). rouh.land writes too, where it has an
    address of theirs."""
    said, away = row.account or {}, away if isinstance(away, dict) else {}
    start, end = _day(away.get("apart_from")), _day(away.get("apart_to"))
    if start and end:
        _notice(user, title="Rouh's email address works again",
                body=f"It took no mail {_between(start, end)}, while this Rouh was not connected to a rouh.land account. Whoever wrote then was told.",
                key=f"rouhmail:apart:{away['apart_to']}")
    until = _day(said.get("until"))
    if said.get("ok") is not False or not until:
        _settle(user, NO_ACCOUNT)
        return
    if said.get("asleep"):
        if not slept:
            _settle(user, NO_ACCOUNT)  # the ones that said it would
        _notice(user, title="Rouh's email address is asleep", link=NO_ACCOUNT, key=f"rouhmail:account:asleep:{said['until']}",
                body="It takes no new mail, because this Rouh is not connected to a rouh.land account. Connect it and the address works again.")
        return
    soon = (datetime.fromisoformat(said["until"]).timestamp() - time.time()) < ACCOUNT_AGAIN_DAYS * 86400
    _notice(user, title="Rouh's email address needs a rouh.land account", link=NO_ACCOUNT,
            key=f"rouhmail:account:{'soon' if soon else 'first'}:{said['until']}",
            body=f"This Rouh is not connected to one now. Connect it by {until}, or the address takes no new mail until you do.")


def _tell_late(user, row) -> None:
    """A payment that failed is told once for each time, on the screen; rouh.land's letter went to their account."""
    plan = row.plan or {}
    if plan.get("state") == "late":
        _notice(user, title="The Rmail payment did not go through", body="Everything still works. Update your card.",
                key=f"rouhmail:late:{plan.get('until')}", link=LATE)
        return
    _settle(user, LATE)  # paid, or over: nothing to do now


def _settle(user, link: str) -> None:
    """The notices that lead there have nothing to say any more, so they go from the screen."""
    from . import notices, runtime

    try:
        notices.settle_link(runtime.tenancy.current(user), kind="mail", link=link)
    except Exception:  # noqa: BLE001 - a notice left up stops nothing
        log.warning("rouhmail: a notice could not be settled", exc_info=True)


#: Days offline after which rouh.land lets a free address sleep.
SLEEP_DAYS = 90
#: The room at rouh.land is said to be filling from here, in percent.
SPACE_WARN = 80


def _tell_room(user, row, away) -> None:
    """What rouh.land holds for an upgraded Rouh nearly fills its room: said once for each size of room, because from
    then on the oldest copies simply make way for new ones. Free, only waiting mail is held, and rouh.land writes about that. And, once, what happened while this Rouh was away: its addresses slept, or mail was
    refused because what waited had filled the room (`away`)."""
    plan = row.plan or {}
    used, room = plan.get("used") or {}, int(plan.get("room") or 0)
    if room and row.copy_days and int(used.get("bytes") or 0) * 100 >= room * SPACE_WARN:
        _notice(user, title=f"The space for Rouh's mail on rouh.land is {SPACE_WARN}% full",
                body="No email is lost: your mail is on this Rouh. Once the space is full, the oldest copies on rouh.land make room.",
                key=f"rouhmail:space:{room}")
    away = away if isinstance(away, dict) else {}
    start, end = _day(away.get("slept_from")), _day(away.get("slept_to"))
    if start and end:
        _notice(user, title="Rouh's email address is awake again",
                body=f"After {SLEEP_DAYS} days offline its address stops taking mail, so it took none {_between(start, end)}. "
                     "Whoever wrote then was told.",
                key=f"rouhmail:slept:{away['slept_to']}")
    full = _day(away.get("full_at"))
    if full:
        _notice(user, title="Some mail to Rouh was refused",
                body=f"The mail waiting on rouh.land had filled its space on {full}, so new emails were refused and their "
                     "senders were told. Everything that waited is kept.", key=f"rouhmail:full:{away['full_at']}")


def _day(iso) -> str:
    try:
        at = datetime.fromisoformat(str(iso or ""))
    except ValueError:
        return ""
    return f"{at.day} {at:%B %Y}"


def _between(start: str, end: str) -> str:
    return f"on {start}" if start == end else f"from {start} to {end}"


def _size(n) -> str:
    """250 MB, 5 GB."""
    mb = int(n or 0) // 1024 ** 2
    return f"{mb // 1024} GB" if mb >= 1024 and mb % 1024 == 0 else f"{mb} MB"


# --- the plan: an optional upgrade, for email only ---------------------------------------------------------------


def _plan_answer(user, got: dict) -> dict:
    row = box(user)
    if isinstance(got.get("plan"), dict):
        _kept(row, plan=_plan(got))
    ask = got.get("ask") if isinstance(got.get("ask"), dict) else (got.get("plan") or {}).get("ask")
    if not isinstance(ask, dict):
        return {"ask": None}
    url = str(ask.get("url") or "")
    # Only rouh.land's own word for where the payment page is, and only ever a page over https.
    # (A test world's stand-in for Stripe is on this machine.)
    here = urlsplit(url)
    ok = here.scheme == "https" or here.hostname in ("127.0.0.1", "localhost")
    return {"ask": {"id": str(ask.get("id") or "")[:60], "what": str(ask.get("what") or "")[:20],
                    "state": str(ask.get("state") or "")[:20], "url": url if ok else "",
                    "said": " ".join(str(ask.get("said") or "").split())[:300]}}


def plan_look(user, ask="") -> dict:
    """The plan as rouh.land has it now and, with `ask`, how the thing asked for stands."""
    user = _owner(user)
    before = (box(user).plan or {}).get("state")
    try:
        got = _ask(user, "plan", {"ask": str(ask or "")[:60]})
        out = _plan_answer(user, got)
        account = _account(got)
        # What changed with it, such as a second address that sleeps or wakes, is in the whole answer.
        if (account and account["ok"] != ((box(user).account or {}).get("ok") is not False)) or (out["ask"] or {}).get("state") == "done" or (box(user).plan or {}).get("state") != before:
            check(user)
    except Away:
        raise Refused(SAID_AWAY) from None
    return {**out, "summary": summary(user)}


def plan_ask(user, body: dict, back: str) -> dict:
    """rouh.land's page for this Rouh's plan, at what the owner pressed: `do` is start, change, keep, card, cancel or
    withdraw. It is done there, with nobody signing in twice, because this Rouh signs for the page; no card, no payment
    and no change of a plan ever passes this Rouh. `back` is this page, where rouh.land leads back to."""
    user = _owner(user)
    try:
        got = _ask(user, "plan/ask", {"what": "open", "do": str(body.get("do") or "")[:20], "back": back})
    except Away:
        raise Refused(SAID_AWAY) from None
    out = _plan_answer(user, got)
    if out["ask"] is None:
        raise Refused("rouh.land's answer was not one this Rouh understands.")
    return out


def told(row) -> bool:
    """Whether rouh.land has something to tell the owner about their address: a warning that it may be switched
    off, a pause or a switch-off (the Rouh Mail Terms, Section 7), or that it needs a rouh.land account. That replies are
    not on yet is not that."""
    return bool(row.state == "ready" and row.said and (row.standing in ("paused", "cut") or row.sending
                                                       or (row.account or {}).get("ok") is False))


def _name_said(got: dict) -> dict:
    """rouh.land's word on a name, for the page: free, taken or refused, and why."""
    state = got.get("state")
    if state == "off":
        raise Refused(str(got.get("said") or "Rouh's own email addresses are not switched on yet."))
    if state not in ("free", "taken", "refused"):
        raise Refused("rouh.land's answer was not one this Rouh understands.")
    return {"state": state, "name": str(got.get("name") or "")[:64], "address": str(got.get("address") or "")[:200],
            "why": " ".join(str(got.get("why") or "").split())[:300],
            # The version of the Rouh Mail Terms the page shows beside the button; it goes back with the name.
            "terms": str(got.get("terms") or "")[:20]}


def look_name(user, name) -> dict:
    """Whether a name is free, as the owner types it. Nothing is asked for and nothing is kept."""
    try:
        return _name_said(_ask(_owner(user), "name/look", {"name": str(name or "")[:200]}))
    except Away:
        raise Refused(SAID_AWAY) from None


def look_names(user, names) -> dict:
    """The same for several at once, which are the suggestions: `{"looks": [one each, in the order asked]}`."""
    names = [str(n or "")[:200] for n in names][:LOOKS_AT_ONCE] if isinstance(names, list) else []
    if not names:
        raise Refused("No names to look at.")
    try:
        got = _ask(_owner(user), "name/look", {"names": names})
    except Away:
        raise Refused(SAID_AWAY) from None
    if got.get("state") == "off":
        _name_said(got)  # says that it is off
    looks = got.get("looks")
    if not isinstance(looks, list) or len(looks) != len(names) or not all(isinstance(x, dict) for x in looks):
        raise Refused("rouh.land's answer was not one this Rouh understands.")
    return {"looks": [_name_said({**x, "terms": got.get("terms")}) for x in looks]}


def _as_name(text) -> str:
    """A name somebody gave, as it could stand before the @: "Pip the Great" is pip.the.great. "" when it cannot
    (letters no address takes, too short, too long)."""
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    if re.search(r"[^\W\d_a-z]", text):
        return ""  # a letter outside a to z: half a name is not a name
    text = ".".join(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.sub(r"['\u2019]", "", text)))
    return text if 3 <= len(text) <= 30 and re.search("[a-z]", text) else ""


#: What a web address begins with that says nothing of whose it is: the next part is looked at.
_NO_NAME = {"www", "app", "my", "rouh", "assistant"}
#: Names of a machine at home or this one, which are no web address.
_NOT_WEB = ("localhost", "local", "lan", "home", "internal", "arpa", "localdomain")


def _host_name(host) -> str:
    """The name in the web address Rouh is open at: pip.rouh.is and pip.example.org give pip. "" for a bare
    number, localhost and a machine's own name at home."""
    host = str(host or "").strip().lower()
    if host.startswith("["):
        return ""
    host = host.split(":")[0].strip(".")
    parts = host.split(".")
    if len(parts) < 2 or parts[-1].isdigit():
        return ""
    from . import relay

    if parts[-1] in _NOT_WEB and not relay.on_relay_domain(host):
        return ""
    while len(parts) > 2 and parts[0] in _NO_NAME:
        parts = parts[1:]
    return "" if parts[0] in _NO_NAME else _as_name(parts[0])


def suggestions(user, host: str = "") -> dict:
    """What the page offers under the box, in the order Petar gave (24 December 2026): the nickname this person
    gave their Rouh, the name in the web address it is open at, its first name and its last. One that cannot be a
    name, or only says an earlier one again, is left out. Whoever picks
    nothing gets no address. Whether each is free is rouh.land's to say (`look_names`)."""
    from . import birth

    org = str(getattr(user, "org_id", "") or "")
    row = birth.current(org)
    born = str(row.name if row is not None else "").split()
    nick = birth.nickname(org, str(getattr(user, "user_id", "") or getattr(user, "pk", "")))
    out: dict = {}
    for name in (_as_name(nick), _host_name(host), _as_name(born[0]) if born else "", _as_name(born[-1]) if born[1:] else ""):
        if name:
            out.setdefault(re.sub(r"[.-]", "", name), name)
    return {"suggest": list(out.values())}


def choose_name(user, name, terms="") -> dict:
    """The name the owner picked, asked for, once and for good, with the version of the Rouh Mail Terms
    they were shown: rouh.land gives no address without it. `{"state": "ready", "summary"}` once rouh.land
    has given it, else how the name stands."""
    user = _owner(user)
    try:
        got = _ask(user, "name/take", {"name": str(name or "")[:200], "terms": str(terms or "")[:20]})
        if got.get("state") != "ready":
            return _name_said(got)
        # Asked for again whole, with this Rouh's wake token and key, so what is kept here is the standing answer's.
        return {"state": "ready", "summary": check(user)}
    except Away:
        # Asking for the same name again is safe: rouh.land answers that it is this Rouh's already.
        raise Refused(SAID_AWAY) from None


def _lacking(user, ids) -> int:
    """How many of the copies that open only with an earlier key are not here: mail from before this machine."""
    ids = {str(i)[:40] for i in ids or []} if isinstance(ids, list) else set()
    if not ids:
        return 0
    return len(ids) - _models()[1].objects.filter(org_id=str(user.org_id), direction="in", remote_id__in=ids).count()


def _keep_missed(user, row, got) -> None:
    """What was never collected, as rouh.land says it; new ones are told once, as a notice."""
    if not isinstance(got, dict):
        return
    newest = [{"id": int(m["id"]), **{k: str(m.get(k) or "")[:320] for k in
                                      ("from", "subject", "received_at", "gone_at", "told", "why")}}
              for m in got.get("newest") or [] if isinstance(m, dict) and str(m.get("id") or "").isdigit()][:20]
    seen = max([m.get("id", 0) for m in (row.missed or {}).get("newest") or []], default=0)
    new = sum(1 for m in newest if m["id"] > seen)
    _kept(row, missed={"total": int(got.get("total") or 0), "newest": newest})
    if not new:
        return
    one = new == 1
    _notice(user, title=f"{new} {'email' if one else 'emails'} to Rouh's own address {'was' if one else 'were'} never collected",
            body=f"Mail waits {row.hold_days} days at rouh.land and is then deleted. See who wrote.",
            key=f"rouhmail-missed:{newest[0]['id']}")


# --- the mail recovery key ----------------------------------------------------------------------------------


def _key(row):
    """This Rouh's mail recovery key; None before it has one, or when what is kept no longer opens (the
    database was moved without its own key), and then a new one is made."""
    from . import encryption
    from .rouhmail_key import BadKey, Key

    if not row.mail_key:
        return None
    try:
        return Key.read(encryption.box().open_(row.mail_key))
    except (encryption.CannotOpen, BadKey):
        log.warning("rouhmail: the mail recovery key kept here does not open, so a new one is made")
        type(row).objects.filter(pk=row.pk, mail_key=row.mail_key).update(mail_key="", key_saved_at=0)
        row.refresh_from_db()
        return None


def _make_key(row):
    """A new key, kept once: two asks at the same moment end with the same one."""
    from . import encryption
    from .rouhmail_key import Key

    type(row).objects.filter(pk=row.pk, mail_key="").update(mail_key=encryption.box().seal(Key.new().text), key_saved_at=0)
    row.refresh_from_db()
    return _key(row)


def key_text(user) -> dict:
    """The key, for its owner's own screen: to copy, and as a small file to save."""
    user = _owner(user)
    row = box(user)
    key = _key(row)
    if key is None:
        raise Refused("There is no mail recovery key: Rouh makes one once Rmail is upgraded.")
    return {"key": key.text, "file": re.sub(r"[^a-z0-9]+", "-", row.address.split("@")[0]).strip("-") + "-mail-recovery-key.txt",
            "text": f"Mail recovery key for {row.address}\n\n{key.text}\n\n"
                    "While Rmail is upgraded, rouh.land keeps a locked copy of each email this Rouh collects, for "
                    f"{((row.plan or {}).get('paid') or {}).get('copy_days') or row.copy_days or 90} days.\nOnly this key opens them. "
                    "Mail from before the upgrade is not among them.\nIf the machine Rouh runs on is lost, set Rouh up again and open Settings, Connections, Rmail,\n"
                    "and enter this key there, under If this machine is lost.\n\n"
                    "Keep it somewhere other than that machine: a password manager, or on paper.\n"}


def key_saved(user) -> dict:
    row = box(_owner(user))
    if not row.mail_key:
        raise Refused("There is no mail recovery key yet.")
    _kept(row, key_saved_at=time.time())
    return summary(user)


#: How bringing mail back stands, for the page to ask: "" (never, since Rouh started), "working", "done"
#: or "stopped". In memory: a restart in the middle only means pressing it again, which skips what is here.
_RESTORE: dict = {"state": "", "done": 0, "total": 0, "said": ""}
_RESTORING = threading.Lock()


def restore(user, typed, *, wait: bool = False) -> dict:
    """Bring back the mail rouh.land keeps locked with this key. A wrong key is refused at once; the
    fetching goes on by itself after that, and `summary` says how far it is."""
    from .rouhmail_key import BadKey, Key

    user = _owner(user)
    if user is None:
        raise Refused("This Rouh has no owner yet.")
    try:
        key = Key.read(typed)
    except BadKey as exc:
        raise Refused(str(exc)) from None
    if not _RESTORING.acquire(blocking=False):
        raise Refused("Mail is being brought back already.")
    try:
        own = _key(box(user))
        if own is not None and own.sign == key.sign and not check(user)["copies"]:
            _kept(box(user), key_saved_at=time.time())
            _RESTORE.update(state="done", done=0, total=0, said="That key is right. rouh.land keeps no mail under it.")
            _RESTORING.release()
            return summary(user)
        first = _ask(user, "copies", {}, prove=(key, "open"))
        if first.get("state") == "off":
            raise Refused(str(first.get("said") or "Rouh's own email addresses are not switched on yet."))
        _RESTORE.update(state="working", done=0, total=int(first.get("total") or 0), said="")
        t = threading.Thread(target=_restore_all, args=(user, key, first), name="rouhmail-restore", daemon=True)
        t.start()
    except BaseException:
        _RESTORING.release()
        raise
    if wait:
        t.join()
    return summary(user)


def _restore_all(user, key, page: dict) -> None:
    from django.db import close_old_connections

    _Box, Msg = _models()
    new = bad = 0
    try:
        while True:
            rows = [c for c in page.get("copies") or [] if isinstance(c, dict) and c.get("id")]
            ids = [str(c["id"])[:40] for c in rows]
            # bounded: one page of what rouh.land lists, 100 ids at most
            here = set(Msg.objects.filter(org_id=str(user.org_id), direction="in", remote_id__in=ids)
                       .values_list("remote_id", flat=True))
            for c, cid in zip(rows, ids):
                ok = cid in here or _restore_one(user, key, cid)
                new += 1 if ok and cid not in here else 0
                bad += 0 if ok else 1
                if ok and c.get("waiting"):
                    _ask(user, "copies/done", {"ids": [cid], "sums": {cid: _sum_kept(user, cid)}}, prove=(key, "open"))
                _RESTORE["done"] += 1
            if not page.get("more") or not ids:
                break
            page = _ask(user, "copies", {"after": ids[-1]}, prove=(key, "open"))
        said = (f"{new} {'email is' if new == 1 else 'emails are'} back." if new else
                "That key is right, and every email kept under it is already here." if not bad else "")
        if bad:
            said += f" {bad} could not be opened and {'was' if bad == 1 else 'were'} left out."
        said += _adopt(user, key)
        try:
            check(user)
        except Refused as exc:
            log.info("rouhmail: %s", exc)  # rouh.land is told of the key at the next look
        _RESTORE.update(state="done", said=said.strip())
    except Refused as exc:
        _RESTORE.update(state="stopped", said=f"Stopped after {_RESTORE['done']} of {_RESTORE['total']}: {exc} "
                                              "What came is kept. Bring mail back again to carry on.")
    except Exception:  # noqa: BLE001 - said on the page, and the log has it
        log.exception("rouhmail: bringing mail back stopped")
        _RESTORE.update(state="stopped", said=f"Stopped after {_RESTORE['done']} of {_RESTORE['total']} by a fault here. "
                                              "What came is kept. Bring mail back again to carry on.")
    finally:
        _RESTORING.release()
        close_old_connections()


def _restore_one(user, key, cid: str) -> bool:
    from .rouhmail_key import WontOpen

    locked = _ask(user, "copies/raw", {"id": cid}, whole=True, prove=(key, "open"))
    try:
        facts, raw = key.open(cid, locked)
    except WontOpen as exc:
        log.warning("rouhmail: a locked copy did not open (%s)", exc)
        return False
    try:
        at = datetime.fromisoformat(str(facts.get("received_at") or "")).timestamp()
    except ValueError:
        at = 0
    keep_in(user, cid, raw, facts.get("verified") is True, at=at)
    return True


def _adopt(user, key) -> str:
    """The key the owner has saved goes on being this Rouh's, so they keep one key and not two: only while
    they have not said they saved the one this Rouh made for itself."""
    from . import encryption

    row = box(user)
    mine = _key(row)
    if mine is not None and mine.sign == key.sign:
        if not row.key_saved_at:
            _kept(row, key_saved_at=time.time())
        return ""
    if mine is not None and row.key_saved_at:
        return " This Rouh keeps its own key, which you have saved too."
    _kept(row, mail_key=encryption.box().seal(key.text), key_saved_at=time.time())
    if mine is not None:
        try:
            _ask(user, "copies/forget", {}, prove=(mine, "forget"))  # nothing opens these once that key is gone
        except Refused as exc:
            log.info("rouhmail: %s", exc)
    return ""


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
    from . import rmail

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
            "references": _header(msg, "References")[:2000], "text": _text_of(msg), "files": files,
            "trackers": rmail.trackers_in(msg)}


def keep_in(user, remote_id: str, raw: bytes, verified: bool, *, at: float = 0, to: str = "", handle: bool = False):
    """One message taken from rouh.land, kept here once (taking it twice keeps it once). `at` is when it
    first came, for one brought back later; `to` the address of this Rouh's it came to, which its own header need
    not say (a copy, a list). `handle`: new mail Rouh works through by itself (`rouhmail_cases`)."""
    from django.db import transaction

    _Box, Msg = _models()
    have = Msg.objects.defer("raw").filter(org_id=str(user.org_id), direction="in", remote_id=remote_id).first()
    if have is not None and _sum_kept(user, remote_id) == hashlib.sha256(raw).hexdigest():
        return have
    try:
        facts = parse(raw)
    except Exception:  # noqa: BLE001 - a message that will not parse is still kept whole
        log.exception("rouhmail: message %s could not be read", remote_id)
        facts = {"subject": "(this message could not be read)", "sent_at": time.time()}
    if to:
        facts["to_addr"] = to.strip().lower()[:200]
    facts = _storable(facts)
    if have is not None:
        # What is here is not what rouh.land holds, so it is put right before rouh.land is told that it may go.
        log.warning("rouhmail: message %s was not kept whole, so it is kept again", remote_id)
        _kept(have, raw=raw, size=len(raw), **facts)
        return have
    # Durable: this returns only once the database has the whole message for good, because rouh.land then deletes its own.
    with transaction.atomic(durable=True):
        m = Msg.objects.create(org_id=str(user.org_id), user_id=str(user.pk), direction="in", remote_id=remote_id,
                               raw=raw, size=len(raw), verified=bool(verified), made_at=at or time.time(),
                               to_handle=handle, **facts)
    _file(m)
    return m


def _storable(v):
    """A sender may write a NUL or half a character, which PostgreSQL takes in no text: left out of what is shown, so the
    message is kept, and still there in its whole bytes (`raw`)."""
    if isinstance(v, str):
        return v.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
    if isinstance(v, list):
        return [_storable(x) for x in v]
    if isinstance(v, dict):
        return {k: _storable(x) for k, x in v.items()}
    return v


def _sum_kept(user, remote_id: str) -> str:
    """The SHA-256 of a message as this database holds it, worked out there: what rouh.land compares with its own
    before it deletes it."""
    from django.db.models import F, Func, TextField, Value

    return _models()[1].objects.filter(org_id=str(user.org_id), direction="in", remote_id=remote_id).values_list(
        Func(Func(F("raw"), function="sha256"), Value("hex"), function="encode", output_field=TextField()),
        flat=True).first() or ""


def _file(m) -> None:
    """Into its conversation in Rmail (`rouh/rmail.py`). One that cannot be filed now is still kept, and
    is filed when the page is next opened (`rmail.file_rest`)."""
    from . import rmail

    try:
        rmail.file(m)
    except Exception:  # noqa: BLE001 - the mail is kept, and its filing tried again
        log.exception("rouhmail: message %s was not filed in Rmail", m.pk)


_TAKING = threading.Lock()


def take(user=None) -> int:
    """Take everything waiting at rouh.land: each message is kept here whole, and only then said done, when rouh.land
    deletes its own. One that cannot be kept goes on waiting there and never holds up the rest. The number new."""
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
    new: list = []
    handle = _handled(user)
    not_kept: set = set()

    def done_with(sums: dict) -> None:
        said = _ask(user, "held/done", {"ids": list(sums), "sums": sums})
        not_kept.update(str(i) for i in said.get("kept") or [])

    try:
        for _round in range(50):
            got = _ask(user, "held", {})
            waiting = [h for h in got.get("held") or [] if isinstance(h, dict) and h.get("id")
                       and str(h["id"])[:40] not in not_kept]
            sums, size = {}, 0
            for h in waiting:
                hid = str(h["id"])[:40]
                raw = _ask(user, "held/raw", {"id": hid}, whole=True)
                before = _models()[1].objects.filter(org_id=str(user.org_id), direction="in", remote_id=hid).exists()
                try:
                    m = keep_in(user, hid, raw, bool(h.get("verified")), to=str(h.get("to") or ""), handle=handle)
                    sums[hid] = _sum_kept(user, hid)
                except Exception:  # noqa: BLE001 - never said done, so it is still at rouh.land; the rest go on
                    log.exception("rouhmail: message %s could not be kept, so it goes on waiting at rouh.land", hid)
                    not_kept.add(hid)
                    continue
                if not before:
                    m.raw = None  # kept already; a round may bring many
                    new.append(m)
                size += len(raw)
                if size >= DONE_BYTES:
                    done_with(sums)
                    sums, size = {}, 0
            if sums:
                done_with(sums)
            if not got.get("more") or not waiting:
                break
        _follow_sent(user)
        _kept(row, took_at=time.time(), trouble_at=0)
        if new:
            _plan_answer(user, _ask(user, "plan", {}))  # what rouh.land holds now, without what was just taken
        if not not_kept:
            _settle(user, NOT_KEPT)
    finally:
        _TAKING.release()
        for hid in not_kept:
            _notice(user, title="An email to Rouh could not be saved",
                    body="It is still waiting on rouh.land, and Rouh tries again every few minutes. If this machine's disk is "
                         "full, make room on it.", key=f"rouhmail:notkept:{hid}", link=NOT_KEPT)
    if new:
        from . import rmail

        # Quiet: a notice only for a sender the owner asked to be told about, on that sender's page in Rmail.
        rmail.tell(user, new)
    _hand_over(user)
    return len(new)


def _handled(user) -> bool:
    """Whether new mail is worked through by itself (`rouhmail_cases.handles`). A fault only leaves it to be read."""
    from . import rouhmail_cases, runtime

    try:
        return rouhmail_cases.handles(runtime.tenancy.current(user))
    except Exception:  # noqa: BLE001
        log.exception("rouhmail: whether new mail is handled could not be told")
        return False


def _hand_over(user) -> None:
    from . import rouhmail_cases

    try:
        rouhmail_cases.hand_over(user)
    except Exception:  # noqa: BLE001 - the mail is kept, and handed on at the next look
        log.exception("rouhmail: new mail could not be handed on")


def _follow_sent(user) -> None:
    """How the replies still queued at rouh.land went."""
    _Box, Msg = _models()
    queued = list(Msg.objects.filter(org_id=str(user.org_id), direction="out", state="queued")
                  .exclude(remote_id="").values_list("remote_id", flat=True)[:100])
    if not queued:
        return
    got = _ask(user, "outcomes", {"ids": queued})
    lost = []
    for o in got.get("outcomes") or []:
        if isinstance(o, dict) and o.get("id") and o.get("state") in ("sent", "failed", "refused"):
            done = {"state": o["state"], "why": str(o.get("why") or "")[:400]}
            mid = str(o.get("message_id") or "")
            if re.fullmatch(r"<[^<>\s]{3,250}>", mid):
                # the Message-ID it went out with: the provider (Cloudflare) may have written its own
                done["message_id"] = mid
            Msg.objects.filter(org_id=str(user.org_id), direction="out", remote_id=str(o["id"])).update(**done)
            if o["state"] != "sent":
                lost.append(str(o["id"]))
    if lost:
        from . import rmail, rouhmail_cases

        rmail.not_sent(user, lost)
        try:
            rouhmail_cases.lost(user, lost)
        except Exception:  # noqa: BLE001 - Rmail shows it all the same
            log.exception("rouhmail: an email that did not go could not be told")


def _notice(user, *, title: str, body: str, key: str, link: str = "", link_label: str = "Rmail settings") -> None:
    """A notice to the owner that opens its page in Settings, or the conversation in Rmail. The mail is kept whether or not it is told, so a fault
    here stops nothing, but it is logged: until 24 December 2026 every one failed, silently."""
    try:
        from . import notices, runtime

        notices.post(runtime.tenancy.current(user), title=title, body=body, link=link or PAGE,
                     link_label=link_label, kind="mail", key=key)
    except Exception:  # noqa: BLE001
        log.warning("rouhmail: a notice could not be added", exc_info=True)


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
               files=(), sender: str = ""):
    _Box, Msg = _models()
    m = Msg.objects.create(org_id=str(user.org_id), user_id=str(user.pk), direction="out",
                           remote_id=str(got.get("id") or "")[:40], message_id=str(got.get("message_id") or "")[:300],
                           in_reply_to=in_reply_to, references=references, from_addr=sender or box(user).address,
                           to_addr=to, subject=subject, text=text, files=list(files), sent_at=time.time(),
                           made_at=time.time(), state=str(got.get("state") or "queued"))
    _file(m)
    return m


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
    return Msg.objects.filter(org_id=str(user.org_id), user_id=str(user.pk), pk=pk).defer("raw").first()


def _ready(user):
    """The owner's box when mail can go from it; `Refused` with why when it cannot."""
    row = box(user)
    if row.state != "ready":
        check(user)
        row.refresh_from_db()
    if row.state == "off":
        raise Refused(row.said or "Rouh's own email addresses are not switched on yet.")
    if row.state in ("choose", "account"):
        raise Refused(SAID_CHOOSE if row.state == "choose" else SAID_ACCOUNT)
    return row


def _from(row, m) -> str:
    """The address a reply goes from: the one of this Rouh's that the message came to, or its first."""
    return m.to_addr if any(a.get("address") == m.to_addr for a in row.addresses or []) else row.address


def _answered(user, ref):
    m = find(user, ref)
    if m is None or m.direction != "in":
        raise Refused("There is no such email at Rouh's own address. Say which, by its number.")
    return m


def _re(subject: str) -> str:
    return subject if subject.lower().startswith("re:") else f"Re: {subject}".strip()


def prepare(user, args: dict) -> dict:
    """Who a reply or a new email would go to, its subject and the address it goes from, for the checks
    every email of Rouh's passes first (`tools._held_before_sending`). `id` is the message answered, or None."""
    user = _owner(user)
    if not str(args.get("text") or "").strip():
        raise Refused("There is nothing to send: write the message first.")
    if str(args.get("action")) == "reply":
        m = _answered(user, args.get("id"))
        return {"id": m.pk, "to": m.from_addr, "subject": _re(m.subject), "from": _from(_ready(user), m)}
    to = str(args.get("to") or "").strip()
    if not to:
        raise Refused("Say who it goes to.")
    return {"id": None, "to": to, "subject": str(args.get("subject") or "").strip(), "from": _may_write(user).address}


def _may_write(user):
    """The box when rouh.land lets this Rouh write to somebody who has not written first. It is asked
    again before a no: it may have been opened since the last look."""
    row = _ready(user)
    if not row.send_new:
        check(user)
        row.refresh_from_db()
    if not row.send_new:
        raise Refused(row.said if row.said and not row.sending else SAID_REPLIES_ONLY)
    return row


def _send(user, row, to: str, subject: str, text: str, files, answering=None) -> dict:
    """Queued at rouh.land and kept here, signed as Rouh's mail from its other address is."""
    from . import outside_links, runtime, signatures
    from .google_api.signature import with_signature

    signature = signatures.for_mail(runtime.tenancy.current(user), answering=answering is not None)
    try:
        text = outside_links.guard(text, strict=False)
    except outside_links.LocalAddress as exc:
        raise Refused(str(exc)) from None
    text = with_signature(text, "", signature)[0]
    sent_files, kept = _attachments(files)
    thread = {}
    if answering is not None:
        thread = {"in_reply_to": answering.message_id,
                  "references": " ".join(x for x in (answering.references, answering.message_id) if x)[-1800:]}
    sender = _from(row, answering) if answering is not None else row.address
    got = _ask(user, "send", {"from": sender, "to": to, "subject": subject, "text": text, "attachments": sent_files, **thread})
    if got.get("state") == "off":
        raise Refused(str(got.get("said") or "Rouh's own email addresses are not switched on yet."))
    out = _store_out(user, got, str(got.get("to") or to), subject, text, thread.get("in_reply_to", ""),
                     thread.get("references", ""), kept, sender)
    sent, cap = int(got.get("sent_today") or 0), int(got.get("cap") or 0)
    if sent:
        _count_sent(row, sender, sent, cap)
    return {"id": out.pk, "to": out.to_addr, "subject": subject, "state": out.state}


def _count_sent(row, sender: str, sent: int, cap: int) -> None:
    """The one just sent, in the counts the page shows, until rouh.land's next answer."""
    addresses, before = [dict(a) for a in row.addresses or []], 0
    for a in addresses:
        if a.get("address") == sender:
            before, a["sent_today"], a["cap"] = a.get("sent_today") or 0, sent, cap or a.get("cap")
    plan = dict(row.plan or {})
    if isinstance(plan.get("used"), dict):
        plan["used"] = {**plan["used"], "replies": int(plan["used"].get("replies") or 0) + max(0, sent - before)}
    first = {"sent_today": sent, "cap": cap or row.cap} if sender == row.address else {}
    _kept(row, addresses=addresses, plan=plan, **first)


def reply(user, ref, text: str, *, files=()) -> dict:
    """A reply to one message that came in, to its sender: queued at rouh.land, kept here."""
    user = _owner(user)
    m = _answered(user, ref)
    if not str(text or "").strip():
        raise Refused("A reply needs some words.")
    out = _send(user, _ready(user), m.from_addr, _re(m.subject), text, files, m)
    _read(m)
    return out


def write(user, to: str, subject: str, text: str, *, files=()) -> dict:
    """New mail to one person, where rouh.land has opened that for this Rouh (`send_new`); rouh.land
    checks it again, with its daily cap and its limit on new people."""
    user = _owner(user)
    return _send(user, _may_write(user), to, subject, text, files)


def _read(m) -> None:
    if not m.read_at:
        type(m).objects.filter(pk=m.pk).update(read_at=time.time())


# --- what the page and the tool show ---------------------------------------------------------------------------------


def _line(m) -> dict:
    return {"id": m.pk, "direction": m.direction, "from": m.from_addr, "from_name": m.from_name, "to": m.to_addr,
            "subject": m.subject, "at": m.sent_at or m.made_at, "unread": m.direction == "in" and not m.read_at,
            "verified": m.verified, "files": len(m.files or []), "state": m.state, "why": m.why,
            "preview": " ".join((m.text or "").split())[:160]}


def _all(row) -> list:
    """Every address, from the last answer; from before 24 December 2026 there is only the one in the row itself."""
    if row.addresses or not row.address:
        return row.addresses or []
    return _addresses({k: getattr(row, k) for k in ("address", "standing", "said", "sending", "send_new", "cap", "sent_today")})


def _backup_at() -> float:
    """When the owner's own copy of the whole Rouh, mail included, last went off this machine; 0 without one."""
    from . import offsite

    try:
        return float((offsite.status().get("last_good") or {}).get("ts") or 0) if offsite.set_up() else 0.0
    except Exception:  # noqa: BLE001 - what cannot be read is not promised
        return 0.0


def summary(user=None, *, most: int = 20, host: str | None = None) -> dict:
    """How the address stands and its newest mail, for Settings and the tool. With `host`, the web address the
    page is open at, a Rouh with no address yet has its `suggestions` too."""
    who = user
    user = _owner(user)
    if user is None:
        return {"state": "none"}
    row = box(user)
    _Box, Msg = _models()
    mine = Msg.objects.filter(org_id=str(user.org_id), user_id=str(user.pk)).defer("raw")
    from .models import RmailThread

    # Whoever the owner keeps out in Rmail is kept out of here, and of what Rouh is told, too.
    kept_out = RmailThread.objects.filter(org_id=str(user.org_id), user_id=str(user.pk), box="out")
    mine = mine.exclude(thread_id__in=kept_out.values("pk"))
    newest = list(mine.order_by("-made_at")[:most])
    waits = set(RmailThread.objects.filter(pk__in={m.thread_id for m in newest}, box="people").values_list("pk", flat=True))
    state = state_of(user, row)
    return {"state": state, "link": _link(user, row, state), "address": row.address, "standing": row.standing, "said": row.said, "told": told(row),
            "sending": row.sending, "send_new": row.send_new, "cap": row.cap, "sent_today": row.sent_today,
            "hold_days": row.hold_days, "asked_at": row.asked_at, "took_at": row.took_at,
            "copy_days": row.copy_days, "copies": row.copies, "copies_earlier": row.copies_earlier,
            "has_key": bool(row.mail_key), "key_saved_at": row.key_saved_at, "missed": row.missed or {},
            "backup_at": _backup_at(), "restore": dict(_RESTORE), "addresses": _all(row), "plan": row.plan or None,
            **(suggestions(who, host) if host is not None and state == "choose" else {}),
            "unread": mine.filter(direction="in", read_at=0).count(), "total": mine.count(),
            "messages": [{**_line(m), "waits": m.thread_id in waits} for m in newest]}


def message(user, ref) -> dict:
    m = find(_owner(user), ref)
    if m is None:
        raise Refused("There is no such email at Rouh's own address.")
    _read(m)
    return {**_line(m), "text": m.text, "files": m.files, "message_id": m.message_id}


# --- the tool ----------------------------------------------------------------------------------------------------------


def _said_addresses(s: dict) -> str:
    all_ = s["addresses"]
    if len(all_) < 2:
        return f"Rouh's own address is {s['address']}."
    return "Rouh's own addresses are " + ", ".join(
        a["address"] + {"receives": " (receives only, the upgrade is over)", "asleep": " (asleep, the upgrade is over)"}.get(a["awake"], "")
        for a in all_) + "."


def _said_plan(s: dict) -> str:
    """The plan and its limits, in words, for a chat. Never bought or ended from one: that is the owner's press."""
    p = s["plan"]
    if not p:
        return ""
    lim, used = p["limits"], p["used"]
    # An answer of rouh.land's from before 24 December 2026's smaller free plan has the copies alone.
    room = p.get("room") or lim["copy_bytes"]
    held = used.get("bytes", used["copy_bytes"])
    keeps = f", with locked copies kept {lim['copy_days']} days" if lim["copy_days"] else ""
    now = {"free": "Rmail is free", "grace": "Rmail is free again, the upgrade is over", "included": "The upgrade is included with this Rouh",
           "paid": f"Upgraded, renews {p['period_end'][:10]}", "ending": f"Upgraded until {p['period_end'][:10]}, then free",
           "late": f"Upgraded, but the last payment failed: it works until {p['until'][:10]}, then it is free"}.get(p["state"], "")
    said = (f" {now}. Limits: {used['addresses']} of {lim['addresses']} addresses, {used['replies']} replies in the last 24 hours (up to "
            f"{lim['replies']} a day once an address has earned it), {used.get('emails', 0)} emails held on rouh.land, {held * 100 // room}% of "
            f"{_size(room)}{keeps}. The mail itself is on this Rouh, with no limit from rouh.land.")
    if p.get("sleep_days"):
        said += f" After {p['sleep_days']} days offline the address takes no mail until this Rouh is back; its name stays."
    if p.get("can_buy"):
        up = p["paid"]
        said += (f" The optional upgrade: {up['addresses']} addresses, up to {up['replies']} replies a day, {_size(up.get('held_bytes') or up['copy_bytes'])} "
                 f"of waiting mail, a locked copy of each email that comes after the upgrade kept {up['copy_days']} days, never asleep, for {p['prices']['month'] / 100:g} euros a month or {p['prices']['year'] / 100:g} a year, VAT included; its owner "
                 "presses Upgrade in Settings, Connections, Rmail.")
    return said


def _said_list(s: dict) -> str:
    if s["state"] != "ready":
        return _said_state(s)
    head = f"{_said_addresses(s)} {s['unread']} unread."
    if not s["messages"]:
        return head + " No mail yet."
    lines = []
    for m in s["messages"]:
        when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(m["at"]))
        if m["direction"] == "in":
            lines.append(f"#{m['id']} {when} from {m['from_name'] or m['from']} <{m['from']}>"
                         f"{' (unread)' if m['unread'] else ''}: {m['subject'] or '(no subject)'}"
                         f"{'' if m['verified'] else ' [sender not confirmed' + ('' if s['send_new'] else ': no reply possible') + ']'}"
                         f"{' [somebody new: the owner has not let them in yet, in Rmail]' if m['waits'] else ''}")
        else:
            lines.append(f"#{m['id']} {when} sent to {m['to']} ({m['state']}{': ' + m['why'] if m['why'] else ''}): "
                         f"{m['subject']}")
    return head + "\n" + "\n".join(lines)


def _said_safe(s: dict) -> str:
    """The waiting time, the locked copies and what was missed, in words. Never the key itself: it is
    shown on the owner's screen only."""
    said = f"Mail waits {s['hold_days']} days at rouh.land while this Rouh is away."
    if not s["copy_days"]:
        said += (" rouh.land deletes each email once this Rouh has it, so if this machine is lost, mail that is not in the "
                 "owner's own backup of Rouh (Settings, Meta, Copy off this machine) is lost too; the upgrade keeps locked copies.")
    if s["copy_days"] or s["copies"]:
        said += (f" rouh.land keeps {s['copies']} locked copies of collected mail"
                 f"{', ' + str(s['copy_days']) + ' days each' if s['copy_days'] else ' from the upgrade, for the days after it'}; the mail "
                 "recovery key that opens them is in Settings, Connections, Rmail, and its owner "
                 f"{'has saved it' if s['key_saved_at'] else 'has not said they saved it yet'}.")
    if s["copies_earlier"]:
        said += (f" {s['copies_earlier']} of them are from before this machine and come back with the earlier key: "
                 "Bring mail back, in the same place.")
    total = (s["missed"] or {}).get("total")
    if total:
        said += f" {total} emails were never collected in time and are deleted; the same place lists who wrote them."
    return said


def _said_sending(s: dict) -> str:
    if not s["sending"]:
        return "Sending is off"
    return ("Replies and new mail to anyone are on" if s["send_new"] else
            "Replies are on, to people who wrote first; writing to someone new is not open for this Rouh")


def _said_state(s: dict) -> str:
    return {
        "disabled": "This installation has no rouhmail.com address (ROUH_MAIL=0).",
        "account": SAID_ACCOUNT,
        "choose": SAID_CHOOSE,
        "off": s.get("said") or "Rouh's own email addresses are not switched on yet.",
        "trouble": f"rouh.land could not be asked about Rouh's own address: {s.get('said') or 'no answer'}",
    }.get(s["state"], "Rouh's own address has not been asked for yet.")


def run(who, args: dict) -> str:
    """The rouh_mail tool's reads: what it found, in words. Its sends go through `send_mail`'s own checks
    first (`tools._send_from_rouhmail`), so they are not here."""
    if not is_owner(who):
        return SAID_NOT_YOURS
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
                    f"Sender confirmed by their own domain: {'yes' if m['verified'] else 'no, so it may be forged'}\n"
                    f"Attachments: {files}\n\n{m['text']}")
        if action == "status":
            s = check(who)
            if s["state"] != "ready":
                return _said_state(s)
            return (f"{_said_addresses(s)} Standing: {s['standing']}. "
                    f"{_said_sending(s)}: {s['sent_today']} of {s['cap']} sent "
                    f"today. {s['said'] + ' ' if s['said'] else ''}{_said_safe(s)}{_said_plan(s)}").strip()
    except Refused as exc:
        return str(exc)
    return SAID_WHICH
