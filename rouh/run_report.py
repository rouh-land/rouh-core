"""What a finished run says in the chat it was started from, and how to get there.

Petar, 12 October 2026: "A run that was started through a chat should pass the
chat id. So that when the run completes the chat receives the report and the
notification has a link to the chat too."

The chat id is written on the run as it starts (`runs.came_from`, from the turn
that called the tool), and read back when it ends (`runs.report_chat`). What
goes into that chat is the report card the landers already draw - an answer, a
change to Rouh, why it stopped - with the same four facts kept for every one of
them, so a report reads the same however the run went (only the link is drawn since
4 December 2026, below):

* **Asked** - what it was asked to do, in the words of its brief.
* **Ended** - done, failed or stopped, and why when it did not simply finish.
* **Changed** - what it made: a page, a commit, files.
* **The run** - a link to the run's own page, where everything it said is.

The card is kept in the chat like any other (`artifacts.keep`), so it is there
whether or not anybody had Rouh open when the run finished; what Rouh says
about it is said there too when somebody does.

The notice for it, and the phone message when one is sent, lead to that chat
(`chat_link`): "/chat/<id>" inside the page, and the public address, the
form every other note to the phone uses, on the phone.

**And to everything else it is connected to.** Petar, 13 October 2026, from the
Gene therapy board (fr_677001efaa72): "When a run is complete, let's think
bigger. If it is in any way connected to the task system ... it should give me
all the buttons: Run, Chat, Task, Visual explainer ... I often want to see the
results (the HTML explainer) or open the task in general." So a run that
worked on a task, a subtask or a page in one carries every place it leads to
(`destinations`), in his order, each only where it is there: its notice draws
them as a row of buttons, one press each, and its report card links the task
beside the page and the run. A run that touched no task keeps its one link.

The last of those buttons says Page. Petar, 13 October 2026 (fr_fab4f066ea28): "For the
notifications, now there is a button visual explainer. Can you name it Page".

**Short, and in the order a person reads.** Petar, 4 December 2026 (chat "Shorter DONE Job
Reports"): "I feel like every DONE job is a bit too long." The files it edited, his own request
said back ("I have it in the conversation"), "Ended: Done" ("we have status in the title") and
commit ids, undo points and "Pushed to ... main" ("if file names, commits and stuff like that are
necessary for you to understand and be organized, that's fine, keep those, but don't display to
people") are no longer shown. They are kept, as the card's `facts` (`facts`), on the run and in
the lander's result, for Rouh and its jobs. Every job is told to write its last message in one
shape (`REPORT_SHAPE`): what they must do, if anything, then whether it worked, a short how, and
what did not go to plan, in 150 to 250 words; the foot of the card is only its links.

**Needs you.** Petar, the same day: "do we have a section about what needs my
attention? maybe it should be there and say "nothing" so I know it exists and nothing needs my
attention." So Needs you was always the first part, and said "nothing" when nothing waited on
him. **Replaced on 31 December 2026 (below):** the title says it now, Done or Needs you, and the
part is there only when something is needed (`assistant_job.overview_from`).
The link to the run's page is written once, by Rouh (`assistant_job.kept_text`), and a job is
told not to write its own.

**Resolved or open, at a glance.** Petar, 11 December 2026: "when I see "Didn't go to plan:" I
never know if it was resolved. can you use a ✅ or a ☑️ for when it was resolved or not, so I know
if it needs my attention." So every item under Didn't go to plan starts with ✅ when it was
resolved and nothing is left for him, or ⚠️ when it is still open and needs him (`RESOLVED`,
`OPEN`). ⚠️ rather than ☑️, because ☑️ beside ✅ reads as the same thing. A run that did not end
done says why under it as open (`footer`).

**The link to the run's page says what is there, never "run".** Petar, 25 December 2026, of "More
on the run's page": "this doesn't mean anything to normal people. I want to keep the link but name
it something else, not using "run"", and he chose "Coding details". A job that wrote no code, such
as research, says "See how it was done" there, because "Coding details" would be untrue (`run_words`).
The notice's own button for the same page says the same.

**For somebody who followed none of it.** Petar, 26 December 2026, of a report that said "595" and
"its row on the Health page": "I have no idea what you are talking about", and of the answer that
explained it: "Can we make Rouh always report like this, in plain words, no numbers or internal
names without saying what they are, and with a link I can click to the thing you mention?" Until
then a job was told to be plain and about 120 words long, and not who reads it, that a name needs
saying what it is, or that anything is linked. `REPORT_SHAPE` says all three, with one new part,
What this is about; and every report is read once more on its way out by `rouh/plain_report.py`,
which looks up what it names and puts the links in, because a writer deep in the work cannot see
which of its words the reader lacks.

**What is ready comes first, and what is optional is a paragraph of its own, the second.** ‹owner›,
31 December 2026, of a finished job headed "Done, optional step" whose first lines were "Needs you:
nothing to finish this. Optional: ...": it "gets me a strange feeling that we are totally not
ready". So a finished report starts with its Result, **Optional:** comes right under it when there
is something the person may do, and **Needs you:** is there only when the work cannot be used or go
on without them. A report written the older way, or by a job that was told the older order, is put
in this one on its way out (`in_order`).
"""
from __future__ import annotations

