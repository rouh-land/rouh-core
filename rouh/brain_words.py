"""The words a turn says to the person: its answer cut into pieces the voice can speak, and a failure in a sentence.

`split_sentences` is what cuts a growing answer for every loop that speaks one (`rouh/brain.py`,
`rouh/luna.py`, `rouh/compat.py`, `rouh/claude_code_chats.py`) and for an answer read aloud later
(`rouh/read_aloud.py`). `_friendly` says why Anthropic did not answer.
"""
from __future__ import annotations

import re

import anthropic

from . import key_trouble, retrying, spending_limit
from .config import ANTHROPIC

# A sentence ends at . ? ! … or a newline. Three things must not end one:
# a single initial ("A. Morgan"), a common abbreviation, and a decimal point.
# The decimal needs no rule of its own - the trailing (\s+|$) already refuses
# "3.5", because the character after the point is a digit and not a space.
# An earlier (?<!\d) here was worse than useless: it also blocked every
# sentence that ends in a number, which for an assistant that talks about money
# is most of them.
_ABBREV = r"(?<!\b[A-Z])(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bSt)(?<!\bvs)(?<!\bNo)(?<!\be\.g)(?<!\bi\.e)"
_SENTENCE_END = re.compile(rf"{_ABBREV}([.!?…])(\s+|$)|(\n+)")

# Below this, a sentence is joined to the next one instead of being spoken
# alone: "Sure." on its own arrives clipped and with the wrong intonation.
MIN_SPOKEN_CHARS = 25
# Above this with no sentence end in sight, break at a comma or a space anyway,
# so a long unpunctuated stretch does not hold the voice silent.
FORCE_BREAK_CHARS = 320


def split_sentences(buf: str) -> tuple[list[str], str]:
    """Pull speakable chunks off the front of a growing buffer.

    Returns the chunks ready to be spoken and whatever is left over, which stays
    in the buffer until more text arrives or the turn ends.

    A short sentence is not emitted on its own - the search simply carries on to
    the next boundary and the two are spoken together.
    """
    out: list[str] = []
    start = 0
    search = 0
    while True:
        m = _SENTENCE_END.search(buf, search)
        if not m:
            break
        cut = m.end()
        search = cut
        candidate = buf[start:cut].strip()
        if len(candidate) < MIN_SPOKEN_CHARS:
            continue  # too short alone: absorb the next sentence too
        out.append(candidate)
        start = cut

    # No boundary in a long stretch: break at the last comma, then the last
    # space, so the voice keeps up with a model writing a long unpunctuated run.
    tail = buf[start:]
    while len(tail) > FORCE_BREAK_CHARS:
        window = tail[:FORCE_BREAK_CHARS]
        cut = max(window.rfind(", "), window.rfind("; "))
        if cut < MIN_SPOKEN_CHARS:
            cut = window.rfind(" ")
        if cut < MIN_SPOKEN_CHARS:
            break
        out.append(tail[: cut + 1].strip())
        tail = tail[cut + 1 :]
        start = len(buf) - len(tail)

    return out, buf[start:]


#: What each of Anthropic's error types is, said to the person. Only the ones
#: a person can do anything about, or wait out, are worth a sentence of their
#: own; the rest fall through to the status.
_SAID_OF = {
    "overloaded_error": "Anthropic, the AI service Rouh thinks with, is too busy to answer right now. Nothing is "
                        "wrong on your side: ask me again in a minute.",
    "billing_error": "Anthropic will not take the request because of a billing problem on the account "
                     "Rouh's key belongs to. Check its billing page, then ask again.",
    "permission_error": "Rouh's Anthropic key is not allowed to do that. Check the key in Anatomy, "
                        "Behaviour, Models.",
    "not_found_error": "The model picked for this is not available to Rouh's Anthropic key. Pick another "
                       "in Anatomy, Behaviour, Models.",
}


def _friendly(exc: anthropic.APIStatusError) -> str:
    """The failure, in one sentence, for the screen and the voice.

    The status is only shown when the status is what failed. A failure that
    arrives inside a stream carries 200 - the response was already 200 when the
    stream opened - so the number there is worse than useless: on
    22 September 2026 an overloaded model reached the person as "The model call
    failed (200)", which reads as a bug in Rouh rather than a busy model.
    """
    if isinstance(exc, retrying.Quiet):
        return ("Anthropic, the AI service Rouh thinks with, took my question and then said nothing for minutes: "
                "it is too busy right now. "
                "Nothing is wrong on your side: ask me again in a few minutes.")
    mine = spending_limit.words_of(exc)
    if mine:
        return mine
    # No credit left, which Anthropic sends as a 400 with only its words to tell it apart, and a
    # key turned away: each said plainly, with where it is fixed (`rouh/key_trouble.py`, gap G12).
    plain = key_trouble.said(exc, ANTHROPIC)
    if plain:
        return plain
    if isinstance(exc, anthropic.RateLimitError):
        return ("Anthropic, the AI service Rouh thinks with, asked Rouh to slow down: too many requests at once. "
                "Nothing is wrong on your side: ask me again in a minute.")
    # The line to the model dropped part way through (workspace task 197, step 197-22): plain
    # words and the next step, rather than a failure that "did not say why", which reads as a bug.
    if isinstance(exc, anthropic.APIConnectionError):
        return ("The connection to Anthropic dropped before my answer was finished. Nothing was lost "
                "on your side: send your message again.")
    back = retrying.capped(exc)
    if back is not False:
        return retrying.capped_words(back)
    kind = retrying.error_type_of(exc)
    if kind in _SAID_OF:
        return _SAID_OF[kind]
    if retrying.is_failure_status(retrying.status_of(exc)):
        # No status code in the sentence (task 232, R3): what it means, and what to do.
        return ("Anthropic, the AI service Rouh thinks with, had a problem on its side and could not answer just now. "
                "Ask me again in a minute; if it keeps happening, the cause is on Anthropic's status page.")
    if kind:
        return "Anthropic stopped part way through my answer. Send your message again."
    return "Anthropic stopped part way through my answer without saying why. Send your message again."
