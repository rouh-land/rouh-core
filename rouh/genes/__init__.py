"""Rouh's genes: each ability of Rouh declared once, in one gene manifest (GENES.md).

Petar, 12 October 2026: "build that grouping and architecture change with
contracts." Every page and destination of Rouh - Decisions, the task browser,
Clockwork, Synapse, Settings, Payments - has one file in `manifests/`, named
by its id, that says what it is, the words people use for it, which of the
six groups of the navigation it belongs to, where it lives, what it may be
attached to, whether it is still a lab, and what it touches: permissions,
outside accounts, tables, scheduled jobs, and how to take it out again.

Everything that lists Rouh's genes reads them from here and nowhere else:

* the navigation's links, beside its rail of six group boxes, which the page draws
  from `nav_groups` and has no link of its own written into it any more;
* Search, which finds a gene by its name and its words (`find`, from
  `rouh/searching.py`);
* the count of presses in Settings, Stats (`rouh/navtaps.py`, `nav_keys`).

A manifest that breaks the contract stops the import, with every problem
named, so a broken one cannot reach a screen: `python3 -m rouh.genes`
checks the lot, and `land.sh` runs it before it pushes work that touches
any of it. Standard library only, so that check needs nothing installed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, Iterable

#: The groups, in the order their boxes stand in the navigation's rail,
#: top to bottom. Fixed: nothing reorders them, by use or otherwise.
GROUPS: tuple[tuple[str, str], ...] = (
    # The Control room, first, above the Guide, since 13 December 2026. Petar: "What if we didn't
    # take all that space on the top, but instead we have another box like Guide that opens a list
    # of the control room. Just like memory box opens a whole subsection in the navigation. This way
    # we will preserve the navigation structure and positioning." Its panel is the slots
    # (app/controlslots.js) over its one link, History (the `control` gene).
    ("control", "Active"),
    # The Guide had a box of its own here, above Now, from 21 November to 13 December 2026, when it
    # became Help, a button at the top of the navigation (Petar: "the guide section of
    # the navigation should be called help and be all the way up next to the refresh"; `#helpBtn`).
    # A gene that still says `handholding` is Now's (`MOVED_GROUPS`).
    ("now", "Now"),
    # Time, which held only Clockwork, went on 21 November 2026 (Petar: "move clockwork to work.
    # we remove the TIME section of the navigation"); a gene that still says `time` is Work's
    # (`MOVED_GROUPS`).
    ("work", "Work"),
    # Shown as Knowledge from 13 to 16 December 2026, when Petar asked for it back: "Rename knowledge
    # to memory." Its first link, Synapse, is called Memory too (`PLAIN_NAMES`): the box is the group,
    # the link is the store itself.
    ("memory", "Memory"),
    # What the nightly run grows for the person: Parameters and Mutations. Petar, 13 October
    # 2026 (task 94, step 94-08): "an extra tab box in the navigation that is called evolution
    # right before anatomy ... Evolution will have an icon of forking." Metabolism, the runs
    # that do the work, joined it on 14 October 2026 (fr_d9e20791f108): "Metabolism should go
    # in evolution I think".
    ("evolution", "Evolution"),
    # What belongs to no other group. Petar, 16 December 2026: "Add new category Other. Move music,
    # watch list to it." And 30 December 2026: "move demo and home automation in other".
    ("other", "Other"),
    # Rouh itself. Shown as Anatomy since 13 October 2026 (fr_d3dbbd554a2a): "we're
    # not a robot. We're a living thing". The id stays `machine`, because it is in
    # every manifest, in shared genes signed elsewhere, in the counts of presses and
    # in the group each device remembers (`rouh.navGroup`). Shown as Settings since 13 December
    # 2026, with Anatomy kept in its page's title (`PLAIN_NAMES`). Not a box of the rail since 16
    # December 2026 (Petar: "Put settings between profile and notifications, rather than staying
    # there"): its button is a cog in the row at the foot of the menu, between the person's name and
    # Search (`FOOT_GROUP`), and it shows the same links beside the rail.
    ("machine", "Settings"),
)
GROUP_IDS: tuple[str, ...] = tuple(g for g, _ in GROUPS)
#: The plain name the navigation shows for a gene whose own name is a made-up or biology word.
#: Petar, 13 December 2026 (task 232): "I would put the standard terms in the main navigation.
#: We'll have Settings instead of Anatomy, Memory instead of Synapse, and so on. I think we can
#: keep the icon unchanged. When you open the pages, the titles will include both terms. For
#: example: Memory (Synapse), Settings (Anatomy). We'll keep the rest as is." The gene's own
#: name stays what it is everywhere else (its manifest, Mutations, the gene log, the Gene Pool),
#: and Search finds it by either (`find`). Changes, the page of this Rouh's own code, is Code
#: changes, since Mutations is called Changes in the menu now.
PLAIN_NAMES: dict[str, str] = {
    "settings": "Settings",
    "synapse": "Memory",
    "runs": "Runs",
    "mutations": "Changes",
    "gene-pool": "Shared abilities",
    # "Feature ideas" since 19 December 2026, when Ideas became the page of things Rouh can do for the
    # person (the `ideas` gene, task 239), so the menu does not have two rows called Ideas.
    "incubator": "Feature ideas",
    "clockwork": "Schedule",
    "heartbeat": "Background checks",
    "box": "Secrets",
    "evolution-parameters": "Nightly build settings",
    # Long-running work until 16 December 2026 (Petar: "Rename Long-running work to long-term projects").
    "quests": "Long-term projects",
    "changes": "Code changes",
    # The Guide is Help in the navigation, at its top, since 13 December 2026.
    "handholding": "Help",
}
#: A plain name that only tells two pages apart, with no made-up word to keep beside it: its page
#: is called by the plain name alone.
RENAMED_ONLY: frozenset[str] = frozenset({"changes"})


def plain_name(m: dict) -> str:
    """The name a gene's link shows in the navigation: its plain name, or its own."""
    return PLAIN_NAMES.get(m.get("id", ""), m["name"])


def page_title(m: dict) -> str:
    """The name a gene's page and its search row show: "Memory (Synapse)", both terms, where
    the plain name is not its own; its own name alone where it is."""
    plain = plain_name(m)
    return plain if plain == m["name"] or m.get("id") in RENAMED_ONLY else f"{plain} ({m['name']})"

