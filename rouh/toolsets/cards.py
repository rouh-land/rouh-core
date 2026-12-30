"""The registry's cards: what is put on the screen beside the conversation, brought back, revised and read.

`CardTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_card_tools` declares its tools
through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the handlers they run
follow it. `_keep`, which stores a card before it is drawn, is used by every other part that draws one. The plain
functions at the end say a card or a produced page as words, and hold what a model may draw to the blocks it may
write (`_only_the_models`, `_filled_blocks`). An earlier tool result and a link to Rouh itself are read here too.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import json
import time

from .. import artifacts, asking, clock, composing, inbox, linkedin, rouhlinks

SCREEN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Short heading for the card."},
        "description": {
            "type": "string",
            "description": (
                "One sentence saying what this card shows, in the words the person "
                "would use asking to see it again: 'every background job with its "
                "status and start time'. This is how they find it later, so write it "
                "for searching, not for decoration. Always supply it."
            ),
        },
        "blocks": {
            "type": "array",
            "description": "The content, top to bottom.",
            "items": {
                "type": "object",
                "properties": {
                    "block": {
                        "type": "string",
                        "enum": ["stat", "table", "list", "text", "code", "chart",
                                 "link", "image", "html", "sources"],
                        "description": (
                            "Which kind of block this is. The first seven are fixed "
                            "shapes; 'image' is a picture, 'html' is markup you "
                            "write yourself for anything the others cannot express, "
                            "and 'sources' is the numbered list of the pages the "
                            "card's footnotes point at. A code block's content goes "
                            "in 'text', with its language in 'language'; a text "
                            "block's in 'text' and a list's in 'items'."
                        ),
                    },
                    "label": {"type": "string"},
                    "value": {"type": "string"},
                    "hint": {"type": "string"},
                    "columns": {"type": "array", "items": {"type": "string"}},
                    "rows": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                    "items": {"type": "array", "items": {"type": "string"}},
                    "text": {
                        "type": "string",
                        "description": (
                            "text: the words, in Markdown. code: the code or the "
                            "command itself, exactly as it is to be copied. A "
                            "text or code block without it is refused."
                        ),
                    },
                    "language": {"type": "string",
                                 "description": "code: its language, such as bash or python."},
                    "kind": {"type": "string", "enum": ["bar", "line"]},
                    "labels": {"type": "array", "items": {"type": "string"}},
                    "values": {"type": "array", "items": {"type": "number"}},
                    "href": {"type": "string"},
                    "src": {
                        "type": "string",
                        "description": (
                            "image: the address of the picture, https. The picture "
                            "itself is drawn on the card, not a link to it, so give "
                            "the address of the image file (it ends .jpg, .png, .webp, "
                            ".gif or .svg) and not of the page it sits on."
                        ),
                    },
                    "alt": {
                        "type": "string",
                        "description": "image: what the picture shows, for somebody who cannot see it.",
                    },
                    "caption": {
                        "type": "string",
                        "description": "image: one line under the picture. Say where it is from.",
                    },
                    "width": {"type": "number", "description": "image: its width in pixels, if known."},
                    "height": {
                        "type": "number",
                        "description": (
                            "image: its height in pixels, if known. html: roughly how "
                            "tall to make the box to begin with; it then measures "
                            "itself and takes its real height."
                        ),
                    },
                    "html": {
                        "type": "string",
                        "description": (
                            "html: a fragment of HTML, with a <style> block and, if it "
                            "needs one, a small <script>. It is drawn in a frame of its "
                            "own with no access to anything around it, so write it as a "
                            "self-contained piece. Use the CSS variables --text, --dim, "
                            "--dimmer, --accent, --line, --line-soft, --panel, --bg, "
                            "--good, --warn, --bad, --sans and --mono and it will match "
                            "the rest of the screen, which is dark. Do not set a "
                            "background on the body: the card is the background. It "
                            "cannot fetch anything, so everything it needs must be in "
                            "it, apart from pictures, which may be https addresses. "
                            "Make it good to look at: one thing drawn large that "
                            "tells the answer at a glance (a number of 48 px or "
                            "more, bars, a drawing, the picture itself), the rest "
                            "small and quiet; what needs doing, if anything does, "
                            "right after it and never last; "
                            "two or three sizes, far apart; room "
                            "round things and edges that line up; --accent in one "
                            "place only; soft fills with rounded corners rather "
                            "than outlines, no box in a box. No labels in capitals "
                            "or monospace, no emoji or letters as icons (draw a "
                            "small line icon in SVG), no coloured line down a "
                            "side, no gradients. Fill the width "
                            "there is, down to a phone's, and mark everything the "
                            "trouble touches, not only where it began."
                        ),
                    },
                    "title": {
                        "type": "string",
                        "description": "chart and html: a heading over this block.",
                    },
                    "sources": {
                        "type": "array",
                        "description": (
                            "sources: every page the card was made from, in the "
                            "order of their numbers - the first is [1]. Its address "
                            "and its title, as the search result or the page gave "
                            "them."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "url": {"type": "string"},
                                "title": {"type": "string"},
                            },
                            "required": ["url"],
                        },
                    },
                },
                "required": ["block"],
            },
        },
    },
    "required": ["blocks"],
}


def _own_hosts(cfg) -> list[str]:
    """This installation's own host names, from its settings (`config.public_host_list`)."""
    try:
        return list(cfg.public_host_list())
    except Exception:                               # noqa: BLE001 - a bare config in a check
        return []


