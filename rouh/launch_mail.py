"""Letters to rouh.land, taken out of creator@rouhmail.com and handed to the launch room, whole.

Petar, 25 December 2026: "we will not be forwarding emails to bigbongo. they need to go to you, creator@rouhmail.com and
they should be extracted from there to the database", and that day: "let's just treat email as a form submission". So the
addresses rouh.land publishes (`PUBLISHED`) deliver to the Creator Rouh's own mailbox, which keeps every original
(`RouhMailMessage.raw`, `rouh/rouhmail.py`). Every minute (`launch_room.tick`) what is new there and was written to one of
them, or answers one of our letters (creator+<token>@), goes to rouh.land signed (`POST /launch/mail`), where it is filed as
a form message is: sorted, given a number, an answer prepared for Petar to send (rouh-land ``launch/desk.py``).

- **Never twice.** `upto` is the last message looked at; rouh.land files one Message-ID once besides.
- **Never lost.** A letter that could not be handed over stops the line, and is tried again the next minute; the original is in
  the mailbox either way. After `TRIES` it is told about, once, and passed so that it does not hold up the rest.
- **Never answered twice.** Rouh works through other mail to this address by itself (`rouhmail_cases`); support mail is left out
  there (`is_support`), because it goes to the launch room.
- **Never silent.** Every `SAY` seconds rouh.land is told that the taking goes on. When it hears nothing for 45 minutes it opens
  an item by itself, "Mail to our addresses is not being filed".

Only on the Rouh that makes Rouh's releases; on every other Rouh `is_support` is always False.
"""
from __future__ import annotations

import base64
import email
import email.policy
import email.utils
import logging
import re
import time

log = logging.getLogger("rouh.launch_mail")

PUBLISHED = ("hello@rouh.land", "privacy@rouh.land", "legal@rouh.land", "support@rouh.land", "security@rouh.land",
             "press@rouh.land", "abuse@rouh.is", "security@rouh.is")
TOKEN = re.compile(r"\+[0-9a-f]{16}@rouhmail\.com(?![\w-]|\.\w)", re.I)
#: The headers that say where a letter was sent and what passed it on.
HEADS = ("To", "Cc", "Delivered-To", "X-Forwarded-To", "X-Forwarded-For", "X-Original-To", "Envelope-To")
AT_ONCE = 40
TRIES = 10
SAY = 600.0
#: Larger than this a letter goes without its files, which stay in the mailbox.
MOST = 12 * 1024 * 1024
#: The mailbox itself must have been looked at this recently, or the taking is not "going on".
FRESH = 25 * 60.0


def ours(headers) -> bool:
    """Whether a letter with these headers was written to a published address, or answers one of our letters."""
    said = " ".join(str(v) for h in HEADS for v in (headers.get_all(h) or [])).lower()
    return any(re.search(rf"(?<![\w.+-]){re.escape(a)}(?![\w-]|\.\w)", said) for a in PUBLISHED) or bool(TOKEN.search(said))


#: Mail about our own accounts, which also comes to hello@rouh.land: codes and sign-in notices from the companies we use. Petar's
#: chat, 25 December 2026: it is never filed as support. The first filter is Gmail's, at p@rouh.land; this is the second.
#: A sender that is a machine is left out whoever it belongs to: a sign-in code is never read by a model or shown as support.
ACCOUNT = re.compile(r"^(?:[^@]*(?:no|do-?not)[._-]?reply[^@]*@.*|(?:appleid|developer|msa|account|accounts|security|notifications?|billing)(?:[+_.-][^@]*)?"
                     r"@(?:[\w-]+\.)*(?:apple|microsoft|microsoftonline|azure|google|cloudflare|github|stripe|postmarkapp)\.com)$", re.I)


#: A subject that carries a sign-in or confirmation code itself. Somebody writing that a code never came names no code.
CODE = re.compile(r"\b(?:code|passcode|pin)\b\D{0,20}\b\d{4,8}\b|\b\d{4,8}\b.{0,30}\b(?:code|passcode|pin)\b", re.I)


def is_account(raw) -> bool:
    """Whether a letter is a company's own machine writing about an account of ours, or carries a code."""
    try:
        m = email.message_from_bytes(bytes(raw)[:200_000], policy=email.policy.default)
        sender = email.utils.parseaddr(str(m.get("From") or ""))[1]
        # What rouh.land put on top: it came to rouh.is, where no account of ours is. A report there is often a machine's.
        if str(m.get("Delivered-To") or "").strip().lower() in ("abuse@rouh.is", "security@rouh.is"):
            return False
        subject = str(m.get("Subject") or "")
        return bool(ACCOUNT.match(sender)) or bool(CODE.search(subject)) and not re.match(r"\s*(?:\[[^\]]*\]\s*)?(?:re|fwd?)\s*:", subject, re.I)
    except Exception:  # noqa: BLE001 - one that cannot be read is filed, so that it is seen
        return False


