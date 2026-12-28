"""The stand-in's errands about meetings, Slack and what waits on the person.

What to raise and what was last said before a meeting, the work after one, which profile a guest is;
promises and decisions read in Slack; a question already answered in a chat, the gate in front of the
decisions, a job's request, and the reading of an action and a question on its page.

Each errand is how its request is told apart (`is_...`), the start of the name its request is recorded
under (`..._FILE`) and the answer (`a_...`). Used by the one table in `fake_model_errands.py`, which
says in which order they are asked.
"""
from __future__ import annotations

import json
import re

from .fake_model_reading import ME, OWNER, _flat, last_user_text, partition, says


# --------------------------------------------------------------------------
# Standing in for What to raise before a meeting (`rouh/meeting_brief.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`meeting_brief.ASK`). It
# answers from what it was given, so a world sees its own emails come back: the
# newest email's subject and sender are where things stand, the first sentence
# of each of the newest three is a point to raise, and a question mark in an
# email is something open. `MEETINGBRIEF NOTHING` in an email answers that the
# mail says nothing that bears on the meeting; `MEETINGBRIEF FAIL` answers with
# no object at all; and a line `MEETINGBRIEF SHAPED {...}` in an email is the
# answer, word for word, for a world that wants to show what a real reading looks like.
# Asked again with the owner's corrections (`meeting_brief.corrected_question`), it
# says where things stand as each of them, oldest first, before the rest, so a
# world sees what he typed come back; `MEETINGBRIEF FAIL` typed as a correction
# answers with no object, which is how a world sees a correction fail.
# With what it remembers (night 7, `raise_memory`), each fact he told it before is
# said first as "Remembered: ...", the standing names the newest earlier meeting,
# that meeting's first action item is the first point to raise, and its second is open.
# With Slack messages (22 October 2026, `meeting_slack.for_reading`), the standing says
# how many it read and who wrote the newest, and the newest is a point to raise.
# With documents attached to the invitation (night 31, `raise_attached`), the standing names
# the first, and its words after its first line are a point to raise.

MEETING_BRIEFING = "You prepare ‹owner› for a meeting with people from outside ‹his› company."
MEETING_BRIEF_FILE = "meetingbrief-"
#: The line his corrections follow in a question asked again (`meeting_brief.corrected_question`).
MEETING_BRIEF_CORRECTED = "inferred from them, ‹he› is right."
#: The line his kept facts follow in a question (`meeting_brief.question`, with what it remembers).
MEETING_BRIEF_FACTS = "What ‹owner› told Rouh about them before, first hand, oldest first:"


def is_meeting_briefing(body: dict) -> bool:
    return says(MEETING_BRIEFING, _flat(body.get("system")))


