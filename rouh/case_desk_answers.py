"""What a case's turns report, and what becomes of it.

`Answers` is one part of `mail_cases.CaseDesk`, which owns the store and the locks. It takes a
turn's report (`_outcome_taker`, `_clean_report`), writes the reading's asks to the ledger
(`_assessed`), goes on to the start or to the gate's message (`_go`), marks what the start
started (`_started`), and puts what the work needs on the ask it stops (`block_asks`, MAIL.md
D29). The turns themselves are `case_desk_turns.py`'s. What goes to the contact from here goes
through the one outbox (`mail_outbox.py`).
"""
from __future__ import annotations

import time

from . import case_files
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from . import trusted as trust
from .case_desk_briefs import clean_asks
from .case_desk_words import (MAX_REPLY, MAX_TEXT, _first_words, _ids_in, first_name, message_text,
                              reading_key, settled_reading, status_answer, text_of, unquoted)
from .case_desk_work import _handles_for, job_ids
from .case_state import (ASSESSING, BLOCKED, DONE, JUNKED, MERGED, NOTIFYING, REPLYING, RESTING,
                         WORKING)

RAISED_SAID = "The work needs what was not decided at the gate:"
#: What a run said it needs that is no need: they hold it, or no words of theirs ask for it (D34).
NOT_A_NEED_SAID = "Not a need, so nothing changed:"
#: The asks a reading again was given back as they were read before (D34).
SETTLED_SAID = "Read as before, since the words are the same:"
LATER_SAID = "A newer message in the same conversation was kept here as more context:"


