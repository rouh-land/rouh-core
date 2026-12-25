"""Mail to Rouh's own rouhmail.com address, worked through by itself, by the code that works through its Google inbox.

Petar, 24 December 2026, told that mail to creator@rouhmail.com was answered only when he asked: "so why don't
you fix the other two issues. terms and handling mail?" So there is no second mail handling here. A new message
taken from rouh.land (`rouhmail.take`) is written on the same list as a new Gmail message
(`mail_alerts.AlertStore.keep`) under an id of its own, `rouhmail:<number>`, and from there on it is that code:
the owner's own confirmed mail is their instruction, a trusted contact's is a case held to their grants, a
stranger's is left for the owner, unread by a model and unanswered (`mail_alerts`, `mail_cases`, MAIL.md D36).

What is here is only what differs:

- **`CaseBox`**: the address's mail with the calls that code makes of a Gmail mailbox (`MailAlerts.box` picks by
  the id). An answer goes from the address the message came to, in its thread, through rouh.land.
- **`confirmed`**: who wrote is read here again from the receiving server's own check, strictly, and rouh.land
  must say the same. An address nobody confirmed is never a known person: it waits for the owner or is left alone.
- **`pass_over`**: what is never handled: mail from Rouh's own addresses (so the two never answer each other),
  automatic mail, newsletters and bounces, whoever they are from, mail that went to the Google inbox too, and a
  sender the owner keeps out.
- **`too_many`**: a sender answered `ANSWERS_AN_HOUR` times within the hour waits for the owner, in case a
  machine that does not say so is answering back.
- **Held answers.** One that a daily limit stops, or that finds rouh.land away, is kept whole ("held" in the
  outbox), told, and sent by itself when there is room (`mail_outbox.release`). One that could not go at all is
  told too (`lost`).

**On** only for the owner of the Creator Rouh (`switches.CREATOR_OWN`, SWITCH), and only while new mail is handled
at all (`MailAlert.enabled`). Only mail that comes in while it is on is handled (`RouhMailMessage.to_handle`):
what was there before, and mail brought back with the recovery key, never is.
"""
from __future__ import annotations

import asyncio
import email
import email.parser
import email.policy
import email.utils
import html
import logging
import re
import time

from .google_api.common import GoogleSaidNo

log = logging.getLogger("rouh.rouhmail_cases")

PREFIX = "rouhmail:"
SWITCH = "rouhmail_handling"
#: Who writes the check on the sender, on top of the message, as it is received.
CHECKER = "mx.cloudflare.net"
#: Messages handed on in one look; the rest at the next.
MOST_AT_ONCE = 20
ANSWERS_AN_HOUR = 5


class Held(GoogleSaidNo):
    """The answer did not go now and may later: a daily limit, or rouh.land away."""


def ours(ident) -> bool:
    return str(ident or "").startswith(PREFIX)


def number(ident) -> int:
    text = str(ident or "").removeprefix(PREFIX).lstrip("#")
    return int(text) if text.isdigit() and len(text) < 18 else 0


def link(thread_id) -> str:
    return f"/rmail/t/{number(thread_id)}"


def handles(who) -> bool:
    """Whether new mail to the address is worked through by itself, for this person."""
    from . import rouhmail, switches
    from .models import MailAlert

    if not (rouhmail.enabled() and rouhmail.is_owner(who) and switches.on_for(SWITCH, who)):
        return False
    switches.register(SWITCH, switches.CREATOR_OWN[SWITCH], org_id=str(who.org_id))  # there to be turned off, in Mutations
    return MailAlert.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), enabled=True).exists()


# --- who wrote ------------------------------------------------------------------------------------------------

_COMMENT = re.compile(r'\([^()";\\]*\)')
#: A plain envelope address the server had to put in quotes, for its "=" (Gmail writes one so on all it forwards,
#: `ana+caf_=creator=rouhmail.com@example.org`): one word, with nothing in it that could end the quotes or a result.
_QUOTED = re.compile(r"""(?<= )smtp\.mailfrom="[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+"(?= |;|$)""")
_WORD = re.compile(r'([a-z][a-z0-9.-]*)=([^\s();"\\]*)')
_DOMAIN = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+")


