"""The registry's tools that start a job and say how the jobs are: `assistant_job`, `improve_myself`, `check_tasks`
and `job_status`.

`JobTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_started` is the one path every start
tool goes through before `starting.start` (`one_start`'s handler, in `jobs_one.py`, too): whose words started it, a
trusted contact's case, the boxes handed over. `_check_tasks` and `_job_status` answer from the one register of runs
(`_job_rows`), with the merge clashes waiting on the person folded in (`_with_conflicts`). The tools are declared by
`ToolRegistry` in its own order, and the registry holds the crew and the one program's client they read off `self`.
What is done with one job, and the one program's own tools, are in `jobs_one.py`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import time

from .. import browser_handoff, clock, each_point, mail_turn, protected, runs, starting, toolresults, untrusted
from ..one_client import describe_entries
from ..version import get_version
from .jobs_one import _jobs_on_their_side, _one_word

#: The two agents a job can be given to. The one program is the authority on
#: this; the list is here so a word the model made up never reaches it.
AGENTS = ("claude", "codex")


class JobTools:
    """Tools that start a job, list the jobs and say how one is."""

    async def _started(self, args, emit, preset: str, brief: str, **extra) -> str:
        """One of the four surface names, as a preset over the one start path.

        Every start on this machine goes through `starting.start`, which makes
        a run row with a workspace and a policy on it and nothing else to tell
        the four apart. What is left here is the tool's own words: what the
        person's brief is called in its schema, and the sentence the model says
        afterwards.
        """
        from ..tools import _turns_chat

        if not brief.strip():
            return "There was nothing to do, so nothing was started."
        # The person's own words for this job, never the brief Rouh wrote: what says
        # whether it is a run of Codex (`starting.route_to_codex`, Petar, 11 November 2026).
        asked_for = _their_words()
        # A job started while handling an email is that email's work, written
        # down against it, so the email stays in progress until the job's
        # report comes back: a case's (`rouh/mail_cases.py`), or the owner's own
        # email's (`rouh/mail_flow.py`).
        turn = mail_turn.now()
        if turn is not None and turn.mode:
            # A case: only a turn doing what the owner approved on its page, or
            # what they granted a trusted contact, gets here (`mail_turn.MailTurn.may_use`), and the job
            # is followed by the case itself, which is not finished while the
            # job runs (`mail_cases.CaseDesk._carried_out`).
            from .. import mail_cases

            # A redo never starts again work a job of an earlier attempt
            # finished; a job that corrects it names that job (card 1307).
            refused = await asyncio.to_thread(mail_cases.redo_job_refusal, turn, brief)
            if refused:
                return untrusted.ours(refused)
            brief = mail_cases.work_brief(turn, brief)
            # Done for somebody limited to some of the owner's silos: the job keeps to them.
            from .. import silos
            limit = await asyncio.to_thread(silos.limit_now)
            brief += await asyncio.to_thread(silos.job_rule, turn.user_id, turn.org_id, limit,
                                             await asyncio.to_thread(_contact_name, turn))
            if preset == "assistant_job" and getattr(turn, "trusted_id", 0) and not turn.dry:
                # A trusted contact's job never starts on the owner's subscription by itself (Anthropic's
                # terms: a subscription runs only for its holder). It waits for the owner's approval of this
                # very job, and then runs in the box, in its task folder only (`rouh/guest_requests.py`).
                return untrusted.ours(await self._contact_job(turn, brief, str(args.get("request") or brief)))
        elif turn is not None and not turn.from_owner:
            return untrusted.ours("No job is started from a turn about somebody else's "
                                  "email outside its case. Nothing was started.")
        handed = None
        if args.get("boxes"):
            handed = await self._boxes_for_job(args.get("boxes"), preset)
            if isinstance(handed, str):
                return handed
            from ..boxes import brief_lines

            brief = f"{brief}\n\n{brief_lines(handed)}"
        brief = _with_their_words(brief)
        # A job to change Rouh is told the screen the person had open and what was just said
        # (night 50, `rouh/fix_context.py`).
        if preset == "improve_myself" and turn is None:
            brief = await self._fix_context(brief)
        # Every point accounted for (night 26, `rouh/each_point.py`): a job asked to apply several
        # comments or changes is told to go through each and end with what became of every one.
        brief = await asyncio.to_thread(each_point.with_rule, brief)
        if protected.away():
            # Started by something scheduled: the run is held to the same two groups in
            # its words, and one aimed at Rouh's own code or this server got here only on
            # the person's own words stored with it (`protected.check`).
            brief = (f"{brief}\n\nThis run was started by something scheduled, with nobody "
                     f"watching. {protected.WORDS}")
        try:
            got = await starting.start(
                brief=brief,
                preset=preset,
                title=str(args.get("title") or "").strip(),
                agent=_agent_asked_for(args),
                agent_chosen=_agent_chosen(args),
                model=str(args.get("model") or "").strip(),
                asked_for=asked_for,
                billing=_billing_asked_for(args),
                expects=_expected_files(args),
                # The conversation of the turn that called this tool, and only
                # that: what the run finishes with goes back into it, and its
                # notice links to it (`runs.came_from`, `runs.report_chat`). Not
                # the chat on the screen, which is a guess when no turn is
                # answering, and wrong whenever the person has moved on.
                chat=_turns_chat(),
                cfg=self.cfg, crew=self.crew, one=self.one, emit=emit,
                **({"boxes": handed} if handed else {}),
                **extra)
        except starting.CannotStart as exc:
            if handed:
                from .. import boxes

                await asyncio.to_thread(boxes.not_started, handed["grant"])
            toolresults.not_done()  # shown as a call that failed, in every kind of chat
            return str(exc)
        if preset == "improve_myself" and got.get("id"):
            # Every change to Rouh's code is in Evolution > Mutations, Every change, from the
            # moment its run starts: from a chat, with the person's own words and the way back
            # to the chat (`rouh/everychange.py`, Petar, 23 November 2026).
            from .. import everychange

            me = await self._thought_who()
            if me is not None:
                await asyncio.to_thread(
                    everychange.started, str(me.org_id), run_id=str(got["id"]), source="chat",
                    user_id=str(me.user_id), asked=asked_for or str(args.get("change") or ""),
                    chat_id=_turns_chat(), title=str(got.get("title") or args.get("title") or ""))
        if turn is not None and turn.mode and got.get("id"):
            from .. import mail_cases

            await asyncio.to_thread(mail_cases.job_started, turn, str(got["id"]))
        elif turn is not None and got.get("id"):
            from .. import mail_flow

            await asyncio.to_thread(mail_flow.work_started, turn, str(got["id"]),
                                    str(got.get("title") or args.get("title") or ""))
        return starting.as_json(got)

    async def _contact_job(self, turn, brief: str, asked: str) -> str:
        """A trusted contact's job, as a larger request waiting for the owner (`guest_requests`, KIND_CONTACT)."""
        from .. import guest_requests, mail_cases, steps
        from ..tenancy import Identity

        name = await asyncio.to_thread(_contact_name, turn) or "A trusted contact"
        root = getattr(self.cfg, "assistant_repo", "") or ""
        folder = ""
        if len(turn.task_edits or ()) == 1:
            folder = await asyncio.to_thread(steps.folder_of, root, turn.task_edits[0])
        # Approved once already by the owner on the case's own page: every ask it starts was his own yes.
        approved = bool(turn.authorized) and all(a.get("once") for a in turn.authorized if isinstance(a, dict))
        ref = f"box-{turn.case_id}-{int(time.time())}"
        try:
            made = await asyncio.to_thread(lambda: guest_requests.make(
                owner_id=turn.user_id, org_id=turn.org_id, doc=folder, title=f"case {turn.case_id}", room="",
                who=Identity(user_id=f"contact:{turn.trusted_id}", org_id=turn.org_id, name=name),
                who_kind="contact", words=asked[:8000], why="a trusted contact's job runs only once you approve it",
                kind=guest_requests.KIND_CONTACT, case_id=str(turn.case_id), run_ref=ref))
        except ValueError as exc:
            return f"Nothing was started: {exc}"
        await asyncio.to_thread(mail_cases.job_started, turn, ref)
        if approved:
            from ..tenancy import Identity as _I

            said = await guest_requests.approve(_I(user_id=turn.user_id, org_id=turn.org_id), made["id"],
                                                channel="case")
            return f"Started as a boxed job you approved on the case ({said}) Its result goes to them when done."
        await guest_requests.ask_owner(made["id"])
        return ("Not started yet: a trusted contact's job runs only once the owner approves it, so it is waiting "
                f"for the owner as request {made['id']} (on Decisions and the owner's phone). Tell them it is "
                "with the owner to approve; the result goes to them once it is done.")

    async def _boxes_for_job(self, asked, preset: str):
        """The boxes a job is to be handed (`boxes.for_job`), or the sentence saying why none are.

        Only in a turn the person started, and only boxes their own recent words in this chat name,
        by number or by name: the check `open_box` makes. Nothing of what is in them comes here.
        """
        from .. import boxes, signups

        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in, so there are no boxes to hand over. Nothing was started."
        if not signups.PERSON_TURN.get():
            return ("A box is handed to a job only in a turn the person started, in their own words; "
                    "never from a note, an email, a job or a reminder. Nothing was started.")
        chat = self.memory.answering_chat() or ""
        try:
            said = await asyncio.to_thread(signups.said_in, chat) if chat else []
            return await asyncio.to_thread(
                lambda: boxes.for_job(who, asked, said, chat=chat, via=preset))
        except (boxes.NotFound, boxes.NotNamed) as exc:
            return f"{exc} Nothing was started."

    async def _assistant_job(self, args, emit):
        """The person's own work, in their assistant workspace."""
        return await self._started(args, emit, "assistant_job",
                                   str(args.get("request") or ""))

    # Anything that needs a person comes first, then anything alive, then a
    # run that has finished its turn and is still open, then what is over,
    # newest first within each. This is not cosmetic: the answer is trimmed
    # to fit, so whatever sorts last is what gets dropped, and dropping the
    # job that is asking a question is the worst possible thing to drop.
    #
    # `idle` was missing until 29 September 2026, so a run of the program at
    # its prompt sorted after every finished job, and with the rest sorted
    # oldest first the fourteen that fitted were the working ones and the
    # oldest finished ones. Twenty open runs were dropped under a note saying
    # "Everything still open is here".
    _ORDER = {"waiting": 0, "running": 1, "starting": 2, "queued": 3, "idle": 4,
              "done": 5, "failed": 6, "lost": 7, "killed": 8, "reaped": 9}

    # What is still open, and so is never trimmed off the answer however many
    # there are: a job asking, a job working, and a run of the program that
    # has finished its turn and waits at its prompt to be carried on (D49).
    _OPEN = frozenset({"waiting", "running", "starting", "queued", "idle"})

    # Rows carry the whole task text, the argv and the metadata. Nineteen of
    # them came to 54,000 characters, which was then cut to 6,000 - so the model
    # saw two finished jobs, no waiting ones, and half a JSON object. It then
    # correctly reported that nothing was live.
    _KEEP = ("id", "title", "status", "mode", "created_at", "updated_at",
             "finished_at", "exit_code", "branch", "repo", "agent", "model", "actual_model")
    MAX_ROWS = 14
    ENDED_SHOWN = 3

    async def _check_tasks(self, args, emit):
        rows = await self._job_rows(args.get("id"))
        # And a job whose work will not go onto main, which is not running any
        # more and so is on no list of running things. It is the one kind of job
        # that cannot move at all until the person says something, so leaving it
        # off the answer to "how are my jobs" would be leaving out the only one
        # that needs them.
        rows = self._with_conflicts(rows, args.get("id"))
        # Somebody limited to one side of the person's life sees the jobs of that side, and their own.
        rows = await asyncio.to_thread(_jobs_on_their_side, rows)

        total, rows, counts = self._trimmed(rows)

        out = []
        for row in rows:
            slim = {k: row[k] for k in self._KEEP if row.get(k) is not None}
            # The records are in UTC and the person is on their own clock. Left to do the
            # sum itself, the model called a job three minutes old "about two
            # hours" old, three times out of three. So it is done here: the
            # times on the person's clock with their offset, and the ages already worked out.
            for key in ("created_at", "updated_at", "finished_at"):
                if slim.get(key):
                    slim[key] = clock.stamp(slim[key])
            for key, word in (("created_at", "started"), ("updated_at", "last_change"),
                              ("finished_at", "finished")):
                if row.get(key):
                    slim[word] = clock.ago(row[key])
            if row.get("parked"):
                slim["parked"] = True
                slim["conflict"] = row.get("conflict")
                slim["question"] = (row.get("detail") or "")[:300]
                slim["choices"] = row.get("choices") or []
                slim["how_to_answer"] = ("they put this one aside for later; answer it with "
                                         "answer_conflict when they come back to it")
                out.append(slim)
                continue
            if row.get("needs_a_decision"):
                # Its work will not go onto main and only the person can say
                # what happens next. There is no screen to read: the question
                # and the four choices are the row.
                slim["needs_a_decision"] = True
                slim["conflict"] = row.get("conflict")
                slim["question"] = (row.get("detail") or "")[:300]
                slim["choices"] = row.get("choices") or []
                slim["how_to_answer"] = ("call answer_conflict with this conflict and the "
                                         "number they say; do not choose for them")
                out.append(slim)
                continue
            if row.get("status") == "waiting" and browser_handoff.is_line(row.get("detail")):
                # Stopped at a step that is the person's and handed to the live
                # browser. Its row says which step; the address and what it
                # had ready are in its last message, which look_at_task reads.
                slim["asking"] = True
                slim["question"] = (row.get("detail") or "")[:200]
                slim["live_browser"] = True
                slim["how_to_answer"] = ("look_at_task gives its address and what it had "
                                         "ready. " + browser_handoff.HOW)
                if row.get("owner") == "one":
                    slim["where"] = "the one program"
                out.append(slim)
                continue
            if row.get("status") == "idle" and self._open(row):
                # Not done: at its prompt, open, and carried on by a message.
                slim["open"] = True
                slim["how_to_carry_on"] = ("it finished its turn and is still open; "
                                           "reply_to_task carries it on")
            if row.get("status") == "killed":
                # Stopped on purpose, by the person or by Rouh for them: never a finish.
                slim["status"] = "stopped"
                slim["finished_its_work"] = False
                slim["stopped_because"] = (row.get("ended_why") or row.get("detail") or "")[:300]
                slim["stopped"], slim["stopped_at"] = slim.pop("finished", ""), slim.pop("finished_at", "")
                slim.pop("exit_code", None)
                if row.get("owner") == "one":
                    slim["where"] = "the one program"
                out.append(slim)
                continue
            if row.get("owner") == "one":
                # A run of the program says what it is doing itself; no screen to read.
                slim["where"] = "the one program"
                if row.get("status") == "queued":
                    # Not started: waiting its turn, and for what (task 207).
                    slim["queued"] = True
                    slim["waiting_for"] = (row.get("queued_because") or "its turn")[:300]
                    if row.get("queued_behind"):
                        slim["behind"] = [f"{b.get('id')} \"{b.get('title')}\""
                                          for b in row["queued_behind"]]
                elif row.get("status") == "waiting":
                    slim["asking"] = True
                    slim["question"] = (row.get("detail") or "")[:200]
                elif row.get("detail"):
                    running = row.get("status") in ("running", "starting")
                    slim["doing_now" if running else "said"] = row["detail"][:160]
                out.append(slim)
                continue
            if row.get("status") in ("waiting", "running", "starting") and self.crew:
                # "waiting" on its own is not an answer to "how is it going", so
                # the question is read off the screen and attached.
                try:
                    seen = await self.crew.describe(row["id"], lines=40)
                    if seen.get("asking"):
                        slim["asking"] = True
                        slim["question"] = (seen.get("question") or "")[:200]
                        slim["options"] = [
                            f"{o['number']} {o['label'][:60]}"
                            for o in (seen.get("options") or [])[:5]
                        ]
                    else:
                        slim["doing_now"] = (seen.get("last_line") or "")[:160]
                    # The database is the source of truth and a terminal is
                    # not, so what was just read off one is written back into
                    # the run's row rather than left on a screen for whoever
                    # looks next. The orb draws the question from there.
                    runs.note(str(row["id"]),
                              question=(slim.get("question") or None) if seen.get("asking")
                              else None,
                              detail=(slim.get("question") or slim.get("doing_now") or "")[:160])
                except Exception as exc:
                    slim["screen_error"] = f"{type(exc).__name__}: {exc}"
            out.append(slim)

        answer = {
            "now": clock.stamp(clock.now()),
            "times": f"{clock.place()} time. started, last_change and finished are already "
                     "worked out from the real clock: say them as they are.",
            "total": total, "shown": len(out), "counts": counts,
        }
        if total > len(out):
            # Before the rows, so the answer's shape is read before its detail.
            answer["note"] = (
                f"{total - len(out)} older jobs that have ended are not listed. "
                "Every open job is here"
                + (f", including {counts['finished_turn']} that finished their turn and can "
                   "be carried on" if counts["finished_turn"] else "")
                + "."
            )
        answer["tasks"] = out
        # Whole rows are dropped, never a slice of the text, so what arrives is
        # always valid JSON.
        return json.dumps(answer)

    async def _job_status(self, args, emit):
        """`job_status`: one job, everything about it, in one short answer (`rouh/job_status.py`)."""
        from .. import job_status

        rows = await self._job_rows(None)
        rows = self._with_conflicts(rows)
        rows = await asyncio.to_thread(_jobs_on_their_side, rows)
        wanted = str(args.get("job") or args.get("id") or "").strip()
        chat = ""
        with contextlib.suppress(Exception):
            chat = self.memory.answering_chat() or ""
        row, others = job_status.pick(rows, wanted, chat)
        if row is None:
            near = ", ".join(f"{r.get('id')} \"{r.get('title')}\" ({r.get('status')})"
                             for r in job_status._newest_first(rows)[:5])
            return (f"No job matches \"{wanted}\". The newest are: {near}." if wanted
                    else "There are no jobs on record here.")
        job_id = str(row["id"])
        running_sha = str(get_version().get("sha") or "")
        code_repo = str(getattr(self.cfg, "app_dir", "") or "")
        repos = [p for p in (code_repo, str(getattr(self.cfg, "assistant_repo", "") or ""))
                 if p]
        landed = await asyncio.to_thread(job_status.landings_of, job_id,
                                         str(getattr(self.cfg, "land_dir", "") or ""))
        shas = [s for _, group in landed for s in group]
        facts: dict = {"question": "", "choices": [], "screen": "",
                                 "screen_kind": "screen", "report": "", "landing_notes": [],
                                 "files": [], "uncommitted": [], "mismatch": "", "extra": []}
        if row.get("needs_a_decision") or row.get("parked"):
            facts["question"] = str(row.get("detail") or "")
            facts["choices"] = list(row.get("choices") or [])
            facts["extra"].append(f"It is conflict {row.get('conflict')}; answer it with "
                                  "answer_conflict, never by choosing for them.")
        if self._is_one_run(job_id):
            got, why = await self._one_ask("run", run=job_id, entries=400)
            if got is None:
                facts["extra"].append(f"The one program could not be asked: {why}")
                got = {}
            run = got.get("run") or {}
            entries = got.get("entries") or []
            if run:
                row = {**row, "status": _one_word(run)} if not row.get("needs_a_decision") \
                    else row
            asked, _ = await self._one_ask("questions")
            for q in (asked or {}).get("questions") or ():
                if str(q.get("run") or "") == job_id and q.get("open", True):
                    facts["question"] = str(q.get("text") or "")
                    if q.get("detail"):
                        facts["question"] += f" (the call: {q['detail']})"
                    picks = q.get("choices") or {}
                    facts["choices"] = [f"yes: {picks.get('yes', 'allow')}",
                                        f"no: {picks.get('no', 'refuse')}"]
                    facts["extra"].append(f"Answer it with one_answer, question {q.get('id')}.")
            if not facts["question"] and row.get("status") == "waiting":
                facts["question"] = str(run.get("question_text") or run.get("waiting_on_terminal")
                                        or row.get("detail") or "")
            handoff = browser_handoff.find(run.get("last_message"))
            if handoff is not None and run.get("state") == "idle":
                facts["question"] = handoff.line(400)
            screen = str(got.get("screen") or "")
            if screen.strip():
                facts["screen"] = screen
            if str(got.get("suggested") or "").strip():
                facts["extra"].append(
                    "Shown faint in its input box: \"" + str(got["suggested"]).strip()[:200]
                    + "\". That is the program's own guess at a next prompt, drawn as a hint;"
                    " nobody typed it, it is not a message and nothing was left unsent."
                    " Never say a message is waiting in its box because of it.")
            else:
                facts["screen"], facts["screen_kind"] = describe_entries(entries, limit=12), \
                    "history"
            facts["report"] = str(run.get("last_message") or "")
            for e in entries:
                if e.get("kind") != "work.landed":
                    continue
                b = e.get("body") or {}
                if b.get("sha"):
                    shas.append(str(b["sha"]))
                said = str(b.get("deploy_reason") or b.get("reason") or "").strip()
                facts["landing_notes"].append(
                    f"Landed {str(b.get('sha') or '')[:7]} at {clock.clock(e.get('at'))}: "
                    + ("deployed" if b.get("deployed") else "NOT live")
                    + (f" ({' '.join(said.split())[:200]})" if said else ""))
                facts["files"] += [str(f) for f in (b.get("files") or [])]
            if run.get("land_reason") and not run.get("landed"):
                facts["landing_notes"].append(f"Not saved to main: {run['land_reason']}")
            if run.get("left"):
                facts["landing_notes"].append(f"Left behind: {run['left']}")
            facts["mismatch"] = " ".join(m for m in (
                job_status.one_mismatch(entries, run, [t for t, _ in landed]),
                job_status.report_mismatch(entries, run)) if m)
        elif self.crew is not None and self.crew.get(job_id) is not None:
            mate = self.crew.get(job_id)
            meta = dict(getattr(mate, "meta", None) or {})
            try:
                seen = await self.crew.describe(job_id, lines=60)
            except Exception as exc:  # noqa: BLE001 - said, never raised into the turn
                seen = {"screen_error": f"{type(exc).__name__}: {exc}"}
            if seen.get("asking") and not facts["question"]:
                facts["question"] = str(seen.get("question") or "")
                facts["choices"] = [f"{o['number']} {o['label']}"
                                    for o in (seen.get("options") or [])[:6]]
            handoff = browser_handoff.from_dict(meta.get("handoff"))
            if handoff is not None:
                facts["question"] = handoff.line(400)
            facts["screen"] = str(seen.get("screen") or "")
            if not facts["screen"].strip():
                with contextlib.suppress(Exception):
                    facts["screen"] = await self.crew.tail_log(job_id, 40)
                    facts["screen_kind"] = "log"
            facts["report"] = str(meta.get("closing") or "")
            if meta.get("page"):
                facts["report"] += f" (its page: {meta.get('page_url') or meta['page']})"
            try:
                changed = await self.crew.changes(job_id)
            except Exception:  # noqa: BLE001
                changed = {}
            if meta.get("landed_sha"):
                shas.append(str(meta["landed_sha"]))
            for line in changed.get("commits") or []:
                sha = line.split(" ", 1)[0]
                if sha:
                    shas.append(sha)
            facts["uncommitted"] = list(changed.get("uncommitted") or [])
            facts["files"] += [f.split(" (")[0] for f in changed.get("files") or []]
            if changed.get("gone"):
                facts["landing_notes"].append(f"Its checkout: {changed['gone']}")
            facts["mismatch"] = job_status.crew_mismatch(meta, str(row.get("status") or ""))
            repos.append(str(getattr(mate, "workdir", "") or ""))
        # Commit ids named in its own final report: a run that pushed its own work with ./land.sh
        # before 20 November 2026 is in no landing record, and its report names what it landed.
        commits = await asyncio.to_thread(job_status.commit_facts, shas, repos, running_sha,
                                          code_repo, job_status.shas_in(facts["report"]))
        for c in commits:
            facts["files"] = list(c.get("files") or []) + facts["files"]
        return job_status.render(row, others=others, commits=commits, running_sha=running_sha,
                                 **facts)

    @classmethod
    def _open(cls, row: dict) -> bool:
        """Whether a job is still open: never trimmed off, and never called over."""
        if row.get("needs_a_decision") or row.get("parked"):
            return True
        return not row.get("archived") and row.get("status") in cls._OPEN

    @classmethod
    def _trimmed(cls, rows: list[dict]) -> tuple[int, list[dict], dict]:
        """The rows `check_tasks` answers with: `(total, rows, counts)`.

        Every open job, then the newest of those that have ended: up to
        `MAX_ROWS` in all, and never fewer than `ENDED_SHOWN` of the ended.
        The counts are of every row, shown or not, so "how many are open" has
        one answer however many fitted.
        """
        rows = sorted(rows, key=lambda r: str(r.get("updated_at") or ""), reverse=True)
        rows.sort(key=lambda r: (not cls._open(r), cls._ORDER.get(r.get("status"), 9)))
        kept = [r for r in rows if cls._open(r)]
        # And always the few that ended last, however many are open, so "what
        # just finished" is answered even on a busy afternoon.
        room = max(cls.ENDED_SHOWN, cls.MAX_ROWS - len(kept))
        kept += [r for r in rows if not cls._open(r)][:room]
        opened = [r for r in rows if cls._open(r)]
        counts = {
            "needs_you": sum(1 for r in opened if r.get("needs_a_decision") or (
                r.get("status") == "waiting" and not r.get("parked"))),
            "put_aside": sum(1 for r in opened if r.get("parked")),
            "working": sum(1 for r in opened if r.get("status") in ("running", "starting")),
            # Not started yet: waiting their turn behind other runs or for room (task 207).
            "queued": sum(1 for r in opened if r.get("status") == "queued"),
            # At its prompt while the program lands its work: not working, not over yet.
            "saving_its_work": sum(1 for r in opened if r.get("status") == "saving"),
            "finished_turn": sum(1 for r in opened if r.get("status") == "idle"),
            "ended": len(rows) - len(opened),
        }
        return len(rows), kept, counts

    async def _job_rows(self, only: str | None = None) -> list[dict]:
        """Every job this machine knows about, from the one register.

        A background worker, a run of the one program and a sub-agent inside
        either are one kind of thing now, all rows of `run`, so this is one
        query rather than two lists stitched together that could differ
        (`rouh/runs.py`). The crewmates are reconciled against tmux first,
        because a worker whose window has gone is only found by looking, and
        that look writes straight into the register.

        There is no second list to stitch this one to. There was one until step
        five: the crew's own rows and the program's own rows, read separately
        and added together, which is the pair of stores this whole model exists
        to be rid of.
        """
        if self.crew is not None:
            with contextlib.suppress(Exception):
                await self.crew.reconcile()
        return runs.rows(only)

    def _with_conflicts(self, rows: list[dict], only: str | None = None) -> list[dict]:
        """Fold every waiting conflict into the rows, once each.

        Onto the job's own row where it still has one, so a run of the program
        is not listed twice, and as a row of its own where the job has gone.
        """
        from .. import conflicts

        try:
            waiting = conflicts.waiting_now(cfg=self.cfg)
            parked = conflicts.parked_now(cfg=self.cfg)
        except Exception:
            return rows
        by_id = {str(r.get("id")): r for r in rows}
        out = list(rows)
        choices = [f"{c['n']} {c['label']}" for c in conflicts.CHOICES]
        for record in list(waiting) + list(parked):
            row = conflicts.task_row(record)
            if only and not str(row["id"]).startswith(str(only)):
                continue
            # A parked one is here and is not red anywhere: the person put it
            # aside on purpose, and "ask me later" has to mean something later
            # or it is only a way of making a question disappear.
            row["needs_a_decision"] = conflicts.needs_a_person(record)
            row["parked"] = record.get("state") == conflicts.PARKED
            row["conflict"] = record.get("id")
            row["choices"] = choices
            if not row["needs_a_decision"]:
                # Parked, or answered between the two reads. Either way nobody
                # is being asked anything, so the row must not draw red.
                row["asking"] = False
            if (already := by_id.get(str(row["id"]))) is not None:
                # Never the title: the register holds the job's own and the
                # record holds only what `land.sh` could work out, which is
                # often the run's short id.
                already.update({k: v for k, v in row.items()
                                if k not in ("id", "title")})
            else:
                out.append(row)
        return out

    async def _improve_myself(self, args, emit):
        """Rouh's own code, in its own checkout, landed with land.sh."""
        return await self._started(args, emit, "improve_myself",
                                   str(args.get("change") or ""))