#: A group taken out, and the group its genes are drawn in now: a shared gene signed while it was
#: there still lands somewhere.
MOVED_GROUPS: dict[str, str] = {"time": "work", "handholding": "now"}
#: Each group's own glyph, over its name in the rail: the inside of a 24 by 24
#: line drawing, held to the same contract as a gene's icon. Now a dot in a
#: circle, Work a stack, Memory a few nodes joined into a network,
#: which is how Rouh's memory is kept, Evolution a fork, one line branching in two as a gene
#: branches into the version for us (Petar, 13 October 2026, task 94 step 94-08), and Anatomy a
#: pair of lungs, something alive rather than a cog (Petar, 13 October 2026, fr_d3dbbd554a2a).
GROUP_ICONS: dict[str, str] = {
    # Active, a bolt: what is live right now (Petar, 13 December 2026: "Okay, do active.").
    "control": '<path d="M13.5 3 5.5 13.5h6L10.5 21l8-10.5h-6z"/>',
    "now": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3" fill="currentColor"/>',
    "work": '<path d="M12 3.8 20.5 8 12 12.2 3.5 8z"/><path d="M3.5 12 12 16.2 20.5 12"/>'
            '<path d="M3.5 16 12 20.2 20.5 16"/>',
    "memory": '<path d="M7.1 7.6 10.4 11M13.6 11l3.3-3.9M13.9 13.5l3.7 1.4M10.6 14l-2.7 3.6'
              'M7.6 5.9l9.3-.6M19.1 13.2l-.4-5.7"/><circle cx="12" cy="12.5" r="2.2"/>'
              '<circle cx="5.8" cy="6.2" r="1.9"/><circle cx="18.3" cy="5.4" r="1.9"/>'
              '<circle cx="19.3" cy="15.4" r="1.9"/><circle cx="6.6" cy="19.2" r="1.9"/>',
    "evolution": '<circle cx="6.5" cy="5" r="2.2"/><circle cx="17.5" cy="5" r="2.2"/>'
                 '<circle cx="12" cy="19" r="2.2"/><path d="M6.5 7.2v1.3a3.2 3.2 0 0 0 3.2 3.2h4.6a3.2 '
                 '3.2 0 0 0 3.2-3.2V7.2M12 11.7v5.1"/>',
    # Other, four small squares: the rest of what there is.
    "other": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/>'
             '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "machine": '<path d="M12 4v5.5M12 9.5c0 1.7-1.3 2.9-3 3.1M12 9.5c0 1.7 1.3 2.9 3 3.1"/>'
               '<path d="M9 7.3c0-1-1-1.6-1.9-1C4.7 7.9 3.3 12 3.3 16.7c0 1.9 1.4 3.3 3.2 3.3 1.4 0 '
               '2.5-1.1 2.5-2.5z"/><path d="M15 7.3c0-1 1-1.6 1.9-1 2.4 1.6 3.8 5.7 3.8 10.4 0 1.9-1.4 '
               '3.3-3.2 3.3-1.4 0-2.5-1.1-2.5-2.5z"/>',
}
#: The group whose button is in the row at the foot of the menu, not a box of the rail.
FOOT_GROUP = "machine"
#: A group's name as its box in the rail shows it, where the name is too long for the box's
#: width (a soft hyphen breaks it over two lines). None needs one since Handholding became Guide.
GROUP_LABELS: dict[str, str] = {}
#: The one group whose box may carry a count: what is waiting on the person.
COUNTED_GROUP = "now"

#: Anatomy's own groups, each a page at `/anatomy/<group>` that stacks its sections one after
#: another, in this order. Petar, 14 October 2026 (card 1554): Anatomy is one link that replaces
#: Settings and the links beside it that repeated Settings' pages, "keep 5 groups please", and
#: "lets rename machinery to meta". The sixth, Rouh Land Account, from 4 November 2026 ("in the
#: settings it needs to be clear what is relevant to rouh.land"), is **Your Rouh** since 7
#: November 2026 (task 141, step 141-17, "one home for each journey"): one page about the Rouh
#: itself - its state, its rouh.land connection, its URL, its name and what others can see -
#: while the person's own sign-in and rouh.land account are You, Your account, Models went to
#: Behaviour and the gene registry to Meta. What touches rouh.land carries the globe and the
#: words "rouh.land" on the page. **Rmail** was a group of its own for two days, until 26 December
#: 2026 (Petar: "Rmail should be IN connections"), and **Robot** is one since that day ("the robot
#: should be a separate menu somewhere in settings. under money above meta"), with a row in
#: Connections that leads to it (`CONNECTION_LINKS`). A group with one section is that section's page
#: (`/anatomy/your-rouh`). `/anatomy` itself is the status board.
ANATOMY_ROOT = "/anatomy"
ANATOMY: tuple[tuple[str, str], ...] = (
    ("you", "You"),
    ("your-rouh", "Your Rouh"),
    ("connections", "Connections"),
    ("behaviour", "Behaviour"),
    ("money", "Money"),
    ("robot", "Robot"),
    ("meta", "Meta"),
)
ANATOMY_IDS: tuple[str, ...] = tuple(g for g, _ in ANATOMY)
#: Each of Anatomy's groups' own glyph, on its link in the navigation, its line on the status
#: board and its row in the side list, held to the same contract as a gene's icon (Petar, 15
#: October 2026: "put some icons around"). You a person in a circle, Connections two links of a
#: chain, Behaviour a dial, Money a banknote, Robot a robot's head as on its row in the menu, Meta an i for what is about Rouh itself, and Your
#: Rouh a globe, the place every Rouh is known by.
ANATOMY_ICONS: dict[str, str] = {
    "you": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="10" r="2.9"/>'
           '<path d="M6.8 18.2a6 6 0 0 1 10.4 0"/>',
    "your-rouh": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17"/>'
                 '<path d="M12 3.5c2.4 2.3 3.6 5.1 3.6 8.5s-1.2 6.2-3.6 8.5c-2.4-2.3-3.6-5.1-3.6-8.5s1.2-6.2 3.6-8.5z"/>',
    "connections": '<path d="M10.2 13.8a3.8 3.8 0 0 0 5.4 0l3-3a3.8 3.8 0 0 0-5.4-5.4l-1.1 1.1"/>'
                   '<path d="M13.8 10.2a3.8 3.8 0 0 0-5.4 0l-3 3a3.8 3.8 0 0 0 5.4 5.4l1.1-1.1"/>',
    "behaviour": '<path d="M4.6 17a8.2 8.2 0 1 1 14.8 0"/><path d="M12 14l3.6-4.2"/>'
                 '<circle cx="12" cy="14" r="1.4"/>',
    "money": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.7"/>'
             '<path d="M6 12h.01M18 12h.01"/>',
    "robot": '<rect x="5" y="8" width="14" height="10.5" rx="2.5"/><path d="M12 8V4.5M9.5 13h.01M14.5 13h.01M3 12v3M21 12v3"/>',
    "meta": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.4"/><circle cx="12" cy="7.9" r="1" '
            'fill="currentColor"/>',
}
#: Connections' own headings, in this order, each connection under the one its manifest names
#: (`anatomy.category`). Petar, 26 December 2026: "Connections should be categorized. LLMs [...],
#: Communication (slack, whatsapp…), Home Automations(hue, robots), Servers (cloud flare etc), Other
#: (keys, mcp servers and other random generic unfiled stuff)".
CATEGORISED = "connections"
CONNECTION_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("llms", "LLMs"),
    ("communication", "Communication"),
    ("home", "Home Automations"),
    ("servers", "Servers"),
    ("other", "Other"),
)
CATEGORY_IDS: tuple[str, ...] = tuple(c for c, _ in CONNECTION_CATEGORIES)
#: What is connected on a page of its own outside Connections, and is a row there all the same:
#: the gene, its category, its place there, what it is called there and the line under its name.
CONNECTION_LINKS: tuple[tuple[str, str, int, str, str], ...] = (
    ("robot", "home", 30, "Robot", "Talk to Rouh out loud through a small computer in the room, such as a Raspberry Pi"),
    ("music", "home", 50, "Spotify", "Rouh plays your music on any speaker of yours, when you ask"),
)
#: A section's route says both where it is and what it is called there:
#: `/anatomy/<group>/<section>`, its place on the group's page from `anatomy.order`.
SECTION_ROUTE = re.compile(r"^/anatomy/([a-z][a-z-]{0,30})/([a-z][a-z0-9-]{0,40})$")
#: The old names of the sections moved on 4 November 2026, when Rouh Land Account was made and
#: Trusted contacts and Offline went to Behaviour. Petar: "when I say move, don't leave backup
#: forwarding links". So an old address naming one of them, `/settings/<name>` or the old
#: `/anatomy/<group>/<name>`, is sent on nowhere: it is not found, as any address Rouh does not
#: have. The page is told them too (`for_page`), so a link to one inside it is not opened as
#: somewhere else. Birthday is Rouh profile now, and Genes the Gene Pool.
#: You, Profile is About You since the same day (`/anatomy/you/about-you`), and its old name
#: goes nowhere too. On 7 November 2026 (141-17) Your profile, Rouh profile and Phone became the
#: one page Your Rouh, and their old names go nowhere either.
MOVED: frozenset[str] = frozenset({"models", "birthday", "genes", "trusted-contacts", "offline", "profile",
                                   "your-profile", "rouh-profile", "phone"})

