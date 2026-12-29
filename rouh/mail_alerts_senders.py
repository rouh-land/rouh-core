"""Whose mail a message really is, and whether it is handled at all.

The addresses in a header and the name a person would say for one, what is passed over or skipped as
junk (`not_for_rouh`, `junk_because`), and the check everything else rests on: whether Gmail itself
confirmed that a message came from the address in its From line (`gmail_confirmed`), and the two ways
it is asked (`sender_checked`, and the stricter `authenticated`). Nothing here reads a mailbox, writes
a row or asks a model: a message goes in and an answer comes out.

One of the parts of `rouh/mail_alerts.py`; `mail_alerts_handling.py` decides with it what the owner's
own instruction is and what is a case.
"""
from __future__ import annotations

import email.utils
import re

from . import rouhmail_cases

#: The label watched. The request said INBOX, and INBOX is what "new mail" is.
LABEL = "INBOX"

#: Gmail's Spam, also read: the owner's own email that Gmail put there is
#: still theirs (`MailAlerts._owners_from_spam`), and everything else in it is
#: written down as passed over, never simply missing.
SPAM = "SPAM"

#: Gmail's tabs that hold only junk, whoever sent it.
JUNK_TABS = {"CATEGORY_PROMOTIONS": "Gmail filed it under Promotions",
             "CATEGORY_SOCIAL": "Gmail filed it under Social",
             "CATEGORY_FORUMS": "Gmail filed it under Forums",
             "SPAM": "Gmail put it in Spam"}

#: A sender's own name for "nobody reads the answers": the part of the address
#: before the @, whole words.
NO_REPLY = re.compile(r"(?:^|[._+-])(?:no-?reply|do-?not-?reply|donotreply|noreply|"
                      r"mailer-daemon|postmaster|bounces?|notifications?|newsletters?|"
                      r"marketing|mailer)(?:[._+-]|$)", re.IGNORECASE)


def address_of(header: str) -> str:
    return (email.utils.parseaddr(header or "")[1] or "").strip().lower()


def addresses_in(*headers: str) -> list[str]:
    """Every address in some From, To and Cc lines, lower case, each once."""
    out: list[str] = []
    for _name, one in email.utils.getaddresses([h for h in headers if h]):
        one = (one or "").strip().lower()
        if "@" in one and one not in out:
            out.append(one)
    return out


_ON_CHANNEL = re.compile(r"\s*(?:\(\s*on\s+(?:telegram|slack)\s*\)|\bon\s+(?:telegram|slack))\s*$",
                         re.IGNORECASE)


def sender_said(header: str) -> str:
    """Who a message is from, the way a person says it: the name, or the address.

    A Telegram or Slack message carries its sender as "Irena Example (on Telegram)"
    or "Irena Example on Slack" (`telegram_guests`, `slack_listen`), which is not an
    address at all: read as one, the name was taken for the address and the comment
    for the name, and one contact's first six messages were filed as "Email from
    on Telegram". So a header with no address in it is the name, less where it came.
    """
    if "@" not in (header or "") and "<" not in (header or ""):
        name = _ON_CHANNEL.sub("", " ".join((header or "").split())).strip("\"' ")
        if name:
            return name
    name, address = email.utils.parseaddr(header or "")
    name = " ".join((name or "").split()).strip("\"' ")
    return name or address or (header or "").strip() or "somebody"


def not_for_rouh(message: dict, mailbox: str) -> str:
    """Why a message is passed over rather than handed to Rouh, or "" when it is not.

    Written down like everything else, so a message passed over is never
    simply missing from what the person can see.
    """
    labels = set(message.get("labels") or ())
    if "SPAM" in labels:
        return "Gmail put it in Spam."
    if "TRASH" in labels:
        return "It was already in the Bin."
    if "DRAFT" in labels:
        return "It is a draft, not new mail."
    if LABEL not in labels:
        return "It had already left the inbox when Rouh read it."
    mailbox = (mailbox or "").strip().lower()
    if mailbox and address_of(message.get("from", "")) == mailbox:
        return f"Sent from {mailbox} to itself, so it is not new mail."
    return ""


