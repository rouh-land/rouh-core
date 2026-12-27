"""The registry's mail tools around an email once it is written: the draft's card on the screen, Gmail tidied after
an email has gone, and one message marked, labelled, archived or binned.

`GoogleMailTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: `_mail_changing_tools` declares
modify_mail, and the methods of the draft card follow, with its Send button (`_mail_card_send`), what is left as the
owner expects it after a send (`_after_sent`), and `_modify_mail`. The plain functions they use are at the end. The
registry calls the declaration in its own order (`ToolRegistry._google_tools`) and holds the draft card standing in
each chat (`self._draft_cards`). The tools that send are in `google_mail_send.py`, those that read in
`google_mail_read.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from .. import (artifacts, composing, inboxes, mailfiles, unrestricted)
from .google_mail_read import _inboxes_hear

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")

#: The four lines at the top of a compose card, and what each is labelled. The
#: names are the keys `google_api.Gmail` already answers with, so the card is
#: filled from what was written without a table in between.
MAIL_FIELDS = (("to", "To"), ("cc", "Cc"), ("bcc", "Bcc"), ("subject", "Subject"))


class GoogleMailTools:
    """The draft's card, what follows a send, and changing one message."""

    def _mail_changing_tools(self) -> None:
        """Marking, labelling, archiving and binning one message."""
        self._own(
            "modify_mail",
            "Changes one message in your own real mailbox: marks it read or "
            "unread, puts labels on it or takes them off, archives it (or its whole "
            "thread) out of the inbox, or puts it in the bin. Archiving and binning are "
            "both undoable and nothing is deleted outright. A label that does not exist "
            "yet is made. Use it for 'mark that read', 'archive it', 'file that under "
            "Travel', 'bin it'. The person's own inbox is read-only: asked of one of "
            "its messages this changes nothing and says so, and you tell them.",
            {
                "type": "object",
                "properties": {
                    "message_id": {"type": "string",
                                   "description": "The id read_recent_mail gave for it."},
                    "mark_read": {"type": "boolean", "description": "Mark it as read."},
                    "mark_unread": {"type": "boolean", "description": "Mark it as unread again."},
                    "add_labels": {"type": "array", "items": {"type": "string"},
                                   "description": "Labels to put on it, by the name a person uses."},
                    "remove_labels": {"type": "array", "items": {"type": "string"},
                                      "description": "Labels to take off it."},
                    "archive": {"type": "boolean",
                                "description": "Take it out of the inbox, keeping it in the mailbox."},
                    "archive_thread": {
                        "type": "boolean",
                        "description": "Take the whole conversation this message is in out "
                                       "of the inbox, the way Gmail's own Archive does."},
                    "trash": {"type": "boolean",
                              "description": "Put it in the bin, where Gmail keeps it 30 days."},
                    "inbox": inboxes.INBOX_WRITE_ARG,
                },
                "required": ["message_id"],
            },
            self._modify_mail,
            brief="Mark one email read or unread, add or take off labels",
        )

    # --- the draft on the screen, as a card the person writes in --------------

    def _mail_block(self, wrote: dict, html: str, chat: str,
                    files: list[dict] | None = None) -> dict:
        """The compose block a new draft is drawn around, with the files it carries.

        There is no sent version of this: a card that has gone is built from
        the block as the person left it (`composing.sent_block`), so what it
        says afterwards is what actually went rather than a second rendering
        of the same thing.
        """
        fields = [{"name": name, "label": label, "value": wrote.get(name) or "",
                   "kind": "line" if name == "subject" else "addresses"}
                  for name, label in MAIL_FIELDS]
        return composing.block(
            "send_mail",
            {"draft_id": wrote.get("draft_id") or "",
             "reply_to_message_id": wrote.get("replied_to") or "",
             "thread_id": wrote.get("thread_id") or ""},
            self.google.person(), chat,
            fields=fields, body=html, attachments=files, send="Send", can_attach=True,
            hint="Change anything here before it goes.")

    def _mail_card_spec(self, wrote: dict, block: dict, *, sent: bool) -> dict:
        """The whole card: what it is called, what it says it is, and the block."""
        subject = (wrote.get("subject") or "").strip() or "(no subject)"
        return {
            "title": subject,
            "description": (f"Sent to {wrote.get('to') or 'them'}" if sent
                            else f"A draft to {wrote.get('to') or 'them'}, not sent yet"),
            "blocks": [block],
        }

    def _can_draw_card(self, emit) -> bool:
        """Whether a draft written now is put on the screen as a card."""
        return artifacts.enabled() and emit is not None and self.google.person() is not None

    def _card_files(self, chat: str, found: list, files: list[dict]) -> list[dict]:
        """A new draft's files, as its card holds them: each one of this conversation's.

        The card names a file by its id among this conversation's own
        (`rouh/attachments.py`), because that is what its Send button reads
        the bytes back from and what the person's own Attach a file adds to. A
        file the person attached here is already one; any other - from the
        workspace, from /tmp, from another conversation - is kept here as a
        copy, so the card can send it even after the original has gone.
        """
        from ..tools import _files_store

        store = _files_store()
        if store is None:
            raise mailfiles.Refused("Files cannot be put on a card on this machine.")
        out = []
        for one, got in zip(found, files):
            record = one.record if (one.record or {}).get("session_id") == chat else None
            if record is None:
                try:
                    record = store.save(chat, one.name, got["data"], one.type)
                except (ValueError, OSError) as exc:  # attachments.AttachmentError is one
                    raise mailfiles.Refused(f"{one.name} could not be put on the card: "
                                            f"{exc}") from None
            out.append({"id": record["id"], "name": record["name"],
                        "size": int(record.get("size") or 0)})
        return out

    async def _draft_card(self, chat: str, args: dict, wrote: dict, emit, *,
                          files: list[dict] | None = None) -> int | None:
        """Put a new draft on the screen and remember which card it is."""
        if not self._can_draw_card(emit):
            return None
        # As the draft in Gmail reads, signature and all, so the card shows what
        # will go; a Send from it is not signed twice (`with_signature`).
        html = wrote.get("html") or composing.from_text((args.get("body") or "").strip())
        block = self._mail_block(wrote, html, chat, files)
        spec = self._mail_card_spec(wrote, block, sent=False)
        number, drawn = await asyncio.to_thread(self._keep, spec)
        await emit({"type": "ui", "spec": drawn})
        self._draft_cards[chat] = {
            "card": number, "draft_id": wrote.get("draft_id") or "",
            "to": _mail_key(wrote.get("to")), "subject": _mail_key(wrote.get("subject")),
            "reply_to": wrote.get("replied_to") or "", "at": time.time(),
        }
        while len(self._draft_cards) > 32:
            self._draft_cards.pop(next(iter(self._draft_cards)))
        return number

    def _draft_card_for(self, chat: str, args: dict) -> dict | None:
        """The draft card this send belongs to, if it belongs to one.

        Named outright when the model passes the draft id it was given, which
        is what its instructions say to do. Otherwise the thread's own live
        draft card answers when this is plainly the same message - the same
        reply, or the same person and the same subject - because "send it"
        said out loud about the draft on the screen must send that draft and
        not a second copy of it.
        """
        held = self._draft_cards.get(chat)
        named = (args.get("draft_id") or "").strip()
        if held is None or not held.get("draft_id"):
            return None
        if named:
            return held if named == held["draft_id"] else None
        reply_to = (args.get("reply_to_message_id") or "").strip()
        if reply_to and reply_to == held["reply_to"]:
            return held
        if reply_to or held["reply_to"]:
            return None
        if _mail_key(args.get("to")) == held["to"] and \
                _mail_key(args.get("subject")) == held["subject"]:
            return held
        return None

    async def _mail_card_sent(self, held: dict, spec: dict, block: dict, wrote: dict,
                              emit, *, adding: list[dict] | None = None,
                              after: str = "") -> None:
        """Turn the draft card over to Sent, where the person can see it.

        `adding` are files named as it was sent that the card did not carry,
        listed on it with the rest, so the card says everything that went.
        `after` is what became of the conversation and the other drafts.
        """
        self._draft_cards.pop(
            next((c for c, v in self._draft_cards.items() if v is held), ""), None)
        if not spec or not block:
            return
        went = dict(block, attachments=list(block.get("attachments") or []) + [
            {"name": one.get("name") or "attachment", "size": len(one.get("data") or b"")}
            for one in adding or []])
        done = composing.sent_block(went, _mail_sent_said(wrote), at=time.time(), after=after)
        card = self._mail_card_spec(wrote, done, sent=True)
        drawn = await asyncio.to_thread(
            artifacts.revise, held["card"], title=card["title"],
            description=card["description"],
            blocks=[done if b is block else b for b in spec.get("blocks") or []],
            root=self._workspace())
        if drawn is not None and emit is not None:
            await emit({"type": "ui", "spec": drawn})

    def _open_drafts(self, chat: str) -> list[dict]:
        """Every email draft card in this chat still waiting to be sent, newest first.

        Read from the cards themselves rather than from `_draft_cards`, which
        holds only each chat's newest draft and only since Rouh last started:
        which email a card is a draft of is sealed into its own token. Only
        the person's own, because the drafts are in their mailbox.
        """
        who = self.google.person()
        if not chat or who is None or not artifacts.enabled():
            return []
        out = []
        for spec in reversed(artifacts.drawn_in(chat).get("cards") or []):
            block = composing.waiting(spec)
            sealed = composing.sealed(block) if block else None
            if not sealed or sealed.get("a") != "send_mail" or \
                    (sealed.get("u"), sealed.get("o")) != (who.user_id, who.org_id):
                continue
            args = sealed.get("args") or {}
            said = {f.get("name"): f.get("value") or "" for f in block.get("fields") or []}
            out.append({"card": spec.get("card_id"),
                        "draft_id": str(args.get("draft_id") or ""),
                        "reply_to": str(args.get("reply_to_message_id") or ""),
                        "thread_id": str(args.get("thread_id") or ""),
                        "to": _mail_key(said.get("to")),
                        "subject": _mail_key(said.get("subject")),
                        "to_said": composing.one_line(said.get("to"))})
        return out

    async def _after_sent(self, chat: str, wrote: dict, *, sent_card=None,
                          sent_draft: str = "", archive: bool = True,
                          conversation: str = "", drafts: bool = True,
                          tell: bool = True) -> "_Tidied":
        """Gmail left the way the owner expects it once an email has gone, and the screen with it.

        Petar, 26 September 2026, about the thread "login Sam not working":
        Rouh read Sam's email, drafted a reply, drafted it again when he asked
        for a change, and he sent the second from its card. Gmail was left
        with the email still unread, the first draft still in the thread next
        to the sent reply, and the thread still in the inbox. "After we send
        an email, it should be automatically archived", and "we don't have a
        draft hanging in the Gmail".

        So, once an email has gone:

        - **The conversation it answers is archived and marked read**, as
          Gmail's own Send & Archive does. That is the thread of the message
          replied to, or `conversation` for a forward from the inbox card. A
          new email is in no conversation of the inbox, so there is nothing to
          archive. Not when `archive` is False: a turn about somebody else's
          email that nobody asked for, whose inbox is the owner's to go through.
        - **Every other draft of the same email that Rouh drew in this chat is
          taken out of Drafts**, and its card turned over to Not sent: the
          same reply (`_same_email`), and never a draft of anything else, nor
          one Rouh did not write. `drafts` False leaves them, for a forward.

        Neither can undo the send, so neither is allowed to fail it: what went
        wrong is said on the card and to the model, and the email has gone.
        Every inbox card open on the person's screens hears that the
        conversation left the inbox, unless `tell` is False: the inbox card
        that sent it tells them itself, once it has its own answer.
        """
        from ..tools import _google_trouble

        from ..google_api import GoogleSaidNo

        tidied = _Tidied(sent_card=sent_card)
        gmail = self.google.services().gmail
        thread = conversation or (str(wrote.get("thread_id") or "")
                                  if wrote.get("replied_to") else "")
        if archive and thread:
            try:
                await gmail.modify_thread(thread, remove=["INBOX", "UNREAD"])
            except Exception as exc:  # noqa: BLE001 - the email went all the same
                log.info("gmail would not archive thread %s: %s", thread, exc)
                tidied.trouble.append("Gmail would not archive the conversation: "
                                      + _google_trouble(exc))
            else:
                tidied.archived = thread
                self.google.wrote("modify_mail", thread,
                                  f"Thread {thread}: archived it and marked it read, "
                                  "once the email had gone.")
                if tell:
                    await _inboxes_hear(self.google.person(),
                                        {"thread": thread, "archived": True})
        if not drafts:
            return tidied
        mine = await asyncio.to_thread(self._open_drafts, chat)
        went = (f"Card {sent_card} went instead" if sent_card
                else "Another version of it went instead")
        for one in mine:
            if one["card"] == sent_card or (sent_draft and one["draft_id"] == sent_draft) \
                    or not _same_email(one, wrote):
                continue

            async def out_of_drafts(draft_id=one["draft_id"]):
                if not draft_id:
                    return
                try:
                    await gmail.delete_draft(draft_id)
                except GoogleSaidNo as exc:
                    # Already gone - sent or deleted in Gmail - is what was wanted.
                    if exc.status != 404:
                        raise

            try:
                drawn = await composing.drop(
                    one["card"], went, after="Taken out of Drafts in Gmail.",
                    description=f"A draft to {one['to_said'] or 'them'}, not sent: another "
                                "version of it went",
                    root=self._workspace(), first=out_of_drafts)
            except Exception as exc:  # noqa: BLE001 - the email went all the same
                log.info("draft %s could not be taken out of Drafts: %s", one["draft_id"], exc)
                tidied.trouble.append(f"The draft on card {one['card']} is still in Drafts: "
                                      + _google_trouble(exc))
                continue
            if drawn is None:
                continue
            self.google.wrote("delete_draft", one["draft_id"],
                              f"Draft {one['draft_id']} on card {one['card']}: taken out "
                              "of Drafts, as another draft of the same email went.")
            tidied.dropped.append(one["card"])
            tidied.cards.append(drawn)
            for chat_, held in list(self._draft_cards.items()):
                if held.get("card") == one["card"]:
                    self._draft_cards.pop(chat_, None)
        return tidied

    async def _mail_files(self, chat: str, attachments) -> list[dict]:
        """The files on a card, as bytes to hang off the message.

        Read here rather than carried through the card: what the card holds is
        the id of a file already uploaded to this conversation, and the bytes
        are where they have always been (`rouh/attachments.py`).
        """
        from ..tools import _files_store

        store = _files_store()
        if store is None or not attachments:
            return []
        records = []
        for one in attachments:
            ident = str((one or {}).get("id") or "")
            record = store.get(chat, ident) if ident else None
            if record is None:
                # Loudly, not quietly: an email that went without the file the
                # card said was on it is worse than one that did not go.
                raise composing.Refused(
                    f"{(one or {}).get('name') or 'A file'} on this card is not on the "
                    "server any more, so nothing was sent. Take it off and attach it "
                    "again.")
            records.append(record)
        # By their size on disk before a byte is read: twenty files of sixty
        # megabytes are not read into memory to be refused. The message as
        # built is held to the same limit again (`google_api.MAIL_LIMIT`).
        total = sum(int(r.get("size") or 0) for r in records)
        if total > mailfiles.MAIL_LIMIT:
            raise composing.Refused(f"{mailfiles.too_big(total, records)} Nothing was sent.")
        out = []
        for record in records:
            data = await asyncio.to_thread(store.read, record)
            out.append({"name": record.get("name") or "attachment",
                        "type": record.get("media_type") or "application/octet-stream",
                        "data": data})
        return out

    async def _mail_card_send(self, args: dict, edits: dict, press) -> "composing.Done":
        """The Send button on a draft card: this draft, with their edits, gone.

        Runs as the person who pressed it, whom `composing.press` has already
        checked is the person the card is for. What is sent is what the card
        says - the addresses and subject they typed, the body they formatted,
        the files they put on it - and where it goes is read out of the token
        the card was drawn with, never out of the press.
        """
        from ..tools import _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return composing.Done(False, blocked)
        said = edits.get("fields") or {}
        html = edits.get("body") or ""
        text = composing.as_text(html)
        if not text.strip():
            return composing.Done(False, "There is nothing in the message to send.")
        if not (said.get("to") or "").strip():
            return composing.Done(False, "Say who it goes to before sending it.")
        files = [{"id": f.get("id"), "name": f.get("name")} for f in edits.get("files") or []]
        gmail = self.google.services().gmail
        draft_id = str(args.get("draft_id") or "")
        if args.get("reply_to_message_id"):
            # A newer message in the thread is shown on the card first, once
            # (`rouh/newest_first.py`); pressing Send again sends it as it is.
            from .. import newest_first

            wait = await newest_first.held(gmail, self.google.person(),
                                           str(args["reply_to_message_id"]), pressed=True,
                                           card=str(press.card))
            if wait:
                return composing.Done(False, wait)
        try:
            hanging = await self._mail_files(press.chat, files)
            if draft_id:
                wrote = await gmail.send_draft(
                    draft_id, said.get("to", ""), said.get("subject", ""), text,
                    cc=said.get("cc", ""), bcc=said.get("bcc", ""),
                    reply_to_message_id=str(args.get("reply_to_message_id") or ""),
                    html=html, attachments=hanging)
            else:
                wrote = await gmail.send(
                    said.get("to", ""), said.get("subject", ""), text,
                    cc=said.get("cc", ""), bcc=said.get("bcc", ""),
                    reply_to_message_id=str(args.get("reply_to_message_id") or ""),
                    html=html, attachments=hanging)
        except composing.Refused as exc:
            return composing.Done(False, str(exc))
        except Exception as exc:  # noqa: BLE001 - the card says why and stays editable
            return composing.Done(False, _google_trouble(exc))
        if wrote.get("id"):
            self._remember_sent(str(wrote["id"]), str(wrote.get("to") or ""))
        self._draft_cards.pop(press.chat, None)
        trail = (f"Sent to {wrote['to']} - subject {wrote['subject']!r} - "
                 f"message id {wrote.get('id') or 'unknown'}{_with_files(hanging)} - "
                 f"pressed on card {press.card}")
        self.google.wrote("send_mail", wrote["to"], trail)
        tidied = await self._after_sent(press.chat, wrote, sent_card=press.card,
                                        sent_draft=draft_id)
        done = composing.sent_block(edits.get("block") or {}, _mail_sent_said(wrote),
                                    at=time.time(), after=tidied.after())
        card = self._mail_card_spec(wrote, done, sent=True)
        return composing.Done(True, f"it went to {wrote['to']}{_with_files(hanging)}."
                              + tidied.told(), card, others=tidied.cards)

    async def _modify_mail(self, args, emit):
        from ..tools import _google_trouble

        message_id = (args.get("message_id") or "").strip()
        if not message_id:
            return "Say which message, by the id read_recent_mail gave for it."
        refused = await self._refused_theirs(
            args, message_id, "mark, label, archive or bin anything")
        if refused:
            return refused
        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        gmail = self.google.services().gmail
        add, remove, did = [], [], []
        try:
            if args.get("trash"):
                await gmail.trash(message_id)
                said = f"Put message {message_id} in the bin, where Gmail keeps it 30 days."
                self.google.wrote("modify_mail", message_id, said)
                # What Rouh did can take it out of the bin again (`rouh/unrestricted.py`).
                unrestricted.note_undo({"kind": "gmail", "do": "untrash", "id": message_id})
                return said
            # Each message's labels as they were, for What Rouh did's Undo, read only when
            # somebody collects it: an undo puts back exactly what changed and nothing else.
            kept = await gmail.labels_now(message_id) if unrestricted.collecting_now() else None
            if args.get("mark_read"):
                remove.append("UNREAD")
                did.append("marked it read")
            if args.get("mark_unread"):
                add.append("UNREAD")
                did.append("marked it unread")
            if args.get("archive_thread"):
                thread = await gmail.thread_of(message_id)
                if thread:
                    inboxed = ([m["id"] for m in await gmail.thread_minimal(thread)
                                if "INBOX" in (m.get("labelIds") or [])]
                               if kept is not None else [])
                    await gmail.modify_thread(thread, remove=["INBOX"])
                    did.append("archived its whole thread out of the inbox")
                    for one in inboxed:
                        # The message itself is put back below, with all its labels at once.
                        if one != message_id:
                            unrestricted.note_undo({"kind": "gmail", "do": "labels", "id": one,
                                                    "add": ["INBOX"], "remove": []})
                    if not (args.get("mark_read") or args.get("mark_unread")
                            or args.get("add_labels") or args.get("remove_labels")):
                        said = f"Message {message_id}: " + ", ".join(did) + "."
                        self.google.wrote("modify_mail", message_id, said)
                        await _mail_put_back(gmail, message_id, kept)
                        return said
            if args.get("archive"):
                remove.append("INBOX")
                did.append("archived it out of the inbox")
            wanted = [str(x) for x in (args.get("add_labels") or [])]
            unwanted = [str(x) for x in (args.get("remove_labels") or [])]
            if wanted:
                # A label a person names but has never made is made for them:
                # "file that under Follow up" is an instruction, not a lookup.
                found, missing = await gmail.label_ids(wanted, make_missing=True)
                add.extend(found.values())
                if found:
                    did.append(_labels_said("added the label", found))
                if missing:
                    did.append("could not add " + ", ".join(missing))
            if unwanted:
                found, missing = await gmail.label_ids(unwanted)
                remove.extend(found.values())
                if found:
                    did.append(_labels_said("removed the label", found))
                if missing:
                    # Nothing to take off, which is not a failure worth raising.
                    did.append("there is no label called " + ", ".join(missing))
            if not add and not remove and not did:
                return "Nothing was asked for, so that message is unchanged."
            after = None
            if add or remove:
                after = (await gmail.modify(message_id, add=add, remove=remove))["labels"]
        except Exception as exc:
            return _google_trouble(exc)
        said = f"Message {message_id}: " + ", ".join(did) + "."
        self.google.wrote("modify_mail", message_id, said)
        await _mail_put_back(gmail, message_id, kept, after)
        return said


