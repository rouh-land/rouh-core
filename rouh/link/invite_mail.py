"""An invite to connect two Rouhs, emailed for the person (task 189, 11 December 2026).

Petar: "there should be a toggle button 'send invite by email' and ON default, but you can toggle it
OFF in which case it gives you the link and you are responsible to sending it to the person." So
when Invite is pressed with it on, the connect link just made goes to the address the person gave,
the way every letter to somebody they share with goes: from rouh.land's own address
(`mailer.send_own`). It says who it is from, what their Rouh may do, and how to open it in a Rouh or
get one. Until 2 January 2027 it went from the Google mailbox connected here, whoever's that was.

The press is the person's yes: it is sent once, to the one address they typed, and nothing else is
sent. With no way to send it, nothing is sent and the invite says why, so the person copies the link
and sends it themselves. The link is still made either way, and is in Invites sent, "emailed to
<address>" or "link only".
"""
from __future__ import annotations

import re
import time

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


def until_said(expires_at: float | None) -> str:
    """How long the link works, in one sentence."""
    return (f"It works once, until {time.strftime('%d %B %Y', time.gmtime(expires_at)).lstrip('0')}."
            if expires_at else "It works once, with no end date.")


def letter(*, owner_name: str, rouh_name: str, link: str, can_said: str, expires_at: float | None,
           for_name: str = "") -> tuple[str, str]:
    """(subject, body), for a Rouh whose own mail service sends it; rouh.land writes its own from the facts."""
    first = owner_name.split()[0] if owner_name else "Someone"
    subject = f"Connect your Rouh with {first}'s"
    until = until_said(expires_at)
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
    from rouh import mailer, outside_links
    from rouh.config import config

    probe = link if "://" in (link or "") else "https://" + (link or "")
    if not link or outside_links.is_local(probe):
        return {"why": "This Rouh has no outside address yet, so a link would not open for them."}
    sender = mailer.sends_from(config, who.org_id)
    if not sender:
        return {"why": "This Rouh is not in a rouh.land account, which sends its emails (Anatomy, Rouh Land Account)."}
    return {"from": sender}


async def send(who, to: str, *, link: str, can_said: str, expires_at: float | None, for_name: str = "") -> str:
    """Email the invite to `to`. Returns the address it went to, or raises NotSent with why."""
    from asgiref.sync import sync_to_async

    from rouh import mailer
    from rouh import owner as _owner
    from rouh.config import config

    from . import me as _me

    to = address(to)
    can = await ready(who, link)
    if "why" in can:
        raise NotSent(can["why"])
    person = await sync_to_async(_owner.of)(who.user_id)
    me = await sync_to_async(_me.me)(str(who.org_id))
    name = (person.full_name or person.name) if person else ""
    subject, body = letter(owner_name=name, rouh_name=me.tagged, link=link, can_said=can_said,
                           expires_at=expires_at, for_name=for_name)
    facts = {"kind": "connect", "by": name or "Someone", "can": can_said, "until": until_said(expires_at),
             "for": for_name, "link": link}
    try:
        await mailer.send_own(config, mailer.Letter(to=to, subject=subject, text=body, facts=facts, who=who), who.org_id)
    except (mailer.NotSetUp, mailer.NotSent) as exc:  # the link stays, and the person is told it was not sent
        raise NotSent(str(exc)) from None
    return to