def _agent_chosen(args) -> bool:
    """Whether the model passed an agent on purpose, Claude Code included.

    A request that names an OpenAI model is Codex (`rouh/codex_route.py`) unless
    this is true: agent "claude" said out loud wins over the words of the request.
    """
    return str((args or {}).get("agent") or "").strip().lower() in AGENTS


def _agent_asked_for(args) -> str:
    """Which agent the person asked for by name, or nothing, which is Claude Code.

    Nothing is the answer the model should give almost always: Codex is an
    option the person asks for, not one Rouh picks for them.
    """
    said = str((args or {}).get("agent") or "").strip().lower()
    return said if said in AGENTS and said != "claude" else ""


def _with_their_words(brief: str) -> str:
    """A run's brief, with the person's own words beside it when the cheap model wrote it.

    Petar, 23 October 2026 (card 1842): "When Luna writes the instructions for such a run,
    the person's own words go with them. Opus checks the instructions against those words."
    A turn answered on Cheaper (Saver, or Balanced's router sure the message was easy) hands
    the run what the person said in that turn, word for word (`turntrace.Trace.asked`), and
    tells it to hold the brief to them.
    """
    from .. import modeldefaults, turntrace

    trace = turntrace.current()
    if trace is None or trace.note or trace.tier != modeldefaults.CHEAPER or not trace.asked.strip():
        return brief
    from ..config import model_name

    who = model_name(trace.model) or "a smaller model"
    return (f"{brief}\n\nThis brief was written by {who}, the cheaper model, from what the person "
            "said. Their own words, exactly as they said them:\n\n<<<\n"
            f"{trace.asked.strip()[:8000]}\n>>>\n\nBefore you start, check the brief against their "
            "words. Where the two differ, or the brief leaves out or adds something they did not "
            "ask for, their words are what they asked for.")


