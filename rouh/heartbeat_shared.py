"""What more than one part of the heartbeat's loop needs: its page's address, its chat's name, the
numbers and words its beats are held to, and whether the daily summary goes into the morning brief.

The parts are `heartbeat_ticking.py`, `heartbeat_events.py`, `heartbeat_beats.py`, `heartbeat_sending.py`,
`heartbeat_asks.py`, `heartbeat_work.py` and `heartbeat_controls.py`; `rouh/heartbeat.py` is the class they make.
"""
from __future__ import annotations

from .heartbeat_rows import _Who

#: The heartbeat's own page, its Today view (`heartbeatpage.js`); its beats are at
#: `/anatomy/behaviour/beats` and its settings at `/anatomy/behaviour/heartbeat/settings`.
HOME = "/anatomy/behaviour/heartbeat"

#: What the chat its own duties are done in is called.
CHAT_TITLE = "\U0001f493 Heartbeat (Background checks)"
#: What it was called before the plain name was added after it (task 232, 13 December 2026).
OLD_CHAT_TITLE = "\U0001f493 Heartbeat"

#: A busy Rouh is looked at again this soon.
BUSY_AGAIN = 180.0
#: How far apart a beat may set its own next one (`heartbeat_next`).
NEXT_LEAST, NEXT_MOST = 5, 24 * 60
#: The most of what it told the owner it keeps, so it never tells them twice.
TOLD_MOST = 200

TRIGGERS = ("timer", "event", "due", "now", "answer", "summary")

#: The beats the wake-up check reads first, when a model is picked for it. Petar, 5
#: October 2026 (fr_74d5e6383c34): "if possible split the heartbeat between first wake up
#: call and if something is present make a decision with a second action, that can be
#: different model." So a beat is two steps: a small model reads the note the beat would
#: be handed and says whether anything in it needs attention, and only then is the
#: decision - the beat's own turn - asked, with a model of its own. Both are picked on
#: the Models page (`modeldefaults.USES`: heartbeat_check, heartbeat_decide). A beat
#: the owner asked for, their answer, something set to come due and the daily summary always
#: need the decision, so the check reads only the timer's and the events'.
CHECKED = ("timer", "event")
#: The check reads the note and answers in a line; it is never waited on for long, and
#: when it cannot answer the beat goes on to the decision, so nothing is missed.
CHECK_SECONDS = 60.0
ENDINGS = ("nothing", "note", "telegram")


def _in_brief(who) -> bool:
    """Whether the daily summary goes into this person's morning brief: it is on, so nothing sends it."""
    from . import morning_brief

    return bool(morning_brief.settings_of(_Who(str(who.user_id), who.org_id or ""))["on"])
