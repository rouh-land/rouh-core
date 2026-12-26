"""The case rows, their decisions, their timeline and their trace (`CaseStore`).

Every read and write of a case's own tables that the case desk makes goes through here, always
asked for by person and organisation. One of the parts of the case desk (`rouh/mail_cases.py`):
the desk keeps one as `CaseDesk.store`, and the case page, the fixes, Rouh's tools and the
rouhmail.com address make one of their own, as `mail_cases.CaseStore`. Nothing here sends anything.
"""
from __future__ import annotations

import logging
import secrets
import time

from . import mail_ledger as ledger
from . import trusted as trust
from .case_desk_words import CHANNELS, MAX_REPLY, MAX_TEXT, email_digest, kept_email, who_they_are
from .case_state import DONE, IN_FLIGHT, JUNKED, MERGED, NEW, RESTING, STAGE_WORDS

#: The case desk's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_cases")

# --- the rows ------------------------------------------------------------------------------------


class CaseStore:
    """The case rows, their decisions and their timeline, always asked for by person."""

    @staticmethod
    def _q(user_id: str, org_id: str):
        from .models import MailCase

        if not user_id or not org_id:
            raise ValueError("a case belongs to a person in an organisation")
        return MailCase.objects.filter(user_id=user_id, org_id=org_id)

    def open_case(self, user_id: str, org_id: str, message: dict, *, contact: trust.Trusted,
                  chat_id: str, identity_ok: bool, identity_said: str, sender: str,
                  sender_name: str, said: str = "") -> tuple[int, bool]:
        """The case for this message: made now, or the one already there. (id, made)."""
        from django.db import IntegrityError, transaction

        from .models import MailCase

        message_id = str(message.get("id") or "")
        found = self._q(user_id, org_id).filter(message_id=message_id).values("id").first()
        if found:
            return found["id"], False
        now = time.time()
        try:
            with transaction.atomic():
                row = MailCase.objects.create(
                    user_id=user_id, org_id=org_id, message_id=message_id,
                    key=secrets.token_urlsafe(18), thread_id=str(message.get("thread_id") or ""),
                    chat_id=chat_id or "", contact_id=contact.id or None, sender=sender,
                    sender_name=sender_name or contact.name, subject=str(
                        message.get("subject") or "")[:300], email=kept_email(message),
                    digest=email_digest(message), identity_ok=identity_ok,
                    identity_said=identity_said[:300], stage=NEW, created_at=now,
                    updated_at=now)
        except IntegrityError:
            found = self._q(user_id, org_id).filter(message_id=message_id).values("id").first()
            return found["id"], False
        what = CHANNELS.get(str(message.get("channel") or "email"), ("Message",))[0]
        self.event(user_id, org_id, row.id, NEW,
                   f"{what} from {row.sender_name} <{sender}> received, "
                   + (said or who_they_are(contact)) + ".")
        return row.id, True

    def reopen(self, user_id: str, org_id: str, message_id: str, said: str) -> bool:
        """A message's case closed as junk, read again from the start with its history kept."""
        found = self._q(user_id, org_id).filter(message_id=message_id, stage__in=JUNKED) \
            .values_list("id", flat=True).first()
        if found is None or not self._q(user_id, org_id).filter(
                id=found, stage__in=JUNKED).update(
                stage=NEW, assessment={}, route="", outcome="", attempts=0,
                turn_started_at=0, updated_at=time.time()):
            return False
        self.event(user_id, org_id, found, NEW, said)
        return True

    def get(self, user_id: str, org_id: str, case_id: int):
        return self._q(user_id, org_id).filter(id=case_id).first()

    def owners_own(self, user_id: str, org_id: str, message_id: str, said: str) -> int:
        """A message's case closed because the message is the owner's own after all: their address, and Gmail
        confirmed it (`mail_alerts.MailAlerts.handle`), so it is their instruction and never a case of somebody
        else's. Its open decision is taken back, so nothing of it waits on them. The case's id, or 0."""
        from django.db import transaction

        from .models import MailApproval

        found = self._q(user_id, org_id).filter(message_id=message_id).exclude(
            stage__in=(DONE, MERGED, *JUNKED)).values_list("id", flat=True).first()
        if found is None:
            return 0
        with transaction.atomic():
            MailApproval.objects.filter(user_id=user_id, org_id=org_id, case_id=found,
                                        status="pending").update(
                status="superseded", why_invalid=said[:600])
            # Its asks are the owner's own instruction, carried out in their own turn: nothing of
            # them waits here, and the page reads the case done from them (`case_state.of`).
            asks = [a for a in ledger.rows(user_id, org_id, found)
                    if not a.gone and a.status not in ledger.GONE_ON]
            for a in asks:
                a.status, a.why = ledger.DONE, "Your own email: Rouh carries it out as your instruction."
                a.hard_limit = ""
            if asks:
                ledger.write(user_id, org_id, found, asks)
            self.put(user_id, org_id, found, stage=DONE, route="owner", identity_ok=True,
                     outcome=said[:MAX_TEXT])
            self.event(user_id, org_id, found, DONE, said)
        return found

    def by_key(self, user_id: str, org_id: str, key: str):
        return self._q(user_id, org_id).filter(key=str(key or "")[:64]).first() if key else None

    def put(self, user_id: str, org_id: str, case_id: int, **fields) -> None:
        fields["updated_at"] = time.time()
        self._q(user_id, org_id).filter(id=case_id).update(**fields)

    def move(self, user_id: str, org_id: str, case_id: int, stage: str, said: str = "",
             **fields) -> None:
        """A stage reached, written down with what happened."""
        self.put(user_id, org_id, case_id, stage=stage, **fields)
        self.event(user_id, org_id, case_id, stage, said or STAGE_WORDS.get(stage, stage))

    def event(self, user_id: str, org_id: str, case_id: int, stage: str, said: str) -> None:
        from .models import MailCaseEvent

        MailCaseEvent.objects.create(user_id=user_id, org_id=org_id, case_id=case_id,
                                     at=time.time(), stage=stage, said=said[:MAX_TEXT])

    def events(self, user_id: str, org_id: str, case_id: int) -> list[dict]:
        from .models import MailCaseEvent

        # bounded: one case's own history
        return list(MailCaseEvent.objects.filter(user_id=user_id, org_id=org_id,
                                                 case_id=case_id)
                    .order_by("at", "id").values("at", "stage", "said"))

    def unfinished(self) -> list[tuple[str, str, int]]:
        """Every case, everybody's, that is mid-run: for the sweep. Never one at rest (D6)."""
        from .models import MailCase

        # bounded: only the cases mid-run now
        return list(MailCase.objects.filter(stage__in=IN_FLIGHT)
                    .order_by("id").values_list("user_id", "org_id", "id"))

    # --- the one decision of a case (D8) -------------------------------------------------

    def decision(self, user_id: str, org_id: str, case_id: int):
        """The decision waiting on the owner for this case, or None."""
        from .models import MailApproval

        return (MailApproval.objects.filter(user_id=user_id, org_id=org_id, case_id=case_id,
                                            status="pending")
                .order_by("-id").first())

    def put_decision(self, user_id: str, org_id: str, case_id: int, *, fingerprint: str,
                     items: list[dict], action: str, attempt: int, why: str
                     ) -> tuple[int, bool]:
        """The case's one decision, as its ledger is now: kept when it is the same, made new
        and the old one superseded when it is not, closed when nothing waits. (id or 0, new)."""
        from django.db import transaction

        from .models import MailApproval

        now = time.time()
        with transaction.atomic():
            open_ = list(MailApproval.objects.select_for_update().filter(
                user_id=user_id, org_id=org_id, case_id=case_id, status="pending"))
            same = [a for a in open_ if a.fingerprint == fingerprint and items]
            for a in open_:
                if a in same[:1]:
                    continue
                MailApproval.objects.filter(id=a.id, status="pending").update(
                    status="superseded", why_invalid=why[:600])
            if same:
                return same[0].id, False
            if not items:
                return 0, False
            answers = {}
            setups = {}
            for a in open_:
                setups.update((a.answers or {}).get("_grants") or {})
            if setups:
                answers["_grants"] = setups
            row = MailApproval.objects.create(
                user_id=user_id, org_id=org_id, case_id=case_id, fingerprint=fingerprint,
                proposed_action=action[:MAX_TEXT], proposed_reply="", asked_at=now,
                attempt_no=attempt, kind="asks", asks=items, answers=answers)
        return row.id, True

    def settle(self, user_id: str, org_id: str, approval_id: int, status: str, *,
               by: str, instruction: str = "") -> bool:
        """A decision taken, once: False when it was no longer pending."""
        from .models import MailApproval

        return bool(MailApproval.objects.filter(user_id=user_id, org_id=org_id,
                                                id=approval_id, status="pending")
                    .update(status=status, decided_at=time.time(), decided_by=by,
                            instruction=instruction[:MAX_TEXT]))

    def approvals(self, user_id: str, org_id: str, case_id: int) -> list:
        from .models import MailApproval

        # bounded: the decisions of one case
        return list(MailApproval.objects.filter(user_id=user_id, org_id=org_id,
                                                case_id=case_id).order_by("id"))

    def approval_told(self, user_id: str, org_id: str, approval_id: int) -> bool:
        from .models import MailApproval

        return bool(MailApproval.objects.filter(user_id=user_id, org_id=org_id,
                                                id=approval_id, notified_at=0)
                    .update(notified_at=time.time()))

    def remind_claim(self, user_id: str, org_id: str, approval_id: int) -> bool:
        from .models import MailApproval

        return bool(MailApproval.objects.filter(user_id=user_id, org_id=org_id,
                                                id=approval_id, status="pending",
                                                reminded_at=0)
                    .update(reminded_at=time.time()))

    # --- earlier attempts, frozen by Redo ------------------------------------------------

    def attempts_before(self, user_id: str, org_id: str, case_id: int) -> list:
        """Every superseded attempt of a case, oldest first (`MailCaseAttempt`)."""
        from .models import MailCaseAttempt

        # bounded: the attempts of one case
        return list(MailCaseAttempt.objects.filter(user_id=user_id, org_id=org_id,
                                                   case_id=case_id).order_by("number"))

    def attempt_windows(self, user_id: str, org_id: str, case_id: int
                        ) -> dict[int, tuple[float, float]]:
        from .models import MailCaseAttempt

        # bounded: the attempts of one case
        return {n: (float(a or 0), float(b or 0)) for n, a, b in
                MailCaseAttempt.objects.filter(user_id=user_id, org_id=org_id, case_id=case_id)
                .values_list("number", "started_at", "ended_at")}

    def supersede(self, user_id: str, org_id: str, case_id: int, *, expect: int, by: str,
                  instruction: str, fresh: dict) -> int:
        """Freeze attempt `expect` and move the case on to the next, once. 0 when not.

        One transaction, the case's row locked: the attempt's row is made from the case as it
        is, and the case moves on only from that very attempt, and only while it rests. A second
        press finds the number moved or the attempt's row there, and changes nothing.
        """
        from django.db import IntegrityError, transaction

        from .models import MailCase, MailCaseAttempt

        now = time.time()
        try:
            with transaction.atomic():
                case = self._q(user_id, org_id).select_for_update().filter(id=case_id).first()
                if case is None or case.attempt_no != expect or case.stage not in RESTING:
                    return 0
                started = (MailCaseAttempt.objects.filter(case_id=case_id)
                           .order_by("-number").values_list("ended_at", flat=True).first())
                snapshot = {f.attname: getattr(case, f.attname) for f in
                            MailCase._meta.concrete_fields
                            if f.attname not in ("id", "user_id", "org_id", "email")}
                snapshot["ledger"] = [a.as_dict() for a in ledger.rows(user_id, org_id,
                                                                        case_id, every=True)]
                MailCaseAttempt.objects.create(
                    user_id=user_id, org_id=org_id, case_id=case_id, number=expect,
                    started_at=float(started or case.created_at or 0), ended_at=now,
                    superseded_by=expect + 1, redone_by=by, redo_instruction=instruction,
                    end_stage=case.stage, snapshot=snapshot, effects=[])
                moved = self._q(user_id, org_id).filter(id=case_id, attempt_no=expect).update(
                    attempt_no=expect + 1, updated_at=now, **fresh)
                if not moved:
                    raise IntegrityError("the case moved on meanwhile")
        except IntegrityError:
            return 0
        return expect + 1

    # --- the trace and the owner's notes ------------------------------------------------------

    def trace(self, user_id: str, org_id: str, case_id: int, kind: str, *, mode: str = "",
              attempt: int = 0, **data) -> None:
        """One row of what went into or came out of a step (`MailCaseTrace`)."""
        from .models import MailCaseTrace

        try:
            MailCaseTrace.objects.create(user_id=user_id, org_id=org_id, case_id=case_id,
                                         at=time.time(), kind=kind, mode=mode,
                                         attempt=attempt, data=data)
        except Exception:  # noqa: BLE001 - the trace must never stop a case
            log.exception("could not keep a trace row for case %s", case_id)

    def traces(self, user_id: str, org_id: str, case_id: int) -> list[dict]:
        from .models import MailCaseTrace

        # bounded: one case's own trace
        return list(MailCaseTrace.objects.filter(user_id=user_id, org_id=org_id,
                                                 case_id=case_id)
                    .order_by("at", "id").values("id", "at", "kind", "mode", "attempt",
                                                 "data"))

    def note(self, user_id: str, org_id: str, case_id: int, kind: str, *, step: str = "",
             text: str = "", answer: str = "", **data) -> int:
        from .models import MailCaseNote

        row = MailCaseNote.objects.create(user_id=user_id, org_id=org_id, case_id=case_id,
                                          at=time.time(), kind=kind, step=step[:80],
                                          text=text[:MAX_TEXT], answer=answer[:MAX_REPLY],
                                          data=data)
        return row.id

    def notes(self, user_id: str, org_id: str, case_id: int) -> list[dict]:
        from .models import MailCaseNote

        # bounded: the notes on one case
        return list(MailCaseNote.objects.filter(user_id=user_id, org_id=org_id,
                                                case_id=case_id)
                    .order_by("at", "id").values("id", "at", "kind", "step", "text", "answer",
                                                 "data"))

    def listing(self, user_id: str, org_id: str, *, limit: int = 100) -> list:
        return list(self._q(user_id, org_id).order_by("-id")[:limit])
