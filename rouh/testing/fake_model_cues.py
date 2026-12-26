"""What the words of a message ask the stand-in for the model to do, and how it does it.

A test types these as a person types anything else: a `TOOL` line to call a tool, `OVERLOAD`,
`BADREQUEST` or `SPENTCAP` to be refused, `DROP` to have the stream break, `HANG`, `SLOWLY`,
`LONGANSWER`, `NOTES`, `REPLY:`, and the words for a turn that is not finished. Beside them are the
plain words it understands as a real model would: a reminder asked for, a reminder that is due, and
an offer to do again what was asked before.

`fake_model.build_app` asks these in turn once it knows the request is not one of the errands
(`fake_model_errands.py`). The countdowns of `OVERLOAD` and `DROP` are kept here, one for the process.
"""
from __future__ import annotations

import json
import re
import time

from ..heartbeat import NOTE_HEAD as HEARTBEAT_NOTE
from ..reminders import NOTHING_NEW, THEIR_WORDS
from ..turnmarks import ANSWER_NOW, CUT_OFF_MID_THOUGHT, FINISHED, STILL_THINKING, is_note
from .fake_model_reading import (_flat, is_clock_note, is_mail_brief, is_step_note, last_user_blocks,
                                 last_user_text)


#: What makes this stand-in call a tool. The person types it, so a test never
#: has to reach past the page to start a job. The pattern finds the name and
#: where the arguments start; `tool_lines` reads the arguments.
TOOL_LINE = re.compile(r"TOOL\s+([A-Za-z_][A-Za-z0-9_]*)\s+(\{)")
#: Rouh's answer, given by the test in so many words (see `REPLY:` where the reply is made).
REPLY_LINE = re.compile(r"(?m)(?:^|\s)REPLY:\s*(.+)$")

#: With this word beside them, every `TOOL` line is called in the same reply,
#: side by side, the way a real model asks for lookups that do not depend on
#: each other; without it they are called one a round.
TOGETHER_LINE = re.compile(r"\bTOGETHER\b")

#: How a test makes the model refuse to answer. Typed into the box like
#: everything else here, so a test of what an overloaded model costs the
#: person is still a test of what the person does.
#:
#:   OVERLOAD 2                 the next two requests carrying these words
#:                              come back 529
#:   OVERLOAD 99 model=model-one
#:                              only when that model is the one being asked,
#:                              which is how a fallback chain is driven
#:   BADREQUEST                 400, every time, for the failures that do not
#:                              pass however often they are asked
#:   SPENTCAP                   400, every time, in Anthropic's own words for
#:                              an account past its monthly spending limit
#:   DROP 2                     the next two requests answer 200, open their
#:                              stream, and then break inside it with an
#:                              `error` event, which is how a real model that
#:                              becomes overloaded after the headers have gone
#:                              says so (`anthropic/_streaming.py`). The status
#:                              is 200 on this one, because the request itself
#:                              did not fail - that is the whole difference
#:                              from OVERLOAD, and the difference that ended
#:                              Petar's turn on 22 September 2026.
#:   DROP 99 billing_error      the same shape with a reason that does not
#:                              pass, so a test can show it is not hammered
#:   DROP 1 prompt_too_long_error
#:                              the stream breaks with the context window's
#:                              refusal, an `invalid_request_error` in the
#:                              API's own words "prompt is too long: 1344192
#:                              tokens > 1000000 maximum", which is how a
#:                              topic chat past the window was refused on
#:                              27 November 2026, inside a stream of 200
OVERLOAD_LINE = re.compile(r"OVERLOAD\s+(\d+)(?:\s+model=(\S+))?")
BADREQUEST_LINE = re.compile(r"\bBADREQUEST\b")
SPENTCAP_LINE = re.compile(r"\bSPENTCAP\b")
SPENTCAP_WORDS = ("You have reached your specified API usage limits. "
                  "You will regain access on 2026-11-01 at 00:00 UTC.")
DROP_LINE = re.compile(r"DROP\s+(\d+)(?:\s+([a-z_]+_error))?")

#: What this stand-in thinks, when the request asks it to think. Written to
#: be unmistakable: a sentence with a made-up word in it, so a test that finds
#: it anywhere can say exactly where it leaked from.
THINKING = ("Let me work through this. The person is asking about SNORKELWEFT, "
            "so first I should check what they already told me, then decide "
            "whether to call a tool. I will not say any of this out loud.")


