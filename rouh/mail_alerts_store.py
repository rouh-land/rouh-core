"""The rows of new mail: who has it on, and every message read, with what became of it.

`AlertStore` is the only thing here that reads or writes the three tables - the organisation's push
address, each person's watch, and one row for each message (`MailAlertSeen`) - and with it are the
stages such a row can be at, and how much of each is kept and shown. It never reads mail and never
decides whose a message is (`mail_alerts_senders.py`).

One of the parts of `rouh/mail_alerts.py`.
"""
from __future__ import annotations

import hashlib
import secrets
import time

from .encryption import CannotOpen, SecretBox

#: How many messages are kept per person, how many Settings shows, and how
#: many the assistant is read when asked what became of the mail.
KEEP_SEEN = 500
LATELY = 6
REPORT_LATELY = 10

#: How much of a message, and of Rouh's own words about it, the log keeps.
MAX_SNIPPET_CHARS = 400
MAX_ANSWER_CHARS = 2000

#: Where the log is, and how many messages it shows at once.
LOG_ROUTE = "/settings/mail-alerts/log"
LOG_PAGE = 50

#: Where a message has got to (`MailAlertSeen.stage`).
WAITING, HANDLING, HANDLED, UNHANDLED, GONE, PASSED = (
    "waiting", "handling", "handled", "unhandled", "gone", "passed")

#: Since 30 September 2026: a job started for the owner's own email is still
#: running, or a case is theirs to decide now (`mail_cases.seen_stage`). Neither
#: is handled. NEEDS_OWNER was "needs_petar" until 20 October 2026, and rows
#: kept before then may still say it (`NEEDS_OWNER_STAGES`).
WORKING, NEEDS_OWNER = "working", "needs_owner"
NEEDS_OWNER_STAGES = (NEEDS_OWNER, "needs_petar")

#: Skipped as junk, with the reason in `why`: never a case (`junk_because`).
#: Since 1 October 2026 also a case read as junk (`mail_cases.CaseDesk._junk`),
#: whose `why` begins with `JUNK_TO_SPAM` once Gmail has it in Spam.
JUNK = "junk"
JUNK_TO_SPAM = "Rouh read it and it is junk; moved to Gmail spam"