#: A section that left Anatomy for a page elsewhere in Rouh, by its old name: the group it was in and
#: where it is now. Its old addresses, `/anatomy/<group>/<name>` and `/settings/<name>`, are sent
#: there, by the server and by the page (`for_page`). Find an ability went to the Gene Pool on 26
#: December 2026. Petar: "Find an ability should not be here - it should go to gene pool page."
WENT: dict[str, tuple[str, str]] = {"skills": ("connections", "/evolution/pool/find")}

#: What a gene may later be shown as a tab on. Declared now, drawn later.
ATTACHES: tuple[str, ...] = ("task", "step", "person", "meeting", "email")
MATURITY: tuple[str, ...] = ("lab", "accepted")
#: Where a gene came from (Petar, 16 December 2026, task 232, W4: "people get immediately the features I
#: requested and wait for trials to time out, which should make them automatically accepted").
#: `requested`: the Creator Rouh's owner asked for it (improve_myself, a chat, feedback, a mutation request,
#: a draft he grew); it has no trial and is on in every Rouh from the release that carries it.
#: `evolved`: Rouh made it by itself (a nightly run, gene therapy, its own idea); it is on trial on the
#: Creator Rouh alone from `trial_since` and accepted by itself `TRIAL_TIMEOUT_DAYS` later, with no click.
ORIGINS: tuple[str, ...] = ("requested", "evolved")
#: How long a self-evolved gene stays on trial before it is accepted by itself (Rouh's pick, 16 December 2026).
TRIAL_TIMEOUT_DAYS = 14
DAY = re.compile(r"^20\d\d-[01]\d-[0-3]\d$")

#: Where a gene is reached from.
#:   list       a link in the navigation, shown while its group's box is picked
#:   dedicated  the area under the links that never changes: Rouh, Gene therapy,
#:              the profile row, the notifications and Search
#:   account    the menu behind the person's own name
#:   none       somewhere else (a Settings group, a server page), found by Search
PLACES: tuple[str, ...] = ("list", "dedicated", "account", "none")
#: How pressing it opens it.
#:   own      the page's own code wires the row by its `row` id (or `class`)
#:   address  Rouh goes to its `route`, as a link inside Rouh does
#:   press    presses the control whose id is `press`
#:   page     a page of its own, outside the app, at its `route`
OPENS: tuple[str, ...] = ("own", "address", "press", "page")
#: What may follow the name on a row, by class.
MARKS: tuple[str, ...] = ("sb-row-hint", "sb-row-dot", "sb-web-who")
#: When a row is drawn hidden and shown by the page's own code.
WHILE: tuple[str, ...] = ("browser-open",)
TOUCHES: tuple[str, ...] = ("permissions", "accounts", "tables", "jobs", "remove")
#: What counts as using a gene, so its use is counted as its own (task 98, step 98-16, the gene
#: log): the tools Rouh's model calls for it, the places and Settings groups it opens at, its
#: scheduled work as `schedule.ran` names it, and the purposes of its model calls in
#: `llm_requests`. Its link's presses and its route are its own without saying so. Each may be
#: claimed by one gene only; whatever no gene claims is counted as Rouh's own (`CORE`).
USES: dict[str, str] = {"tools": r"^[a-z][a-z0-9_]{1,62}$", "places": r"^[a-z][a-z0-9-]{0,40}$",
                        "settings": r"^[a-z][a-z0-9-]{0,40}$", "jobs": r"^[A-Za-z][A-Za-z0-9 _-]{0,60}$",
                        "purposes": r"^[a-z][a-z0-9_.:-]{0,60}$"}
#: The gene everything nobody else claims is counted under: Rouh itself.
CORE = "rouh"

#: How a gene says it was used (`rouh/genes/signals.py`): `events`, the named points in its code
#: where the person used it, which are what its trial counts, and `runs`, where it acted by itself,
#: which count for nothing and only say its moment came.
SIGNAL_KINDS: dict[str, re.Pattern] = {
    "events": re.compile(r"^[a-z][a-z0-9_]{1,40}$"),
    "runs": re.compile(r"^[a-z][a-z0-9_]{1,40}$"),
}
#: Reported from the gene's own code, through `evolution.used`.
SIGNALS_IN_CODE = ("events", "runs")
SAID_MOST = 140


def signal_problems(sig) -> list[str]:
    """What is wrong with one gene's `signals` (`rouh/genes/signals.py`), in words."""
    if not isinstance(sig, dict):
        return ["signals is not an object"]
    out = [f"signals has a kind it does not know: {k!r}" for k in sorted(set(sig) - set(SIGNAL_KINDS))]
    seen: dict[str, str] = {}
    for kind, pattern in SIGNAL_KINDS.items():
        if kind not in sig:
            continue
        got = sig[kind]
        if not isinstance(got, dict) or not got:
            out.append(f"signals.{kind} is not an object of name: what happened")
            continue
        for name, said in got.items():
            if not pattern.match(str(name)):
                out.append(f"signals.{kind} has {name!r}, which is not a {kind[:-1]}'s name")
            if not (isinstance(said, str) and said.strip() and len(said) <= SAID_MOST):
                out.append(f"signals.{kind}.{name} needs one plain line of what happened, "
                           f"{SAID_MOST} characters at most")
            if kind in SIGNALS_IN_CODE:
                if name in seen:
                    out.append(f"signals has {name!r} as both one of its {seen[name]} and one of its {kind}")
                seen[name] = kind
    if not isinstance(sig.get("events"), dict) or not sig.get("events"):
        out.append("signals has no events: a use counts only when its own code reports one")
    return out


KEYS = {"id", "name", "title", "aliases", "group", "route", "icon", "attaches_to", "maturity",
        "origin", "trial_since", "held_back", "switch", "signals", "nav", "touches", "uses", "anatomy", "capabilities", "needs_guard", "creator_only"}