def thinking_asked_for(body: dict) -> bool:
    """Whether this request has extended thinking on."""
    asked = body.get("thinking")
    return isinstance(asked, dict) and asked.get("type") in ("adaptive", "enabled")


#: And how a test makes it never answer at all. The request is taken, the
#: stream is opened, and nothing else is ever written: the turn is left open,
#: which is what a test about a process dying mid-turn needs there to be.
HANG_LINE = re.compile(r"\bHANG\b")

#: How long one of those holds the connection before giving up on itself, in
#: seconds. Long enough that no test waits it out, short enough that a
#: forgotten one does not hold a port for the rest of the run.
HANG_SECONDS = 600

#: The first line of what the model is told about the turn marks. Its presence
#: in the system prompt is what makes this stand-in write one: it obeys the
#: instruction it was actually given rather than one it assumed, so a request
#: without the marks in it comes back without a mark.
# The first line of the rule "turn-marks", which a turn of words from the microphone is told, as a new Rouh starts
# with it (`rouh/rule_defaults_fallback.json`).
MARK_INSTRUCTION = next(r["text"] for r in __import__("rouh.ruledefaults", fromlist=["fallback"]).fallback()["rules"]
                        if r["key"] == "turn-marks").strip().splitlines()[0]

#: How a test makes this stand-in say the person had not finished asking.
#: The person's own words ask for it, the same way `TOOL` and `SLOWLY` do, and
#: for a spoken test those words are what the stand-in transcriber heard.
#:
#:   NOTFINISHED     cut off mid-sentence: the reply is the mark and nothing else
#:   STILLTHINKING   announced and not said yet: the same
#:   THATSALL        finished, whatever came before it
#:
#: The last of them in what they have said is the one that counts, because
#: every utterance joins the one before it: somebody who says "start a new
#: task" and then finishes the sentence is still carrying the first half of it
#: around, and a model that read only the first half would never answer.
MARKS_BY_WORD = {"NOTFINISHED": CUT_OFF_MID_THOUGHT,
                 "STILLTHINKING": STILL_THINKING,
                 "THATSALL": FINISHED}
MARK_WORDS = re.compile(r"\b(%s)\b" % "|".join(MARKS_BY_WORD))


def turn_mark(body: dict) -> str:
    """The mark this reply starts with, or "" when none was asked for."""
    if MARK_INSTRUCTION not in _flat(body.get("system")):
        return ""
    messages = body.get("messages") or []
    if messages and is_note(messages[-1]):
        # Rouh's own software has asked for an answer to what there is,
        # whatever state the words are in, and has said to start the reply
        # with the finished mark. A real model does as it is told there, so
        # this does too - otherwise a question nobody is going to add to would
        # never be answered at all.
        return FINISHED
    found = MARK_WORDS.findall(last_user_text(body))
    return MARKS_BY_WORD[found[-1]] if found else FINISHED


#: How many failures are left to serve, by the exact words that asked for
#: them. Keyed on the whole line so two tests in one process do not share a
#: countdown.
_overloads: dict[str, int] = {}

#: A file of this name in the records folder makes every request overloaded until it is removed.
BUSY_FILE = "BUSY"


def failing(body: dict) -> tuple[int, str, str] | None:
    """The status this request should come back as, and why, or nothing.

    A retry re-sends the identical body, so counting down here counts the
    retries: `OVERLOAD 2` fails, fails, then answers.
    """
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body)
                    if b.get("type") == "text")
    if SPENTCAP_LINE.search(said):
        return 400, "invalid_request_error", SPENTCAP_WORDS
    if BADREQUEST_LINE.search(said):
        return 400, "invalid_request_error", "invalid_request_error"
    found = OVERLOAD_LINE.search(said)
    if not found:
        return None
    wanted_model = found.group(2)
    if wanted_model and body.get("model") != wanted_model:
        return None
    key = said.strip()
    if key not in _overloads:
        _overloads[key] = int(found.group(1))
    if _overloads[key] > 0:
        _overloads[key] -= 1
        return 529, "overloaded_error", "overloaded_error"
    return None


#: The same countdown for the stream that breaks in the middle, kept apart
#: from `_overloads` so one line can ask for both.
_drops: dict[str, int] = {}


