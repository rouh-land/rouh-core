"""The errands the stand-in for the model knows, and the one table that says in which order they are asked.

An errand is a question Rouh asks a model beside a turn of a conversation: naming a chat, reading a
feedback, titling a reminder. Each is told apart by the first words of its system prompt and answered
out of what arrived, so a test that sees the answer on the screen knows the words really travelled.

`ERRANDS`, at the end, holds every one, and `errands_in` says which a request is; `fake_model.build_app`
asks it of every request. The errands about meetings, Slack and what waits on the person are written in
`fake_model_errands_people.py`, the ones about pages, pictures and genes in `fake_model_errands_pages.py`,
and all the others here: chats, feedback, a usability test, computer use, filing, runs, phone calls,
reminders, the heartbeat, automatic recall, the Control Room, goals and the morning brief.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import NamedTuple

from . import fake_code_adapt
from .fake_model_errands_pages import (
    CONTACT_PICTURE_FILE, DEFINE_FILE, DEFINE_WAIT_S, GENE_ASK_FILE, GENE_LOG_FILE, PAGE_LISTEN_FILE,
    PASS_FILE, PICTURE_PROMPT_FILE, SOURCES_FILE, a_contact_picture, a_definition, a_gene_answer,
    a_gene_log_answer, a_narration, a_page_plan, a_picture_prompt, a_sources, a_space_plan, is_comment_pass,
    is_contact_picture, is_defining, is_gene_log, is_gene_question, is_page_listen, is_page_work,
    is_picture_prompt, is_sources, is_space_work,
)
from .fake_model_errands_people import (
    ACTION_ASK_FILE, ACTION_READ_FILE, ANSWERED_FILE, GATE_FILE, JOB_REQUEST_FILE, MEETING_BRIEF_FILE,
    MEETING_NEXT_FILE, MEETING_PICK_FILE, MEETING_SLACK_FILE, SLACK_DECISIONS_FILE, SLACK_PROMISES_FILE,
    a_gate, a_job_request, a_meeting_brief, a_meeting_next, a_meeting_pick, a_meeting_slack,
    a_slack_decisions, a_slack_promises, an_action_answer, an_action_read, an_answered, is_action_ask,
    is_action_read, is_answered, is_gate, is_job_request, is_meeting_briefing, is_meeting_next,
    is_meeting_pick, is_meeting_slack, is_slack_decisions, is_slack_promises,
)
from .fake_model_reading import _flat, last_user_blocks, last_user_text, partition, says


# --------------------------------------------------------------------------
# Standing in for the model that names a chat.
# --------------------------------------------------------------------------

#: How a naming request is told apart from a turn of conversation: by the first
#: words of the system prompt `rouh/chats.py` sends. Nothing else this server
#: is asked says them.
NAMING = "You name conversations"

#: An emoji per subject, so the stand-in's titles are about the conversation
#: rather than all the same. Every title starts with one, which is the rule the
#: real model is given and the thing the page relies on.
TITLE_EMOJI = (
    ("migrat", "\N{DELIVERY TRUCK}"),
    ("orchestra", "\N{MUSICAL SCORE}"),
    ("mail", "\N{ENVELOPE}"),
    ("money", "\N{BAR CHART}"),
    ("revenue", "\N{BAR CHART}"),
    ("invoice", "\N{RECEIPT}"),
    ("tomato", "\N{SEEDLING}"),
    ("garden", "\N{SEEDLING}"),
    ("whale", "\N{SPOUTING WHALE}"),
)

#: When nothing in the conversation matches the table above.
TITLE_DEFAULT = "\N{SPIRAL NOTE PAD}"

#: Words that are how a question is asked rather than what it is about. A real
#: model names the subject; this one gets there by dropping these, so "tell me
#: about the orchestra migration" is titled "Orchestra migration" and not "tell me
#: about the".
TITLE_SKIP = frozenset(
    "tell me about the a an what is are can you could please i want to of do "
    "does did how much many why when who which for on in at it that this and "
    "or we us my our your should would there here".split())

#: What a recorded naming request's file name starts with. See the writing of
#: it in `fake_model.build_app` for why it is kept apart from the turns.
TITLE_FILE = "title-"


def is_naming(body: dict) -> bool:
    system = body.get("system")
    if isinstance(system, list):
        system = " ".join(b.get("text", "") for b in system if isinstance(b, dict))
    return NAMING in (system or "")


def a_title(body: dict) -> str:
    """A title for the exchange in this request, written out of the exchange.

    Read out of what actually arrived, like everything else this server says,
    so a test that sees a title on the screen knows the conversation reached
    the naming request rather than that a fixture guessed the same words.
    """
    said = last_user_text(body)
    person = ""
    for line in said.split("\n"):
        if line.startswith("Person:"):
            person = line[len("Person:"):].strip()
            break
    words = [w for w in re.findall(r"[\w'\u0400-\u04ff-]+", person)
             if w.lower() not in TITLE_SKIP][:4]
    emoji = TITLE_DEFAULT
    low = person.lower()
    for needle, mark in TITLE_EMOJI:
        if needle in low:
            emoji = mark
            break
    return f"{emoji} " + (" ".join(words) if words else "New chat")


# --------------------------------------------------------------------------
# Standing in for the model that reads a feedback and decides what to build.
# --------------------------------------------------------------------------
#
# The same errand as naming a chat, and told apart the same way: by the first
# words of the system prompt `rouh/triage.py` sends. It answers with the JSON
# object that module parses, written out of the feedback that actually arrived,
# so a browser test that sees a feature request on the board knows the feedback
# reached the model rather than that a fixture guessed the same words.
#
# Every way this can fail is still a test's to ask for, in the person's own
# words, because the words are what arrive here: feedback with `BADREQUEST` in
# it is refused, and `OVERLOAD 2` is overloaded, which is how the path where
# the model cannot be asked - `triage.guess`, the person's own words - is
# driven from the drawer.

TRIAGE = "You read feedback about Rouh"

#: What a recorded triage request's file name starts with, so it is not read as
#: a turn of conversation either.
TRIAGE_FILE = "triage-"

#: Which kind this stand-in decides on, by the first pattern that matches what
#: was written. A real model reads the sentence; this gets close enough for a
#: test to tell one kind from another on the screen.
TRIAGE_KINDS = (
    (re.compile(r"(?i)\b(broken|crash|error|fails?|wrong|bug|does ?n.t work)\b"), "bug"),
    (re.compile(r"(?i)\b(how|why|what|when|which)\b.*\?"), "question"),
    (re.compile(r"(?i)\b(automatic|faster|better|instead|should)\b"), "improvement"),
)


def is_triage(body: dict) -> bool:
    return TRIAGE in _flat(body.get("system"))


def a_decision(body: dict) -> str:
    """The JSON `rouh/triage.read_back` reads, out of the feedback that arrived.

    Deliberately the whole shape, fence and all left off: the module takes the
    first object in the text, and answering with exactly one object is what the
    real model is told to do.
    """
    said = last_user_text(body)
    written = said.split("What they wrote:", 1)[-1]
    written = written.split("Answer with the JSON object", 1)[0].strip()
    first = ""
    for line in written.splitlines():
        if line.strip():
            first = line.strip()
            break
    kind = "feature"
    for pattern, named in TRIAGE_KINDS:
        if pattern.search(written):
            kind = named
            break
    words = [w for w in re.findall(r"[\w'\u0400-\u04ff-]+", first)
             if w.lower() not in TITLE_SKIP][:6]
    title = " ".join(words) if words else "Something they said"
    return json.dumps({
        "kind": kind,
        "title": title,
        "body": ("What they wanted: " + (first or "nothing was written") + "\n\n"
                 "How the solution should work: build the smallest thing that "
                 "gives them that, prove it in a real browser, and say on the "
                 "screen what changed."),
    })


#: The start of what a try's steps are named with (`trials.NAMES`).
STEP_NAMING = "You name the steps of a usability test"


def is_step_naming(body: dict) -> bool:
    return STEP_NAMING in _flat(body.get("system"))


def step_names(body: dict) -> str:
    """A name for every step asked about, made from what the tester did there, so a page can show it:
    "Step 3, on the screen ..., Did: I scroll down more ..." is named "Scroll down more"."""
    said = last_user_text(body)
    names = {}
    for m in re.finditer(r"Step (\d+), on the screen[^\n]*\n(?:.*\n)*?\s*Did: ([^\n]*)", said):
        did = re.sub(r"^(I|I'm|I am)\s+", "", m.group(2).strip()).rstrip(".")
        words = did.split()[:5]
        names[m.group(1)] = (" ".join(words) or "A step").capitalize()
    return json.dumps({"names": names})


#: What only a trial's tester is told (`trials.GUIDANCE`), and the word a test puts in a try's goal
#: for this stand-in to stop every answer the way the real API stopped Opus 5.5's on 1 December 2026:
#: no words, and stop_reason "refusal".
TRIAL_TESTER = "Every thing on it that can be tapped or typed into has a small yellow number"
TESTER_REFUSES = "TESTER-REFUSES"


def is_trial_step(body: dict) -> bool:
    return TRIAL_TESTER in _flat(body.get("system"))


def tester_refuses(body: dict) -> bool:
    return is_trial_step(body) and TESTER_REFUSES in _flat(body.get("system"))


#: The words that open computer use's step prompt (`rouh/computer_use.py` SYSTEM).
COMPUTER_STEP = "You operate one app on the person's Mac for Rouh, one step at a time."


def is_computer_step(body: dict) -> bool:
    return COMPUTER_STEP in _flat(body.get("system"))


#: The words that open computer use's chat check (`rouh/computer_use.py` CHAT_CHECK).
CHAT_CHECK = "You check one thing for Rouh before it types or sends a message in a messaging app"


def is_chat_check(body: dict) -> bool:
    return CHAT_CHECK in _flat(body.get("system"))


def a_chat_check(body: dict) -> str:
    """The open chat's header, as the stand-in Viber's outline names it: the person in the goal."""
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body) if b.get("type") == "text")
    m = re.search(r'StaticText "([^"]+)"', said)
    header = m.group(1).split(" +")[0] if m else ""
    return json.dumps({"header": header, "same": bool(header), "why": "the header names him"})


def a_viber_step(said: str, goal: str) -> str:
    """10 December 2026 as it went in Viber: his first number is not on Viber, so the second; the message
    typed; then Send, an unlabelled button, as a committing step."""
    links = re.findall(r"app\.link .*?: done", said)
    nums = re.findall(r"\+\d{6,}", goal) or ["+359888000111", "+18085550123"]
    message = (re.search(r"[\"“](.+?)[\"”]", goal) or [None, "Can you take the demo for tomorrow?"])[1]
    if re.search(r"app\.commit .*: done", said):
        return json.dumps({"done": True, "answer": f"Sent to Nikola: {message}"})
    if not links:
        return json.dumps({"command": "app.link", "args": {"url": "viber://chat?number=%2B" + nums[0].lstrip("+")},
                           "why": "Open Nikola's chat by his phone number"})
    if len(links) == 1 and len(nums) > 1:
        return json.dumps({"command": "app.link", "args": {"url": "viber://chat?number=%2B" + nums[1].lstrip("+")},
                           "why": f"{nums[0]} is not on Viber, so use his other number"})
    if not re.search(r"app\.set .*: done", said):
        return json.dumps({"command": "app.set", "args": {"target": "0/1", "text": message, "into": "message"},
                           "why": "Type the message into his chat"})
    if "app.commit" in said or "Not sent" in said:
        return json.dumps({"stop": True, "answer": "The message is typed and waits for Send."})
    return json.dumps({"command": "app.commit", "args": {"target": "0/2", "action": "send"}, "why": "Send it to Nikola"})


def a_computer_step(body: dict) -> str:
    """One step of computer use: the whole goal as one vetted TextEdit action, then done. Enough for a
    run to go from its first look through a step on the Mac to its end, as a real model's would. A goal
    in Viber plays the chat instead (`a_viber_step`)."""
    said = " ".join(b.get("text") or "" for b in last_user_blocks(body) if b.get("type") == "text")
    goal = (re.search(r"Goal: (.*)", said) or [None, ""])[1].strip()
    if "Rakuten Viber" in said:
        return a_viber_step(said, goal)
    if re.search(r"app\.script .*: done", said):
        return json.dumps({"done": True, "answer": "A new TextEdit document now says: " + goal})
    return json.dumps({"command": "app.script", "args": {"script": "textedit.new", "fields": {"text": goal}},
                       "why": "one vetted action does it all", "doing": "writing it in TextEdit"})


def a_trial_step(body: dict) -> str:
    """A tester who looks once and is done, so a try goes from its first step to its ending."""
    return json.dumps({
        "step_name": "Looking at the page", "see": "A page.", "mind": "I can see what this is.",
        "new_screen": False, "answers": None, "problems": [], "doing": "I am done.",
        "do": {"action": "done"},
        "ending": {"managed": "yes", "nearly_gave_up": "", "how_it_went": "I looked and I understood it."}})


# --------------------------------------------------------------------------
# Standing in for the model that files a new task into a project.
# --------------------------------------------------------------------------
#
# The third side errand, told apart the same way as the other two: by the first
# words of the system prompt `rouh/filing.py` sends. It answers with one
# project's folder, or with `none`.
#
# And it answers out of what actually arrived, like everything else here. The
# request carries the task and every project as a line of `folder | column |
# name | what belongs in it`, so the words of the task are matched against the
# words of each project's name and description, and the project sharing the
# most of them wins. Nothing matching anything at all is `none`.
#
# That is what makes a browser test of this worth running: a description typed
# into Manage projects really travels to the model and really decides where the
# task lands, rather than a fixture having agreed the answer in advance. Change
# the description and the answer changes with it.

FILING = "You file new work into projects"

#: What a recorded filing request's file name starts with, so it is not read as
#: a turn of conversation either.
FILING_FILE = "filing-"

#: Words too common to be evidence of anything. The same idea as `TITLE_SKIP`
#: and a shorter list, because a description is already only the words somebody
#: chose to write.
FILING_SKIP = frozenset(
    "the a an and or of to for in on at is are be with about it this that my "
    "your our their i we me new task title what was said them they anything "
    "everything something".split())


def is_filing(body: dict) -> bool:
    return FILING in _flat(body.get("system"))


def _filing_words(said: str) -> set:
    return {w.lower() for w in re.findall(r"[\w'\u0400-\u04ff-]{3,}", said or "")
            if w.lower() not in FILING_SKIP}


def a_filing(body: dict) -> str:
    """The folder of the project this work belongs in, or `none`.

    Read out of the one request: the work above "The projects:" and the project
    lines under it. The winner is the project whose name and description share
    the most words with the work, and a tie or no overlap at all is `none` -
    which is the answer `rouh/filing.py` treats as "leave it where it is".
    """
    said = last_user_text(body)
    work, _, rest = said.partition("The projects:")
    work = work.replace("The work:", " ")
    wanted = _filing_words(work)
    best, score, tied = "none", 0, False
    for line in rest.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 4 or "/" not in parts[0]:
            continue
        folder, name, description = parts[0], parts[2], parts[3]
        shared = len(wanted & _filing_words(name + " " + description))
        if shared > score:
            best, score, tied = folder, shared, False
        elif shared == score and shared:
            tied = True
    return "none" if tied or not score else best


# --------------------------------------------------------------------------
# Standing in for the model that says what a run was for.
# --------------------------------------------------------------------------
#
# Told apart by the first words of the system prompt `rouh/runsummary.py`
# sends, and answered out of what arrived: the first line of the brief that is
# words rather than a heading, as one sentence, so a test that sees it on a
# green run's card knows the brief really travelled to the model.

SUMMING = "You say what a piece of work is for"
SUMMARY_FILE = "summary-"


# Which finished jobs of a chat are outdated (`rouh/outdated_runs.py`): the ones whose title says "old".
def is_outdating(body: dict) -> bool:
    return "You decide which finished jobs of a chat are outdated" in _flat(body.get("system"))


def an_outdating(body: dict) -> str:
    said = last_user_text(body)
    titles = dict(re.findall(r'^- id (\S+): "([^"]*)"', said, re.M))
    asked = said.rpartition("Decide on these jobs: ")[2].split(", ")
    return json.dumps({"jobs": [{"job": i.strip(), "outdated": "old" in titles.get(i.strip(), "").lower(),
                                 "why": "A later job took its place."} for i in asked]})


def is_summing(body: dict) -> bool:
    return SUMMING in _flat(body.get("system"))


def a_summary(body: dict) -> str:
    said = last_user_text(body)
    _, _, brief = said.partition("The brief:")
    brief = brief.rsplit("Answer with the one sentence.", 1)[0]
    for line in brief.splitlines():
        if line.strip().startswith("#"):
            continue
        line = line.strip().lstrip(">*- ").strip()
        if len(line) > 3:
            first = re.split(r"(?<=[.!?])\s", line, maxsplit=1)[0].rstrip(".!?")
            return f"Get this done: {first}."
    return "Get the job it was given done."


# --------------------------------------------------------------------------
# Standing in for the phone call brain (`rouh/calls/brain.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its system prompt, and answered the way the call brain's model is
# asked to: short spoken words, with a tool mark when the caller leaves a message or says goodbye. A
# question about where the owner is or lives is turned down. "PHONE SLOW" in the caller's words waits
# past the brain's fallback, so a test can hear the fallback line.

PHONE = "on a phone call. You are speaking, not writing"
PHONE_FILE = "phone-"
PHONE_SLOW_S = 10.0


def is_phone(body: dict) -> bool:
    return PHONE in _flat(body.get("system"))


def a_phone_answer(body: dict) -> str:
    said = last_user_text(body)
    low = said.lower()
    bye = re.search(r"\b(bye|that's all|thats all)\b", low)
    if re.search(r"\b(where|live|address|schedule|afternoon|calendar)\b", low):
        return "Sorry, I can't share that. I can take a message for them, though."
    named = re.search(r"\bthis is (\w+)(?: from ([A-Z][\w ]+?))?[.,]", said)
    name = f"[[name: {named.group(1)}{', ' + named.group(2) if named.group(2) else ''}]] " if named else ""
    if re.search(r"\b(tell|message|let them know|pass)\b", low):
        gist = said.strip()
        return (f"Got it, I'll pass that on. {name}[[message: {gist}]] "
                + ("Thanks for calling. Goodbye. [[end]]" if bye else "Anything else?"))
    if bye:
        return "Thanks for calling. Goodbye. [[end]]"
    return "Sure. What would you like me to pass on?"


# --------------------------------------------------------------------------
# Standing in for the model that titles a reminder.
# --------------------------------------------------------------------------
#
# Told apart by the first words of `reminder_titles.SYSTEM`, and answered out of
# the reminder's own words: "TITLE: words" in them is the title, word for word;
# otherwise "Titled: " and their first five words, links left out, so a test
# that sees it on the Reminders page knows the words really travelled.

TITLING = "You give a reminder a title"
TITLING_FILE = "reminder-title-"


def is_titling(body: dict) -> bool:
    return TITLING in _flat(body.get("system"))


def a_reminder_title(body: dict) -> str:
    said = last_user_text(body)
    _, _, words = said.partition("The words:")
    words = words.rsplit("Answer with the title alone.", 1)[0]
    asked = re.search(r"TITLE:\s*([^.\n]+)", words)
    if asked:
        return asked.group(1).strip()
    kept = [w for w in re.sub(r"\(?https?://\S+", " ", words).split() if w.strip()]
    return "Titled: " + " ".join(kept[:5])


# --------------------------------------------------------------------------
# Standing in for the heartbeat's wake-up check (`heartbeat.wake_check`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of `heartbeat.CHECK_SYSTEM`. It wakes the
# decision unless what it reads says `HEARTBEAT SLEEP` (put it in the
# heartbeat's own words, "Also, in your words", which every beat's note
# carries), and then it lets the beat sleep.

HEARTBEAT_CHECKING = "You are the wake-up check of Rouh's heartbeat."
HEARTBEAT_CHECK_FILE = "heartbeatcheck-"


def is_heartbeat_checking(body: dict) -> bool:
    return HEARTBEAT_CHECKING in _flat(body.get("system"))


def a_heartbeat_check(body: dict) -> str:
    if "HEARTBEAT SLEEP" in last_user_text(body):
        return json.dumps({"wake": False, "why": "The stand-in was told to let this beat sleep."})
    return json.dumps({"wake": True, "why": "The stand-in wakes every beat it is not told about."})


# Automatic recall's second reader (`rouh/synapse/autorecall.py`, `ask`): the same reading as the stand-in
# for OpenAI gives (`fake_openai.recall_pick`), so the two companies agree unless a test says otherwise.
RECALL_PICK = "You read one message ‹owner› sent to Rouh, ‹his› assistant"
RECALL_PICK_FILE = "recallpick-"
#: `HAIKUSLOW` in the message makes this reader take `RECALL_SLOW_S` seconds, as `PICKSLOW` makes OpenAI's take
#: three, so both readers can be slower than the 2 s they were once cut off at.
RECALL_SLOW = "HAIKUSLOW"
RECALL_SLOW_S = 4.0


def is_recall_pick(body: dict) -> bool:
    return says(RECALL_PICK, _flat(body.get("system")))


def a_recall_pick(body: dict) -> str:
    from . import fake_openai

    system = body.get("system")
    lines = system if isinstance(system, str) else "\n".join(
        b.get("text") or "" for b in system or [] if isinstance(b, dict))
    content = (body.get("messages") or [{}])[-1].get("content")
    words = content if isinstance(content, str) else "\n".join(
        b.get("text") or "" for b in content or [] if isinstance(b, dict))
    return json.dumps(fake_openai.recall_pick(lines, words))


# --------------------------------------------------------------------------
# Standing in for the Control Room's naming pass (`rouh/controlroom.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`controlroom.SYSTEM`). It
# answers from the cards it was given, so a world sees its own subjects come
# back: a topic card is named "<its subject> (stand-in)", or keeps the name it
# had; a card with no side is put on "work"; every card gets a headline that
# says it is the stand-in's and its number of tasks as its one key number. A
# line `CLUSTERS SHAPED {...}` anywhere in what it was given is the answer,
# word for word.

CLUSTER_NAMING = "You name the cards on the Control Room's map of what ‹owner› is working on."
CLUSTER_FILE = "clusters-"


def is_cluster_naming(body: dict) -> bool:
    return says(CLUSTER_NAMING, _flat(body.get("system")))


def a_cluster_naming(body: dict) -> str:
    said = last_user_text(body)
    shaped = re.search(r"CLUSTERS SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1)
    try:
        asked = json.loads(said[said.index("{"):])
    except ValueError:
        return json.dumps({"cards": []})
    out = []
    for card in asked.get("cards") or []:
        tasks = card.get("tasks") or []
        subject = str(card.get("subject") or "").split(": ", 1)[-1]
        name = card.get("name_it_had") or f"{subject} (stand-in)"
        got = {"key": card.get("key"), "headline": f"Stand-in headline for {subject}",
               "numbers": [{"n": str(len(tasks)), "l": "tasks in it"}] if tasks else []}
        if card.get("kind") == "topic":
            got["name"] = name
        if card.get("side") == "unknown":
            got["side"] = "work"
        out.append(got)
    return json.dumps({"cards": out}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the model that rewrites a step of a goal (`goals.revise`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its system prompt, and answered out of what
# arrived: the step as it stood, with whatever the person had typed into it,
# and what they asked for. The ask is put at the front of the step's "how", so
# a test sees that both its typed words and its ask really travelled.
# "TITLE: words" in the ask renames the step as well.

REVISING = "You rewrite one step of a plan"
REVISE_FILE = "revise-"


def is_revising(body: dict) -> bool:
    return REVISING in _flat(body.get("system"))


def a_revision(body: dict) -> str:
    said = last_user_text(body)
    stands, _, ask = said.partition("What the person wants changed, in their words:")
    ask = " ".join(ask.split())
    found = re.search(r"\{.*\}", stands, re.S)
    try:
        step = json.loads(found.group(0)) if found else {}
    except ValueError:
        step = {}
    renamed = re.search(r"TITLE:\s*(.+?)(?:\.|$)", ask)
    if renamed:
        step["title"] = renamed.group(1).strip()
        ask = (ask[:renamed.start()] + ask[renamed.end():]).strip()
    if ask:
        step["how"] = ("As you asked: " + ask.rstrip(".") + ". "
                       + (step.get("how") or "")).strip()
    return json.dumps(step, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the model that splits a goal's plan into streams
# (`goals.split`).
# --------------------------------------------------------------------------
#
# Told apart the same way, and answered out of the steps that arrived, a line
# each as `id | who | title`: a stream ends at each step that is not Rouh's,
# and is named for the step it ends at. "NOSPLIT" anywhere in the plan answers
# with words instead, so a test sees the guess taken in its place.
#
# With what the person asked (`goals.SPLIT_ASK`), it is the streams as they
# are now, changed as asked in two words it understands: "REVERSE" turns the
# order of the streams around, and "ONE" puts every step in one stream
# called Everything. Anything else hands them back as they were.

SPLITTING = "You split the steps of a plan into streams"
SPLIT_FILE = "split-"


def is_splitting(body: dict) -> bool:
    return SPLITTING in _flat(body.get("system"))


def a_split(body: dict) -> str:
    said = last_user_text(body)
    if "NOSPLIT" in said:
        return "I cannot split that."
    _, asked, rest = said.partition("What the person asked:")
    if asked:
        _, _, now = said.partition("as name: step ids in order:")
        now = now.partition("What the person asked:")[0]
        streams = []
        for line in now.strip().splitlines():
            name, _, ids = line.rpartition(":")
            if name:
                streams.append({"name": name.strip(),
                                "steps": [i.strip() for i in ids.split(",") if i.strip()]})
        if "REVERSE" in rest:
            streams.reverse()
        elif "ONE" in rest:
            streams = [{"name": "Everything",
                        "steps": [i for one in streams for i in one["steps"]]}]
        return json.dumps({"streams": streams}, ensure_ascii=False)
    _, _, lines = said.partition("as id | who | title:")
    lines = lines.partition("The streams as they are now")[0]
    streams, current = [], []
    for line in lines.strip().splitlines():
        parts = [p.strip() for p in line.split("|", 2)]
        if len(parts) != 3:
            continue
        current.append(parts[0])
        if parts[1] != "rouh":
            streams.append({"name": " ".join(parts[2].split()[:3]), "steps": current})
            current = []
    if current:
        streams.append({"name": "Rouh's own", "steps": current})
    return json.dumps({"streams": streams}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the three questions the morning brief asks (`morning_brief.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of their system prompts. The world news is
# answered by picking the last three stories of the feed, most significant
# last one first, so a test can see on screen that a pick was made rather than
# the feed's own first three shown. The AI news is answered out of the
# transcripts that arrived: an item per video, its headline "Video n:" and the
# first words said in it, and a video split in two when there are too few to
# make three items. BRIEFFAIL anywhere in a transcript answers with no object.
# Today in history is answered with what was found for the reader's own topics
# first, then the last things listed, so a pick shows as other than Wikipedia's own.

BRIEF_WORLD = "You pick the world news for a morning brief."
BRIEF_AI = "You write the AI news for a morning brief."
BRIEF_HISTORY = "You pick today in history for a morning brief."
#: What waits on the person in Slack (`rouh/slack_brief.py`): a place waits when what is not
#: answered in it asks a question, and what it asks is its last question's first eight words.
BRIEF_SLACK = "You read Slack for a morning brief."
BRIEF_FILE = "brief-"


def is_briefing(body: dict) -> bool:
    system = _flat(body.get("system"))
    return (BRIEF_WORLD in system or BRIEF_AI in system or BRIEF_HISTORY in system
            or BRIEF_SLACK in system)


def a_slack_reading(said: str) -> str:
    waiting = []
    for number, text in zip(*[iter(re.split(r"(?m)^=== (\d+): ", said)[1:])] * 2):
        unanswered = partition(text.partition("Not answered:")[2], "‹owner› said later")[0]
        asks = [line.split(": ", 1)[1] for line in unanswered.strip().splitlines()
                if ": " in line and "?" in line.split(": ", 1)[1]]
        if asks:
            waiting.append({"n": int(number), "what": " ".join(asks[-1].split()[:8])})
    return json.dumps({"waiting": waiting}, ensure_ascii=False)


def a_history_pick(said: str) -> str:
    """Today in history for the reader's topics: everything found for a topic of
    their own, under that topic, then the last things listed, under the first
    topic, five in all. NOTHING FITS as a topic picks none."""
    topics = [line[2:].strip() for line in said.partition("=== The reader's topics")[2].splitlines()
              if line.startswith("- ")]
    if not topics or "NOTHING FITS" in topics:
        return json.dumps({"picked": []})
    rows = re.findall(r"(?m)^(\d+)\. [^\[\n]*\[([^\]]*)\]", said)
    picked = [{"n": int(n), "topic": kind[len("found for "):]} for n, kind in rows
              if kind.startswith("found for ")][:5]
    for n, _ in reversed(rows):
        if len(picked) >= 5:
            break
        if all(one["n"] != int(n) for one in picked):
            picked.append({"n": int(n), "topic": topics[0]})
    return json.dumps({"picked": picked}, ensure_ascii=False)


def a_brief_part(body: dict) -> str:
    said = last_user_text(body)
    if BRIEF_SLACK in _flat(body.get("system")):
        return a_slack_reading(said)
    if BRIEF_WORLD in _flat(body.get("system")):
        count = len(re.findall(r"(?m)^\d+\. ", said))
        return json.dumps({"picked": [n for n in range(count, max(0, count - 3), -1)]})
    if BRIEF_HISTORY in _flat(body.get("system")):
        return a_history_pick(said)
    if "BRIEFFAIL" in said:
        return "I could not make anything of these."
    videos = re.split(r"(?m)^=== Video (\d+): ", said)[1:]
    items = []
    for number, text in zip(videos[0::2], videos[1::2]):
        heading, _, spoken = text.partition("\n")
        words = spoken.split()
        halves = [words] if len(videos) // 2 >= 3 else [words[:len(words) // 2],
                                                         words[len(words) // 2:]]
        for part in halves:
            items.append({"headline": f"Video {number}: " + " ".join(part[:8]),
                          "summary": " ".join(part[8:40]) or heading.strip(),
                          "video": int(number)})
    return json.dumps({"items": items[:5]}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the reading of a new trip (`rouh/travel_told.py`).
# --------------------------------------------------------------------------
#
# Out of what arrived: the first place of a short list that is named, or else the word after "to" or "in"; the days
# written as 12 March 2027; "3 nights"; and each "buy" or "check in" as something to do. A picture alone is a booking
# for Porto. NOT READABLE in the words answers with nothing that can be read.

NEW_TRIP = "Somebody is making a new trip in their packing app"
NEW_TRIP_FILE = "new-trip-"
NEW_TRIP_MONTHS = ("january february march april may june july august september october november december").split()


def is_new_trip(body: dict) -> bool:
    return NEW_TRIP in _flat(body.get("system"))


def a_new_trip(body: dict) -> str:
    said = last_user_text(body)
    given = said.partition("<given>")[2].partition("</given>")[0].strip()
    if "NOT READABLE" in given:
        return "I could not make anything of it."
    if not given:
        given = "To Porto, 15 April 2027 to 20 April 2027. Check in online the day before."
    named = re.search(r"\b(Lisbon|Porto|Vienna|Athens|Zermatt|Oslo|Rome)\b", given) or re.search(r"\b(?:[Tt]o|[Ii]n) ([A-Z][a-z]+)", given)
    days = [f"{y}-{NEW_TRIP_MONTHS.index(m.lower()) + 1:02d}-{int(d):02d}" for d, m, y in
            re.findall(r"(\d{1,2}) (" + "|".join(NEW_TRIP_MONTHS) + r") (\d{4})", given, re.I)]
    nights = re.search(r"(\d+) nights?", given)
    todo = [x[0].upper() + x[1:].strip() for x in re.findall(r"(?i)\b((?:buy|check in) [^.\n,]+)", given)]
    snow = bool(re.search(r"(?i)zermatt|ski|snow", given))
    groups = re.findall(r"(?m)^- ([^:\n]+):", said.partition("groups of their packing list:")[2].partition("What is on every trip")[0])
    fits = [g for g in groups if re.search(r"(?i)cold|ski|winter" if snow else r"(?i)city|abroad", g)]
    return json.dumps({"place": named[1] if named else "", "map": named[1] if named else "", "start": days[0] if days else "",
                       "end": days[1] if len(days) > 1 else "", "nights": int(nights[1]) if nights else None,
                       "low": -8 if snow else 10, "high": 1 if snow else 18, "sky": "snow" if snow else "sun",
                       "scene": "snow" if snow else "city", "groups": fits, "todo": todo, "like": 0})


# --------------------------------------------------------------------------
# The one table of errands.
# --------------------------------------------------------------------------

class Errand(NamedTuple):
    """One errand: whether a request is it, what its recorded file's name starts with, its answer in
    words (None when it answers with a tool call), and the seconds it takes first, if it takes any."""
    is_it: Callable[[dict], bool]
    lead: str
    answer: Callable[[dict], str] | None
    wait: Callable[[dict], float] | None = None


def _phone_wait(body: dict) -> float:
    return PHONE_SLOW_S if "PHONE SLOW" in last_user_text(body) else 0


def _recall_wait(body: dict) -> float:
    """A reading that is late, past the old 2 s limit (`autorecall.ask`)."""
    late = RECALL_SLOW in json.dumps(body.get("messages") or []).split("THE MESSAGE:")[-1]
    return RECALL_SLOW_S if late else 0


def _define_wait(body: dict) -> float:
    return DEFINE_WAIT_S


def _defined(body: dict) -> str:
    """Define's answer, but for a request that is cluster naming as well: it is recorded as Define's and
    answered as cluster naming."""
    return a_cluster_naming(body) if is_cluster_naming(body) else a_definition(body)


# --------------------------------------------------------------------------
# Standing in for any other structured answer: memory's readings (`rouh/synapse/ai.py`).
# --------------------------------------------------------------------------
#
# Since 28 December 2026 memory asks Haiku first. A request for JSON in a shape that is no errand above is
# answered as the stand-in for OpenAI answers one (`fake_openai_answers.shaped_answer`): the shape with
# nothing found in the words. In plain words it was no answer, so every reading of memory failed here.

SHAPED_FILE = "shaped-"
#: How a schema too large for the API to hold is said in the instructions instead (`ai._with_schema`).
SHAPE_IN_WORDS = "held to this JSON schema:\n"


def asked_shape(body: dict) -> dict | None:
    """The JSON schema the answer was asked to be in, or None."""
    fmt = (body.get("output_config") or {}).get("format") or {}
    if fmt.get("type") == "json_schema":
        return fmt.get("schema") or {}
    system = body.get("system") or ""
    if not isinstance(system, str):
        system = "".join(b.get("text") or "" for b in system if isinstance(b, dict))
    if SHAPE_IN_WORDS not in system:
        return None
    return json.loads(system.rsplit(SHAPE_IN_WORDS, 1)[1])


def is_shaped(body: dict) -> bool:
    return asked_shape(body) is not None


def nothing_found(schema: dict):
    """The smallest value a schema takes: its strings and lists empty, its choices at their first."""
    if schema.get("enum"):
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object":
        return {key: nothing_found(one) for key, one in (schema.get("properties") or {}).items()}
    return {"string": "", "array": [], "boolean": False, "integer": 0, "number": 0}.get(kind)


def a_shaped_answer(body: dict) -> str:
    return json.dumps(nothing_found(asked_shape(body) or {}))


#: Every errand, in the order they are asked. The first that matches gives the recorded request its
#: name and the reply its words, so the order is behaviour.
ERRANDS = (
    Errand(is_naming, TITLE_FILE, a_title),                                  # `rouh/chats.py`
    Errand(is_triage, TRIAGE_FILE, a_decision),                              # `rouh/triage.py`
    Errand(is_step_naming, "step-names-", step_names),                       # `trials.NAMES`
    Errand(is_trial_step, "trial-step-", a_trial_step),                      # `trials.GUIDANCE`
    Errand(is_computer_step, "computer-step-", a_computer_step),             # `rouh/computer_use.py`
    Errand(is_chat_check, "chat-check-", a_chat_check),                      # `rouh/computer_use.py`
    Errand(is_filing, FILING_FILE, a_filing),                                # `rouh/filing.py`
    Errand(is_space_work, "space-work-", a_space_plan),                      # `rouh/link/worker.py`
    Errand(is_page_work, "page-work-", a_page_plan),                         # `rouh/link/pagework.py`
    Errand(fake_code_adapt.matches, "code-adapt-", fake_code_adapt.answer),  # a released change adapted
    # A pass over a page's comments answers every thread in one `answer_comments` call
    # (`rouh/commentpass.py`), which `fake_model.build_app` makes, so it has no words of its own.
    Errand(is_comment_pass, PASS_FILE, None),
    Errand(is_revising, REVISE_FILE, a_revision),                            # `goals.revise`
    Errand(is_splitting, SPLIT_FILE, a_split),                               # `goals.split`
    Errand(is_briefing, BRIEF_FILE, a_brief_part),                           # the morning brief's picks
    Errand(is_summing, SUMMARY_FILE, a_summary),                             # `rouh/runsummary.py`
    Errand(is_outdating, "outdated-", an_outdating),                         # `rouh/outdated_runs.py`
    Errand(is_titling, TITLING_FILE, a_reminder_title),                      # `rouh/reminder_titles.py`
    Errand(is_phone, PHONE_FILE, a_phone_answer, _phone_wait),               # `rouh/calls/brain.py`
    Errand(is_heartbeat_checking, HEARTBEAT_CHECK_FILE, a_heartbeat_check),  # `heartbeat.wake_check`
    Errand(is_meeting_briefing, MEETING_BRIEF_FILE, a_meeting_brief),        # `rouh/meeting_brief.py`
    Errand(is_meeting_slack, MEETING_SLACK_FILE, a_meeting_slack),           # `rouh/meeting_slack.py`
    Errand(is_meeting_next, MEETING_NEXT_FILE, a_meeting_next),              # `rouh/meeting_next.py`
    Errand(is_answered, ANSWERED_FILE, an_answered),                         # `rouh/answered_in_chat.py`
    Errand(is_gate, GATE_FILE, a_gate),                                      # `rouh/decision_gate.py`
    Errand(is_job_request, JOB_REQUEST_FILE, a_job_request),                 # `rouh/job_gateway.py`
    Errand(is_action_read, ACTION_READ_FILE, an_action_read),                # `rouh/actions.py`
    Errand(is_action_ask, ACTION_ASK_FILE, an_action_answer),                # `rouh/actions.py`
    Errand(is_slack_promises, SLACK_PROMISES_FILE, a_slack_promises),        # `rouh/slack_promises.py`
    Errand(is_slack_decisions, SLACK_DECISIONS_FILE, a_slack_decisions),     # `rouh/slack_tasks.py`
    Errand(is_sources, SOURCES_FILE, a_sources),                             # `rouh/source_check.py`
    Errand(is_gene_question, GENE_ASK_FILE, a_gene_answer),                  # `rouh/gene_questions.py`
    Errand(is_page_listen, PAGE_LISTEN_FILE, a_narration),                   # `rouh/page_listen.py`
    Errand(is_picture_prompt, PICTURE_PROMPT_FILE, a_picture_prompt),        # `imaging.with_conversation`
    Errand(is_contact_picture, CONTACT_PICTURE_FILE, a_contact_picture),     # `rouh/contact_picture.py`
    Errand(is_gene_log, GENE_LOG_FILE, a_gene_log_answer),                   # `rouh/genelog.py`
    Errand(is_meeting_pick, MEETING_PICK_FILE, a_meeting_pick),              # `meeting_people.read_with_model`
    Errand(is_recall_pick, RECALL_PICK_FILE, a_recall_pick, _recall_wait),   # `rouh/synapse/autorecall.py`
    Errand(is_defining, DEFINE_FILE, _defined, _define_wait),                # `rouh/definitions.py`
    Errand(is_cluster_naming, CLUSTER_FILE, a_cluster_naming),               # `rouh/controlroom.py`
    Errand(is_new_trip, NEW_TRIP_FILE, a_new_trip),                          # `rouh/travel_told.py`
    Errand(is_shaped, SHAPED_FILE, a_shaped_answer),                         # last: any other JSON asked for
)


def errands_in(body: dict) -> list[Errand]:
    """Every errand this request is, in the table's order. None for a turn of a conversation."""
    return [errand for errand in ERRANDS if errand.is_it(body)]