def _with_files(files) -> str:
    """" - with IMG_8997.jpeg (5.6 MB) attached", or nothing when nothing was."""
    return f" - with {mailfiles.said(files)} attached" if files else ""


def _mail_key(text) -> str:
    """An address line or a subject, as the thing two of them are compared by."""
    return " ".join(str(text or "").split()).strip().lower()


def _same_email(card: dict, wrote: dict) -> bool:
    """Whether a draft card (`ToolRegistry._open_drafts`) is a draft of the email just written.

    A reply is the same email as another reply in the same conversation; a new
    email is the same as another new one to the same people with the same
    subject. Nothing else is: a draft to somebody else in the same chat is a
    different email, and is left exactly where it is.
    """
    thread = str(wrote.get("thread_id") or "") if wrote.get("replied_to") else ""
    replied_to = str(wrote.get("replied_to") or "")
    if replied_to or thread:
        return bool((thread and card["thread_id"] == thread)
                    or (replied_to and card["reply_to"] == replied_to))
    if card["reply_to"] or card["thread_id"]:
        return False
    return card["to"] == _mail_key(wrote.get("to")) and \
        card["subject"] == _mail_key(wrote.get("subject"))


def _cards_named(numbers) -> str:
    """"card 833", "cards 833 and 836", "cards 831, 833 and 836"."""
    numbers = [str(n) for n in numbers]
    if len(numbers) == 1:
        return f"card {numbers[0]}"
    return "cards " + ", ".join(numbers[:-1]) + " and " + numbers[-1]