def checks(header: str) -> list[tuple[str, str, dict]] | None:
    """The receiving server's check as (method, result, properties), or None when it is not its own or holds
    anything it never writes. The sender's envelope address is quoted in it, and can be made to read like a
    result (`"a; dmarc=pass"@example.com`), so a header that is not wholly of the known shape says nothing. One plain
    address in quotes (`_QUOTED`) is of it, once, and is dropped unread: it confirms nobody itself, and the other
    results stand. rouh.land reads the header by the same rules (`rouhmail/service.py`, `_checks`)."""
    text = " ".join(str(header or "").split()).lower()
    text = re.sub(r'(?<= )smtp\.remote-ip="[0-9a-f:.]+"(?= |;|$)', "", text)
    text = _COMMENT.sub(" ", text)
    text, quoted = _QUOTED.subn("smtp.mailfrom=", text)
    if quoted > 1 or re.search(r'[()"\\]', text):
        return None
    server, *clauses = [c.strip() for c in text.split(";")]
    if server != CHECKER:
        return None
    out = []
    for clause in filter(None, clauses):
        words = [_WORD.fullmatch(w) for w in clause.split()]
        if not all(words):
            return None
        out.append((words[0].group(1), words[0].group(2), {w.group(1): w.group(2) for w in words[1:]}))
    return out if sum(1 for method, _r, _p in out if method == "dmarc") <= 1 else None


def top_check(msg) -> str:
    """The topmost check, the one the receiving server wrote, as it was written. Never `msg.get`, which decodes
    `=?us-ascii?q?...?=` wherever it stands, so an envelope address could turn into quotes, spaces and results."""
    return next((str(v) for k, v in msg.raw_items() if k.lower() == "authentication-results"), "")


def confirmed(raw: bytes, address: str) -> tuple[bool, str]:
    """Whether the sender's own domain confirmed that the one address in the From line wrote this, and how."""
    from .mail_alerts import _aligned, _domain, _google_default_key

    msg = email.message_from_bytes(bytes(raw or b""), policy=email.policy.default)
    froms = msg.get_all("From") or []
    names = email.utils.getaddresses([str(f) for f in froms])
    domain = _domain(address)
    if len(froms) != 1 or len(names) != 1 or not domain or names[0][1].strip().lower() != address:
        return False, "its From line does not name one address"
    found = checks(top_check(msg))
    if found is None:
        return False, "the check of its sender could not be read"

    def of(props: dict, *keys) -> str:
        got = next((props[k] for k in keys if props.get(k)), "").rpartition("@")[2]
        return got if _DOMAIN.fullmatch(got) else ""

    for method, result, props in found:
        if method == "dmarc" and result == "pass" and _aligned(of(props, "header.from"), domain):
            return True, "DMARC passed"
    for method, result, props in found:
        signer = of(props, "header.d", "header.i")
        if method == "dkim" and result == "pass" and (_aligned(signer, domain) or _google_default_key(signer, domain)):
            return True, f"DKIM passed for {domain}"
    for method, result, props in found:
        if method == "spf" and result == "pass" and _aligned(of(props, "smtp.mailfrom"), domain):
            return True, f"SPF passed for {domain}"
    return False, f"its check did not pass for {domain} (" + (", ".join(f"{m}={r}" for m, r, _p in found) or "nothing") + ")"


def came_to(who, ident) -> str:
    """The address of Rouh's a message came to."""
    from .models import RouhMailMessage

    return (RouhMailMessage.objects.filter(pk=number(ident), org_id=str(who.org_id), user_id=str(who.user_id))
            .values_list("to_addr", flat=True).first()) or "Rouh's own address"


# --- what is never handled --------------------------------------------------------------------------------------


def _own_addresses(who) -> set[str]:
    from . import inboxes, rouhmail
    from .models import MailAlert

    row = rouhmail.box()
    mailbox = MailAlert.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id)).values_list("mailbox", flat=True).first()
    found = [a["address"] for a in rouhmail._all(row)] if row is not None else []
    return {str(a).strip().lower() for a in (*found, inboxes.rouh_address(who), mailbox) if a}


