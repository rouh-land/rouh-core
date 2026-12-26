"""The words of an email case's page: what each mode, stage, rule and term of the pipeline is
called and explained as, and the small helpers that say a time, a span or a piece of text.

Every other `rouh/case_trace_*.py` module and `rouh/case_trace.py` itself take their words from
here; the case page is given `GLOSSARY` whole. It imports none of them.
"""
from __future__ import annotations

from . import case_history as old
from . import mail_cases as mc
from . import trusted as trust

#: What each mode of a turn is called on the page, and what it is for.
MODES = {
    "assess": ("Read", "Rouh reads the message, splits it into its asks, maps each to a grant, "
                       "a proposed grant or a hard limit, and writes the friendly words of the "
                       "answer. It may only read and look things up, and decides nothing."),
    "carry_out": ("Start the work", "Rouh starts each ask that is allowed or that you approved "
                                    "as ordinary work - a job, a Clockwork item, a task, a note "
                                    "kept - with only the tools of their grants, and says what "
                                    "each was started as. It never sends anything, and nothing "
                                    "after it is the case's (since 12 October 2026, MAIL.md "
                                    "D18; before that, Do the work)."),
    "verify": ("Check the work", "Until 12 October 2026, the verifier: a fresh turn that checked "
                                 "each ask really was done before the answer went. The gate no "
                                 "longer checks the work (MAIL.md D18)."),
}

#: The stages a case can pass through, in order, one lane each in the page's
#: chart (`_flow`): (key, name, what it is).
PIPELINE = (
    ("received", "Received", "The message arrived and its case was opened, keyed by its own id: "
                                  "Gmail's for an email, Telegram's for a Telegram message."),
    ("assess", "Read", MODES["assess"][1]),
    ("route", "Ledger", "Rouh's code, not the model, judges each ask the reading found from the "
                        "grants the contact holds: allowed, or waiting for you on its own "
                        "(mail_ledger.judge). Cases before 11 October 2026 show the old route "
                        "here, as it ran."),
    ("word_review", "Word review", "Only when the route stopped on flags the word check alone "
                                   "raised: one model call judges all of them against the "
                                   "whole message, and the case goes back to the route with its "
                                   "verdicts, where a false alarm is overruled "
                                   "(rouh/word_review.py)."),
    ("approval", "Your decision", "Only when the route says so: the case waits for you to "
                                  "approve, decline or instruct."),
    ("carry_out", "Work", MODES["carry_out"][1]),
    ("job", "Job", "Until 12 October 2026, when the work was handed to a background job: the "
                   "case waited for it to end. Now the job is the ask's work, and the case does "
                   "not wait."),
    ("verify", "Verify", MODES["verify"][1]),
    ("handoff", "Sent back", "Until 12 October 2026, what the check found wrong or missing, "
                            "sent back to be fixed by a job, up to two rounds. Nothing is sent "
                            "back now: fixing is the work's own."),
    ("reply", "Told them", "The gate's message goes from Rouh's code, once, in the thread: what "
                           "is allowed and started and what waits for you, or what you decided. "
                           "Each started ask's work sends its own result when it is done."),
)

#: The rail under the chart: every note Rouh sent you about the case.
TOLD_WHAT = ("Every note Rouh sent your phone about this case, by Telegram: when it asked for "
             "your decision, when it finished, and when it stopped. Each sits under the step "
             "it was about.")

#: The three things a step's icon can be, by its shape, and the three colours,
#: by what was decided about it. Grey is neither: nothing to approve yet.
RUN_ICONS = {
    "pending": "Empty circle: this step has not run yet.",
    "running": "Turning ring: this step is running now.",
    "done": "Check mark: this step already ran.",
}

TONES = {
    "good": "Green: it passed.",
    "warn": "Orange: it needs your approval, or is waiting on you.",
    "bad": "Red: it was declined, refused or stopped.",
    "info": "Blue: you told Rouh to do something else instead.",
    "": "Grey: nothing to pass or stop yet.",
}