def junk_because(message: dict) -> str:
    """Why a message is junk and becomes no case at all, or "" when it is not.

    Petar, 30 September 2026: newsletters, marketing, bulk mail, automated
    notifications and spam are not cases. What says so here is what the
    sender's own software writes - a list's headers, bulk precedence, an
    automatic submission, a no-reply address - and Gmail's own tabs. What
    none of those catches, the case's reading does (`mail_cases`, junk).
    Never asked about somebody the owner listed as a trusted contact.
    """
    labels = set(message.get("labels") or ())
    for label, said in JUNK_TABS.items():
        if label in labels:
            return said + "."
    if (message.get("list_unsubscribe") or "").strip():
        return "It carries an unsubscribe link (List-Unsubscribe), which bulk mail does."
    if (message.get("list_id") or "").strip():
        return "It came through a mailing list (List-Id)."
    precedence = (message.get("precedence") or "").strip().lower()
    if precedence in ("bulk", "list", "junk"):
        return f"Its sender marked it as {precedence} mail (Precedence: {precedence})."
    submitted = (message.get("auto_submitted") or "").strip().lower()
    if submitted and submitted != "no":
        return f"It was sent automatically, not by a person (Auto-Submitted: {submitted})."
    local = address_of(message.get("from", "")).partition("@")[0]
    if local and NO_REPLY.search(local):
        return f"It is from {address_of(message.get('from', ''))}, an address nobody answers at."
    return ""


# --- whose mail it really is -----------------------------------------------------------

#: Gmail's own name for itself in the header it writes on arrival.
GMAIL_CHECKER = "mx.google.com"


def _checks(header: str) -> list[tuple[str, str, dict]]:
    """An Authentication-Results header as (method, result, properties).

    RFC 8601: the checker's name, then "method=result prop=value ..." clauses
    separated by semicolons, with comments in brackets that say nothing a
    program should read.
    """
    text = re.sub(r"\([^()]*\)", " ", header or "")
    out = []
    for clause in text.split(";")[1:]:
        words = clause.split()
        if not words or "=" not in words[0]:
            continue
        method, _, result = words[0].partition("=")
        props = {}
        for word in words[1:]:
            key, _, value = word.partition("=")
            if value:
                props[key.lower()] = value.strip().strip('"').lower()
        out.append((method.lower(), result.lower(), props))
    return out


def _domain(address: str) -> str:
    return (address or "").rpartition("@")[2].strip().lower()


def _aligned(found: str, domain: str) -> bool:
    """Whether a domain a check passed for is the From domain, or inside it."""
    found = (found or "").lstrip("@").rpartition("@")[2].strip(".").lower()
    # A name with no dot in it is a top-level domain, which vouches for nobody.
    return "." in found and (found == domain or found.endswith("." + domain)
                             or domain.endswith("." + found))


#: Mail services anybody can open an account at: a signature of theirs says which service sent a message,
#: never whose it is, so it never vouches for another address of the owner's (`gmail_confirmed`).
PUBLIC_MAIL = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "yahoo.com",
    "ymail.com", "icloud.com", "me.com", "mac.com", "aol.com", "proton.me", "protonmail.com", "pm.me",
    "gmx.com", "gmx.net", "gmx.de", "mail.com", "yandex.com", "yandex.ru", "zoho.com", "fastmail.com",
    "abv.bg", "mail.bg", "dir.bg", "web.de", "mail.ru", "qq.com", "163.com"})


def _google_default_key(signer: str, domain: str) -> bool:
    """Whether a DKIM signer is the key Google Workspace signs a domain's mail with until the domain sets up a
    key of its own: `<the domain, dots made dashes>.<selector>.gappssmtp.com`, such as
    example-com.20230601.gappssmtp.com for example.com. Google signs with it only for a domain its Workspace
    customer proved is theirs, so it vouches for that domain as its own key would."""
    signer = (signer or "").lstrip("@").rpartition("@")[2].strip(".").lower()
    return bool(domain) and re.fullmatch(
        re.escape(domain.replace(".", "-")) + r"\.[a-z0-9-]+\.gappssmtp\.com", signer) is not None


