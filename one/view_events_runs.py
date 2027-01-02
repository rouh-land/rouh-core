"""What an entry does to a run as a whole: asked for, queued, started, ended, put away or forgotten.

:class:`RunEvents` is one part of :class:`one.view_events.EventHandlers`. It makes the run's own
dictionary (``run.requested``), with every key the other parts change, and has the entries about its
space, its title, its boxes, who pays for it, who watches or drives it, and how it ended.
"""
from __future__ import annotations

from typing import Any

from . import agents, billing
from .view_events_words import SESSION_TITLE, STOPPED, ended_state, work_left


class RunEvents:
    """The entries about a run's start, end and place, on the same instance as the rest of ``Views``."""

    # -- runs ------------------------------------------------------------------

    #: What a run called where it worked, and the space that is now. The first
    #: three are from before D42; "jarvis" is from before 22 September 2026,
    #: when the space was renamed with everything else (RENAME.md). Runs from
    #: then are still in the list, so their space still has to have a name.
    OLD_PROFILES = {"workspace": "assistant", "server": "assistant", "scratch": "scratch",
                    "jarvis": "rouh"}

    @classmethod
    def _space_of(cls, body: dict[str, Any]) -> str:
        """Which space a run works in, under the name that space has now.

        The name is mapped either way it arrives. A run started today names its
        space; a run from before D42 named a profile instead; and a run from
        before 22 September 2026 named `jarvis`, which is `rouh` now. Mapping
        both is what keeps a run from last week saying where it really is
        rather than naming a folder nobody has any more.
        """
        if body.get("space"):
            return cls.OLD_PROFILES.get(str(body["space"]), str(body["space"]))
        return cls.OLD_PROFILES.get(str(body.get("profile") or ""), "assistant")

    def _on_run_requested(self, e, b) -> None:
        brief = str(b.get("brief") or "")
        interactive = bool(b.get("interactive"))
        given = str(b.get("title") or "").strip()
        default = SESSION_TITLE if interactive else "A run"
        title = given or (brief.strip().splitlines() or [default])[0]
        self.runs[e["run"]] = {
            "id": e["run"], "kind": b.get("kind") or "agent", "title": title[:120],
            "interactive": interactive, "titled": bool(given or brief.strip()),
            "brief": brief, "space": self._space_of(b),
            "by": e.get("by"), "surface": b.get("surface"), "model": b.get("model"),
            # How hard it was asked to think, when whoever asked said, which
            # Rouh always does (`rules.start_options`). Kept, so a run started
            # again after a restart thinks at the level it was started at.
            "effort": b.get("effort"),
            # Which agent it is. Every run before 17 September 2026 was Claude
            # Code and said nothing about it, so nothing there reads as claude.
            "engine": agents.engine_of(b.get("engine")),
            # Who pays for it (billing.py): the subscription unless the key was
            # asked for, and only a run of Codex can be. A run from before 27
            # September 2026 says nothing and was on the subscription.
            "billing": billing.billing_of(agents.engine_of(b.get("engine")), b.get("billing")),
            # When it changed and who changed it, and whether the run is on the
            # first turn of a conversation carried over to the key.
            "billing_was": None, "billing_by": None, "billing_at": None,
            # The nightly feature run's two (`rules.start_options`): it may sign up
            # and pay through Rouh's tools, and its browser listens for Rouh on a
            # port of its own. Kept, so a run started again keeps both.
            "signups": b.get("signups") is True,
            "browser_port": int(b.get("browser_port") or 0),
            # The boxes the person handed it (`rouh/boxes.py`), by number and name, whether
            # they were put in its folder and whether they have been shredded (`sealed.py`).
            "boxes": [{"number": int(x.get("number") or 0), "name": str(x.get("name") or "")}
                      for x in (b.get("boxes") or []) if isinstance(x, dict)],
            "boxes_handed": False, "boxes_shredded": False,
            "billing_resuming": False,
            # The turns Codex ended with an error, by id, so none is taken twice.
            "failed_turns": [],
            "state": "queued", "requested_at": e["at"], "started_at": None, "ended_at": None,
            "exit_code": None, "signal": None, "how": None, "ended_why": None,
            "cwd": None, "branch": None,
            "repo": None, "target": None, "flow": None, "compare": None, "pushed": None,
            "own": None,
            "session_id": None, "transcript": None, "driver": None,
            "watchers": [], "last_message": "", "last_prompt": "", "turns": 0, "tools": 0,
            "doing": "", "question": None, "waiting_on_terminal": None, "landed": None,
            "landed_head": None,
            # What its last turn ended waiting on - sub-agents, background
            # commands, monitors, a scheduled wake-up - while that pause stands
            # (`agents.paused_on`). A paused run is working, not finished.
            "waiting_on": [], "paused_at": None,
            # Why a pause was called over with nothing having woken it, until
            # the run is prompted again (`Runs.end_stale_pause`).
            "stalled": "",
            # Quiet at its prompt while it waits for something outside, at rest when all it made is on
            # main too (it then takes no place among the runs at work), whether its chat was told so
            # (once in its life), and how many times in a row the program has woken it.
            "quiet": False, "resting": False, "waiting_said": False, "wakes": 0,
            "land_reason": None, "files": [], "restarts": 0, "carried": 0, "queued_because": None,
            # The runs it is queued behind, ``[{"id", "title"}]``, while it waits for
            # runs working on the same files (``scheduler.collision``).
            "queued_behind": None,
            # What its branch was made from, which land.sh needs to tell a run
            # that committed nothing from one whose commits are already on main.
            "base_sha": None,
            # The merge conflict its work is stuck on, when there is one
            # (land.sh, rouh/conflicts.py): the record's id, the question in
            # one line, and whether it is the person's to answer. A run waiting
            # on that is red on every screen, not amber, because only a person
            # can move it.
            "conflict": None, "conflict_question": None, "conflict_needs_person": False,
            # The files the job said up front it expects to touch, so the
            # scheduler can queue a job that would collide with one already
            # running instead of starting both.
            "expects": [str(f) for f in (b.get("expects") or []) if str(f).strip()][:40],
            "task": b.get("task"), "step": None, "last_at": e["at"],
            # Set when it ends: what its checkout still held that never reached
            # main, in words, and whether anything of its work ever got there.
            "left": "", "saved": False,
            # Put out of the list's way, by a person or by the program once the
            # run succeeded (scheduler.py, ``Scheduler.archive_succeeded``).
            "archived": False,
            # Whether archiving has been decided about since the run last
            # started: set by any archive or unarchive, so the program never
            # puts away again a run a person brought back.
            "archive_settled": False,
            # When its Claude Code was last started, first launch or a carry
            # on. The six-hour limit counted from this until 30 October 2026;
            # it counts from ``last_at`` now (``Scheduler.close_overdue``).
            "launched_at": None,
            # When its last turn ended well: on main and live, or with nothing
            # to save and nothing left behind. None while anything has
            # happened since (``apply``).
            "succeeded_at": None,
            # How it was asked to end, while that still stands: from the stop
            # being asked for until it is started again. Kept on the list, so
            # a stop the program's own restart cut short is finished by the
            # program that comes back (Runs.adopt_all).
            "close_wanted": None,
            # The API error its last turn ended on, while it stands: the kind,
            # in words, how many turns in a row it has cut off, when the
            # program will tell it to carry on, and whether it has given up.
            # Cleared by a turn that ends properly (``_on_agent_stopped``).
            "api_error": None,
        }

    def _on_run_queued(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["queued_because"] = b.get("why")
            run["queued_behind"] = [{"id": str(x.get("id") or ""), "title": str(x.get("title") or "")}
                                    for x in (b.get("behind") or []) if isinstance(x, dict)] or None
            run["state"] = "queued"

    def _on_run_archived(self, e, b) -> None:
        """A person, or the program once the run succeeded, put the run out of the
        list's way, or brought it back.

        A flag and nothing else. The run is not stopped, its terminal is not
        closed and its checkout is not touched; ``last_at`` does not move,
        because nothing happened to the run itself.
        """
        run = self._run(e)
        if run:
            run["archived"] = bool(b.get("on", True))
            run["archive_settled"] = True

    def _on_run_retitled(self, e, b) -> None:
        """The person gave the run another title, and with it, when given, another brief:
        every list and every report says the new one from here on (`one retitle`)."""
        run = self._run(e)
        if run is None:
            return
        if str(b.get("title") or "").strip():
            run["title"], run["titled"] = str(b["title"]).strip()[:120], True
        if "brief" in b:
            run["brief"] = str(b.get("brief") or "")

    def _on_run_forget_requested(self, e, b) -> None:
        """The person asked for the run to be forgotten once it has ended and `after` more
        seconds have gone, so its report is still delivered first (`Scheduler.forget_due`)."""
        run = self._run(e)
        if run is not None:
            run["forget_after"] = float(b.get("after") or 0)

    def _on_run_forgotten(self, e, b) -> None:
        """The person asked for an ended run to be forgotten: it is in no view at
        all from here on, nor its questions, nor its part of the work tree. The
        list keeps only this entry about it (``ListFile.scrub``)."""
        run_id = e.get("run") or ""
        self.runs.pop(run_id, None)
        self._tree.pop(run_id, None)
        for qid in [q for q, v in self.questions.items() if v.get("run") == run_id]:
            self.questions.pop(qid, None)

    def _on_run_stop_requested(self, e, b) -> None:
        """Somebody asked the run to end, and it is to stay ended.

        Only an entry that says it is ``durable`` sets it, which is every one
        written since 3 October 2026. The ones written before were acted on by
        the program that wrote them, and a restart does not go back over them.
        It is not cleared by the run ending: an ended run whose terminal is
        somehow still there is still a run somebody asked to end.
        """
        run = self._run(e)
        if run and b.get("durable"):
            run["close_wanted"] = b.get("how") or "stopped"
        if run:
            run["stop_why"] = str(b.get("why") or "")

    def _on_run_refused(self, e, b) -> None:
        run = self._run(e)
        if run:
            run.update(state="refused", how=b.get("why") or "refused", ended_at=e["at"])

    def _on_run_boxes(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["boxes_handed"] = True

    def _on_run_boxes_shredded(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["boxes_shredded"] = True

    def _on_run_started(self, e, b) -> None:
        run = self._run(e)
        if not run:
            return
        run.update(state="starting", started_at=run["started_at"] or e["at"], launched_at=e["at"],
                   cwd=b.get("cwd"), branch=b.get("branch"), repo=b.get("repo"),
                   target=b.get("target"), flow=b.get("flow"), own=b.get("own"),
                   base_sha=b.get("base_sha") or run.get("base_sha"),
                   session_id=b.get("session_id") or run.get("session_id"),
                   queued_because=None, queued_behind=None, last_at=e["at"])

    def _on_run_credentials(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["credential_stamp"] = b.get("stamp")

    def _on_run_restarted(self, e, b) -> None:
        run = self._run(e)
        if run:
            # Started again because a person moved it onto the API key is not
            # a crash, and does not use up one of the restarts a crash gets.
            # Nor is going down with the program: a deploy restarts the worker
            # container in the containers, and every run in it with it
            # (``Runs.adopt_all``). Those are counted on their own, as
            # ``carried``, so a morning of deploys cannot use up a run's
            # restarts and leave it lost, as it left four on 3 November 2026.
            if b.get("with_program"):
                run["carried"] = int(run.get("carried") or 0) + 1
            elif not b.get("billing"):
                run["restarts"] = int(run.get("restarts") or 0) + 1
            # Going again, its checkout is live again, whatever was decided about it.
            run.update(state="starting", ended_at=None, exit_code=None, signal=None, how=None,
                       ended_why=None,
                       checkout=None, checkout_why=None, left="", last_at=e["at"],
                       # Whatever its last process was waiting on went with it.
                       waiting_on=[], paused_at=None, stalled="", quiet=False, resting=False,
                       # A new process, so a new six hours, and whatever it
                       # does now is the program's to archive again.
                       launched_at=e["at"], archive_settled=False,
                       # Somebody wants it going again, so an earlier stop no longer stands.
                       close_wanted=None, stop_why="")

    def _on_run_billing(self, e, b) -> None:
        """Who pays for the run changed, because a person said yes to it."""
        run = self._run(e)
        if run:
            run.update(billing=billing.billing_of(run.get("engine"), b.get("billing")),
                       billing_was=b.get("was"), billing_by=e.get("by"), billing_at=e["at"],
                       billing_resuming=bool(b.get("resume")), last_at=e["at"])
            if b.get("stop"):
                # What the subscription did, kept for a fresh session's brief.
                run["billing_stop"] = b["stop"]

    def _on_run_attached(self, e, b) -> None:
        run = self._run(e)
        if run and e.get("by") and e["by"] not in run["watchers"]:
            run["watchers"].append(e["by"])

    def _on_run_detached(self, e, b) -> None:
        run = self._run(e)
        if run and e.get("by") in run["watchers"]:
            run["watchers"].remove(e["by"])
        if run and run.get("driver") == e.get("by"):
            run["driver"] = None

    def _on_run_taken_over(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["driver"] = b.get("device") or e.get("by")

    def _on_run_handed_back(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["driver"] = None

    def _on_run_ended(self, e, b) -> None:
        run = self._run(e)
        if not run:
            return
        how = b.get("how") or "exited"
        code, signal = b.get("code"), b.get("signal")
        left = work_left({**b, "target": b.get("target") or run.get("target")})
        state = "failed" if how == "codex-error" else ended_state(run, how, code, signal, left)
        why = b.get("why")
        api = run.get("api_error")
        if api and state in ("done", "unfinished", "reaped"):
            # Its last turn was cut off by an API error and never carried on
            # to a proper end, so however it was closed - archived, stopped,
            # cleaned up on the clock - it did not finish: run 67bb6fe8, 28
            # November 2026, was archived "succeeded" with its page unmade.
            state = "failed"
            why = why or f"its last turn was cut off by an API error ({api.get('words') or api.get('error')})"
        if state == STOPPED:
            # Why, in the words of whoever asked, so every screen can say it beside the word.
            why = why or run.get("stop_why") or None
        run.update(state=state, how=how, exit_code=code, signal=signal,
                   ended_at=e["at"], driver=None, watchers=[], question=None,
                   waiting_on_terminal=None, doing="", last_at=e["at"],
                   waiting_on=[], paused_at=None,
                   # What it left behind, so every screen can say why it is
                   # unfinished without working it out again.
                   left=left, saved=bool(b.get("saved")),
                   # Why it ended, when something ended it that the person
                   # would not guess from the state alone (OVER_MEMORY).
                   ended_why=why)

    def _on_run_settled(self, e, b) -> None:
        """An ended run found to have nothing left after all (``Runs._settle``)."""
        run = self._run(e)
        if run:
            run.update(state="done" if run.get("state") == "unfinished" else run.get("state"),
                       left="", saved=True, checkout=None, checkout_why=None)

    def _on_program_started(self, e, b) -> None:
        # Every connection died with the program that had them, so nobody is
        # watching or driving anything until they come back.
        for run in self.runs.values():
            run["watchers"] = []
            run["driver"] = None
