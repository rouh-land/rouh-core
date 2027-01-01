"""What an entry does to a run because of its checkout, or of its work landing on main or not.

:class:`CheckoutEvents` is one part of :class:`one.view_events.EventHandlers`. It has a checkout made
again, removed or kept, and a landing that had nothing new, went through, did not, or was taken up
or written again by the program.
"""
from __future__ import annotations

from .view_events_words import work_left


class CheckoutEvents:
    """The entries about a run's checkout and its landing, on the same instance as the rest of ``Views``."""

    # -- the checkout and landing ----------------------------------------------

    def _saved(self, e, *, carry_on: bool = False) -> None:
        run = self._run(e)
        if run and run["state"] == "saving":
            run["state"] = "working" if carry_on else "idle"
            run["last_at"] = e["at"]

    def _on_work_nothing_new(self, e, b) -> None:
        self._saved(e)
        run = self._run(e)
        if run and run["state"] == "idle" and not b.get("sent_back") and not work_left(b):
            run["succeeded_at"] = e["at"]

    def _on_run_checkout(self, e, b) -> None:
        """A run carried on after its checkout was removed, in a fresh one."""
        run = self._run(e)
        if run:
            run.update(cwd=b.get("cwd"), branch=b.get("branch"), repo=b.get("repo"),
                       target=b.get("target") or run.get("target"),
                       flow=b.get("flow") or run.get("flow"), own=b.get("own") or run.get("own"),
                       # What the fresh one was made from: from the first one's base, everything
                       # that landed since would read as this run's own (`asuser._own_commits_on_target`).
                       base_sha=b.get("base_sha") or run.get("base_sha"),
                       checkout=None, checkout_why=None)

    def _on_checkout_removed(self, e, b) -> None:
        run = self._run(e)
        if run:
            run.update(checkout="removed", checkout_why=None)

    def _on_checkout_kept(self, e, b) -> None:
        run = self._run(e)
        if run:
            run.update(checkout="kept", checkout_why=b.get("why"))

    def _on_work_landed(self, e, b) -> None:
        run = self._run(e)
        if run:
            run.update(landed=b.get("sha"), land_reason=None, handed_back_at=None, climbed=False,
                       # The run's own commit the landing took (`asuser._with_head`):
                       # what is left is what it committed after this.
                       landed_head=b.get("landed_head") or run.get("landed_head"),
                       files=list(b.get("files") or [])[:200],
                       # Its work is on main, so whatever it was stuck on is over.
                       conflict=None, conflict_question=None,
                       conflict_needs_person=False)
            if "deploy_reason" in b:
                # What land.sh's own last step said, so the run's head can say live or not live
                # (`rouh/run_head.py`, run_live): on main and not served is not done.
                run.update(deployed=bool(b.get("deployed")), deploy=b.get("deploy") or "",
                           deploy_reason=b.get("deploy_reason"))
            if b.get("branch"):
                # Pushed on its own branch, for a pull request (D42).
                run.update(pushed=b["branch"], compare=b.get("compare"))
        self._saved(e)
        # On main is a success only once it is live too, where landing
        # deploys: on main and not served is not done (AGENTS.md). "none" is
        # land.sh saying there is nothing here to deploy - another repository,
        # a branch this machine does not serve - which is not a deploy that
        # failed, and is the whole of what landing can do for that work.
        failed_to_go_live = ("deploy_reason" in b and not b.get("deployed")
                             and b.get("deploy") != "none")
        if run and run["state"] == "idle" and not failed_to_go_live:
            run["succeeded_at"] = e["at"]

    def _on_work_not_landed(self, e, b) -> None:
        run = self._run(e)
        if run:
            run["land_reason"] = b.get("reason")
            if b.get("files"):
                run["files"] = list(b["files"])[:200]
            # The conflict land.sh wrote down, when it wrote one. A run handed
            # its own conflict back carries it too, because the record is what
            # the work is recoverable from either way; only ``needs_person``
            # says whose move it is.
            run["conflict"] = b.get("conflict")
            run["conflict_question"] = b.get("question")
            run["conflict_needs_person"] = bool(b.get("needs_person"))
            # A collision handed back to the run that wrote it: when, so that a run that then shows
            # nothing is taken up the ladder by the program itself (`Runs.unstick`).
            run["handed_back_at"] = (e["at"] if b.get("sent_back") and "collides" in str(b.get("reason") or "")
                                     else None)
        # Sent back to fix a clash, it carries on working in the same turn.
        self._saved(e, carry_on=bool(b.get("sent_back")))

    def _on_work_climbed(self, e, b) -> None:
        """The program took a clash up the ladder itself (`Runs._climb`): once, and never handed back."""
        run = self._run(e)
        if run:
            run["climbed"] = True
            run["handed_back_at"] = None
            if run["state"] == "working" and not run.get("question"):
                run["state"] = "idle"
                run["doing"] = ""
            run["last_at"] = e["at"]

    def _on_work_redone(self, e, b) -> None:
        """A fresh run writes this one's change again (`Runs._redo`); this one's commits never land."""
        run = self._run(e)
        if run:
            run["redone_as"] = b.get("as")
            run["handed_back_at"] = None
            run["last_at"] = e["at"]