#: Every term the page explains on hover or tap.
GLOSSARY = {
    "levels": "What you granted a trusted contact on the Trusted contacts page. Communication: "
              "Rouh answers them. Your tasks: Rouh reads the tasks you ticked and may share their "
              "pages. Rouh for themselves: Rouh does work for them in your workspace, filed as "
              "your task with a Guest label. Each level includes the ones before it.",
    "communicate": trust.LEVELS["communicate"][1],
    "tasks": trust.LEVELS["tasks"][1],
    "use": trust.LEVELS["use"][1],
    "other": "The reading's oldest word for something none of the three levels covered; it "
             "is read as the old catch-all.",
    "inbox": old.NEEDS["inbox"][1],
    "inbox_write": old.NEEDS["inbox_write"][1],
    old.AS_OWNER: old.NEEDS[old.AS_OWNER][1],
    "outside_grant": "Old catch-all: until 11 October 2026 the reading's word for anything "
                     "none of the grants covered, which nothing could grant, so the whole "
                     "message waited for you. Since then the reading splits a message into its "
                     "asks, names the grants that cover each, or proposes a new grant, and only "
                     "the asks outside what they hold wait.",
    "asks": "Since 11 October 2026 the reading splits a message into what it asks, each in "
            "their own words, and names the grants that cover each - whether or not they hold "
            "them - or proposes a new grant, or names a hard limit no grant covers. Rouh's code "
            "routes each ask on its own: the asks inside grants they hold are done now, and "
            "only the rest wait for you, each with what stopped it.",
    "inside": "Inside what you granted: every grant the reading says answering takes is one you "
              "gave them, and no risk is touched except sharing a page of a task granted to them, "
              "which their levels cover, or a topic you allowed for this contact when it is "
              "only answered or only prepared - research, analysis, comparisons, drafts, "
              "summaries, pages in the workspace and the reply to them - and nothing about it "
              "is in doubt. Then Rouh does it without asking you, with only the tools of those "
              "levels. Any decision on your behalf - choosing or engaging a provider, filing, "
              "signing, agreeing terms, paying, committing your time, sending to anybody else, "
              "publishing, or anything that cannot be undone - waits for you.",
    "route": "The code's decision after a reading (route_for in rouh/mail_cases.py): direct (only "
             "an answer, sent now), status (only where their own requests stand, answered "
             "from Rouh's records), granted (work inside your grant, done without asking), "
             "approval (waits for you), nothing (nothing to do), junk, or blocked.",
    "direct": "Only an answer, every rule passed: the reply goes now, nothing is changed.",
    "status": "They asked only where their own requests stand, and you let them be told: the "
              "answer is Rouh's own, read from their cases and approvals, with only the state "
              "of each. Nothing they ask is done and nothing the model drafted goes.",
    "granted": "Work to do, all of it inside what you granted: done at once by a turn that has "
               "only those levels' tools, then checked by the verifier.",
    "approval": "At least one rule failed, so the case waits for you on this page.",
    "nothing": "Nothing to do and nothing to answer: you are told what arrived.",
    "needs_approval": "The model's verdict that something has to be decided or changed that it "
                      "may not do alone. It always sends the case to you.",
    "needs_work": "The model's verdict that something has to be done before the reply goes. "
                  "Done without you only if it is inside what you granted.",
    "done": "For a reading: only an answer is needed. For the work: the model says it did it. "
            "For a check: it saw the work done.",
    "no_action": "The model's verdict that there is nothing to do or answer.",
    "blocked": "The model or the code could not go on. The case stops, says precisely why, and "
               "you are told. Nothing more happens until you re-run a step or try again.",
    "waiting_on_job": "The work was handed to a background job; the case follows the job to its "
                      "end and only then has it checked.",
    "verified": "The verifier's answer: true means it saw the work done, false means it did not, "
                "and no reply goes.",
    "verifier": "The check before the reply: a fresh turn of Rouh, in the case's own "
                "conversation, told what was approved and what the work reported, and asked to "
                "see it done the way the sender would. It has the same tools as the work: for a "
                "case inside a grant, only the tools of the contact's levels.",
    "superseded": "An approval that no longer counts and can never be acted on: Rouh asked again "
                  "with a new proposal, a newer message came in the same thread or chat, or the "
                  "contact's permissions changed so the message was read again.",
    "expired": "Ran out of time under the 48-hour limit approvals had until 8 October 2026, "
               "so nothing was done on it. Approvals no longer run out of time.",
    "dismissed": "Closed without a decision: nothing was done on it and nothing was sent. "
                 "Approvals that had run out of time under the old 48-hour limit were "
                 "dismissed on 8 October 2026. Redo still starts the case again.",
    "redo": "Redo starts the whole case again as a fresh attempt, from the message, with your "
            "instructions. The attempt before it is kept as it was, superseded. What it made "
            "in your workspace - a task, a finished research job - is reused, never made "
            "again. Only what reached somebody - a reply that went or may have gone, a "
            "message, a payment, a booking, a share - waits for your approval, and only when "
            "the new attempt would do it again.",
    "reread": "When you change what a contact may do, a case of theirs waiting for you is read "
              "again with the new permissions, and its old approval is superseded.",
    "sweep": f"Every {mc.SWEEP_SECONDS} seconds Rouh looks at every unfinished case and carries "
             "it on from its stage: it retries a turn that never reported (up to "
             f"{mc.MAX_ATTEMPTS} times, then blocks), follows jobs, reminds you once of a decision "
             "left waiting and re-reads cases whose contact changed. It never lapses an "
             "approval because time passed. It is the only clock this mail runs on.",
    # The pipeline header's (?): the route, then the sweep said plainly, since
    # a tip cannot hold another (?) (Petar, 2 October 2026).
    "pipeline": "The code's decision after a reading (route_for in rouh/mail_cases.py): direct (only "
                "an answer, sent now), granted (work inside your grant, done without asking), "
                "approval (waits for you), nothing (nothing to do), junk, or blocked. "
                f"Every {mc.SWEEP_SECONDS} seconds the sweep carries unfinished cases on. "
                "The model reports; Rouh's code decides the route. The sweep is Rouh's own "
                "clock for this mail: it retries a turn that never reported, follows jobs, "
                "reminds you once of a decision left waiting and re-reads cases whose contact "
                "changed. An approval never lapses because time passed.",
    "word_check": "A plain word check over the message's words, an email's subject and body "
                  "(risk_floor in "
                  "rouh/trusted.py). It flags a risk whatever the model thought, so a false alarm "
                  "costs a press and a miss is avoided. Words like access or share trip it. "
                  "Until 2 October 2026 it ran over the proposed reply too.",
    "word_review": "A model call of its own, Luna unless you changed it, that gets every flag "
                   "the plain word check alone raised on this message, with the whole message, "
                   "and says for each whether the message really touches that risk. A flag it calls a "
                   "false alarm is overruled; one it upholds, or any answer it could not give, "
                   "still waits for you. Its model, reasoning and instructions are set on its "
                   "step, and every later message uses them (rouh/word_review.py).",
    "reply_check": "A model call of its own that reads only the drafted reply, with who it goes "
                   "to for context, and says what the reply gives away or commits you to, with "
                   "the sentence that shows it (check_reply in rouh/mail_cases.py). It runs "
                   "only when there is a reply to send.",
    "identity": "How Rouh knows who sent it: for an email, Gmail's own authentication of the "
                "From address (DMARC, SPF, DKIM); for a Telegram message, the account the contact "
                "linked and you confirmed. If it cannot be confirmed, the case always waits for "
                "you.",
    "attempt": f"A turn that ends without a report is tried again by the sweep, up to "
               f"{mc.MAX_ATTEMPTS} times.",
    "brief": "The note Rouh's code writes for the turn: what the turn is for, what it may do, "
             "and the message. It is the last user message of the turn's first request.",
    "system_prompt": "Rouh's whole system prompt for that turn, as sent to the model.",
    "tools": "The tools the model was offered in that turn. A case's turn is only ever offered "
             "what its mode and the contact's levels allow (MailTurn.may_use).",
    "replayed": "The same reading put through today's routing code with the contact's "
                "permissions as they are now. It shows whether this would still stop today.",
    **{f"run_{k}": v for k, v in RUN_ICONS.items()},
    **{f"tone_{k or 'none'}": v for k, v in TONES.items()},
    "prepare": "When all the work does is make what the reply sends - a document, a file - "
               "and it changes nothing outside, Rouh makes it before asking you, so you "
               "approve the finished file rather than a promise of it.",
    "loop_review": "Green or orange dashes: the word review's verdicts going back to the "
                   "route, which runs again with them. Green when it overruled every flag the "
                   "word check raised, orange when it upheld one.",
    "loop_back": "Red dashes: the line climbs back because a check failed in that pass - the "
                 "verifier could not see the work done, making it first failed, or the server "
                 "job did not do it - and the case went back.",
    "loop_restart": "Blue dashes: the case started again as a new pass - Redo, Try again, your "
                    "instructions, a step you ran again, or a re-read when what the contact may "
                    "do changed. The pass's heading says which, and when.",
    "told_wait": "Amber dots, flat in Your decision: the case waited on you, from when Rouh "
                 "asked to when you decided, or until now while you have not.",
    "dec_wait": "Amber, pulsing: Rouh asked for your decision and it still waits on you.",
    "dec_approved": "Green: you approved.",
    "dec_declined": "Red: you declined.",
    "dec_instructed": "Blue: you told Rouh to do something else instead.",
    "dec_void": "Grey: the decision stopped holding before you made it - a newer message or a "
                "new proposal took its place, a file or what the contact may do changed, or you "
                "pressed Redo. Its hover says which.",
    "bell": "A message Rouh sent you about the case, by Telegram: when it asked for your "
            "decision, when it finished, and when it stopped. Tap it to read it.",
    "false_alarm": "A stop that should not have happened: the work was fine, or the risk was not "
                   "real. Marking it with a reason is how the pipeline gets tuned.",
}

