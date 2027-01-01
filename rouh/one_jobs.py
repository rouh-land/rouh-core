"""Rouh's jobs in the one program, and what happens when one finishes (stage 5).

Rouh's jobs used to be its own crew's tmux windows. Since stage 5 they are
runs of the one program, and since D42 the assistant and Rouh are one: the
person's jobs and Rouh's jobs on the server are runs of the assistant, and a
change to Rouh's own code is a run in the space "rouh". The program holds
the terminal, saves the work after every turn and sends a clash back to be
fixed, all by itself. What is left for Rouh is what it always did at the
end: put the result in front of the person, a page, the files changed, an
answer, or "Needs you", and say it once nobody is talking.

So this is the crew's ``Lander`` without the landing. It listens to the
program's list, and when a run Rouh started has had its turn's work saved,
or found nothing new to save, or could not be saved, it shows that the way
``Lander`` shows a crew job's. Runs anyone else started are theirs to watch.

**A change to Rouh's own code that reached main is deployed with nobody
asked, and this reports what became of it.** It used to be deployed by asking
the model to say so and then call ``deploy_myself``, which is a step that can
be skipped, forgotten or talked out of - and a change that is on main and not
deployed is not done. The person's standing policy, said again on 19 September
2026, is that work which passes its tests is committed, merged to main and
deployed, with no approval anywhere in it.

Since 21 September 2026 the deploy is ``land.sh``'s own last step, so by the
time a landing is reported the commit is either being served or it is not, and
the entry says which. ``_deployed`` takes that answer when it is there, because
it was checked against the two health pages rather than against a script's exit
code, and deploys itself only for a landing that did not: an older ``land.sh``,
a machine where the deploy is off, or a run whose answer never came back
because the deploy restarted the program mid-sentence. ``_show_change`` then
puts what was pushed and whether it is live on the card and in what Rouh
says, and a change that is on main and not live is never said as done.

The deploy is the one thing here that happens whoever started the run. Every
other report is only for runs Rouh started, because a run started from a
terminal or a browser has a person watching its own screen and does not want
Rouh narrating it. Going live is not narration: a change that is on main is
on main whoever put it there.

It is also both services, whatever the change touched. Two of them come out of
this one repository, and ``deploy_onto_a_landed_change`` in `rouh/runtime.py`
runs the one script that moves them together (``update-all.sh``). It used to
deploy the one program only when a file under ``one/`` had changed, which is
how Rouh came to be serving 7596716 with that program four commits behind it.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from typing import Awaitable, Callable

from . import browser_handoff, outbox, plain_report, run_report, runs, self_repair, start_check, task_origin
from .assistant_job import (Lander, WorkspaceCopy, answer_from, fingerprint,
                            pick_page, saved_files, summary_from)
from .memory import answering_in
from .one_client import OneRefused

log = logging.getLogger("rouh.one_jobs")

#: What is said when a change reached main and there was no way to deploy it.
#: Never silence: a change on main that nothing restarted onto is the failure
#: this whole path exists to stop, so it is said out loud like any other.
NOT_DEPLOYED = "nothing here could deploy it, so it is on main and not live yet"

#: The entries that end a turn: one of the three savings, for a run in a
#: repository, or the turn's end itself, for a run with nothing to save.
#:
#: ``run.ended`` is not a turn ending, it is the run itself ending, and it is
#: here for one case only: a run that ended with work that never reached main.
#: Until 17 September 2026 Rouh was never told a run had ended at all, so run
#: 8109f4b5 could be closed to make room with the whole of a fix to Rouh
#: uncommitted in its checkout, and nothing anywhere said so.
#:
#: ``agent.pause-ended`` is a paused turn the program called over, because its
#: report was written or because what it waited for never came
#: (`one/runs.py`, ``Runs.end_stale_pause``): reported itself
#: for a run with nothing to save, and through its saving for any other.
#: The ``how`` of a run the program stopped because API errors kept cutting
#: its turns off (``one/views.py``, ``API_ERROR``), said here because Rouh
#: holds none of the program's code.
API_ERROR = "api-error"

#: How long after each failed read of a run it is asked for again, in seconds; the last, for ever.
READ_AGAIN = (2.0, 5.0, 10.0, 20.0, 30.0)

#: How many refusals in a row end the asking. A refusal is an answer - the run was forgotten - but
#: an error inside the program is said the same way, and that one may pass.
REFUSALS = 5

#: How long a report asked for late (`OneLander.tell_unreported`) waits for the program.
LATE_PATIENCE = 60.0

DONE_KINDS = ("work.landed", "work.nothing-new", "work.not-landed", "agent.stopped",
              "agent.pause-ended", "run.ended", "work.redone")


def _files_said(body) -> str:
    """The files a run left uncommitted, by name: "rouh/x.py and README.md", or "" when not known."""
    names = [str(n) for n in (body.get("left_files") or []) if str(n).strip()]
    if not names:
        return ""
    count = max(int(body.get("left_count") or 0), len(names))
    shown = names[:4]
    more = count - len(shown)
    if more > 0:
        return ", ".join(shown) + f" and {more} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _left_behind(body: dict) -> str:
    """What a run's ``run.ended`` says it left behind unsaved, in words, or "".

    The same sentence the program puts on the run (``work_left`` in
    one/views.py), worked out here rather than imported, because Rouh reads
    the program over a socket and holds none of its code.
    """
    if body.get("dirty"):
        named = _files_said(body)
        if not named:
            return "it left changes that were never committed"
        count = max(int(body.get("left_count") or 0), len(body.get("left_files") or []))
        return (f"it left {'a file' if count == 1 else f'{count} files'} it changed and never "
                f"committed ({named})")
    unsaved = int(body.get("unsaved") or 0)
    if unsaved:
        where = str(body.get("target") or "main")
        return f"it left {unsaved} commit{'s' if unsaved != 1 else ''} that never reached {where}"
    return ""


#: The spaces a run works in that hold no code: the person's workspace, and a folder of its own.
NO_CODE_SPACES = ("assistant", "scratch")


def wrote_code(space: str, kind, body: dict, run: dict) -> bool:
    """Whether a run wrote code: it changed a repository of code, on main yet or not. What names the
    link to its own page (`run_report.run_words`); a run that only looked something up in one, or
    worked in the person's workspace, wrote none."""
    if space in NO_CODE_SPACES:
        return False
    return bool(kind in ("work.landed", "work.not-landed") or run.get("landed")
                or body.get("saved") or _left_behind(body))


#: A Python exception's name at the start of a landing's reason ("DocumentsError: ..."), which is
#: never said to the person (run 2ff454c3, 9 December 2026).
_RAW_ERROR = re.compile(r"^\s*[A-Z][A-Za-z]*(?:Error|Exception)\s*:\s*")
#: A landing that ended before it answered: killed, timed out, or with nothing readable.
_CUT_OFF = re.compile(r"said nothing(?: readable)? \(exit -?\d+\)|said something that is not JSON"
                      r"|took longer than \d+ seconds")