def dropping(body: dict) -> str:
    """The error type this request's stream should break with, or "".

    The response is still 200 and the stream still opens; what comes down it
    is an `error` event instead of the reply. Counted down like `failing`, so
    `DROP 2` breaks twice and then answers.
    """
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body)
                    if b.get("type") == "text")
    found = DROP_LINE.search(said)
    if not found:
        return ""
    key = said.strip()
    if key not in _drops:
        _drops[key] = int(found.group(1))
    if _drops[key] <= 0:
        return ""
    _drops[key] -= 1
    return found.group(2) or "overloaded_error"


#: And what makes it take its time. A turn that can be stopped part way through
#: has to last long enough to be stopped part way through: with this in the
#: question the answer is written a word at a time, over ten seconds or so,
#: which is a turn a person would really reach for Escape during. The words
#: come out faster than `fake_voice.py` can say them, on purpose, so the page
#: is always several seconds of audio ahead of the speaker - which is the state
#: a real reply is in when somebody stops it, and the backlog a stop has to
#: throw away.
SLOW_MARK = "SLOWLY"

#: What it says while it takes its time. Whole sentences, each comfortably over
#: `brain.MIN_SPOKEN_CHARS`, so the splitter hands them to the voice one at a
#: time rather than saving them all up for the end.
SLOW_ANSWER = (
    "I am going through the whole list for you now and it will take a moment. "
    "The first job you asked about finished earlier this morning without any trouble. "
    "The second one is still running and has not reported anything back yet. "
    "The third one stopped part way and left its notes behind in its folder. "
    "The fourth one has not been started at all and is waiting on the one before it. "
    "I will carry on down the list and tell you about each one as I reach it."
)

#: And what makes it say back the notes it was sent. A note Rouh's own
#: software writes into a conversation without starting a turn - an archive
#: pressed on the inbox card (`runtime.InboxNotes`) - is only ever read by the
#: turn after it, and this stand-in steps over notes (`last_user_blocks`), so
#: nothing on the screen could show it arrived. With this word in the question
#: the answer is every note in the request, oldest first, or "Notes I was sent:
#: none" when there are none.
NOTES_LINE = re.compile(r"\bNOTES\b")


def asks_for_notes(body: dict) -> bool:
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body)
                    if b.get("type") == "text")
    return bool(NOTES_LINE.search(said))


def notes_said(body: dict) -> str:
    """Every note of Rouh's own in the request, but the one that asks for an answer now."""
    notes = []
    for message in body.get("messages") or []:
        if message.get("role") != "user" or not is_note(message):
            continue
        flat = _flat(message.get("content"))
        if flat != " ".join(ANSWER_NOW.split()):
            notes.append(flat)
    return ("Notes I was sent: " + " | ".join(notes)) if notes else "Notes I was sent: none"


#: How long a word takes to arrive while it is being slow.
SLOW_WORD_SECONDS = 0.15

#: And what makes it answer at length, in Markdown: headings, bold, a list, a
#: link, a table and a code fence, over nine thousand characters. It is what
#: an answer sent to the phone has to be split for, and plain text made of,
#: so `rouh/telegram_chat.py` can be watched doing both.
LONG_LINE = re.compile(r"\bLONGANSWER\b")


def asks_for_long(body: dict) -> bool:
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body)
                    if b.get("type") == "text")
    return bool(LONG_LINE.search(said))


def long_answer() -> str:
    """A long answer, every part of it numbered so a split can be read back whole."""
    parts = ["# The long answer\n\nHere is **everything**, in *twenty* parts, with "
             "`nothing` left out. See [the plan](https://example.com/plan) first.\n"]
    for n in range(1, 21):
        parts.append(
            f"## Part {n}\n\n"
            f"- Point {n}.1 is about __the first thing__ and it goes on for a while so "
            "that the answer is long enough to need more than one message on a phone.\n"
            f"- Point {n}.2 is about the second thing, which matters just as much as the "
            "first one and takes about as many words to say properly.\n"
            f"- Point {n}.3 closes the part, and says that part {n} is over.\n\n"
            "| What | How many |\n|---|---|\n"
            f"| Apples | {n * 3} |\n| Pears | {n * 5} |\n\n"
            f"```\nprint('part {n}')\n```\n")
    parts.append("That is the end of the long answer.")
    return "\n".join(parts)


