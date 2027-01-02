"""The design standard: one way to design everything a person sees, in two tiers (task 169).

‹Owner›, 7 November 2026: "can we setup our standard build process for anything, including gene
therapy, to be utilizing a design process that follows v2 full. Include corrected bb-local-design,
skill.md, craft, and always give the necessary journeys. One change I want to make though - only
need 1 single copy, not three." And, answering three questions: "1. Directly to production 2. Put
all instructions for small changes, just no need for loops 3. Yes ... Explainers should follow those
standards also."

Design test 3 (task 169, step 169-09) showed what closes the gap to Claude Design: the full brief
with the journeys, journeys before pages, the design guide, and looking at your own work. So:

- **Every agent is told it** (`for_runs`, after the agent instructions, from
  `agent_instructions.block`): the two tiers, chosen by the agent and never asked, one direction,
  journeys always derived and never asked for, the guide read at run time, and the record below.
- **Every build of Rouh's code is told it again in its brief** (`stage_section`, from
  `starting.start`, for gene therapy and every run that changes Rouh: the nightly feature run,
  growing a drafted gene, a case fix, the nightly refactoring, delegate_task).
- **Ask AI and the comment pass, which change a page in one model call**, are told the small tier
  (`FOR_PAGE_EDITS`): they have no browser to check with, and say so.
- **Landing checks it** (`check`, the `design` check of `rouh/buildchecks.py`, the one list of checks
  every route runs: `land.sh`, `bin/rouh-land` in the containers' worker, which sends the record with
  the change, and `rouh/codechanges.py` in the core for every proposal, `rouh-propose`'s included, so a
  change with no record is refused there too): a change to the screen lands only
  with a clean design record (`tools/design/record.py`): every journey met, no fault at 1440 or
  390 px, and on the full tier a critic round with no blocker left.

**The guide is private and never in this code.** Anthropic's `craft.md` and the design rules of its
Design type's SKILL.md have no published licence: they are a private copy for the person's own
jobs, in the workspace's `.claude/skills/bb-local-design/reference/claude-design-type/`. Rouh is
going open source (task 130) and the Gene Pool shares genes, so neither file nor its text is in
this repository; agents read them where they are (`find_skill`), and without them fall back to
the Apache-licensed frontend-design skill and the rules written here, and say so.

**And it has to be good to look at** (30 December 2026). ‹Owner›: "The default designs coming are not
pretty." Step 169-14 had found why on 8 November: every rule here asked for journeys, completeness and
restraint, none for a page anybody would enjoy, and nothing about looks could stop a design. So agents
are now told "The look", the skill's critic gives looks a mark and calls one under 7 a blocker, and the
explainers' own house look is a file of the skill (`bb-visual-explainer/look/house.css`) that the page
builder puts into every new page.

**And it is measured against what the person calls beautiful** (1 January 2027). ‹Owner›, of Travel, which had
passed all of the above the day after the dream journal had been sent back and then praised: "it is fully ugly
... Everything we do needs to be highest design quality". Three causes, all here: nothing told the build to read
what ‹he› had said about looks the day before; "a new screen keeps Rouh's own colours and typeface" forbade
the world of its own that made the journal beautiful; and its critics marked it alone, 7.5 where 7 passes,
beside nothing. So a brief now quotes ‹his› verdicts (the skill's `taste.md`), an app gets a world of its own,
and the last critic round sets the screen beside the best one ‹he› has praised and answers each complaint:
below it, or a complaint ‹he› would make again, does not land (`beside_wrong`).

This module is the standard library only, so `land.sh` can run its check from a bare copy.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path

log = logging.getLogger(__name__)

#: The two tiers. The agent picks one; ‹owner› is never asked which.
TIERS = ("full", "small")

#: Where the design skill lives in the person's workspace, the one home for it.
SKILL = ".claude/skills/bb-local-design"
#: Anthropic's design guide, private: read where it is, never copied.
PRIVATE_GUIDE = ("reference/claude-design-type/craft.md",
                 "reference/claude-design-type/design-rules-from-SKILL.md")
#: The fallback that may be shared (Apache License 2.0).
OPEN_GUIDE = "reference/frontend-design/frontend-design-SKILL.md"

#: What counts as the screen in Rouh's code: a change here is a change a person sees.
SCREEN_PATHS = ("rouh/static", "rouh/templates", "one/static", "one/templates")
#: Inside those, what a person never sees.
NOT_SCREEN = (".d.ts", ".md", ".map")
#: A new screen file, which is always the full tier: a new script, style sheet or template, as the
#: standard says. A new picture (an icon, a favicon, an image a page shows) is a change to an existing
#: screen, and takes the tier of that change (1 December 2026: the favicon from rouh.land was held as
#: a new screen).
NEW_SCREEN = (".js", ".mjs", ".css", ".html")

#: The record of a design, in a checkout (`tools/design/record.py`).
RECORD = ".design/record.json"

#: Where a full-tier design is kept with the code it is for, committed: `designs/<screen>/`. Petar,
#: 28 November 2026: the Apps screens landed with their brief, journeys and critic rounds only in the
#: run's own `.design/`, which went with its checkout, so nobody could see them and the code had been
#: written before them. A full-tier change lands only with this folder at the commit it pushes.
DESIGNS = "designs"
#: What that folder holds, every one of them, plus at least one direction `a-<name>/index.html`.
DESIGN_FILES = ("brief.md", "journeys.md", "ia.md", "states.md", "loop-log.md", "HANDOFF.md")

#: A commit line that says a change to the screen's files changes nothing a person sees.
NONE_LINE = "Design: none"

#: At most this many critic rounds on the full tier.
MOST_ROUNDS = 3

#: A record started by a record.py that knows every-state shots and the subtraction round (20 December
#: 2026). Landing asks for both only of such a record, so a run that began before it is not stranded.
TASTE = 2
#: A record started by a record.py that also knows the comparison with the best screen (1 January 2027).
BESIDE = 3

#: Measured aims for the full tier, per screen (task 169, test 3 and ‹owner›'s brief).
AIM = "about 45 to 60 minutes and about 15 dollars a screen"


# --- what agents are told ---------------------------------------------------------------------

FOR_AGENTS = f"""\
## Design: one standard for everything a person sees