#: Rules of `route_for`, named for the page.
RULES = {
    "sender": "Exact address",
    "identity": "Sender confirmed",
    "levels": "Inside what you granted",
    old.AS_OWNER: "Acting as you",
    "inbox_write": "Your inbox can be changed",
    "to_rouh": "Written to Rouh",
    "outcome": "Model's verdict",
    "commitment": "Commits you",
    "show_first": "You asked to see it first",
    # Only in routes kept from before 6 October 2026 (card 1303), when every
    # case with an instruction of the owner's waited for them.
    "instructed": "Your instruction (a rule removed on 6 October)",
    "redo": "Done before the redo",
    "junk": "Junk",
    "route": "Route",
    "status": "Where their requests stand",
    "reply:net": "Never sent without you",
    "reply:check": "Reply check",
    "reply:attached": "Says a file is attached",
}

#: What each rule is, for the (?) beside its name. A row itself says what the
#: rule found in this email; how the rule works is only ever here.
RULE_TIPS = {
    "status": old.STATUS_OPTION[1] + " Only when the reading says that is all they ask, "
              "the sender passes as for any reply, and you did not ask to see it first.",
    "reply:attached": "A reply that says something is attached (attached, enclosed, "
                      "приложен and the like) goes only with a file the work made, and that "
                      "you see before it goes. With no work to make one, it waits for you; "
                      "the reply cannot be approved claiming a file that is not there.",
    "sender": "The From address has to be exactly one of the addresses you trusted for this "
              "contact. Somebody not on your Trusted contacts has Communication only, which "
              "everybody has.",
    "identity": GLOSSARY["identity"],
    "levels": GLOSSARY["inside"],
    old.AS_OWNER: old.NEEDS[old.AS_OWNER][1],
    "inbox_write": old.NEEDS["inbox_write"][1],
    "to_rouh": "Whether the message was written to Rouh itself, as Rouh's reading reported it. "
               "Yes: Rouh may answer them once the other rules pass. No: Rouh sends them "
               "nothing on its own, so a reading that drafted a reply anyway waits for your "
               "approval, and one with no reply is not held up by it.",
    "outcome": "Rouh's reading said this is a decision only you can make (needs_approval). "
               "That sends the case to you when anything else is in the way, when the sender "
               "is not on your Trusted contacts, and when nothing is to be done but a message. "
               "Since 8 October 2026 it does not on its own for a trusted contact whose work "
               "every other rule found inside their levels: that is done as granted work, with "
               "only their levels' tools, and checked before any reply.",
    "commitment": "What Rouh's reading proposes to do, read for what would commit you rather "
                  "than prepare: " + ", ".join(old.COMMITMENTS[k].format(name="them") for k in
                                              old.COMMITMENTS) + ". Since 8 October 2026 "
                  "anything else - " + old.PREPARATORY.format(name="them") + " - is "
                  "preparatory, and a topic you allowed covers it as it covers an answer. "
                  "Only what it asks to be done counts: what it forbids (\"do not file or pay\") "
                  "and what it says somebody else does are left out.",
    "show_first": "Your instruction on this message asked to see what Rouh made of it before "
                  "anything happens: a draft, show me first, don't send yet, or the same in "
                  "Bulgarian, found by a plain check of your words or by Rouh's reading of "
                  "them. Nothing else about an instruction of yours holds a case; it is "
                  "routed like any other.",
    "redo": GLOSSARY["redo"],
    "junk": "Rouh's reading said it is a newsletter, marketing, bulk mail or an automated "
            "notification. Only mail from somebody not on your Trusted contacts goes to Gmail "
            "spam; for a contact it is nothing to do.",
    "reply:net": "A short word check over the reply for what is never fine to send, whatever "
                 "the model says: " + ", ".join(old.NET.values()) + ". A phone number the "
                 "message itself gave is theirs and is left alone. A hit always waits for you.",
    "reply:check": GLOSSARY["reply_check"],
}