def _other_drafts_said(numbers) -> str:
    """What a new draft's answer says about the drafts of the same email before it."""
    if not numbers:
        return ""
    return (f" {_cards_named(numbers).capitalize()} on the screen "
            f"{'is an earlier draft' if len(numbers) == 1 else 'are earlier drafts'} of the "
            "same email, still in Drafts. Whichever one is sent, the others are taken out "
            "of Drafts at that moment, so nothing is left behind: say so if it comes up, "
            "and do not tell them an older draft is stuck in Gmail.")


@dataclass
class _Tidied:
    """What became of the rest once an email had gone (`ToolRegistry._after_sent`)."""

    sent_card: object = None
    #: The Gmail thread archived and marked read, if one was.
    archived: str = ""
    #: The draft cards turned over to Not sent, and those cards as they now read.
    dropped: list = field(default_factory=list)
    cards: list = field(default_factory=list)
    trouble: list = field(default_factory=list)

    def after(self) -> str:
        """The line under a Sent card's head: what Gmail now shows."""
        out = []
        if self.archived:
            out.append("Archived and marked read in Gmail.")
        if self.dropped:
            many = len(self.dropped) > 1
            out.append(f"{_cards_named(self.dropped).capitalize()}, "
                       f"{'other drafts' if many else 'another draft'} of it, "
                       f"{'were' if many else 'was'} taken out of Drafts.")
        out.extend(self.trouble)
        return " ".join(out)

    def told(self) -> str:
        """The same for the model, after what it sent."""
        out = []
        if self.archived:
            out.append("The conversation is archived and marked read in Gmail, so it has "
                       "left the inbox.")
        if self.dropped:
            many = len(self.dropped) > 1
            out.append(f"{_cards_named(self.dropped).capitalize()}, "
                       f"{'other drafts' if many else 'another draft'} of the same email, "
                       f"{'were' if many else 'was'} taken out of Drafts and "
                       f"{'their cards now say' if many else 'its card now says'} Not sent.")
        out.extend(self.trouble)
        return (" " + " ".join(out)) if out else ""

    async def draw(self, emit) -> None:
        """The cards turned over, drawn again where they are on the screen."""
        if emit is None:
            return
        for spec in self.cards:
            await emit({"type": "ui", "spec": spec, "in_place": True})