def _plain(address: str) -> str:
    """An address without its +tag, which comes to the same mailbox."""
    local, _, domain = str(address or "").strip().lower().partition("@")
    return f"{local.split('+')[0]}@{domain}" if domain else ""


def from_rouh(who, address: str) -> bool:
    """Whether an address is one of Rouh's own two: mail between them is never answered."""
    return bool(address) and _plain(address) in _own_addresses(who)


def pass_over(who, message: dict, *, known: bool) -> str:
    """Why a message to the address is not handled at all, or "". `known`: it is from somebody Rouh would answer, the
    owner or a trusted contact. Automatic mail of anybody else's goes on, to be told where Rouh tells such mail (a
    payment that failed) and passed over there."""
    from .mail_alerts import addresses_in, junk_because
    from .models import MailAlert, RmailThread

    automatic = junk_because(message) or ("It was sent automatically, not by a person." if message.get("automatic") else "")
    if automatic and known:
        return f"{automatic} Rouh never answers automatic mail."
    other = (MailAlert.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), enabled=True)
             .values_list("mailbox", flat=True).first() or "").strip().lower()
    if other and other in {_plain(a) for a in addresses_in(message.get("to", ""), message.get("cc", ""))}:
        return f"It went to {other} too, and Rouh handles it there, once."
    if RmailThread.objects.filter(pk=number(message.get("thread_id")), org_id=str(who.org_id), user_id=str(who.user_id),
                                  box="out").exists():
        return "You keep this sender out in Rmail."
    return ""


def too_many(who, address: str) -> str:
    """Why this one waits for the owner: Rouh answered the sender so often within the hour that it may be two
    machines answering each other; or ""."""
    from .models import MailOutbox

    n = MailOutbox.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), channel="email", to=address,
                                  message_id__startswith=PREFIX, sent_at__gte=time.time() - 3600).count()
    return (f"Rouh answered {address} {n} times in the last hour, so this one waits for you, in case a machine is "
            "answering.") if n >= ANSWERS_AN_HOUR else ""


def let_in(who, message: dict) -> None:
    """A trusted contact, and the owner themselves, need no letting in at Rmail's door as well."""
    from . import rmail
    from .models import RmailThread

    t = RmailThread.objects.filter(pk=number(message.get("thread_id")), org_id=str(who.org_id), user_id=str(who.user_id)) \
        .select_related("sender").first()
    if t is not None and t.sender.confirmed and not t.sender.verdict:
        rmail.decide(who, t.sender_id, verdict="yes")


# --- the mailbox, as the mail code calls it ------------------------------------------------------------------------


def _with_the_time(who, sender: str, said: str) -> str:
    """rouh.land's "tomorrow" as a time, on the owner's clock: it counts the last 24 hours, so there is room again a
    day after the oldest email it still counts went. Left as it is when that is not told by what went from here."""
    from . import clock, rouhmail
    from .models import RouhMailMessage

    cap = next((int(a.get("cap") or 0) for a in rouhmail._all(rouhmail.box()) if a.get("address") == sender), 0)
    sent = list(RouhMailMessage.objects.filter(
        org_id=str(who.org_id), user_id=str(who.user_id), direction="out", from_addr=sender, made_at__gte=time.time() - 86400)
        .exclude(state="refused").order_by("-made_at").values_list("made_at", flat=True)[:cap]) if cap else []
    if not cap or len(sent) < cap:
        return said
    at = clock.moment(sent[-1] + 86400)
    return said.replace("can send again tomorrow", f"can send again on {at:%A} at about {at:%H:%M}")


def _said_from(m) -> str:
    """The From line as the mail code reads it: the name in quotes, so nothing in it is ever read as the address."""
    name = re.sub(r'["\\<>]', "", m.from_name or "").strip()
    return f'"{name}" <{m.from_addr}>' if name else m.from_addr


