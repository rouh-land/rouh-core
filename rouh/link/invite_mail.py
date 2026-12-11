"""An invite emailed from the person's own mail (task 189, 11 December 2026).

Petar: "there should be a toggle button 'send invite by email' and ON default, but you can toggle it
OFF in which case it gives you the link and you are responsible to sending it to the person." So
when Invite is pressed with it on, the connect link just made goes to the address the person gave,
from their own connected Google account, so it reads as theirs and its answers come to them. It says
who it is from, what their Rouh may do, and how to open it in a Rouh or get one.

The press is the person's yes: it is sent once, to the one address they typed, and nothing else is
sent. With no Google account that may send mail, nothing is sent and the invite says why, so the
person copies the link and sends it themselves. The link is still made either way, and is in
Invites sent, "emailed to <address>" or "link only".
"""
from __future__ import annotations

import logging
import re
import time

log = logging.getLogger("rouh.link")

SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
EMAIL = re.compile(r"^[^@\s<>,;\"']{1,64}@[^@\s<>,;\"']{1,253}\.[a-z]{2,}$", re.I)
GET_ONE = "https://rouh.land"


class NotSent(Exception):
    """Why the invite could not be emailed, in plain words for the person."""


def address(text: str) -> str:
    """One email address, or NotSent."""
    t = str(text or "").strip()
    if not EMAIL.match(t):
        raise NotSent("That is not one email address.")
    return t


def letter(*, owner_name: str, rouh_name: str, link: str, can_said: str, expires_at: float | None,
           for_name: str = "") -> tuple[str, str]:
    """(subject, body). Plain text, in the person's name as the sender, never signed for them."""
    first = owner_name.split()[0] if owner_name else "Someone"
    subject = f"Connect your Rouh with {first}'s"
    until = (f"It works once, until {time.strftime('%d %B %Y', time.gmtime(expires_at)).lstrip('0')}."
             if expires_at else "It works once, with no end date.")
    only = f"It is made for your Rouh, {for_name}, and no other.\n\n" if for_name else ""
    body = (
        f"{owner_name or first} invites your Rouh to connect with theirs, {rouh_name}, so the two can work "
        "on things together live.\n\n"
        f"What your Rouh may do with {first}'s: {can_said}.\n\n"
        f"{only}"
        "To connect, open this link on the computer where your Rouh runs, or paste it on your Rouh's Live "
        "page, under Bring a link someone sent you:\n\n"
        f"{link}\n\n"
        f"{until}\n\n"
        f"No Rouh yet? Get one at {GET_ONE}, then open the link.\n\n"
        f"Sent from {first}'s Rouh, at {first}'s request.\n"
    )
    return subject, body


async def ready(who, link: str) -> dict:
    """Whether an invite could be emailed now: ``{"from": the address it goes from}``, or ``{"why": ...}``.
    Live says it before Invite is pressed, and `send` asks it again."""
    from asgiref.sync import sync_to_async

    return await sync_to_async(ready_now)(who, link)


def ready_now(who, link: str) -> dict:
    """`ready`, on a thread already: Live's whole reading runs on one (`web/link._state_now`)."""
    from rouh import outside_links, runtime

    probe = link if "://" in (link or "") else "https://" + (link or "")
    if not link or outside_links.is_local(probe):
        return {"why": "This Rouh has no outside address yet, so a link would not open for them."}
    if runtime.google_store is None or runtime.google_auth is None:
        return {"why": "Google is not set up on this Rouh, so it cannot send mail for you."}
    held = runtime.google_store.connection(who.user_id, who.org_id)
    if held is None or not held.google_email:
        return {"why": "No Google account is connected to send it from (Settings, Connections)."}
    if held.scopes and SEND_SCOPE not in held.scopes:
        return {"why": "Your connected Google account may not send mail yet (Settings, Connections)."}
    return {"from": held.google_email, "held": held}


async def send(who, to: str, *, link: str, can_said: str, expires_at: float | None, for_name: str = "") -> str:
    """Email the invite from the person's own Google account to `to`. Returns the address it went to,
    or raises NotSent with why."""
    from asgiref.sync import sync_to_async

    from rouh import owner as _owner
    from rouh import runtime
    from rouh.config import config
    from rouh.google_api import Gmail, GoogleClients

    from . import me as _me

    to = address(to)
    can = await ready(who, link)
    if "why" in can:
        raise NotSent(can["why"])
    held = can["held"]
    person = await sync_to_async(_owner.of)(who.user_id)
    me = await sync_to_async(_me.me)(str(who.org_id))
    subject, body = letter(owner_name=(person.full_name or person.name) if person else "",
                           rouh_name=me.tagged, link=link, can_said=can_said, expires_at=expires_at,
                           for_name=for_name)
    try:
        sent = await Gmail(GoogleClients(runtime.google_auth, config), who).send(to, subject, body, signed=False)
    except Exception as exc:  # noqa: BLE001 - the link stays, and the person is told it was not sent
        log.warning("an invite could not be emailed through Google: %s", type(exc).__name__)
        raise NotSent(f"Google did not send it ({type(exc).__name__}).") from None
    try:
        runtime.google_audit.wrote("send_mail", to, f"a Rouh Link connect invite, pressed on Live - message id "
                                   f"{(sent or {}).get('id') or 'unknown'}",
                                   user_id=who.user_id, org_id=who.org_id, account=held.google_email)
    except Exception:  # noqa: BLE001 - the record of writes never stops a send that happened
        log.exception("an emailed invite could not be written into the record of Google writes")
    return to