class CardTools:
    """Tools that put a card on the screen, bring it back, change it and read it."""

    def _card_tools(self) -> None:
        """A card shown, listed, brought back, read, revised; an earlier result; a link to Rouh itself."""
        self._own(
            "show_on_screen",
            "Put something on the screen beside you, composed out of blocks. Use this "
            "for anything that would be tedious or impossible to say out loud, then say "
            "one short sentence about it. Always prefer this over reading structured "
            "information aloud.\n\n"
            "The fixed blocks are stat, table, list, text, code, chart and link. Two "
            "more make the screen able to show anything at all:\n"
            "- image: a real picture, drawn on the card. Give src (an https address "
            "ending .jpg, .png, .webp, .gif or .svg), alt and a caption. Asked for a "
            "picture of something, show the picture; never offer a link instead.\n"
            "- html: markup you write yourself, drawn in a frame of its own. This is the "
            "way out of the fixed set, so reach for it whenever none of them is the "
            "right shape: a diagram, two things side by side, a timeline, a gallery of "
            "pictures, a floor plan, a family tree, a scoreboard, a screenshot with "
            "arrows on it, a layout you have invented for this one answer. Write the "
            "best presentation of the thing being asked about rather than picking the "
            "nearest block off a list.\n\n"
            "A card made from what you found on the web says where each thing on it "
            "came from. End it with a sources block listing every page you used, and "
            "only those, with its address and its title. Then put the page's number "
            "in square brackets straight after each item, row, cell or sentence that "
            "came from it: \"Hold the launch until May [2]\", or \"[1][3]\" when two "
            "pages say it. One page can be cited by many items. The screen turns each "
            "number into a link to its page in the list.\n\n"
            "Blocks may be mixed in one card and the card is drawn top to bottom.",
            SCREEN_SCHEMA,
            self._show,
            brief="Put a card on the screen: stats, a table, a list, a chart, a picture or your own HTML",
        )
        self._own(
            "what_was_on_screen",
            "Everything you have put on the screen, newest first, with its number, its "
            "title and the sentence describing it. Use this when the person asks about "
            "something they saw earlier - 'that table of jobs', 'what you showed me "
            "before'. Pass a query to narrow it down by words they used.",
            {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Words to match in the title or description."},
                    "limit": {"type": "integer", "description": "How many, default 20."},
                },
            },
            self._what_was_on_screen,
            brief="The cards shown so far, newest first, by number",
        )
        self._own(
            "show_again",
            "Put a card that was on the screen before back at the top of it, by its "
            "number. The person cannot point at the screen, so this is how they get "
            "back to something. Find the number with what_was_on_screen first.\n\n"
            "A card that has been revised keeps every version it has ever had. Pass "
            "version to bring an earlier one back - 'what did that table say before "
            "you changed it' - and leave it out for the one the card is on now.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "The card number."},
                    "version": {"type": "integer",
                                "description": "Which version, oldest is 1. The current "
                                               "one if left out."},
                },
                "required": ["id"],
            },
            self._show_again,
            brief="Bring an earlier card back to the top, by number",
        )
        self._own(
            "read_card",
            "Read the whole of anything you have produced before, without putting it "
            "on the screen: a card, a page or a document a job wrote into the "
            "workspace, or what a run changed. what_was_on_screen gives only a card's "
            "title and description, and show_again only draws it again for the "
            "person; this is how you see what it actually says - every block of a "
            "card with all its text, rows, code, html, pictures, links and sources, "
            "and every word of a page - so you can answer about it, quote it or build "
            "on it.\n\n"
            "Give id: a card's number, the id or the workspace path of a page or a "
            "document, or the id of a run's changes. Leave id out and give find to "
            "list what there is of every kind, newest first, with the id to read "
            "each by. Pass version for an earlier version, oldest is 1. A long page "
            "comes in parts: call again with the offset it gives. Reading never "
            "changes anything.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string",
                           "description": "A card number such as 1125, an id such as "
                                          "step-rouh:assistant:74.how-rouh-handles-email:"
                                          "74-01.email-paths, or a workspace path."},
                    "version": {"type": "integer",
                                "description": "Which version, oldest is 1. The current "
                                               "one if left out."},
                    "find": {"type": "string",
                             "description": "With no id: words to look for in titles, "
                                            "contents and paths. Empty lists the newest."},
                    "kind": {"type": "string", "enum": ["card", "page", "doc", "diff",
                                                         "file", "image"],
                             "description": "With no id: only this kind. diff is what a "
                                            "run changed."},
                    "offset": {"type": "integer",
                               "description": "Where to carry on reading a long page "
                                              "from, as the last part said."},
                },
            },
            self._read_card,
            brief="Read the whole of anything you produced before, without showing it",
        )
        # An earlier tool result, or an earlier picture, given back whole: what a stub in the history
        # names (`rouh/context_editing.py`, `rouh/recall.py`). Always loaded (`config.TOOLS_ALWAYS_LOADED`).
        self._own(
            "recall_result",
            "An earlier tool result is shown as a stub; call this when you need its contents again. "
            "Every tool result from an earlier turn reaches you as one line - the tool, its size, "
            "sometimes its first line, and an id - to keep the conversation small, and a picture or PDF "
            "the person attached before their last message is a line too. Give the id the stub names "
            "(a tool call's id such as toolu_01AbC, or file: and a file's id) and this gives back exactly "
            "what came back then, or shows the file again. A long earlier call of yours is shortened the "
            "same way, its long arguments cut: call:<its id> gives the call back whole. Prefer it to calling the tool again: it is "
            "instant, free and the same words. Results of this turn are already whole. Reading changes "
            "nothing. A long result comes in parts: call again with the offset it gives.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "The id the stub names."},
                    "offset": {"type": "integer",
                               "description": "Where to carry on reading a long result from, as the last "
                                              "part said."},
                },
                "required": ["id"],
            },
            self._recall_result,
            brief="The full contents of an earlier tool result now shown as a stub",
        )
        # A link to Rouh itself, read inside Rouh as the person, never fetched
        # from outside, where it is only a sign-in page (`rouh/rouhlinks.py`).
        # This installation's own names for itself, from its settings, never written in.
        own_hosts = ", ".join(_own_hosts(self.cfg))
        own_url = (getattr(self.cfg, "public_url", "") or "").rstrip("/") or "https://rouh.example.com"
        self._own(
            rouhlinks.TOOL,
            f"Read an address of Rouh's own - {own_hosts + ', or ' if own_hosts else ''}this server's "
            "own address - inside Rouh, as the person you are talking to, with what they "
            "may see there. Use it for every such link the person gives you, and never "
            "web_fetch or the browser, which see only a sign-in page. It reads mail "
            "cases (the part after # names the step: #approval-2 is the second decision "
            "the case asked for), the mail approvals, decisions, tasks and their steps "
            "and files, projects, chats, runs, cards, workspace pages and public links, "
            "reminders, goals, quests, History (the Active list, then the groups taken out), the brief and Synapse. Give the "
            "address whole, with its # part. A kind of page it cannot read yet is said "
            "to be not supported yet: say so in one sentence and never guess what the "
            "page shows.",
            {
                "type": "object",
                "properties": {
                    "url": {"type": "string",
                            "description": "The address, whole, as the person gave it, "
                                           f"such as {own_url}/mail/case/abc#approval-2."},
                },
                "required": ["url"],
            },
            self._read_rouh_link,
            area="tasks",
            brief=f"Read a link to Rouh itself ({own_hosts or 'its own address'}) as the person: cases, "
                  "decisions, tasks, chats, runs, cards, pages",
        )
        self._own(
            "revise_on_screen",
            "Change a card that is already on the screen, by its number, instead of "
            "drawing a second one. Use this when the person asks for something on the "
            "screen to be corrected, added to or brought up to date: 'add a column for "
            "cost', 'that number is wrong', 'sort it the other way'. The card keeps its "
            "number and its place, and the version it was on before is kept and can be "
            "brought back with show_again.\n\n"
            "Give the whole card as it should now read: the blocks replace what was "
            "there rather than being added to it. Draw a new card with show_on_screen "
            "when the person is asking about something else, not when they are asking "
            "for the same thing to be different.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "The card number."},
                    "title": {"type": "string", "description": "A new heading, if it changes."},
                    "description": {"type": "string",
                                    "description": "A new sentence describing it, if it changes."},
                    "blocks": SCREEN_SCHEMA["properties"]["blocks"],
                },
                "required": ["id"],
            },
            self._revise,
            brief="Change a card already on the screen, by number",
        )

    def _keep(self, spec: dict) -> tuple:
        """Store a card wherever cards are kept, and say what to draw.

        Stored before it is drawn, so the number on the card is the number the
        person can say back. Nothing is written into the workspace here, in
        either path: a card is a card until the person asks for it to be a
        numbered step (`_make_a_task`).
        """
        if artifacts.enabled():
            return artifacts.keep(self.memory, spec)
        card_id = self.memory.add_card(spec["title"], spec["description"], spec)
        return card_id, dict(spec, card_id=card_id, at=time.time())

    async def _show(self, args, emit):
        title = args.get("title") or "Rouh"
        description = (args.get("description") or "").strip()
        # A button that acts, a field that sends and a mailbox that answers are
        # only ever Rouh's own to draw (`rouh/asking.py`, `rouh/composing.py`,
        # `rouh/inbox.py`).
        blocks = _only_the_models(args.get("blocks") or [])
        blocks, refused = _filled_blocks(blocks)
        if refused:
            return refused
        card_id, spec = await asyncio.to_thread(
            self._keep, {"title": title, "description": description, "blocks": blocks})
        await emit({"type": "ui", "spec": spec})
        # The kind each block says it is, and only where it says one. A block
        # with no `block` key is refused by `steps.write_block` and drawn by
        # nothing, and it used to put a None straight into the join below,
        # which failed the whole tool call with a TypeError after the card had
        # already been drawn: the person saw "Nothing renderable in this one"
        # and the model was told its own call had errored.
        kinds = [str(b["block"]) for b in blocks
                 if isinstance(b, dict) and b.get("block")]
        note = "" if description else (
            " No description was given, so this one is hard to ask for again."
        )
        return (
            f"Shown on screen as card {card_id}: {', '.join(kinds) or 'nothing'}.{note}"
        )

    async def _revise(self, args, emit):
        """Draw a card again with a new body, keeping its number and its history."""
        from ..tools import _turns_chat

        if not artifacts.enabled():
            return ("Cards cannot be revised on this machine yet. Show a new one "
                    "with show_on_screen instead.")
        try:
            card_id = int(args.get("id"))
        except (TypeError, ValueError):
            return "That is not a card number. Call what_was_on_screen to get one."
        blocks = args.get("blocks")
        if blocks is not None:
            blocks, refused = _filled_blocks(_only_the_models(blocks))
            if refused:
                return refused
        title = args.get("title")
        description = args.get("description")
        if not blocks and title is None and description is None:
            return "Nothing to change. Give the blocks the card should show now."
        # Which try of the exchange being answered revised it, so a branch of the
        # conversation without that try shows the card as it was (`artifacts.on_branch`).
        # Only in a chat's own turn: a job's revision belongs to no branch.
        chat = _turns_chat()
        made_in = await asyncio.to_thread(self.memory.current_try, chat) if chat else None
        spec = await asyncio.to_thread(
            artifacts.revise, card_id, title=title, description=description,
            blocks=blocks, root=self._workspace(), made_in=made_in)
        if spec is None:
            return (f"There is no card {card_id}. Call what_was_on_screen to see "
                    "what there is.")
        await emit({"type": "ui", "spec": spec})
        version = spec.get("version")
        return (f"Card {card_id} is now at version {version}. The one before it is "
                f"kept and is still readable: show_again with version "
                f"{max(1, int(version or 1) - 1)} brings it back.")

    def _what_was_on_screen(self, args, emit):
        limit = int(args.get("limit") or 20)
        query = args.get("query") or ""
        if artifacts.enabled():
            rows = [{"id": r["card_id"], "ts": r["at"], "title": r["title"],
                     "description": r["description"], "versions": r["versions"]}
                    for r in artifacts.find(query, limit)]
        else:
            rows = self.memory.cards(limit=limit, query=query)
        if not rows:
            return "Nothing has been on the screen yet."
        out = []
        for r in rows:
            when = f"{clock.clock(r['ts'])} {clock.place()} time, {clock.ago(r['ts'])}"
            desc = r["description"] or "(no description was recorded)"
            versions = int(r.get("versions") or 1)
            said = f", {versions} versions" if versions > 1 else ""
            out.append(f"{r['id']}. {r['title']} - {desc} (shown at {when}{said})")
        return "\n".join(out)

    async def _show_again(self, args, emit):
        try:
            card_id = int(args.get("id"))
        except (TypeError, ValueError):
            return "That is not a card number. Call what_was_on_screen to get one."
        want = args.get("version")
        want = int(want) if isinstance(want, int) or str(want or "").isdigit() else None
        if artifacts.enabled():
            spec = artifacts.read(card_id, want)
            if spec is None and want is not None:
                return (f"Card {card_id} has no version {want}. Ask for it without a "
                        "version to get the one it is on now.")
            if spec is None:
                return (f"There is no card {card_id}. Call what_was_on_screen to see "
                        "what there is.")
            at, spec = spec["at"], dict(spec, again=True)
        else:
            row = self.memory.card(card_id)
            if row is None:
                return (f"There is no card {card_id}. Call what_was_on_screen to see "
                        "what there is.")
            at = row["ts"]
            spec = dict(row["spec"], card_id=row["id"], at=row["ts"], again=True)
        await emit({"type": "ui", "spec": spec})
        when = f"{clock.clock(at)} {clock.place()} time, {clock.ago(at)}"
        said = f" This is version {spec['version']} of {spec['versions']}." if \
            spec.get("versions", 1) > 1 else ""
        return (f"Card {card_id} is back at the top of the screen. It was first "
                f"shown at {when}.{said}")

    async def _read_rouh_link(self, args, emit):
        """One of Rouh's own addresses, read inside Rouh as the speaker (`rouh/rouhlinks.py`)."""
        got = await rouhlinks.read(self, str((args or {}).get("url") or ""))
        return got.text

    async def _recall_result(self, args, emit):
        """An earlier tool result or file, whole, from this chat and what it carries only (`rouh/recall.py`)."""
        from .. import recall
        from ..tools import _files_store

        chat = self.memory.answering_chat() if self.memory is not None else ""
        try:
            offset = int(args.get("offset") or 0)
        except (TypeError, ValueError):
            offset = 0
        return await asyncio.to_thread(recall.answer, chat or "", str(args.get("id") or ""), offset,
                                       _files_store())

    async def _read_card(self, args, emit):
        """Anything Rouh has produced, read back whole, and nothing emitted.

        `show_again` hands a card to the page and tells the model only that it
        did; this is the other half, what the thing says, for a turn that has
        to know rather than show. It only ever reads (`artifacts.contents`,
        `artifacts.find_any`, `Memory.card`), so nothing on the screen moves
        and no version is added.
        """
        which = str(args.get("id") if args.get("id") is not None else "").strip()
        want = args.get("version")
        if want in (None, ""):
            want = None
        else:
            try:
                want = int(want)
            except (TypeError, ValueError):
                return (f"{want!r} is not a version number. Versions are counted from "
                        "1, the oldest; leave it out for the one it is on now.")
        try:
            offset = max(0, int(args.get("offset") or 0))
        except (TypeError, ValueError):
            offset = 0
        if not artifacts.enabled():
            return await self._read_old_card(which, want)
        if not which:
            return await self._find_produced(args)
        if "/" in which:
            found = await asyncio.to_thread(artifacts.by_path, which)
            if found is None:
                return (f"Nothing Rouh produced is at {which}. Call read_card with "
                        "find to look for it by its words.")
            which = found
        got = await asyncio.to_thread(artifacts.contents, which, want,
                                      root=self._workspace())
        if got is None:
            what = f"card {which}" if which.isdigit() else which
            return (f"There is no {what}. Call read_card with find, or "
                    "what_was_on_screen, to see what there is.")
        if got["missing_version"]:
            return (f"{_named(got)} has no version {want}. It has {got['versions']}, "
                    "numbered from 1; leave version out to read the one it is on now.")
        if got["card"] is not None:
            return _card_contents(got["card"]["card_id"], got["card"])
        return _produced_contents(got, offset)

    async def _find_produced(self, args) -> str:
        try:
            limit = min(100, max(1, int(args.get("limit") or 20)))
        except (TypeError, ValueError):
            limit = 20
        rows = await asyncio.to_thread(artifacts.find_any, str(args.get("find") or ""),
                                       args.get("kind") or None, limit)
        if not rows and not str(args.get("find") or "").strip() and not args.get("kind"):
            return "Nothing has been produced yet: no cards, pages, documents or runs."
        if not rows:
            return "Nothing matches that. Try fewer words, or no kind."
        out = []
        for r in rows:
            when = f"{clock.clock(r['at'])} {clock.place()} time, {clock.ago(r['at'])}"
            bits = [f"{r['kind']} {r['handle']}: {r['title']}"]
            if r["description"]:
                bits.append(r["description"])
            if r["path"]:
                bits.append(f"at {r['path']}")
            if r["owner"]:
                bits.append(f"belongs to {r['owner']}")
            versions = int(r.get("versions") or 1)
            bits.append(f"made at {when}" + (f", {versions} versions" if versions > 1 else ""))
            out.append(" - ".join(bits))
        return ("Read any of these with read_card and the id after its kind.\n"
                + "\n".join(out))

    async def _read_old_card(self, which: str, want: int | None) -> str:
        """A card out of `memory.screen_cards`, where artifacts are switched off."""
        try:
            card_id = int(which)
        except (TypeError, ValueError):
            return ("Only cards can be read on this machine, by their number. Call "
                    "what_was_on_screen to get one.")
        row = await asyncio.to_thread(self.memory.card, card_id)
        if row is None:
            return (f"There is no card {card_id}. Call what_was_on_screen to see "
                    "what there is.")
        if want not in (None, 1):
            return f"Card {card_id} has no version {want}. It has only the one it was drawn as."
        spec = dict(row["spec"], card_id=row["id"], at=row["ts"],
                    title=row["spec"].get("title") or row["title"],
                    description=row["spec"].get("description") or row["description"])
        return _card_contents(card_id, spec)