_MACHINE_HEADERS = ("X-Autoreply", "X-Autorespond", "X-Auto-Reply", "X-Failed-Recipients")


class CaseBox:
    """The address's mail, with the calls `mail_alerts`, `mail_cases` and `mail_outbox` make of `google_api.Gmail`."""

    def __init__(self, who) -> None:
        self.who = who

    def _mine(self):
        from .models import RouhMailMessage

        return RouhMailMessage.objects.filter(org_id=str(self.who.org_id), user_id=str(self.who.user_id))

    def _one(self, ident, *, raw: bool = False):
        q = self._mine() if raw else self._mine().defer("raw")
        m = q.filter(pk=number(ident)).first()
        if m is None:
            raise GoogleSaidNo("There is no such email at Rouh's own address.", 404)
        return m

    async def message(self, ident) -> dict:
        return await asyncio.to_thread(self._message, ident)

    def _message(self, ident) -> dict:
        from .mail_alerts import LABEL

        m = self._one(ident, raw=True)
        msg = email.message_from_bytes(bytes(m.raw or b""), policy=email.policy.default)

        def head(name: str) -> str:
            from .rouhmail import _header

            return _header(msg, name)

        sure, how = confirmed(m.raw, m.from_addr) if m.direction == "in" else (False, "Rouh wrote it")
        if sure and not m.verified:
            sure, how = False, "rouh.land did not confirm its sender"
        return {
            "id": f"{PREFIX}{m.pk}", "thread_id": f"{PREFIX}{m.thread_id}" if m.thread_id else "",
            "from": _said_from(m),
            "to": head("To") or m.to_addr, "cc": head("Cc"), "reply_to": head("Reply-To"),
            "subject": m.subject or "(no subject)", "date": head("Date"), "at": m.sent_at or m.made_at,
            "labels": [LABEL] + ([] if m.read_at else ["UNREAD"]), "unread": not m.read_at, "body": m.text or "", "html": "",
            "attachments": [{**f, "part": str(i)} for i, f in enumerate(m.files or [])],
            "calendar": [{"part": "", "name": "", "data": str(p.get_content()), "attachment_id": ""}
                         for p in msg.walk() if p.get_content_type() == "text/calendar"][:4],
            "list_unsubscribe": head("List-Unsubscribe"), "list_id": head("List-Id"), "precedence": head("Precedence"),
            "auto_submitted": head("Auto-Submitted"), "failed_recipients": head("X-Failed-Recipients"),
            "list_unsubscribe_post": head("List-Unsubscribe-Post"), "authentication": head("Authentication-Results"),
            #: Mail a machine wrote though none of the headers above say so: a report, or an automatic answer.
            "automatic": msg.get_content_type() == "multipart/report" or any(msg.get(h) for h in _MACHINE_HEADERS)
            or head("Precedence").lower() in ("auto_reply", "auto-reply") or head("Return-Path") == "<>",
            #: Who wrote, already checked (`mail_alerts.sender_checked`), and the address of Rouh's it came to.
            "confirmed": (sure, how), "mailbox": m.to_addr}

    async def attachment(self, ident, part) -> dict:
        from . import rmail

        def read():
            m = self._one(ident)
            try:
                name, data = rmail.attachment(self.who, m.pk, part)
            except rmail.Refused as exc:
                raise GoogleSaidNo(str(exc), 404) from None
            kind = next((f.get("type") for i, f in enumerate(m.files or []) if str(i) == str(part)), "")
            return {"name": name, "type": kind or "application/octet-stream", "size": len(data), "data": data, "part": str(part)}

        return await asyncio.to_thread(read)

    async def calendar_text(self, _ident, one: dict) -> str:
        return str(one.get("data") or "")

    async def thread_sent(self, thread_id) -> list[str]:
        return await asyncio.to_thread(lambda: [f"{PREFIX}{pk}" for pk in self._mine().filter(
            direction="out", thread_id=number(thread_id)).order_by("made_at", "pk").values_list("pk", flat=True)[:500]])

    async def modify(self, ident, *, add=(), remove=()) -> dict:
        if "SPAM" in add:
            raise GoogleSaidNo("Rmail has no Spam folder")
        if "UNREAD" in remove:
            await asyncio.to_thread(lambda: self._mine().filter(pk=number(ident), read_at=0).update(read_at=time.time()))
        return {"id": str(ident), "labels": []}

    async def modify_thread(self, thread_id, *, add=(), remove=()) -> dict:
        """Out of the inbox, in Gmail's words: Rmail has it under the seen ones."""
        from . import rmail

        if "INBOX" in remove:
            try:
                await asyncio.to_thread(rmail.act, self.who, [number(thread_id)], "seen")
            except rmail.Refused as exc:
                raise GoogleSaidNo(str(exc), 404) from None
            await rmail.moved(self.who)
        return {"id": str(thread_id)}

    async def send(self, to: str, _subject: str, body: str, *, reply_to_message_id: str = "", attachments=None) -> dict:
        """The answer to a message, to its sender, from the address it came to."""
        from . import rouhmail

        def go():
            m = self._one(reply_to_message_id)
            if m.direction != "in" or m.from_addr != str(to or "").strip().lower():
                raise GoogleSaidNo("An answer from Rouh's own address goes only to whoever wrote.")
            try:
                out = rouhmail.reply(self.who, m.pk, body, files=attachments or ())
            except rouhmail.Limit as exc:
                raise Held(_with_the_time(self.who, m.to_addr, str(exc))) from None
            except rouhmail.Away as exc:
                if exc.asked:
                    raise RuntimeError(str(exc)) from None  # it may have gone: never sent twice
                raise Held(str(exc)) from None
            except rouhmail.Refused as exc:
                raise GoogleSaidNo(str(exc)) from None
            return {"id": f"{PREFIX}{out['id']}", "to": out["to"], "subject": out["subject"],
                    "thread_id": f"{PREFIX}{m.thread_id}"}

        return await asyncio.to_thread(go)

    def went_already(self, reply_to: str, text: str) -> str:
        """The id of an answer with these words that is in the thread already, or ""."""
        m = self._one(reply_to)
        words = " ".join(text.split())
        for one in self._mine().filter(direction="out", in_reply_to=m.message_id, thread_id=m.thread_id) \
                .exclude(state__in=("failed", "refused")).defer("raw").order_by("-pk")[:20]:
            if words and " ".join(one.text.split()).startswith(words):
                return f"{PREFIX}{one.pk}"
        return ""


