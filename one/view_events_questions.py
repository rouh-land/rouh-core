"""What an entry does to the questions the program asked, and to the run each one holds up.

:class:`QuestionEvents` is one part of :class:`one.view_events.EventHandlers`.
"""
from __future__ import annotations

from .view_events_words import ENDED


class QuestionEvents:
    """The entries about the questions, on the same instance as the rest of ``Views``."""

    # -- questions -------------------------------------------------------------

    def _on_question_asked(self, e, b) -> None:
        qid = b.get("id")
        if not qid:
            return
        self.questions[qid] = {
            "id": qid, "run": e.get("run"), "text": b.get("text") or "",
            "tool": b.get("tool"), "what": b.get("what"), "detail": b.get("detail"),
            "why": b.get("why"), "asked_at": e["at"], "expires_at": b.get("expires_at"),
            "open": True, "answer": None, "answered_by": None, "phoned": False,
            # A posed question (questions.pose): what kind of choice it is,
            # what its two buttons say, and that it lasts until answered.
            "kind": b.get("kind"), "choices": b.get("choices"),
            "lasting": bool(b.get("lasting")),
        }
        run = self._run(e)
        if run and run["state"] not in ENDED:
            run["question"] = qid
            run["state"] = "asking"

    def _close_question(self, e, b, answer: str | None) -> None:
        q = self.questions.get(b.get("id") or "")
        if not q or not q["open"]:
            return
        q.update(open=False, answer=answer, answered_by=e.get("by"), closed_at=e["at"])
        run = self.runs.get(q.get("run") or "")
        if run and run.get("question") == q["id"]:
            run["question"] = None
            if run["state"] == "asking":
                # A posed choice paused a run that was at its prompt: a yes
                # starts it again, anything else leaves it where it was.
                if q.get("kind"):
                    run["state"] = "starting" if answer == "yes" else "idle"
                else:
                    run["state"] = "working"

    def _on_question_answered(self, e, b) -> None:
        self._close_question(e, b, b.get("answer"))

    def _on_question_expired(self, e, b) -> None:
        self._close_question(e, b, "expired")

    def _on_question_withdrawn(self, e, b) -> None:
        self._close_question(e, b, "withdrawn")

    def _on_phone_sent(self, e, b) -> None:
        q = self.questions.get(b.get("question") or "")
        if q:
            q["phoned"] = True