def is_slow(body: dict) -> bool:
    """Did the person ask this stand-in to take its time?

    The last thing the person actually said decides it, and only that. Looking
    anywhere further back would make every later turn in the same conversation
    slow as well, because the words that asked for it are still in the history.
    Messages carrying nothing but tool results are stepped over rather than
    counted: by the time a tool has answered, the question is two messages back
    and still the question being answered. So is a note from Rouh's own
    software, for the reason `last_user_blocks` gives.
    """
    for msg in reversed(body.get("messages") or []):
        if msg.get("role") != "user" or (is_note(msg) and not is_step_note(msg)
                                         and not is_clock_note(msg)):
            continue
        content = msg.get("content")
        if isinstance(content, str):
            return SLOW_MARK in content
        texts = [b.get("text") or "" for b in content or []
                 if isinstance(b, dict) and b.get("type") == "text"]
        if not texts:
            continue
        return any(SLOW_MARK in t for t in texts)
    return False


def tool_lines(text: str) -> list[tuple[str, dict]]:
    """Every `TOOL name {json}` in these words, in the order they were typed.

    Read with the JSON decoder rather than the pattern alone, so two of them on
    one line are two calls and not one call whose arguments run from the first
    brace to the last. One whose arguments are not a JSON object is skipped.
    """
    calls = []
    for found in TOOL_LINE.finditer(text or ""):
        try:
            args, _end = json.JSONDecoder().raw_decode(text, found.start(2))
        except ValueError:
            continue
        if isinstance(args, dict):
            calls.append((found.group(1), args))
    return calls


def wanted_tool(body: dict) -> tuple[str, dict] | None:
    """The next tool the person's words ask for, if the turn is still theirs.

    One call a round, in the order they were typed: `TOOL a {} TOOL b {}` is
    a, its result, then b, which is the shape of a real turn that reads the
    inbox and then draws what it found. A turn like that stores more than one
    question and one answer, and a stand-in that could only ever make one call
    hid everything that reads a turn as those two rows - the naming of a chat
    among them, until 24 September 2026.

    None once every one of them has had its result back, which is what ends
    the loop: the reply to the last result is words, or Rouh would call the
    same tools forever. The results counted are only this turn's, the ones
    after the person's own message, so a tool called in an earlier turn is not
    called again.
    """
    calls, answered, _said = _typed_calls(body)
    return calls[answered] if answered < len(calls) else None


def wanted_tools(body: dict) -> list[tuple[str, dict]]:
    """Every tool this reply calls: the next one, or all of them at once.

    With `TOGETHER` in the person's words, the first reply calls every `TOOL`
    line side by side and the one after their results is words. Without it,
    `wanted_tool`.
    """
    calls, answered, said = _typed_calls(body)
    if TOGETHER_LINE.search(said):
        return calls if answered == 0 else []
    return calls[answered:answered + 1]


def _typed_calls(body: dict) -> tuple[list[tuple[str, dict]], int, str]:
    """The `TOOL` lines in the person's last words, how many rounds of results
    have come back since, and the words themselves."""
    answered = 0
    for message in reversed(body.get("messages") or []):
        if message.get("role") != "user" or (is_note(message) and not is_mail_brief(message)
                                             and not is_clock_note(message)
                                             and not is_step_note(message)):
            continue
        content = message.get("content")
        blocks = ([{"type": "text", "text": content}] if isinstance(content, str)
                  else [b for b in (content or []) if isinstance(b, dict)])
        if any(b.get("type") == "tool_result" for b in blocks):
            answered += 1
            continue
        said = " ".join(b.get("text") or "" for b in blocks if b.get("type") == "text")
        if is_clock_note(message):
            # The person's own words a scheduled row keeps are quoted after its instruction
            # (`reminders.their_words`): what they said then, not something to do again now.
            said = said.split(THEIR_WORDS)[0]
        calls = tool_lines(said)
        if not calls and not is_note(message) and "schedule" in offered_tools(body):
            asked = a_reminder_asked(said)
            if asked:
                calls = [("schedule", asked)]
        return calls, answered, said
    return [], 0, ""


def offered_tools(body: dict) -> set[str]:
    """The names of the tools this request offers the model."""
    return {str(t.get("name") or "") for t in (body.get("tools") or []) if isinstance(t, dict)}