#: creator_only: true for a gene only the Creator Rouh's owner has (Petar, 15 December 2026, of Help
#: texts: "Make this feature available only for me, creator."). Its switch is creator-only
#: (`switches.creator_only`, off on every other Rouh), and on the Creator Rouh it is there for its owner
#: alone (`switches.on_for`): nobody else sees its link or section, and its own code refuses them.
#: needs_guard: the oldest protected core (rouh-guard, guard/VERSION) a gene works with, such as
#: ">=1.0". The guard's change step reads it, and a change whose gene needs a newer core waits for
#: one (GENES.md, "What a gene may change").
NEEDS_GUARD = re.compile(r"^(>=|==)?\s*\d{1,3}(\.\d{1,3}){0,2}$")
#: A section of one of Anatomy's group pages: its place there, and, where the gene's own name
#: is not what the section is called, the name its heading has.
#: `under`: a section that is a view of another section's page (the heartbeat's beats, a view of
#: the heartbeat), reached from that page's own tabs, so its group's menu does not list it twice.
#: `category`: which of Connections' headings it stands under (`CONNECTION_CATEGORIES`).
#: `as`: drawn as several rows, each with a page of its own under the section's address; `ai` is the
#: AI companies (`rouh/ai_companies.py`).
ANATOMY_KEYS = {"order", "name", "under", "category", "as"}
SECTION_AS: tuple[str, ...] = ("ai",)
NAV_KEYS = {"place", "order", "opens", "row", "press", "controls", "class", "marks", "plus", "while",
            "counts", "as", "under"}
#: `under`: a link of Anatomy's that stands inside one of Anatomy's groups in the navigation, drawn
#: indented right after that group's link (Petar, 21 November 2026: "move synapse to anatomy >
#: behavior"). Only a plain link of the `machine` group may have one, and its value is the group's id.
#: Settings' own page draws the same links under the same groups (`anatomy`, `nested`), so the two
#: lists are one. Devices stands under Connections since 26 December 2026 (Petar: "if I open the
#: settings page, devices is not there and should be. Devices should always be under connections").
#: What a link may be drawn as, in its own place and instead of one link of its own: `anatomy`
#: is Anatomy's groups (`ANATOMY`), each with its glyph and opening its page. Petar, 14
#: October 2026 (fr_d9e20791f108): "all the 5 groups under anatomy should be in the navigation
#: under the anatomy square tab", and the next day: "remove the anatomy link that is at the top,
#: within the anatomy section. No need for that, each subsection goes to the subpage".
#: `handholding` is Handholding's sub-pages, as its data file lists them (`rouh/handholding.py`,
#: `pages`), so a page is added, renamed or moved by editing that file alone.
#: `apps` is Apps (`rouh/apps_hosting.py`), in Work: its name, then its pages indented under it. Dashboard
#: stood first there from 28 November 2026 and opened the same page as Apps itself, so on 13 December
#: 2026 it was taken out (Petar: "apps and dashboard seem like it has to be one thing. Basically
#: dashboard should be removed"): Apps alone is the one place. `APPS_PAGES` lists any other page of
#: Apps; one added there is drawn indented with no other change.
AS: tuple[str, ...] = ("anatomy", "handholding", "apps")
APPS_PAGES: tuple[dict, ...] = ()

ID = re.compile(r"^[a-z][a-z0-9-]{1,40}$")
ELEMENT = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,60}$")
SWITCH = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
ROUTE = re.compile(r"^/[a-z0-9][a-z0-9/_-]*$")
CLASS = re.compile(r"^[a-z][a-z0-9-]{0,40}$")
#: An icon is the inside of a 24 by 24 line drawing, and nothing that can run.
ICON_TAG = re.compile(r"<\s*/?\s*([a-zA-Z]+)")
ICON_TAGS = {"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"}

HERE = Path(__file__).resolve().parent
MANIFESTS = HERE / "manifests"


class ManifestError(ValueError):
    """One or more manifests break the contract; the message names every problem."""


