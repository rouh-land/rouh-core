"""Who pays for a run of Codex, and what happens when the one who pays will not (billing.py).

:class:`RunBilling` is one part of :class:`one.runs.Runs`. It reads each open run of Codex's session
file for turns that failed, pauses a run whose ChatGPT plan ran out with the choice of carrying it
on on the OpenAI key, and acts on the person's answer. Nothing is billed until somebody says yes.

``Runs`` creates and owns every piece of state used here (``watchers``), hands the two questions'
answers to ``_answered_api`` and ``_answered_fresh``, and supplies the other parts' operations
(``stop``, ``_end``, ``_start_again``).
"""
from __future__ import annotations

import contextlib
from typing import Any

from . import agents, billing, codex_signin
from .run_words import RunError
from .views import ENDED


class RunBilling:
    """The paying for a run of Codex, on the same instance as the rest of ``Runs``."""

    # -- who pays for a run of Codex (billing.py) ------------------------------------------

    def _watch_codex(self, run_id: str) -> None:
        """Read this run of Codex's session file for turns that failed, from now on.

        Once per file: a run carried on in the same conversation has the same
        file, and its watcher simply goes on reading it.
        """
        run = self.views.runs.get(run_id)
        path = str((run or {}).get("transcript") or "")
        if run is None or not path or run["state"] in ENDED:
            return
        watcher = self.watchers.get(run_id)
        if watcher is not None and watcher.path == path and not watcher.task.done():
            return
        if watcher is not None:
            self._spawn(watcher.stop())
        self.watchers[run_id] = billing.Watcher(
            self.docs, run_id, path, self.s.space(run.get("space")).user, self._codex_turn_failed,
            on_model=self._codex_model)

    async def _codex_model(self, run_id: str, model: str) -> None:
        run = self.views.runs.get(run_id)
        if run is not None and run.get("actual_model") != model:
            self.list.append("codex.model", run=run_id, body={"model": model})

    def _unwatch_codex(self, run_id: str) -> None:
        watcher = self.watchers.pop(run_id, None)
        if watcher is not None:
            self._spawn(watcher.stop())

    async def _codex_turn_failed(self, run_id: str, failed: dict[str, Any]) -> None:
        """Codex ended a turn with an error. Say so, and ask when only a person can decide.

        A subscription that ran out, or whose login stopped working, pauses the
        run with the choice of carrying it on on the API key; nothing is
        switched and nothing is billed until somebody answers yes. A turn that
        fails on the first go of a conversation carried over to the key is
        that conversation not being taken, and the person is asked about a
        fresh one. Anything else is only written down, so the run is seen to
        have stopped rather than looking busy for ever.
        """
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        turn = failed.get("turn") or ""
        if turn and turn in (run.get("failed_turns") or []):
            return  # already seen, before a restart or a resume
        pays = billing.billing_of(run.get("engine"), run.get("billing"))
        resuming = bool(run.get("billing_resuming"))
        self.list.append("codex.turn-failed", run=run_id, body={
            "turn": turn, "info": failed.get("info") or "",
            "message": str(failed.get("message") or ""), "billing": pays})
        if pays == billing.SUBSCRIPTION and failed.get("info") == "unauthorized":
            # A lost sign-in is the same for every run, so it is one line, said once
            # (codex_signin.tell_lost), never a question for each run: the run stops, its checkout
            # kept, and it can be started again once Codex is signed in.
            self.list.append("codex.needs-signin", run=run_id, body={
                "said": codex_signin.needs_line(self.s.public_url)})
            self.p.codex_signin.tell_lost()
            with contextlib.suppress(RunError):
                await self.stop(run_id, by="codex-signin")
        elif pays == billing.SUBSCRIPTION and failed.get("info") in billing.STOPS:
            self._offer_api(run_id, failed)
        elif pays == billing.API and resuming:
            self._offer_fresh(run_id, failed.get("message") or failed.get("info") or "an error")
        else:
            self.p.tell(run_id, f"{run['title']}: Codex stopped: {failed.get('message')}",
                        reason="codex-stopped")
            if billing.model_refused(failed):
                await self.stop(run_id, by="codex-error", how="codex-error")

    def _offer_api(self, run_id: str, failed: dict[str, Any]) -> None:
        run = self._run(run_id)
        why = billing.STOPS.get(str(failed.get("info") or ""), "stopped it")
        if billing.saver(self.s.land_dir):
            # Saver never offers per-token billing: the run waits for its subscription.
            self.p.tell(run_id, billing.SAVER_WAITS.format(title=run["title"], why=why),
                        reason="codex-subscription")
            return
        if not self.p.api_key.available():
            self.p.tell(run_id, f"{run['title']} is paused: the ChatGPT plan it runs on "
                                f"{why}, and there is no OpenAI key here to carry it on with.",
                        reason="codex-subscription")
            return
        self.p.questions.pose(
            run_id, kind=billing.ASK_API, choices=billing.CHOICES[billing.ASK_API],
            text=(f"Codex paused this run: the ChatGPT plan it runs on {why}. "
                  "Continue it on your OpenAI key? The key is paid per use, and nothing goes on "
                  "it unless you say yes. It carries on in the same conversation and the same "
                  "checkout."),
            detail=agents.plain(failed.get("message"), 600) or None,
            why=f"subscription: {failed.get('info')}")

    def _offer_fresh(self, run_id: str, failure: str) -> None:
        run = self._run(run_id)
        self.p.questions.pose(
            run_id, kind=billing.ASK_FRESH, choices=billing.CHOICES[billing.ASK_FRESH],
            text=("Codex could not carry this run's conversation over to the OpenAI API key. "
                  "Start a fresh Codex session on the key, in the same checkout? Every file is "
                  "kept, and it is told where the old conversation is so it can read it. The key "
                  "is paid per use."),
            detail=agents.plain(failure, 600) or None,
            why="the conversation was not carried over")
        self.p.tell(run_id, f"{run['title']}: its conversation did not carry over to the API "
                            "key. It is waiting for you to say whether to start it fresh.",
                    reason="codex-resume-failed")

    async def _answered_api(self, question: dict[str, Any], answer: str, by: str) -> None:
        """The person's answer to carrying a run on on the key. Only a yes does anything."""
        run_id = str(question.get("run") or "")
        run = self.views.runs.get(run_id)
        if answer != "yes" or run is None or run["state"] in ENDED:
            return
        why = billing.STOPS.get(str(question.get("why") or "").rpartition(" ")[2], "stopped it")
        session = str(run.get("session_id") or "")
        if not self.p.api_key.available() or not session:
            what = ("no OpenAI API key has reached the program" if session
                    else "the program never learned which conversation it was")
            self.list.append("codex.not-switched", run=run_id, body={"why": what})
            self.p.tell(run_id, f"{run['title']} was not moved onto the API key: {what}. "
                                "It is still paused, and nothing was billed.",
                        reason="codex-subscription")
            return
        self.list.append("run.billing", run=run_id, by=by, body={
            "billing": billing.API, "was": billing.SUBSCRIPTION, "resume": session,
            "stop": why, "why": f"the ChatGPT subscription {why}, and the person said to "
                                "carry on on the OpenAI API key"})
        self._start_again(run_id, by=by, codex_session=session,
                          prompt=billing.CONTINUED.format(why=why),
                          why="carried on in the same conversation on the OpenAI API key")

    async def _answered_fresh(self, question: dict[str, Any], answer: str, by: str) -> None:
        """A fresh session on the key, or the run left as it is."""
        run_id = str(question.get("run") or "")
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return
        if answer != "yes":
            if self.p.terminals.get(run_id) is None:
                # Its Codex had already gone: nothing is left to pause, so it
                # ends here, and its checkout is kept or saved the way any
                # run's is.
                await self._end(run, how="stopped", code=None, sig=None, forced=None)
            return
        failure = str(question.get("detail") or "the API refused it")
        brief = str(run.get("brief") or run.get("last_prompt") or "(the task is in the old "
                                                                  "conversation)")
        self.list.append("run.billing", run=run_id, by=by, body={
            "billing": billing.API, "was": run.get("billing_was") or billing.SUBSCRIPTION,
            "fresh": True, "why": "the conversation did not carry over, and the person said "
                                  "to start a fresh one on the key"})
        why = run.get("billing_stop") or "stopped it"
        self._start_again(run_id, by=by, codex_session=None,
                          prompt=billing.FRESH.format(
                              why=why, failure=failure, brief=brief,
                              transcript=run.get("transcript") or "its session file"),
                          why="a fresh Codex session on the OpenAI API key, in the same checkout")
