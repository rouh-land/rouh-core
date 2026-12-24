"""One set of rules for who Rouh emails, and when, whichever of its own addresses it writes from.

Rouh has two addresses of its own: its Google inbox (`send_mail`) and its rouhmail.com address
(`rouh_mail`, reply and write; `rouh/rouhmail.py`). Until 24 December 2026 every rule - the permission
gate, the heartbeat's and the jobs' limits, the checks before an email goes - named `send_mail` alone.
Petar, that day: "don't we have rules of. who should be emailed with rouh's email? Those same rules
should apply to rmail".

So a rule is written once, about `send_mail`, and this file says which calls it is about:

- `as_send` turns a call that sends from the rouhmail.com address into the `send_mail` call it amounts
  to, with the arguments the rules read. The gate (`tools.ToolRegistry.call`), the heartbeat
  (`heartbeat.check`), the jobs (`job_gateway.covered_by_rule`) and what the owner's own words cover
  (`his_word.held`) all ask it. Any other call comes back as it was.
- `Box` is the rouhmail.com mail in the shape of `google_api.Gmail`'s reads, so the looks made before
  an email goes (`sent_twice`, `newest_first`) are the same code over either address.
- `for_tool` says what those checks answer in the words of the tool that was called.

The checks themselves are `tools._held_before_sending`, called by both tools. What rouh.land adds for a
rouhmail.com address (its daily cap, its spam check, one recipient) comes on top and loosens nothing.
"""
from __future__ import annotations

import asyncio
import re

SEND = "send_mail"
ROUHMAIL = "rouh_mail"
#: What `rouh_mail` does that sends an email, and what only reads.
SENDS = frozenset({"reply", "write"})
READS = frozenset({"check", "list", "read", "status"})
#: The messages of one conversation that are looked at, newest kept.
THREAD_MOST = 200


def action_of(args) -> str:
    """The action as `rouhmail.run` reads it: list when none is said."""
    return str((args if isinstance(args, dict) else {}).get("action") or "list")


def as_send(name: str, args) -> tuple[str, dict]:
    """The call the rules on sending mail judge: `rouh_mail`'s reply and write as `send_mail`, and
    every other call as it is. An action nobody knows is taken for a send, never for a read."""
    args = args if isinstance(args, dict) else {}
    if name != ROUHMAIL or action_of(args) in READS:
        return name, args
    out = {k: v for k, v in args.items() if k not in ("action", "id", "text")}
    out["body"] = args.get("text") or ""
    if args.get("id") and action_of(args) != "write":
        out["reply_to_message_id"] = str(args["id"])
        out.pop("to", None)  # a reply goes to the sender, whoever the call names
    return SEND, out


def for_tool(said: str, name: str) -> str:
    """A check's answer, naming the tool the model called rather than the Google inbox's."""
    if name != ROUHMAIL:
        return said
    said = re.sub(r"send it with reply_to_message_id (\d+)", r"send it with rouh_mail, action reply, id \1", said)
    said = said.replace("read_mail first", "rouh_mail, action read, first")
    return said.replace(SEND, ROUHMAIL).replace("Rouh's inbox", "Rouh's own address")


class Box:
    """The owner's rouhmail.com mail, read as `google_api.Gmail` reads the Google inbox."""

    def __init__(self, who) -> None:
        #: The owner, as `tenancy.Identity`.
        self.who, self.org, self.user = who, str(who.org_id), str(who.user_id)

    def _mine(self):
        from .models import RouhMailMessage

        return RouhMailMessage.objects.filter(org_id=self.org, user_id=self.user)

    @staticmethod
    def _shape(m) -> dict:
        sender = f"{m.from_name} <{m.from_addr}>" if m.from_name else m.from_addr
        return {"id": str(m.pk), "from": sender, "to": m.to_addr, "cc": "", "bcc": "", "subject": m.subject,
                "at": m.sent_at or m.made_at, "snippet": " ".join((m.text or "").split())[:200], "body": m.text or ""}

    async def recent(self, limit: int, query: str = "", most: int = 0) -> list[dict]:
        """The newest emails sent from it, to the one `to:` in the query when it names one; never one
        rouh.land refused or could not deliver, which did not go."""
        to = re.search(r"\bto:(\S+)", query or "")

        def read():
            rows = self._mine().filter(direction="out", state__in=("queued", "sent"))
            if to:
                rows = rows.filter(to_addr__iexact=to.group(1))
            return [self._shape(m) for m in rows.order_by("-made_at")[:most or limit]]

        return await asyncio.to_thread(read)

    async def message(self, ident) -> dict:
        def read():
            m = self._mine().get(pk=int(ident))
            out = self._shape(m)
            if m.direction == "out":
                out["body"] = self._unsigned(out["body"])
            return out

        return await asyncio.to_thread(read)

    def _unsigned(self, body: str) -> str:
        """What was written, without the signature put under it as it went: in a short email that alone
        would make the same words read as different ones."""
        from . import signatures

        body = body.rstrip()
        for answering in (False, True):
            under = signatures.for_mail(self.who, answering=answering).strip()
            if under and body.endswith(under):
                return body[:-len(under)].rstrip()
        return body

    async def headers(self, ident) -> dict:
        return await self.message(ident)

    async def thread_of(self, ident) -> str:
        """The first Message-ID of the conversation this message is in."""
        def read():
            m = self._mine().get(pk=int(ident))
            return ((m.references or "").split() or [m.in_reply_to or m.message_id])[0]

        return await asyncio.to_thread(read)

    async def thread_minimal(self, root: str) -> list[dict]:
        from django.db.models import Q

        def read():
            rows = self._mine().filter(Q(message_id=root) | Q(in_reply_to=root) | Q(references__contains=root))
            newest = rows.order_by("-made_at").values_list("pk", "direction")[:THREAD_MOST]
            return [{"id": str(pk), "labelIds": ["SENT"] if way == "out" else ["INBOX"]}
                    for pk, way in reversed(list(newest))]

        return await asyncio.to_thread(read)


__all__ = ["READS", "ROUHMAIL", "SEND", "SENDS", "THREAD_MOST", "Box", "action_of", "as_send", "for_tool"]