def _strs(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def icon_problems(icon) -> list[str]:
    """What is wrong with an icon, a gene's or a group's: empty, or more than a drawing."""
    if not (isinstance(icon, str) and icon.strip()):
        return ["icon is empty"]
    out = []
    tags = {t.lower() for t in ICON_TAG.findall(icon)}
    if not tags or tags - ICON_TAGS:
        out.append(f"icon may only draw with {', '.join(sorted(ICON_TAGS))}")
    if re.search(r"\bon[a-z]+\s*=|javascript:|href", icon, re.I):
        out.append("icon has something in it that is not a drawing")
    return out


def group_problems(icons: dict | None = None) -> list[str]:
    """Every group has its own glyph for the rail, and nothing else has one."""
    icons = GROUP_ICONS if icons is None else icons
    out = [f"group {g}: has no icon" for g in GROUP_IDS if g not in icons]
    if icons is GROUP_ICONS:
        out += [f"Anatomy's group {g}: has no icon" for g in ANATOMY_IDS if g not in ANATOMY_ICONS]
        out += [f"Anatomy's group {g}: {said}" for g in ANATOMY_IDS if g in ANATOMY_ICONS
                for said in icon_problems(ANATOMY_ICONS[g])]
    out += [f"group {g!r}: has an icon and is not a group" for g in icons if g not in GROUP_IDS]
    for g in GROUP_IDS:
        if g in icons:
            out += [f"group {g}: {said}" for said in icon_problems(icons[g])]
    return out


def problems(m, name: str = "") -> list[str]:
    """Everything wrong with one manifest, as sentences. Empty when it keeps the contract."""
    where = name or (m.get("id") if isinstance(m, dict) else "") or "a manifest"
    if not isinstance(m, dict):
        return [f"{where}: is not an object"]
    out: list[str] = []

    def bad(text: str) -> None:
        out.append(f"{where}: {text}")

    for key in sorted(set(m) - KEYS):
        bad(f"has a key the contract does not know: {key!r}")
    for key in ("id", "name", "title", "aliases", "group", "route", "icon", "attaches_to", "maturity",
                "nav", "touches"):
        if key not in m:
            bad(f"lacks {key!r}")
    fid = m.get("id")
    if "id" in m and not (isinstance(fid, str) and ID.match(fid)):
        bad(f"id {fid!r} is not lowercase letters, digits and dashes")
    if name and isinstance(fid, str) and fid != name:
        bad(f"id {fid!r} is not its file's name")
    for key in ("name", "title"):
        if key in m and not (isinstance(m[key], str) and m[key].strip()):
            bad(f"{key} is empty")
    if "aliases" in m and not _strs(m["aliases"]):
        bad("aliases is not a list of words")
    if "group" in m and m["group"] not in GROUP_IDS:
        bad(f"group {m['group']!r} is not one of {', '.join(GROUP_IDS)}")
    route = m.get("route")
    if route is not None and not (isinstance(route, str) and ROUTE.match(route)):
        bad(f"route {route!r} is not an address in Rouh")
    if "icon" in m:
        out.extend(f"{where}: {said}" for said in icon_problems(m.get("icon")))
    att = m.get("attaches_to")
    if "attaches_to" in m:
        if not isinstance(att, list) or any(a not in ATTACHES for a in att) or len(set(att)) != len(att):
            bad(f"attaches_to must be a list of {', '.join(ATTACHES)} (empty for none)")
    if "maturity" in m and m["maturity"] not in MATURITY:
        bad(f"maturity {m['maturity']!r} is not lab or accepted")
    if "origin" in m and m["origin"] not in ORIGINS:
        bad(f"origin {m['origin']!r} is not requested or evolved")
    if m.get("maturity") == "lab" and not m.get("shared") and "origin" not in m:
        bad('is "maturity": "lab" and does not say where it came from: "origin": "requested" (the owner '
            'asked for it: improve_myself, a chat, feedback, a mutation request) or "evolved" (a nightly run, '
            'gene therapy, Rouh\'s own idea) with "trial_since": "YYYY-MM-DD", the day it was built')
    if "trial_since" in m and not (isinstance(m["trial_since"], str) and DAY.match(m["trial_since"])):
        bad(f"trial_since {m['trial_since']!r} is not a day, such as \"2026-12-16\"")
    if "held_back" in m and not (isinstance(m["held_back"], str) and 0 < len(m["held_back"].strip()) <= 200):
        bad("held_back is one plain line of why the gene stays off on every other Rouh")
    if m.get("origin") == "evolved" and m.get("maturity") == "lab" and "trial_since" not in m:
        bad('is "origin": "evolved" and on trial, and lacks "trial_since": "YYYY-MM-DD", the day its trial began')
    if "needs_guard" in m and not (isinstance(m["needs_guard"], str) and NEEDS_GUARD.match(m["needs_guard"].strip())):
        bad(f"needs_guard {m['needs_guard']!r} is not a protected core's version, such as \">=1.0\"")
    if "switch" in m and not (isinstance(m["switch"], str) and SWITCH.match(m["switch"])):
        bad(f"switch {m['switch']!r} is not a switch's name")
    if "creator_only" in m and (m["creator_only"] is not True or not m.get("switch")):
        bad("creator_only is true or left out, and a creator-only gene needs a switch of its own")

    t = m.get("touches")
    if "touches" in m:
        if not isinstance(t, dict):
            bad("touches is not an object")
        else:
            for key in sorted(set(t) - set(TOUCHES)):
                bad(f"touches has a key the contract does not know: {key!r}")
            for key in TOUCHES[:-1]:
                if key not in t or not (isinstance(t[key], list) and all(isinstance(v, str) and v.strip()
                                                                          for v in t[key])):
                    bad(f"touches.{key} is not a list (empty when there is nothing)")
            if not (isinstance(t.get("remove"), str) and t["remove"].strip()):
                bad("touches.remove does not say how to remove or undo it")

    sec = m.get("anatomy")
    placed = SECTION_ROUTE.match(route) if isinstance(route, str) else None
    if "anatomy" in m:
        if not isinstance(sec, dict):
            bad("anatomy is not an object")
        else:
            for key in sorted(set(sec) - ANATOMY_KEYS):
                bad(f"anatomy has a key the contract does not know: {key!r}")
            if not isinstance(sec.get("order"), int) or isinstance(sec.get("order"), bool):
                bad("a section of Anatomy needs a whole-number anatomy.order")
            if "name" in sec and not (isinstance(sec["name"], str) and sec["name"].strip()):
                bad("anatomy.name is empty")
            if "under" in sec and not (isinstance(sec["under"], str) and sec["under"].strip()):
                bad("anatomy.under is not a section's name")
            if "as" in sec and sec["as"] not in SECTION_AS:
                bad(f"anatomy.as {sec['as']!r} is not one of {', '.join(SECTION_AS)}")
            grouped = bool(placed) and placed.group(1) == CATEGORISED
            if grouped and sec.get("category") not in CATEGORY_IDS:
                bad(f"a connection needs anatomy.category, one of {', '.join(CATEGORY_IDS)}")
            if not grouped and "category" in sec:
                bad("anatomy.category is for a section of Connections")
        if not placed:
            bad(f"is a section of Anatomy and its route {route!r} is not /anatomy/<group>/<section>")
    elif placed:
        bad("its route is a section of Anatomy and it has no anatomy.order")
    if placed:
        if placed.group(1) not in ANATOMY_IDS:
            bad(f"route {route!r} names {placed.group(1)!r}, which is not one of {', '.join(ANATOMY_IDS)}")
        if placed.group(2) in ANATOMY_IDS:
            bad(f"route {route!r} names a section with a group's name")

    if "signals" in m:
        # How it says it was used (`rouh/genes/signals.py`): checked with its code by `python -m rouh.genes.signals`.
        for p in signal_problems(m["signals"]):
            bad(p)
        if not m.get("switch"):
            bad("declares signals and has no switch: signals are for a gene that can be on trial")

    uses = m.get("uses")
    if "uses" in m:
        if not isinstance(uses, dict):
            bad("uses is not an object")
        else:
            for key in sorted(set(uses) - set(USES)):
                bad(f"uses has a key the contract does not know: {key!r}")
            for key, pattern in USES.items():
                if key in uses and not (isinstance(uses[key], list)
                                        and all(isinstance(v, str) and re.match(pattern, v) for v in uses[key])):
                    bad(f"uses.{key} is not a list of {key}' names")

    if "capabilities" in m:
        # What it lets Rouh do for somebody other than the owner (`rouh/capabilities.py`,
        # CAPABILITIES.md): checked with their locked contracts by `python -m rouh.capabilities`
        # and the mail replay. A bare copy of this folder alone, as some of land.sh's checks
        # read it, has no capabilities module beside it to check them with.
        try:
            from ..capabilities import declaration_problems
        except ImportError:
            declaration_problems = None
        if declaration_problems is not None:
            out.extend(declaration_problems(m["capabilities"], where))

    nav = m.get("nav")
    if "nav" in m:
        if not isinstance(nav, dict):
            bad("nav is not an object")
            return out
        for key in sorted(set(nav) - NAV_KEYS):
            bad(f"nav has a key the contract does not know: {key!r}")
        place = nav.get("place")
        if place not in PLACES:
            bad(f"nav.place {place!r} is not one of {', '.join(PLACES)}")
        opens = nav.get("opens")
        if place == "list" and opens is None:
            bad("a link in the navigation must say how it opens (nav.opens)")
        if opens is not None and opens not in OPENS:
            bad(f"nav.opens {opens!r} is not one of {', '.join(OPENS)}")
        if opens in ("address", "page") and not route:
            bad(f"opens by {opens} and has no route")
        if opens == "press" and not (isinstance(nav.get("press"), str) and ELEMENT.match(nav["press"])):
            bad("opens by press and does not name what to press (nav.press)")
        if opens == "own" and not (nav.get("row") or nav.get("class")):
            bad("opens with the page's own code and has no row id or class for it to find")
        if place == "list":
            if not isinstance(nav.get("order"), int) or isinstance(nav.get("order"), bool):
                bad("a link in the navigation needs a whole-number nav.order")
        for key in ("row", "controls"):
            if key in nav and not (isinstance(nav[key], str) and ELEMENT.match(nav[key])):
                bad(f"nav.{key} {nav[key]!r} is not an element id")
        if "class" in nav and not (isinstance(nav["class"], str) and CLASS.match(nav["class"])):
            bad(f"nav.class {nav['class']!r} is not a class name")
        if "while" in nav and nav["while"] not in WHILE:
            bad(f"nav.while {nav['while']!r} is not one of {', '.join(WHILE)}")
        if "as" in nav and nav["as"] not in AS:
            bad(f"nav.as {nav['as']!r} is not one of {', '.join(AS)}")
        if "under" in nav and (nav["under"] not in ANATOMY_IDS or place != "list" or m.get("group") != "machine"
                               or "as" in nav or nav.get("plus")):
            bad("nav.under names one of Anatomy's groups, on a plain link of the machine group")
        if "as" in nav and (place != "list" or nav.get("plus") or nav.get("marks")):
            bad("only a plain link in the navigation is drawn as other links (nav.as)")
        if "counts" in nav and not isinstance(nav["counts"], bool):
            bad("nav.counts is not true or false")
        for mark in nav.get("marks", []) if isinstance(nav.get("marks", []), list) else [None]:
            if not (isinstance(mark, dict) and set(mark) == {"id", "class"}
                    and isinstance(mark["id"], str) and ELEMENT.match(mark["id"]) and mark["class"] in MARKS):
                bad(f"nav.marks has {mark!r}, which is not an id and one of {', '.join(MARKS)}")
        plus = nav.get("plus")
        if plus is not None:
            if not (isinstance(plus, dict) and set(plus) == {"id", "nav", "name", "title", "icon"}
                    and ELEMENT.match(str(plus.get("id"))) and ID.match(str(plus.get("nav")))
                    and all(isinstance(plus[k], str) and plus[k].strip() for k in ("name", "title", "icon"))):
                bad("nav.plus must be {id, nav, name, title, icon}")
    return out


def read(folder: Path = MANIFESTS) -> list[dict]:
    """Every manifest in the folder, checked one by one and against each other.
    Raises ManifestError naming every problem at once."""
    found: list[dict] = []
    out: list[str] = group_problems()
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ManifestError(f"there are no manifests in {folder}")
    for path in files:
        try:
            m = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            out.append(f"{path.name}: is not JSON ({err})")
            continue
        said = problems(m, path.stem)
        out.extend(said)
        if not said:
            found.append(m)
    seen_ids: dict[str, str] = {}
    seen_orders: dict[tuple[str, int], str] = {}
    seen_navs: dict[str, str] = {}
    for m in found:
        nav = m["nav"]
        ids = [nav.get("row") or (f"nav-{m['id']}" if nav["place"] == "list" else ""),
               *[mk["id"] for mk in nav.get("marks", [])],
               (nav.get("plus") or {}).get("id", ""),
               *[u["row_id"] for u in as_links(m, with_under=False)]]
        for el in filter(None, ids):
            if el in seen_ids:
                out.append(f"{m['id']}: element id {el!r} is already {seen_ids[el]}'s")
            seen_ids[el] = m["id"]
        if nav["place"] == "list":
            key = (m["group"], nav["order"])
            if key in seen_orders:
                out.append(f"{m['id']}: order {nav['order']} in {m['group']} is already {seen_orders[key]}'s")
            seen_orders[key] = m["id"]
        for key in filter(None, [m["id"], (nav.get("plus") or {}).get("nav"), *[u["id"] for u in as_links(m, with_under=False)]]):
            if key in seen_navs:
                out.append(f"{m['id']}: the key {key!r} is already {seen_navs[key]}'s")
            seen_navs[key] = m["id"]
    seen_sections: dict[str, str] = {}
    seen_places: dict[tuple[str, int], str] = {}
    for m in found:
        where = section_of(m)
        if not where:
            continue
        if where[1] in seen_sections:
            out.append(f"{m['id']}: the section {where[1]!r} is already {seen_sections[where[1]]}'s")
        seen_sections[where[1]] = m["id"]
        key = (where[0], m["anatomy"]["order"])
        if key in seen_places:
            out.append(f"{m['id']}: anatomy.order {key[1]} in {key[0]} is already {seen_places[key]}'s")
        seen_places[key] = m["id"]
    out += claim_problems(found)
    if out:
        raise ManifestError("the gene manifests break the contract (GENES.md):\n  "
                            + "\n  ".join(out))
    return found


def claims(m: dict) -> dict[str, list[str]]:
    """What counts as using a gene: what its manifest's `uses` says, with its own link's key and
    the place its route opens at, which are its own without saying so."""
    out = {k: list((m.get("uses") or {}).get(k) or []) for k in USES}
    out["nav"] = [m["id"]] if m.get("nav", {}).get("place") in ("list", "dedicated", "account") else []
    plus = (m.get("nav") or {}).get("plus")
    if plus:
        out["nav"].append(plus["nav"])
    out["nav"] += [u["id"] for u in as_links(m)]
    route = m.get("route") or ""
    where = section_of(m)
    if where:
        # A section of Anatomy is opened at its own name, as each group of Settings was.
        out["settings"] = sorted(set(out["settings"]) | {where[1]})
        return out
    # A gene reached only from elsewhere (`none`) lives inside another's place: its openings are
    # that gene's, not its own.
    if route and route != "/" and m.get("nav", {}).get("place") != "none":
        parts = route.strip("/").split("/")
        if parts[0] == "settings" and len(parts) > 1:
            out["settings"] = sorted(set(out["settings"]) | {"/".join(parts[1:])})
        elif parts[0] not in ("settings", "anatomy"):
            out["places"] = sorted(set(out["places"]) | {parts[0]})
    return out


def section_of(m: dict) -> tuple[str, str] | None:
    """(group, section) of a gene that is a section of one of Anatomy's pages, or None."""
    placed = SECTION_ROUTE.match(m.get("route") or "") if "anatomy" in m else None
    return (placed.group(1), placed.group(2)) if placed else None


def as_links(m: dict, with_under: bool = True) -> list[dict]:
    """The links a gene's link is drawn as, in its place (`nav.as`), in the order they stand:
    each with the key its presses are counted under, its name, its glyph, its address and its
    row's id. Empty for a gene drawn as its own one link."""
    drawn = (m.get("nav") or {}).get("as")
    if drawn == "apps":
        head = {"id": "apps-section", "name": m["name"], "title": m.get("title") or m["name"], "icon": m["icon"],
                "route": m["route"], "row_id": "nav-apps-section"}
        return [head] + [{"id": f"apps-{p['id']}", "name": p["name"], "title": p["title"], "icon": p["icon"],
                          "route": p["route"], "row_id": f"nav-apps-{p['id']}", "nested": True} for p in APPS_PAGES]
    if drawn == "handholding":
        from .. import handholding

        return [{"id": f"handholding-{p['id']}", "name": p["name"], "title": f"{m['name']}, {p['name']}",
                 "icon": p["icon"], "route": handholding.page_route(p["id"]),
                 "row_id": f"nav-handholding-{p['id']}"} for p in handholding.pages()]
    if drawn != "anatomy":
        return []
    out = []
    for gid, gname in ANATOMY:
        out.append({"id": f"anatomy-{gid}", "name": gname, "title": f"{plain_name(m)}, {gname}",
                    "icon": ANATOMY_ICONS[gid], "route": f"{ANATOMY_ROOT}/{gid}",
                    "row_id": f"nav-anatomy-{gid}"})
        # The links that stand inside this group (`nav.under`), each a gene's own link, indented;
        # `with_under` False is this gene's own links alone, as the manifests' check counts them.
        if not with_under:
            continue
        out += [{"id": g["id"], "name": plain_name(g), "gene": g}
                for g in sorted((g for g in globals().get("_ALL", ()) if (g.get("nav") or {}).get("under") == gid),
                                key=lambda g: (g["nav"]["order"], g["id"]))]
    return out


def links(m: dict) -> list[tuple[str, str]]:
    """Every pressable key a gene's link brings to the navigation, with the name it shows, in
    the order they stand: the link and its plus, or the links it is drawn as."""
    drawn_as = as_links(m)
    if drawn_as:
        return [(u["id"], u["name"]) for u in drawn_as]
    out = [(m["id"], plain_name(m))]
    plus = m["nav"].get("plus")
    if plus:
        out.append((plus["nav"], plus["name"]))
    return out


def claim_problems(found: Iterable[dict]) -> list[str]:
    """A tool, a place, a job or a purpose counted for two genes would be counted twice."""
    out, seen = [], {}
    for m in found:
        for key, names in claims(m).items():
            if key in ("nav", "places"):
                # Two genes may open at the same place (a page and its group); presses are each one's.
                continue
            for name in names:
                if (key, name) in seen and seen[(key, name)] != m["id"]:
                    out.append(f"{m['id']}: uses.{key} {name!r} is already {seen[(key, name)]}'s")
                seen[(key, name)] = m["id"]
    return out


GENES: tuple[dict, ...] = tuple(read())
#: Every gene a link may be drawn from, for the links that stand inside Anatomy's groups.
_ALL: tuple[dict, ...] = GENES
BY_ID: dict[str, dict] = {m["id"]: m for m in GENES}
#: Every section of Anatomy, by its name in an address, and the group whose page it is on.
#: Switches do not come into it: an old address of a section that is off still lands somewhere.
SECTIONS: dict[str, str] = {where[1]: where[0] for where in map(section_of, GENES) if where}


def _always(_name: str) -> bool:
    return True


#: Genes still on trial ("lab") that every Rouh keeps anyway, because a Rouh works through them:
#: they are where its memory, its changes and its own nightly run are seen and turned. Petar, 13
#: December 2026 (task 232, W4), of the genes on trial: "Yes, that should be just for me. Fix it."
#: So every other gene on trial is the Creator Rouh's own (`trial_switch`).
EVERY_ROUH: dict[str, str] = {
    "synapse": "Memory: what Rouh remembers lives there",
    "box": "Secrets: where what is kept from the model is put",
    "birthday": "Your Rouh: its connection to rouh.land",
    "mutations": "Changes: where every switch, these included, is turned",
    "gene-pool": "Shared abilities: every Rouh joins it at birth",
    "incubator": "Feature ideas: what its own nightly run builds from",
    "nightly-run": "the nightly run, on for every install (`rouh/lean.py`)",
    "evolution-parameters": "Nightly build settings: how much its own nightly run builds",
    "built-for-you": "what its own nightly run built for it",
}
#: The switch a gene on trial with no switch of its own is shown by.
TRIAL_PREFIX = "trial_"


def on_trial(m: dict, today: str | None = None) -> bool:
    """Whether a gene is on trial now, the Creator Rouh's alone: a self-evolved lab gene whose
    `TRIAL_TIMEOUT_DAYS` from `trial_since` have not passed. A gene the owner asked for is never on
    trial, and one whose trial timed out is accepted, on every Rouh, with nobody pressing anything
    (Petar, 16 December 2026). A lab gene that does not say where it came from is treated as evolved
    and on trial, so nothing unknown reaches other people's Rouhs; the manifests' check refuses one."""
    if m.get("maturity") != "lab":
        return False
    if m.get("origin") == "requested":
        return False
    if m.get("held_back"):
        # A self-evolved gene the Creator Rouh has off (its old trial failed it, or a person turned it
        # off): it stays the Creator Rouh's alone rather than reaching others by the clock.
        return True
    since = str(m.get("trial_since") or "")
    if not DAY.match(since):
        return True
    import datetime as _dt

    today = today or _dt.date.today().isoformat()
    try:
        end = _dt.date.fromisoformat(since) + _dt.timedelta(days=TRIAL_TIMEOUT_DAYS)
    except ValueError:
        return True
    return today < end.isoformat()


def maturity_now(m: dict, today: str | None = None) -> str:
    """lab while it is on trial (`on_trial`), else accepted: what the LAB tag, the order of links
    and the Creator Rouh's own switches follow."""
    return "lab" if on_trial(m, today) else "accepted"


def trial_switch(m: dict) -> str:
    """The switch of a gene on trial that only the Creator Rouh has on (`rouh/switches.py`): its
    own switch, else `trial_<id>` for one with none; "" for an accepted gene, one the owner asked
    for or whose trial timed out (`on_trial`), one every Rouh keeps (`EVERY_ROUH`), and a shared
    gene installed from the organisation's lab, which its owner chose."""
    if not on_trial(m) or m.get("shared") or m.get("id") in EVERY_ROUH or m.get("id") not in BY_ID:
        return ""
    return m.get("switch") or TRIAL_PREFIX + m["id"].replace("-", "_")


def here(gene_id: str, org_id: str | None = None) -> bool:
    """Whether a gene is on for this organisation, asked where it starts, not only by the menu.

    185-07, item 5 (15 December 2026): six genes on trial were only hidden from the menu on an
    instance and still worked at their address. A gene with no switch of its own, and every
    accepted one, is always here. Never raises: a switch that cannot be read reads as
    `switches.on` says."""
    m = BY_ID.get(gene_id)
    if m is None:
        return True
    sw = m.get("switch") or trial_switch(m)
    if not sw:
        return True
    from .. import switches

    return switches.on(sw, org_id)


def trial_switches() -> dict[str, str]:
    """Every gene on trial's switch, with its name, for `switches.creator_only`."""
    return {sw: m["name"] for m in GENES if (sw := trial_switch(m))}


def creator_switches() -> dict[str, str]:
    """Every creator-only gene's switch (`creator_only` in its manifest), with its name: only the
    Creator Rouh has it on (`switches.creator_only`), and there only its owner (`switches.on_for`)."""
    return {m["switch"]: m["name"] for m in GENES if m.get("creator_only") and m.get("switch")}


def shown(m: dict, switch_on: Callable[[str], bool] = _always) -> bool:
    """Whether a gene is there for this person: always, unless its switch is off. A gene on trial
    with no switch of its own is shown by its `trial_switch`, off on every Rouh but the Creator's."""
    sw = m.get("switch") or trial_switch(m)
    return not sw or bool(switch_on(sw))


def row_id(m: dict) -> str:
    """The id of a gene's link in the navigation."""
    return m["nav"].get("row") or f"nav-{m['id']}"


def in_list(group: str, genes: Iterable[dict] = GENES) -> list[dict]:
    """A group's links in the order they stand: accepted ones by their order, then
    the lab ones by theirs, last. Never by use."""
    rows = [m for m in genes if m["group"] == group and m["nav"]["place"] == "list" and not m["nav"].get("under")]
    return sorted(rows, key=lambda m: (maturity_now(m) == "lab", m["nav"]["order"], m["id"]))


def nav_groups(switch_on: Callable[[str], bool] = _always, extra: Iterable[dict] = ()) -> list[dict]:
    """The groups with the links under each, ready for the template. `extra` is the
    shared genes in the organisation's lab (`rouh/genelab.py`), drawn after Rouh's own."""
    out = []
    here = [m for m in (*GENES, *extra) if shown(m, switch_on)]
    def row(m: dict, sub: bool = False) -> dict:
        nav = m["nav"]
        drawn = []
        for u in as_links(m):
            if "gene" not in u:
                drawn.append(u)
            elif shown(u["gene"], switch_on):
                drawn.append({**u, "row": row(u["gene"], sub=True)})
        css = " ".join(c for c in (nav.get("class", ""), "sb-nested" if sub else "") if c)
        return {**m, "name": plain_name(m), "row_id": row_id(m), "lab": maturity_now(m) == "lab",
                "opens": nav["opens"], "press": nav.get("press", ""),
                "controls": nav.get("controls", ""), "css": css,
                "marks": nav.get("marks", []), "plus": nav.get("plus"), "as_links": drawn,
                "hidden": bool(nav.get("while")), "shared": bool(m.get("shared")),
                "publisher_name": m.get("publisher_name", "")}

    for gid, gname in GROUPS:
        rows = [row(m) for m in in_list(gid, here)]
        out.append({"id": gid, "name": gname, "label": GROUP_LABELS.get(gid, gname), "icon": GROUP_ICONS[gid],
                    "counted": gid == COUNTED_GROUP, "foot": gid == FOOT_GROUP,
                    "genes": rows})
    from ..wording import ours

    return ours("", out)


def about(m: dict) -> str:
    """What a gene is, in a line, without its name said first: its title after "Name: ", or
    the whole title where it has no such start. The line under a section in its group's menu."""
    what = m["title"].split(": ", 1)[1] if ": " in m["title"] else m["title"]
    return what[:1].upper() + what[1:]


def section_rows(sec: dict) -> list[dict]:
    """The rows a section is in its group's menu: itself, none for a view of another section
    (`anatomy.under`), or one for each thing it is drawn as (`anatomy.as`)."""
    if sec["under"]:
        return []
    row = {"section": sec["id"], "item": "", "route": sec["route"], "name": sec["name"],
           "about": sec["about"], "icon": sec["icon"]}
    if sec["as"] == "ai":
        from ..ai_companies import COMPANIES

        return [{**row, "item": c["id"], "route": f"{sec['route']}/{c['id']}", "name": c["name"],
                 "about": c["about"], "icon": c["icon"]} for c in COMPANIES]
    return [row]


def anatomy(switch_on: Callable[[str], bool] = _always) -> list[dict]:
    """Anatomy's groups, each with its sections in the order its menu lists them: the one
    list the side list, the menus, the pages, their addresses and the status board are all
    drawn from. `lists` is its menu, one list of rows, or one for each of Connections' headings;
    `nested` the pages that stand under the group wherever Settings is listed (`nav.under`)."""
    out = []
    for gid, gname in ANATOMY:
        rows, nested = [], []
        for m in GENES:
            where = section_of(m)
            if where and where[0] == gid and shown(m, switch_on):
                sec = {"id": where[1], "gene": m["id"], "route": m["route"],
                       "name": m["anatomy"].get("name") or plain_name(m),
                       "title": m["anatomy"].get("name") or page_title(m),
                       "under": m["anatomy"].get("under", ""), "as": m["anatomy"].get("as", ""),
                       "category": m["anatomy"].get("category", ""),
                       "about": about(m), "icon": m["icon"]}
                rows.append((m["anatomy"]["order"], sec))
                if m["nav"].get("under") == gid:
                    nested.append((m["nav"]["order"], sec))
        rows.sort(key=lambda r: r[0])
        lists = [{"id": "", "name": "", "rows": [row for _, sec in rows for row in section_rows(sec)]}]
        if gid == CATEGORISED:
            lists = []
            for cid, cname in CONNECTION_CATEGORIES:
                here = [(at, row) for at, sec in rows if sec["category"] == cid for row in section_rows(sec)]
                for gene, category, at, name, says in CONNECTION_LINKS:
                    m = BY_ID.get(gene)
                    if category == cid and m and shown(m, switch_on):
                        here.append((at, {"section": "", "item": "", "route": m["route"], "name": name,
                                          "about": says, "icon": m["icon"]}))
                lists.append({"id": cid, "name": cname,
                              "rows": [row for _, row in sorted(here, key=lambda r: r[0])]})
        out.append({"id": gid, "name": gname, "route": f"{ANATOMY_ROOT}/{gid}", "icon": ANATOMY_ICONS[gid],
                    "sections": [sec for _, sec in rows], "lists": lists,
                    "nested": [{k: sec[k] for k in ("id", "name", "route", "icon")}
                               for _, sec in sorted(nested, key=lambda r: r[0])]})
    return out


def for_page(switch_on: Callable[[str], bool] = _always, extra: Iterable[dict] = ()) -> dict:
    """What the page is handed as JSON: the groups, and every gene it can open, the shared
    genes of the organisation's lab (`extra`) among them."""
    from ..wording import ours

    return ours("", {
        "groups": [{"id": g, "name": n} for g, n in GROUPS],
        "anatomy": anatomy(switch_on),
        "moved": sorted(MOVED),
        "went": {f"{ANATOMY_ROOT}/{group}/{name}": to for name, (group, to) in WENT.items()}
                | {f"/settings/{name}": to for name, (_, to) in WENT.items()},
        "genes": [{
            "id": m["id"], "name": m["name"], "group": m["group"], "route": m["route"],
            # Its row in Search, which the page finds by itself (`geneFound`).
            "names": search_names(m), "title": page_title(m), "about": search_about(m),
            "aliases": m["aliases"], "icon": m["icon"], "maturity": maturity_now(m),
            "place": m["nav"]["place"], "opens": m["nav"].get("opens", ""),
            "press": m["nav"].get("press", ""),
            "row": row_id(m) if m["nav"]["place"] == "list" else "",
            "shared": bool(m.get("shared")),
        } for m in (*GENES, *extra) if shown(m, switch_on)],
    })


def nav_keys() -> tuple[tuple[str, str], ...]:
    """Every pressable key of the navigation, `data-nav`, with the name it shows, in
    the order the navigation has them: each group's links (a link's plus right after
    it, and a link drawn as others as those), then the counted rows of the dedicated area."""
    out: list[tuple[str, str]] = []
    for gid in GROUP_IDS:
        for m in in_list(gid):
            out += links(m)
    out += [(m["id"], m["name"]) for m in GENES
            if m["nav"]["place"] == "dedicated" and m["nav"].get("counts")]
    return tuple(out)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def search_names(m: dict) -> list[str]:
    """What a gene is called: its own name, and its plain one in the navigation (`PLAIN_NAMES`)."""
    return [m["name"]] + ([plain_name(m)] if plain_name(m) != m["name"] else [])


def search_about(m: dict) -> str:
    """The line beside its name in Search: which tab it is under, and what it is, without its
    name said twice: "Anatomy - The card vault, the spending caps and Stripe"."""
    group = dict(GROUPS)[m["group"]] + (", shared" if m.get("shared") else "")
    what = m["title"][len(m["name"]) + 2:] if m["title"].startswith(m["name"] + ": ") else m["title"]
    what = what[:1].upper() + what[1:]
    return f"{group} - {what}" if what != m["name"] else group


def find(words: Iterable[str], switch_on: Callable[[str], bool] = _always, limit: int = 4,
         extra: Iterable[dict] = ()) -> list[dict]:
    """The genes a search's words name, best first: every word must begin a word of
    the gene's name or of one of its aliases. Its name matching beats an alias. `extra`
    is the shared genes of the organisation's lab, found the same way."""
    asked = [w for w in (str(x).lower().strip() for x in words) if w]
    # A letter or two is the start of a word on its way, not a place asked for.
    if len("".join(asked)) < 3:
        return []
    found = []
    for m in (*GENES, *extra):
        if not shown(m, switch_on):
            continue
        names = [_words(n) for n in search_names(m)]
        best = None
        for rank, said in [(0, n) for n in names] + [(1, _words(a)) for a in m["aliases"]]:
            if all(any(w.startswith(a) for w in said) for a in asked):
                best = rank
                break
        if best is not None:
            exact = any(" ".join(asked) == " ".join(n) for n in names)
            found.append((0 if exact else 1, best, m["nav"]["place"] != "list", m["name"], m))
    found.sort(key=lambda row: row[:4])
    return [row[-1] for row in found[:limit]]
