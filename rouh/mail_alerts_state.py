"""What the pages and the assistant are shown of new mail, and whether it can be turned on.

`State` is one part of `mail_alerts.MailAlerts`: whose phone the notes go to, why the switch cannot be
pressed yet (`not_ready_because`), the Settings card (`state`), the `mail_alerts` tool's report
(`report`) and the log page (`log_view`). It only reads, but for the organisation's push address,
which is made the first time an administrator opens the card. The words are `mail_alerts_words.py`'s.
"""
from __future__ import annotations

import time

from .mail_alerts_push import PUSH_ROUTE
from .mail_alerts_store import LOG_ROUTE, REPORT_LATELY
from .mail_alerts_words import (GMAIL_PUSH_ACCOUNT, NO_GOOGLE, NO_TELEGRAM, NO_TOPIC_ADMIN,
                                NO_TOPIC_MEMBER, NOT_CONNECTED, SAID_ELSEWHERE, WITHDRAWN,
                                _log_last_push, _log_row, _log_watch, _report_recent,
                                _report_watch_lines, line_for, outcome_of)
from .tenancy import Identity


class State:
    """Whose phone, what can be switched on, and what is drawn and reported of it."""

    # --- whose phone -------------------------------------------------------------

    def phone_owner(self) -> Identity | None:
        """Whose phone the Telegram bot on this machine reaches.

        The person who owns this install: the first administrator of the
        default organisation, which is the first account there ever was
        (`telegram.phone_owner`, which is also whose turn a message from that
        phone is).
        """
        from .telegram import phone_owner

        return phone_owner(self._tenancy)

    def phone_is(self, who: Identity) -> bool:
        owner = self.phone_owner()
        return owner is not None and owner.user_id == who.user_id

    # --- what can be switched on ------------------------------------------------------

    def not_ready_because(self, who: Identity) -> str:
        """Why alerts cannot be turned on for this person yet, or "" when they can."""
        if self._google is None:
            return NO_GOOGLE
        held = self._google.connection(who.user_id, who.org_id)
        if held is None:
            return NOT_CONNECTED
        if held.needs_reconnect:
            return WITHDRAWN
        if not self.store.topic(who.org_id):
            return NO_TOPIC_ADMIN if who.is_admin else NO_TOPIC_MEMBER
        if not self.telegram.configured():
            return NO_TELEGRAM
        if not self.phone_is(who):
            owner = self.phone_owner()
            return ("The Telegram bot on this server sends to "
                    + (f"{owner.name}'s phone" if owner else "somebody else's phone")
                    + ", so alerts about your mail cannot go there.")
        return ""

    def not_ready_said(self, who: Identity) -> str:
        """`not_ready_because`, worded for anywhere but the Settings card."""
        why = self.not_ready_because(who)
        return SAID_ELSEWHERE.get(why, why)

    def state(self, who: Identity, public_url: str) -> dict:
        """What the Settings card draws, for this person and their organisation."""
        push = self.store.push_summary(who.org_id)
        setup = {"configured": bool(push["topic"]), "may_edit": who.is_admin}
        if who.is_admin:
            token = self.store.push_token(who.org_id, make=True)
            setup.update(topic=push["topic"], changed_at=push["changed_at"],
                         last_push_at=push["last_push_at"], account=GMAIL_PUSH_ACCOUNT,
                         address=public_url.rstrip("/") + PUSH_ROUTE + token)
        row = self.store.alert(who.user_id, who.org_id)
        held = self._google.connection(who.user_id, who.org_id) if self._google else None
        now = time.time()
        on = bool(row["enabled"])
        owner = self.phone_owner()
        lately = self.store.lately(who.user_id, who.org_id)
        for one in lately:
            one["outcome"], one["said"] = outcome_of(one)
            one["line"] = line_for(one)
            one["chat_link"] = f"/chat/{one['chat_id']}" if one.get("chat_id") else ""
        return {
            "setup": setup,
            "alerts": {
                "on": on,
                "mailbox": row["mailbox"] or (held.google_email if held else ""),
                "watching": on and row["watch_expires_at"] > now,
                "expires_at": row["watch_expires_at"] if on else 0,
                "renewed_at": row["watch_renewed_at"] if on else 0,
                "last_push_at": row["last_push_at"],
                "last_checked_at": row["last_checked_at"],
                "trouble": row["trouble"] if on else "",
                "lately": lately,
                "why_not": "" if on else self.not_ready_because(who),
            },
            "telegram": {"configured": self.telegram.configured(),
                         "yours": owner is not None and owner.user_id == who.user_id,
                         "owner": owner.name if owner else ""},
            "model": self.model,
        }

    def report(self, who: Identity) -> str:
        """What has become of new mail for this person, as the assistant reads it.

        For the `mail_alerts` tool, so "did my email reach you" and "what did
        you do with Sam's mail" are answered from the record, never guessed
        from the server log. Rouh's own words, with the senders and subjects,
        which somebody else wrote, in a box (`rouh/untrusted.py`). The push
        address is never in it.
        """
        from . import clock
        from .untrusted import ours, wrap

        row = self.store.alert(who.user_id, who.org_id)
        held = self._google.connection(who.user_id, who.org_id) if self._google else None
        mailbox = row["mailbox"] or (held.google_email if held else "") or "their inbox"
        now = time.time()
        lines = []
        if not row["enabled"]:
            lines.append(f"New mail in {mailbox} is not being read as it arrives, so none "
                         "is handled or sent to the phone. " + (self.not_ready_said(who) or
                                                                 "It is turned on in "
                                                                 "Settings, under Mail."))
        else:
            owner = self.phone_owner()
            phone = ("Telegram, on their phone" if owner and owner.user_id == who.user_id
                     else "nowhere: the Telegram bot here reaches somebody else's phone")
            lines += _report_watch_lines(row, mailbox, now, phone, clock)
        seen = self.store.lately(who.user_id, who.org_id, count=REPORT_LATELY)
        if not seen:
            lines.append("No new mail has been read yet.")
        else:
            lines += _report_recent(seen, wrap)
            public = (getattr(self.cfg, "public_url", "") or "").rstrip("/")
            lines.append("Every message, with the note that went and a link to the "
                         f"conversation it was handled in, is in the log at {public}"
                         f"{LOG_ROUTE}, linked from Settings under Mail.")
        return ours("\n".join(lines))

    def log_view(self, who: Identity, *, show: str = "all", before: int = 0) -> dict:
        """Everything the log page draws (`rouh/templates/rouh/mail_log.html`).

        Petar, 24 September 2026 (fr_6b8861e231e4): "i think i need a log of
        the ai decisions on the emails". One row per message read, newest
        first: what became of it, who it was from with the address, what Rouh
        did, the note that went to the phone word for word, and the way to the
        conversation it was handled in. Worded here, so the template only lays
        it out.
        """
        from . import clock

        show = show if show in ("sent", "quiet") else "all"
        row = self.store.alert(who.user_id, who.org_id)
        held = self._google.connection(who.user_id, who.org_id) if self._google else None
        rows, more = self.store.decisions(who.user_id, who.org_id, before=before, show=show)
        tally = self.store.tally(who.user_id, who.org_id)
        now = time.time()
        owner = self.phone_owner()
        on = bool(row["enabled"])
        return {
            "mailbox": row["mailbox"] or (held.google_email if held else "") or "your inbox",
            "on": on,
            "why_not": "" if on else ("New mail is not being read, so none is handled. "
                                      + (self.not_ready_said(who) or "It is turned on in "
                                         "Settings, under Mail.")),
            "watching": _log_watch(row, on, now),
            "last_push": _log_last_push(row, clock),
            "model": self.model or "-",
            "phone": ("Telegram, on your phone" if owner and owner.user_id == who.user_id
                      else "nowhere: the Telegram bot here reaches somebody else's phone"),
            "trouble": row["trouble"] if on else "",
            "tally": tally,
            "show": show,
            "rows": [_log_row(one) for one in rows],
            "more": more,
            "older": rows[-1]["id"] if rows and more else 0,
            "paged": bool(before),
        }