def _card_contents(card_id: int, spec: dict) -> str:
    """A card whole, as `read_card` answers with it.

    A few lines saying which card and which version this is, then every block
    exactly as it is kept, as JSON: a table's every row, an html block's whole
    markup, a picture's address, alt and caption, a sources block's every page.
    JSON rather than prose because a block is already the exact shape the
    model wrote it in, and anything retold would be a preview of it.
    """
    at = spec.get("at")
    version, versions = spec.get("version"), spec.get("versions")
    lines = [f"Card {card_id}: {spec.get('title') or '(no title)'}"]
    if spec.get("description"):
        lines.append(f"Description: {spec['description']}")
    if version and versions:
        newest = " (the one it is on now)" if version == versions else ""
        lines.append(f"Version {version} of {versions}{newest}.")
    if at:
        lines.append(f"First shown at {clock.clock(at)} {clock.place()} time, "
                     f"{clock.ago(at)}.")
    if spec.get("filed"):
        lines.append(f"Filed as step {spec['filed']} ({spec.get('filed_rel') or ''}).")
    blocks = spec.get("blocks") or []
    lines.append(f"{len(blocks)} block{'' if len(blocks) == 1 else 's'}, whole, one to a line:")
    lines.extend(json.dumps(block, ensure_ascii=False) for block in blocks)
    return "\n".join(lines)