def _their_words() -> str:
    """What the person said or typed in the turn that is starting a job, or "".

    Only these words may make a run Codex (`rouh/codex_route.py`). Petar, 11 November 2026:
    three jobs started as Codex because the brief Rouh wrote named a file (luna.py), quoted
    a run's history (gpt-6-luna) or described a model bar ("the top GPT on Codex"). A turn
    with no person's words - a note, a scheduled turn, a turn about mail, a call from a job
    over the rouh MCP server - gives "", and the run starts as its Models page default.
    """
    from .. import turntrace

    trace = turntrace.current()
    if trace is None or trace.note or protected.away():
        return ""
    if mail_turn.now() is not None:
        return ""
    return str(trace.asked or "").strip()


def _billing_asked_for(args) -> str:
    """"api" when the person asked for a run of Codex billed to the key, else nothing."""
    said = str((args or {}).get("billing") or "").strip().lower()
    return "api" if said == "api" and _agent_asked_for(args) == "codex" else ""


def _expected_files(args) -> list[str]:
    """The files a job says up front it expects to touch, cleaned up.

    The cheap prevention on card 488: a job that declares where its work is lets
    the program queue a job whose work is in the same place instead of starting
    both and resolving the collision afterwards. Nothing is refused for being
    named oddly, and a job that declares nothing is not held back.
    """
    given = (args or {}).get("files")
    if isinstance(given, str):
        given = given.replace(",", " ").split()
    if not isinstance(given, (list, tuple)):
        return []
    out: list[str] = []
    for item in given:
        path = str(item or "").strip().strip("/")
        if not path or ".." in path.split("/") or path.startswith("/"):
            continue
        if path not in out:
            out.append(path)
    return out[:40]


def _contact_name(turn) -> str:
    """The trusted contact a turn is about, by name, or ""."""
    if turn is None or not getattr(turn, "trusted_id", 0):
        return ""
    try:
        from ..models import TrustedContact

        return str(TrustedContact.objects.filter(user_id=turn.user_id, org_id=turn.org_id, id=turn.trusted_id)
                   .values_list("name", flat=True).first() or "")
    except Exception:  # noqa: BLE001 - only how the brief names them
        return ""