class AlertStore:
    """The three tables (`rouh.models.GmailPush`, `MailAlert`, `MailAlertSeen`).

    Every method takes the ids it is asking about and puts them in the WHERE
    clause (`AGENTS.md`, "Whose data is it"). The push token is sealed with the
    same box as every Google credential.
    """

    def __init__(self, box: SecretBox) -> None:
        self._box = box

    # --- the organisation's push --------------------------------------------

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def push_token(self, org_id: str, *, make: bool = False) -> str:
        """The token in this organisation's push address, made on first asking."""
        from .models import GmailPush

        if not org_id:
            return ""
        row = GmailPush.objects.filter(org_id=org_id).first()
        if row is not None:
            try:
                return self._box.open_(row.token_sealed)
            except CannotOpen:
                if not make:
                    return ""
                row.delete()          # sealed under another key: a new one below
        if not make:
            return ""
        token = secrets.token_urlsafe(32)
        GmailPush.objects.get_or_create(
            org_id=org_id,
            defaults={"token_hash": self._hash(token), "token_sealed": self._box.seal(token),
                      "updated_at": time.time()})
        return self.push_token(org_id)

    def topic(self, org_id: str) -> str:
        from .models import GmailPush

        if not org_id:
            return ""
        return (GmailPush.objects.filter(org_id=org_id)
                .values_list("topic", flat=True).first()) or ""

    def set_topic(self, org_id: str, topic: str, *, by_user_id: str = "") -> None:
        from .models import GmailPush

        self.push_token(org_id, make=True)
        GmailPush.objects.filter(org_id=org_id).update(
            topic=topic, updated_at=time.time(), updated_by=by_user_id)

    def push_summary(self, org_id: str) -> dict:
        from .models import GmailPush

        row = (GmailPush.objects.filter(org_id=org_id)
               .values("topic", "updated_at", "last_push_at").first()) if org_id else None
        row = row or {"topic": "", "updated_at": 0, "last_push_at": 0}
        return {"topic": row["topic"], "changed_at": row["updated_at"],
                "last_push_at": row["last_push_at"]}

    def org_for_token(self, token: str) -> str:
        """Whose push address this is, or "" when it is nobody's."""
        from .models import GmailPush

        token = (token or "").strip()
        if not token or len(token) > 200:
            return ""
        return (GmailPush.objects.filter(token_hash=self._hash(token))
                .values_list("org_id", flat=True).first()) or ""

    def org_pushed(self, org_id: str) -> None:
        from .models import GmailPush

        GmailPush.objects.filter(org_id=org_id).update(last_push_at=time.time())

    # --- one person's alerts --------------------------------------------------

    def alert(self, user_id: str, org_id: str) -> dict:
        from .models import MailAlert

        row = (MailAlert.objects.filter(user_id=user_id, org_id=org_id).values().first()
               if user_id and org_id else None)
        if row is None:
            return {"enabled": False, "mailbox": "", "history_id": "", "watch_topic": "",
                    "watch_expires_at": 0.0, "watch_renewed_at": 0.0, "trouble": "",
                    "last_push_at": 0.0, "last_checked_at": 0.0}
        return row

    def _put(self, user_id: str, org_id: str, **fields) -> None:
        from .models import MailAlert

        if not user_id or not org_id:
            raise ValueError("mail alerts belong to a user in an organisation")
        fields["updated_at"] = time.time()
        changed = MailAlert.objects.filter(user_id=user_id, org_id=org_id).update(**fields)
        if not changed:
            MailAlert.objects.get_or_create(user_id=user_id, org_id=org_id, defaults=fields)

    def set_enabled(self, user_id: str, org_id: str, on: bool) -> None:
        self._put(user_id, org_id, enabled=bool(on))

    def watched(self, user_id: str, org_id: str, *, mailbox: str, topic: str,
                history_id: str, expires_at: float) -> None:
        """A watch was made. Reading carries on from where it got to, if anywhere."""
        from .models import MailAlert

        kept = (MailAlert.objects.filter(user_id=user_id, org_id=org_id)
                .values_list("history_id", flat=True).first()) or ""
        self._put(user_id, org_id, mailbox=mailbox, watch_topic=topic,
                  watch_expires_at=float(expires_at or 0), watch_renewed_at=time.time(),
                  history_id=kept or history_id, trouble="")

    def unwatched(self, user_id: str, org_id: str) -> None:
        """Off: no watch, and nothing to carry on from next time."""
        self._put(user_id, org_id, watch_topic="", watch_expires_at=0.0, history_id="",
                  trouble="")

    def troubled(self, user_id: str, org_id: str, why: str) -> None:
        self._put(user_id, org_id, trouble=(why or "")[:600])

    def read_to(self, user_id: str, org_id: str, history_id: str, *, trouble: str = "") -> None:
        self._put(user_id, org_id, history_id=history_id or "", last_checked_at=time.time(),
                  trouble=(trouble or "")[:600])

    def pushed(self, user_id: str, org_id: str) -> None:
        self._put(user_id, org_id, last_push_at=time.time())

    def enabled_people(self, org_id: str = "") -> list[tuple[str, str]]:
        """Everybody with alerts on, or everybody in one organisation."""
        from .models import MailAlert

        rows = MailAlert.objects.filter(enabled=True)
        if org_id:
            rows = rows.filter(org_id=org_id)
        return list(rows.order_by("user_id").values_list("user_id", "org_id"))

    def enabled_for_address(self, org_id: str, address: str) -> list[tuple[str, str]]:
        """Who in this organisation has alerts on for the mailbox a note names."""
        from .models import GoogleConnection

        address = (address or "").strip()
        people = [user for user, _org in self.enabled_people(org_id)]
        if not org_id or not address or not people:
            return []
        found = (GoogleConnection.objects
                 .filter(org_id=org_id, user_id__in=people, google_email__iexact=address)
                 .values_list("user_id", flat=True))
        return [(user_id, org_id) for user_id in found]

    # --- what was read, and what became of it -------------------------------------

    def already(self, user_id: str, org_id: str, message_ids) -> set[str]:
        from .models import MailAlertSeen

        ids = [str(one) for one in message_ids or ()]
        if not ids:
            return set()
        # bounded: the ids in hand, of the 500 rows kept for one person (`KEEP_SEEN`)
        return set(MailAlertSeen.objects
                   .filter(user_id=user_id, org_id=org_id, message_id__in=ids)
                   .values_list("message_id", flat=True))

    def passed_over(self, user_id: str, org_id: str, message_ids) -> set[str]:
        """Of these messages, the ones read before and passed over (in Spam, out of the inbox)."""
        from .models import MailAlertSeen

        ids = [str(one) for one in message_ids or ()]
        if not ids:
            return set()
        # bounded: the ids in hand, of the 500 rows kept for one person (`KEEP_SEEN`)
        return set(MailAlertSeen.objects
                   .filter(user_id=user_id, org_id=org_id, message_id__in=ids, stage=PASSED)
                   .values_list("message_id", flat=True))

    def keep(self, user_id: str, org_id: str, message_id: str, *, sender: str,
             subject: str, stage: str, why: str = "", address: str = "", labels: str = "",
             snippet: str = "", thread_id: str = "") -> None:
        """One message read: passed over, or waiting for Rouh.

        One read before and passed over is read afresh - taken out of Spam into
        the inbox since - and anything further along is left as it is.
        """
        from .models import MailAlertSeen

        fields = dict(at=time.time(), sender=sender[:300], subject=subject[:300],
                      worth=stage != PASSED, why=why[:600], sent=False, stage=stage[:20],
                      address=address[:300], labels=labels[:600],
                      snippet=snippet[:MAX_SNIPPET_CHARS], thread_id=thread_id[:200])
        MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id, message_id=message_id,
                                     stage=PASSED).update(**fields)
        MailAlertSeen.objects.bulk_create(
            [MailAlertSeen(user_id=user_id, org_id=org_id, message_id=message_id, **fields)],
            ignore_conflicts=True)
        old = list(MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id)
                   .order_by("-at").values_list("id", flat=True)[KEEP_SEEN:KEEP_SEEN + 200])
        if old:
            MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id, id__in=old).delete()

    def next_waiting(self, user_id: str, org_id: str, *, only: str = "") -> dict | None:
        """The oldest message still waiting for Rouh; with `only`, of the ids that begin so."""
        from .models import MailAlertSeen

        return (MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id, stage=WAITING,
                                             message_id__startswith=only)
                .order_by("at", "id").values().first())

    def record(self, user_id: str, org_id: str, message_id: str, **fields) -> None:
        """Where a message has got to, and what has been done about it."""
        from .models import MailAlertSeen

        for key, most in (("why", 600), ("error", 600), ("answer", MAX_ANSWER_CHARS),
                          ("note", 4000), ("chat_id", 200), ("thread_id", 200),
                          ("model", 100), ("stage", 20)):
            if key in fields and fields[key] is not None:
                fields[key] = str(fields[key])[:most]
        MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id,
                                     message_id=message_id).update(**fields)

    def happened(self, user_id: str, org_id: str, message_id: str, what: str,
                 detail: str, at: float | None = None) -> None:
        """A note went, or a reply: written down the moment it did.

        `at` is when it happened, however late the write itself runs.
        """
        from .models import MailAlertSeen

        row = (MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id,
                                            message_id=message_id)
               .values("note").first())
        if row is None:
            return
        if what == "told":
            note = (row["note"] + "\n\n" if row["note"] else "") + detail
            self.record(user_id, org_id, message_id, sent=True, note=note,
                        told_at=at or time.time())
        elif what == "replied":
            self.record(user_id, org_id, message_id, replied=True)
        elif what == "drafted":
            self.record(user_id, org_id, message_id, drafted=True)

    def recover(self, user_id: str, org_id: str, older_than: float, *,
                carry_over: bool = False) -> int:
        """Messages left half handled when this process went away.

        One that became a case is the case's to carry on (`mail_cases`), and
        is left alone. Of the owner's own, one whose job is still running stays in
        progress and the rest are handed back, told what is done. Of anybody
        else's, one that was already answered or told about is handled, and the
        rest wait again, to become a case: nothing is lost and nothing is sent
        twice.

        `carry_over`, once per process: mail from somebody else that the older
        path left open - still working, waiting on the owner, or not finished - and
        that never became a case, becomes one now; any of it already answered
        is only marked handled, and is never answered again.
        """
        from django.db.models import Q

        from .models import MailAlertSeen, MailCase

        cased = MailCase.objects.filter(user_id=user_id, org_id=org_id).values("message_id")
        rows = MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id).exclude(
            message_id__in=cased)
        answered = Q(sent=True) | Q(replied=True) | ~Q(reply_id="")
        stuck = rows.filter(stage=HANDLING, at__lt=older_than)
        theirs = stuck.filter(from_petar=False)
        done = theirs.filter(answered).update(stage=HANDLED)
        again = theirs.update(stage=WAITING)
        mine = stuck.filter(from_petar=True)
        working = mine.filter(work__contains=[{"state": "running"}]).update(stage=WORKING)
        again += mine.update(stage=WAITING)
        if carry_over:
            left = rows.filter(from_petar=False).filter(
                Q(stage__in=(WORKING, *NEEDS_OWNER_STAGES))
                | (Q(stage=UNHANDLED) & ~Q(trust__in=("", "-"))))
            done += left.filter(Q(replied=True) | ~Q(reply_id="")).update(
                stage=HANDLED, why="Answered before every email became a case; nothing more "
                                   "was sent.")
            again += left.update(stage=WAITING, error="")
        return done + working + again

    def chat_for_thread(self, user_id: str, org_id: str, thread_id: str) -> str:
        """The conversation the last message of this thread was handled in."""
        from .models import MailAlertSeen

        if not thread_id:
            return ""
        return (MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id,
                                             thread_id=thread_id)
                .exclude(chat_id="").order_by("-at", "-id")
                .values_list("chat_id", flat=True).first()) or ""

    _SHOWN = ("id", "message_id", "at", "sender", "address", "subject", "worth", "why",
              "sent", "error", "stage", "labels", "snippet", "model", "answer", "note",
              "chat_id", "from_petar", "replied", "work", "told_at", "replays")

    def lately(self, user_id: str, org_id: str, count: int = LATELY) -> list[dict]:
        from .models import MailAlertSeen

        rows = (MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id)
                .order_by("-at", "-id").values(*self._SHOWN)[:count])
        return [_shown(row) for row in rows]

    def decisions(self, user_id: str, org_id: str, *, before: int = 0, show: str = "all",
                  count: int = LOG_PAGE) -> tuple[list[dict], bool]:
        """A page of the log, newest first, and whether there is more.

        `before` is the id of the oldest row a page already has. `show` is
        "sent" (a note went, or an answer), "quiet" (passed over, or nothing
        went) or "all".
        """
        from django.db.models import Q

        from .models import MailAlertSeen

        rows = MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id)
        if show == "sent":
            rows = rows.filter(Q(sent=True) | Q(replied=True))
        elif show == "quiet":
            rows = rows.filter(sent=False, replied=False)
        if before:
            rows = rows.filter(id__lt=before)
        found = list(rows.order_by("-id").values(*self._SHOWN)[:count + 1])
        cases = self.case_keys(user_id, org_id, [row["message_id"] for row in found[:count]])
        return ([_shown({**row, "case_key": cases.get(row["message_id"], "")})
                 for row in found[:count]], len(found) > count)

    @staticmethod
    def case_keys(user_id: str, org_id: str, message_ids) -> dict[str, str]:
        """The case each of these messages became, by message id: the log's link to it."""
        from .models import MailCase

        ids = [str(one) for one in message_ids or () if one]
        if not ids:
            return {}
        # bounded: the ids in hand, at most a page of the log
        return dict(MailCase.objects.filter(user_id=user_id, org_id=org_id,
                                            message_id__in=ids)
                    .values_list("message_id", "key"))

    def tally(self, user_id: str, org_id: str) -> dict:
        """How many messages the log holds, how many were told or answered, and the rest."""
        from django.db.models import Count, Q

        from .models import MailAlertSeen

        # Named apart from the columns: an aggregate called `sent` would be what
        # a later filter on `sent` meant, which Django refuses.
        told = Q(sent=True) | Q(replied=True)
        got = MailAlertSeen.objects.filter(user_id=user_id, org_id=org_id).aggregate(
            n_all=Count("id"), n_told=Count("id", filter=told),
            n_quiet=Count("id", filter=~told))
        return {"all": got["n_all"], "sent": got["n_told"], "quiet": got["n_quiet"]}


def _shown(row: dict) -> dict:
    """A row as Settings, the log and the report read it."""
    return {**row, "from": row.pop("sender", "")}
