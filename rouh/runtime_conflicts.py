"""A job whose work will not go onto main, put in front of the person and carried out once they choose.

`ConflictFeed` watches the records `land.sh` writes (`rouh/conflicts.py`), draws each one that waits on the
person on the orb, the task list, out loud and as a notice, and sends what they pick to the job that raised
it, or carries it out here when that job is gone.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what this needs of the process - its tabs, its crew, the one program - is imported from `runtime`
inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
from pathlib import Path

from . import artifacts, conflicts, decision_sources, memory as memory_mod, notices, runs
from .config import config

log = logging.getLogger("rouh")


def conflicts_land_script() -> Path:
    """Where ``land.sh`` is: the setting, or the copy beside this package."""
    return Path(config.land_script or (Path(__file__).resolve().parent.parent / "land.sh"))


def _owner_of(path: str) -> str:
    """The Linux user that owns a checkout, or "" when it cannot be said."""
    try:
        import pwd

        return pwd.getpwuid(os.stat(path).st_uid).pw_name
    except Exception:
        return ""


class ConflictFeed:
    """A job whose work will not go onto main, put in front of the person.

    ``land.sh`` climbs the ladder by itself, merging a clash with Rouh's own
    merge pass when the worker could not, and a record waits on the person only
    when the two sides truly want opposite things (`rouh/conflicts.py`, card
    1684). This watches the directory those records are written to, and when
    one of them is waiting it puts the question in the four places the person
    might be, carrying enough with it that they never have to go back to the
    conversation it came from:

    * **the orb** goes red, dashed and NEEDS YOU, because the record becomes a
      waiting node in the work tree, and clicking that node says which job and
      what the question is
    * **the task list** shows the job's row red, with the one line on it
    * **out loud**, once, when nobody is talking: the line and the four choices,
      and a spoken "take mine" is answered with ``answer_conflict``
    * **Telegram**, for when they are not at the screen at all

    Once means once per conflict, for ever, and not once per start of this
    process: what was said and what was sent is written onto the record itself
    (``said_at``, ``phoned_at``), because what this class remembers is gone at
    every deploy, and on 18 October 2026 Petar was read the same two questions
    again after one. And each is asked of the record as it is on disk at the
    moment it would be said (`conflicts.still_waiting`): a question answered,
    landed or closed since the sweep is not said at all.

    The records are read off disk on every sweep rather than remembered, for the
    same reason the task list is read from the database: they are written by
    other processes, under other users, and they have to survive a restart of
    this one. A record is a file, so a question asked before a deploy is still
    being asked after it.
    """

    #: How often the directory is looked at. A conflict is rare and nobody is
    #: watching the clock for one, and a directory listing of a handful of small
    #: files costs nothing.
    interval = 3.0
    task: asyncio.Task | None = None
    #: What was last sent for each record, so the same question is drawn once.
    shown: dict[str, tuple] = {}
    #: The card each waiting record was drawn as, so the row and the node can
    #: point at it and a second sweep does not draw a second card.
    cards: dict[str, int] = {}
    #: The records said out loud and sent to Telegram, so neither happens twice.
    spoken: set[str] = set()
    phoned: set[str] = set()
    #: Which row on the task list each record is drawn as, and which of those
    #: rows this made up rather than folded onto a job that was already there.
    #: A list only ever adds to what a tab is showing, so a row nothing else
    #: owns has to be named to be taken off one (`tasks_forgotten`).
    row_of: dict[str, str] = {}
    own_rows: set[str] = set()

    @classmethod
    def waiting(cls) -> list[dict]:
        """Every conflict waiting on the person, newest first."""
        try:
            return conflicts.waiting_now(cfg=config)
        except Exception:
            log.exception("could not read the conflict records")
            return []

    @classmethod
    def blocks(cls) -> list[dict]:
        """The decision cards, for a tab that has just opened."""
        out = []
        for record in cls.waiting():
            block = conflicts.conflict_block(record)
            block["card_id"] = cls.cards.get(str(record.get("id")))
            out.append(block)
        return out

    @classmethod
    def rows(cls) -> list[dict]:
        """The task rows for jobs stuck on a conflict, folded into the list."""
        out = []
        for record in cls.waiting():
            row = conflicts.task_row(record)
            row["card_id"] = cls.cards.get(str(record.get("id")))
            out.append(row)
        return out

    @classmethod
    def start(cls) -> None:
        if cls.task is None or cls.task.done():
            cls.task = asyncio.create_task(cls._loop())

    @classmethod
    async def stop(cls) -> None:
        if cls.task is not None:
            cls.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls.task
            cls.task = None

    @classmethod
    async def _loop(cls) -> None:
        while True:
            try:
                await asyncio.sleep(cls.interval)
                await cls.sweep()
                # A question that could not be said because somebody was
                # talking, or because no tab was open, is tried again. Nobody
                # is coming to look for it.
                await cls.say_again()
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - a sweep must never kill the app
                log.exception("the conflict sweep stumbled; continuing")

    @classmethod
    async def sweep(cls) -> None:
        """Draw what is newly waiting, and take away what has been answered."""
        from .runtime import _announce_tasks, TreeFeed

        # The records on disk and the register, read on a thread rather than on the loop.
        waiting, stuck = await asyncio.to_thread(lambda: (cls.waiting(), cls.stuck()))
        now = {str(r.get("id")): r for r in waiting if r.get("id")}
        still: set[str] = set()
        for rid, record in now.items():
            job = str(conflicts.task_row(record)["id"])
            cls.row_of[rid] = job
            still.add(job)
            # The fifth state a run can be in. Its work will not go onto main
            # and only a person can say what happens next, which is a different
            # thing from failing, and the register says so rather than leaving
            # the orb to be the only place it is visible.
            with contextlib.suppress(Exception):
                runs.in_conflict(job, str(record.get("question") or ""))
        changed = False
        # Every run the register still says is stuck on a conflict that no
        # waiting record names. Asked of the register rather than remembered,
        # because what this last saw is gone with every restart and the fifth
        # state is not: a conflict answered while Rouh was down, or answered by
        # `land.sh` in the job's own checkout, left a run saying it needed a
        # person for ever, and nothing was ever going to take it back.
        for job in stuck:
            if job in still:
                continue
            changed = True
            await cls.take_the_row_away(job)
        for rid, record in now.items():
            key = (record.get("state"), record.get("question"))
            if cls.shown.get(rid) == key:
                continue
            cls.shown[rid] = key
            changed = True
            await cls.show(record)
        for rid in [k for k in cls.shown if k not in now]:
            # Answered, parked or landed: the question is over, and the row, the
            # node and the orb have to stop saying it is not.
            cls.shown.pop(rid, None)
            cls.cards.pop(rid, None)
            cls.spoken.discard(rid)
            cls.phoned.discard(rid)
            changed = True
            await cls.take_the_row_away(cls.row_of.pop(rid, ""))
        if changed:
            TreeFeed.poke()
            await _announce_tasks()

    @classmethod
    def stuck(cls) -> list[str]:
        """Every run the register says is stuck on a conflict."""
        try:
            return runs.conflicted()
        except Exception:
            log.exception("could not ask the register which runs are in a conflict")
            return []

    @classmethod
    async def take_the_row_away(cls, row_id: str) -> None:
        """Stop a row saying a question is open once it has been answered.

        Two kinds of row, and they come off in two different ways. A row this
        made up for a job nothing else on this machine knows about is dropped by
        name, because a list only ever adds to what a tab shows. A row that
        belongs to a real job stays, with the question and the red taken off it:
        the job is still on the list, it is only not waiting any more.
        """
        from .runtime import Hub

        if not row_id:
            return
        # Whatever it was doing before the conflict, it is that again: the
        # register kept the run's own word for where it was all along.
        with contextlib.suppress(Exception):
            runs.out_of_conflict(row_id)
        with contextlib.suppress(Exception):
            if row_id in cls.own_rows:
                cls.own_rows.discard(row_id)
                await Hub.broadcast({"type": "tasks_forgotten", "ids": [row_id]})
            else:
                await Hub.broadcast({"type": "task", "id": row_id, "conflict": "",
                                     "asking": False, "detail": ""})

    @classmethod
    async def show(cls, record: dict) -> None:
        """One waiting conflict, in all four places."""
        from .runtime import Hub, memory

        rid = str(record.get("id"))
        if record.get("card_id"):
            # Drawn already, before this process started: the card is in its
            # thread, so it is pointed at rather than drawn a second time.
            cls.cards[rid] = int(record["card_id"])
            await cls.reach_out(record)
            return
        spec = conflicts.card(record)
        card_id = None
        # The thread the job was started from, so the question lands where it
        # was asked for, the same as the job's report and its permission
        # questions, and General for a job no thread started (`runs.reports_to`).
        # `to_thread` carries the context across with it, which is how
        # `artifacts.keep` is told which thread it is in.
        chat = runs.reports_to(str(record.get("run") or ""))
        with memory_mod.answering_in(chat), contextlib.suppress(Exception):
            card_id, spec = await asyncio.to_thread(artifacts.keep, memory, spec)
        if card_id is not None:
            cls.cards[rid] = card_id
            with contextlib.suppress(Exception):
                conflicts.set_state(record, record.get("state") or conflicts.WAITING,
                                    cfg=config, card_id=card_id)
            # The button inside the card answers by the card's number, so the
            # block carries it too.
            spec = dict(spec)
            spec["blocks"] = [dict(spec["blocks"][0], card_id=card_id)]
        said = {"type": "ui", "spec": dict(spec, at=time.time())}
        # Drawn on the screens standing in that thread and on no other.
        said["chat"] = chat
        with contextlib.suppress(Exception):
            await Hub.broadcast(said)
        log.warning("a conflict needs the person: %s (%s)", record.get("question"), rid)
        await cls.reach_out(record)

    @classmethod
    async def reach_out(cls, record: dict) -> None:
        """Say it out loud when nobody is talking, and tell the person once: a notice on
        their screen, which goes to the phone if it is left there (`rouh/notices.py`).

        Each only if the record still needs the person this moment, and each
        only once per conflict, which the record itself remembers."""
        from .runtime import _decision_number

        rid = str(record.get("id"))
        if rid not in cls.phoned:
            fresh = await asyncio.to_thread(conflicts.still_waiting, rid, cfg=config)
            if fresh is None:
                return
            cls.phoned.add(rid)
            if not fresh.get("phoned_at"):
                with contextlib.suppress(Exception):
                    conflicts.set_state(fresh, fresh.get("state") or conflicts.WAITING,
                                        cfg=config, phoned_at=time.time())
                with contextlib.suppress(Exception):
                    # One decision a file, however many jobs collided in it.
                    number = await asyncio.to_thread(
                        _decision_number, "conflict",
                        "file:" + decision_sources.ConflictSource._file_of(fresh))
                    run = str(fresh.get("run") or "")
                    await notices.phone(
                        conflicts.telegram_text(fresh, number), kind="conflict",
                        key=f"conflict:{rid}",
                        link=(f"/decisions/{number}" if number else f"/run/{run}" if run else ""))
        await cls.say_it(rid)

    @classmethod
    async def say_it(cls, rid: str) -> None:
        """The question out loud, once per conflict, and only while it still waits."""
        from .runtime import announce, conversation_busy

        if rid in cls.spoken or conversation_busy():
            return
        fresh = await asyncio.to_thread(conflicts.still_waiting, rid, cfg=config)
        if fresh is None:
            return
        if fresh.get("said_at"):
            cls.spoken.add(rid)
            return
        if await announce(conflicts.spoken_note(fresh),
                          runs.reports_to(str(fresh.get("run") or ""))):
            cls.spoken.add(rid)
            with contextlib.suppress(Exception):
                again = conflicts.still_waiting(rid, cfg=config) or fresh
                conflicts.set_state(again, again.get("state") or conflicts.WAITING,
                                    cfg=config, said_at=time.time())

    @classmethod
    async def say_again(cls) -> None:
        """A question nobody could be told about because somebody was talking."""
        from .runtime import conversation_busy

        for record in cls.waiting():
            rid = str(record.get("id"))
            if rid in cls.spoken or record.get("said_at") or conversation_busy():
                continue
            await cls.say_it(rid)

    @classmethod
    async def answer(cls, conflict_id: str, pick) -> dict:
        """The person picked one of the four, by click, by key or by voice.

        The pick is written onto the record and then sent to the worker that
        wrote the code, which is the only thing that can look at the result in a
        browser before it is pushed. Where that worker is gone, Rouh carries
        the pick out itself and says so: a decision the person has already made
        must not be lost because the job that raised it has stopped.
        """
        from .runtime import Hub

        record = None
        for found in conflicts.read_all(cfg=config):
            if str(found.get("id")) == str(conflict_id):
                record = found
                break
        if record is None:
            return {"ok": False, "why": "there is no conflict by that name any more"}
        if record.get("state") not in (conflicts.WAITING, conflicts.PARKED):
            # Answered already, here or on the phone or out loud, or the job
            # took it back itself. Said rather than swallowed.
            return {"ok": False, "why": "that one has already been decided"}
        picked = conflicts.choice(pick)
        if picked is None:
            return {"ok": False, "why": f"{pick!r} is not one of the four choices"}
        record = conflicts.answer(record, picked["n"], cfg=config) or record
        note = conflicts.answered_note(record, picked["n"])
        # Two different things, and they must not share a name. The card says
        # which happened, and "it went back to the job" about a job that has
        # stopped would be the one sentence here that is not true.
        told = await cls.tell_the_worker(record, note)
        carried = False
        if not told and picked["how"] in ("mine", "theirs"):
            carried = await cls.carry_it_out(record, picked)
        # After both, and with the record left in `shown`, because the sweep is
        # what takes the row and the red off every screen: popping it here first
        # left the question on the task list with nothing to take it away.
        await cls.sweep()
        # And the row keyed by the conflict rather than by the job, which
        # `answer_conflict` used to make and nothing ever took off again: three
        # of them sat on the task list saying "Resolving the conflict - Take
        # main's, drop mine", owned by nobody, long after the jobs were over.
        # It is not made any more; this takes away the ones that are on a
        # screen already.
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "tasks_forgotten", "ids": [str(conflict_id)]})
        if picked["how"] == "park":
            said = ("Nothing moves and nothing is lost: the work stays on its own branch. "
                    "Ask for it again whenever you want to decide.")
        elif told:
            said = ("It has gone back to the job, which resolves it, proves it in the "
                    "browser again and lands it.")
        elif carried:
            said = ("That job has stopped, so it was carried out here and the work is on "
                    "main. Nothing looked at the result in a browser first.")
        else:
            said = ("Nothing here could carry it out: the job has stopped and its "
                    "checkout is gone. Its work is still on its own branch.")
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "conflict_done", "id": str(conflict_id),
                                 "choice": picked["n"], "label": picked["label"],
                                 "carried": carried,
                                 "said": f'You chose {picked["n"]}, {picked["label"]}. {said}'})
        return {"ok": True, "choice": picked["n"], "label": picked["label"],
                "sent_to_the_worker": bool(told), "carried_out_here": carried}

    @classmethod
    async def tell_the_worker(cls, record: dict, note: str) -> bool:
        """Send the pick to the job that raised it, whichever kind of job it is."""
        from .runtime import crew, one

        run_id = str(record.get("run") or "")
        if not run_id or not note:
            return False
        if one.configured():
            # A run of the program, said into its own session. The program
            # refuses an id that is not one of its runs, which is how a crew
            # job's id falls through to the crew below rather than being lost.
            try:
                await one.ask("say", run=run_id, text=note)
                log.info("the pick for %s went to run %s", record.get("id"), run_id)
                return True
            except Exception as exc:
                log.info("the one program did not take the pick for %s (%s)",
                         record.get("id"), type(exc).__name__)
        if crew is not None and crew.get(run_id) is not None:
            with contextlib.suppress(Exception):
                await crew.send(run_id, note)
                log.info("the pick for %s went to job %s", record.get("id"), run_id)
                return True
        return False

    @classmethod
    async def carry_it_out(cls, record: dict, picked: dict) -> bool:
        """Do what the person picked, here, because the worker is gone.

        Only for the two picks that are a replay with one side preferred: those
        are the person's decision rather than a change anybody wrote, so there is
        nothing for a worker to reconcile. Nothing is proved in a browser on this
        path and the card says so, because Rouh cannot drive one.

        A decision the person has already made must not be lost because the job
        that raised it has stopped, which is the whole reason this exists. The
        crew's own path is tried first, since it knows which user owns the
        checkout; where there is no job at all, the record's own checkout is
        enough, because ``land.sh`` needs nothing else.
        """
        from .runtime import crew

        rid = str(record.get("id") or "")
        mate = crew.get(str(record.get("run") or "")) if crew is not None else None
        if mate is not None:
            try:
                got = await crew.run_land_script(mate, answer=str(picked["n"]), conflict=rid)
                log.info("carried out %s for %s: %s", picked["n"], rid, got.get("reason"))
                return bool(got.get("landed"))
            except Exception:
                log.exception("could not carry out the pick for %s through the crew", rid)
                return False
        cwd = str(record.get("cwd") or "")
        script = str(record.get("land") or "") or str(conflicts_land_script())
        if not cwd or not os.path.isdir(cwd) or not os.path.isfile(script):
            log.warning("nothing here can carry out the pick for %s", rid)
            return False
        argv = ["bash", script, "--path", cwd, "--answer", str(picked["n"]),
                "--conflict", rid, "--land-dir", str(conflicts.land_dir(config)), "--quiet"]
        owner = _owner_of(cwd)
        if owner and hasattr(os, "geteuid") and os.geteuid() == 0:
            # The checkout is somebody else's and git refuses another user's
            # ("dubious ownership"), and the key that may push is theirs.
            argv = ["runuser", "-u", owner, "--", "env",
                    f"HOME={os.path.expanduser(f'~{owner}')}", *argv]
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await asyncio.wait_for(proc.communicate(), 1900.0)
        except Exception:
            log.exception("could not carry out the pick for %s", rid)
            return False
        said = [line for line in out.decode("utf-8", "replace").splitlines() if line.strip()]
        try:
            got = json.loads(said[-1]) if said else {}
        except ValueError:
            got = {}
        log.info("carried out %s for %s: %s", picked["n"], rid,
                 got.get("reason") or err.decode("utf-8", "replace")[-200:])
        return bool(got.get("landed"))