Everything that you build or change that a person sees follows one design process. This includes a screen or page of Rouh, a gene's screen, a fix on a screen, and the pages of the workspace (visual explainers, task and step pages, research pages). It is "v2-full" from task 169 (design test 3, step 169-09), with one change from ‹owner›: make **one** design direction, never two or three. Make more only when ‹he› asks for more in ‹his› own words. A change that has no screen is not affected.

**Pick the tier yourself. Never ask ‹owner› which tier.**
1. **Full tier**, for a new screen or page, or one you rework (its structure, its navigation or one of its journeys changes):
   1. Journeys first. Before you build anything, write `journeys.md` in the person's words: where each journey starts, the question in the person's head, the data that answers it, the action, and a target such as "1 click, 5 s". Get the journeys from the request and the existing screens (5 to 8 for a screen). Never ask ‹owner› for them. If ‹he› named journeys, they are the spine, in ‹his› order and ‹his› words.
   2. Then the page structure (`ia.md`), the full brief (`brief.md`: what it is, who comes and how often, the journeys, the freedom to rethink the pages, the must-keep list, the style, the real counts and the settled words, and, word for word and numbered, what ‹owner› has said of the looks of earlier screens: the skill's `taste.md`, and ‹his› newest words in the chats and the record of the app nearest to this one), and the awkward real states (`states.md`, MUST and SHOULD). Navigation, tab names and the page list are not fixed unless ‹owner› says so; data, data names, decision names and the must-keep items are.
   3. Build ONE direction as one self-contained HTML file, after you read the guide (below). Check it with the skill's `shoot.mjs` at 1440 and 390 px, dark and light, and fix what it finds.
   4. Critic rounds: one new helper (not a fork) per round, given the skill's `critic-prompt.md` word for word, with only the brief, journeys, states, the guide's paths and the screenshots of every state (below). It judges journeys first and must-keep items second. Every round sets this screen beside the best one ‹owner› has praised (named in `taste.md`), at a phone's size, marks both by the same measure, and goes through ‹his› numbered complaints one by one: lower than that screen, or a complaint ‹he› would make again, is a blocker. Fix and repeat until a round finds no blocker, at most {MOST_ROUNDS} rounds.
   5. The subtraction round (below), once.
   6. Write the handoff with tokens for both themes (`HANDOFF.md`). Then build it into the real code, prove it in the browser, and land it.
   Aim: {AIM}. Write down the time and the cost that you really used.
2. **Small tier**, for a change on an existing screen or page: a label, a button, a field, a fix. The same instructions in full, with NO critic loop: read the guide; write in `journeys.md` the journeys that the change touches, with their targets, and the must-keep items it touches; follow the existing look and tokens of the screen and do not restyle the rest; then check the changed screen at 1440 and 390 px, dark and light, in every state (below), fix what the check finds, and do the subtraction round once.
3. Workspace pages (explainers, task and step pages, research pages) use the skill's own tiers for them, all with no critic loop.

**Every state, then one round that subtracts (both tiers).** Each of our rules adds something (a shape, a label, words for a screen reader), and our checks used to look at a screen only fresh, so together they let clutter through: the chat's suggested replies, 20 December 2026, kept "Not chosen" on every option nobody picked and "Sent" beside the tick, and it showed only once they were answered and repeated up the chat. So shoot each changed element in every state it can reach (untouched, after the person acts on it, closed or expired, and repeated further up a history: old chat turns, past items) and judge each like the fresh one. Then give one new helper (not a fork) the subtraction prompt at the end of the skill's `critic-prompt.md`, with those shots and nothing about how it was made: it lists every label, badge, word and element that could go with the meaning still clear. Remove each, or write why it stays; noise you added is a failure, like a missed journey. It is one round, never a loop.

**The look.** ‹Owner›, 30 December 2026: "The default designs coming are not pretty." A page that works and looks plain is not done. Before you build anything new, decide three things and write them beside the journeys: the **one picture** that tells the answer at a glance and takes about a third of the first screen (a number set very large, a chart, a photo, a drawing of what leads to what, the real thing shown big); the **one colour**, from the subject, used solid in one place on a quiet ground; and a **headline** that is the answer in about nine words. Then: real contrast of size (the headline at least three times the text, few sizes, far apart); space on purpose (what belongs together close, what does not far apart, edges that line up, the content placed in the whole width and never a narrow strip beside an empty half); one loud thing and the rest quiet; fills rather than outlines, and no box in a box. Never: labels in small capitals or monospace (monospace is for code); a letter, a number or an emoji as an icon; a file name, a task number or a "made from" line at the top of a page; a row of equal grey cards because it is easy; a screenshot shrunk until nobody can read it; a first screen with only words on it. A workspace page gets its type, colours and spacing from the house look of `bb-visual-explainer`, so do not write your own: your work is the picture, the headline and what to leave out. **An app of its own** (a place the person goes to for one part of life, such as dreams, travel or health, not a list or a setting of Rouh's) gets a world of its own, from its subject and unlike the other apps': its own painted or drawn pictures in one style, its own letters, ground and shapes for buttons, something that moves, one header that belongs to the picture, and a detail made of the person's own data. Pictures are painted on the person's own plan, so they cost nothing more (`one/codex_draw.py`); reusing another app's parts, or Rouh's stock look, is how an app comes out plain. Every other new screen inside Rouh keeps Rouh's own colours and typeface (the tokens at the top of `rouh/static/app.css`, never a grey or black of its own: the midnight look, `rouh/static/midnight.css`, reaches a screen only through them) and owes the rest of this list; a small change keeps its screen's look and leaves the place it touches lined up and no plainer than it was. When it is built, look at the shots as pictures before you read a word: does the eye land on the answer, is it understood at least as fast as a plain page would be (charts to scale, their parts named, the part that explains the answer the strongest), and would ‹owner› show this to a friend? If not, change the picture or take away what surrounds it. On the full tier the critic marks looks out of 10, and under 7 is a blocker.

**The guide, which you read at run time.** The design skill `bb-local-design` is in ‹owner›'s workspace, at `{SKILL}/`: its `SKILL.md`, `critic-prompt.md`, `brief-template.md`, scorecard, `shoot.mjs`, `fonts.conf` and `reference/`. In a checkout of Rouh's code, `python3 tools/design/record.py skill` finds it and says where it is. Read these each time, before you design: the skill's `SKILL.md`; `taste.md`, what ‹owner› has called ugly and beautiful, in ‹his› own words (add to it, in the same turn, when ‹he› says something new about looks); Anthropic's design guide, `{PRIVATE_GUIDE[0]}` and `{PRIVATE_GUIDE[1]}`; `{OPEN_GUIDE}`; and `reference/extra-checks.md`.
- Anthropic's two guide files have no published licence. They are a private copy for our own jobs. Read them where they are. Never copy them or their text into Rouh's code, a commit, a gene, a page, a step's files, anything that the Gene Pool sends, or anything that is published or shared.
- If they are not there, use frontend-design and the rules in this section, and write in your report: "Design guide: not found, used frontend-design and Rouh's own rules."
- Use no leaked prompts. Make no Anthropic artifacts: the output is plain HTML in our own code and pages.

**Rules for every build.** One self-contained page that makes no network requests (no CDN, no Google Fonts). All data in one object, so every count agrees on every view. Tokens as CSS custom properties, for both themes. One accent colour. Semantic colours differ in lightness and come with a shape or a label, and are never the colour of a button or the brand. A state is said once: one the screen already makes plain (a tick, an option that is gone, a folded row) gets no label, because a label is read on every visit and repeats down every history. One primary button for each view. Each view starts with a headline sentence, then summary visuals, then detail. Real buttons, links and labelled inputs, touch targets of at least 44 px, and a visible focus. A designed empty state, never a blank box. It works at 390 px with no sideways scroll. No left-border cards, gradient washes or emoji.

**Red dots are breadcrumbs.** ‹owner›, 15 December 2026: "you have a dot in an overall button. You click it. There you have five sections, whichever contains the active thing has a red dot, you click it and you get to the item with red dot." A red dot or red count on anything that opens other things (the menu button, a box of the rail, a link, a tab, a section, a folded group) is never set by its own count: it is shown only while something inside it carries a red dot, and every level down to the item that caused it carries one, so following the red always ends at that item. The red count and the marked items agree; with nothing marked inside, nothing is red outside. In Rouh's page: mark an item with an element carrying `data-dot` (or the rows' `sb-row-dot`, which a gene's link gets from `nav.marks`); the rail's boxes and the menu button take their red from those by themselves (`dotsRoll` in `rouh/static/app/navgroups.js`), never from code of the gene's own; a page that a red link opens says so with `data-dots-for="<that link's id>"` and marks its items. `RouhDots.audit()` lists every break, and the screen check (`record.py screens`) fails on one ("red dot that leads nowhere"). Grey counts and other colours are information, not a call to look, and are not red.

**Everything that can be held says what it is.** ‹owner›, 15 December 2026: "make sure none are empty like that." Every button, link, tab, summary or menu choice a person can hold on Rouh's page has an entry in `rouh/hold_help.json` that someone who reads only it can act on, and that says more than its label: a control drawn once has its id in the entry's `at`; controls drawn by script, many of a kind (a row's lock, a message's clock), share one entry whose `at` is a class selector, with `own_name` when each should be named by its own label. The screen check (`record.py screens`) fails on a control a hold would explain with nothing of its own ("held for help with no explanation of its own", `RouhHoldHelp.audit()`), and `python -m rouh.hold_help` on an entry that says too little.

**Nothing explains itself on a hover.** ‹owner›, 26 December 2026: "it is hard NOT positioning your mouse somewhere where things won't popup ... everything is labeled with details, but that should be paired with intentionality". Resting a mouse on something never opens an explanation: no `title`, no tooltip of our own, no card on `mouseover` or `:hover`. What a thing has to say goes in `data-about` and its entry in `rouh/hold_help.json`, and is read by holding it, with a mouse as with a finger, or by ? and a click; an icon's name for a screen reader goes in `aria-label`. A highlight, a control that appears on a row and a menu's submenu are not explanations. The `hover` check of `rouh/buildchecks.py` (`python -m rouh.hover_guard`) refuses one a change adds; a line that listens to a hover for something else says so with `hover: <why>` in a comment.

**A chat's title header is solid where the side bars show, and floats where they do not.** ‹owner›, 30 December 2026: "On desktop we have plenty screen, doesn't need to be transparent. Mobile depends on whether we are in writing mode or reading mode (reading mode has side/bars, writing mode has none-clean)". It is settled, and it replaces the rule of that same morning (see-through at every width): never ask about it, and never trade it for something else you are fixing. On a computer and a tablet, and on a phone while the bars for parent and side chats show, the head is one solid bar from end to end, above those bars, with nothing of the conversation behind it. On a phone without those bars (the keyboard is up) there is no bar: the title and the buttons are pills with a thin edge, and the conversation scrolls behind them up to the top of the glass, more blurred and a little darker towards the top. Every button of the head has one look (`rouh/static/app.css`, "the head of a chat: a solid bar, or floating pills"), so a new one takes it and none is styled on its own. The `head` check of `rouh/buildchecks.py` (`python -m rouh.chat_head_guard`) refuses a change that breaks it, and `record.py screens` looks at the real chat at four widths, scrolled, whatever screen you changed.

**Every page loads in under a second.** ‹owner›, 20 December 2026: "you can't pull 11000 objects at once and all their related data. this should be a rule of hte SDLC". No page and no reading behind it loads a whole collection with its related data. Lists are paged or windowed (a first page of about 40, then "Show more", with the total said); every count, sum and group is done by the database, and a sum over a whole collection is computed once and kept until the data under it changes; related data is read only for the rows on screen, in one query each, never one query a row. Measure it on the real amount of data (a copy of the live tables in a test world, never committed) before and after: every page under 1 s from a press inside Rouh, signed in, in a real browser, and say the numbers. In Rouh's code the `bounds` check of `rouh/buildchecks.py` (`python -m rouh.read_bounds`) refuses a reading the change adds that turns a whole collection into rows with no slice, count or group; a reading that is truly small says why on its line with `# bounded: <why>`.

**The record, which landing checks (Rouh's code).** In a checkout of Rouh's code, keep the record of the design with `tools/design/record.py`, in `.design/` (never committed). The design files of the full tier are committed with the code, in `{DESIGNS}/<screen>/` (`brief.md`, `journeys.md`, `ia.md`, `states.md`, `loop-log.md`, `HANDOFF.md` and the direction `a-<name>/index.html`, with made-up names and data only, no screenshots), and copied to the task's step folder when the run has a task. The prototype comes before the code: run `designs {DESIGNS}/<screen>` before you change the screen's files, because landing refuses a full-tier change whose screen files were already changed when its prototype was first checked. A new screen file (a new script, style sheet or template) is always the full tier. `start --tier full|small --what "..."`, then `journey "<name>" --target "..." --met` (or `--missed`) for each journey, `designs <folder>` for the prototype of the full tier, `critic --round N --blockers K` after each critic round, `beside --with "<the praised screen>" --mine <mark> --theirs <mark> --complaints <how many> --again <how many ‹he› would make again>` from the last one, `states "<what changed>" --state <each state> --shot <its screenshot>` for every state you looked at, `subtract --found N --removed M [--kept "why"]` after the subtraction round, `screens --url <test world> --user <login> --password <password> <each changed address>` after the real code is built (it checks the real screens at 1440 and 390 px, dark and light), and `cost --usd <amount>`. Landing (the `design` check of `rouh/buildchecks.py`, which `./land.sh`, `rouh-land` in the containers and the core's check of every proposal all run) does not push a change to the screen (`rouh/static/`, `rouh/templates/`, `one/static/`) when the record is missing, when a journey is missed, when the screen check found a fault (sideways scroll, cut text, a panel that covers the page, a page that draws almost nothing, a script error, a broken image, a request to another site), when no state beyond the page's first look was recorded or the subtraction round is missing or left noise in without a reason, when a full-tier design has no critic round or still has blockers, when it was not set beside the best screen or came out below it, when a full-tier change has no committed `{DESIGNS}/<screen>/` folder or was built before its prototype, when a new screen file comes with only the small tier, or when the screen files changed after the check (that one alone the landing mends by itself: it checks the same screens again, in a test world of its own, on exactly the code it is about to push, and blocks only if that check finds a fault; it still saves time to run `screens` again yourself after your last screen edit). A commit that changes those files but truly changes nothing that a person sees (types, comments, a refactor that the screenshot comparisons prove) says so with a line `{NONE_LINE} - <why>` in its own commit message; the line covers only that commit's files.

Keep the tier, the journeys, the check's result at both widths, the states, what the subtraction round took away, the critic rounds, the time and the cost in the design record. In your last message say of them, in one plain sentence under How, only what the person would ask: that it was tried on a phone's and a computer's screen, light and dark, and whether everything they came to do there worked. A journey that was missed or a check that failed is said under Didn't go to plan, in everyday words. None of the names of this process belong in it."""

#: What a build of Rouh's code is told in its brief, after the standing text above.
BUILD_STAGE = f"""\
## Design

If this work changes anything a person sees, follow "Design: one standard for everything a person sees" in your instructions. Pick the tier yourself and do not ask: the full tier for a new or reworked screen (journeys and the look first, one direction, critic rounds until no blocker is left, at most {MOST_ROUNDS}, then the handoff), and the small tier for a change on an existing screen (the same instructions, no critic loop). On both, look at every state of what changed and do the one subtraction round. Keep the record with `tools/design/record.py` (`python3 tools/design/record.py skill` first): Landing reads it before it pushes a change to the screen. Then build it into the real code, prove it in the browser, and land it. Nobody approves it on the way. If nothing a person sees changes, this section does not apply."""

#: What Ask AI and the comment pass are told when they may change a page: the small tier.
FOR_PAGE_EDITS = (
    "\n\nA change to the page follows the design standard's small tier (task 169):\n"
    "- Work out the journey the reader's request serves: who comes to this part of the page and "
    "what they want to find or do there. Keep that journey quick and keep every journey the page "
    "already served working.\n"
    "- Keep what the page must keep: its recommendation, its numbers, its sources, any decision it asks for.\n"
    "- Follow the page's own look and tokens: its colours (its CSS custom properties), type, "
    "spacing, components and words. Do not restyle the rest. Make one version, not several.\n"
    "- Make what you add good to look at: lined up with what is round it, on the page's own sizes and "
    "spaces, one thing that stands out and the rest quiet. Prefer a large number, a bar or a drawing to "
    "another paragraph, and a fill to an outline. No labels in small capitals or monospace, no letter "
    "as an icon, no box inside a box.\n"
    "- Picture every state of what you change: before and after it is used, closed, and repeated "
    "further down the page. A state the page already makes plain (a tick, something gone) gets no "
    "label of its own; prefer taking a word away to adding one.\n"
    "- A red dot or red count on anything that opens other things is shown only while something "
    "inside it carries a red dot, level by level down to the item itself (red dots are breadcrumbs).\n"
    "- It must still work at 390 px wide with no sideways scrolling and nothing cut off, and at "
    "1440 px, in dark and light. Semantic colours come with a label or a shape. Real buttons and "
    "links. No left-border cards, gradient washes or emoji.\n"
    "- You cannot look at the page in a browser here, so say in your reply which widths and "
    "themes your change may affect.")


def for_runs(org: str = "") -> str:
    """The section every agent is told after its agent instructions. Always on: it is how Rouh
    builds, not a gene with a switch."""
    return FOR_AGENTS


def stage_section(brief: str) -> str:
    """What a build of Rouh's code is told in its brief, or "" for a run that changes no code (a
    trial the person asked for, which is a report to read)."""
    try:
        from . import trials

        if trials.BY_HAND in brief:
            return ""
    except Exception:  # noqa: BLE001 - the design stage is never worth a build
        log.exception("design: could not read whether this is a trial by hand")
    return BUILD_STAGE


# --- where the skill is -----------------------------------------------------------------------


def _git(args: list[str], cwd: Path | str | None = None) -> tuple[int, str]:
    try:
        got = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return got.returncode, got.stdout


def _candidates(root: Path) -> list[Path]:
    out = []
    for env in ("ROUH_DESIGN_SKILL",):
        if os.environ.get(env):
            out.append(Path(os.environ[env]))
    out.append(root / SKILL)                     # a run in the workspace itself
    for env in ("ROUH_WORKSPACE", "ROUH_ASSISTANT_REPO"):
        if os.environ.get(env):
            out.append(Path(os.environ[env]) / SKILL)
    out.append(Path.home() / "workspace" / SKILL)  # the worker's checkout of the workspace
    return out


def find_skill(root: Path | str | None = None) -> dict:
    """Where the design skill is, whether Anthropic's private guide is beside it, and where it was
    looked for. When no checkout of the workspace holds it, it is read out of the workspace's own
    repository (`ONE_WORKSPACE_ORIGIN`, the worker's read-only copy) into `.design/skill/` of this
    checkout, which is never committed."""
    root = Path(root or os.getcwd())
    looked = []
    for p in _candidates(root):
        looked.append(str(p))
        if (p / "SKILL.md").is_file():
            return {"path": p, "guide": all((p / g).is_file() for g in PRIVATE_GUIDE),
                    "open": (p / OPEN_GUIDE).is_file(), "looked": looked}
    origin = os.environ.get("ONE_WORKSPACE_ORIGIN") or os.environ.get("ROUH_WORKSPACE_ORIGIN") \
        or "/workspace-origin/workspace.git"
    looked.append(f"{origin} (main)")
    if Path(origin).exists():
        into = root / ".design" / "skill"
        rc, listing = _git(["--git-dir", origin, "ls-tree", "-r", "--name-only", "main", "--", SKILL])
        if rc == 0 and listing.strip():
            for name in listing.split():
                rel = name[len(SKILL) + 1:]
                rc2, body = 0, b""
                try:
                    body = subprocess.run(["git", "--git-dir", origin, "show", f"main:{name}"],
                                          capture_output=True, timeout=60).stdout
                except (OSError, subprocess.SubprocessError):
                    rc2 = 1
                if rc2 == 0:
                    dest = into / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(body)
            (root / ".design").mkdir(exist_ok=True)
            (root / ".design" / ".gitignore").write_text("*\n", encoding="utf-8")
            if (into / "SKILL.md").is_file():
                return {"path": into, "guide": all((into / g).is_file() for g in PRIVATE_GUIDE),
                        "open": (into / OPEN_GUIDE).is_file(), "looked": looked}
    return {"path": None, "guide": False, "open": False, "looked": looked}


def skill_report(found: dict) -> str:
    if not found["path"]:
        return ("The design skill was not found (looked in: " + "; ".join(found["looked"]) + "). "
                "Design guide: not found, used frontend-design and Rouh's own rules (the Design section of "
                "your instructions). Say so in your report.")
    p = found["path"]
    lines = [f"The design skill: {p}",
             f"  read: {p / 'SKILL.md'}",
             f"  critic prompt: {p / 'critic-prompt.md'}",
             f"  screenshot check: {p / 'shoot.mjs'} (fonts: {p / 'fonts.conf'})"]
    if found["guide"]:
        lines.append("  Anthropic's design guide (private: read it here, never copy it or its text anywhere): "
                     + ", ".join(str(p / g) for g in PRIVATE_GUIDE))
    else:
        lines.append("  Design guide: not found, used frontend-design and Rouh's own rules. Say so in your report.")
    if found["open"]:
        lines.append(f"  frontend-design (Apache 2.0): {p / OPEN_GUIDE}")
    if (p / "reference" / "extra-checks.md").is_file():
        lines.append(f"  extra checks: {p / 'reference' / 'extra-checks.md'}")
    return "\n".join(lines)


# --- the screen's files -----------------------------------------------------------------------


def is_screen(path: str) -> bool:
    return any(path == s or path.startswith(s + "/") for s in SCREEN_PATHS) \
        and not path.endswith(NOT_SCREEN) and "/vendor/" not in path


def screen_files(root: Path | str, since: str = "origin/main") -> list[str]:
    """The screen's files this checkout changes from where it branched off `since`, committed or not."""
    root = Path(root)
    rc, base = _git(["merge-base", since, "HEAD"], root)
    base = base.strip() if rc == 0 else since
    _, changed = _git(["diff", "--name-only", base, "--", *SCREEN_PATHS], root)
    _, new = _git(["ls-files", "--others", "--exclude-standard", "--", *SCREEN_PATHS], root)
    return sorted({p for p in (changed.split() + new.split()) if is_screen(p)})


def blobs_now(root: Path | str, files: list[str]) -> dict:
    """Each file's git blob as it is on disk now: what the commit about to be pushed must hold."""
    root = Path(root)
    out = {}
    for f in files:
        if not (root / f).exists():
            out[f] = "deleted"
            continue
        _, sha = _git(["hash-object", f], root)
        out[f] = sha.strip()
    return out


# --- the check before landing -----------------------------------------------------------------


def summary(rec: dict) -> str:
    j = rec.get("journeys") or []
    met = sum(1 for x in j if x.get("met"))
    s = rec.get("screens") or {}
    rounds = rec.get("critic") or []
    took = ""
    if rec.get("started"):
        took = f", {round((time.time() - rec['started']) / 60)} min so far"
    cost = f", ${rec['cost_usd']:.2f}" if rec.get("cost_usd") is not None else ""
    lines = [f"Design ({rec.get('tier')} tier): {rec.get('what', '')}{took}{cost}",
             f"  guide: {rec.get('guide', '?')} ({rec.get('skill') or 'no skill found'})",
             f"  journeys: {met} of {len(j)} met" + "".join(
                 f"\n    {'met   ' if x.get('met') else 'MISSED'} {x['name']} ({x.get('target', '')})" for x in j)]
    for d in rec.get("designs") or []:
        lines.append(f"  prototype check ({d['folder']}): {'clean' if d.get('ok') else 'FAULTS: ' + '; '.join(d.get('faults', [])[:4])}")
    for c in rounds:
        lines.append(f"  critic round {c['round']}: {c['blockers']} blocker(s)")
    if rec.get("beside"):
        b = rec["beside"]
        lines.append(f"  beside {b['with']}: {b['mine']:g} to {b['theirs']:g}, {b['again']} of {b['complaints']} complaint(s) would be made again")
    for st in rec.get("states") or []:
        lines.append(f"  states of {st['what']}: {', '.join(st.get('states') or [])} ({len(st.get('shots') or [])} shot(s))")
    sub = rec.get("subtract")
    if sub:
        lines.append(f"  subtraction round: {sub.get('found', 0)} found, {sub.get('removed', 0)} removed"
                     + (f"; kept because {sub['kept']}" if sub.get("kept") else ""))
    if s:
        lines.append(f"  screens: {s.get('faults', 0)} fault(s), {len(s.get('pages') or {})} page(s) at 1440 and 390 px, dark and light")
    else:
        lines.append("  screens: not checked yet")
    return "\n".join(lines)


def check(repo: Path | str, before: str, after: str, record: Path | str | None = None) -> tuple[bool, str]:
    """Whether a change may land as far as its design goes, and the sentence that says why."""
    ok, said, _stale_only = judge(repo, before, after, record)
    return ok, said


#: The exit of ``check`` when the only thing wrong is that screen files changed after the screen
#: check: a machine can mend that by checking the same screens again on the code that lands
#: (``record.py refresh``), and landing does, by itself (rouh/buildchecks.py, ``design``).
STALE_ONLY = 3


def judge(repo: Path | str, before: str, after: str,
          record: Path | str | None = None) -> tuple[bool, str, bool]:
    """``check``, and whether the record fails only because screen files changed after the screen
    check (an edit after it, or main's own change to the same file brought in by the replay onto
    main). Every other fault, a genuine design failure, is never "stale only"."""
    repo = Path(repo)
    rc, out = _git(["diff", "--name-only", before, after, "--", *SCREEN_PATHS], repo)
    if rc != 0:
        return True, "the design check could not read what changed, so it did not stop the landing", False
    changed = [p for p in out.split() if is_screen(p)]
    if not changed:
        return True, "the design check: no screen changed", False
    # A "Design: none" line covers only the screen files of its own commit (test run t-full, 7 November
    # 2026: one such line in any commit had let every screen change in the landing through).
    _, shas = _git(["rev-list", f"{before}..{after}"], repo)
    needs, said = set(), ""
    for sha in shas.split():
        _, body = _git(["log", "-1", "--format=%B", sha], repo)
        _, files = _git(["diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha], repo)
        line = next((ln.strip() for ln in body.splitlines() if ln.strip().startswith(NONE_LINE)), "")
        if line:
            said = said or line
        else:
            needs |= {f for f in files.split() if f in changed}
    if not needs:
        return (True, f"the design check: {len(changed)} screen file(s) changed, each in a commit that says "
                f"\"{said[:160]}\"", False)
    changed = sorted(needs)
    _, added = _git(["diff", "--name-only", "--diff-filter=A", before, after, "--", *SCREEN_PATHS], repo)
    new_files = sorted(p for p in added.split() if p in needs and p.endswith(NEW_SCREEN))
    path = Path(record) if record else repo / RECORD
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rec = {}
    first = changed[0]
    how = ("Follow the Design section of your instructions and keep the record with tools/design/record.py "
           "(start, journey, screens, states, subtract, and critic on the full tier), or, if nothing a person sees changes, say so in a "
           f"commit message line \"{NONE_LINE} - <why>\".")
    if not rec.get("tier"):
        return False, f"this changes the screen ({first}) and there is no design record in {RECORD}. {how}", False
    wrong = []
    journeys = rec.get("journeys") or []
    if not journeys:
        wrong.append("no journey is written down")
    missed = [x["name"] for x in journeys if not x.get("met")]
    if missed:
        wrong.append("journeys missed: " + ", ".join(missed))
    screens = rec.get("screens") or {}
    if not screens:
        wrong.append("the screens were not checked at 1440 and 390 px (record.py screens)")
    elif screens.get("faults"):
        bad = []
        for page, views in (screens.get("pages") or {}).items():
            for view, got in views.items():
                for f in got.get("faults") or []:
                    bad.append(f"{page} {view}: {f}")
        wrong.append(f"the screen check found {screens['faults']} fault(s), the first: " + (bad[0][:240] if bad else "?"))
    if rec.get("version", 1) >= TASTE:
        wrong += taste_wrong(rec)
    if new_files and rec.get("tier") != "full":
        wrong.append(f"{new_files[0]} is a new screen file, so this is the full tier, not the {rec.get('tier')} tier")
    if rec.get("tier") == "full":
        wrong += designs_wrong(repo, after, rec)
        rounds = rec.get("critic") or []
        if not rounds:
            wrong.append("the full tier has no critic round")
        elif rec.get("version", 1) >= BESIDE:
            wrong += beside_wrong(rec)
        if rounds and rounds[-1].get("blockers", 1):
            wrong.append(f"critic round {rounds[-1]['round']} left {rounds[-1]['blockers']} blocker(s)")
        designs = rec.get("designs") or []
        if not designs:
            wrong.append("the full tier's prototype was never checked with shoot.mjs (record.py designs)")
        elif not designs[-1].get("ok"):
            wrong.append("the prototype's last shoot.mjs check had faults")
    stale = []
    if screens:
        files = rec.get("files") or {}
        for f in changed:
            rc, sha = _git(["rev-parse", f"{after}:{f}"], repo)
            now = sha.strip() if rc == 0 else "deleted"
            if files.get(f) != now:
                stale.append(f)
        if stale:
            wrong.append(f"{len(stale)} screen file(s) changed after the screen check, the first {stale[0]}: run record.py screens again")
    if wrong:
        return (False, f"this changes the screen ({first}) and its design record does not pass: " + "; ".join(wrong)
                + ". " + how, bool(stale) and len(wrong) == 1)
    j = len(journeys)
    tail = f", {len(rec.get('critic') or [])} critic round(s), no blocker left" if rec.get("tier") == "full" else ""
    return True, (f"the design check ({rec['tier']} tier): {j} journey(s) met, no fault at 1440 or 390 px{tail}"), False


def beside_wrong(rec: dict) -> list[str]:
    """What is wrong with how a full-tier design stood beside the best screen ‹owner› has praised."""
    got = rec.get("beside")
    if not got:
        return ["the design was never set beside the best screen ‹owner› has praised (record.py beside)"]
    wrong = []
    if got.get("mine", 0) < got.get("theirs", 10):
        wrong.append(f"beside {got['with']} it is the lesser one ({got['mine']:g} to {got['theirs']:g})")
    if got.get("again", 1):
        wrong.append(f"{got['again']} complaint(s) already made about looks would be made again")
    return wrong


def taste_wrong(rec: dict) -> list[str]:
    """What is missing of the two checks of taste: every state looked at, and one round that subtracts.
    ‹Owner›, 20 December 2026, after the suggested replies kept "Not chosen" and "Sent" beside a tick:
    every rule had been followed and only the fresh state had been looked at."""
    wrong = []
    states = rec.get("states") or []
    if not states:
        wrong.append("no state of what changed was looked at beyond the page's first look "
                     "(record.py states: untouched, after acting, closed or expired, repeated further up)")
    sub = rec.get("subtract")
    if not sub:
        wrong.append("no subtraction round (record.py subtract)")
    elif sub.get("removed", 0) < sub.get("found", 0) and not (sub.get("kept") or "").strip():
        wrong.append(f"the subtraction round found {sub['found']} thing(s) to take away and {sub['removed']} went, "
                     "with no reason written for the rest (record.py subtract --kept)")
    return wrong


def designs_wrong(repo: Path | str, after: str, rec: dict) -> list[str]:
    """What is wrong with a full-tier design's committed folder, and its order, for the check."""
    repo = Path(repo)
    designs = rec.get("designs") or []
    if not designs:
        return []  # said by the check itself: the prototype was never checked
    folder = Path(designs[-1].get("folder", ""))
    try:
        rel = (folder if folder.is_absolute() else (repo / folder)).resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel = ""
    wrong = []
    if not rel.startswith(DESIGNS + "/") or rel.count("/") != 1:
        wrong.append(f"the prototype was checked in {folder}, not in a {DESIGNS}/<screen>/ folder of this repository "
                     f"(run record.py designs {DESIGNS}/<screen>)")
    else:
        _, listed = _git(["ls-tree", "-r", "--name-only", after, "--", rel + "/"], repo)
        have = {p[len(rel) + 1:] for p in listed.split()}
        missing = [f for f in DESIGN_FILES if f not in have]
        if not any(p.startswith("a-") and p.endswith("/index.html") and p.count("/") == 1 for p in have):
            missing.append("a-<name>/index.html")
        if missing:
            wrong.append(f"{rel}/ is not committed whole: it has no " + ", ".join(missing))
    first = rec.get("built_before_design")
    if first is None:
        wrong.append("the record does not say whether the screen was changed before its prototype (its prototype was checked by an older record.py: run record.py designs again)")
    elif first:
        wrong.append(f"the screen was built before its design: {first[0]} was already changed when the prototype "
                     "was first checked. Design first, then build")
    return wrong


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="The design check before a landing (rouh/buildchecks.py, design).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--repo", required=True)
    c.add_argument("--before", required=True)
    c.add_argument("--after", default="HEAD")
    c.add_argument("--record", default="")
    sub.add_parser("text")
    a = ap.parse_args(argv)
    if a.cmd == "text":
        print(FOR_AGENTS)
        return 0
    ok, said, stale_only = judge(a.repo, a.before, a.after, a.record or None)
    print(said)
    return 0 if ok else (STALE_ONLY if stale_only else 1)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["BUILD_STAGE", "STALE_ONLY", "judge", "DESIGNS", "DESIGN_FILES", "FOR_AGENTS", "designs_wrong", "taste_wrong", "TASTE", "FOR_PAGE_EDITS", "SCREEN_PATHS", "TIERS", "blobs_now", "check",
           "find_skill", "for_runs", "is_screen", "screen_files", "skill_report", "stage_section", "summary"]
