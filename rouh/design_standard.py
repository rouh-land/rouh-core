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
  journeys always derived and never asked for, and the record below.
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
  390 px, and on the full tier a direction, a stranger who is lost nowhere, somebody new who finds their way at least as well as
  today, and a critic round with no blocker left.

**Two directions, and the standard is Rouh's** (2 January 2027). The owner asked that whatever anybody builds
with Rouh comes out as the dream journal and Travel did, or as the midnight look did, by itself. Until then the
whole method was a skill in ‹his› own workspace, so every
other Rouh built from a thinner text. Now it is `rouh/design/`, in Rouh's own words, and each Rouh has all
of it: a World for an app, Midnight for everything else, and the way about decided and tested on strangers
before the looks. What it replaced here: "any other new screen keeps Rouh's own colours", and the
paragraphs that quoted ‹owner› to people who are not ‹him›.

**Ease of use weighs as much as looks** (2 January 2027). The owner, living with the two directions: a little more
weight went to design than to practicality; menus, sections and headings must be easy to find one's way by, with no
less design. Only looks had a mark, and the comparison that decided a landing was of pictures. So a screen people work
in starts with what they came for, somebody new does real things in it with each press counted (`rouh/design/walk.py`,
`ease_marks`), and landing refuses one that is harder to use than what it replaces, whatever it looks like.