def plain_reason(reason: str) -> str:
    """Why a run's work is not on main, in words a person reads: no exception names, no exit codes.

    The program says a cut-off landing in words itself since 9 December 2026
    (`one/runs.py`, ``_after_cut_off``); this is for a program from before then, and for any
    other technical sentence that still starts with an exception's name.
    """
    said = str(reason or "").strip()
    if not said:
        return "it did not say why"
    if _CUT_OFF.search(said):
        return ("its landing was cut off before it finished, so whether its work reached main "
                "was not known when it stopped")
    return _RAW_ERROR.sub("", said) or said


def _saving(entry: dict) -> bool:
    """A turn's end whose saving comes next, and says how the turn ended."""
    return (entry.get("kind") in ("agent.stopped", "agent.pause-ended")
            and bool((entry.get("body") or {}).get("saving")))


def _paused(entry: dict) -> bool:
    """A turn's end that is not the end of the work: what it started will wake it.

    The program writes it (`one/runs.py`, ``Runs._turn_ended``) when Claude
    Code's Stop hook names a sub-agent, a background command, a monitor or a
    scheduled wake-up still in flight. Nothing is saved and nothing is to be
    reported until a later turn ends with nothing left in flight.
    """
    return entry.get("kind") == "agent.stopped" and bool((entry.get("body") or {}).get("paused"))


def turn_over(entry: dict) -> bool:
    """Whether this entry is a run's turn really over, and so a thing to report.

    The one test for every listener - the cards and what is said
    (`OneLander`), the heartbeat and the event log (`runtime`) - so they can
    never disagree about whether a run finished. Not a turn whose saving comes
    next, not a turn the program handed straight back, not a pause.
    """
    body = entry.get("body") or {}
    return (entry.get("kind") in DONE_KINDS and bool(entry.get("run")) and not _saving(entry)
            and not _paused(entry) and not body.get("sent_back") and not body.get("carried_on"))


#: The run states a run is in when its turn has carried on, read back from the
#: program before a turn's end is reported, because the entry is a moment and
#: the run is now.
CARRIED_ON = frozenset({"starting", "working", "asking"})


def undelivered(entry: dict) -> bool:
    """Whether this entry is a message the program could not hand to its run, said nowhere yet.

    A message typed at an idle prompt and refused is answered there and then,
    to the very call that sent it (`one.runs.say` raises, and `one_say` says
    "Nothing was sent to it"), so that one is not said twice. Every other
    failure comes later, after the sender was told "queued" or "sent": a message
    queued for the end of a turn that never ended, one handed over at the end
    of a turn and not taken, one found unsent in its box after a restart. Until
    25 November 2026 those were written down in the program's list and read by
    nothing here, so whoever sent them believed they had arrived.
    """
    body = entry.get("body") or {}
    return (entry.get("kind") == "message.failed" and bool(entry.get("run"))
            and (body.get("via") != "typed" or bool(body.get("left"))))


def undelivered_note(entry: dict) -> str:
    """What Rouh is told about a message that never reached its run."""
    body = entry.get("body") or {}
    text = " ".join(str(body.get("text") or "").split())
    if len(text) > 600:
        text = text[:600] + " ..."
    why = " ".join(str(body.get("why") or "").split())
    return (f"A message for run {entry.get('run')} never reached it, so the run has not acted on "
            f"it: \"{text}\". {why} Tell the person plainly in one sentence that it was not "
            "delivered. Send it again with one_say only if it is still wanted and nothing "
            "since has made it moot.")


def never_started(body: dict) -> bool:
    """Whether a run's ``run.ended`` says that it could not be started, or not started again."""
    return body.get("how") == "failed-to-start"


def cut_short(body: dict) -> bool:
    """Whether a run's ``run.ended`` says it ended without finishing, with nothing left behind.

    ``ok`` is the program's own word (`one/runs.py`, ``Runs._end``): false for a run that
    went away in the middle of its turn and could not be carried on, one lost with the
    program, one that could not start. Such a run has no turn's end to report, so until 5
    December 2026 nothing was said at all: run 3fd049d1 stopped 90 seconds in, and the
    chat that asked for it heard nothing. An entry from before ``ok`` was written has none,
    and is read as it was then, but for one that never started: until 31 December 2026 the
    program left ``ok`` out of exactly those, and every one of them was a silence.
    """
    return (body.get("ok") is False or never_started(body)) and not body.get("sent_back")


def cut_short_why(body: dict, run: dict | None = None) -> str:
    """Why a run ended without finishing, in words, for the card and for Rouh to say."""
    why = " ".join(str(body.get("why") or (run or {}).get("ended_why") or "").split())
    if why:
        return start_check.why_words(why) if never_started(body) else why
    how = str(body.get("how") or "")
    if how == "lost":
        return "it was lost when the program running it stopped"
    if how == "failed-to-start":
        return "it could not start"
    # The exit code and the signal stay on the run's page, out of what the person reads.
    return "it was interrupted on our side"


#: How a run ends when somebody meant it to end: the person or Rouh pressed Stop or asked for it,
#: it was put away, the program closed it to make room or because it sat idle at its prompt, or it
#: reached its cost cap. Its leftover work is kept quietly (`OneLander._settle_left`). Not here:
#: being cleaned up after hours of nothing happening (``reaped``), an error that stopped it, or
#: ending by itself, each of which is settled by carrying it on once.
ON_PURPOSE = frozenset({"stopped", "closed-idle", "closed-for-room", "succeeded", "over-cost"})


def stopped_on_purpose(run: dict, body: dict) -> bool:
    """Whether somebody meant this run to end: a stop asked of the program stands on the run
    (``close_wanted``, `one/views.py`) or its ``run.ended`` says how it was stopped."""
    how = str((run or {}).get("close_wanted") or (body or {}).get("how") or "")
    return how in ON_PURPOSE


#: What a run carried on to settle its leftover work starts its last line with when that work is
#: no longer wanted (`SETTLE`), so nothing more is said about it.
SET_ASIDE = re.compile(r"^[\s*_>#-]*SET ASIDE\b[*_]*\s*:?.*$", re.M)

#: The message a run that ended with work not on main is carried on with, once (`_settle_left`).
SETTLE = ("Your run stopped before it finished, and it left work that is not on main. Settle it "
          "yourself, without asking anyone. First decide whether that work is still wanted: "
          "fetch main and read what landed there since you started (git fetch origin main, then "
          "git log HEAD..origin/main), and the AGENTS.md of the task you worked on if there is "
          "one. If the person stopped this work, or newer work on main replaces it, change "
          "nothing and commit nothing, and end your last message with one line that starts "
          "SET ASIDE: and says why in a few plain words. Otherwise finish only what you were "
          "asked: commit it, land it with ./land.sh, and say what land.sh said.")

#: The one sentence said when that did not settle it either: nothing to decide, no file paths.
NOT_FINISHED = ("This job was interrupted before it finished. Rouh tried to finish it for you, but "
                "that did not work either. Nothing is needed from you and nothing is lost: ask "
                "again if you still want it done.")

#: The ``app_state`` key that says a run was carried on once to settle its leftover work.
SETTLE_CLAIM = "settle_left:"


#: The ``app_state`` key that says a run's chat was told it is waiting for something outside.
WAITING_CLAIM = "waiting_told:"


