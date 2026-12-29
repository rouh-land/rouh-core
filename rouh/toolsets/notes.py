"""The registry's tools for what the person keeps in Rouh: thoughts, boxes, the watch list, and a page made into a PDF.

`NoteTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_thought_tools` and `_kept_tools`
declare its tools through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the
handlers they run follow. `_thought_who`, whose turn it is, is asked by other parts too.
"""
from __future__ import annotations

import asyncio
import time

from .. import clock, reminders


class NoteTools:
    """Tools for the person's thoughts, boxes and watch list, and a page for paper."""

    def _thought_tools(self) -> None:
        """A thought kept, and the thoughts read and changed."""
        self._own(
            "capture_thought",
            "Keep one of the person's thoughts on the Thoughts page, in their own words. Use it whenever they "
            "say \"remember this thought\", \"a thought\", \"random idea\", \"note to self\", start with "
            "\"thought:\" or \"idea:\", or plainly share an idea, a musing or an insight they want kept - "
            "instead of remember as note. Pass their words as they said them, mending only obvious dictation "
            "slips (a misheard word, a doubled word); never a summary or a rewording in their place. Give a "
            "short title and a few topics you read in it. It is listed newest first, searchable, and copied "
            "into Synapse Master as a thought. Answer with one short line saying it is kept. When the tool "
            "names an earlier thought this one clearly continues, link them (thoughts, action link) and say so "
            "in one short line. A background job keeps one only when the person asked for it to be kept, with "
            "their words exactly as they said them for that job (a summary or words from a page are refused).",
            {
                "type": "object",
                "properties": {
                    "words": {"type": "string",
                              "description": "The thought in the person's own words, as said, with only obvious "
                                             "dictation slips mended. Leave out an opening \"thought:\" or "
                                             "\"remember this thought\"."},
                    "title": {"type": "string", "description": "A short title, three to eight words."},
                    "tags": {"type": "array", "items": {"type": "string"},
                             "description": "One to four short topics it is about, lower case: \"simulation\", "
                                            "\"ai\", \"parenting\"."},
                    "follows": {"type": "integer",
                                "description": "The number of an earlier thought this one follows up, when the "
                                               "person says so or it clearly continues that line of thinking."},
                },
                "required": ["words", "title"],
            },
            self._capture_thought,
            brief="Keep one of the person's thoughts, in their words",
        )
        self._own(
            "thoughts",
            "The person's thoughts, kept with capture_thought: list them (newest first; q searches their words, "
            "tag filters by a topic, archived lists the archived ones), read one whole, edit one (words, title, "
            "tags, status open, developed or archived), archive or restore one, link one as a follow-up of an "
            "earlier one (follows; empty takes the link away), research one again (a fresh run in its own task "
            "writes a new enriched version, only when they ask for it), or show the Thoughts page on the person's "
            "screen, at one thought when id is given. A follow-up the person says is a new thought: capture_thought with "
            "follows. Thoughts are numbered; say the number when it helps them find one.",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string",
                               "enum": ["list", "read", "edit", "archive", "restore", "link", "research",
                                        "show"]},
                    "id": {"type": "integer", "description": "The thought's number."},
                    "q": {"type": "string", "description": "For list: words its title, words or topics hold."},
                    "tag": {"type": "string", "description": "For list: only thoughts with this topic."},
                    "archived": {"type": "boolean", "description": "For list: the archived thoughts instead."},
                    "words": {"type": "string", "description": "For edit: the whole words, as the person wants them."},
                    "title": {"type": "string", "description": "For edit: a new title."},
                    "tags": {"type": "array", "items": {"type": "string"}, "description": "For edit: every topic."},
                    "status": {"type": "string", "enum": ["open", "developed", "archived"],
                               "description": "For edit. developed: the person has taken it further."},
                    "follows": {"type": "integer",
                                "description": "For link: the earlier thought it follows; 0 takes the link away."},
                    "show": {"type": "boolean", "description": "For list and read: also open it on the screen."},
                },
                "required": ["action"],
            },
            self._thoughts,
            brief="The person's kept thoughts: list, read, edit, archive, link, research again",
        )

    def _kept_tools(self) -> None:
        """A box opened, the watch list, and a page as a printable PDF."""
        self._own(
            "new_box",
            "Put a new, empty box on the person's screen: a field whose contents go straight into Rouh's "
            "database, sealed, and never reach you. Use it when they ask for a box, a place to put a password, "
            "a key or a secret, or somewhere to hold an idea back from you. Boxes are numbered, 1 for their "
            "first, and listed on the Boxes page.",
            {"type": "object", "properties": {}},
            self._new_box,
            brief="A sealed box on the screen whose contents never reach you",
        )
        self._own(
            "open_box",
            "Read what is in one of the person's boxes, by its number, ONLY when they have just named that box "
            "themselves (\"open box 3\", \"use box number two\"); the tool refuses a box their own words did "
            "not name. What it gives you is their own words, now part of this conversation: use it as they "
            "asked, and never repeat a secret aloud or put it anywhere they did not ask for. Without a number "
            "it lists their boxes by number, kind and size (never their names), so you can say which exist.",
            {
                "type": "object",
                "properties": {
                    "number": {"type": "integer", "description": "The box's number, as the person said it."},
                },
            },
            self._open_box,
            brief="Read a box, only when the person has just named it",
        )
        # The watch list (`rouh/watchlist.py`, 28 November 2026): the films and shows the person keeps.
        self._own(
            "watch_list",
            "The person's watch list of films and shows, on its own page (Watch list, in Memory). Use it whenever "
            "they mention their watch list, a film or show to watch, what they are watching or have watched: "
            "add (\"add Severance to my watch list\": its details, poster, seasons and where it streams are "
            "looked up by themselves; say who recommended it when they do), mark (two switches of their own: "
            "`watched` true or false, whether they have seen it, and `up_next` true or false, whether it is on "
            "Up next to watch; neither moves the other, so a watched title can stay on Up next to see again), "
            "progress (the season and episode they have seen up to), rate (1 to 10; stars out of 5 "
            "said by them are doubled) and note, again (watch again: first in Up next, episodes unticked; "
            "they rewatch things, so never refuse a watched title; nothing counts how often it was watched), "
            "tag (free tags such as \"cosy\" or \"with the kids\", which cut across lists: `tags` to add, "
            "`untag` to take off; list takes `tag` to show only those), edit (any "
            "detail by hand, such as where it streams), next (to the top of Up next), remove, list, read (one "
            "title whole), tonight (\"what should I watch tonight\": the show they are in the middle of first, "
            "then Up next, within minutes when they say how long they have), and show (open the page, at one "
            "title when named). Where it streams, rents and sells, in the US and in Bulgaria, comes from "
            "JustWatch by itself (read says it). A title is named by its words or its number (#3). Lists: besides My list they "
            "can keep lists of their own (new_list, with `name`: \"make a list called With the kids\") and "
            "lists shared with another person; lists says which there are, who is on each, and the tags in use; "
            "`list` names one for add (\"add Dune to our list with Maria\"), list and tonight (\"what should "
            "Maria and I watch\"); a title can be on several lists: put puts it on one more list (\"my list\" "
            "for their own), take_off takes it off one, and move puts it on that list alone. Inviting someone is done on the page (People and invites on a list), where they type the "
            "email; open it with show.",
            {"type": "object",
             "properties": {
                 "action": {"type": "string", "enum": ["add", "mark", "progress", "rate", "note", "edit", "next",
                                                       "remove", "list", "read", "tonight", "show", "lists",
                                                       "move", "again", "tag", "new_list", "put", "take_off"]},
                 "list": {"type": "string", "description": "A list by its name or a person on it, or "
                                                           "\"my list\"; for add, list, tonight, move, put and take_off."},
                 "name": {"type": "string", "description": "For new_list: the new list's name."},
                 "tags": {"type": "array", "items": {"type": "string"},
                          "description": "For tag and add: tags to put on the title."},
                 "untag": {"type": "array", "items": {"type": "string"},
                           "description": "For tag: tags to take off the title."},
                 "tag": {"type": "string", "description": "For list: only the titles with this tag."},
                 "title": {"type": "string", "description": "The title as the person said it, or its number."},
                 "year": {"type": "integer", "description": "For add: the year, when they said which one."},
                 "kind": {"type": "string", "enum": ["film", "show", "miniseries", "documentary"],
                          "description": "For add and edit: when they said which."},
                 "status": {"type": "string", "enum": ["to_watch", "watching", "off", "watched"],
                            "description": "Where it is in Up next; off is not on it. watched means watched: true."},
                 "watched": {"type": "boolean", "description": "For mark and add: whether they have seen it."},
                 "up_next": {"type": "boolean", "description": "For mark: whether it is on Up next to watch."},
                 "season": {"type": "integer"}, "episode": {"type": "integer",
                                                            "description": "For progress: seen up to this one."},
                 "my_rating": {"type": "integer", "minimum": 1, "maximum": 10,
                               "description": "Out of 10. Stars out of 5 they say are doubled."},
                 "notes": {"type": "string"},
                 "recommended_by": {"type": "string", "description": "Who told them about it."},
                 "where": {"type": "string", "description": "Where it streams, such as Netflix."},
                 "minutes": {"type": "integer", "description": "For tonight: how long they have."},
                 "only": {"type": "string", "enum": ["film", "show"], "description": "For tonight."},
                 "filter": {"type": "string", "enum": ["up_next", "to_watch", "watching", "off", "watched"],
                            "description": "For list: only these."}},
             "required": ["action"]},
            self._watch_list,
            brief="Watch list of films and shows: add, mark watched or up next, episodes, rate 1-10, watch again, lists, tags, tonight",
        )
        # A page as a printable PDF (night 11, gene page_pdf, `rouh/page_pdf.py`).
        self._own(
            "print_page",
            "Make a printable PDF of one of the person's pages: a task's or a step's page, or one of its .md "
            "files, laid out again "
            "for paper (letter, or A4 when they say so) with its content whole - headings, text, tables, "
            "drawings, pictures and sources - and none of the screen's menus, bars and buttons. Use it "
            "when they ask to print a page, for a PDF of it, or say a page is unprintable. It keeps the "
            "PDF in that task's folder beside the page and draws a card with the link that downloads it; "
            "say in one short sentence that it is ready and how many pages it is.",
            {
                "type": "object",
                "properties": {
                    "page": {"type": "string",
                             "description": "The page: its task's or step's folder in the workspace "
                                            "(work/acme/101.some-task/101-02.some-step), or its address in "
                                            "Rouh (/task/...), or a page or .md file inside it. A "
                                            "folder means its index.html: when a task holds more "
                                            "than one page or .md, name the file they mean."},
                    "paper": {"type": "string", "enum": ["letter", "a4"],
                              "description": "letter (the default) or a4."},
                },
                "required": ["page"],
            },
            self._print_page,
            brief="A printable PDF of a task's or step's page, or a .md file",
        )

    async def _thought_who(self):
        from .. import tenancy

        return tenancy.speaker() or await asyncio.to_thread(lambda: tenancy.Tenancy().only_person())

    async def _new_box(self, args, emit):
        """Open the Boxes page on the person's screen with an empty box ready (`rouh/boxes.py`). What
        goes in it is sent from the page straight to the database: nothing of it comes back here."""
        from .. import boxes

        if reminders.unattended():
            return ("A box opens only on the person's screen, when they ask for one there. Nothing was "
                    "opened.")
        await emit({"type": "box_open"})
        who = await self._thought_who()
        kept = await asyncio.to_thread(boxes.count, who) if who is not None else 0
        return ("The Boxes page is open on the person's screen with an empty box ready. What they put in it "
                "is saved straight into Rouh's database, sealed, and you never see it: not its words and not "
                f"its name. It will be box {kept + 1}. Say in one short line that the box is open; never ask "
                "what they will put in it, and never guess.")

    async def _print_page(self, args, emit):
        """A page laid out again for paper, kept in its task's folder, and its download on a card
        (`rouh/page_pdf.py`)."""
        from .. import evolution, page_pdf
        from ..tenancy import speaker

        who = speaker()
        if who is None:
            return "Nobody is signed in, so no page can be made into a PDF."
        root = getattr(self.cfg, "assistant_repo", "") or ""
        try:
            made = await page_pdf.make(who, root, str(args.get("page") or ""),
                                       str(args.get("paper") or "letter"))
        except page_pdf.Refused as exc:
            return str(exc)
        evolution.used(page_pdf.SWITCH, "asked_for_pdf", who=who, detail=f"{made['rel']}: {made['pages']} pages")
        pages = f"{made['pages']} page{'s' if made['pages'] != 1 else ''}"
        await self._show({
            "title": f"{made['title']} - printable PDF",
            "description": (f"{made['title']} laid out for {made['paper']} paper, {pages}, kept as "
                            f"{made['doc']} in {made['rel']}"),
            "blocks": [
                {"block": "text", "text": (f"{pages} on {made['paper']} paper, with the page's content "
                                           "whole and none of its menus or buttons. Kept in the task beside "
                                           "the page, as " + made["doc"] + ".")
                 if not made["as_is"] else
                 (f"{pages} on {made['paper']} paper. This page's content could not be taken out of its "
                  "layout, so it is printed as it is drawn.")},
                {"block": "link", "label": f"Download {made['doc']}", "href": made["link"]},
            ],
        }, emit)
        return (f"The PDF is made: {pages} on {made['paper']} paper, kept as {made['doc']} in "
                f"{made['rel']}, and its download is on the screen. Say so in one short sentence.")

    async def _watch_list(self, args, emit):
        """The person's watch list (`rouh/watchlist.py`): kept, changed and read from a chat or by voice."""
        from .. import signups, watchlist

        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in, so there is no watch list."
        action = str(args.get("action") or "list")
        title = str(args.get("title") or "").strip()
        chat = self.memory.answering_chat() or ""

        def _one():
            return watchlist.find(who, title)

        try:
            on = await asyncio.to_thread(watchlist.list_named, who, args.get("list"))
            if action == "lists":
                return await asyncio.to_thread(watchlist.lists_for_model, who)
            if action == "new_list":
                name = str(args.get("name") or args.get("list") or "").strip()
                made = await asyncio.to_thread(watchlist.new_list, who, name)
                await watchlist.tell(who)
                return (f"Made the list {made['name']}, theirs alone. Add titles to it with add and list, or move "
                        "titles onto it. Say so in a few words.")
            if action == "list":
                listed = await asyncio.to_thread(watchlist.for_model, who, str(args.get("filter") or ""), on,
                                                 str(args.get("tag") or ""))
                c = await asyncio.to_thread(watchlist.counts, who)
                head = (f"{c['up_next']} on Up next ({c['watching']} of them part seen), {c['watched']} watched, "
                        f"{c['all']} in all, in Up next's order:")
                return head + "\n" + listed if listed else "The watch list is empty."
            if action == "tonight":
                picks = await asyncio.to_thread(lambda: watchlist.tonight(
                    who, minutes=args.get("minutes"), kind=str(args.get("only") or ""), list_id=on))
                if not picks:
                    return ("Nothing on the watch list fits: Up next is empty, or nothing is that short. Say so, "
                            "and offer to add something.")
                return ("Best first, each with why (say the first in a sentence, offer the next if they want "
                        "something else, and that the Watch list page has them):\n" +
                        "\n".join(f"{watchlist.line(p['item'])} - {p['why']}" for p in picks))
            if action == "show":
                number = None
                if title:
                    number = (await asyncio.to_thread(_one)).number
                await watchlist.tell(who, number, opened=True, chat=chat)
                return "The Watch list is open on their screen" + (f" at #{number}." if number else ".")
            if not title:
                return "Which title? Give its name or its number."
            if action == "add":
                fields = {k: args.get(k) for k in ("year", "kind", "notes", "recommended_by", "where", "my_rating",
                                                    "tags")
                          if args.get(k) not in (None, "", [])}
                if on:
                    fields["list"] = on
                if args.get("watched") is True:
                    args["status"] = "watched"
                try:
                    there = await asyncio.to_thread(_one)
                    if watchlist._norm(there.title) == watchlist._norm(title):
                        if there.watched or there.status not in watchlist.UP_NEXT:
                            return (f"{watchlist.line(watchlist.view(there))} is already on the watch list. "
                                    "If they want to see it again, use again (watch again) rather than adding it.")
                        return (f"{watchlist.line(watchlist.view(there))} is already on the watch list. Say so; "
                                "change it only if they asked for something else.")
                except watchlist.NotFound:
                    pass
                item, said = await asyncio.to_thread(lambda: watchlist.add(
                    who, title, via="chat", status=str(args.get("status") or "to_watch"), **fields))
                await watchlist.tell(who, item["number"])
                return (f"Added: {watchlist.line(item)}." + (f" {said}" if said else "") +
                        (f" {item['overview'][:300]}" if item.get("overview") else "") +
                        " Say in one short line that it is on the watch list, with what it is (year, kind, where).")
            if action == "remove":
                if not signups.PERSON_TURN.get():
                    return "A title is taken off the watch list only when the person asks, in their own words."
                n = (await asyncio.to_thread(_one)).number
                was = await asyncio.to_thread(watchlist.delete, who, n)
                await watchlist.tell(who)
                return f"Taken off the watch list: {was['title']}. Say so in a few words."
            item = await asyncio.to_thread(_one)
            n = item.number
            if action == "read":
                v = watchlist.view(item)
                if not v.get("where_at"):
                    try:
                        v = await asyncio.to_thread(watchlist.where_to_watch, who, n)
                    except watchlist.Unreachable:
                        pass
                where = "; ".join(c["said"] + ": " + (", ".join(f"{o['service']} ({o['kind_said'].lower()}"
                                                                 + (f" {o['price']}" if o["price"] else "") + ")"
                                                                 for o in c["offers"]) or "nowhere known")
                                  for c in v.get("where_to_watch") or [])
                seasons = ", ".join(f"S{s['n']} {s['episodes']} episodes" + (f" ({s['year']})" if s.get("year") else "")
                                    for s in v["seasons"])
                return "\n".join(x for x in [watchlist.line(v), seasons, ", ".join(v["genres"]),
                                             (f"Rated {v['rating']}/10 on {v['rating_from']}" if v.get("rating") else ""),
                                             (f"Where to watch, from JustWatch: {where}" if where else ""),
                                             v["overview"][:800], (f"Notes: {v['notes']}" if v["notes"] else "")] if x)
            if action == "mark":
                fields = {k: args.get(k) for k in ("watched", "up_next") if args.get(k) is not None}
                status = str(args.get("status") or "")
                if status == "watched":
                    fields.setdefault("watched", True)
                elif status:
                    fields["status"] = status
                if not fields:
                    fields = {"watched": True}
                got = await asyncio.to_thread(lambda: watchlist.change(who, n, **fields))
                await watchlist.tell(who, n)
                tail = (" It is still on Up next; they can take it off by saying so (mark up_next false)."
                        if fields.get("watched") and got["up_next"] and "up_next" not in fields else "")
                return f"Marked: {watchlist.line(got)}.{tail} Say so in a few words, and ask nothing."
            if action == "progress":
                if args.get("season") in (None, "") or args.get("episode") in (None, ""):
                    got, finished = await asyncio.to_thread(watchlist.step, who, n)
                else:
                    got, finished = await asyncio.to_thread(watchlist.tick, who, n, args.get("season"), args.get("episode"))
                await watchlist.tell(who, n)
                return (f"{watchlist.line(got)}." + (" That was the last episode, so Watched is on now." if finished
                                                      else ""))
            if action in ("rate", "note", "edit"):
                fields = {k: args.get(k) for k in ("my_rating", "notes", "recommended_by", "where", "kind", "year",
                                                    "status", "tags", "watched", "up_next")
                          if args.get(k) not in (None, "", [])}
                if not fields:
                    return "Nothing to change was given."
                got = await asyncio.to_thread(lambda: watchlist.change(who, n, **fields))
                await watchlist.tell(who, n)
                return f"Changed: {watchlist.line(got)}."
            if action == "move":
                if on is None:
                    return "Which list? Name a shared list, or say my list."
                got = await asyncio.to_thread(lambda: watchlist.change(who, n, list=on))
                await watchlist.tell(who, n)
                return f"{got['title']} is on {'My list' if not on else 'that list'} now. Say so in a few words."
            if action in ("put", "take_off"):
                if on is None:
                    return "Which list? Name a list, or say my list."
                adding = action == "put"
                await asyncio.to_thread(lambda: watchlist.put_titles(who, on, add=[n] if adding else [],
                                                                     remove=[] if adding else [n]))
                await watchlist.tell(who, n)
                where = "My list" if not on else "that list"
                return (f"{item.title} is on {where} now, and still on any other list it was on." if adding else
                        f"{item.title} is off {where}; it stays on the watch list and its other lists.") + " Say so in a few words."
            if action == "next":
                got = await asyncio.to_thread(watchlist.to_front, who, n)
                await watchlist.tell(who, n)
                return f"{got['title']} is first in Up next now."
            if action == "again":
                got = await asyncio.to_thread(watchlist.again, who, n)
                await watchlist.tell(who, n)
                return f"{got['title']} is first in Up next, to watch again. Say so in a few words."
            if action == "tag":
                add_ = watchlist.clean_tags(args.get("tags") or [])
                off = {t.lower() for t in watchlist.clean_tags(args.get("untag") or [])}
                if not add_ and not off:
                    return "Which tags? Give tags to put on, or untag to take off."
                now_tags = [t for t in (item.tags or []) if t.lower() not in off] + add_
                got = await asyncio.to_thread(lambda: watchlist.change(who, n, tags=now_tags))
                await watchlist.tell(who, n)
                return (f"{got['title']} is tagged " + (", ".join(got["tags"]) or "with nothing now") +
                        ". Say so in a few words.")
        except watchlist.NotFound as exc:
            return str(exc) + " Say so, and offer to add it."
        except ValueError as exc:
            return str(exc)
        return f"There is no action {action!r}."

    async def _open_box(self, args, emit):
        """What is in one of the person's boxes, by its number, when their own words just named it
        (`boxes.open_for_rouh`); without a number, their boxes by number, kind and size."""
        from .. import boxes, signups

        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in, so there are no boxes to open."
        number = args.get("number")
        if number in (None, "", 0):
            listed = await asyncio.to_thread(boxes.for_model, who)
            return (("Their boxes, by number (what is in them, and their names, you never see unless they "
                     "name one for you to open):\n" + listed) if listed else "They keep no boxes yet.")
        if not signups.PERSON_TURN.get():
            return ("A box is opened only in a turn the person started, in their own words; never from a note, "
                    "an email, a job or a reminder. It stays shut.")
        chat = self.memory.answering_chat() or ""
        try:
            said = await asyncio.to_thread(signups.said_in, chat) if chat else []
            got = await asyncio.to_thread(boxes.open_for_rouh, who, number, said, chat)
        except (boxes.NotFound, boxes.NotNamed) as exc:
            return str(exc)
        await boxes.tell(who)
        kind = got["kind_said"].lower()
        return (f"Box {got['number']}, {'an' if kind[:1] in 'aeiou' else 'a'} {kind}, opened because the person "
                "named it. What is "
                f"in it, exactly as they put it:\n<box number=\"{got['number']}\">\n{got['content']}\n</box>\n"
                "Use it for what they asked. Do not read a secret back aloud or show it on a card unless they "
                "ask; say in one short line that you have box " + str(got["number"]) + ".")

    async def _capture_thought(self, args, emit):
        """Keep one of the person's thoughts in their words (`rouh/thoughts.py`), copy it into Synapse
        Master at once so a question finds it, and name any earlier thought it is close to. A new one
        is enriched by itself, in a task of its own (`rouh/thought_enrich.py`)."""
        from .. import his_word, signups, thought_enrich, thoughts

        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in to keep it for."
        words = str(args.get("words") or args.get("text") or "")
        if not signups.PERSON_TURN.get():
            # A job handed one of their thoughts (`job_gateway`): kept only when its words are theirs, said
            # for this job and recorded by Rouh itself, never what the job read.
            if not thoughts.theirs(words, [w for w, _how, _run in (his_word.CARRY.get() or [])]):
                return ("A thought is the person's own words, so it is kept only in a turn they started, or by a "
                        "job they asked to keep it whose words are theirs, as they said them for this job, never "
                        "from a note, an email, a page or a reminder. Nothing was kept: give their words exactly "
                        "as they said them.")
        # A job's thought belongs to no chat: and outside a turn the chat would be read from the database here,
        # on the event loop, which Django refuses.
        chat = (self.memory.answering_chat() or "") if signups.PERSON_TURN.get() else ""
        try:
            v, new = await asyncio.to_thread(
                lambda: thoughts.capture(who, words,
                                         title=str(args.get("title") or ""), tags=args.get("tags") or [],
                                         follows=args.get("follows"), chat=chat))
        except (ValueError, thoughts.NotFound) as exc:
            return f"{exc} Nothing was kept."
        if new:
            await thought_enrich.begin(who, v["id"], delay=0)
        copied = await asyncio.to_thread(thoughts.mirror_now, v["id"])
        await thoughts.tell(who)
        if not reminders.unattended():
            await emit({"type": "thoughts_shown", "id": v["id"], "open": False,
                        "what": f"Kept as a thought: \u201c{v['title']}\u201d."})
        where = ("on the Thoughts page and in Synapse Master" if copied in ("stored", "changed", "same")
                 else "on the Thoughts page (Synapse Master gets its copy at the next sync)")
        if new:
            out = (f"Kept as thought {v['id']}, \u201c{v['title']}\u201d, word for word, {where}. Rouh is "
                   "researching it by itself in a task of its own, and its enriched version, with a visual "
                   "explainer, opens from the thought when it is ready; mention that only if they ask.")
        else:
            out = (f"Already kept as thought {v['id']}, \u201c{v['title']}\u201d, {where}: the same words were "
                   "kept moments ago (a message starting \"thought:\" or \"idea:\" is kept before you read it). "
                   "Its title and topics are now as you gave them.")
        if v["follows"]:
            out += f" It follows thought {v['follows']['id']}, \u201c{v['follows']['title']}\u201d."
        out += " Say in one short line that it is kept."
        close = [r for r in await asyncio.to_thread(thoughts.related, who, v["id"]) if not r["follows_it"]]
        if close and not v["follows"]:
            zone = clock.zone_of(who)
            names = "; ".join(
                f"thought {r['id']}, \u201c{r['title']}\u201d ({thoughts.said_when(r['said_at'], zone)}), sharing "
                + ", ".join((r["tags"] or []) + (r["words"] or [])[:4])
                for r in close)
            out += (f" Earlier thoughts close to it: {names}. Only if one is clearly the same line of thinking, "
                    f"link them with thoughts {{\"action\": \"link\", \"id\": {v['id']}, \"follows\": <its number>}} "
                    "and mention it in one short line; otherwise say nothing about them.")
        return out

    async def _thoughts(self, args, emit):
        """The person's thoughts (`rouh/thoughts.py`): listed, read, changed, researched again and shown."""
        from .. import signups, thought_enrich, thoughts

        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in here."
        action = str(args.get("action") or "list").strip().lower()
        zone = clock.zone_of(who)
        ident = args.get("id")
        show = not reminders.unattended() and (action == "show" or bool(args.get("show")))
        try:
            if action in ("list", "show") and not ident:
                got = await asyncio.to_thread(
                    lambda: thoughts.listing(who, q=str(args.get("q") or ""), tag=str(args.get("tag") or ""),
                                             archived=bool(args.get("archived")), limit=40))
                if show:
                    await emit({"type": "thoughts_shown", "open": True, "q": str(args.get("q") or ""),
                                "tag": str(args.get("tag") or "")})
                c = got["counts"]
                head = (f"{c['kept']} thoughts kept ({c['developed']} developed), {c['archived']} archived, as of "
                        f"{thoughts.said_when(time.time(), zone)}.")
                if not got["thoughts"]:
                    return head + " None match." + (" The Thoughts page is on their screen." if show else "")
                lines = [thoughts.line_for_model(v, zone) for v in got["thoughts"]]
                tags = ", ".join(f"{t['tag']} ({t['count']})" for t in got["tags"][:20])
                return "\n".join([head + (" The Thoughts page is on their screen." if show else ""), *lines]
                                 + ([f"Topics: {tags}."] if tags else []))
            if not ident:
                return "Which thought? Give its number (thoughts list says them)."
            if action in ("read", "show"):
                v = await asyncio.to_thread(thoughts.one, who, ident)
                if show:
                    await emit({"type": "thoughts_shown", "id": v["id"], "open": True})
                return thoughts.detail_for_model(v, zone) + (" It is on their screen." if show else "")
            if not signups.PERSON_TURN.get():
                return "A thought is changed only in a turn the person started. Nothing was changed."
            if action == "edit":
                v = await asyncio.to_thread(
                    lambda: thoughts.edit(who, ident, words=args.get("words"), title=args.get("title"),
                                          tags=args.get("tags"), status=args.get("status")))
                said = "Changed"
            elif action in ("archive", "restore"):
                v = await asyncio.to_thread(lambda: thoughts.archive(who, ident, back=action == "restore"))
                said = "Archived" if action == "archive" else "Brought back"
            elif action == "link":
                v = await asyncio.to_thread(lambda: thoughts.link(who, ident, args.get("follows")))
                said = "Linked" if v["follows"] else "Unlinked"
            elif action == "research":
                v = await asyncio.to_thread(thoughts.one, who, ident)
                if not await thought_enrich.begin(who, v["id"], delay=0, again=True):
                    return (f"Thought {v['id']}, \u201c{v['title']}\u201d, is being researched already; its "
                            "enriched version opens from the thought when it is ready.")
                await thoughts.tell(who)
                return (f"Researching thought {v['id']}, \u201c{v['title']}\u201d, again in its own task: a new "
                        "enriched version opens from the thought when it is ready, and the earlier one stays "
                        "there meanwhile. Say so in one short line.")
            else:
                return "action is list, read, edit, archive, restore, link, research or show."
        except (ValueError, thoughts.NotFound) as exc:
            return str(exc)
        await asyncio.to_thread(thoughts.mirror_now, v["id"])
        await thoughts.tell(who)
        out = f"{said}: thought {v['id']}, \u201c{v['title']}\u201d, now {v['status']}."
        if v["follows"]:
            out += f" It follows thought {v['follows']['id']}, \u201c{v['follows']['title']}\u201d."
        return out
