"""New mail, read the moment it arrives, and handled by Rouh itself.

Petar, 24 September 2026 (fr_2c8ef5688989), in his own words: "Instant Gmail
notifications: how Gmail push notifications through Pub/Sub would tell Rouh
about new mail instantly and then text me on Telegram."

And the next day (fr_b657bd8f6100), having found an inbox full of mail he did
not know about: "We will remove the small haiku model that decides whether I
have to be notified. That entire functionality should be removed. You will be
deciding what to do." And: "For each incoming email, we have to take an
action, even if the action is only to notify me."

The whole path, one message at a time:

    new mail lands in the inbox
      -> Gmail publishes a note to the organisation's Pub/Sub topic:
         the address and a history id, and never the message itself
      -> Pub/Sub posts that note to this server, at /hooks/gmail/<token>
      -> Rouh asks Gmail what was added to the inbox since the history id it
         last read up to (`Gmail.added_since`, which is history.list)
      -> each new message is written down as waiting for Rouh
      -> one at a time, Rouh itself - the assistant, with its own tools - is
         handed the message in a conversation of its own: who wrote it, what
         Rouh knows about them (`rouh/people.py`), and what to do
      -> it researches somebody it knows nothing about, asks the owner who
         they are if they have never said, answers what it may, and tells them
         on Telegram, with a link to that conversation
      -> if it could not, the plain note goes anyway

**Every message is acted on, except junk.** Mail that is not new mail is
passed over: Spam, the Bin, a draft, and the inbox writing to itself. Since 30
September 2026 junk is skipped too, and said so on the log with the reason
(`junk_because`, `JUNK`): newsletters, marketing, bulk mail and automated
notifications, by Gmail's own tabs, the headers bulk mail carries and a
no-reply sender - and by the case's own reading of it (`mail_cases`), which
since 1 October 2026 moves it to Gmail's Spam and keeps the case. Neither ever
deletes or bins an email. A contact on the Trusted contacts page is never
skipped.

**Whose words.** A message is the owner's own instruction only when it comes
from one of his addresses (`my_card.own_addresses`: his account's, and every
email on the contact card he picked in Settings, never Rouh's own) *and* Gmail itself confirmed it came from there
(`gmail_confirmed`). Then the turn may do anything a turn he typed may do:
the message is marked read, the work is done, the thread is answered with the
result - as Reply all since 1 October 2026, to everybody on his email and
nobody else (`tools.ToolRegistry._reply_all_to_owner`) - and archived; and if that turn ends without a note or an answer, the
plain note goes. Anything else is somebody else talking, and since 30
September 2026 it is a case (`rouh/mail_cases.py`), whoever they are: a
trusted contact with the levels the owner granted, anybody else with
communication only, and a message that claims his address without Gmail's
word for it refused as somebody pretending to be him. The model never sends
a reply to somebody else's email; the case does, once, after the outcome is
recorded.

**Push, not pull.** Gmail only ever talks to Pub/Sub, and Pub/Sub hands a note
on either by posting it to an address (push) or by holding it until somebody
asks (pull). Pull needs no public address, but it needs Rouh to hold Pub/Sub
credentials: a wider Google grant for every connection, and the connected
account made a member of the Cloud project. This server is already public at
`ROUH_PUBLIC_URL` - Google's consent screen comes back to it - so push costs
nothing but one address, and the connection keeps exactly the grant it has.
`gmail.modify` already covers watch and history.list.

**The address is the credential.** Pub/Sub posts from Google, with no sign-in,
so `/hooks/gmail/` is on the gate's short list of addresses open to everyone
(`rouh/web/gate.py`), and what lets a caller through is the random token in the
address, the way a public page's token is. It is the organisation's, kept
sealed for showing to its administrator again and as a hash for finding the
organisation, and it is kept out of the log (`HidePushTokens`). A note that
does get through is only ever a reason to look: its history id is never trusted
for anything, and what Rouh reads is whatever Gmail itself says was added since
the point Rouh last read to. So the worst a forged note can do is make Rouh
look at an inbox with nothing new in it.

**Once per message.** Every message read is a row in `mail_alert_seen`, so two
notes about the same change - Pub/Sub delivers at least once, and the hourly
look below overlaps the pushes - hand it to Rouh once. The history id is
moved on only after every message up to it has been read, so a look cut off
half way is finished by the next one. A message Rouh was in the middle of when
this process went away is handled again after it comes back, unless the note
or the reply had already gone.

**The watch.** Gmail keeps a watch for seven days and asks for it to be made
again once a day. The beat makes it again when the last one is 23 hours old or
has under two days left, and on every beat it also looks at the inbox from
where it got to, so a note that never arrived - Pub/Sub set up wrong, this
server restarting as it came - costs an hour's delay rather than the message.
Everything else that runs on a clock - a message the last process left half
read, a job of the owner's own mail whose report never came back, and every case -
is the case sweep's, once a minute (`chores`, `mail_cases.CaseDesk.sweep`).

**Rouh's other address.** Since 24 December 2026 mail to Rouh's own rouhmail.com address is put on
this same list by `rouh/rouhmail_cases.py`, under ids that begin `rouhmail:`, and handled by this same
code: `box` picks the mailbox a message is in. Nothing here watches it; rouh.land tells of new mail.

**Whose phone.** Telegram here is one bot and one chat (`rouh/telegram.py`),
and the chat is the phone of the person who owns this install: the first
administrator of the default organisation. Mail about somebody else's inbox
can never go to it, so only that person can turn this on, and the rule is
checked again before every message, not only when the switch was pressed.

**Where it is kept.** This module is the way in: `MailAlerts` holds the state - the clients, the locks,
what is running - and the little every part asks for. What it does is in its bases, every one of them
working on the state kept here: `mail_alerts_state.py` (`State`, the Settings card, the report and the
log), `mail_alerts_watch.py` (`Watch`, on and off, Gmail's watch and the beat), `mail_alerts_looking.py`
(`Looking`, a note from Google and the look), `mail_alerts_handling.py` (`Handling`, each message handed
on) and `mail_alerts_cases.py` (`Cases`, somebody else's email up to its case). Under them are
`mail_alerts_senders.py` (whose mail a message really is, and what is junk), `mail_alerts_store.py`
(`AlertStore`, the rows and their stages), `mail_alerts_words.py` (what is said about new mail),
`mail_alerts_brief.py` (what is handed over with an email) and `mail_alerts_push.py` (Google's note, and
its token kept out of the log). What other modules use of theirs is reached from here by its own name,
as before they were parts.
"""
from __future__ import annotations