import logging
import posixpath
import re
from urllib.parse import quote
from .wording import w as _w

log = logging.getLogger("rouh.run_report")

#: How the run ended, in the word the card says it with.
DONE, FAILED, STOPPED = "done", "failed", "stopped"
ENDED_WORDS = {DONE: "Done", FAILED: "Failed", STOPPED: "Stopped"}

#: How much of the brief the card quotes. The brief is what the model handed
#: over, and can run to pages; the run's own page has all of it.
ASKED_MOST = 600
#: How many files are named before the rest are counted.
FILES_NAMED = 4

#: The marks every item under Didn't go to plan starts with: resolved, nothing for the person to
#: do, or still open and waiting on their attention (Petar, 11 December 2026).
RESOLVED, OPEN = "✅", "⚠️"

#: How every job is told to write its last message, which is the report a person reads when it
#: is done (Petar, 4 December 2026). One text for every kind of job: Rouh's workspace jobs, its
#: server jobs and every run of the one program, whose briefs all use it.
REPORT_SHAPE = """Your last message is the report the person reads when this is done. Write it for somebody who asked for this, has followed none of the work since, and remembers no number, name or detail of it: they read it once, on a phone, and must never have to ask "what is that?". Usually 150 to 250 words, never a wall of text, in this order, each part a short paragraph that starts with its label in bold:

**Needs you:** only when what they asked for cannot be used, or cannot go on, until they do something (a choice they asked you to bring them, a login, a payment, an access): then it is the first part, and says what they must do, with a link to where they do it. When nothing waits on them, leave this part out: never write that nothing is needed.
**Result:** the first part of every report of finished work: one to three sentences: what is ready, what is true for them now that was not before, said in words. If the request was a question, this is the answer. Never anything optional here.
**Optional:** the second paragraph, right under the Result, and only when the work is finished and there is something they could still do, check or decide if they like (a look on their own phone, a follow-up you suggest, something for later): that thing, where, and what happens if they leave it, when that is not plain. Leave it out when there is nothing.
**What this is about:** one to three sentences for somebody hearing of it for the first time: what the thing is, why the work exists, and what was wrong or wanted.
**How:** two to five short bullets: what it does now, and what you checked, in everyday words, each understandable alone, so a wrong turn can be seen without reading every step.
**Didn't go to plan:** only when something went wrong, or was skipped, or could not be done, read, checked or tested: each with why, and what it means for them. Put each item on its own line, starting with its mark: `✅` when it was resolved (fixed or worked around, nothing for the person to do), or `⚠️` when it is still open and needs the person's attention. Every item carries one of the two, so an open one stands out at a glance; an item marked `⚠️` is also named under Optional when the work is finished without it, and under Needs you when it is not. Leave this part out when there is nothing.

**Say what everything is.** Never write a number or an internal name alone: not of a decision, a task, a step, a trial, an item, a page, a row, a check or a job. Say the thing first, in plain words. Not "595 was a yes, so its row is on the Health page", but "you said yes when I [asked whether the job may use the server](/decisions/595), so there is a new line for it on [the page that shows whether each part works](https://status.example/health)".
**Link the thing you mention**, at its first mention, to exactly that thing: a decision is `/decisions/<number>`, an action `/actions/<number>`, a task, a step or a file in one `/task/<its folder in the workspace>`, a trial `/evolution/testing/<number>`, a page of Rouh its own address, anything on the web its full address. Only an address you opened or know to be right; with none, write no link. Never guess one.
**Everyday words.** The words of the workshop (deploy, commit, landing, tier, subtraction round, critic round, test world, viewport) are said as what they mean for the person, or left out, and a technical word they do need (a log, a token, a server) is explained in a few words the first time.

Leave out what the person does not need to read: the files you changed, commit ids, undo points, branch names, and their own request said back to them. Rouh keeps those on the run. Where other instructions ask you to name something in your last message, such as a check and what it said, how the design was tested, a trial that was skipped or a copy you changed, say in one plain sentence under How what it means, or under Didn't go to plan when it did not happen. A line you are told to put first or last, such as PAGE, a Sources list or LIVE BROWSER NEEDED, stays where it is told to go. Do not write a link to the run's page: Rouh adds it under your report."""