def _links(raw: bytes) -> list[str]:
    """The addresses a message's page links to, which its words as text leave out: a "Confirm" button's."""
    try:
        part = email.message_from_bytes(raw, policy=email.policy.default).get_body(preferencelist=("html",))
        found = re.findall(r"""href\s*=\s*["'](https?://[^"'\s]+)""", str(part.get_content()), re.I) if part is not None else []
    except Exception:  # noqa: BLE001 - the words are still told
        return []
    return list(dict.fromkeys(html.unescape(one) for one in found))[:20]


def sent_to(who, address: str, *, days: int, most: int = 5) -> list[str]:
    """The newest messages sent to one plus address of Rouh's (creator+service@), each whole with its links: what a
    service wrote to an address a night signed up with (`nightly_feature.read_mail`). `to_addr` is without the tag, so
    the tag is read from the message's own headers. Looks at rouh.land first, so a code just sent is here."""
    from django.db.models import BinaryField, F, Func, Value

    from . import rouhmail
    from .models import RouhMailMessage

    if not rouhmail.is_owner(who):
        return []
    try:
        rouhmail.take()
    except Exception as exc:  # noqa: BLE001 - what is here already is still read
        log.warning("rouhmail: new mail could not be fetched for a sign-up address: %s", exc)
    mine = RouhMailMessage.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), direction="in",
                                          made_at__gte=time.time() - days * 86400)
    heads = mine.order_by("-made_at", "-pk").values_list(
        "pk", Func(F("raw"), Value(1), Value(32768), function="substr", output_field=BinaryField()))[:300]
    parser, wanted = email.parser.BytesHeaderParser(policy=email.policy.default), address.strip().lower()
    out: list[str] = []
    for pk, head in heads:
        msg = parser.parsebytes(bytes(head or b""))
        lines = [str(v) for name in ("To", "Cc", "Delivered-To") for v in msg.get_all(name) or []]
        if wanted not in {a.strip().lower() for _n, a in email.utils.getaddresses(lines)}:
            continue
        m = mine.get(pk=pk)
        links = _links(bytes(m.raw or b""))
        out.append(f"From: {_said_from(m)}\nTo: {address}\nDate: {rouhmail._header(msg, 'Date')}\nSubject: {m.subject}\n\n"
                   + (m.text or "")[:4000] + ("\n\nLinks in it:\n" + "\n".join(links) if links else ""))
        if len(out) >= most:
            break
    return out