#: The most of a page's words handed back in one call. A page can be hundreds
#: of kilobytes of html; the rest comes in further calls, by offset.
READ_PART = 60_000

_KIND_SAID = {"page": "Page", "doc": "Document", "diff": "Run changes",
              "file": "File", "image": "Picture", "card": "Card"}


def _named(got: dict) -> str:
    return f"{_KIND_SAID.get(got['kind'], got['kind'].title())} {got['handle']}"


def _produced_contents(got: dict, offset: int = 0) -> str:
    """A page, a document, a run's changes or a file, as `read_card` answers."""
    lines = [f"{_named(got)}: {got['title'] or '(no title)'}"]
    if got["path"]:
        lines.append(f"In the workspace at {got['path']}.")
    if got["owner"]:
        lines.append(f"Belongs to {got['owner']}.")
    if got["versions"] and got["versions"] > 1:
        newest = " (the one it is on now)" if got["version"] == got["versions"] else ""
        lines.append(f"Version {got['version']} of {got['versions']}{newest}.")
    if got["at"]:
        lines.append(f"Made at {clock.clock(got['at'])} {clock.place()} time, "
                     f"{clock.ago(got['at'])}.")
    if got["note"]:
        lines.append(got["note"])
    if got["size"] is not None and got["text"] is None:
        lines.append(f"{got['size']:,} bytes of {got['mime'] or 'unknown type'}.")
    text = got["text"]
    if text is None:
        return "\n".join(lines)
    total = len(text)
    if offset >= total and total:
        lines.append(f"It is {total:,} characters long, so there is nothing after "
                     f"offset {offset}.")
        return "\n".join(lines)
    part = text[offset:offset + READ_PART]
    end = offset + len(part)
    if offset or end < total:
        rest = (f" Call read_card again with offset {end} for the rest."
                if end < total else " That is the end of it.")
        lines.append(f"Characters {offset:,} to {end:,} of {total:,}.{rest}")
    else:
        lines.append(f"All of it, {total:,} characters:")
    lines.append(part)
    return "\n".join(lines)


