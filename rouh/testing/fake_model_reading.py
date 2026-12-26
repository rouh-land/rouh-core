"""How the stand-in for the model reads a request: whose words are in it, and which message counts.

Rouh's prompts arrive with the owner's name and pronouns filled in, so `says` and `partition` look for
a phrase written with Rouh's marks. `last_user_text` and `last_user_blocks` find the last thing the
person said, stepping over the notes Rouh's own software writes, but for the ones `last_user_blocks`
lets through: a new email, a reminder that is due, and a step of a goal.

Every other part of the stand-in stands on this one (`fake_model_cues.py`, `fake_model_cache.py`,
`fake_model_web.py`, the `fake_model_errands*.py` files and `fake_model.py` itself), and it stands on
none of them.
"""
from __future__ import annotations

import functools
import re

from ..heartbeat import NOTE_HEAD as HEARTBEAT_NOTE
from ..reminders import SCHEDULED
from ..turnmarks import is_note

#: Whom every world belongs to, by the name the prompts call them
#: (`rouh/testing/browser.py`, `OWNER`). Rouh writes its prompts with marks
#: (`rouh/owner.py`) and fills them in on the way out (`rouh/llmlog.py`), so what
#: arrives here says "Alex" where the live server's prompts say its own owner's
#: name, and "the owner" where nobody could be told.
OWNER = "Alex"
#: The owner, as a prompt names them once its marks are filled in.
ME = r"(?:Alex|[Tt]he owner)"
#: Each of Rouh's marks as a pattern: the name, or a pronoun for whoever set one.
_MARKS = {
    "‹owner›": ME, "‹Owner›": ME,
    "‹owner_full›": r"(?:Alex Morgan|Alex|[Tt]he owner)",
    "‹company›": r"(?:Example Co|Alex's company|[Tt]he owner's company)",
    "‹he›": r"(?:he|she|they|Alex|[Tt]he owner)", "‹He›": r"(?:He|She|They|Alex|The owner)",
    "‹him›": r"(?:him|her|them|Alex|the owner)",
    "‹his›": r"(?:his|her|their|Alex's|[Tt]he owner's)", "‹His›": r"(?:His|Her|Their|Alex's|The owner's)",
    "‹himself›": r"(?:himself|herself|themself|themselves)",
}


@functools.lru_cache(maxsize=None)
def _owned(phrase: str) -> "re.Pattern[str]":
    """A phrase written with Rouh's marks, as a pattern for the text that arrives with them filled in."""
    return re.compile("".join(_MARKS.get(part, re.escape(part))
                              for part in re.split(r"(‹\w+›)", phrase) if part))


def says(phrase: str, text: str) -> bool:
    """Whether `text` holds `phrase`, its marks filled in for whoever the owner is."""
    return bool(_owned(phrase).search(text or ""))


def partition(text: str, phrase: str) -> tuple[str, str, str]:
    """`str.partition` for a phrase written with marks."""
    found = _owned(phrase).search(text or "")
    if not found:
        return text or "", "", ""
    return text[:found.start()], found.group(0), text[found.end():]


def _flat(content) -> str:
    """A tool result's content as one line, whichever shape it arrived in.

    The SDK sends a string for a plain answer and a list of blocks for anything
    richer, and both reach here.
    """
    if isinstance(content, str):
        return " ".join(content.split())
    if isinstance(content, list):
        parts = []
        for one in content:
            if isinstance(one, dict) and one.get("type") == "text":
                parts.append(one.get("text") or "")
            elif isinstance(one, str):
                parts.append(one)
        return " ".join(" ".join(parts).split())
    return ""


def last_user_text(body: dict) -> str:
    """Everything the person said in the last user turn, as one string.

    A note from Rouh's own software is not the person, and is stepped over
    for the reason `last_user_blocks` gives.
    """
    for message in reversed(body.get("messages") or []):
        if message.get("role") != "user" or is_note(message):
            continue
        content = message.get("content")
        if isinstance(content, str):
            return content
        out = []
        for block in content or []:
            if isinstance(block, dict) and block.get("type") == "text":
                out.append(block.get("text") or "")
        return " ".join(out)
    return ""


def last_user_blocks(body: dict) -> list[dict]:
    """The content blocks of the last thing the person (or a tool) said.

    A message whose content is a plain string - which is what a typed line with
    nothing attached to it is - is read as one text block, so the caller has one
    shape to deal with rather than two.

    A note from Rouh's own software is stepped over rather than read as the
    person (`turnmarks.is_note`). One rides on the end of every request that
    asks for an answer now, and without this the words a test typed - `TOOL`,
    `SLOWLY`, an address to fetch - would be one message too far back to see.
    """
    for message in reversed(body.get("messages") or []):
        if message.get("role") != "user" or (is_note(message) and not is_mail_brief(message)
                                             and not is_clock_note(message)
                                             and not is_step_note(message)):
            continue
        content = message.get("content")
        if isinstance(content, str):
            return [{"type": "text", "text": content}]
        return [b for b in (content or []) if isinstance(b, dict)]
    return []


# --------------------------------------------------------------------------
# A new email, handed to Rouh itself (`rouh/mail_alerts.py`).
# --------------------------------------------------------------------------
#
# Until 25 September 2026 a small model judged every new email here, and this
# stood in for it. Rouh itself handles each one now, in an ordinary turn whose
# question is a note from Rouh's own software (`mail_alerts.brief`). Notes are
# stepped over when the stand-in looks for what a test typed, so this one is
# let through: `TOOL name {json}` lines written in the email's own body are
# called one a round, exactly as if they had been typed, which is how a test
# makes Rouh research a sender, tell the owner on Telegram or answer the email.

MAIL_BRIEF = "A new email has arrived in"
#: How the note begins that hands an email back to Rouh to finish - the job
#: started for it has reported, or a stage is still owed (`mail_flow.resume_note`).
MAIL_BACK = "is back with you to finish"
#: The note that carries an email's case on after it was assessed: carrying
#: out what the owner approved, and checking it (`mail_cases.CASE_MARK`).
CASE_BRIEF = "An email case"


def is_mail_brief(message) -> bool:
    """The note that hands Rouh a new email, which a test drives through its body."""
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text") or "" for b in content if isinstance(b, dict))
    return isinstance(content, str) and (MAIL_BRIEF in content[:200]
                                         or MAIL_BACK in content[:300]
                                         or CASE_BRIEF in content[:200])


def is_clock_note(message) -> bool:
    """The note a reminder starts a turn with (`rouh/reminders.note_for`).

    Read like the person's own words for its `TOOL` lines, the way a mail
    brief is, so a test can schedule a job whose instruction calls a tool and
    watch what a turn nobody is watching may and may not do.
    """
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text") or "" for b in content if isinstance(b, dict))
    return isinstance(content, str) and (SCHEDULED in content[:300]
                                         or HEARTBEAT_NOTE in content[:300])


#: How the note that has Rouh do one step of a goal begins its ask
#: (`goals.note_to_do`), after the reason it is given.
STEP_NOTE = re.compile(r'Do step [0-9.]+ of the goal "')


def is_step_note(message) -> bool:
    """The note a goal's step is started with (`timekeeper.do_step`).

    Read like the person's own words, as a reminder's is, so the step's own
    words decide what the stand-in does: `SLOWLY` in how it is done makes the
    turn on it last, which is what shows two streams going on at once, and a
    `TOOL` line in them is called.
    """
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text") or "" for b in content if isinstance(b, dict))
    return isinstance(content, str) and bool(STEP_NOTE.search(content[:1200]))