def waiting_in(who, thread_ids) -> dict[int, list[dict]]:
    """The answers that wait to go, by the conversation of Rmail they belong in, as it draws a message."""
    from .models import MailOutbox

    out: dict[int, list[dict]] = {}
    # bounded: only what a daily limit holds, in the conversations open on the page
    rows = list(MailOutbox.objects.filter(user_id=str(who["user_id"]), org_id=str(who["org_id"]), state="held", channel="email",
                                          case__thread_id__in=[f"{PREFIX}{t}" for t in thread_ids])
                .select_related("case").order_by("claimed_at")[:50])
    for r in rows:
        out.setdefault(number(r.case.thread_id), []).append(
            {"id": f"held-{r.id}", "out": True, "rouh": True, "from": "", "name": "Rouh", "to": r.to, "at": r.claimed_at,
             "text": r.text, "quoted": "", "confirmed": True, "trackers": 0, "state": "held", "why": r.error,
             "files": [{"part": i, "name": f.get("name"), "size": f.get("size") or 0, "kind": "other"}
                       for i, f in enumerate(r.files or [])]})
    return out


def by_itself(who, message_ids) -> set[int]:
    """Of these messages, the answers Rouh sent by itself, not the owner on Rmail's page."""
    from .models import MailOutbox

    ids = [f"{PREFIX}{i}" for i in message_ids]
    # bounded: the messages open on one page of Rmail
    return {number(i) for i in MailOutbox.objects.filter(user_id=str(who["user_id"]), org_id=str(who["org_id"]), message_id__in=ids)
            .values_list("message_id", flat=True)} if ids else set()


# --- handing it on --------------------------------------------------------------------------------------------------


def _alerts():
    from . import runtime

    return runtime.mail_alerts


def hand_over(user) -> int:
    """Every message still to be handled onto the new-mail list, once; how many. From the mail's own thread, after
    each look at rouh.land, so one a restart cut off is handed on at the next."""
    from . import rouhmail, runtime
    from .mail_alerts import WAITING, excerpt, sender_said
    from .models import RouhMailMessage

    user = rouhmail._owner(user)
    q = RouhMailMessage.objects.filter(org_id=str(user.org_id), user_id=str(user.pk), direction="in", to_handle=True)
    if not q.exists():
        return 0
    who, alerts = runtime.tenancy.current(user), _alerts()
    if alerts is None or not handles(who):
        q.update(to_handle=False)  # switched off since: nothing is kept to be answered later
        return 0
    from . import launch_mail

    # Letters to rouh.land's own addresses are the launch room's to answer, on the Creator Rouh (`rouh/launch_mail.py`).
    for pk, raw in list(q.values_list("pk", "raw").order_by("made_at", "pk")[:MOST_AT_ONCE]):
        if launch_mail.is_support(raw):
            RouhMailMessage.objects.filter(pk=pk).update(to_handle=False)
    rows = list(q.defer("raw").order_by("made_at", "pk")[:MOST_AT_ONCE])
    for m in rows:
        alerts.store.keep(who.user_id, who.org_id, f"{PREFIX}{m.pk}", sender=sender_said(_said_from(m)), subject=m.subject or "",
                          stage=WAITING, address=m.from_addr, snippet=excerpt(m.text or ""),
                          thread_id=f"{PREFIX}{m.thread_id}" if m.thread_id else "")
        RouhMailMessage.objects.filter(pk=m.pk).update(to_handle=False)
    if rouhmail._LOOP is not None and alerts.converse is not None:
        rouhmail._LOOP.call_soon_threadsafe(alerts.handle_soon, who)
    return len(rows)