def is_support(raw) -> bool:
    from . import base_patches

    if not raw or not base_patches.known_to_make_releases():
        return False
    try:
        return ours(email.message_from_bytes(bytes(raw)[:200_000], policy=email.policy.default))
    except Exception:  # noqa: BLE001 - a letter that cannot be read is not left out of Rouh's other handling
        return False


def _lighter(raw: bytes) -> bytes:
    """The same letter without its files: its headers and its words, with a line saying where the files are."""
    m = email.message_from_bytes(raw, policy=email.policy.default)
    part = m.get_body(preferencelist=("plain", "html"))
    out = email.message.EmailMessage()
    for k in ("Return-Path", "From", "Subject", "Message-ID", "In-Reply-To", "References", "Date", "Auto-Submitted", "Precedence", *HEADS):
        for v in m.get_all(k) or []:
            try:
                out[k] = str(v)
            except ValueError:
                pass        # a second one of a header that may stand once
    out.set_content((part.get_content() if part is not None else "")[:200_000] + "\n\n[Its files are too large for here. They are in creator@rouhmail.com.]")
    # The check of its sender goes as it was written: decoded and folded again, an envelope address in it could read
    # like a result (`rouhmail_cases.top_check`).
    checked = "".join(f"{k}: {v}\r\n" for k, v in m.raw_items() if k.lower() == "authentication-results")
    return checked.encode("ascii", "surrogateescape") + out.as_bytes()


def _hand(raw: bytes) -> dict:
    from . import launch_room

    raw = raw if len(raw) <= MOST else _lighter(raw)
    return launch_room.ask("mail", _path="mail", raw=base64.b64encode(raw).decode())


def extract(st: dict, now: float | None = None) -> dict:
    """One look. Changes and returns `st`, the launch room's kept state: mail_upto, mail_tries, mail_said. Sync."""
    from . import launch_room, rouhmail
    from .models import RouhMailMessage

    now = time.time() if now is None else now
    user = rouhmail._owner()
    row = rouhmail.box(user) if user is not None else None
    if row is None or row.state != "ready":
        return st
    q = RouhMailMessage.objects.filter(org_id=str(user.org_id), direction="in")
    if "mail_upto" not in st:
        st["mail_upto"] = q.order_by("-pk").values_list("pk", flat=True).first() or 0      # what came before is not support
    n = 0
    for pk in list(q.filter(pk__gt=st["mail_upto"]).order_by("pk").values_list("pk", flat=True)[:AT_ONCE]):
        raw = bytes(q.filter(pk=pk).values_list("raw", flat=True).first() or b"")
        if is_support(raw) and not is_account(raw):
            try:
                _hand(raw)
                n += 1
            except launch_room.Refused as exc:
                tries = int(st.get("mail_tries") or 0) + 1
                log.warning("launch mail: letter %s was not filed (try %s): %s", pk, tries, exc)
                if tries < TRIES:
                    st["mail_tries"] = tries
                    break       # in order, and again in a minute
                try:
                    launch_room.ask("raise", key=f"mail-stuck:{pk}", area="support", level=1, title=f"Letter #{pk} in creator@rouhmail.com could not be filed",
                                    what=f"Tried {tries} times. The original is in the mailbox, #{pk}. rouh.land said: {exc}")
                except launch_room.Refused:
                    st["mail_tries"] = tries - 1    # rouh.land does not answer at all: nothing is passed over
                    break
        st["mail_upto"], st["mail_tries"] = pk, 0
    if n or now - float(st.get("mail_said") or 0) >= SAY:
        fresh = now - float(row.took_at or 0) < FRESH
        try:
            launch_room.ask("source", key="mailbox", ok=fresh, said="taken out of creator@ every minute" if fresh else
                            f"creator@'s own mail was last fetched {int((now - float(row.took_at or 0)) / 60)} minutes ago")
            st["mail_said"] = now
        except launch_room.Refused as exc:
            log.warning("launch mail: rouh.land did not hear that mail is taken: %s", exc)
    if n:
        log.info("launch mail: %s letters filed", n)
    return st


__all__ = ["PUBLISHED", "extract", "is_support", "ours"]