#: What a Needs you part says when nothing is needed, and what it may go on to call optional.
_NO_NEED = re.compile(r"^nothing\b", re.I)
_PLAIN_NO = re.compile(r"^nothing\b(?: (?:right now|now|to do|needed|at all|else|more|from you|to finish this|for you to do))*[\s.!*;,-]*", re.I)
_THEN_OPTIONAL = re.compile(r"\boptional(?:ly)?\b\W{0,4}", re.I)
_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)]|\||```|✅|⚠️)")


def _part_of(line: str) -> tuple[str, str]:
    """The part a line starts and the words after its label, or ("", "")."""
    got = re.match(r"^\W{0,4}(needs you|result|optional|what this is about|how|didn['\u2019]t go to plan)(?:\s*:\s*\**|\*\*\s*:?|\s*$)\s*(.*)$",
                   line, re.I | re.S)
    return (got.group(1).lower(), got.group(2)) if got else ("", "")


def in_order(text: str) -> str:
    """A finished job's report with what is ready first, and what is optional in a second paragraph of its own.

    "Needs you: nothing." is left out, "Needs you: nothing to finish this. Optional: X" becomes **Optional:** X
    under the first paragraph, and one that does need the person keeps its place. A text with no such parts is
    given back as it is, so an answer that is no report is never touched."""
    raw = str(text or "").strip()
    parts: list[list] = [["", []]]
    fenced = False
    for line in raw.split("\n"):
        name, rest = ("", "") if fenced else _part_of(line)
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if name:
            parts.append([name, [rest]])
        else:
            parts[-1][1].append(line)
    names = [p[0] for p in parts]
    if "needs you" not in names and "optional" not in names:
        return raw
    # Only a report starts with one of its parts: "Optional" said far down an answer is that answer's own.
    if "".join(parts[0][1]).strip() and "needs you" not in names and "result" not in names:
        return raw
    if "".join(parts[0][1]).strip() and names[1] == "needs you":
        # Words before the first part ("Done.") would come before what is needed: they are the result's.
        if "result" not in names:
            return raw
    told = {"needs you": "", "optional": ""}
    rest: list[list[str]] = []
    more = ""
    for name, lines in parts:
        said = "\n".join(lines).strip()
        if name == "needs you":
            if not _NO_NEED.match(said):
                told[name] = said
                continue
            # Up to a paragraph that carries no label: it is the result of a report that did not say so.
            head, _, tail = said.partition("\n\n")
            found = _THEN_OPTIONAL.search(head)
            if found:
                if tail and _ITEM.match(tail):
                    head, tail = said, ""
                told["optional"] = head[found.end():].strip()
            else:
                more = _PLAIN_NO.sub("", head, count=1).strip()
            if tail.strip():
                rest.append(["", tail.strip()])
        elif name == "optional":
            told[name] = "\n\n".join(x for x in (told[name], said) if x)
        elif said or name:
            rest.append([name, said])
    if told["optional"]:
        told["optional"] = told["optional"][:1].upper() + told["optional"][1:]
    labels = {"result": "**Result:**", "what this is about": "**What this is about:**", "how": "**How:**",
              "didn't go to plan": "**Didn't go to plan:**", "didn\u2019t go to plan": "**Didn't go to plan:**"}
    # What is ready is the first thing of a finished one, wherever it was written.
    at = next((i for i, (n, _s) in enumerate(rest) if n == "result"), 0)
    if at and not any(n for n, _s in rest[:at]):
        at = 0
    if at:
        rest.insert(0, rest.pop(at))
    out: list[str] = []
    for name, said in rest:
        gap = "\n\n" if name and (said.startswith(("- ", "* ", "+ ", "1.", "✅", "⚠️"))) else " "
        out.append(f"{labels[name]}{gap}{said}".strip() if name else said)
    second = "\n\n".join(x for x in (f"**Optional:** {told['optional']}" if told["optional"] else "", more) if x)
    if second:
        if out:
            first, _, tail = out[0].partition("\n\n")
            if tail and (first.rstrip().endswith(":") or _ITEM.match(tail)):
                out.insert(1, second)       # a list is part of what it follows
            else:
                out[0:1] = [x for x in (first, second, tail) if x]
        else:
            out = [second]
    if told["needs you"]:
        gap = "\n\n" if _ITEM.match(told["needs you"]) else " "
        out.insert(0, f"**Needs you:**{gap}{told['needs you']}")
    return "\n\n".join(out)


#: What a command it started is called when all there is to name it by is its own code.
A_COMMAND = "a command it started"

#: What only a shell command has in it, and a name written for a person does not.
_CODE = re.compile(r"[`{}|<>\\]|\$[\w({]|&&|;|(?:^|\s)-{1,2}[A-Za-z]|~/|(?:^|\s)\.{0,2}/\w|\w=\S|"
                   r"^(?:sleep|bash|sh|python3?|git|ssh|curl|tail|cat|npm|npx|node|while|until|for \w+ in)\b")


def plain_name(name: str) -> str:
    """A background task's name if it is one a person can read, or ``A_COMMAND``.

    Claude Code names a command that was given no description by its own code, and until 25
    December 2026 that code went onto every screen and into the chat the run came from:
    "only its own commands were still running (G=~/.local/bin/gh; for i in $(seq 60); ...)".
    """
    name = " ".join(str(name or "").split())
    return A_COMMAND if not name or _CODE.search(name) else name


def waited_for(names) -> str:
    """Names of what a paused run waits for, as one phrase, each said once and none of them code."""
    # "Wait for the release" is what a command is for; what is waited for is the release.
    return ", ".join(dict.fromkeys(re.sub(r"^wait(?:ing|s)? (?:for|until) ", "", plain_name(n), flags=re.I)
                                   for n in (names or []))) or A_COMMAND


#: A sentence with a piece of a shell script in it.
_SCRIPT = re.compile(r"\$[\w({]|&&|\|\s*\w|\w=[$~\"'/]|;\s*(?:do|done|then|fi)\b")


def has_script(text: str) -> bool:
    """Whether words meant for a person carry a command's code."""
    return bool(_SCRIPT.search(str(text or "")))


#: A commit id said in words meant for Rouh (`deployed`), taken out of what a person reads.
COMMIT = re.compile(r"\s*\b(?:commit\s+)?[0-9a-f]{7,40}\b", re.I)


#: A commit id that is the subject of what follows it: "fdcb193 is on main".
_COMMIT_SUBJECT = re.compile(r"\b(?:commit\s+)?([0-9a-f]{7,40})\b(?=\s+(?:is|was|has|went)\b)", re.I)


def no_commits(text: str) -> str:
    """`text` with any commit id taken out, for a report a person reads.

    A commit that is what a sentence is about ("so fdcb193 is on main") becomes "it", so the
    sentence still reads once the id is gone (trial 1266, 9 December 2026: "so is on main")."""
    text = _COMMIT_SUBJECT.sub(lambda m: "it" if re.search(r"\d", m.group(1)) and re.search(
        r"[a-f]", m.group(1), re.I) else m.group(0), str(text or ""))
    out = COMMIT.sub(lambda m: "" if re.search(r"\d", m.group(0)) and re.search(r"[a-f]", m.group(0), re.I)
                      else m.group(0), str(text or ""))
    return " ".join(out.split()).replace(" .", ".").replace(" ,", ",").strip()


def chat_address(chat: str) -> str:
    """A conversation's address inside Rouh (`addressing`), or ""."""
    return f"/chat/{quote(str(chat), safe='')}" if chat else ""


def chat_link(public_url: str, chat: str) -> str:
    """A conversation's address from outside this machine, or "" without one."""
    base = str(public_url or "").rstrip("/")
    return f"{base}{chat_address(chat)}" if base and chat else ""


def run_address(run_id: str) -> str:
    """A run's own page inside Rouh (`addressing.KINDS`)."""
    return f"/run/{quote(str(run_id), safe='')}" if run_id else ""


#: What the link to a finished job's own page says: for one that wrote code, and for any other.
CODING, HOW_DONE = "Coding details", "See how it was done"


def run_words(coded: bool) -> str:
    """What a finished job's link to its own page says, wherever it is drawn."""
    return CODING if coded else HOW_DONE


def task_address(folder: str) -> str:
    """A task's, a subtask's or a workspace page's address inside Rouh, by its folder."""
    folder = str(folder or "").strip("/")
    return "/task/" + quote(folder, safe="/") if folder else ""


#: The four places a finished run can lead, in the order Petar listed them, each with the
#: word its button says; the run's is `run_words`. The page it made was "Visual explainer" until fr_fab4f066ea28.
RUN, CHAT, TASK, VISUAL = "run", "chat", "task", "visual"
LABELS = {CHAT: "Chat", TASK: "Task", VISUAL: "Page"}


def _in_workspace(rel: str) -> str:
    """A changed file as a path inside the workspace, or "" for one outside it.

    A run of the workspace names its files from the workspace's top already; a run of
    Rouh's own code names them from the repository's, where the workspace is `workspace/`.
    """
    from . import pages

    parts = [p for p in str(rel or "").strip().split("/") if p]
    if len(parts) > 1 and parts[0] == "workspace" and parts[1] in pages.TOPS:
        parts = parts[1:]
    if not parts or parts[0] not in pages.TOPS or ".." in parts:
        return ""
    return "/".join(parts)


def _task_folder(st, folder: str):
    """The deepest task or subtask whose folder holds `folder`, as (folder, row or None).

    A row first; a step folder no row has heard of yet is still a subtask with a page of
    its own (`objectindex._step_on_disk`), so one shaped like a step inside a task is taken
    as it is. ("", None) when no folder above it is one.
    """
    from . import steps

    parts = [p for p in str(folder or "").split("/") if p]
    while len(parts) > 1:
        here = "/".join(parts)
        row = st.by_folder("task", here) if st is not None else None
        if row is not None:
            return here, row
        if (steps._STEP_NAME.match(parts[-1]) and len(parts) > 2
                and steps._TASK_NAME.match(parts[-2])):
            return here, None
        parts.pop()
    return "", None


def _task_words(folder: str, row) -> str:
    """What the Task button opens, said in full for its hover and a screen reader."""
    title = str(getattr(row, "title", "") or "").strip()
    number = getattr(row, "number", None)
    name = posixpath.basename(folder)
    step = name.split(".", 1)[0] if "-" in name.split(".", 1)[0] else ""
    if step:
        what = f"step {step}"
    elif number is not None:
        what = f"{_w("task ")}{number}"
    else:
        what = _w("the task")
    return f"Open {what}" + (f": {title}" if title else "")


def destinations(run_id: str, *, chat: str = "", page: str = "", files=(),
                 coded: bool = False) -> list[dict]:
    """Every place a finished run leads, when it is connected to the task system, or [].

    The run's own page, Chat, Task and Page, in that order, each a `{"to", "label", "href",
    "title"}` and each only where it is there: the chat it reports into (`runs.report_chat`,
    which is "" for a chat since deleted), the most specific task it worked on, and the page
    it made. Which task is the first of: the subtask its page is in, the deepest task its
    changed files are in, the task that owns the run, the task whose chat asked for it.

    [] when there is no task and no page, which leaves the run its one link as before.
    Never raises.
    """
    try:
        return _destinations(run_id, chat=chat, page=page, files=files, coded=coded)
    except Exception:
        log.exception("where run %s leads could not be worked out", run_id)
        return []


def _destinations(run_id: str, *, chat: str, page: str, files, coded: bool) -> list[dict]:
    from . import owning

    st = owning.store()
    page = _in_workspace(page) if page else ""
    made = [f for f in (_in_workspace(f) for f in files or ()) if f]
    if not page:
        # A page it made without saying so: a step's explainer, or a step's own page.
        html = [f for f in made if posixpath.basename(f).lower() in ("explainer.html",
                                                                      "index.html")
                and _task_folder(st, posixpath.dirname(f))[0]]
        html.sort(key=lambda f: (posixpath.basename(f).lower() != "explainer.html", f))
        page = html[0] if html else ""

    folder, row = ("", None)
    if page:
        folder, row = _task_folder(st, posixpath.dirname(page))
    if not folder and made:
        found = [_task_folder(st, posixpath.dirname(f)) for f in made]
        found = [f for f in found if f[0]]
        if found:
            folder, row = max(found, key=lambda f: (f[0].count("/"),
                                                   sum(1 for g in found if g[0] == f[0])))
    if not folder and st is not None and run_id:
        owner = st.owner_of("run", run_id)
        if owner and owner[0] == "task":
            row = st.get_task(owner[1])
            folder = str(getattr(row, "folder", "") or "") if row is not None else ""
    if not folder and chat:
        from . import conversations

        row = conversations.task_of(chat)
        folder = str(getattr(row, "folder", "") or "") if row is not None else ""

    if not folder and not page:
        return []
    out = [{"to": RUN, "label": run_words(coded), "href": run_address(run_id),
            "title": "Open what the job did, step by step, and how it ended"}] if run_id else []
    if chat:
        said = "the chat it reported into"
        out.append({"to": CHAT, "label": LABELS[CHAT], "href": chat_address(chat),
                    "title": f"Open {said}"})
    if folder:
        out.append({"to": TASK, "label": _w(LABELS[TASK]), "href": task_address(folder),
                    "title": _task_words(folder, row)})
    if page:
        out.append({"to": VISUAL, "label": LABELS[VISUAL], "href": task_address(page),
                    "title": "Open the page it made"})
    return out


def asked(brief: str) -> str:
    """What a run was asked, from its brief: the request, without what Rouh added.

    Rouh adds sections of its own under the request - which task it belongs to
    (`starting.with_its_task`), the rules of its workspace - each under a
    heading of its own, so the request is what comes before the first of them.
    """
    text = str(brief or "").strip()
    cut = text.find("\n\n## ")
    if cut > 0:
        text = text[:cut].strip()
    text = " ".join(text.split())
    if len(text) > ASKED_MOST:
        text = text[: ASKED_MOST - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def changed(*, page: str = "", sha: str = "", files=(), branch: str = "",
            where: str = "") -> list[str]:
    """What a run made, as the lines the card lists, or [] for nothing."""
    out: list[str] = []
    if page:
        out.append(f"The page {page}")
    if sha:
        on = f"the branch {branch}" if branch else (f"{where}'s main" if where else "main")
        out.append(f"Commit {str(sha)[:7]} on {on}")
    files = [str(f) for f in files or () if f]
    if files:
        named = ", ".join(files[:FILES_NAMED])
        more = len(files) - FILES_NAMED
        count = f"{len(files)} file" + ("" if len(files) == 1 else "s")
        out.append(f"{count}: {named}" + (f" and {more} more" if more > 0 else ""))
    return out


def facts(run_id: str, *, ended: str, why: str = "", page: str = "", sha: str = "",
          files=(), branch: str = "", where: str = "", **_) -> dict:
    """What a report knows and no longer shows (Petar, 4 December 2026): what it was asked, how
    it ended, and what it changed, commit and files included. Kept with the card, on the run and
    in the lander's result for Rouh and its jobs; never drawn. Never raises."""
    out: dict = {"ended": ENDED_WORDS.get(ended, ended.capitalize() or "Ended")}
    try:
        from . import runs

        row = runs.get(run_id) if run_id else None
        said = asked(getattr(row, "brief", "") if row is not None else "")
        if said:
            out["asked"] = said
    except Exception:
        log.exception("what run %s was asked could not be read", run_id)
    why = " ".join(str(why or "").split())
    if why:
        out["why"] = why
    made = changed(page=page, sha=sha, files=files, branch=branch, where=where)
    if made:
        out["changed"] = made
    return out


def footer(run_id: str, *, ended: str, why: str = "", page: str = "", sha: str = "",
           files=(), branch: str = "", where: str = "", touched=(),
           coded: bool = False) -> list[dict]:
    """The foot of a run's report card: what did not go to plan, when it did not end done, and
    its links.

    `ended` is one of `DONE`, `FAILED` and `STOPPED`; `why` says what stopped it or what went
    wrong, and is said under "Didn't go to plan" for a report that did not end done: the title
    already says how it ended, so "Ended" is not said again. `touched` is every file it changed,
    which says which task it worked on and is not listed. What it was asked and what it changed
    are not drawn any more (`facts`). `coded` is whether it wrote code, which names the link to
    its own page (`run_words`). Never raises: a report without its foot is still a report.

    The links are the run's places (`destinations`) but its chat, which is the
    chat this card is in: the run, the task it worked on, the page it made.
    """
    blocks: list[dict] = []
    try:
        from . import runs

        why = " ".join(str(why or "").split())
        if why and ended != DONE:
            blocks.append({"block": "text", "label": "Didn't go to plan",
                           "text": OPEN + " " + why[:1].upper() + why[1:]
                                   + ("" if why.endswith(".") else ".")})
        places = destinations(run_id, chat=runs.report_chat(run_id) if run_id else "",
                              page=page, files=list(touched or ()) or list(files or ()),
                              coded=coded)
        if places:
            words = {RUN: run_words(coded), TASK: _w("Open the task"),
                     VISUAL: "Open the page"}
            for to in places:
                if to["to"] in words:
                    blocks.append({"block": "link", "text": words[to["to"]],
                                   "href": to["href"]})
            return blocks
        if page:
            blocks.append({"block": "link", "text": "Open the page",
                           "href": "/task/" + quote(str(page).strip("/"), safe="/")})
        if run_id:
            blocks.append({"block": "link", "text": run_words(coded),
                           "href": run_address(run_id)})
    except Exception:
        log.exception("the foot of run %s's report could not be written", run_id)
    return blocks