class Answers:
    """What a turn's report does to its case: the ledger written, the asks started or stopped."""

    def _outcome_taker(self, who, case_id: int, mode: str, attempt: int, attempt_no: int = 1):
        """What `case_report` calls: the report onto the case, then the case moves. Only for the
        turn it was made for: the same step, the same try, the same attempt."""
        def take(args: dict) -> str:
            case = self.store.get(who.user_id, who.org_id, case_id)
            if case is None:
                return "That case is gone."
            if case.stage != self._STAGE_OF[mode] or case.attempts != attempt or \
                    case.attempt_no != attempt_no:
                return ("This case has already moved on, so that report was not used. Say in a "
                        "sentence what you did, and stop.")
            from . import grants

            report = self._clean_report(args, mode, grants.tree(who.org_id),
                                        message=message_text(case))
            if isinstance(report, str):
                return report
            if mode in (case.assessment or {}):
                return "A report for this is already kept. Say in a sentence what you did."
            named = args.get("reply_files")
            if mode != "assess" and named not in (None, "", []):
                files, refused = case_files.named(named, case.key)
                if refused:
                    return ("Not every file in reply_files can go with the answer: "
                            + " ".join(refused) + " Nothing was kept: fix reply_files, or "
                            "leave that file out, and call case_report again.")
                report["reply_files"] = files
            report["at"] = time.time()
            self.store.put(who.user_id, who.org_id, case_id,
                           assessment={**(case.assessment or {}), mode: report})
            if report.get("reply_files"):
                self.files_named(who, case, report["reply_files"], by="the start")
            from . import llmlog

            self.store.trace(who.user_id, who.org_id, case_id, "report", mode=mode,
                             attempt=attempt, report=report, raw=args,
                             turn_id=str((llmlog._ABOUT.get() or {}).get("turn_id") or ""))
            self.store.event(who.user_id, who.org_id, case_id, case.stage,
                             f"Rouh reported: {report.get('outcome') or ''}.")
            self._live.pop(case_id, None)
            loop = self._loop
            if loop is not None:
                loop.call_soon_threadsafe(self.advance_soon, who, case_id)
            nxt = {"assess": "judges each ask from the grants",
                   "carry_out": "tells them what was started and what waits"}[mode]
            return (f"Kept. Rouh's code {nxt}; you send nothing. Say here in one or two "
                    "sentences what you did, and stop.")
        return take

    #: How the case's history says which files the reply is to carry (`case_trace` reads it).
    FILES_SAID = "Files for the reply"

    def files_named(self, who, case, files: list[dict], *, by: str) -> None:
        """The files the work named for the answer, onto the case: they replace the last list."""
        kept = [{**one, "by": by, "at": time.time()} for one in files]
        self.store.put(who.user_id, who.org_id, case.id, reply_files=kept)
        self.store.event(who.user_id, who.org_id, case.id, case.stage,
                         f"{self.FILES_SAID}, named by {by}: {case_files.said(kept)}.")
        self.store.trace(who.user_id, who.org_id, case.id, "files", mode=by,
                         attempt=case.attempts, files=kept)

    @staticmethod
    def _clean_report(args: dict, mode: str, tree=None, *, message: str = "") -> dict | str:
        """A turn's report as kept, or what is wrong with it for the model to fix. `message` is
        the words of the message, which a hard limit's effect_words must be in (D34)."""
        from . import grants

        outcome = str(args.get("outcome") or "").strip()
        # The reading's older words for "it has asks" are taken as that, and the start's older
        # words for what it did as started: each ask says what became of it.
        if mode == "assess" and outcome in ("done", "needs_work", "needs_approval"):
            outcome = "asks"
        if mode == "carry_out" and outcome in ("done", "waiting_on_job", "blocked", ""):
            outcome = "started"
        allowed = {"assess": ("asks", "no_action", "junk"), "carry_out": ("started",)}[mode]
        if outcome not in allowed:
            return (f"outcome has to be one of {', '.join(allowed)} here. Nothing was kept; "
                    "call case_report again.")

        def text(key: str, most: int = MAX_TEXT) -> str:
            return str(args.get(key) or "").strip()[:most]

        asks: list[dict] = []
        if mode == "assess":
            if outcome == "asks" and not args.get("same_request_as"):
                kept, wrong = clean_asks(args.get("asks"), tree or grants.seed_tree(),
                                         message=message)
                if wrong:
                    return wrong + " Nothing was kept; call case_report again."
                if not kept:
                    return ("Split the message into its asks in asks: each quoted in their own "
                            "words, with the capability that does it (communication.reply for an "
                            "answer alone), a hard_limit, or unsupported. Nothing was kept; call "
                            "case_report again.")
                asks = [a.as_dict() for a in kept]
        results, needs = [], []
        if mode != "assess":
            for one in args.get("asks") or []:
                if isinstance(one, dict) and str(one.get("id") or "").strip():
                    results.append({"id": str(one["id"]).strip().strip("[]")[:40],
                                    "started": one.get("started") is True,
                                    "work": text_of(one.get("work"), 300),
                                    "done": one.get("done") is True,
                                    "evidence": text_of(one.get("evidence"), 1500),
                                    "why": text_of(one.get("why"), 600)})
            for one in args.get("needs") or []:
                if isinstance(one, str):
                    one = {"what": one}
                if isinstance(one, dict) and text_of(one.get("what"), 600):
                    # What the work needs, in its words: never a grant it writes (D35).
                    needs.append({"what": text_of(one.get("what"), 600),
                                  "ask": str(one.get("ask") or "").strip().strip("[]")[:40],
                                  "need": text_of(one.get("need"), 60).lower()})
        return {
            "outcome": outcome,
            "addressed_to_rouh": bool(args.get("addressed_to_rouh")) if mode == "assess"
            else True,
            "summary": text("summary"), "checked": text("checked"),
            "language": ledger.language_of(args.get("language")) if mode == "assess" else "",
            "asks": asks if mode == "assess" else results,
            "inbox_scope": (str(args.get("inbox_scope") or "").strip().lower()
                            if str(args.get("inbox_scope") or "").strip().lower()
                            in trust.INBOX_SCOPES else ""),
            "inbox_from": [" ".join(str(e).split())[:200] for e in
                           (args.get("inbox_from") or []) if str(e).strip()][:20]
            if isinstance(args.get("inbox_from"), list) else [],
            "inbox_search": text("inbox_search", 500),
            "reply": text("reply", MAX_REPLY),
            "leaves_open": text("leaves_open", 500),
            "blocker": text("blocker"), "evidence": text("evidence"),
            "needs": needs[:10],
            "status_only": args.get("status_only") is True if mode == "assess" else False,
            "same_request_as": text("same_request_as", 64) if mode == "assess" else "",
            "reply_by_email": args.get("reply_by_email") is True if mode == "assess" else False,
            "reply_email": text("reply_email", 254) if mode == "assess" else "",
            "reply_subject": text("reply_subject", 200) if mode == "assess" else "",
        }

    # --- the reading: the ledger written --------------------------------------------------

    async def _assessed(self, who, case, report: dict) -> bool:
        from . import grants

        contact = await self._db(self.contact_of, who, case)
        tree = await self._db(grants.tree, who.org_id)
        outcome = str(report.get("outcome") or "")
        if outcome == "junk" and contact is not None and contact.implicit:
            await self._junk(who, case, report)
            return False
        same_as = str(report.get("same_request_as") or "").strip()
        if same_as:
            candidates = await self._db(self._same_candidates, who, case)
            target = next((c for c in candidates if c.key == same_as), None)
            if target is not None:
                await self.attach(who, case, target, why="Rouh's reading found it is the same "
                                                         "request")
                return False
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           f"The reading said it is the same request as {same_as}, which is not "
                           "one of their open requests from the last minutes, so it is a case "
                           "of its own.")
        await self._later_context(who, case, report)
        if report.get("status_only") is True and contact is not None and contact.trusted \
                and not contact.implicit:
            owner = await self._db(self._owner, who)
            answer = await self._db(status_answer, who.user_id, who.org_id, contact, case.id,
                                    owner=owner)
            ask = ledger.Ask(ident=ledger.ident_of("status"), quote=_first_words(case), n=1,
                             label="where your requests stand", grant=ledger.NONE)
            judged = await self._db(self._judged, who, case, contact, [ask], tree)
            await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
            await self._db(self.store.move, who.user_id, who.org_id, case.id, REPLYING,
                           "They asked only where their requests stand: answered from Rouh's "
                           "records, with the status of each.",
                           route="status", approved_reply=answer, proposed_reply=answer)
            return True
        read = [ledger.Ask.of(a) for a in report.get("asks") or []]
        # The same words read again are read as they were: an ask already understood keeps what
        # it was made (D34), unless the message or the owner's words for it changed.
        settled = settled_reading(case, same_words=True)
        kept = ledger.keep_settled(read, settled)
        if settled and any(a.as_dict() != b.as_dict() for a, b in zip(read, kept)):
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           SETTLED_SAID + " " + "; ".join(
                               f"\"{text_of(b.named, 90)}\"" for a, b in zip(read, kept)
                               if a.as_dict() != b.as_dict())[:MAX_TEXT])
        read = kept
        old = await self._db(self._asks, who, case.id, every=True)
        merged = ledger.merge_reading(old, read, attempt=case.attempt_no)
        fresh = await self._db(self.store.get, who.user_id, who.org_id, case.id)
        await self._db(self.store.put, who.user_id, who.org_id, case.id, assessment={
            **((fresh.assessment if fresh is not None else case.assessment) or {}),
            "reading": {"key": reading_key(case), "at": time.time(),
                        "asks": ledger.settled_of(merged)}})
        # Judged against this reading, now the settled one.
        case = await self._db(self.store.get, who.user_id, who.org_id, case.id) or case
        judged = await self._db(self._judged, who, case, contact, merged, tree)
        await self._db(ledger.write, who.user_id, who.org_id, case.id, judged)
        reply = str(report.get("reply") or "").strip() if report.get("addressed_to_rouh") else ""
        await self._db(self.store.put, who.user_id, who.org_id, case.id, route="asks",
                       proposed_reply=reply, approved_reply=reply)
        await self._db(self.store.trace, who.user_id, who.org_id, case.id, "ledger",
                       mode="assess", attempt=case.attempts, asks=[a.as_dict() for a in judged],
                       contact=contact.snapshot() if contact is not None else None,
                       held=sorted(tree.held(contact)) if contact is not None else [])
        live = ledger.live(judged)
        if live:
            await self._db(self.store.event, who.user_id, who.org_id, case.id, ASSESSING,
                           "The ledger: " + "; ".join(
                               f"\"{a.named[:100]}\" {ledger.WORDS[a.status].lower()}"
                               for a in live)[:MAX_TEXT])
        if outcome == "no_action" and not live:
            await self._db(self.store.move, who.user_id, who.org_id, case.id, NOTIFYING,
                           "Nothing to do or answer: " + (str(report.get("summary") or "")
                                                          or "Rouh found nothing it asks."),
                           route="nothing", outcome="Nothing needed doing, and nothing was sent.")
            return True
        await self.sync_decision(who, case.id)
        return await self._go(who, case.id)

    async def _go(self, who, case_id: int, said: str = "") -> bool:
        """The next step from the ledger: the start for what is allowed or approved, else the
        gate's message, which says what waits and answers what was only a question (D18)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        asks = await self._db(self._asks, who, case_id)
        todo = ledger.to_do(asks)
        # The permission of a task they hold is what they asked for: done here, never handed to
        # a run, which would find nothing to do but say they need it (Petar, 21 October 2026).
        access = [a for a in todo if a.access]
        if access:
            # What it lets them do now goes with it, in their language, into what they are told.
            contact = await self._db(self.contact_of, who, case)
            levels = await self._db(self._task_levels, who, contact, access)
            access = [ledger.access_done(a, attempt=case.attempt_no, tasks=levels,
                                         language=self._language(case)) for a in access]
            await self._db(ledger.write, who.user_id, who.org_id, case_id, access)
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           "Done by the gate, with nothing run: " + "; ".join(
                               f"\"{text_of(a.named, 120)}\": {a.evidence[-1]['said']}"
                               for a in access))
            asks = await self._db(self._asks, who, case_id)
            todo = ledger.to_do(asks)
        work = [a for a in todo if not a.answer_only]
        if work:
            await self._db(self.store.move, who.user_id, who.org_id, case_id, WORKING,
                           (said + " " if said else "") + f"Starting {len(work)} ask"
                           + ("s" if len(work) != 1 else "") + " now, with only their grants: "
                           + "; ".join(f"\"{a.named[:120]}\"" for a in work)[:1200],
                           attempts=0, turn_started_at=0, job_id="", work_report={},
                           follow_up={}, verified_at=0, verified_said="")
            return True
        if not (case.approved_reply or "").strip() and (case.proposed_reply or "").strip():
            # Run again with nothing to start: the answer written for it before.
            await self._db(self.store.put, who.user_id, who.org_id, case_id,
                           approved_reply=case.proposed_reply)
        await self._db(self.store.move, who.user_id, who.org_id, case_id, REPLYING,
                       (said + " " if said else "") + (
                           "Nothing to start: only an answer goes now." if todo else
                           "Nothing can start now: what it asks waits for you."
                           if ledger.waiting(asks) else "Nothing more to start now."))
        return True

    async def _later_context(self, who, case, report: dict) -> None:
        """A newer message kept on the earlier open cases of its conversation as more context.
        It lapses nothing and runs nothing (D6): what changed is the newer case's own."""
        from .models import MailCase

        if not case.thread_id:
            return
        # bounded: the open cases of one conversation
        older = await self._db(lambda: list(
            MailCase.objects.filter(user_id=who.user_id, org_id=who.org_id,
                                    thread_id=case.thread_id, created_at__lt=case.created_at)
            .exclude(id=case.id).exclude(stage__in=(DONE, BLOCKED, MERGED, *JUNKED))
            .order_by("id")))
        summary = " ".join(str(report.get("summary") or "").split())[:400].rstrip(". ")
        words = " ".join(unquoted((case.email or {}).get("body") or "").split())[:300]
        for one in older:
            later = [x for x in one.later or [] if isinstance(x, dict)]
            if any(x.get("key") == case.key for x in later):
                continue
            later.append({"key": case.key, "at": case.created_at, "summary": summary,
                          "words": words})
            await self._db(self.store.put, who.user_id, who.org_id, one.id, later=later[-10:])
            await self._db(self.store.event, who.user_id, who.org_id, one.id, one.stage,
                           f"{LATER_SAID} \"{summary or words}\". It is a case of its own: "
                           f"{self.page_link(case.key)}")

    # --- the start: each ask let through, started as ordinary work (D18) ----------------------

    async def _started(self, who, case, report: dict) -> bool:
        """The start's report: each ask it was given marked started with the work it was
        started as, done when it was done at once or found done already, or failed with why it
        could not start; what it needs that the gate did not decide put on the ask it stops,
        which then waits for the owner (D29). Then the gate's message. The case never waits for any
        of the work, and never looks at how it went."""
        handles = [h for h in (case.work_report or {}).get("handles") or [] if isinstance(h, dict)]
        await self._db(self.store.put, who.user_id, who.org_id, case.id,
                       work_report={**report, "handles": handles})
        asks = await self._db(self._asks, who, case.id)
        todo = [a for a in asks if a.status in (ledger.ALLOWED, ledger.APPROVED)
                and not a.answer_only and not a.access]
        results = {r["id"]: r for r in report.get("asks") or []}
        used: set[int] = set()
        changed = []
        for a in todo:
            got = results.get(a.ident) or {}
            work = _handles_for(a, got, handles, used, len(todo))
            changed.append(ledger.started_as(a, got, work, attempt=case.attempt_no,
                                             ids=_ids_in(got.get("evidence") or "")))
        if changed:
            await self._db(ledger.write, who.user_id, who.org_id, case.id, changed)
        if report.get("needs"):
            # A need that names no ask stops the one that could not start, if one did not.
            among = [a.ident for a in changed if a.status == ledger.FAILED] + \
                [a.ident for a in changed if a.status != ledger.FAILED]
            await self._block(who, case.id, report["needs"], by="the start", tell=False,
                              among=among)
        asks = {a.ident: a for a in await self._db(self._asks, who, case.id)}
        said = [f"\"{text_of(a.named, 90)}\" {ledger.WORDS[a.status].lower()}"
                + (f" as {a.work[-1].get('title')}" if a.work and a.status == ledger.STARTED
                   else f": {a.why}" if a.status == ledger.WAITING else "")
                for a in (asks.get(c.ident, c) for c in changed)]
        content = str(report.get("reply") or "").strip()
        if content:
            await self._db(self.store.put, who.user_id, who.org_id, case.id,
                           approved_reply=content[:MAX_REPLY])
        elif not (case.approved_reply or "").strip() and (case.proposed_reply or "").strip():
            await self._db(self.store.put, who.user_id, who.org_id, case.id,
                           approved_reply=case.proposed_reply)
        await self._db(self.store.move, who.user_id, who.org_id, case.id, REPLYING,
                       ("The start: " + "; ".join(said) + ". From here the work has them."
                        if said else "Nothing was started.")[:MAX_TEXT])
        return True

    async def _adopt(self, who, case) -> bool:
        """A case caught in a step of the old loop after its work had started - waiting on a job,
        being checked or being fixed - put where the gate model has it (D18): the asks that work
        was doing are started, with the jobs it knew of, and it rests. Nothing runs and nothing
        is sent."""
        jobs = job_ids(case)
        handles = [{"kind": "job", "ref": j, "title": f"Job {j}", "at": time.time()}
                   for j in jobs] or [{"kind": "note", "ref": "", "at": time.time(),
                                       "title": "Started before 12 October 2026"}]
        asks = await self._db(self._asks, who, case.id)
        moved = []
        for a in asks:
            if a.status not in (ledger.ALLOWED, ledger.APPROVED):
                continue
            if a.answer_only:
                a.status, a.why = ledger.DONE, "Answered before the gate model."
            else:
                a.status, a.work = ledger.STARTED, handles
                a.why = "Started before the gate model; its work has it."
            moved.append(a)
        if moved:
            await self._db(ledger.write, who.user_id, who.org_id, case.id, moved)
        self._live.pop(case.id, None)
        started = sum(1 for a in moved if a.status == ledger.STARTED)
        await self._rest(who, case.id, f"Moved onto the gate model: {started} ask"
                                       f"{'s' if started != 1 else ''} its work was doing "
                                       "marked started. Nothing ran and nothing was sent.")
        return False

    # --- the one way back to the gate: what the work needs (D18, 4; D29) --------------------

    async def block_asks(self, who, case_id: int, needs: list[dict], *, by: str,
                         among: list[str] | None = None) -> list:
        """What a started ask's work needs that the gate did not decide - a grant they do not
        hold, a hard limit, a task they may not change - put on the ask it stops, which waits
        for the owner in the case's decision, and the contact told what waits. Never a new ask:
        asks come only from the sender's own words (D29). A failure or poor work never comes
        here."""
        async with self._lock(case_id):
            return await self._block(who, case_id, needs, by=by, tell=True, among=among)

    @staticmethod
    def _stopped(asks: list[ledger.Ask], one: dict, among: list[str]) -> ledger.Ask | None:
        """The ask a need stops: the one it names, else the only one the work was doing, else
        the one of them about the task it names, else the first of them as `among` orders them
        (the start puts the ones it could not start first); None when the work was doing
        none."""
        live = [a for a in asks if not a.gone and a.source != "work"]
        named = str(one.get("ask") or "").strip()
        hit = next((a for a in live if named and a.ident == named), None)
        if hit is not None:
            return hit
        doing = sorted((a for a in live if a.ident in among), key=lambda a: among.index(a.ident))
        if len(doing) == 1:
            return doing[0]
        task = ledger.TASK_NEED.match(str(one.get("need") or ""))
        if task:
            about = [a for a in doing or live if a.task == task.group(1)]
            if len(about) == 1:
                return about[0]
        # Work done for several asks at once that does not say which it stops: the first.
        return doing[0] if doing else None

    async def _block(self, who, case_id: int, needs: list[dict], *, by: str, tell: bool,
                     among: list[str] | None = None) -> list:
        """What the work needs, put on the asks it stops. A need is only what the gate did not
        decide (D34): one they hold already - a grant, the task's level - changes nothing, and
        a hard limit nobody's words asked for is no hard limit, so neither relabels the ask nor
        becomes a decision. What the work made of the ask stands: done is done, and a failure is
        tried again by itself."""
        from . import case_actions, grants

        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        if case is None:
            return []
        asks = await self._db(self._asks, who, case_id)
        tree = await self._db(grants.tree, who.org_id)
        contact = await self._db(self.contact_of, who, case)
        first = first_name((contact.name if contact is not None else "") or case.sender_name)
        among = list(among or [])
        put: dict[str, ledger.Ask] = {}
        loose, dropped, done = [], [], {}
        for one in needs or []:
            what = " ".join(str((one or {}).get("what") or "").split())
            if not what:
                continue
            need = ledger.limit_of(str(one.get("need") or "").strip().lower())
            if need not in grants.HARD_LIMITS and not ledger.TASK_NEED.match(need):
                # A grant that is not there is no grant: proposed as one instead.
                need = tree.resolve(need)
            a = self._stopped([put.get(x.ident, x) for x in asks], one, among)
            if a is None:
                loose.append(what)
                continue
            if need in grants.HARD_LIMITS and not case_actions.asks_for(need, a.quote):
                # Nothing they wrote asks for that effect: the run inferred it (a contact's "talk to
                # you in the interface" read as his accounts and passwords, decision 323).
                dropped.append((a, what, f"nothing in their words asks for {need}"))
                continue
            b = ledger.blocked(put.get(a.ident, a), what, need=need, attempt=case.attempt_no)
            now = (await self._db(self._judged, who, case, contact, [b], tree))[0]
            if now.status in (ledger.ALLOWED, ledger.APPROVED):
                # What it says it needs, they hold: no need at all.
                if now.access:
                    done[a.ident] = ledger.access_done(
                        now, attempt=case.attempt_no, language=self._language(case),
                        tasks=await self._db(self._task_levels, who, contact, [now]))
                dropped.append((a, what, f"{first} holds it already"))
                continue
            put[a.ident] = b
        if loose:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           f"{RAISED_SAID} " + "; ".join(f"\"{text_of(w, 160)}\" ({by})"
                                                         for w in loose)
                           + ". It names no ask of theirs, so it is kept here and asks nothing.")
        if dropped:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           f"{NOT_A_NEED_SAID} " + "; ".join(
                               f"\"{text_of(a.named, 90)}\" ({by}): \"{text_of(w, 200)}\", "
                               f"as {why}" for a, w, why in dropped)
                           + ". The ask stays as it was read.")
        for ident, a in done.items():
            if ident not in put:
                put[ident] = a
        if not put:
            if dropped and case.stage in RESTING and case.stage not in (*JUNKED, MERGED):
                await self.sync_decision(who, case_id)
            return []
        # A permission done here is done, and the judge leaves what is done as it is.
        judged = await self._db(self._judged, who, case, contact, list(put.values()), tree)
        await self._db(ledger.write, who.user_id, who.org_id, case_id, judged)
        await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                       f"{RAISED_SAID} " + "; ".join(
                           f"\"{text_of(a.named, 120)}\" ({by}) "
                           f"{ledger.WORDS[a.status].lower()}: {a.why}" for a in judged))
        if case.stage in RESTING and case.stage not in (*JUNKED, MERGED):
            await self._rest(who, case_id, "The work stopped at what waits for you.")
            if tell:
                await self._tell_blocked(who, case_id, judged)
        else:
            await self.sync_decision(who, case_id)
        return judged

    async def _tell_blocked(self, who, case_id: int, blocked: list[ledger.Ask]) -> None:
        """The contact told which of their asks waits for the owner now, through the outbox (D18,
        4; D29)."""
        case = await self._db(self.store.get, who.user_id, who.org_id, case_id)
        contact = await self._db(self.contact_of, who, case)
        if contact is None or contact.implicit or not contact.trusted or \
                not ((case.assessment or {}).get("assess") or {}).get("addressed_to_rouh"):
            return
        text = ledger.blocked_email(blocked, language=self._language(case),
                                    owner=await self._db(self._owner, who),
                                    first=first_name(contact.name or case.sender_name))
        if not text:
            return
        asks = await self._db(self._asks, who, case_id)
        sent = await outbox.send(self, who, case, kind=outbox.GATE, text=text, asks=asks,
                                 contact=contact)
        for one in sent:
            await self._db(self.store.event, who.user_id, who.org_id, case_id, case.stage,
                           (f"Told them what more waits for you ({one.channel}, "
                            f"{one.message_id})." if one.ok else
                            f"Waits to go on {one.channel}: {one.error}" if one.state == "held" else
                            f"Not told on {one.channel}: {one.error}")[:MAX_TEXT])