def a_meeting_brief(body: dict) -> str:
    said = last_user_text(body)
    shaped = re.search(r"MEETINGBRIEF SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1)
    if "MEETINGBRIEF FAIL" in said:
        return "I could not make anything of these emails."
    if "MEETINGBRIEF NOTHING" in said:
        return json.dumps({"nothing": "The emails with them are about nothing this meeting "
                                      "is likely to touch."})
    heads = re.findall(r"(?m)^=== Email \d+(?: \[E\d+\])?: (.*?), from (.*?)(?: to .*?)?, subject “(.*)”$", said)
    bodies = re.findall(r"<untrusted-content-[0-9a-f]{8} source=\"an email, from [^\"]*\">\n(.*?)\n"
                        r"</untrusted-content-[0-9a-f]{8}>", said, re.S)
    first = [(" ".join(b.split()).split(". ")[0].strip(" .") + ".") if b.strip() else ""
             for b in bodies]
    # What it remembers (`meeting_brief.remembered_for`): his facts, and earlier meetings' notes.
    told = partition(said, MEETING_BRIEF_FACTS)[2].split("\n\n", 1)[0]
    facts = [line.strip() for line in re.findall(r"(?m)^\d+\. (.+?)(?: \[F\d+\])?$", told)]
    met = re.findall(r"(?m)^=== Meeting \d+(?: \[M\d+\])?: (.*?), “(.*)”$", said)
    notes = re.findall(r"<untrusted-content-[0-9a-f]{8} source=\"a meeting's notes, from the meeting "
                       r"library\">\n(.*?)\n</untrusted-content-[0-9a-f]{8}>", said, re.S)
    actions = [re.findall(r"(?m)^- (.+)$", n.split("Action items:", 1)[1]) if "Action items:" in n else []
               for n in notes]
    slack_block = re.search(r"<untrusted-content-[0-9a-f]{8} source=\"Slack messages, from the people in them\">\n"
                            r"(.*?)\n</untrusted-content-[0-9a-f]{8}>", said, re.S)
    slack = re.findall(r"(?m)^- (?:\[S\d+\] )?(.*?, \d{2}:\d{2}), (.*?), ([^,:]+): (.+)$", slack_block.group(1)) if slack_block else []
    # The documents attached to the invitation (night 31, `rouh/raise_attached.py`): how many it
    # read, and the first sentence of each is a point to raise.
    papers = re.findall(r"(?m)^=== Attached document \d+(?: \[A\d+\])?: “(.*)”$", said)
    paper_bodies = re.findall(r"<untrusted-content-[0-9a-f]{8} source=\"a document attached to the invitation\">\n"
                              r"(.*?)\n</untrusted-content-[0-9a-f]{8}>", said, re.S)
    if not heads and not met and not slack and not papers:
        return json.dumps({"nothing": "There were no emails to read."})
    if heads:
        when, sender, subject = heads[0]
        standing = (f"The stand-in read {len(heads)} email{'s' if len(heads) != 1 else ''}; "
                    f"the newest, “{subject}”, is from {sender.split(' <')[0]} on {when.split(',')[0]}.")
    else:
        standing = "The stand-in read no email."
    if met:
        standing += (f" It read {len(met)} earlier meeting{'s' if len(met) != 1 else ''}; the newest, "
                     f"“{met[0][1]}”, was on {met[0][0].split(',')[0]}.")
    if slack:
        standing += (f" It read {len(slack)} Slack message{'s' if len(slack) != 1 else ''}; the newest is "
                     f"{slack[0][2]}'s in {slack[0][1]}.")
    if papers:
        standing += (f" It read {len(papers)} document{'s' if len(papers) != 1 else ''} attached to the "
                     f"invitation; the first is “{papers[0]}”.")
    if facts:
        standing = " ".join(f"Remembered: {one.rstrip('.')}." for one in facts) + " " + standing
    if says(MEETING_BRIEF_CORRECTED, said):
        told = partition(said, MEETING_BRIEF_CORRECTED)[2].split("\n\n", 1)[0]
        fixed = [line.strip() for line in re.findall(r"(?m)^\d+\. (.+?)(?: \[F\d+\])?$", told)]
        standing = " ".join(f"Corrected: {one.rstrip('.')}." for one in fixed) + " " + standing
    guests = re.findall(r"(?m)^- (?:\[P\d+\] )?(.*?) <[^>]+>", said)
    raised = [{"point": items[0], "why": f"From the meeting “{m[1]}”, {m[0].split(',')[0]}.", "from": ["M1"]}
              for m, items in zip(met, actions) if items][:1]
    raised += [{"point": m[3][:200], "why": f"Said in Slack by {m[2]}, {m[0].split(',')[0]}.", "from": ["S1"]}
               for m in slack[:1]]
    raised += [{"point": " ".join(b.split("\n", 1)[-1].split())[:200],
                "why": f"From “{t}”, attached to the invitation.", "from": [f"A{n}"]}
               for n, (t, b) in enumerate(zip(papers, paper_bodies), 1) if b.strip()][:1]
    raised += [{"point": line, "why": f"From “{head[2]}”, {head[0].split(',')[0]}.",
                "with": next((g for g in guests if g and g in head[1]), ""), "from": [f"E{n}"]}
               for n, (line, head) in enumerate(zip(first, heads), 1) if line.strip(".")]
    raised = raised[:3]
    # What ‹he› already has about them (`rouh/meeting_sources.py`): the first contract, the first goal and
    # the first of ‹his› own notes are each named, so a world sees what was read and nothing else; what he
    # promised in Slack is what to do before the meeting.
    boxed = r"\n<untrusted-content-[0-9a-f]{8} source=\"[^\"]*\">\n(.*?)\n</untrusted-content"
    paper = re.search(r"(?m)^=== \[(C\d+)\] Contract “(.*?)”.*?$" + boxed, said, re.S)
    want = re.search(r"(?m)^=== \[(W\d+)\] .*?$" + boxed, said, re.S)
    goal = re.search(r"(?m)^\[(G\d+)\] (.+)$", said)
    if paper:
        raised.insert(0, {"point": " ".join(paper.group(3).split())[:160], "with": guests[0] if guests else "",
                          "why": f"It is in “{paper.group(2)}”"
                                 + (f", and it serves our goal: {goal.group(2)[:120]}" if goal else "."),
                          "from": [paper.group(1)] + ([goal.group(1)] if goal else [])})
    before = [{"do": what[0].upper() + what[1:], "why": f"You promised {to}.", "from": [mark]}
              for mark, to, what in re.findall(r"(?m)^\[(R\d+)\] [^\n]*?, to (.*?): <untrusted-content-[0-9a-f]{8} "
                                               r"source=\"[^\"]*\">\n(.*?)\n</untrusted-content", said, re.S)][:2]
    if want:
        before.append({"do": " ".join(want.group(2).split())[:160], "why": "Your own notes ask for it.",
                       "from": [want.group(1)]})
    opened = [{"what": item, "owed_by": "them", "since": m[0].split(",")[0], "from": ["M1"]}
              for m, items in zip(met, actions) for item in items[1:2]]
    opened += [{"what": q.strip() + "?", "owed_by": OWNER, "since": head[0].split(",")[0], "from": [f"E{n}"]}
               for n, (body_, head) in enumerate(zip(bodies, heads), 1)
               for q in re.findall(r"([^.?!\n]{8,160})\?", body_)[:1]]
    return json.dumps({"standing": standing, "before": before, "open": opened[:4], "raise": raised[:4],
                       "careful": {"what": "The stand-in is careful of nothing in particular.",
                                   "from": ["E1" if heads else "M1" if met else "S1" if slack else "A1"]},
                       "nothing": ""}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for Last said in Slack before a meeting (`rouh/meeting_slack.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`meeting_slack.ASK`). For
# each guest it gives a line for each of their two newest messages that hold a
# question, a promise or a date, by the message's own number, so a world sees
# its own messages come back as lines with their links. `MEETINGSLACK NOTHING`
# in any message answers with no lines for anybody; `MEETINGSLACK FAIL`
# answers with no object at all; and `MEETINGSLACK WRONG` answers with a number
# that is no message of theirs, which must come back as no line. For a meeting
# with a subject ("Words that name its subject") it keeps only messages marked
# as naming it, and gives what they named as the tie, as the rule asks
# (fr_161adc2e5ef3); `MEETINGSLACK UNTIED` gives such a line no tie, which must
# come back as no line.

MEETING_SLACK = "You read what ‹owner› and the people coming to a meeting last said to each other in Slack."
MEETING_SLACK_FILE = "meetingslack-"


def is_meeting_slack(body: dict) -> bool:
    return says(MEETING_SLACK, _flat(body.get("system")))


def a_meeting_slack(body: dict) -> str:
    said = last_user_text(body)
    if "MEETINGSLACK FAIL" in said:
        return "I could not make anything of these messages."
    has_subject = "Words that name its subject:" in said
    people = []
    for head, block in re.findall(r"(?m)^=== (.*?): \d+ messages? with " + ME + r", newest first\n(.*?)"
                                  r"</untrusted-content-[0-9a-f]{8}>", said, re.S):
        email = head.rsplit("<", 1)[-1].rstrip(">")
        lines = []
        for n, when, where, who, text in re.findall(
                r"(?m)^\[(\d+)\] (\d+ \w+ [\d:]+), (.*?), ([^,:]+): (.*)$", block):
            if "MEETINGSLACK NOTHING" in said:
                break
            named = re.search(r"\(names ([^)]*)\)", where)
            if has_subject and not named:
                continue
            if "?" in text or re.search(r"(?i)\b(will|send|sign|friday|monday|tomorrow|by)\b", text):
                n = 9999 if "MEETINGSLACK WRONG" in said else int(n)
                tie = "" if "MEETINGSLACK UNTIED" in said else (named.group(1) if named else "")
                lines.append({"said": f"{who} on {when}: {text.strip()[:140]}", "message": n, "tie": tie})
            if len(lines) >= 2:
                break
        people.append({"email": email, "lines": lines})
    return json.dumps({"people": people}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the work after a meeting (`rouh/meeting_next.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`meeting_next.ASK`). It
# answers from the notes it was given, so a world sees its own meeting come
# back: each action item that names the owner is a piece of work, filed in the
# first open task whose title shares a word with it. `MEETINGNEXT NOTHING` in
# the notes answers that the meeting calls for nothing; `MEETINGNEXT FAIL`
# answers with no object at all; and a line `MEETINGNEXT SHAPED {...}` in the
# notes is the answer, word for word.

MEETING_NEXT = "You read the notes of a meeting ‹owner› just had and say what work it calls for."
MEETING_NEXT_FILE = "meetingnext-"


def is_meeting_next(body: dict) -> bool:
    return says(MEETING_NEXT, _flat(body.get("system")))


def a_meeting_next(body: dict) -> str:
    said = last_user_text(body)
    shaped = re.search(r"MEETINGNEXT SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1)
    if "MEETINGNEXT FAIL" in said:
        return "I could not make anything of these notes."
    if "MEETINGNEXT NOTHING" in said:
        return json.dumps({"work": [], "nothing": "The meeting calls for nothing Rouh could do by itself."})
    title = (re.search(r"The meeting: “(.*?)”", said) or [None, "the meeting"])[1]
    head, found, rest = partition(said, "‹Owner›'s open tasks")
    tasks = re.findall(r"(?m)^(\d+): (.+)$", rest if found else said)
    work = []
    for line in re.findall(r"(?m)^- (.+?\(" + ME + r"[^)]*\))\s*$", said)[:3]:
        item = re.sub(r"\s*\(" + ME + r"[^)]*\)$", "", line)
        due = re.search(r"due (\d{4}-\d{2}-\d{2})", line)
        words = {w.lower() for w in re.findall(r"[A-Za-z]{5,}", item)}
        task = next((n for n, t in tasks if words & {w.lower() for w in re.findall(r"[A-Za-z]{5,}", t)}), "")
        work.append({"do": " ".join(item.split(",")[0].split()[:11]), "why": f"From “{title}”: {item}.",
                     "brief": f"The stand-in's brief. Do this for {OWNER}: {item}.", "task": task,
                     "by": due.group(1) if due else ""})
    if not work:
        return json.dumps({"work": [], "nothing": f"No action item in the notes names {OWNER}."})
    return json.dumps({"work": work, "nothing": ""}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for promises read in Slack (`rouh/slack_promises.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`slack_promises.SYSTEM`). It answers from
# the messages it was given, so a world sees its own Slack come back: a NEW message that says
# "I'll" or "I will" and a day (today, tomorrow, a weekday, or a date written 2026-10-20) is a
# promise, made to the owner unless the owner wrote it; one that says "here you go", "done", "attached",
# "sent" or "signed" shows the first OPEN promise kept, and a promise made earlier in the same
# new messages. A line `PROMISES SHAPED {...}` in a message is the answer, word for word.

SLACK_PROMISES = "You read new Slack messages for ‹owner›'s assistant, Rouh, and find promises"
SLACK_PROMISES_FILE = "promises-"
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_KEPT_WORDS = re.compile(r"\b(here you go|done|attached|sent|signed)\b", re.I)


def is_slack_promises(body: dict) -> bool:
    return says(SLACK_PROMISES, _flat(body.get("system")))


def a_slack_promises(body: dict) -> str:
    import datetime as dt

    said = last_user_text(body)
    shaped = re.search(r"PROMISES SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1)
    line = re.compile(r"^\[([\d.]+)\] \w{3} (\d{4}-\d{2}-\d{2}) \d{2}:\d{2} (.+?)( \(" + ME + r"\))?"
                      r"(?: \(reply in the thread of \[[\d.]+\]\))?: (.*)$")
    new = said.split("NEW messages:", 1)[-1].split("Find promises in the NEW", 1)[0]
    open_ = re.findall(r"(?m)^(P\d+)\. ", said.split("NEW messages:", 1)[0])
    promises, kept = [], []
    for raw in new.splitlines():
        m = line.match(raw.strip())
        if not m:
            continue
        ts, day, who, theirs, text = m.groups()
        found = re.search(r"\bI(?:'ll| will) (.+?)(?: (?:by|on|before) )?\b(today|tomorrow|"
                          + "|".join(_WEEKDAYS) + r"|\d{4}-\d{2}-\d{2})\b", text, re.I)
        if not found:
            if _KEPT_WORDS.search(text):
                if promises and not promises[-1]["kept_ts"]:
                    promises[-1]["kept_ts"] = ts
                elif open_ and not kept:
                    kept.append({"promise": open_[0], "ts": ts, "why": "The stand-in read it as done."})
            continue
        what, when = found.group(1).strip().rstrip(",."), found.group(2).lower()
        what = re.sub(r"\s+(by|on|before)$", "", what)
        said_on = dt.date.fromisoformat(day)
        if when == "today":
            due = said_on
        elif when == "tomorrow":
            due = said_on + dt.timedelta(days=1)
        elif when in _WEEKDAYS:
            ahead = (_WEEKDAYS.index(when) - said_on.weekday()) % 7 or 7
            due = said_on + dt.timedelta(days=ahead)
        else:
            due = dt.date.fromisoformat(when)
        mine = bool(theirs)
        first = who.split()[0]
        promises.append({"ts": ts, "to": "Sam" if mine else OWNER, "to_owner": not mine,
                         "what": what, "due": due.isoformat(), "due_said": found.group(0).split(what)[-1].strip(),
                         "kept_ts": "",
                         "nudge": "" if mine else f"Hi {first}, a friendly check on what you said you would "
                                                  f"{what.replace('you', OWNER)}. Any news?"})
    return json.dumps({"promises": promises, "kept": kept}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the decisions read in a linked Slack channel (`rouh/slack_tasks.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`slack_tasks.SYSTEM`). A NEW message that
# says "agreed", "decided", "final", "let's go with" or "we go with" settles a decision: who
# wrote it decided (the owner's name for their own), and the decision is the rest of the message after the
# word, as a sentence. Anything else is discussion. A line `DECISIONS SHAPED {...}` in a message
# is the answer, word for word.

SLACK_DECISIONS = "You read new messages in a Slack channel for ‹owner›'s assistant, Rouh, and find the decisions"
SLACK_DECISIONS_FILE = "decisions-"
_DECIDED = re.compile(r"\b(?:agreed|decided|final|let's go with|lets go with|we go with)\b[:,.!\s-]*(.*)", re.I)


def is_slack_decisions(body: dict) -> bool:
    return says(SLACK_DECISIONS, _flat(body.get("system")))


def a_slack_decisions(body: dict) -> str:
    said = last_user_text(body)
    shaped = re.search(r"DECISIONS SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1)
    line = re.compile(r"^\[([\d.]+)\] \w{3} \d{4}-\d{2}-\d{2} \d{2}:\d{2} (.+?)( \(" + ME + r"\))?"
                      r"(?: \(reply in the thread of \[[\d.]+\]\))?: (.*)$")
    new = said.split("NEW messages:", 1)[-1].split("Find the decisions made in the NEW", 1)[0]
    decisions = []
    for raw in new.splitlines():
        m = line.match(raw.strip())
        if not m:
            continue
        ts, who, theirs, text = m.groups()
        found = _DECIDED.search(text)
        if not found or not found.group(1).strip():
            continue
        what = found.group(1).strip().rstrip(".")
        decisions.append({"ts": ts, "who": OWNER if theirs else who,
                          "decision": what[:1].upper() + what[1:] + "."})
    return json.dumps({"decisions": decisions}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for a question already answered in a chat (`rouh/answered_in_chat.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`answered_in_chat.ASK`).
# It answers from what it was given, so a world sees its own words come back:
# of the owner's messages that name an offered answer, or share two words of five
# letters or more with the question's title and question, and say a decision ("go with", "agree",
# "approve", "let's", "I want", "I'd like", "pick", "choose", "yes"), one that
# names an offered answer (all of its label's words) answers it with that
# answer, else the newest answers it in his own words, quoting the sentence
# that says it. `ANSWERED FAIL` in a message answers with
# no object at all, and a line `ANSWERED SHAPED {...}` in a message is the
# answer, word for word.

ANSWERED = "You check whether ‹owner› already answered a question that is waiting for ‹him› in Rouh's Decisions."
ANSWERED_FILE = "answered-"
_DECIDING = re.compile(r"\b(go with|agree|approve|let's|lets|i want|i'd like|pick|choose|yes)\b", re.I)


def is_answered(body: dict) -> bool:
    return says(ANSWERED, _flat(body.get("system")))


def an_answered(body: dict) -> str:
    said = last_user_text(body)
    shaped = re.search(r"ANSWERED SHAPED (\{.*\})\s*$", said, re.M)
    if shaped:
        return shaped.group(1).rstrip("”")
    if "ANSWERED FAIL" in said:
        return "I could not tell."
    head, _, rest = partition(said, "What ‹owner› said in ‹his› chats since, oldest first:")
    asked = {w.lower() for w in re.findall(r"[A-Za-z]{5,}", " ".join(
        re.findall(r"(?m)^(?:Title|Question): (.+)$", head)))}
    options = re.findall(r'(?m)^- id "([^"]+)": (.+?)(?: - .*)?$', head)
    def named(words):
        lowered = words.lower()
        return next((oid for oid, label in options
                     if re.findall(r"[A-Za-z0-9]{3,}", label)
                     and all(w.lower() in lowered for w in re.findall(r"[A-Za-z0-9]{3,}", label))), "")
    found = []
    for n, words in re.findall(r"(?ms)^\[(\d+)\].*?^" + ME + r" said: “(.*?)”\s*$", rest):
        if _DECIDING.search(words) and (
                named(words) or len(asked & {w.lower() for w in re.findall(r"[A-Za-z]{5,}", words)}) >= 2):
            found.append((int(n), words))
    if not found:
        return json.dumps({"answered": False, "message": 0, "quote": "", "option": "", "answer": "",
                           "why": "None of these messages gives an answer to this question."})
    n, words = next(((n, w) for n, w in reversed(found) if named(w)), found[-1])
    option = named(words)
    sentence = next((x.strip() for x in re.split(r"(?<=[.!?])\s+", words) if _DECIDING.search(x)), words)[:300]
    return json.dumps({"answered": True, "message": n, "quote": sentence, "option": option,
                       "answer": sentence, "why": "The stand-in reads a decision on this in that message."},
                      ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the gate in front of the decisions (`rouh/decision_gate.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`decision_gate.SYSTEM`).
# It lets a question through when its risk is money, sending, publishing or
# irreversible, and keeps every other one from him, with Rouh's
# recommendation as its own. `GATE ASK` or `GATE CLEAR` anywhere
# in what it is given decides it outright, and `GATE FAIL` answers with no
# object at all.

GATE = "You are the gate in front of ‹owner›'s decisions list in Rouh, ‹his› assistant."
GATE_FILE = "gate-"


def is_gate(body: dict) -> bool:
    return says(GATE, _flat(body.get("system")))


def a_gate(body: dict) -> str:
    said = last_user_text(body)
    if "GATE FAIL" in said:
        return "I could not tell."
    risky = re.search(r"(?m)^Risk: (money|sending|publishing|irreversible)\b", said)
    asks = "GATE ASK" in said or (risky is not None and "GATE CLEAR" not in said)
    rec = re.search(r"(?m)^Rouh's recommendation: (.+?)(?: - .*)?$", said)
    return json.dumps({
        "verdict": "ask" if asks else "clear",
        "work": "stopped" if asks else "finished",
        "reason": ("The stand-in lets through what spends, sends, publishes or cannot be undone."
                   if asks else "The stand-in keeps back what can be changed later."),
        "recommendation": "" if asks else (rec.group(1) if rec else "Rouh goes on as it judges best.")},
        ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for reading a job's request_from_rouh (`rouh/job_gateway.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`job_gateway.ASK_SYSTEM`).
# A test says in the job's own words what it should decide: `NEEDS OWNER` makes
# it one question for the owner, `HAS TOOL <name>` names a tool the job has, and
# anything else cannot be had. The gap is the words after `GAP `, or the need's
# first words, so two jobs asking the same are one gap.

JOB_REQUEST = "You read one request a background job sent Rouh"
JOB_REQUEST_FILE = "job-request-"


def is_job_request(body: dict) -> bool:
    return says(JOB_REQUEST, _flat(body.get("system")))


def a_job_request(body: dict) -> str:
    said = last_user_text(body)
    need = (re.search(r"(?m)^Need: (.+)$", said) or [None, ""])[1]
    gap = re.search(r"GAP ([a-z0-9-]+)", said)
    gap = gap.group(1) if gap else "-".join(re.findall(r"[a-z0-9]+", need.lower())[:4])
    tool = re.search(r"HAS TOOL ([a-z_]+)", said)
    if tool:
        return json.dumps({"outcome": "tool", "tool": tool.group(1), "gap": gap,
                           "how": "Call it with what the work needs."})
    # `HAS REACH <item>` says it is access the job reaches already (`run_access.ITEMS`).
    reach = re.search(r"HAS REACH ([a-z-]+)", said)
    if reach:
        return json.dumps({"outcome": "reach", "reach": reach.group(1), "gap": gap})
    if "NEEDS OWNER" in said:
        # `HANDS ON` makes it something the owner does with their own hands: an action.
        hands = "HANDS ON" in said
        what = need.split(' NEEDS')[0].split(' HANDS')[0].rstrip('.')[:160]
        return json.dumps({"outcome": "owner", "gap": gap, "hands_on": hands,
                           "question": what + "." if hands else f"Can you give the job this: {what}?"})
    return json.dumps({"outcome": "cannot", "gap": gap,
                       "reason": "The stand-in finds nothing Rouh could give for it."})


# --------------------------------------------------------------------------
# Standing in for reading what waits on the person, and for a question asked on
# an action's page (`rouh/actions.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of their instructions (`actions.READ_SYSTEM`,
# `actions.ASK_SYSTEM`). The reader calls it an action when its words say
# something hands-on (install, sign in, run, curl, on your phone, on your Mac),
# and writes its page from them by plain rules: what it asks as the one line,
# every web address in it a step that opens it, a command in backticks a step to
# run, and the story from the lines it was given. The asker answers from the
# page it was given, and says so.

ACTION_READ = "You read one thing that waits on a person, the owner of a personal assistant"
ACTION_READ_FILE = "action-read-"
ACTION_ASK = "You are Rouh, a personal assistant. The person you work for is looking at one ACTION"
ACTION_ASK_FILE = "action-ask-"
_HANDS = re.compile(r"\b(install|approve .{0,30} again|sign in|signs? .{0,20} in|log in|run (one|a|the)|curl|on your phone|"
                    r"on your mac|authori[sz]e)\b", re.I)


def is_action_read(body: dict) -> bool:
    return says(ACTION_READ, _flat(body.get("system")))


def is_action_ask(body: dict) -> bool:
    return says(ACTION_ASK, _flat(body.get("system")))


def an_action_read(body: dict) -> str:
    said = last_user_text(body)
    asks = (re.search(r"(?m)^What it asks: (.+)$", said) or [None, ""])[1].strip()
    title = (re.search(r"(?m)^Its title: (.+)$", said) or [None, ""])[1].strip()
    if not _HANDS.search(asks + " " + title):
        return json.dumps({"kind": "decision"})
    steps = []
    for url in dict.fromkeys(re.findall(r"https?://[^\s)\"'<>`]+", said)):
        steps.append({"text": f"Open {url.rstrip('.,')} and follow it.", "href": url.rstrip(".,"),
                      "link": "Open the page"})
    for cmd in dict.fromkeys(re.findall(r"`([^`]{4,300})`", said)):
        steps.append({"text": "Run this in Terminal on your Mac.", "command": cmd})
    if not steps:
        steps = [{"text": asks or title}]
    lines = [ln for ln in said.splitlines() if ln.strip()]
    asked = next((ln for ln in lines if ln.startswith("It was asked on")), "")
    need = next((ln[len("What it needed: "):] for ln in lines if ln.startswith("What it needed: ")), "")
    job = next((ln for ln in lines if ln.startswith("The job: ")), "")
    story = "\n\n".join(x for x in (
        f"A job needed this from you: {need.split('. ')[0][:200]}." if need else f"Rouh asked you: {asks}",
        job.replace("The job: ", "It was for the job ").split(". Started")[0] + "." if job else "",
        "Only you can do it, because it needs your own hands and your own account.") if x)
    do = asks if re.match(r"^[A-Z][a-z]+ ", asks) and not asks.endswith("?") else (title or asks)
    return json.dumps({"kind": "action", "do": do[:200], "minutes": 2, "steps": steps[:6],
                       "after": "The work that asked carries on, and checks it worked.",
                       "wait": "The work that asked stays stopped until you do it.",
                       "check": "Rouh runs the same check after you press Done, and tells you if it did not work.",
                       "story": story})


def an_action_answer(body: dict) -> str:
    said = last_user_text(body)
    q = (re.search(r"(?m)^Their question: (.+)$", said) or [None, ""])[1].strip()
    return (f"You asked: {q} From what the page says, you need nothing but your own account and "
            "the steps above, and it takes about two minutes. If a step does not answer as it "
            "says, press Not doing this or Do it another way and say what happened.")


# --------------------------------------------------------------------------
# Standing in for reading which profile a meeting guest is
# (`meeting_people.read_with_model`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`meeting_people.
# WORDS_SYSTEM`). It reads the owner's words against the first guest's
# candidates the way the real one is told to: words that point at a capital
# letter pick the profile whose headline has that letter where the others
# have it small; "none" or "neither" says none of them; a word in exactly one
# profile picks that one; anything else asks back which one, naming them. A
# line `PICKWORDS SHAPED {...}` in his words is the answer, word for word.

MEETING_PICK = "You read ‹owner›'s written answer to a question Rouh asked ‹him›: which LinkedIn"
MEETING_PICK_FILE = "meetingpick-"


def is_meeting_pick(body: dict) -> bool:
    return says(MEETING_PICK, _flat(body.get("system")))


def a_meeting_pick(body: dict) -> str:
    said = last_user_text(body)
    head, found, rest = partition(said, "‹Owner›'s answer, in ‹his› own words:")
    words = (rest if found else said).strip()
    shaped = re.search(r"PICKWORDS SHAPED (\{.*\})\s*$", words, re.M)
    if shaped:
        return shaped.group(1)
    first = said.split("Guest 2:", 1)[0]
    lines = re.findall(r"(?m)^Profile (\d+): (.+)$", first)
    if re.search(r"\b(none|neither|nobody)\b", words, re.I):
        return json.dumps({"picks": [], "none": [1], "ask": ""})
    pick = 0
    if re.search(r"capital", words, re.I):
        heads = [(int(n), (re.search(r"headline: ([^|]+)", line) or [None, ""])[1].split())
                 for n, line in lines]
        for n, head in heads:
            others = [h for m, h in heads if m != n]
            if any(len(h) == len(head) and any(a != b and a.lower() == b.lower() and a[:1].isupper()
                                               for a, b in zip(head, h)) for h in others):
                pick = n
                break
    else:
        found = [int(n) for n, line in lines
                 if any(len(w) > 3 and w in line for w in re.findall(r"[\w-]+", words))]
        pick = found[0] if len(found) == 1 else 0
    if pick:
        return json.dumps({"picks": [{"guest": 1, "profile": pick}], "none": [], "ask": ""})
    return json.dumps({"picks": [], "none": [], "ask": "Which one do you mean: " + " or ".join(
        f"profile {n}" for n, _ in lines) + "? They read the same to me."})
