"""The memory lab is the Creator Rouh's alone: its experiments, its test sets and its nightly self-improvement.

Petar, 17 December 2026: "I have some experiments and control database for memory and nightly improvements.
Can you please make sure that other people don't do those. Those features and activities are only for me, the
creator and possibly in the future - for contributors." That day a new Rouh had been charged before its owner
had really used it, and the memory lab's nights were among the dearest things Rouh did by itself (step 182-33).

**What is the lab's.** Everything that tests or tries to improve memory rather than being the person's memory:

- the jobs of What Rouh keeps and runs in `JOBS`: Synapse's nightly improvement try at 02:00 with its
  self-test in the core (`synapse_nightly`), the test runs and the benchmark against the frozen control copy of
  Master (`synapse_tests`), and the Opus judge that grades them (`memory_judge`);
- the example datasets made on a first visit to Synapse, and any other made-up dataset to experiment on
  (`synapse/seeds.py`, `synapse/datasets.py`): a person's Synapse Master, their real memory, is never one;
- the Improvements pages and the homepage's card of them (`web/synapse.py`);
- the tools in `TOOLS`, which make up test data, run test sets or read the attempts (`synapse/chat.py`).

**What is not.** The person's memory itself: Master, its imports from mail, calendar, files and chats, the
memory lookup before an answer, and dreaming, the nightly tidy of Master at 01:00. Petar kept dreaming that
same day, and it works on the person's own memory, so it stays on every Rouh as its owner sets it.

**Who has it.** `allowed` is true only where `lean.preset` names one of `ROLES`: the Creator Rouh, the one that
makes Rouh's releases. Everywhere else, a hosted Rouh, a self-installed one and a fresh install, the lab's jobs
read off whatever was chosen before (so a Rouh already out there stops at its next update, with nothing to
migrate), their rows and screens are not shown, and nothing of it can be turned on. While the kind of Rouh
cannot be told yet, it is off.

**Contributors.** Someone who builds Rouh picks the Developer preset. `CONTRIBUTOR_ROLE` names it, and
`CONTRIBUTORS` is the one switch that lets it into the lab: False, on Petar's word ("possibly in the future").
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.memory_lab")

#: The jobs of What Rouh keeps and runs (`rouh/lean.py`) that are the lab's.
JOBS = ("synapse_nightly", "synapse_tests", "memory_judge")
#: The Synapse tools that are the lab's (`rouh/synapse/chat.py`).
TOOLS = ("synapse_generate", "synapse_eval", "synapse_improvements")
#: The preset of a Rouh whose builder is a contributor, once contributors are let in.
CONTRIBUTOR_ROLE = "developer"
#: Whether contributors are let into the lab. Off until Petar says so.
CONTRIBUTORS = False
#: The presets whose Rouh has the lab.
ROLES = ("creator",) + ((CONTRIBUTOR_ROLE,) if CONTRIBUTORS else ())

#: What a refusal and a skipped night say.
SAID = "The memory lab (Synapse's experiments, test runs and nightly self-improvement) is only on the Creator Rouh."
SKIPPED = "skipped: the memory lab is only on the Creator Rouh"


def allowed(org_id=None) -> bool:
    """Whether this Rouh has the memory lab. Never raises: when it cannot be told, it has not."""
    try:
        from . import lean

        return lean.preset(org_id) in ROLES
    except Exception:  # noqa: BLE001 - off rather than spending
        log.exception("memory lab: whether this Rouh has it could not be told; it is off")
        return False


def allowed_for(who) -> bool:
    """Whether this person may use the lab: on a Rouh that has it, and only its owner."""
    if who is None or not allowed(getattr(who, "org_id", None) or None):
        return False
    try:
        from . import rouhmail

        return rouhmail.is_owner(who)
    except Exception:  # noqa: BLE001
        log.exception("memory lab: whether %s is the owner could not be told", who)
        return False


def is_job(item_id: str) -> bool:
    return item_id in JOBS


def surely_not(org_id=None) -> bool:
    """Whether this is surely a Rouh without the lab: its kind is told, and is not one of `ROLES`. What is
    already there (a Clockwork row) is taken away only then, never while the kind cannot be told."""
    try:
        from . import lean

        got = lean.preset(org_id)
    except Exception:  # noqa: BLE001
        log.exception("memory lab: the kind of Rouh could not be told")
        return False
    return got is not None and got not in ROLES