def waiting_words(final: str, waited: str, saved: bool = True) -> str:
    """What a waiting run's chat is told, in its own closing words: what is done and what it waits
    for, never a command's code, and that it carries on by itself (Petar, 25 December 2026)."""
    said = run_report.no_commits(summary_from(final, limit=600)).replace("`", "")
    if not said or run_report.has_script(said):
        name = run_report.waited_for([waited])
        said = " ".join(x for x in (
            "What it made so far is saved." if saved else "",
            f"It is waiting for this to finish: {name}." if name != run_report.A_COMMAND
            else "" if saved else "It is waiting for something it started to finish.") if x)
    return f"{said}\n\nIt carries on by itself."


def _claim_settle(run_id: str, prefix: str = "") -> bool:
    """Take the one carrying-on a run gets to settle its leftover work, or with ``prefix`` another
    thing done once in a run's life. True the first time."""
    from django.db import IntegrityError, transaction

    from .models.memory import AppState

    try:
        with transaction.atomic():
            AppState.objects.create(key=f"{prefix or SETTLE_CLAIM}{run_id}"[:500], value="1")
    except IntegrityError:
        return False
    return True


def _live_words(summary: str, live: bool, deployed: str) -> str:
    """Whether a change is live, in words and with no commit, for the foot of its report, or ""
    when its own closing words say so already (Petar, 4 December 2026: no hashes on screen)."""
    if live:
        return "" if re.search(r"\blive\b", summary or "", re.I) else "It is live."
    return f"It is saved, but not live yet: {run_report.no_commits(deployed) or 'it was not deployed'}."


def forget_run(run_id: str) -> dict:
    """Rouh's side of a run the one program has forgotten (`run.forgotten`): its row on the
    Runs list, the report cards it owns, and every Synapse item made of those cards, each
    deleted the way Synapse deletes (`synapse.ingest.delete`, D60), which takes the words
    out of what was made from them and keeps the key from ever being stored again.

    Without this a forgotten run lived on in Rouh: its report card was in memory, where
    automatic recall found it again, and its title was on the Runs list that every turn
    asking what ran reads. Never raises; says what went.
    """
    out = {"run": run_id, "cards": [], "items": 0}
    try:
        from .conversations import store
        from .synapse import db as sdb, ingest

        st = store()
        if st is None or not st.get_run(run_id):
            return out
        owned = st._owned_tree("run", run_id, None)
        out["cards"] = [oid for kind, oid in owned if kind == "artifact"]
        keys = [f"card:{c}" for c in out["cards"]]
        if keys:
            for row in sdb.rows("SELECT i.id AS forget_item, d.* FROM synapse.item i JOIN synapse.dataset d "
                                "ON d.id = i.dataset_id WHERE i.source_key = ANY(%s) AND i.deleted_at IS NULL",
                                (keys,)):
                ds = {k: v for k, v in row.items() if k != "forget_item"}
                if ingest.delete(ds, str(row["forget_item"]), by="forget").get("ok"):
                    out["items"] += 1
        st.delete("run", run_id)
        log.info("run %s forgotten: its record, %d card(s) and %d memory item(s) deleted",
                 run_id, len(out["cards"]), out["items"])
    except Exception:  # noqa: BLE001 - forgetting one run never stops the rest
        log.exception("could not forget run %s on Rouh's side", run_id)
    return out