def _only_the_models(blocks) -> list:
    """Blocks the model wrote, without the kinds only Rouh's own code may draw.

    A button that acts (`asking`), a field that sends (`composing`), a
    mailbox that answers (`inbox`) and a list of people to research
    (`linkedin`) each carry a token the server signed, and a block the model
    made up would be one that looks like it works and does not. A harvested
    LinkedIn profile is only ever drawn from what was harvested.
    """
    from .. import shop_catalog

    return shop_catalog.strip(
        linkedin.strip(inbox.strip(composing.strip(asking.strip(blocks or [])))))


#: Where each fixed block keeps its content, for `_filled_blocks`.
_CONTENT_FIELD = {"code": "text", "text": "text", "list": "items"}


def _filled_blocks(blocks) -> tuple[list, str]:
    """The blocks with their content where the screen reads it, or why the card is refused.

    On 2 November 2026 card 2216 was drawn as two empty boxes saying only
    BASH and Copy: the model had put each command in "code" on a code block,
    which reads "text", and the field it did not know was dropped without a
    word. So "code" is taken as the other name for a code block's "text", and
    a code, text or list block left with nothing in it refuses the whole
    card, naming the block and the field, so the model sees its mistake and
    calls again rather than the person being shown an empty box.
    """
    from ..tools import _said

    out, empty = [], []
    for n, b in enumerate(blocks or [], 1):
        if not isinstance(b, dict):
            out.append(b)
            continue
        kind = b.get("block")
        if kind == "code" and not _said(b.get("text")) and isinstance(b.get("code"), str):
            b = dict({k: v for k, v in b.items() if k != "code"}, text=b["code"])
        field = _CONTENT_FIELD.get(kind)
        if field == "items":
            items = b.get("items")
            filled = isinstance(items, list) and any(_said(i) for i in items)
        elif field:
            filled = isinstance(b.get(field), str) and _said(b.get(field))
        else:
            filled = True
        if not filled:
            empty.append(f"block {n} ({kind}) has nothing in \"{field}\"")
        out.append(b)
    if not empty:
        return out, ""
    return out, ("Nothing was drawn: " + "; ".join(empty) + ". A code block's content "
                 "goes in \"text\", a text block's in \"text\" and a list's in "
                 "\"items\". Call again with every block filled in, or leave the "
                 "empty ones out.")