import asyncio
import dataclasses
import logging

from . import rouhmail_cases
# The parts. What this module does not use itself is here for the modules that name it as
# `mail_alerts`' own.
from .mail_alerts_brief import (MAX_BODY_CHARS, chat_title, email_card, owner_first,  # noqa: F401
                                reply_with, sender_face)
from .mail_alerts_cases import Cases
from .mail_alerts_handling import Handling
from .mail_alerts_looking import Looking
from .mail_alerts_push import HidePushTokens, read_push  # noqa: F401
from .mail_alerts_senders import (LABEL, _aligned, _domain, _google_default_key,  # noqa: F401
                                  address_of, addresses_in, checker, junk_because, sender_said)
from .mail_alerts_state import State
from .mail_alerts_store import (HANDLED, HANDLING, JUNK, JUNK_TO_SPAM, LOG_ROUTE,  # noqa: F401
                                NEEDS_OWNER, UNHANDLED, WAITING, AlertStore)
from .mail_alerts_watch import BEAT_MINUTES, FIRST_BEAT_SECONDS, Watch  # noqa: F401
from .mail_alerts_words import check_topic, excerpt  # noqa: F401
from .tenancy import Identity

log = logging.getLogger("rouh.mail_alerts")

#: How long Rouh is given for one message before the plain note goes instead
#: (config: `mail_turn_minutes`). It carries on after that; the note just
#: does not wait for it.
TURN_MINUTES = 8

#: How long a message waits for its conversation to be free - the owner typing
#: in it, the message before it in the same thread still being answered -
#: before it is handled in a conversation of its own instead.
FREE_WAIT_SECONDS = 120