def _case_link(case) -> str:
    # Of its own, so it stays when the case's other notes are settled (`notices.settled`).
    return f"/mail/case/{case.key}#outgoing"


def _tell(who, title: str, body: str, key: str, link_: str, label: str) -> None:
    from . import rouhmail

    rouhmail._notice(rouhmail._owner(who), title=title, body=body, key=key, link=link_, link_label=label)


def _in_chat(case, text: str) -> None:
    """The same words in the conversation the email was read in, where its answer is looked for first."""
    from . import runtime

    try:
        if case.chat_id:
            runtime.memory.add_notice(case.chat_id, text)
    except Exception:  # noqa: BLE001 - it is told on the screen and on the case all the same
        log.exception("rouhmail: case %s's conversation could not be told", case.id)


def tell_held(who, case, row, why: str) -> None:
    name = case.sender_name or case.sender
    start = " ".join(row.text.split())
    start = start if len(start) <= 120 else start[:119].rsplit(" ", 1)[0] + "…"
    _in_chat(case, f'{name} does not have my answer yet: "{start}" {why.rstrip(".")}. It is kept, and goes by itself when it can.')
    _tell(who, f"Rouh's answer to {case.sender_name or case.sender} waits", f"{why.rstrip('.')}. It is kept, and goes by itself "
          "when it can.", f"rouhmail:held:{row.id}", _case_link(case), "Open it")


def tell_failed(who, case, row, why: str) -> None:
    _in_chat(case, f"The answer to {case.sender_name or case.sender} did not go: {why.rstrip('.')}.")
    _tell(who, f"Rouh's answer to {case.sender_name or case.sender} did not go", f"{why.rstrip('.')}.",
          f"rouhmail:not-gone:{case.id}:{row.kind}:{row.attempt}", _case_link(case), "Open it")


def tell_went(case) -> None:
    _in_chat(case, f"The answer that waited has gone to {case.sender_name or case.sender}.")


async def went(who, case) -> None:
    from . import notices

    await notices.settled(who, kind="mail", link=_case_link(case))


def lost(user, remote_ids) -> None:
    """Answers rouh.land took and could not deliver: said on their case, and told."""
    from . import rouhmail, runtime
    from .mail_cases import CaseStore
    from .models import MailOutbox, RouhMailMessage

    user = rouhmail._owner(user)
    who = runtime.tenancy.current(user)
    for m in RouhMailMessage.objects.filter(org_id=str(user.org_id), user_id=str(user.pk), direction="out",
                                            remote_id__in=remote_ids).defer("raw")[:100]:
        why = "It bounced back" if m.why.startswith("bounced") else m.why or "It could not be delivered"
        row = MailOutbox.objects.filter(user_id=who.user_id, org_id=who.org_id, message_id=f"{PREFIX}{m.pk}") \
            .select_related("case").first()
        if row is None or row.case is None:
            _tell(who, f"Rouh's email to {m.to_addr} did not go", f"{why.rstrip('.')}.", f"rouhmail:lost:{m.pk}",
                  f"/rmail/t/{m.thread_id}", "Rmail")
            continue
        MailOutbox.objects.filter(pk=row.pk).update(state="failed", error=why[:600])
        CaseStore().event(who.user_id, who.org_id, row.case_id, row.case.stage, f"The answer did not arrive: {why}"[:4000])
        tell_failed(who, row.case, row, why)


__all__ = ["by_itself", "CaseBox", "Held", "PREFIX", "SWITCH", "checks", "confirmed", "from_rouh", "hand_over", "handles",
           "let_in", "link", "lost", "number", "ours", "pass_over", "tell_failed", "tell_held", "tell_went", "too_many", "top_check",
           "waiting_in", "went"]
