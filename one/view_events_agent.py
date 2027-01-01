"""What an entry does to a run because of what its agent said or did.

:class:`AgentEvents` is one part of :class:`one.view_events.EventHandlers`. It has the agent's
session, its prompts and its tool calls, the end of a turn and a turn that is only paused, an API
error or an error of Codex that cut one off, and the messages sent to the run.
"""
from __future__ import annotations

from typing import Any

from . import agents
from .listfile import epoch
from .view_events_words import ENDED


class AgentEvents:
    """The entries about what a run's agent said and did, on the same instance as the rest of ``Views``."""

    # -- the agent -------------------------------------------------------------

    def _on_agent_session(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["session_id"] = b.get("session_id") or run.get("session_id")
            run["transcript"] = b.get("transcript") or run.get("transcript")
            if run["state"] == "starting":
                # Up and running. The person's own session now waits for them.
                run["state"] = "idle" if run.get("interactive") else "working"

    def _on_agent_prompted(self, e, b) -> None:
        run = self._run(e)
        if run and run["state"] not in ENDED:
            run["last_prompt"] = str(b.get("text") or "")[:500]
            if run.get("interactive") and not run.get("titled"):
                # The person's own session is named by the first thing asked of it.
                first = next((line.strip() for line in str(b.get("text") or "").splitlines()
                              if line.strip()), "")
                if first:
                    run["title"], run["titled"] = first[:120], True
            if run["state"] != "asking":
                run["state"] = "working"
            run["waiting_on_terminal"] = None
            # Woken: what it waited on reported, or somebody said something.
            run["waiting_on"], run["paused_at"], run["stalled"] = [], None, ""
            run["quiet"] = run["resting"] = False
            if not str(b.get("text") or "").startswith((agents.STILL_WAITING, agents.LEFT_RUNNING)):
                run["wakes"], run["left_asked"] = 0, False
            run["last_at"] = e["at"]

    def _moved_on(self, run: dict[str, Any]) -> None:
        """The run did something, so a question on its own screen was answered.

        A question the program asked stays until it is answered through the
        program; one Claude Code showed on its own screen is over as soon as
        the run carries on, however it was answered there.
        """
        if run.get("waiting_on_terminal"):
            run["waiting_on_terminal"] = None
            if run["state"] == "asking" and not run.get("question"):
                run["state"] = "working"

    def _on_tool_opened(self, e, b) -> None:
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        self._moved_on(run)
        run["tools"] = int(run.get("tools") or 0) + 1
        if b.get("what"):
            run["doing"] = str(b["what"])
        if b.get("step"):
            run["step"] = b["step"]
        if run["state"] in ("starting", "idle"):
            run["state"] = "working"
        # Calls still open: a run inside one (a sub-agent, a long command) is given longer before
        # its silence is looked at (`Runs.unstick`).
        run["open_tools"] = int(run.get("open_tools") or 0) + 1
        run["last_at"] = e["at"]

    def _on_tool_closed(self, e, b) -> None:
        run = self._run(e)
        if run and run["state"] not in ENDED:
            run["open_tools"] = max(0, int(run.get("open_tools") or 0) - 1)
            self._moved_on(run)
            # A call finishing is the run moving, so a long command's end
            # counts as much as its start (``Scheduler.close_overdue``).
            run["last_at"] = e["at"]

    def _on_hook_missed(self, e, b) -> None:
        """A tool call the program was not asked about in time. Counted, so it shows."""
        run = self._run(e)
        if run:
            run["missed"] = int(run.get("missed") or 0) + 1
            if not b.get("caught"):
                run["unchecked"] = int(run.get("unchecked") or 0) + 1

    def _on_agent_api_error(self, e, b) -> None:
        """A turn ended on an API error, not on the run finishing (``Runs.api_error``).

        The run is at its prompt with its work cut off part way: never a
        success, and never a turn to save or report as done. The program tells
        it to carry on at ``retry_at``, or, ``gave_up``, stops it as failed.
        """
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        self._moved_on(run)
        retry_in = b.get("retry_in")
        run["api_error"] = {
            "error": str(b.get("error") or "unknown"), "words": str(b.get("words") or ""),
            "tries": int(b.get("tries") or 1), "at": e["at"],
            "retry_at": (epoch(e["at"]) + float(retry_in)) if retry_in is not None else None,
            "gave_up": bool(b.get("gave_up")), "retried_at": None}
        run["waiting_on"], run["paused_at"] = [], None
        run["last_message"] = "Stopped by an API error: " + str(b.get("words") or "")
        if not run.get("question") and run["state"] in ("working", "starting", "saving"):
            run["state"] = "idle"
        run["doing"] = ("Cut off by an API error; carrying on shortly"
                        if retry_in is not None else "Cut off by an API error")
        run["succeeded_at"] = None
        run["last_at"] = e["at"]

    def _on_agent_api_retry(self, e, b) -> None:
        """The program told a run an API error cut off to carry on."""
        run = self._run(e)
        if run and run.get("api_error"):
            run["api_error"] = {**run["api_error"], "retry_at": None, "retried_at": e["at"]}
            run["doing"] = "Carrying on after an API error"
            run["last_at"] = e["at"]

    def _on_agent_stopped(self, e, b) -> None:
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        self._moved_on(run)
        # A turn that really ended: whatever API error cut off a turn before
        # it, the run got past it.
        run["api_error"] = None
        # A turn ended well, so a conversation carried over to the key was taken.
        run["billing_resuming"] = False
        run["turns"] = int(run.get("turns") or 0) + 1
        if not b.get("paused"):
            run["open_tools"] = 0
        if b.get("message"):
            run["last_message"] = str(b["message"])
        if b.get("paused"):
            # The turn ended and the work did not: what it started will wake
            # it again. It is working, it says what on, and nothing is saved
            # or reported until a turn ends with nothing left in flight.
            run["waiting_on"] = [str(n) for n in (b.get("background") or [])][:10]
            # Only shell commands of its own (``agents.only_commands``): once its work is saved,
            # such a pause ends soon (``Scheduler.end_stale_pauses``), not after an hour.
            run["commands_only"] = bool(b.get("commands_only"))
            # Whether its closing words were its finished report (``agents.is_report``).
            run["paused_report"] = bool(b.get("report"))
            run["quiet"] = run["resting"] = False
            run["paused_at"] = e["at"]
            if run["state"] not in ("asking",):
                run["state"] = "working"
            run["doing"] = "Waiting for " + agents.waited_for(run["waiting_on"])[:200]
            run["last_at"] = e["at"]
            return
        run["waiting_on"], run["paused_at"] = [], None
        # A turn that really ended: what its commands left running has reported by now.
        run["commands_left_at"] = None
        if not run.get("question"):
            run["state"] = "saving" if b.get("saving") else "idle"
            if run["state"] == "idle" and not b.get("sent_back") and not b.get("background"):
                # A run with nothing to save: the turn ending is its result.
                run["succeeded_at"] = e["at"]
        run["doing"] = ""
        run["last_at"] = e["at"]

    def _on_agent_pause_ended(self, e, b) -> None:
        """A pause nothing woke for too long is called the end of its turn after all."""
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        run["waiting_on"], run["paused_at"] = [], None
        run["quiet"] = run["resting"] = False
        # Ended on its finished report, with only a command left running: a finish, not a stall.
        run["stalled"] = "" if b.get("finished") else str(b.get("why") or "nothing woke it")
        # The turn is over, but its own commands still run (a trial driving a browser for an hour): when
        # that was said, so the run is not put away under them (`Scheduler.succeeded`).
        run["commands_left_at"] = e["at"] if b.get("commands_left") else None
        run["commands_left_for"] = list(b.get("background") or [])
        if not run.get("question"):
            run["state"] = "saving" if b.get("saving") else "idle"
            if run["state"] == "idle" and b.get("finished"):
                run["succeeded_at"] = e["at"]
        run["doing"] = ""
        run["last_at"] = e["at"]

    def _on_agent_waiting(self, e, b) -> None:
        """A paused run is quiet at its prompt, waiting for something outside (`Runs.say_waiting`).

        Its time is left alone: how long nothing has happened is what wakes it."""
        run = self._run(e)
        if run and run["state"] not in ENDED and run.get("waiting_on"):
            run["quiet"], run["resting"] = True, bool(b.get("saved"))
            run["waiting_said"] = bool(run.get("waiting_said") or b.get("say"))

    def _on_agent_woken(self, e, b) -> None:
        """The program is waking a run nothing else has woken (`Runs.wake_waiting`)."""
        run = self._run(e)
        if run and run["state"] not in ENDED:
            run["wakes"] = int(run.get("wakes") or 0) + 1
            run["left_asked"] = bool(run.get("left_asked") or b.get("left"))
            run["last_at"] = e["at"]

    def _on_agent_notified(self, e, b) -> None:
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        # Claude Code itself is showing a question on its screen that only a
        # terminal can answer. The program's own questions come through the
        # PreToolUse hook and never get here.
        if b.get("type") in ("permission_prompt", "elicitation_dialog", "agent_needs_input"):
            run["waiting_on_terminal"] = str(b.get("message") or "It is waiting for you")
            run["state"] = "asking"

    def _on_codex_model(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["actual_model"] = b.get("model") or ""

    def _on_codex_turn_failed(self, e, b) -> None:
        """Codex ended a turn with an error, and sent no hook to say so.

        The run is at its prompt again, whatever its last hook made it look
        like, and what stopped it is its last word until it says another.
        """
        run = self._run(e)
        if not run or run["state"] in ENDED:
            return
        turns = list(run.get("failed_turns") or [])
        if b.get("turn") and b["turn"] not in turns:
            turns = (turns + [b["turn"]])[-50:]
        run["failed_turns"] = turns
        run["billing_resuming"] = False
        run["last_message"] = "Codex stopped: " + str(b.get("message") or b.get("info") or "")
        run["doing"] = ""
        if run["state"] in ("working", "starting", "saving") and not run.get("question"):
            run["state"] = "idle"
        run["succeeded_at"] = None
        run["last_at"] = e["at"]

    def _on_message_sent(self, e, b) -> None:
        run = self._run(e)
        if run and run["state"] in ("idle", "starting", "saving"):
            run["state"] = "working"
            run["waiting_on_terminal"] = None

    def _on_message_failed(self, e, b) -> None:
        """A message never reached the run. One found left in its box after a
        restart had been written down as sent, and the run has been shown as
        working on it ever since: it is at its prompt (fr_8ced13df88e4)."""
        run = self._run(e)
        if run and b.get("left") and run["state"] == "working" and not run.get("question"):
            run["state"] = "idle"
            run["doing"] = ""
            run["last_at"] = e["at"]

    def _on_run_silent(self, e, b) -> None:
        """A run read as working that showed nothing for long, or did not take what it was handed:
        it is at its prompt, whatever it was shown as (`Runs.unstick`)."""
        run = self._run(e)
        if run and run["state"] == "working" and not run.get("question"):
            run["state"] = "idle"
            run["doing"] = ""
            run["open_tools"] = 0
            run["last_at"] = e["at"]