class MailAlerts(State, Watch, Looking, Handling, Cases):
    """Whose alerts, the watch, the look at the inbox, and each message handed to Rouh."""

    def __init__(self, tenancy, store: AlertStore, google_store, clients, cfg, *,
                 telegram_=None, people=None, audit=None) -> None:
        from .people import People
        from .telegram import Telegram

        self._tenancy = tenancy
        self.store = store
        self._google = google_store
        self._clients = clients
        self.cfg = cfg
        self.minutes = float(getattr(cfg, "mail_alerts_minutes", 0) or BEAT_MINUTES)
        self.turn_minutes = float(getattr(cfg, "mail_turn_minutes", 0) or TURN_MINUTES)
        self.telegram = telegram_ or Telegram(getattr(cfg, "telegram_file", None),
                                              api_base=getattr(cfg, "telegram_api_base", None))
        self.people = people or People()
        #: Every write this makes to the mailbox by itself - marking the
        #: person's own mail read, archiving its thread - is a line in
        #: google-writes.log, like every write a tool makes.
        self.audit = audit
        #: How a message is handed to Rouh (`runtime.answer_an_email`): given the
        #: person, the conversation, the email's card, the brief and the
        #: `mail_turn.MailTurn`, it answers (finished, Rouh's words, trouble).
        #: None in a check of one's own, and then the plain note goes.
        self.converse = None
        #: Opens the conversation a message is handled in (`runtime`), given
        #: the one its thread was handled in last and a title.
        self.open_chat = None
        #: Starts a server job for a step a case hands on (`runtime`,
        #: `mail_cases.CaseDesk._start_follow_up`): given the brief and a title,
        #: it answers the job's id. None where no job can be started, and then
        #: the case says only what was proven.
        self.start_job = None
        self._locks: dict[str, asyncio.Lock] = {}
        self._running: dict[str, asyncio.Task] = {}
        self._handling: dict[str, asyncio.Task] = {}
        self._again: set[str] = set()
        self._handle_again: set[str] = set()
        self._side: set[asyncio.Task] = set()
        #: Whose mail log was taken back after this process started (`chores`).
        self._recovered: set[str] = set()
        self.task: asyncio.Task | None = None
        #: Everybody's mail but the owner's own, and not junk: each email a case
        #: carried to a verified outcome (`rouh/mail_cases.py`).
        from .mail_cases import CaseDesk

        self.cases = CaseDesk(self)

    @property
    def model(self) -> str:
        """Which model handles the mail: what every chat but General answers
        with, because each message is handled in a chat of its own, which is a
        chat of that kind (`rouh/chatkinds.py`)."""
        from . import chatkinds

        return chatkinds.model_for("", self.cfg)

    async def _db(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    def box(self, who: Identity, message_id: str):
        """The mailbox a message is in, by its id: the Google inbox, or Rouh's rouhmail.com address."""
        return rouhmail_cases.CaseBox(who) if rouhmail_cases.ours(message_id) else \
            self._clients.for_user(who).gmail

    def services(self, who: Identity, message_id: str):
        """The Google clients, with the mailbox this message is in for the mail."""
        found = self._clients.for_user(who)
        return dataclasses.replace(found, gmail=self.box(who, message_id)) \
            if rouhmail_cases.ours(message_id) else found

    def _lock(self, user_id: str) -> asyncio.Lock:
        if user_id not in self._locks:
            self._locks[user_id] = asyncio.Lock()
        return self._locks[user_id]

    def link(self, chat_id: str) -> str:
        public = (getattr(self.cfg, "public_url", "") or "").rstrip("/")
        return f"{public}/chat/{chat_id}" if public and chat_id else ""

    def _keep(self, task: asyncio.Task) -> None:
        self._side.add(task)
        task.add_done_callback(self._side.discard)

    def _model_in(self, chat: str) -> str:
        """The model that answers in this chat (`chatkinds.model_for`)."""
        from . import chatkinds

        return chatkinds.model_for(chat, self.cfg)

    async def _chat_for(self, who: Identity, message: dict, *, was: str = "") -> str:
        """The conversation this message is handled in: its own, its thread's, or a new one."""
        if self.open_chat is None:
            return ""
        was = was or await self._db(self.store.chat_for_thread, who.user_id, who.org_id,
                                    message.get("thread_id") or "")
        return await self.open_chat(was, chat_title(message))

    async def _write_mail(self, who: Identity, what: str, target: str, call) -> bool:
        """One change this module makes to the mailbox by itself, written down."""
        from .google_api import GoogleSaidNo

        try:
            await call
        except GoogleSaidNo as exc:
            log.warning("could not %s %s for user %s: %s", what, target, who.user_id, exc)
            return False
        log.info("%s: %s for user %s", what, target, who.user_id)
        if self.audit is not None:
            self.audit.wrote("mail_alerts", target, f"{what} {target}", user_id=who.user_id,
                             org_id=who.org_id)
        return True
