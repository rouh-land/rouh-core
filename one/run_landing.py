"""Putting a run's work on main: the landing, and everything that follows one that did not go through.

:class:`RunLanding` is one part of :class:`one.runs.Runs`. It lands a run's commits and the checkout
of Rouh's code beside it, looks up what became of a landing that was cut off, sends back what the run
has to mend, lands again what a technical failure kept off main, and takes a clash nobody is working
on up the ladder: Rouh's merge pass, then a fresh run. It also says what a checkout still holds, and
keeps the server's own copy of the workspace following main.

``Runs`` creates and owns every piece of state used here, and supplies the other parts' operations
(``say``, ``stop``, ``request``, ``_type_message``, ``_turn_ended``, ``api_error``). The hooks, the
end of a run and the scheduler are what call these methods.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
from typing import Any

from . import agents
from .run_words import RunError, hours
from .views import ENDED, work_left

#: The runs' own log, whichever of their files a line is written from.
log = logging.getLogger("one.runs")


class RunLanding:
    """The landing of a run's work, on the same instance as the rest of ``Runs``."""

    # -- a landing cut off before it answered ------------------------------------------------
    #
    # Run 2ff454c3, 9 December 2026: its landing was ended by a signal (exit -15) after its commit
    # had gone to main and gone live, most likely by the restart its own deploy set off, and the
    # person was shown "Needs you", "DocumentsError: land said nothing (exit -15)" and "its work could
    # not be saved", about work that was saved and live. A landing that says nothing has not said the
    # work failed: whether it reached main, and whether it is live, is looked up before anything is
    # reported, and what is reported is said in plain words.

    #: How long to wait before each look at whether the work reached main: about five minutes in all,
    #: which covers a restart of the services and the protected core's checks of a change.
    CUT_OFF_LOOKS = (10.0, 20.0, 30.0, 60.0, 60.0, 120.0)
    #: What a landing says once it is known its work did not reach main: plain words, and a
    #: technical failure (`technical`), landed again by itself.
    CUT_OFF_NOT_SAVED = ("its landing was cut off before it finished, and its work has not reached "
                         "main yet")

    @staticmethod
    def landing_cut_off(result: dict[str, Any]) -> bool:
        """Whether a landing ended without answering: killed, timed out, or with nothing readable."""
        if result.get("landed") or result.get("cut_off"):
            return False
        reason = str(result.get("reason") or "")
        return any(words in reason for words in (
            "said nothing (exit", "said nothing readable", "said something that is not JSON",
            "took longer than"))

    async def _after_cut_off(self, run: dict[str, Any], result: dict[str, Any], *,
                             commits_only: bool = False, merge: bool = False) -> dict[str, Any]:
        """What a landing that was cut off really did: landed (and whether live) or not, in words.

        First, whether the run's commits are on main, by patch as land.sh decides it
        (``Documents.status``), looked at a few times while the services come back. When they are,
        the landing is asked once more: for work already on main it pushes nothing and says
        whether that work is live, on the server (land.sh's health pages) and in the containers
        (rouh-land, the code that runs) alike. When it is not there, the work is left for the
        program to land again by itself, and nothing about it is the person's to answer.
        """
        run_id, cwd = run["id"], run.get("cwd") or ""
        raw = str(result.get("reason") or "")
        log.warning("run %s: its landing was cut off (%s); looking up what became of its work",
                    run_id, raw[:200])
        if not run.get("repo") or not cwd or not os.path.isdir(cwd):
            return {"landed": False, "cut_off": True, "raw": raw[:400],
                    "reason": self.CUT_OFF_NOT_SAVED}
        seen: dict[str, Any] = {}
        for wait in self.CUT_OFF_LOOKS:
            await asyncio.sleep(wait)
            try:
                got = await self.docs.status(cwd, space=run["space"], target=run.get("target"),
                                             branch=run.get("branch"), flow=run.get("flow"))
            except Exception as exc:
                log.info("run %s: could not look at its checkout yet: %s", run_id, exc)
                continue
            if got.get("exists") is False:
                break
            if got.get("ok") and got.get("unsaved") == 0:
                seen = got
                break
        if not seen:
            log.warning("run %s: its work is not on main after its landing was cut off", run_id)
            return {"landed": False, "cut_off": True, "raw": raw[:400],
                    "reason": self.CUT_OFF_NOT_SAVED}
        base = run.get("base_sha") or ""
        head = str(seen.get("head") or "")
        if base and head and head == base and not seen.get("dirty"):
            # Nothing of its own to land, then or now.
            return {"landed": False, "reason": "nothing new to land"}
        try:
            again = await self.docs.land(cwd, run_id=run_id, space=run["space"],
                                         target=run.get("target"), flow=run.get("flow"),
                                         branch=run.get("branch"), title=run.get("title") or "",
                                         base=base, commits_only=commits_only, merge=merge)
        except Exception as exc:
            again = {"landed": False, "reason": f"{type(exc).__name__}: {exc}"}
        if again.get("landed"):
            log.info("run %s: its work is on main after all (%s)", run_id,
                     str(again.get("deploy_reason") or again.get("reason") or "")[:200])
            return {**again, "cut_off": True}
        # On main by its patches, and the landing could not say more: saved, and whether it is live
        # is said as not known rather than guessed either way.
        log.info("run %s: its work is on main; asking again said: %s", run_id,
                 str(again.get("reason") or "")[:200])
        return {"landed": True, "cut_off": True, "sha": seen.get("target_sha") or head,
                "landed_head": head, "files": result.get("files") or again.get("files") or [],
                "deployed": False, "deploy": "unknown",
                "deploy_reason": ("it is on main, but whether it is live could not be checked, "
                                  "because its landing was cut off before it said")}

    def _ask_once(self, run_id: str) -> bool:
        """Whether this run may be sent back to finish, and marks that it was.

        Once for the whole run, not once for each reason: a run that comes back
        saying the tests will not pass is telling the truth as often as not, and
        being asked twice would make a loop of a plain answer.
        """
        if self.finish_asks.get(run_id, 0) >= 1:
            return False
        self.finish_asks[run_id] = self.finish_asks.get(run_id, 0) + 1
        return True

    async def _land(self, run: dict[str, Any], *, driving: bool,
                    at_turn_end: bool = False, commits_only: bool = False,
                    merge: bool = False, tell: bool = True, climbing: bool = False) -> str | None:
        """Put the run's commits on main. A follow-up for Claude if it must fix a clash.

        ``at_turn_end`` is the Stop hook rather than the run's exit, and is the
        only moment a follow-up can be handed back at all. A turn that ended
        with work still in flight never gets here: it is a pause (`_turn_ended`).
        """
        run_id = run["id"]
        if run.get("redone_as"):
            # Its change is being written again by a fresh run (``_redo``): landing the old commits
            # now would put the same change on main twice. Said, never tried.
            why = f"it is being written again, on top of what is on main now, by run {run['redone_as']}"
            self.last_land[run_id] = {"landed": False, "reason": why}
            self.list.append("work.not-landed", run=run_id, body={
                "reason": why, "files": run.get("files") or [], "sent_back": False,
                "redone_as": run["redone_as"]})
            return None
        try:
            result = await self.docs.land(run["cwd"], run_id=run_id, space=run["space"],
                                          target=run.get("target"), flow=run.get("flow"),
                                          branch=run.get("branch"),
                                          title=run.get("title") or "",
                                          base=run.get("base_sha") or "",
                                          commits_only=commits_only, merge=merge)
        except Exception as exc:
            result = {"landed": False, "reason": f"{type(exc).__name__}: {exc}"}
        self.last_land[run_id] = result
        if self.landing_cut_off(result):
            # The landing stopped before it said anything: most often the restart its own deploy
            # set off ended it after the push. What became of the work is looked up, not guessed.
            result = await self._after_cut_off(run, result, commits_only=commits_only, merge=merge)
        if result.get("landed") and result.get("sha") and result.get("sha") == run.get("landed"):
            # The same commit this run's last turn was already reported as
            # landing. A run whose work is on main is recognised as landed
            # every time it is asked (`asuser.land`), so a later turn that
            # changed nothing would otherwise report the same change twice.
            result = {"landed": False, "reason": "nothing new to land"}
        if result.get("landed"):
            self.fix_tries.pop(run_id, None)
            self.stranded_tries.pop(run.get("cwd") or "", None)
            self._landing_works()
            if self.s.space(run["space"]).follow:
                await self._follow()
            body = {"sha": result.get("sha"), "files": result.get("files") or [],
                    "commits": result.get("commits")}
            if result.get("landed_head"):
                # Which of the run's own commits this landing took: everything
                # up to it is on the target, whatever ids the replay gave it.
                body["landed_head"] = result["landed_head"]
            if result.get("deploy_reason"):
                # What land.sh's own last step made of it. Landing includes
                # deploying since 21 September 2026, so by the time this entry
                # is written the commit is either being served or it is not,
                # and whoever reports the turn says which rather than guessing.
                body["deployed"] = bool(result.get("deployed"))
                body["deploy"] = result.get("deploy") or ""
                body["deploy_reason"] = result.get("deploy_reason")
            if result.get("already"):
                # It was on main before this landing ran: an earlier attempt of
                # the same work got there, and land.sh compared by patch rather
                # than by text and said so instead of calling it a collision.
                # 5f932c8's case, and the one that needs nobody at all.
                body["already"] = True
                body["dropped"] = result.get("dropped")
            if result.get("pushed_itself"):
                # On main because the run pushed it with `./land.sh` in its
                # own turn: not an earlier attempt of the same change, just
                # this one, landed a few seconds before this was asked.
                body["pushed_itself"] = True
            if result.get("branch"):
                # Pushed on its own branch, for a pull request (D42).
                body.update(branch=result["branch"], compare=result.get("compare"),
                            target=run.get("target"))
            self.list.append("work.landed", run=run_id, body=body)
            return None
        reason = str(result.get("reason") or "it did not say why")
        if reason == "nothing new to land":
            # Nothing was committed. Whether that is a run with nothing to
            # commit or a run that walked away from its own work is the
            # difference between an answer and a loss, and only the checkout
            # knows, so it is asked and the answer goes in the list.
            left = await self.what_is_left(run)
            # Decided before the entry is written, because Rouh reports a
            # turn that saved nothing off it: a turn about to carry on must not
            # be announced as one that finished with nothing to show.
            send_back = (at_turn_end and not driving and bool(left.get("dirty"))
                         and self._ask_once(run_id))
            self.list.append("work.nothing-new", run=run_id,
                             body={**left, **({"sent_back": True} if send_back else {})})
            if send_back:
                why = work_left({**left, "target": run.get("target")})
                self.list.append("work.unfinished", run=run_id, body={
                    "why": why[:400], "sent_back": True})
                return agents.finish_the_work(target=run.get("target"))
            return None
        files = result.get("files") or []
        # What land.sh decided about this collision, carried on the entry so that
        # every screen, Rouh and the person see the same one thing: which
        # record holds both sides, the question in one line, which attempt this
        # was, and whose move it is now.
        about = {name: result[name]
                 for name in ("conflict", "question", "pre_branch", "attempt",
                              "both_rewrote", "needs_person")
                 if result.get(name) not in (None, "")}
        # Rung four: the conflict goes back to the worker that wrote the code,
        # with both sides and the brief land.sh wrote for it. The run does not
        # end and nothing is said to anybody: its next stop lands it the normal
        # way. Rung six - twice failed, or both sides rewrote the same thing -
        # arrives as ``needs_person`` and is never sent back, because only the
        # person can answer it.
        handback = str(result.get("handback") or "")
        if self.check_refused(result) and not driving:
            # A check refused finished work (the design record, the page's types ...). It is the
            # run's to fix, never the person's (Petar, 6 December 2026: "either don't make this stop
            # or if it did, restart it"). At its turn's end it goes straight back to the run; after
            # it has ended, the run is carried on with it. Bounded, as a merge queue bounds its
            # retries: only once those are spent does the one notice below reach the person.
            tries = self.check_tries.get(run_id, 0)
            if tries < self.CHECK_FIX_TRIES:
                self.check_tries[run_id] = tries + 1
                follow = agents.fix_the_checks(reason, target=run.get("target"))
                # ``sent_back`` at a turn's end (the same turn carries on); ``carried_on`` when it is
                # carried on afresh: either way the turn is not over and Rouh reports neither.
                self.list.append("work.not-landed", run=run_id, body={
                    "reason": reason, "files": files, "checks": True, "try": tries + 1,
                    **({"sent_back": True} if at_turn_end else {"carried_on": True}), **about})
                if at_turn_end:
                    return follow
                self.carried_to_fix.add(run_id)
                self._spawn(self._carry_on_to_fix(run_id, follow, reason))
                return None
        if (result.get("clash") and handback and not result.get("needs_person")
                and self.fix_tries.get(run_id, 0) < 1 and not driving):
            self.fix_tries[run_id] = self.fix_tries.get(run_id, 0) + 1
            self.list.append("work.not-landed", run=run_id, body={
                "reason": reason, "files": files, "sent_back": True, **about})
            return handback
        technical = self.technical(result)
        self.list.append("work.not-landed", run=run_id, body={
            "reason": reason, "files": files, "sent_back": False,
            # The program is taking it up the ladder itself (``_climb``): what it does next is the
            # news, not this step of it, so Rouh reports nothing for it.
            **({"climbing": True} if climbing else {}),
            # Not the work's own failure and not the person's to answer: the program lands it again
            # by itself, and Rouh reports it without "Needs you" (`one_jobs.OneLander.report`).
            **({"technical": True} if technical else {}),
            **({"cut_off": True, "raw": str(result.get("raw") or "")[:400]}
               if result.get("cut_off") else {}), **about})
        if result.get("cut_off") and tell:
            self.p.tell(run_id, f"{run['title']}: {reason}. It is kept, and landed again by itself.",
                        reason="not-landed")
        elif not result.get("needs_person") and tell and not self.repairable(result):
            # A conflict the person has to decide reaches them through the
            # conflict card, out loud and on their phone (rouh/conflicts.py),
            # which carries both sides and the four choices. A second, plainer
            # line saying the same thing would be the same question twice.
            again = (" It is landed again by itself, and at once when the next landing goes through."
                     if technical else "")
            self.p.tell(run_id, f"{run['title']}: its work could not be saved to main. {reason}{again}",
                        reason="not-landed")
        return None

    # -- work a technical failure left on a branch ----------------------------------------
    #
    # Petar, 28 November 2026: finished work kept failing to go live - a lock that made every
    # git push inside a run fail ("Invalid cross-device link", `one/hardware.py`), a run's own
    # checkout of Rouh's code that nothing but the run itself ever landed, a landing cut short -
    # and each time the work sat on a branch with a decision sent to him. A technical failure is
    # never his to answer. So the program lands the code checkout beside a workspace run itself,
    # at the end of each turn and of the run, from its own process, and lands again, on a back-off,
    # any finished work whose landing failed for a reason that is not the work's own: not a
    # collision only the code's writer can reconcile, not checks the change failed, not a design
    # record it lacks.

    #: The space whose checkout a workspace run makes beside its own (`briefs.CODE_ELSEWHERE`).
    BESIDE_SPACE = "rouh"
    #: The wait before stranded work is landed again, doubled after each try up to the longest.
    #: There is no last try (Petar, 28 November 2026: "I want it to not happen again"): six tries
    #: and a stop left work off main for good whenever the cause outlasted them, and the count,
    #: kept in memory, only came back at a restart. And when any landing goes through, the cause
    #: is gone, so everything waiting is tried again at once (``_landing_works``).
    STRANDED_WAIT = 600.0
    STRANDED_WAIT_MOST = 2 * 3600.0
    #: Only runs that ended within this long are looked at. Two days, fourteen until 21 December 2026: this pass
    #: had failed at its first ended run since the day it was written (it read ``ended_at``, which is words, as a
    #: number), and the first pass that works must not put weeks-old changes on main unasked.
    STRANDED_WITHIN = 2 * 24 * 3600.0

    def _stranded_wait(self, tries: int) -> float:
        """How long after its ``tries``-th failed try stranded work is tried again."""
        return min(self.STRANDED_WAIT * (2 ** max(tries - 1, 0)), self.STRANDED_WAIT_MOST)

    def _landing_works(self) -> None:
        """A landing just went through: whatever stopped the stranded ones may have gone with it,
        so each is tried again at the next sweep rather than after its wait."""
        for path, (tries, _after) in list(self.stranded_tries.items()):
            self.stranded_tries[path] = (tries, 0.0)

    def _beside(self, run: dict[str, Any]) -> str:
        """The checkout of Rouh's code a run made beside its own (``<cwd>-code``), or ""."""
        cwd = (run.get("cwd") or "").rstrip("/")
        if not cwd or run.get("space") == self.BESIDE_SPACE:
            return ""
        path = f"{cwd}-code"
        if not os.path.exists(os.path.join(path, ".git")):
            return ""
        if not self.s.space(self.BESIDE_SPACE).repo:
            return ""
        return path

    @staticmethod
    def _head(path: str) -> str:
        try:
            import subprocess
            got = subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"], cwd=path,
                                 capture_output=True, text=True, timeout=20)
            return got.stdout.strip() if got.returncode == 0 else ""
        except Exception:
            return ""

    #: How many times finished work a check refused goes back to its run before the person hears.
    CHECK_FIX_TRIES = 2
    #: rouh/buildchecks.py's REPAIRABLE, word for word: a refusal a machine mends (a stale screen
    #: record whose screens could not be checked again this time), landed again by itself.
    REPAIRABLE = "A machine can mend this: the work is landed again by itself."

    @classmethod
    def repairable(cls, result: dict[str, Any]) -> bool:
        """Whether a landing was refused only for what landing mends by itself, given another try."""
        return cls.REPAIRABLE in str(result.get("reason") or "")

    @classmethod
    def check_refused(cls, result: dict[str, Any]) -> bool:
        """Whether a check before going live refused the work (rouh/buildchecks.py): the run's to fix."""
        reason = str(result.get("reason") or "")
        if result.get("landed") or cls.repairable(result) or result.get("clash"):
            return False
        if result.get("needs_person") or result.get("conflict") or result.get("parked"):
            return False
        return bool(result.get("checks_refused")) or reason.startswith(("Nothing was handed on", "Nothing was pushed"))

    async def _carry_on_to_fix(self, run_id: str, text: str, reason: str) -> None:
        """Carry an ended run on with what the check said, once its end has been written down."""
        for _ in range(120):
            run = self.views.runs.get(run_id)
            if run is None or run["state"] in ENDED or run["state"] == "idle":
                break
            await asyncio.sleep(1)
        run = self.views.runs.get(run_id)
        if run is None:
            return
        try:
            how = await self.say(run_id, text, by="program")
            self.list.append("work.carried-to-fix", run=run_id, body={"how": how, "reason": reason[:600]})
        except Exception as exc:  # RunError: a run that cannot be carried on; anything else alike
            self.carried_to_fix.discard(run_id)
            self.list.append("work.carried-to-fix", run=run_id, body={"how": "could not", "why": str(exc)[:300]})
            self.p.tell(run_id, f"{run['title']}: its work could not be saved to main, and it could not be "
                                f"carried on to fix it ({exc}). {reason}", reason="not-landed")

    @classmethod
    def technical(cls, result: dict[str, Any]) -> bool:
        """Whether a landing that did not land failed for a reason that is not the work's own."""
        reason = str(result.get("reason") or "")
        if result.get("landed") or reason == "nothing new to land":
            return False
        if result.get("needs_person") or result.get("conflict") or result.get("parked"):
            return False
        if cls.repairable(result):
            # A stale screen record the landing could not check again this time: the next try does.
            return True
        if ("collides" in reason or "did not take it" in reason or "Nothing was handed on" in reason
                or "Nothing was pushed" in reason):
            # A collision is the writer's to reconcile; checks the change failed (rouh/buildchecks.py,
            # "Nothing was pushed" from land.sh, "Nothing was handed on" from rouh-land) and a missing
            # design record are the change's own. Landing it again would change nothing.
            return False
        if "half done" in reason or "shares no history" in reason or "holds no checkout" in reason:
            return False
        return True

    async def _land_beside(self, run: dict[str, Any], *, at_turn_end: bool = False) -> str | None:
        """Land the run's own checkout of Rouh's code, beside its checkout. A follow-up for the run
        when its work collides and it can still be sent back; else None."""
        path = self._beside(run)
        if not path:
            return None
        run_id = run["id"]
        head = await asyncio.to_thread(self._head, path)
        if not head or self.beside_done.get(path) == head:
            return None
        try:
            result = await self.docs.land(path, run_id=run_id, space=self.BESIDE_SPACE,
                                          title=run.get("title") or "")
        except Exception as exc:
            result = {"landed": False, "reason": f"{type(exc).__name__}: {exc}"}
        reason = str(result.get("reason") or "it did not say why")
        if result.get("landed") or reason == "nothing new to land":
            self.beside_done[path] = head
            self.stranded_tries.pop(path, None)
            if result.get("landed"):
                self._landing_works()
            if result.get("landed") and not result.get("already") and not result.get("pushed_itself"):
                self.list.append("beside.landed", run=run_id, body={
                    "path": path, "sha": result.get("sha"), "files": (result.get("files") or [])[:200],
                    "deployed": bool(result.get("deployed")), "deploy": result.get("deploy") or "",
                    "deploy_reason": result.get("deploy_reason") or ""})
            return None
        tries, _ = self.stranded_tries.get(path, (0, 0.0))
        tries += 1
        technical = self.technical(result)
        self.stranded_tries[path] = (tries, time.monotonic() + self._stranded_wait(tries))
        self.list.append("beside.not-landed", run=run_id, body={
            "path": path, "reason": reason[:600], "technical": technical, "try": tries,
            "files": (result.get("files") or [])[:200]})
        handback = str(result.get("handback") or "")
        if (at_turn_end and result.get("clash") and handback and not result.get("needs_person")
                and self.fix_tries.get(run_id, 0) < 1):
            self.fix_tries[run_id] = self.fix_tries.get(run_id, 0) + 1
            return f"Your checkout of Rouh's code at {path} could not be landed. " + handback
        if not technical:
            self.p.tell(run_id, f"{run['title']}: its change to Rouh's code could not be landed. {reason}",
                        reason="beside-not-landed")
        return None

    async def land_stranded(self) -> None:
        """Land again the finished work of ended runs that a technical failure kept off main."""
        from .listfile import epoch

        now_wall, now = time.time(), time.monotonic()
        for run in list(self.views.runs.values()):
            if run["state"] not in ENDED or run.get("kind") != "agent":
                continue
            if not run.get("ended_at") or now_wall - epoch(run["ended_at"]) > self.STRANDED_WITHIN:
                continue
            beside = self._beside(run)
            if beside:
                tries, after = self.stranded_tries.get(beside, (0, 0.0))
                # Never tried since this program started (tries 0) is tried too: a run that
                # ended before it lands what it left the first time it is looked at.
                if now >= after:
                    await self._land_beside(run)
            # Its own checkout, kept with commits not on main, after a landing that collided: no run
            # is left to hand the clash to, so the program merges it itself, or has it written again.
            cwd = run.get("cwd") or ""
            if (run.get("checkout") == "kept" and cwd and os.path.isdir(cwd) and self.collided(run)
                    and not run.get("climbed") and not run.get("redone_as")):
                await self._climb(run["id"], "it ended with its work colliding with main")
                continue
            # Its own checkout, kept with commits not on main, after a landing that failed for a
            # technical reason (`technical`): landed again the same way its turn's end lands it.
            if (run.get("checkout") == "kept" and cwd and os.path.isdir(cwd) and run.get("land_reason")
                    and run.get("repo") and self.s.space(run["space"]).repo
                    and self.technical({"reason": run.get("land_reason"),
                                        "conflict": run.get("conflict"),
                                        "needs_person": run.get("conflict_needs_person")})):
                tries, after = self.stranded_tries.get(cwd, (0, 0.0))
                if now < after:
                    continue
                self.stranded_tries[cwd] = (tries + 1, now + self._stranded_wait(tries + 1))
                await self._land(run, driving=False)

    # -- finished work that sits: the program climbs the ladder itself -----------------------
    #
    # Petar, 18 December 2026, about run bd48db66, whose finished Back and Forward buttons sat off
    # main for six hours: "You go back and find out why it got stuck and solve it so it doesn't get
    # stuck again." Its paused turn was called over, its landing collided, the clash was written down
    # as handed back and was never typed (``end_stale_pause`` dropped it), so the run read as working
    # with nothing to wake it, a message to it was queued for a turn that never came, and no rung
    # above "hand it back" ever fired. Rung four only works if the worker acts on it; when it does
    # not, nothing may wait on it, on the person or on the chat. So:
    #
    # - a collision handed back to a run that then shows nothing for ``HANDBACK_QUIET`` is taken up
    #   the ladder by the program itself: Rouh's merge pass (``_climb``, land.sh --merge), and if
    #   that cannot land it, a fresh run writes the change again on top of main (``_redo``);
    # - a run said to be working that has shown nothing for ``SILENT_WORKING`` (sooner with a
    #   message waiting for it) is treated as a turn whose end was never heard (``_wake_silent``):
    #   its work is landed and whatever is waiting for it is typed at its prompt;
    # - an ended run whose work collided is climbed the same way (``land_stranded``).

    #: How long a run handed back a collision may show nothing before the program merges it itself.
    HANDBACK_QUIET = 10 * 60.0
    #: How long a run said to be working may show nothing at all before it is looked at.
    SILENT_WORKING = 30 * 60.0
    #: The same, when a message is waiting for it.
    SILENT_WITH_MESSAGE = 5 * 60.0
    #: The same, while one of its tool calls is still open (a sub-agent or a long command).
    SILENT_IN_TOOL = 3 * 3600.0
    #: How often ``unstick`` looks.
    UNSTICK_EVERY = 60.0

    @staticmethod
    def collided(run: dict[str, Any]) -> bool:
        """Whether a run's work is off main because it collides, with nobody else's move to make."""
        return "collides" in str(run.get("land_reason") or "") and not run.get("conflict_needs_person")

    async def unstick(self) -> None:
        """Every run that reads as working, or sits idle with a clash, and has shown nothing for too
        long: taken up the ladder, or woken. The scheduler calls this; it looks once a minute."""
        now = time.time()
        if now - self._unstuck_at < self.UNSTICK_EVERY:
            return
        self._unstuck_at = now
        from .listfile import epoch

        for run in list(self.views.runs.values()):
            run_id = run["id"]
            if (run["kind"] != "agent" or run["state"] not in ("working", "idle") or run.get("interactive")
                    or run.get("waiting_on") or run.get("question") or run.get("api_error")
                    or run_id in self.stopping or run_id in self.takeovers or run_id in self._typing
                    or run_id in self.unsticking or self.launching(run_id) or run_id in self.switching
                    or run.get("redone_as")):
                continue
            try:
                silent = now - float(epoch(run["last_at"]))
            except Exception:  # noqa: BLE001 - a run with no time on it is not judged
                continue
            clash = bool(run.get("handed_back_at")) or (run["state"] == "idle" and self.collided(run))
            if clash and not run.get("climbed"):
                if silent >= self.HANDBACK_QUIET:
                    log.info("run %s has shown nothing for %s since its clash; merging it itself",
                             run_id, hours(silent))
                    self._spawn(self._climb(run_id, (
                        f"its work collided with main and it showed nothing for {int(silent // 60)} "
                        "minutes after being handed the clash")))
                continue
            if run["state"] != "working":
                continue
            limit = (self.SILENT_IN_TOOL if int(run.get("open_tools") or 0) > 0
                     else self.SILENT_WITH_MESSAGE if self.pending.get(run_id) else self.SILENT_WORKING)
            if silent >= limit:
                log.info("run %s reads as working and has shown nothing for %s; waking it",
                         run_id, hours(silent))
                self._spawn(self._wake_silent(run_id, silent))

    async def _hand_to_prompt(self, run_id: str, text: str, *, why: str, written: bool = False) -> None:
        """Type what the program has for a run at its prompt. If it is not taken, a clash goes up the
        ladder at once rather than waiting on a run that cannot hear it."""
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        terminal = self.p.terminals.get(run_id)
        failed = ("it has no terminal" if terminal is None else
                  await self._type_message(run_id, terminal, text, by="program", via=why, sent=not written))
        if not failed:
            return
        run = self.views.runs.get(run_id) or run
        self.list.append("run.silent", run=run_id, body={"why": f"what it was handed was not taken: {failed}"[:400]})
        if run.get("handed_back_at") or self.collided(run):
            await self._climb(run_id, f"it could not be handed its clash: {failed}")

    async def _wake_silent(self, run_id: str, silent: float) -> None:
        """A run said to be working that has shown nothing for long: its turn's end was never heard.

        Ended here the way a lost Stop hook is (``idle_prompt`` above): its work is landed, and what
        the landing gives back and what was queued for it are typed at its prompt."""
        run = self.views.runs.get(run_id)
        if run is None or run["state"] != "working" or run_id in self.unsticking:
            return
        self.unsticking.add(run_id)
        try:
            self.list.append("run.silent", run=run_id, body={
                "why": f"it read as working and showed nothing for {int(silent // 60)} minutes",
                "waiting": len(self.pending.get(run_id) or [])})
            run = self.views.runs.get(run_id) or run
            cut = await self._cut_off(run)
            if cut is not None:
                await self.api_error(run, {"error": cut["error"], "last_assistant_message": cut["message"]})
                return
            follow = await self._turn_ended(run, {"last_assistant_message": "", "stop_hook_active": False})
            text = str((follow or {}).get("reason") or "")
            if text:
                # ``_turn_ended`` wrote down what it folded in as sent already.
                await self._hand_to_prompt(run_id, text, why="after a silence", written=True)
        finally:
            self.unsticking.discard(run_id)

    async def _climb(self, run_id: str, why: str) -> None:
        """Rung six without anybody: Rouh's merge pass lands the clash, and if it cannot, rung five.

        Once for each run. The run is never handed the clash again; whatever it does later is
        landed the ordinary way (already on main by patch, or a new turn's own work)."""
        run = self.views.runs.get(run_id)
        if run is None or run_id in self.unsticking or run.get("climbed") or run.get("redone_as"):
            return
        self.unsticking.add(run_id)
        try:
            alive = run["state"] not in ENDED
            self.list.append("work.climbed", run=run_id, body={"why": why[:400], "rung": "merge"})
            self.fix_tries[run_id] = max(self.fix_tries.get(run_id, 0), 1)
            run = self.views.runs.get(run_id) or run
            cwd = run.get("cwd") or ""
            if not (cwd and os.path.isdir(cwd) and run.get("repo") and self.s.space(run["space"]).repo):
                await self._redo(run_id, "its checkout is gone, so its clash cannot be merged")
                return
            await self._land(run, driving=False, merge=True, tell=False, climbing=True)
            got = self.last_land.get(run_id) or {}
            if got.get("landed") or str(got.get("reason") or "") == "nothing new to land":
                if alive and self.pending.get(run_id):
                    await self._hand_to_prompt(run_id, "\n\n".join(self.pending.pop(run_id)),
                                               why="after its clash was merged")
                return
            if got.get("needs_person"):
                # The one clash Rouh never settles: it would drop the person's own words. Their
                # conflict card carries it; nothing here adds a second question.
                return
            if self.technical(got) or self.check_refused(got):
                # Not the clash any more: a technical failure is landed again by itself
                # (``land_stranded``), and a check the merged work fails is the run's to fix.
                if self.check_refused(got) and alive:
                    await self._hand_to_prompt(run_id, agents.fix_the_checks(
                        str(got.get("reason") or ""), target=run.get("target")), why="after its clash was merged")
                return
            await self._redo(run_id, "Rouh's merge pass could not land it: "
                             + str(got.get("merge_failed") or got.get("reason") or "it did not say why"))
        finally:
            self.unsticking.discard(run_id)

    async def _redo(self, run_id: str, why: str) -> None:
        """Rung five: a fresh run writes the change again on top of what is on main now.

        Started by the program itself, in the same space and from the same request, with the old
        commits' words and diff (``rouh/conflicts.py``, ``redo_brief``). The old run is stopped and
        its commits are never landed after this (``_land``): the same change twice is worse than
        once. Its commits stay on their kept branch either way."""
        run = self.views.runs.get(run_id)
        if run is None or run.get("redone_as"):
            return
        from rouh import conflicts

        facts = await asyncio.to_thread(self._redo_facts, run)
        brief = conflicts.redo_brief(facts, brief=str(run.get("brief") or ""))
        opts: dict[str, Any] = {
            "brief": brief, "title": f"Again: {run.get('title') or 'a change'}"[:120], "kind": "agent",
            "space": run["space"], "model": run.get("model"), "effort": run.get("effort"),
            "engine": run.get("engine") or agents.DEFAULT_ENGINE, "task": run.get("task"),
            "interactive": False, "expects": []}
        fresh = self.request(opts, by=run.get("by") or "program", surface=str(run.get("surface") or ""))
        self.list.append("work.redone", run=run_id, body={"as": fresh, "why": why[:400]})
        log.info("run %s: %s; run %s writes the change again", run_id, why[:200], fresh)
        run = self.views.runs.get(run_id) or run
        if run["state"] not in ENDED:
            with contextlib.suppress(RunError):
                await self.stop(run_id, by="program", how="stopped", source="the program's landing ladder",
                                why=f"its change is being written again by run {fresh}")

    def _redo_facts(self, run: dict[str, Any]) -> dict[str, Any]:
        """What ``conflicts.redo_brief`` reads, from the run's own checkout: its kept branch, its
        commits' words, its diff and what reached main meanwhile. Whatever cannot be read is left out."""
        import subprocess

        cwd = run.get("cwd") or ""
        target = run.get("target") or "main"
        base = str(run.get("base_sha") or "")

        def git(*args: str) -> str:
            if not cwd or not os.path.isdir(cwd):
                return ""
            try:
                got = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=cwd,
                                     capture_output=True, text=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                return ""
            return got.stdout if got.returncode == 0 else ""

        kept = [ref for ref in git("for-each-ref", "--format=%(refname:short)",
                                   f"refs/heads/land/pre/{run['id']}/").split() if ref]
        kept.sort(key=lambda r: int(r.rsplit("/", 1)[-1]) if r.rsplit("/", 1)[-1].isdigit() else 0)
        head = kept[-1] if kept else (git("rev-parse", "HEAD").strip() or "")
        git("fetch", "-q", "origin", target)
        theirs = f"origin/{target}"
        return {"target": target, "base": base, "pre_branch": kept[-1] if kept else head,
                "mine": {"messages": [m for m in git("log", "--format=%s", f"{base}..{head}").splitlines() if m]
                         if base and head else [],
                         "diff": git("diff", f"{base}..{head}") if base and head else ""},
                "theirs": {"messages": [m for m in git("log", "--format=%s", f"{base}..{theirs}").splitlines()
                                        if m][:30] if base else []}}

    async def what_is_left(self, run: dict[str, Any]) -> dict[str, Any]:
        """What this run's checkout still holds that has not reached its branch.

        ``{"dirty": bool, "unsaved": int}``, or ``{}`` when there is nothing to
        ask: a run with no repository, a checkout already taken away, or a git
        that would not answer. An empty answer never turns a run into an
        unfinished one, because not knowing is not the same as knowing it lost
        something, and a wrong "unfinished" would be its own kind of lie.
        """
        cwd = run.get("cwd")
        if not run.get("repo") or not cwd or not os.path.isdir(cwd):
            return {}
        try:
            got = await self.docs.status(cwd, space=run["space"], target=run.get("target"),
                                         branch=run.get("branch"), flow=run.get("flow"),
                                         landed_head=run.get("landed_head"))
        except Exception:
            log.exception("could not read what run %s left in %s", run["id"], cwd)
            return {}
        if got.get("ok") and got.get("exists") is False:
            # Its folder is there and holds no checkout of the repository, nor does any beside it:
            # known to hold nothing, which is not the same as not knowing. Until 22 December 2026
            # this read as "could not be read", and such a run was never closed.
            return {"dirty": False, "unsaved": 0}
        if not got.get("ok"):
            return {}
        out = {"dirty": bool(got.get("dirty")), "unsaved": int(got.get("unsaved") or 0)}
        if out["dirty"] and got.get("left_files"):
            # Which files, and where they are kept, for the words said about them (`work_left`).
            out.update(left_files=list(got["left_files"])[:20],
                       left_count=int(got.get("left_count") or len(got["left_files"])),
                       kept_at=cwd)
        return out

    async def holds_work(self, run: dict[str, Any]) -> str:
        """Why this run must not be closed yet, in words, or "".

        The scheduler asks before it closes a run to make room or because it has
        sat unwatched: a run whose work is all on main can go, and a run still
        holding work cannot, because closing it is what threw away 8109f4b5's.

        A checkout that is there and will not answer counts as holding work.
        ``what_is_left`` says ``{}`` both for "there is nothing to ask about"
        and for "the asking failed", and until 19 September 2026 this read the
        second as the first: an empty answer became an empty `work_left`, which
        the scheduler read as nothing to lose. Nothing was logged, because
        nothing had gone wrong as far as any one line of it could tell.

        Run f9c548c7 went that way on 19 September 2026, holding the only copy
        of a fix to Rouh. Which failure it was is not recoverable now, and
        that is half the point: the closing was logged, the reason it was
        thought safe was not. The likeliest is the timing, because its landing
        had begun seven seconds earlier and a `git status` in a checkout
        another git is working in comes back non-zero - which would mean the
        check failed exactly because the run was busy saving its work, and
        failing meant "safe to throw away".

        So the question is asked the other way round here: a checkout that is
        still on disk has to say it is empty before it is believed.
        """
        cwd = run.get("cwd")
        if not run.get("repo") or not cwd or not os.path.isdir(cwd):
            return ""                   # a scratch run, or a checkout already gone
        left = await self.what_is_left(run)
        if not left:
            return "what it still holds could not be read"
        return work_left({**left, "target": run.get("target")})

    #: How long the server's copy may fail to follow main before the person is told.
    FOLLOW_TELL_AFTER = 300.0

    async def _follow(self) -> bool:
        """Bring the server's own copy of the workspace up to main at once.

        Stage 4: that copy is the one everything on the server reads, Rouh
        and pa.lcl included, so it takes a run's work in as soon as it lands
        rather than waiting for anything else to bring it. Never fatal. On 14
        September it could not follow for 15 minutes and only the log knew, so
        once it has failed for FOLLOW_TELL_AFTER seconds the person is told,
        with git's own words.

        Told once for each problem, not every few minutes while it lasts
        (Petar's N1). On 27 October 2026 the copy was stuck for eleven hours
        and he heard the same sentence every half hour, with an age counted
        from the program's last restart rather than from when it stuck. So
        when it started failing and what was said are kept on disk
        (``follow.json``), across restarts, until it follows again.

        Commits somebody made on the copy's own main no longer stop it: they
        are kept on a branch, the copy follows main, and the branch is landed
        like any run's work (``asuser._keep_aside``, ``_land_kept``).
        """
        try:
            got = await self.docs.follow()
            if got.get("ok") and got.get("skipped"):
                # Another follow held the lock, or git was busy: this says
                # nothing either way, so the clock is left alone. On 14
                # September every check landed on a run of the workspace's own
                # `bin/sync`, each one reset the clock, and a copy stuck for
                # minutes was never reported. That script is gone; the reason
                # for leaving the clock alone on a skip is not.
                return True
            if got.get("ok"):
                if got.get("kept"):
                    self._spawn(self._land_kept(got["kept"]))
                self._follow_state(None)
                return True
            why = str(got.get("reason") or "it did not say why")
        except Exception as exc:
            log.exception("could not bring the workspace copy up to main")
            why = f"{type(exc).__name__}: {exc}"
        log.warning("the workspace copy did not follow main: %s", why)
        state = self._follow_state()
        now = time.time()
        since = float(state.get("since") or now)
        told = state.get("told")
        if now - since >= self.FOLLOW_TELL_AFTER and told != why:
            told = why
            self.p.tell(None, f"The server's copy of the workspace has not taken in main since "
                              f"{time.strftime('%H:%M', time.localtime(since))}, so pa.lcl and Rouh "
                              f"show older pages. What git said: {why[:300]}", reason="copy-stuck")
        self._follow_state({"since": since, "told": told})
        return False

    def _follow_state(self, state: dict | None | bool = False) -> dict:
        """What ``_follow`` keeps across restarts: ``{"since", "told"}``, or {} while it follows.

        Called with nothing it reads; with a dict it writes; with None it clears.
        """
        path = self.s.data / "follow.json"
        if state is False:
            try:
                got = json.loads(path.read_text())
                return got if isinstance(got, dict) else {}
            except (OSError, ValueError):
                return {}
        try:
            if state is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(json.dumps(state))
        except OSError:
            log.exception("could not keep the copy's follow state in %s", path)
        return state or {}

    async def _land_kept(self, kept: dict) -> None:
        """Land the commits ``follow`` found on the copy's own main, and say so once."""
        branch, commits = kept["branch"], kept.get("commits") or []
        self.list.append("copy.kept", body=kept)
        try:
            got = await self.docs.land_kept(branch)
        except Exception as exc:
            log.exception("could not land %s", branch)
            got = {"landed": False, "reason": f"{type(exc).__name__}: {exc}"}
        self.list.append("copy.kept-landed" if got.get("landed") else "copy.kept-not-landed",
                         body={"branch": branch, **{k: got.get(k) for k in
                                                    ("sha", "reason", "deploy_reason", "conflict")}})
        what = f"{len(commits)} commit{'s' if len(commits) != 1 else ''} made straight on the " \
               f"server's copy of the workspace ({'; '.join(commits)[:200]})"
        if got.get("landed"):
            self.p.tell(None, f"{what} were saved to main as {str(got.get('sha') or '')[:8]}.",
                        reason=f"copy-kept-{branch}")
        else:
            self.p.tell(None, f"{what} could not be saved to main, and are kept on the branch "
                              f"{branch}. {str(got.get('reason') or '')[:300]}",
                        reason=f"copy-kept-{branch}")

    async def follow_check(self) -> None:
        """Called now and then by the scheduler, so the copy follows main when no run lands too."""
        await self._follow()