def _mail_sent_said(wrote: dict) -> str:
    """What the card says across its face once the message has gone.

    No clock in it: the page puts the time on, out of the `at` beside this, so
    the two times on a card are read off the same clock. This one said the
    server's zone's while the card's own head said the reader's, and on a machine
    in another zone they disagreed by three hours.
    """
    return f"Sent to {wrote.get('to') or 'them'}"


async def _mail_put_back(gmail, message_id: str, before, after=None) -> None:
    """How to put one message's labels back as they were, for What Rouh did's Undo
    (`rouh/unrestricted.py`): only the labels that changed, either way. Nothing when nobody
    collects (`before` None). Never raises: what was done was done."""
    if before is None:
        return
    try:
        if after is None:
            after = await gmail.labels_now(message_id)
    except Exception:  # noqa: BLE001 - said as no undo on the row
        log.exception("the labels of message %s could not be read back for its undo", message_id)
        return
    was, now = set(before), set(after)
    if was != now:
        unrestricted.note_undo({"kind": "gmail", "do": "labels", "id": message_id,
                                "add": sorted(was - now), "remove": sorted(now - was)})


def _labels_said(what: str, found: dict) -> str:
    """"added the label Travel", or "added the labels Travel, Follow up"."""
    names = list(found.keys())
    return what + ("s " if len(names) > 1 else " ") + ", ".join(names)