**What stays private** is in the workspace's `.claude/skills/bb-local-design/`: `taste.md`, what the owner has
said of looks (every Rouh's owner has their own), and Anthropic's design guide, which has no published
licence: neither the guide nor its text is in this repository.

**Measured against what the person calls beautiful** (1 January 2027). Travel's first look had passed every
check and was called ugly: its brief held none of what had been said the day before, and its critics had
nothing to set it beside. So the last critic's comparison is in the record (`beside`), and landing asks for it.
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
#: The standard itself, in Rouh's own code, so every Rouh has the whole of it: the two directions, where
#: am I, the helpers' prompts, the brief, the screenshot check. The workspace's skill adds only what is
#: private: the owner's taste and Anthropic's guide.
STANDARD = "rouh/design"
#: The same, as the code that runs has it, for a run that is not in a checkout of Rouh's code.
STANDARD_AT = str(Path(__file__).resolve().parent / "design")
#: The two directions, and the exception.
DIRECTIONS = ("world", "midnight", "brand")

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
#: A record started by a record.py that also asks for the direction and the stranger's test (2 January 2027).
#: The owner had complained of the way about in the dream journal, in the Guide and then in all of them, each
#: time after it had been put into words, so landing asks for it.
WHERE = 4
#: A record started by a record.py that also counts ease of use (2 January 2027). The looks were marked and the way
#: about was asked of pictures, so a prettier screen that was slower to use than the one it replaced could land.
EASE = 5
#: What each of the two marks must reach, looks and ease of use. Neither makes up for the other.
PASS = 7
#: How far under today's mark is still the same: one newcomer, one step, one job of four.
CHANCE = 0.25

#: Measured aims for the full tier, per screen (task 169, test 3 and ‹owner›'s brief).
AIM = "about 45 to 60 minutes and about 15 dollars a screen"


# --- what agents are told ---------------------------------------------------------------------

FOR_AGENTS = f"""\
## Design: one standard for everything a person sees

Everything you build or change that a person sees follows one process: a screen of Rouh, a gene's screen, an app, a fix, a page of the workspace, a card. It comes out in one of two directions, at the level of the best ‹owner› has praised, and as easy to use as it is good to look at: two marks, and neither makes up for the other. A change with no screen is not affected.

**The standard is in Rouh's own code:** `{STANDARD}/` in a checkout of it, or `{STANDARD_AT}/` from any other run. Before you design, read `directions.md` (the two directions, where am I, menus and headings, redesigning a section, pictures) and `taste.md`, what ‹owner› has called ugly and beautiful, in the workspace at `{SKILL}/taste.md`. When ‹he› says something new about looks or getting about, add it there in the same turn; if the file is not there, begin it from the one in the standard. `python3 tools/design/record.py skill` says where everything is, and whether the workspace has more to read.

**The two directions.** You choose, from what the thing is, and never ask.
- **World:** an app, a place somebody goes to for one part of life (dreams, travel, health, money). A world of its own, unlike every other app: a named art tradition from its subject, one hero who travels through its pages, the picture as the page itself (on a screen people work in, its ground, edge and things, with the list first), its own letters, things to press made of that world, movement, and the person's own traces building up in it. Its pictures are painted on this Rouh's ChatGPT plan at no cost (`tools/design/paint.py --can` says whether there is one); only with none are they drawn in code, in a tradition that is flat by nature. Never a paid picture call.
- **Midnight:** everything else that is Rouh or that Rouh writes: general screens, settings, lists, the Guide, explainers, reports, cards. The midnight blue of rouh.land: the answer as a very large headline, one picture drawn from plain shapes (on a screen people work in, made of the rows themselves), the one main button of a screen yellow where that is switched on (at most one, none where nothing is the main step; Send, what is chosen, deleting and warning keep their colours), thin amber only for the person's own move. Inside Rouh it comes from the names at the top of `rouh/static/app.css`, never a fixed grey, black or blue. Nothing painted, and no metaphor to work out. A page that stands alone is also readable in light and on paper.
- Something made for a client or another brand follows that brand.

**Easy to find your way in, before any looks.**
- Where am I: which screen is home and why, at most two levels, one way back on each screen named after where it goes. Where a thing holds several of something, home is the list of them.
- On a screen people work in, what they came for is first under the title and fills at least two thirds of a phone's first screen; the character lives in the rest.
- Menus, sections and headings: names that say what is inside in the person's words, the most used first and in sight, rows that show how the thing stands, headings that tell the page when only they are read, a way to jump through a long page, the same thing in the same place everywhere.
- Somebody new does five to eight real things in it, each press counted by `rouh/design/walk.py`, against today's screen. Under 7 of 10, or worse than today, does not pass, however good it looks.
- Redesigning a section that exists starts from `before.md`: what people really do there and how often, where it goes wrong, the list of what must survive, and the structure today beside the new one. Change the structure, not only the surface.

**The tier.** You choose it, and never ask.
1. **Full,** for a new screen of Rouh, an app wherever it lives, or one whose structure, navigation or journeys change. In this order:
   1. `brief.md` (from the standard's template, with ‹owner›'s own words and ‹his› numbered complaints), `journeys.md` (where each starts, the question, the answer, the action, a target such as "1 press, 5 s"; you work them out, ‹he› is never asked), `ia.md` (the map), `states.md` (the awkward real ones), and `before.md` where a screen exists.
   2. Plain boxes that can be clicked: the stranger places each screen and the newcomer does the jobs, there and on today's screen, until nobody is lost and it passes.
   3. **One** direction as one HTML file, never two or three unless ‹he› asks. Look at it at 1440 and 390 px.
   4. The critic, a new helper each round, until no blocker is left, at most {MOST_ROUNDS} rounds. Each round sets it beside the best screen ‹he› has praised; lower than that, or a complaint ‹he› would make again, is a blocker.
   5. The stranger and the newcomer once more on the finished screens, and the subtractor once.
   6. `HANDOFF.md`, then the real code, proved in a browser, and landed.
   Aim: {AIM}.
2. **Small,** for a label, a button, a field or a fix on a screen that exists: the journeys it touches, the screen's own look and way of getting about (an old grey or black it touches becomes one of the names), every state looked at, the subtractor once. No critic.
3. **A page of the workspace** (an explainer, a report, research): the journeys, the map and the look in one short `designs/journeys.md`, the page looked at in both themes and both widths, the subtractor once. No critic.

The prompts for the four helpers are in `critic.md`, given word for word, to a new helper and never a fork.

**Change what was asked, and keep the rest.** A request about tones or colours ("darker", "calmer", "another blue") changes only those. No drawn part (a picture, a house, stars, a glow, a gradient) is removed, moved or left too faint to notice unless ‹owner› says so in ‹his› own words. Before you show it, set the screen before and after side by side and find every drawn part again at a glance; one that cannot stay without making the words hard to read is named in your last message, with why.

**Every state.** A screen that is right when fresh can be cluttered once used. Look at each changed element untouched, after the person acts, closed or expired, and repeated down a history. A state the screen already shows (a tick, an option that is gone) gets no label.

**Every build.** One self-contained page with no network requests. All data in one object, so counts agree. Colours as CSS custom properties. Real buttons, links and labelled inputs, at least 44 px to touch, a visible focus. A designed empty state. No sideways scroll at 390 px. No small-capital or monospace labels, no letter or emoji as an icon, no left-border cards, gradient washes or box in a box. A screenshot is never shrunk until nobody can read it. No file name, task number or "made from" line at the top of a page.

**Anthropic's design guide.** Where the workspace has it (`{SKILL}/reference/claude-design-type/`), read it there. It has no published licence: never copy it or its text into code, a commit, a gene, a page, a step's files or anything shared. Where it is not, the standard is whole without it, with `frontend-design/` beside it. Use no leaked prompts, and make no Anthropic artifacts.

**In Rouh's own page,** each held to by a check that says how to mend it; the whys are in `AGENTS.md`:
- **Red dots are breadcrumbs.** Something that opens other things is red only while something inside it is, level by level down to the item. Mark items with `data-dot` (or `sb-row-dot`), and a page a red link opens with `data-dots-for="<the link's id>"`; the boxes above take their red from those by themselves, never from your code. Grey counts are not a call to look.
- **Everything that can be held says what it is:** an entry in `rouh/hold_help.json` for every control, by its id, or a class with `own_name` for many of a kind, that says more than its label.
- **Nothing explains itself on a hover:** no `title`, no tooltip, no card. Words go in `data-about`, an icon's name in `aria-label`.
- **A chat's title header** is one solid bar on a computer, a tablet, and a phone while its side bars show; on a phone without them it is pills over the conversation. Settled: never ask about it or trade it.
- **Every page loads in under a second** on the real amount of data: lists come in pages of about 40 with the total said, counts are done by the database, and related data is read only for the rows on screen, in one query. Measure it before and after, and say the numbers.

**The record, which landing checks (Rouh's code).** Keep it with `tools/design/record.py`, in `.design/` (never committed); its own text at the top lists each command and what landing refuses. The full tier's design is committed in `{DESIGNS}/<screen>/` with made-up data and no screenshots, and is checked (`designs`) before the screen's own files change. Start with `start --tier full|small --direction world|midnight|brand --what "..."`, once. A new script, style sheet or template is always the full tier. A commit that changes those files and nothing a person sees says so with a line `{NONE_LINE} - <why>`.

In your last message say only, in one plain sentence under How, that it was tried on a phone's and a computer's screen and whether everything they came to do worked. What was missed goes under Didn't go to plan. None of the names of this process belong there."""

#: What a build of Rouh's code is told in its brief, after the standing text above.
BUILD_STAGE = f"""\
## Design

If this work changes anything a person sees, follow "Design: one standard for everything a person sees" in your instructions, and read `{STANDARD}/directions.md` in this checkout first. Choose the direction (a World of its own for an app, Midnight for everything else, a client's own brand) and the tier yourself, and do not ask. Decide and test how the person finds their way before the looks, and count it against today's screen: ease of use has a mark of its own, as heavy as the looks. Keep the record with `tools/design/record.py`: landing reads it before it pushes a change to the screen. Then build it into the real code, prove it in the browser, and land it. Nobody approves it on the way. If nothing a person sees changes, this section does not apply."""

#: What Ask AI and the comment pass are told when they may change a page: the small tier.
FOR_PAGE_EDITS = (
    "\n\nA change to the page follows the design standard's small tier (task 169):\n"
    "- Work out the journey the reader's request serves: who comes to this part of the page and "
    "what they want to find or do there. Keep that journey quick and keep every journey the page "
    "already served working.\n"
    "- Keep what the page must keep: its recommendation, its numbers, its sources, any decision it asks for.\n"
    "- Follow the page's own look and tokens: its colours (its CSS custom properties), type, "
    "spacing, components and words. Do not restyle the rest. Make one version, not several.\n"
    "- A request about tones or colours changes only those: no drawn part is removed or left too faint to "
    "notice unless the reader asks for that.\n"
    "- The page is in one of two looks. A page with a world of its own (its own pictures, letters and "
    "ground) keeps that world: what you add is made of the same things. Any other page of Rouh's is "
    "midnight blue and never black, its answer large, amber only for what waits for the reader, pictures "
    "drawn from plain shapes, and it also reads in light and on paper. A client's page keeps the client's look.\n"
    "- Keep the way about: a new part is on a page the reader can already find, with its name once, and "
    "leaves the way back where it was. Add no level and no second menu. Its heading says what is under it in the "
    "reader's words, and it stands where its use puts it: what is needed most often comes first.\n"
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


def standard(root: Path | str | None = None) -> Path:
    """The standard's folder: this checkout's own copy, else the one beside the code that runs."""
    here = Path(root or os.getcwd()) / STANDARD
    return here if (here / "directions.md").is_file() else Path(STANDARD_AT)


def find_skill(root: Path | str | None = None) -> dict:
    """What the workspace adds to the standard: the owner's taste, Anthropic's private guide, and, where there is
    one, the skill for its pages. When no checkout of the workspace holds them, they are read out of the
    workspace's own repository (`ONE_WORKSPACE_ORIGIN`, the worker's read-only copy) into `.design/skill/` of this
    checkout, which is never committed. A workspace with none of it is as it should be: the standard is whole."""
    root = Path(root or os.getcwd())
    looked = []
    for p in _candidates(root):
        looked.append(str(p))
        if (p / "SKILL.md").is_file() or (p / "taste.md").is_file():
            return _have(p, looked)
    origin = os.environ.get("ONE_WORKSPACE_ORIGIN") or os.environ.get("ROUH_WORKSPACE_ORIGIN") \
        or "/workspace-origin/workspace.git"
    looked.append(f"{origin} (main)")
    if Path(origin).exists():
        into = root / ".design" / "skill"
        rc, listing = _git(["--git-dir", origin, "ls-tree", "-r", "--name-only", "main", "--", SKILL])
        if rc == 0 and listing.strip():
            for name in listing.split():
                try:
                    body = subprocess.run(["git", "--git-dir", origin, "show", f"main:{name}"],
                                          capture_output=True, timeout=60).stdout
                except (OSError, subprocess.SubprocessError):
                    continue
                dest = into / name[len(SKILL) + 1:]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(body)
            (root / ".design").mkdir(exist_ok=True)
            (root / ".design" / ".gitignore").write_text("*\n", encoding="utf-8")
            if into.is_dir():
                return _have(into, looked)
    return {"path": None, "guide": False, "taste": None, "looked": looked}


def _have(p: Path, looked: list[str]) -> dict:
    return {"path": p, "guide": all((p / g).is_file() for g in PRIVATE_GUIDE),
            "taste": p / "taste.md" if (p / "taste.md").is_file() else None, "looked": looked}


def skill_report(found: dict, root: Path | str | None = None) -> str:
    at = standard(root)
    lines = [f"The design standard: {at}",
             f"  read first: {at / 'directions.md'} (the two directions, finding your way, pictures)",
             f"  the brief: {at / 'brief.md'}",
             f"  the four helpers' prompts: {at / 'critic.md'}",
             f"  more on craft: {at / 'frontend-design' / 'frontend-design-SKILL.md'} (Apache 2.0)"]
    if found.get("taste"):
        lines.append(f"The owner's taste, in their own words: {found['taste']}")
    else:
        lines.append(f"The owner's taste: nothing is written down yet. When they say how something looks, begin "
                     f"{SKILL}/taste.md in their workspace from {at / 'taste.md'}.")
    if found.get("guide"):
        lines.append("Anthropic's design guide (private: read it here, never copy it or its text anywhere): "
                     + ", ".join(str(found["path"] / g) for g in PRIVATE_GUIDE))
    if found.get("path") and (found["path"] / "SKILL.md").is_file():
        lines.append(f"For a page of the workspace: {found['path'] / 'SKILL.md'}")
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
             f"  direction: {rec.get('direction') or 'not said'}; the workspace adds: {rec.get('skill') or 'nothing'}",
             f"  journeys: {met} of {len(j)} met" + "".join(
                 f"\n    {'met   ' if x.get('met') else 'MISSED'} {x['name']} ({x.get('target', '')})" for x in j)]
    for w in rec.get("where") or []:
        lines.append(f"  where am I, on the {'finished screens' if w.get('finished') else 'plain boxes'}: "
                     f"{w['lost']} of {w['screens']} screen(s) lost; home is {w['home']}")
    for d in rec.get("designs") or []:
        lines.append(f"  prototype check ({d['folder']}): {'clean' if d.get('ok') else 'FAULTS: ' + '; '.join(d.get('faults', [])[:4])}")
    for c in rounds:
        lines.append(f"  critic round {c['round']}: {c['blockers']} blocker(s)")
    if rec.get("ease"):
        e = rec["ease"]
        lines.append(f"  ease of use: {e['mark']:g} of 10 over {len(e['jobs'])} job(s), "
                     + (f"today's {e['today']:g}" if e.get("today") is not None else "no screen today")
                     + "".join(f"\n    WORSE: {w}" for w in e.get("worse") or []))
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
        if rec.get("version", 1) >= WHERE:
            wrong += where_wrong(rec)
        if rec.get("version", 1) >= EASE:
            wrong += ease_wrong(rec)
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


def ease_marks(new: list[dict], today: list[dict] | None = None, fewest: list[int] | None = None) -> dict:
    """Ease of use out of 10, by arithmetic from what somebody new did (`rouh/design/walk.py report`), and where the new
    screen is worse than today's. A step is a press or a scroll: both are looking, deciding and moving. The jobs are in
    the order of how often they are done. `fewest` is the shortest way a job can be done, in steps, where whoever drew
    it knows one shorter than either newcomer took."""
    if today and [j["job"] for j in today] != [j["job"] for j in new]:
        raise ValueError("the two reports are not about the same jobs, in the same order")

    def steps(j: dict) -> int:
        return j["presses"] + j["scrolls"]

    def one(j: dict, least: int) -> float:
        if not j.get("done"):
            return 0.0
        return max(0.0, 10 - max(0, steps(j) - least) - j["guesses"])

    mine, theirs, worse = [], [], []
    for i, j in enumerate(new):
        t = today[i] if today else None
        ways = [steps(x) for x in (j, t) if x and x.get("done")] + ([fewest[i]] if fewest else [])
        least = min(ways or [0])
        mine.append(one(j, least))
        if t:
            theirs.append(one(t, least))
            if t.get("done") and not j.get("done"):
                worse.append(f"\"{j['job']}\" could be done today and no longer was")
            elif i < 3 and t.get("done") and steps(j) > steps(t):
                worse.append(f"\"{j['job']}\" takes {steps(j)} steps, and {steps(t)} today")
    got = {"mark": round(sum(mine) / len(mine), 1) if mine else 0.0, "each": mine, "jobs": [j["job"] for j in new],
           "today": round(sum(theirs) / len(theirs), 1) if theirs else None, "worse": worse}
    if theirs and got["mark"] < got["today"] - CHANCE:
        worse.insert(0, f"it is harder to use than today's ({got['mark']:g} to {got['today']:g})")
    return got


def ease_wrong(rec: dict) -> list[str]:
    """What is wrong with how easy a full-tier design is to use: a mark of its own, which good looks do not make up for."""
    got = rec.get("ease")
    if not got:
        return ["nobody new did real things in it (record.py ease, \"The newcomer\" in rouh/design/critic.md)"]
    wrong = list(got.get("worse") or [])
    if len(got.get("jobs") or []) < 5:
        wrong.append("the newcomer did fewer than five jobs")
    if got.get("mark", 0) < PASS:
        wrong.append(f"ease of use is {got.get('mark', 0):g} of 10, under {PASS}")
    if got.get("today") is None and not (got.get("first") or "").strip():
        wrong.append("it was not counted against today's screen (record.py ease --today, or --first \"why there is none\")")
    return wrong


def where_wrong(rec: dict) -> list[str]:
    """What is missing of the direction, and of knowing where one is: the stranger's test, the last time it was done."""
    wrong = []
    if rec.get("direction") not in DIRECTIONS:
        wrong.append("the record names no direction (record.py direction world|midnight|brand)")
    got = (rec.get("where") or [None])[-1]
    if not got:
        wrong.append("no stranger was asked where they are (record.py where, \"The stranger\" in rouh/design/critic.md)")
    elif got.get("lost"):
        wrong.append(f"a stranger was lost on {got['lost']} of {got['screens']} screen(s)")
    elif not got.get("finished"):
        wrong.append("the stranger saw only the plain boxes, not the finished screens (record.py where --finished)")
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


__all__ = ["BUILD_STAGE", "STALE_ONLY", "judge", "DESIGNS", "DESIGN_FILES", "FOR_AGENTS", "designs_wrong", "taste_wrong", "where_wrong", "ease_marks", "ease_wrong", "EASE", "PASS", "TASTE", "WHERE", "DIRECTIONS", "STANDARD", "FOR_PAGE_EDITS", "SCREEN_PATHS", "TIERS", "blobs_now", "check",
           "find_skill", "for_runs", "is_screen", "screen_files", "skill_report", "stage_section", "standard", "summary"]
