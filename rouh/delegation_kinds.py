"""What a grant may be over, what is never a delegate's, and the small things every part asks for.

The kinds of work and the levels, `NEVER` with the acts that fall in it, what may be changed
on a quest and a step, the sentence said back when nothing is done (`Refused`), whose data is
asked about (`_Who`), and whether words are somebody's own (`words_are_theirs`)."""
from __future__ import annotations

import time

KINDS = ("goal", "quest", "task", "step")
KIND_WORDS = {"goal": "goal", "quest": "quest", "task": "task", "step": "step"}
POWERS = ("decide", "edit", "read")
ACTIVE, REVOKED = "active", "revoked"

#: The decisions a delegate may answer, by source: a goal step's, a task's, and a quest's
#: approvals. Every other source is the owner's alone (`covers_decision`).
DECISION_SOURCES = ("goal", "task", "approval")

#: What stays the owner's, even inside a grant, in the words the delegate is told.
NEVER: dict[str, str] = {
    "money": "anything that spends money: a quest's budget or spend cap, its ledger, the card "
             "vault, Stripe, paying a fee",
    "delete": "resetting or deleting a quest, deleting a task or a goal",
    "publish": "publishing anything, sharing a page with anybody further, or a public link",
    "send": "sending mail or messages to anybody else on ‹owner›'s behalf, or anything in "
            "‹owner›'s name",
    "commit": "committing ‹owner› or ‹company› to anybody: signing, filing, registering, "
              "applying, engaging a provider, agreeing terms",
    "rouh": "changing Rouh's code, rules or permissions, or anybody's grants",
    "outside": "anything outside what was granted: ‹owner›'s other tasks, ‹his› mail, calendar "
               "and private data",
}
#: Act names the tool refuses outright, and which part of `NEVER` each is.
NEVER_ACTS = {"budget": "money", "spend_cap": "money", "ledger": "money", "pay": "money",
              "buy": "money", "reset": "delete", "delete": "delete", "remove_goal": "delete",
              "publish": "publish", "share": "publish", "public": "publish", "send": "send",
              "email": "send", "mail": "send", "sign": "commit", "file": "commit",
              "register": "commit", "apply": "commit", "grant": "rouh", "permissions": "rouh",
              "rules": "rouh", "code": "rouh"}

#: The parts of a quest's brief a delegate may write.
QUEST_PARTS = ("goal", "rules", "plan", "notebook")
#: What a delegate may change on a step, as `goals.change_step` takes it.
STEP_FIELDS = ("title", "who", "how", "challenge", "solution", "outcome", "kind", "ask",
               "options", "where")

#: The most of their words kept on one action.
WORDS_MOST = 4000


class Refused(ValueError):
    """A sentence to say back: nothing was done."""


class _Who:
    def __init__(self, user_id, org_id):
        self.user_id, self.org_id = str(user_id), str(org_id)


def _models():
    from . import models

    return models


def _store():
    from . import owning

    return owning.store()


def _tree():
    from . import trusted

    st = _store()
    return trusted.Tree(st) if st is not None else None


def _now() -> float:
    return time.time()


def _norm(text) -> str:
    """Words as compared: lower case, quotes and dashes made plain, spaces folded."""
    text = str(text or "").lower()
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'),
                 ("–", "-"), ("—", "-"), (" ", " ")):
        text = text.replace(a, b)
    return " ".join(text.split())


def words_are_theirs(words: str, written: str) -> bool:
    """Whether `words` were written by them: found, whole, in what they wrote themselves.

    Spaces, case, curly quotes and a full stop at either end do not matter; anything else
    does. Too few words to mean anything (under two characters) is never theirs."""
    want = _norm(words).strip(" .,;:!?\"'")
    return len(want) >= 2 and want in _norm(written)