def gmail_confirmed(header: str, address: str, mailbox: str, own=()) -> tuple[bool, str]:
    """Whether Gmail itself confirmed a message came from the address in its From line.

    Read from the first Authentication-Results header, the one Gmail writes on
    top as the message arrives; one further down is whatever the sender put
    there. Confirmed when DMARC passed for that domain, or DKIM or SPF passed
    for it. A domain that publishes DMARC with p=none has Gmail deliver a
    forgery of an address of its rather than refuse it, and this check is
    what tells the two apart.

    Two more DKIM signatures vouch for the From address (Petar, 10 December 2026, after his own mail from
    his own Workspace address was refused as "not certain who really wrote" with dkim=pass on it): Google Workspace's
    own key for the From domain (`_google_default_key`), which is what a Workspace domain that never set up a
    key of its own signs with; and, when the From address is one of the owner's own (`own`, from
    `my_card.own_addresses`), a signature of the domain of another of their own addresses, such as their
    company's Workspace sending as their private address, which it lets only once that address is proved
    theirs. A public mail service's signature (`PUBLIC_MAIL`) never vouches for another domain.

    Mail between two addresses of the inbox's own Google Workspace may reach
    it without that header at all, because it never came in from outside;
    anything from outside always has one. So no header, from the inbox's own
    domain, is the organisation's own mail, which nobody outside can write.
    """
    domain = _domain(address)
    if not domain:
        return False, "the From line has no address"
    text = (header or "").strip()
    if not text:
        if domain == _domain(mailbox):
            return True, "sent inside the organisation's own Google Workspace"
        return False, "no check of the sender was recorded on it"
    checker = text.split(";", 1)[0].strip().lower()
    if checker != GMAIL_CHECKER:
        return False, f"the only check on it is {checker or 'unnamed'}'s, not Gmail's"
    checks = _checks(text)
    for method, result, props in checks:
        if method == "dmarc" and result == "pass" and _aligned(props.get("header.from", domain),
                                                             domain):
            return True, "DMARC passed"
    for method, result, props in checks:
        if method == "dkim" and result == "pass" and _aligned(
                props.get("header.i") or props.get("header.d") or "", domain):
            return True, f"DKIM passed for {domain}"
    for method, result, props in checks:
        if method == "spf" and result == "pass" and _aligned(props.get("smtp.mailfrom", ""),
                                                           domain):
            return True, f"SPF passed for {domain}"
    for method, result, props in checks:
        signer = props.get("header.d") or props.get("header.i") or ""
        if method == "dkim" and result == "pass" and _google_default_key(signer, domain):
            return True, f"DKIM passed with Google Workspace's own key for {domain}"
    address = (address or "").strip().lower()
    mine = [one.strip().lower() for one in own or () if one and "@" in one]
    if address in mine:
        theirs = {}
        for one in mine:
            other = _domain(one)
            if one != address and other and other != domain and other not in PUBLIC_MAIL:
                theirs.setdefault(other, one)
        for method, result, props in checks:
            signer = (props.get("header.d") or props.get("header.i") or "").lstrip("@") \
                .rpartition("@")[2].strip(".").lower()
            if method != "dkim" or result != "pass" or not signer:
                continue
            for other, one in theirs.items():
                if signer == other or signer.endswith("." + other):
                    return True, (f"DKIM passed for {other}, the domain of {one}, another of "
                                  "your own addresses")
    def one(method: str, result: str, props: dict) -> str:
        # Which domain a DKIM signature was for, so a refusal says what did pass.
        signer = (props.get("header.d") or props.get("header.i") or "").lstrip("@") \
            .rpartition("@")[2].strip(".").lower() if method == "dkim" else ""
        return f"{method}={result}" + (f" for {signer}" if signer else "")

    said = ", ".join(one(*check) for check in checks) or "nothing"
    return False, f"its check did not pass for {domain} ({said})"


def checker(message_id: str) -> str:
    """Who confirmed a message's sender, by which of Rouh's addresses it came to."""
    return "rouh.land" if rouhmail_cases.ours(message_id) else "Gmail"


def sender_checked(message: dict, address: str, mailbox: str, own=()) -> tuple[bool, str]:
    """Whether the sender is confirmed, and how: Gmail's own check, or for mail to Rouh's
    rouhmail.com address the one made as it was read (`rouhmail_cases.confirmed`)."""
    if "confirmed" in message:
        return message["confirmed"]
    return gmail_confirmed(message.get("authentication") or "", address, mailbox, own=own)


def authenticated(header: str, address: str, mailbox: str, own=()) -> bool:
    """Whether Gmail's own Authentication-Results header on the message passed it for its From address: DMARC,
    DKIM or SPF, aligned (`gmail_confirmed`). Stricter than `gmail_confirmed`, which also takes mail sent inside
    the organisation's Workspace with no header at all: here a header has to be there and say pass."""
    if not (header or "").strip():
        return False
    return gmail_confirmed(header, address, mailbox, own)[0]