#: Cases kept before 20 October 2026 name acting as the owner by its old word, as a rule and a
#: need: each table reads it as the word it is now.
for _table in (GLOSSARY, RULES, RULE_TIPS):
    _table[old.AS_OWNER_BEFORE] = _table[old.AS_OWNER]


def _risk_name(key: str) -> str:
    """A risk as the conclusion names it: Money, Private data, Legal or health."""
    key = key.split(":", 1)[-1]
    if key in old.RISK_ALIASES:
        return " or ".join(_risk_name(k) for k in old.RISK_ALIASES[key]).capitalize()
    return (old.TOPICS.get(key) or (key.replace("_", " ").capitalize(),))[0]


def _icon_tip(run: str, status: str) -> str:
    return f"{RUN_ICONS.get(run, '')} {TONES.get(status, TONES[''])}".strip()


def _clock(ts: float) -> str:
    return mc._stamp(ts) if ts else ""


def _secs(seconds: float) -> str:
    seconds = max(0.0, float(seconds or 0))
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


def _when_short(ts: float) -> str:
    from . import clock

    if not ts:
        return ""
    moment = clock.moment(ts)
    return f"{moment.day} {moment:%b %H:%M}"


def _hm(ts: float) -> str:
    from . import clock

    return f"{clock.moment(ts):%H:%M}" if ts else ""


def _span(seconds: float) -> str:
    """How long, the way a person says it: 12m, 5h 40m, 2d 3h."""
    minutes = max(1, round(float(seconds or 0) / 60))
    if minutes < 60:
        return f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours}h {minutes}m" if minutes else f"{hours}h"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h" if hours else f"{days}d"


def _first(text: str, most: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rsplit(" ", 1)[0] + "…"


def _words(text: str, most: int = 6) -> str:
    words = " ".join(str(text or "").split()).split(" ")
    out = " ".join(words[:most]).rstrip(".,;:")
    return out + ("\u2026" if len(words) > most else "")


def _sentence(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:]