class OneLander(Lander):
    def __init__(self, one, memory, broadcast, announce, review_url: str, *,
                 copy: WorkspaceCopy | None = None,
                 deploy: Callable[[str, list[str]], Awaitable[str]] | None = None) -> None:
        super().__init__(None, memory, broadcast, announce, review_url, copy=copy)
        self.one = one
        #: What deploys a change to Rouh's own code once it is on main, given
        #: the commit and the files. It says in one phrase what it deployed, and
        #: that phrase is the record. None where nothing can deploy, which is
        #: every test that is not about deploying.
        self.deploy = deploy
        #: What was last reported for each run, so the same result is said once.
        self._reported: dict[str, str] = {}
        #: Runs whose work has already been handed to a fresh run to write
        #: again. Once each: a second redo that collided the same way is a sign
        #: the two changes are answers to the same question, which is exactly
        #: what the person is there to decide.
        self._redone: set[str] = set()
        #: Which of the program's entries were heard and which reports are
        #: still open, on disk across restarts (`rouh/one_heard.py`). None in
        #: a lander nothing listens for, which keeps nothing.
        self.heard = None

    async def _deployed(self, sha: str, files: list[str],
                        body: dict | None = None) -> tuple[bool, str]:
        """What became of the change now it is on main: whether it is live, and why.

        Since 21 September 2026 ``land.sh`` deploys what it lands and does not
        report success until both services answer their health pages with the
        commit it pushed, so the answer is usually already in the entry - and it
        is the better answer, because it was checked against the running build
        rather than taken from a script's exit code. A second deploy over the
        top of it would be a restart for nothing.

        What is left for this is the landing that did not deploy: an older
        ``land.sh``, a machine where the deploy is off, or a run whose answer
        never reached the program because the deploy restarted it mid-sentence.

        Never raises and never waits on a person: a deploy that cannot happen
        is a sentence to put on the card, not a reason to lose the report of a
        change that is already on main.
        """
        said = str((body or {}).get("deploy_reason") or "")
        if said:
            return bool((body or {}).get("deployed")), said
        if self.deploy is None:
            return False, NOT_DEPLOYED
        try:
            return True, await self.deploy(sha, list(files))
        except Exception as exc:
            log.exception("deploying onto %s failed", sha[:7] or "the change")
            return False, f"the deploy would not start: {type(exc).__name__}: {exc}"

    def on_entry(self, entry: dict) -> None:
        """A listener on the program's list. It returns at once."""
        if entry.get("kind") == "run.forgotten" and entry.get("run"):
            # The person asked the program to forget the run for good (`one forget`):
            # Rouh's own record of it goes too, and what memory made of it (`forget_run`).
            self._act(entry, asyncio.to_thread(forget_run, str(entry["run"])))
            return
        if undelivered(entry):
            self._act(entry, self._undelivered(entry))
            return
        if entry.get("kind") == "agent.waiting" and entry.get("run"):
            if (entry.get("body") or {}).get("say"):
                self._act(entry, self._waiting(entry))
            return
        if not turn_over(entry):
            return
        self._act(entry, self.report(entry))

    def _act(self, entry: dict, work) -> None:
        """Do what an entry calls for, kept open on disk until it is done (`rouh/one_heard.py`).

        A restart that cuts the work off - a deploy, while a run's report is
        being written - leaves the entry open, so the next Rouh reads it again
        and reports it, rather than the run's chat never hearing. Cancelled is
        cut off too: that is how a stopping Rouh ends what it was doing.
        """
        n = self.heard.open(entry) if self.heard is not None else 0
        task = asyncio.create_task(work)
        self._tasks.add(task)

        def done(t: asyncio.Task) -> None:
            self._tasks.discard(t)
            if t.cancelled():
                return
            if t.exception() is not None:
                # Not done, so left open: the next Rouh does it again, and what was said
                # already is not said twice (`job_phone.claim`).
                log.error("what entry %s of run %s calls for failed; it is tried again at the next "
                          "start", n, entry.get("run"), exc_info=t.exception())
                return
            if n and self.heard is not None:
                self.heard.close(n)

        task.add_done_callback(done)

    async def _run_now(self, run_id: str, patience: float | None = None) -> dict:
        """The run as the program has it now, asked for until the program answers.

        A program that is slow, busy or restarting is asked again, for ever or for ``patience``
        seconds, because the report waiting on this is the only one the run's chat will get. Until
        25 December 2026 one unanswered read ended it: the entry was closed as if it had been
        reported, and seven runs' chats heard nothing that day. {} for a run the program refuses
        to give, which is one it has forgotten. Raises once ``patience`` is over.
        """
        tries = refused = 0
        until = None if patience is None else asyncio.get_running_loop().time() + patience
        while True:
            try:
                run = (await self.one.ask("run", run=run_id, entries=0)).get("run") or {}
                if tries:
                    log.info("run %s was read at try %d", run_id, tries + 1)
                return run
            except Exception as exc:  # noqa: BLE001 - whatever it was, it is asked again
                refused = refused + 1 if isinstance(exc, OneRefused) else 0
                if refused and ("there is no run" in str(exc) or refused >= REFUSALS):
                    log.warning("the one program would not give run %s: %s", run_id, exc)
                    return {}
                wait = READ_AGAIN[min(tries, len(READ_AGAIN) - 1)]
                if until is not None and asyncio.get_running_loop().time() + wait > until:
                    raise
                tries += 1
                log.warning("could not read run %s to report it, asking again in %.0f s: %s",
                            run_id, wait, exc)
                await asyncio.sleep(wait)

    async def _waiting(self, entry: dict) -> None:
        """Tell the chat a run came from, once in its life, that it is waiting and carries on.

        One quiet message there: no notice, nothing on the phone and nothing for Rouh to say,
        because nothing has ended and nothing is asked of the person. Never raises."""
        run_id = str(entry.get("run"))
        try:
            chat = await asyncio.to_thread(runs.report_chat, run_id)
            run = await self._run_now(run_id)
            if not chat or run.get("by") != self.one.device_id or not run.get("waiting_on"):
                return
            final = str(run.get("last_message") or "")
            if run.get("boxes") and final:
                from . import boxes

                final = await asyncio.to_thread(boxes.redact_run, run_id, final)
            if not await asyncio.to_thread(_claim_settle, run_id, WAITING_CLAIM):
                return
            title = (run.get("title") or "the job").strip()
            body = entry.get("body") or {}
            words = waiting_words(final, str(body.get("for") or ""), bool(body.get("saved")))
            said, _, carries_on = words.rpartition("\n\n")
            words = await plain_report.plain(run_id, said, waiting=True) + "\n\n" + carries_on
            await self._keep(chat, {"title": f"⏳ Still going: {title}", "details": "", "body": words}, run_id)
        except Exception:  # noqa: BLE001 - telling never breaks the listener
            log.exception("could not say that run %s is waiting", run_id)

    async def _undelivered(self, entry: dict) -> None:
        """Tell the chat that last sent this run words that a message never reached it.

        The chat waiting on the run's next turn (`runs.reports_to`, the newest
        `asked_from`), or General when no chat is. Never raises.
        """
        run_id = str(entry.get("run"))
        try:
            chat = await asyncio.to_thread(runs.reports_to, run_id)
            log.warning("a message for run %s was never delivered: %s", run_id,
                        (entry.get("body") or {}).get("why"))
            with answering_in(chat):
                await self.announce(undelivered_note(entry), chat)
        except Exception:  # noqa: BLE001 - telling never breaks the listener
            log.exception("could not say that a message for run %s was not delivered", run_id)

    async def report(self, entry: dict) -> dict | None:
        run_id, kind = str(entry.get("run")), entry.get("kind")
        body = entry.get("body") or {}
        if kind == "work.redone":
            # Rung five, taken by the program itself (one/runs.py, ``_redo``): said once, in the
            # conversation the run came from, and the fresh run reports there too.
            return await self._redone(run_id, body)
        if (body.get("climbing") or body.get("redone_as")
                or (kind == "work.not-landed" and "collides" in str(body.get("reason") or "")
                    and not body.get("needs_person"))):
            # A clash the program is taking up the ladder itself (one/runs.py, ``unstick``,
            # ``_climb``): Rouh's merge pass lands it, or a fresh run writes it again. What comes of
            # that is the news - a landing, a redo, or the one question that is the person's -
            # never this step of it. Until 18 December 2026 a clash here was a "Needs you" card or a
            # redo of Rouh's own, which needed a record the containers never write.
            return None
        if body.get("sent_back") or body.get("carried_on"):
            # The program handed the turn straight back - to fix a clash, to
            # commit what it left, or to wait for a command it started - or
            # carried the ended run on to fix what a check refused, so the
            # turn is not over and its next one is what there is to report.
            return None
        if kind == "run.ended" and not _left_behind(body) and body.get("how") != API_ERROR \
                and not cut_short(body):
            return None  # the run ended with its work saved; its turn was reported when it landed
        if _saving(entry) or _paused(entry):
            return None
        lock = self._locks.setdefault(run_id, asyncio.Lock())
        async with lock:
            # And everything this report writes down - the card, and the note
            # handed to Rouh to say - belongs to the conversation the run was
            # started from, not to whichever one the person has open now
            # (`runs.chat_of`, `Lander._card`, `Lander._say`). Petar, 22
            # September 2026: "It should report a run in the chat it was
            # started from."
            #
            # A run no conversation started reports in General, never in the
            # chat on the screen (`runs.reports_to`), and its report draws and
            # says nothing there: it stays on the run (`runs.report_stays`, in
            # `Lander._card` and `Lander._say`). A run asked for in General
            # reports in General like any other chat (Petar, 12 October 2026).
            # The deploy above it happens either way.
            # And which run it is about, so whatever the run queued for the
            # person to be emailed goes inside what Rouh is told (`Lander._say`,
            # `rouh/outbox.py`).
            with answering_in(runs.reports_to(run_id)), outbox.reporting(run_id):
                result = await self._report(run_id, kind, body)
            if result and result.get("kind") not in (None, "carried_on", "silent", "deployed"):
                # Written down for good, so a reader after a restart - the heartbeat's
                # `heartbeat_reported` - can tell a run that was told from one that never was.
                from . import job_phone

                with contextlib.suppress(Exception):
                    await asyncio.to_thread(job_phone.claim, run_id, "reported")
            return result

    async def tell_unreported(self, run_id: str) -> str:
        """Report an ended run whose chat was never told about it, now. What was said, or "".

        For the heartbeat, which may find a run nobody reported and was until 5 December 2026
        able to mark it reported with nothing reaching the chat it came from (run 3fd049d1).
        The run is read back from the program, and reported by what it is now: a run that
        finished a turn and is done, as its turn's end; anything else - cut off, lost, failed,
        unfinished - as stopped before it finished. "" for a run still going, or one Rouh did
        not start, whose report is not Rouh's to give, and "" for one whose report is being
        made this moment, which says it itself. Raises when the program does not answer.
        """
        lock = self._locks.get(run_id)
        if lock is not None and lock.locked():
            log.info("run %s is being reported already", run_id)
            return ""
        run = await self._run_now(run_id, LATE_PATIENCE)
        state = str(run.get("state") or "")
        if not run or state not in ("done", "failed", "unfinished", "lost", "reaped"):
            return ""
        if state == "done" and int(run.get("turns") or 0) > 0 and run.get("last_message"):
            entry = {"kind": "agent.stopped", "run": run_id, "body": {}}
        else:
            why = str(run.get("ended_why") or "")
            left = str(run.get("left") or "")
            if not why:
                why = "it was interrupted on our side before it finished"
            entry = {"kind": "run.ended", "run": run_id,
                     "body": {"ok": False, "how": run.get("how") or "exited", "why": why,
                              "left": left,
                              "saved": bool(run.get("saved") or run.get("landed"))}}
        result = await self.report(entry)
        kind = str((result or {}).get("kind") or "")
        if kind in ("", "carried_on", "silent", "deployed", "set_aside", "settling"):
            return ""
        return ("it stopped before it finished" if kind == "cut_short"
                else "it finished") + ", and that is now said in the chat it came from"

    async def _report(self, run_id: str, kind, body: dict) -> dict | None:
        """The report itself, inside the lock and inside its own thread."""
        run = await self._run_now(run_id)
        if not run:
            return None
        if kind == "agent.pause-ended" and not run.get("stalled"):
            # Called over because its report was written: the end of a turn like any other.
            kind = "agent.stopped"
        if kind in ("agent.stopped", "work.nothing-new") and (
                run.get("waiting_on") or run.get("state") in CARRIED_ON):
            # Read back, the run is not where this entry left it: it is paused
            # on what it started, or it has carried on already - a helper
            # reported, a message was handed to it - and that later turn is
            # what there will be to report. A landing is reported whatever,
            # because a change on main is news; a turn that only ended is not
            # news once the run is working again.
            log.info("not reporting run %s's %s: it is %s", run_id, kind,
                     "paused" if run.get("waiting_on") else run.get("state"))
            return {"kind": "carried_on"}
        from . import chief_drafter, greetings_ideas

        if await asyncio.to_thread(chief_drafter.is_try, run_id) or await asyncio.to_thread(greetings_ideas.is_look, run_id):
            # A run that only used a result, to draft the owner's next message from what it found:
            # the desk reads it itself, and nothing of it is said anywhere. So does a look for present ideas.
            return {"kind": "silent"}
        space = run.get("space") or "assistant"
        result: dict = {"id": run_id, "sha": body.get("sha"), "reason": body.get("reason"),
                        "files": [f for f in body.get("files") or [] if f],
                        "branch": body.get("branch"), "compare": body.get("compare"),
                        "target": body.get("target"),
                        # Its work was on main before this landing ran: an
                        # earlier attempt of the same change got there, and
                        # land.sh compared by patch rather than by text and
                        # said so instead of calling it a collision.
                        "already": bool(body.get("already")),
                        # Or the run got it there itself, with `./land.sh` in
                        # its own turn, which is the ordinary way a change to
                        # Rouh lands and is no earlier attempt of anything.
                        "pushed_itself": bool(body.get("pushed_itself"))}
        mine = bool(self.one.device_id) and run.get("by") == self.one.device_id
        if kind == "work.landed":
            await self._task_made(run_id, result["files"])
        # The deploy comes before that question, and is the one thing here
        # that does. Whether Rouh or a person at a terminal started the
        # run decides who narrates the result; it does not decide whether a
        # change that is on main goes live, because "done" means deployed
        # for every run of it.
        deployed, live = "", False
        if kind == "work.landed" and space == "rouh":
            live, deployed = await self._deployed(
                str(result["sha"] or "")[:7], result["files"], body)
            result["deployed"], result["live"] = deployed, live
        if not mine:
            # Started from a terminal or a browser: the person is there, and
            # the run's own screen is what they are reading.
            return {"kind": "deployed", "deployed": deployed, "live": live} if deployed else None
        title = (run.get("title") or "the job").strip()
        final = str(run.get("last_message") or "")
        if run.get("boxes") and final:
            # A run handed boxes: whatever they held is taken out before its words go anywhere.
            from . import boxes

            final = await asyncio.to_thread(boxes.redact_run, run_id, final)
        if wrote_code(space, kind, body, run):
            self._coded.add(run_id)
        said = fingerprint(final)
        final = self.take_replies(run_id, final)
        if kind in ("agent.stopped", "work.nothing-new") and run_id in self._reported and (
                self._reported[run_id] == said or not final):
            return {"kind": "silent"}
        # A turn that ended at a step that is the person's, handed to the live
        # browser (`browser_handoff`). The run is open at its prompt waiting
        # for it, so that is what is put in front of them rather than a result;
        # a change to Rouh's own code that landed on the way still has what
        # became of its deploy said first.
        handoff = (browser_handoff.find(final)
                   if kind in ("agent.stopped", "work.nothing-new", "work.landed") else None)
        rouh_landed = kind == "work.landed" and space == "rouh"
        if (handoff is None and kind in ("work.landed", "work.nothing-new", "agent.stopped")
                and await self._goal_step_done(run_id, final, result["files"],
                                               result.get("sha"))):
            # A goal step's run: its step and the goal's chat say it, no card.
            result["kind"] = "goal_step"
            self._reported[run_id] = said
            return result
        if (kind == "work.landed" or run.get("stalled") or (
                kind in ("agent.stopped", "work.nothing-new") and not _left_behind(body))) and (
                handoff is None or rouh_landed):
            # Its words as the person reads them, each thing named and linked. The PAGE line stays.
            final = await plain_report.plain(run_id, final, state=(
                "" if not rouh_landed else "the change is live now" if live
                else "the change is saved and is not live yet"))
        from . import code_update

        result["short"] = await asyncio.to_thread(code_update.ended_short, run_id)
        if result["short"]:
            # An update that did not go in ends with what its owner can do, in fixed words.
            from . import update_report

            with contextlib.suppress(Exception):
                can = await asyncio.to_thread(update_report.owner_line)
                final = f"{final.rstrip()}\n\n**What you can do:** {can}" if can else final
        if kind in ("run.ended", "work.not-landed") and not (
                kind == "run.ended" and _left_behind(body) and stopped_on_purpose(run, body)
        ) and await self._goal_step_done(
                run_id, final, [], ok=False,
                why=_left_behind(body) or str(body.get("why") or result.get("reason") or "")):
            # Its step says it is stuck and why; the report below still goes on.
            pass
        if kind == "run.ended" and body.get("how") == API_ERROR:
            await self._show_api_failed(run_id, title, final, result, run, body)
        elif kind == "run.ended" and not _left_behind(body):
            await self._show_cut_short(run_id, title, result, run, body)
        elif kind == "run.ended":
            await self._settle_left(run_id, title, final, result, run, body, ended=True)
        elif run.get("stalled") and (kind in ("agent.pause-ended", "work.landed") or (
                kind == "work.nothing-new" and not _left_behind(body))):
            # Its turn was called over for it, so whatever was saved on the
            # way, it is never a "Done": what it was waiting for never came.
            await self._show_stalled(run_id, title, final, result, run,
                                     landed=kind == "work.landed")
        elif handoff is not None and not rouh_landed:
            await self._show_handoff(
                run_id, title, handoff, result,
                saved=saved_files(result["files"]) if kind == "work.landed" else "")
        elif kind == "agent.stopped":
            await self._show_done(run_id, title, final, result)
        elif kind == "work.nothing-new":
            if _left_behind(body):
                # Work left uncommitted is never an "Answer" with Done on it, and never a
                # "Needs you" either: Rouh settles it itself (`_settle_left`).
                await self._settle_left(run_id, title, final, result, run, body, ended=False)
            elif space == "rouh":
                await self._show_done(run_id, title, final, result)
            else:
                await self._show_answer(run_id, title, final, result)
        elif kind == "work.not-landed":
            if body.get("needs_person"):
                # Rung six of the ladder in land.sh. The conflict record is
                # written and the question reaches the person from one place
                # with both sides and the four choices on it (`ConflictFeed`
                # in runtime.py). A "Needs you" card here as well would be
                # the same news twice, and the plainer half of it.
                result.update(kind="conflict", conflict=body.get("conflict"),
                              question=body.get("question"))
                log.warning("run %s needs the person to decide its conflict: %s",
                            run_id, body.get("question") or result.get("reason"))
            elif (body.get("technical") or body.get("cut_off")
                  or _CUT_OFF.search(str(body.get("reason") or ""))):
                # Not the work's own failure and nothing for the person to answer: the program
                # lands it again by itself (`one/runs.py`, ``land_stranded``). Never "Needs you".
                await self._show_saving_again(run_id, title, result, space)
            elif space == "assistant":
                await self._show_needs_you(run_id, title, result)
            else:
                await self._show_code_needs_you(run_id, title, result, space)
        elif space == "rouh":
            await self._show_change(run_id, title, final, result)
        elif space != "assistant":
            await self._show_code(run_id, title, final, result, space)
        else:
            page = pick_page(result["files"], final)
            if page:
                await self._show_page(run_id, title, page, final, result)
            else:
                await self._show_files(run_id, title, result["files"], final, result)
        if handoff is not None and rouh_landed:
            await self._show_handoff(run_id, title, handoff, result,
                                     saved="a change to your own code, reported above")
        if result.get("kind") in ("page", "files", "answer", "change", "handoff", "stalled"):
            self._reported[run_id] = said
        await self._phone(run_id, title, final, result)
        return result

    # --- rung five: the run is gone, so redo rather than untangle ---------------

    async def _redone(self, run_id: str, body: dict) -> dict | None:
        """The program started a fresh run to write a change again (one/runs.py, ``_redo``).

        Rung five of the ladder on card 488: the run that wrote the code could not reconcile its
        clash and Rouh's merge pass could not land it, so the change is written again on top of what
        is on main now, which on 20 September 2026 took one pass where untangling took two and got
        nowhere. The fresh run is the same request, so it reports in the conversation the old one
        came from, and is made by whoever made the old one.
        """
        fresh = str(body.get("as") or "")
        if not fresh or run_id in self._redone:
            return None
        self._redone.add(run_id)
        try:
            run = await self._run_now(run_id, LATE_PATIENCE)
        except Exception:  # noqa: BLE001 - said with what is known
            run = {}
        title = (run.get("title") or "the job").strip()
        started_in = runs.chat_of(run_id)
        if started_in:
            runs.record(fresh, title=f"Again: {title}"[:120],
                        brief=runs.request_of(str(run.get("brief") or ""))[:4000], policy=runs.ONE_POLICY,
                        workspace=str(run.get("space") or "assistant"), state="running", phase="starting",
                        first=True)
            runs.came_from(fresh, started_in)
        with contextlib.suppress(Exception):
            task_origin.same_maker(run_id, fresh)
        log.info("run %s could not land its clash, so %s is writing it again", run_id, fresh)
        with answering_in(runs.reports_to(run_id)):
            await self._say(
                f'[A job finished and its work would not go onto main: "{title}". Something '
                "landed there while it ran and the two collide, it could not be merged, so a fresh "
                "job has been started to write the change again on top of what is there now. "
                "Nothing is lost. Tell the person that in one short sentence. Do not start anything.]")
        return {"id": run_id, "kind": "redone", "redo": fresh}

    # --- a turn that saved nothing ----------------------------------------------

    async def _show_answer(self, run_id, title, final, result) -> None:
        """An answer, or work done on the server itself: nothing was saved to a repository."""
        text = answer_from(final) or (
            "It finished without saving anything, and its last message could not be read.")
        card_id = await self._card(f"Answer: {title}", [{"block": "text", "text": text}],
                                   foot={"ended": run_report.DONE})
        result.update(kind="answer", card_id=card_id)
        log.info("one run %s finished and saved nothing", run_id)
        spoken = summary_from(final, limit=1500)
        await self._say(
            f'[A job has finished: "{title}". It saved nothing to the workspace; what it did or '
            f"found is on the screen as card {card_id}. In its own words: "
            f"{spoken or 'it said nothing that could be read'} Give the person that in one or "
            "two short sentences. Do not start anything.]"
        )

    async def _show_done(self, run_id, title, final, result) -> None:
        """A run in a folder of its own, which has nothing to save."""
        text = answer_from(final) or "It finished, and its last message could not be read."
        short = bool(result.get("short"))
        card_id = await self._card(f"{'Not finished' if short else 'Done'}: {title}",
                                   [{"block": "text", "text": text}],
                                   foot={"ended": run_report.STOPPED if short else run_report.DONE})
        result.update(kind="answer", card_id=card_id)
        log.info("one run %s finished its turn", run_id)
        spoken = summary_from(final, limit=1500)
        await self._say(
            f'[A job {"ended without finishing what it was for" if short else "has finished"}: '
            f'"{title}". What it did or found is on the screen as card '
            f"{card_id}. In its own words: {spoken or 'it said nothing that could be read'} "
            "Tell the person in one or two short sentences. Do not start anything.]"
        )

    # --- work in a repository added as a space ------------------------------------

    async def _show_code(self, run_id, title, final, result, space) -> None:
        summary = summary_from(final)
        blocks: list[dict] = []
        if summary:
            blocks.append({"block": "text", "text": summary})
        # Its files and its commit are kept on the run and not shown (Petar, 4 December 2026).
        if result.get("branch"):
            where = (f"Pushed on the branch {result['branch']}, for a pull request into "
                     f"{result.get('target') or 'its development branch'}.")
            blocks.append({"block": "text", "text": "It is saved on a branch of its own, ready "
                           "to be merged into " + (result.get("target") or "its development branch")
                           + "."})
            if result.get("compare"):
                blocks.append({"block": "link", "text": "Open the pull request",
                               "href": result["compare"]})
        else:
            where = f"Saved on {space}'s main branch at {str(result.get('sha') or '')[:7]}."
            blocks.append({"block": "text", "text": f"It is saved on {space}'s main branch."})
        card_id = await self._card(f"Done: {title}", blocks,
                                   foot={"ended": run_report.DONE,
                                         "sha": result.get("sha") or "",
                                         "branch": result.get("branch") or "",
                                         "where": space})
        result.update(kind="files", card_id=card_id)
        log.info("one run %s in %s saved its work: %s", run_id, space, where)
        await self._say(
            f'[A job in the repository {space} has finished: "{title}". {where} Card {card_id} '
            f"lists the files. What it did, in its own words: {summary or 'it did not say'} "
            "Tell the person in one or two short sentences. Do not start anything.]"
        )

    async def _show_saving_again(self, run_id, title, result, space) -> None:
        """A run whose work did not reach main for a technical reason: said plainly, with nothing
        asked of the person, because the program lands it again by itself (Petar, 9 December 2026:
        "why the work couldn't be saved. What does saved mean anyway?")."""
        why = plain_reason(result.get("reason") or "")
        where = "your own code" if space == "rouh" else (
            "your workspace" if space == "assistant" else f"the repository {space}")
        said = (f"Its work is finished but not saved to {where} yet: {why.rstrip('.')}. "
                "It is kept, and Rouh saves it again by itself and says when it is there.")
        card_id = await self._card(f"Saving again: {title}", [{"block": "text", "text": said}],
                                   foot={"ended": run_report.STOPPED,
                                         "why": "its work is being saved again"})
        result.update(kind="saving_again", card_id=card_id, reason=said)
        log.warning("one run %s in %s is not on main yet and is landed again: %s",
                    run_id, space, result.get("reason"))
        await self._say(
            f'[The job "{title}" finished, but its work is not saved yet: {why} It is landed '
            "again by itself; nothing is needed from the person. Tell them in one short sentence, "
            "without error names or codes. Do not start anything.]"
        )

    async def _show_code_needs_you(self, run_id, title, result, space) -> None:
        reason = plain_reason(result.get("reason") or "")
        where = "your own code" if space == "rouh" else f"the repository {space}"
        card_id = await self._card(f"Needs you: {title}", [{"block": "text", "text": reason}],
                                   foot={"ended": run_report.STOPPED,
                                         "why": "its work could not be saved"})
        result.update(kind="needs_you", card_id=card_id)
        log.warning("one run %s in %s could not be saved: %s", run_id, space, reason)
        await self._say(
            f'[The job "{title}" in {where} stopped, but its work could not be saved: '
            f"{reason} Tell the person in one or two short sentences.]"
        )

    # --- a change to Rouh's own code ------------------------------------------

    async def _show_change(self, run_id, title, final, result) -> None:
        """A change to Rouh's own code: pushed to main, and deployed here.

        The deploy has already been started, in ``report``, so the card says
        what was deployed rather than what somebody meant to deploy. Nobody is
        asked, and no model has to remember to call anything: that step is what
        stood between a change being on main and a change being live.
        """
        summary = summary_from(final)
        sha = str(result.get("sha") or "")[:7]
        # Already done, in `report`, because it happens whoever started the run.
        deployed = result.get("deployed") or NOT_DEPLOYED
        # Whether the commit is what the machine is serving, checked against the
        # health pages rather than assumed. A change on main that nothing is
        # serving is not done, and is never said as though it were.
        live = bool(result.get("live"))
        blocks: list[dict] = []
        if summary:
            blocks.append({"block": "text", "text": summary})
        where = (f"Already on Rouh's main at {sha}, from an earlier attempt of the same "
                 "change, so nothing was pushed twice"
                 if result.get("already") and not result.get("pushed_itself")
                 else f"Pushed to Rouh's main at {sha}")
        # Whether it is live, in words: its files, commit and deploy are kept on the run and in
        # this result, for Rouh, and are not shown (Petar, 4 December 2026).
        said_live = _live_words(summary, live, deployed)
        if said_live:
            blocks.append({"block": "text", "text": said_live})
        card_id = await self._card(f"Changed: {title}", blocks,
                                   foot={"ended": run_report.DONE if live else run_report.STOPPED,
                                         "why": "" if live else "it is not live yet",
                                         "sha": sha, "where": "Rouh",
                                         "touched": result["files"]})
        result.update(kind="change", card_id=card_id, deployed=deployed, live=live)
        log.info("change to Rouh %s pushed to main at %s; live: %s; deploy: %s",
                 run_id, sha, live, deployed)
        if live:
            went = (f"and it is deployed already - {deployed} - with nobody asked, "
                    "which is the standing policy")
            ending = ("Tell the person in one or two short sentences, saying what was pushed "
                      "and what was deployed. Do not call deploy_myself: it has been deployed.")
        else:
            went = (f"and it is NOT live: {deployed}. The work is on main and the machine is "
                    "not serving it, so this change is not done")
            ending = ("Tell the person in one or two short sentences: say plainly that the "
                      "change is on main and is not live, and say why. Do not call it done.")
        await self._say(
            f'[The change to your own code has finished: "{title}". {where}, {went}. '
            f"Card {card_id} is its report. What it did, in its "
            f"own words: {summary or 'it did not say'} {ending}]"
        )

    # --- a run that ended with work nobody saved ----------------------------------

    async def _settle_left(self, run_id, title, final, result, run, body, *, ended: bool) -> None:
        """A run, or its turn, ended with work that is not on main: Rouh settles it itself.

        Petar, 20 December 2026, of a "Needs you" card for run 7975441e, stopped because he had
        stopped that work, which listed fifteen file paths, said its paragraph twice and asked
        him nothing: "I shouldn't receive that message. It tells me nothing, it is too busy, I
        don't understand it let alone a simple user." What to do with leftover work is a
        technical choice, and technical choices are Rouh's. So:

        - **Stopped on purpose** (by the person, by Rouh, by the program's own tidying:
          `stopped_on_purpose`): nothing is said. The leftovers stay in its folder, which the
          program never removes while it holds work, and the normal tidying clears them later.
        - **Set aside by the run itself**, carried on below and finding its work superseded
          (its last words start ``SET ASIDE:``): nothing is said either.
        - **Anything else**, once: the run is carried on with `SETTLE`, which has it judge
          whether the work is still wanted, and land it if it is, or set it aside if newer work
          on main replaced it. Its next turn is what is reported, the ordinary way.
        - **Carried on already and still not on main**, or it cannot be carried on: one plain
          sentence, with nothing to decide and no file paths (`NOT_FINISHED`); what it left is
          on the run's page, behind the report's link.
        """
        left = _left_behind(body)
        cwd = str(run.get("cwd") or body.get("kept_at") or "")
        if ended and stopped_on_purpose(run, body):
            result.update(kind="set_aside", reason="it was stopped on purpose")
            log.info("run %s was stopped on purpose and left work behind, kept quietly: %s "
                     "(checkout %s)", run_id, left, cwd or "gone")
            return
        aside = SET_ASIDE.search(final or "")
        if aside:
            result.update(kind="set_aside", reason="it set its own work aside")
            log.info("run %s set its leftover work aside: %s (checkout %s)",
                     run_id, aside.group(0).strip()[:200], cwd or "gone")
            return
        if await self._carry_on_once(run_id, run):
            result.update(kind="settling", reason=left)
            log.info("run %s ended with work not on main (%s): carried on once to settle it",
                     run_id, left)
            return
        card_id = await self._card(f"Stopped: {title}",
                                   [{"block": "text", "text": NOT_FINISHED}],
                                   foot={"ended": run_report.STOPPED})
        result.update(kind="cut_short", card_id=card_id, reason=NOT_FINISHED,
                      saved=bool(body.get("saved") or run.get("landed")))
        log.warning("run %s did not finish and could not be settled by itself: %s (checkout %s)",
                    run_id, left, cwd or "gone")
        await self._say(
            f'[The job "{title}" stopped before it finished, and carrying it on did not finish '
            "it either. Its unsaved work is kept. Tell the person in one plain sentence that it "
            "did not finish and that they can ask again if they still want it. No file names, "
            "no folders, no codes. Do not start anything.]"
        )

    async def _carry_on_once(self, run_id: str, run: dict) -> bool:
        """Carry the run on with `SETTLE`, once in its life. True when it was carried on."""
        if str(run.get("kind") or "agent") != "agent":
            return False
        try:
            if not await asyncio.to_thread(_claim_settle, run_id):
                return False
        except Exception:
            log.exception("could not read whether run %s was carried on to settle already", run_id)
            return False
        try:
            await self.one.ask("say", run=run_id, text=SETTLE)
        except Exception as exc:  # noqa: BLE001 - said once, plainly, instead
            log.warning("run %s could not be carried on to settle its leftover work: %s",
                        run_id, exc)
            return False
        return True

    async def _show_cut_short(self, run_id, title, result, run, body) -> None:
        """The run is over before it finished, and nothing of it is left behind to save.

        Never a Done, and never silence: the chat it came from is told that it stopped,
        why, and what that means for its work (`cut_short`).
        """
        if await start_check.told(run_id):
            result["kind"] = "told"  # the tool that started it has just answered that it did not start
            return
        why = cut_short_why(body, run)
        earlier = bool(body.get("saved") or run.get("landed"))
        left = str(body.get("left") or "")
        fresh = never_started(body) and not run.get("started_at")
        stopped = (f"It could not be started again: {why}." if never_started(body) else
                   f"It stopped part way through, because {why}.")
        if fresh:
            said = f"It never started, because of a problem on Rouh's side, not yours: {why}. Nothing was done."
        elif left:
            said = (f"Its earlier work is on main, but the rest is not ({left}). {stopped}"
                    if earlier else f"None of it reached main ({left}). {stopped}")
        elif earlier:
            said = (f"What it saved before then is on main; nothing after that was changed. "
                    f"{stopped}")
        else:
            said = f"Nothing was changed. {stopped}"
        if fresh and start_check.machinery(str(body.get("why") or "")):
            await asyncio.to_thread(
                self_repair.once, "start:jobs", name="jobs that cannot start",
                what="a job could not be set up, though Rouh tried several times",
                # Where to read the reason, and not the reason: git's words can hold the names of files.
                facts=[f"Run {run_id} failed to start. Its own record (one_runs) and the worker's log say why."],
                good="Jobs start again", link=f"/run/{run_id}")
        said += " Ask again to try it once more." if fresh else " Ask again to start it over."
        blocks = [{"block": "text", "text": said}]
        card_id = await self._card(f"{'Did not start' if fresh else 'Stopped'}: {title}", blocks,
                                   foot={"ended": run_report.STOPPED,
                                         "why": "it did not start" if fresh else "it did not finish"})
        result.update(kind="cut_short", card_id=card_id, saved=earlier, reason=said, never_started=fresh)
        log.warning("one run %s stopped before it finished: %s", run_id, why)
        await self._say(
            f'[The job "{title}" {"never started" if fresh else "did not finish"}. {said} Card {card_id} '
            "says so. Tell the person plainly, in one or two short sentences, that it "
            f"{'did not start' if fresh else 'stopped'}, "
            "why, and what that means for its work, as said here. Do not say it is done. "
            "Do not start anything.]"
        )

    async def _show_api_failed(self, run_id, title, final, result, run, body) -> None:
        """The program stopped the run because API errors kept cutting its turns off.

        Never a Done: its work stopped part way, and the person is told so, with
        the error, what of it is on main and where the rest is kept
        (`one/runs.py`, ``Runs.api_error``; run 67bb6fe8, 28 November 2026).
        """
        why = " ".join(str(body.get("why") or run.get("ended_why")
                           or "API errors kept cutting its turns off").split())
        if why.startswith("stopped: "):
            why = why[len("stopped: "):]
        left = _left_behind(body)
        saved = bool(body.get("saved"))
        where = ("Some of its work is on main" + (f"; {left}." if left else ".") if saved
                 else (f"None of its work reached main: {left}." if left
                       else "None of its work reached main."))
        blocks = [{"block": "text", "text": f"It was stopped because {why}."},
                  {"block": "text", "text": where}]
        card_id = await self._card(f"Failed: {title}", blocks,
                                   foot={"ended": run_report.FAILED, "why": why})
        result.update(kind="failed", card_id=card_id, reason=why, saved=saved)
        log.warning("one run %s was stopped for API errors: %s", run_id, why)
        await self._say(
            f'[The job "{title}" did not finish: the program stopped it because {why}. {where} '
            f"Card {card_id} says so. Tell the person plainly, in one or two short sentences, "
            "that it failed and why. Do not say it is done. Do not start anything.]"
        )

    async def _show_stalled(self, run_id, title, final, result, run, *,
                            landed: bool = False) -> None:
        """A turn that paused for what it started, and nothing ever woke it.

        Not a finish, and never called Done: the run said it would carry on
        when something reported, and nothing did (``run["stalled"]`` says
        what). Its closing words are kept under that, because they are what it
        meant to do next.
        """
        why = str(run.get("stalled") or "nothing woke it")
        blocks = [{"block": "text", "text": f"It stopped waiting: {why}. Ask Rouh to carry it on if you "
                                              "still want it."}]
        saved = ""
        if landed:
            sha = str(result.get("sha") or "")[:7]
            saved = f"What it had done by then is on main at {sha}"
            shown = "What it had done by then is saved"
            if result.get("deployed"):
                saved += (f", deployed: {result['deployed']}" if result.get("live")
                          else f", and NOT live: {result['deployed']}")
                shown += (", and it is live" if result.get("live")
                          else f", but not live yet: {run_report.no_commits(result['deployed'])}")
            saved += "."
            blocks.append({"block": "text", "text": shown + "."})
        elif run.get("landed"):
            saved = f"Its earlier work is on main at {str(run['landed'])[:7]}."
            blocks.append({"block": "text", "text": "Its earlier work is saved."})
        said = answer_from(final)
        if said:
            blocks.append({"block": "text", "text": said})
        card_id = await self._card(f"Stopped: {title}", blocks,
                                   foot={"ended": run_report.STOPPED,
                                         "why": "it did not finish"})
        result.update(kind="stalled", card_id=card_id, reason=why)
        log.warning("one run %s stopped waiting: %s", run_id, why)
        await self._say(
            f'[The job "{title}" was waiting on work it started, and {why}, so its turn was '
            f"called over. {saved} Card {card_id} says so. Tell the person plainly in one or two short "
            "sentences that it did not finish. Do not say it is done. Do not start anything.]"
        )