#: A reminder asked for in plain words, as a real model reads one: "remind me ... at 16:00", with
#: "tomorrow" or "in 20 minutes" if it is said (review 52 of the Guide, problem 361: the stand-in said
#: "I received: text ..." back, and the person had no sign the reminder was made).
REMIND_ME = re.compile(r"\bremind me\b", re.I)
REMIND_AT = re.compile(r"\b(\d{1,2})[:.](\d{2})\b|\b(\d{1,2})\s*(am|pm)\b", re.I)
REMIND_IN = re.compile(r"\bin\s+(\d{1,4})\s*(minutes?|mins?|hours?)\b", re.I)


def a_reminder_asked(said: str) -> dict | None:
    """The `schedule` call a real model would make of these words, or None when they ask for none."""
    if not REMIND_ME.search(said or ""):
        return None
    what = " ".join(said.split())[:300]
    later = REMIND_IN.search(said)
    if later:
        n = int(later.group(1)) * (60 if later.group(2).lower().startswith("hour") else 1)
        return {"what": what, "kind": "remind", "in_minutes": n}
    at = REMIND_AT.search(said)
    if not at:
        return None
    if at.group(1):
        hour, minute = int(at.group(1)), int(at.group(2))
    else:
        hour, minute = int(at.group(3)) % 12 + (12 if at.group(4).lower() == "pm" else 0), 0
    if hour > 23 or minute > 59:
        return None
    hm = f"{hour:02d}:{minute:02d}"
    if re.search(r"\btomorrow\b", said, re.I):
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() + 24 * 3600))
        return {"what": what, "kind": "remind", "at": f"{day}T{hm}"}
    return {"what": what, "kind": "remind", "at": hm}


def reminder_said(body: dict) -> str:
    """What a real model says once `schedule` answered: the plain sentence its result asks for, or
    why it was not set. "" when the last thing back was not that."""
    for block in last_user_blocks(body):
        if block.get("type") != "tool_result":
            continue
        got = _flat(block.get("content"))
        if got.startswith("Scheduled as ") and "such as: " in got:
            return got.split("such as: ", 1)[1].strip().rstrip(".") + "."
        if got.startswith("Not scheduled: "):
            return "I could not set that reminder: " + got[len("Not scheduled: "):]
    return ""


#: What the stand-in says when a reminder is due, the way a model given the
#: note would: the reminder's own words, the check-in's question, or what a
#: job found. `NOTHINGNEW` in a job's instruction makes it find nothing.
def clock_answer(body: dict) -> str:
    """The answer to a reminder's note, or "" when the turn is not one, or is
    past it - a tool the note called has answered, and `describe` says so."""
    for message in reversed(body.get("messages") or []):
        if message.get("role") != "user":
            continue
        flat = _flat(message.get("content"))
        if flat == " ".join(ANSWER_NOW.split()):
            continue
        if not is_clock_note(message):
            return ""
        if HEARTBEAT_NOTE in flat[:300]:
            # A beat of the heartbeat (`rouh/heartbeat.py`): the TOOL lines in its note -
            # put in its plan or notebook, or in an event - are what it does, and then
            # it says one line.
            return "Heartbeat: one step taken, as the stand-in."
        said = re.findall(r'"([^"]+)"', flat)
        if "the person asked you to do this" in flat:
            what = said[0] if said else "the job"
            # The title is the first thing quoted and the description the next
            # (`reminders.note_for`); the word may be in either.
            if any("NOTHINGNEW" in one for one in said):
                return NOTHING_NEW
            return f"I did it: {what}. As the stand-in I found nothing real to report."
        # A reminder handed to Rouh to decide about (fr_0d01a6cf1316): the
        # stand-in decides to say it, and a TOOL line in it is what makes it
        # decide something else.
        handed = re.search(r'is due: "(.*?)"(?:, in detail: ".*")?\. It is handed to you', flat)
        if handed:
            return f"It is time: {handed.group(1)}"
        return f"It is time: {said[-1]}" if said else "It is time."
    return ""


def an_offer_of_work(body: dict) -> str:
    """The real model's last sentence when the prompt says the person asked for this before
    (`rouh/asked_again.py`): the offer to do it as scheduled work, with the rhythm it was told."""
    system = body.get("system")
    text = (" ".join(b.get("text") or "" for b in system if isinstance(b, dict))
            if isinstance(system, list) else str(system or ""))
    found = re.search(r"Asked again: .*? from now on, (every [^,]+ at \d\d:\d\d)", text, re.S)
    if not found:
        return ""
    return (f" You have asked me for this before, so shall I do it for you by itself from now "
            f"on, {found.group(1)}, as scheduled work on Clockwork?")
