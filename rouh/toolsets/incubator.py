"""The registry's incubator tools: the one list of ideas for Rouh's new genes and mutations (`rouh/incubator.py`).

`IncubatorTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_incubator_tools` declares its
tools through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the handlers
they run follow it.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import contextlib

from .. import reminders, signups, tenancy
from .. import incubator as _incubator


class IncubatorTools:
    """Tools that list, read, add to, change and score the Incubator's ideas."""

    def _incubator_tools(self) -> None:
        """An idea listed, read, added, edited, given a status, merged, linked and scored."""
        from ..tools import FAMILY

        # The Incubator (`rouh/incubator.py`): one list of ideas for Rouh's new genes and mutations.
        _inc = ("The Incubator, in Evolution, is the one list of ideas for Rouh's new genes and mutations, "
                "numbered INC-<n>. ")
        self._own(
            "incubator_list",
            _inc + "List and filter its ideas: q finds words in the title, the original text, notes or the "
            "source's own name (I-028, N-019, 70-01); status, category, kind and source filter; sort by score "
            "(highest first), one of its parts, number, newest or updated. Each line has its score and parts. "
            "Without filters it says the counts and the first ideas.",
            {"type": "object", "properties": {
                "q": {"type": "string"},
                "status": {"type": "array", "items": {"type": "string", "enum": list(_incubator.STATUS_IDS)}},
                "category": {"type": "array", "items": {"type": "string", "enum": list(_incubator.CATEGORY_IDS)}},
                "kind": {"type": "string", "enum": ["gene", "mutation", "unknown"]},
                "source": {"type": "array", "items": {"type": "string", "enum": list(_incubator.SOURCE_IDS)}},
                "sort": {"type": "string", "enum": ["score", "impact", "stars", "confidence", "frequency", "pain",
                                                    "clarity", "risk", "number", "newest", "updated", "title"]},
                "limit": {"type": "integer", "description": "How many, at most; 60 unless given."},
                "show": {"type": "boolean", "description": "Also open the Incubator's page on the screen."}}},
            self._incubator_list, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_read",
            _inc + "Read one idea whole: its original words exactly as written, its links, notes, history and "
            "the ideas merged into it. id is INC-12, 12, or its name in its source (I-028, N-019).",
            {"type": "object", "properties": {"id": {"type": "string"},
                                              "show": {"type": "boolean", "description": "Also open it on the screen."}},
             "required": ["id"]},
            self._incubator_read, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_add",
            _inc + "Add an idea the person gives, in their words: the text exactly as they said it, a short title, "
            "and kind, category and tags when they are clear. Before adding, search with incubator_list so an "
            "idea already there is not added twice.",
            {"type": "object", "properties": {
                "title": {"type": "string"}, "text": {"type": "string", "description": "Their words, whole."},
                "kind": {"type": "string", "enum": ["gene", "mutation", "unknown"]},
                "gene": {"type": "string", "description": "For a mutation: the gene it changes."},
                "category": {"type": "string", "enum": list(_incubator.CATEGORY_IDS)},
                "tags": {"type": "array", "items": {"type": "string"}}},
             "required": ["title"]},
            self._incubator_add, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_edit",
            _inc + "Change an idea's title, kind, gene, category, tags or notes. Its original words never change: "
            "put a correction or a triage note in notes.",
            {"type": "object", "properties": {
                "id": {"type": "string"}, "title": {"type": "string"},
                "kind": {"type": "string", "enum": ["gene", "mutation", "unknown"]}, "gene": {"type": "string"},
                "category": {"type": "string", "enum": list(_incubator.CATEGORY_IDS)},
                "tags": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string", "description": "The whole notes, as they should now read."}},
             "required": ["id"]},
            self._incubator_edit, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_status",
            _inc + "Move one or more ideas to a status: new, triaged, in_build, built, parked or rejected, with a "
            "note saying why. go starts the run that builds the idea into Rouh (its change is then in Every change, in Mutations): only "
            "when the person says go or build it. To merge, use incubator_merge.",
            {"type": "object", "properties": {
                "ids": {"type": "array", "items": {"type": "string"}},
                "status": {"type": "string", "enum": [s for s in _incubator.STATUS_IDS if s != "merged"]},
                "note": {"type": "string"}},
             "required": ["ids", "status"]},
            self._incubator_status, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_merge",
            _inc + "Merge ideas that are the same idea into one: each of ids becomes Merged into `into`, which "
            "gains their sources and links; nothing of either is deleted.",
            {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}},
                                              "into": {"type": "string"}},
             "required": ["ids", "into"]},
            self._incubator_merge, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_link",
            _inc + "Link an idea to a task, a step, a chat, a page, a file, another idea, a feature request or the "
            "gene it became (kind gene also records what it was built as).",
            {"type": "object", "properties": {
                "id": {"type": "string"}, "kind": {"type": "string", "enum": list(_incubator.LINK_KINDS)},
                "label": {"type": "string"}, "href": {"type": "string", "description": "An address in Rouh or a URL."}},
             "required": ["id", "kind", "label"]},
            self._incubator_link, area="self",
            brief=FAMILY["incubator"])
        self._own(
            "incubator_score",
            _inc + "Every idea has a score, worked out from its parts: Score = Impact² × Confidence × Frequency × "
            "Pain × Stars × Clarity ÷ Risk. Impact 1-5 (squared; raised when it unblocks other ideas), confidence "
            "0.5-1, frequency 1-4 (4 daily, 3 weekly, 2 now and then, 1 once; raised by demand), pain 1, 1.5 or 2 "
            "(nice to have, annoying, broken today), stars 1-3 (×1, ×1.5, ×2), clarity 0.9-1, risk 1-1.5. No part "
            "for effort. explain: one idea's score, part by part with reasons. set: a part or the stars, as the "
            "person says (null gives it back to Rouh's value; stars 0 goes back to Rouh's suggestion); a re-score "
            "never changes what is set by hand. rescore: Rouh scores the ideas again now.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["explain", "set", "rescore"]},
                "ids": {"type": "array", "items": {"type": "string"}},
                "part": {"type": "string", "enum": ["impact", "confidence", "frequency", "pain", "clarity", "risk", "stars"]},
                "value": {"type": ["number", "null"]}},
             "required": ["action", "ids"]},
            self._incubator_scores, area="self",
            brief=FAMILY["incubator"])

    async def _incubator_who(self):
        return tenancy.speaker() or await asyncio.to_thread(lambda: tenancy.Tenancy().only_person())

    async def _incubator_told(self, emit, number=None, show: bool = False):
        """Every open Incubator page draws the list again; with show, the page opens at it."""
        with contextlib.suppress(Exception):
            await emit({"type": "incubator_changed", "open": bool(show) and not reminders.unattended(),
                        "number": int(number) if number else 0})

    async def _incubator_list(self, args, emit):
        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        kind = args.get("kind")
        kind = None if kind in (None, "") else ("" if kind == "unknown" else kind)
        try:
            got = await asyncio.to_thread(lambda: (_incubator.follow(who), _incubator.listing(
                who, q=str(args.get("q") or ""), status=args.get("status") or None,
                category=args.get("category") or None, kind=kind, source=args.get("source") or None,
                sort=str(args.get("sort") or "number")))[1])
            c = await asyncio.to_thread(_incubator.counts, who)
        except _incubator.Refused as exc:
            return str(exc)
        if args.get("show"):
            await self._incubator_told(emit, show=True)
        most = int(args.get("limit") or 60)
        head = (f"{len(got)} of {c['all']} ideas match. By status: "
                + ", ".join(f"{_incubator.STATUS_NAMES[s]} {c['status'].get(s, 0)}" for s in _incubator.STATUS_IDS
                            if c["status"].get(s)) + ".")
        lines = [_incubator.line_for_model(v) for v in got[:most]]
        if len(got) > most:
            lines.append(f"... and {len(got) - most} more: narrow it with q or the filters.")
        return "\n".join([head, *lines])

    async def _incubator_read(self, args, emit):
        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        try:
            v = await asyncio.to_thread(_incubator.one, who, args.get("id"))
        except _incubator.NotFound as exc:
            return str(exc)
        if args.get("show"):
            await self._incubator_told(emit, v["number"], show=True)
        return _incubator.detail_for_model(v)

    async def _incubator_change(self, emit, fn, said):
        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        try:
            got = await asyncio.to_thread(fn, who)
        except (_incubator.NotFound, _incubator.Refused) as exc:
            return str(exc) + " Nothing was changed."
        await self._incubator_told(emit, (got or {}).get("number") if isinstance(got, dict) else None)
        return said(got)

    async def _incubator_add(self, args, emit):
        kind = "" if args.get("kind") == "unknown" else str(args.get("kind") or "")
        return await self._incubator_change(emit, lambda who: _incubator.add(
            who, title=str(args.get("title") or ""), text=str(args.get("text") or args.get("title") or ""),
            kind=kind, gene=str(args.get("gene") or ""), category=str(args.get("category") or ""),
            tags=args.get("tags") or [], source="chat", by="Rouh, in a chat"),
            lambda v: f"Added {v['code']}, \u201c{v['title']}\u201d, {v['category_name']}, New.")

    async def _incubator_edit(self, args, emit):
        fields = {k: args.get(k) for k in _incubator.EDITABLE if k in args}
        if fields.get("kind") == "unknown":
            fields["kind"] = ""
        return await self._incubator_change(emit, lambda who: _incubator.edit(
            who, args.get("id"), by="Rouh, in a chat", **fields),
            lambda v: f"Changed {v['code']}: " + _incubator.line_for_model(v))

    async def _incubator_status(self, args, emit):
        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        status = str(args.get("status") or "")
        out = []
        for ident in (args.get("ids") or [])[:200]:
            try:
                if status == "go":
                    if not signups.PERSON_TURN.get():
                        out.append(f"{ident}: Go is set only in a turn the person started. Not changed.")
                        continue
                    got = await _incubator.go(who, ident, by="Rouh, in a chat, on the person's word")
                    out.append(got["said"])
                else:
                    v = await asyncio.to_thread(lambda i=ident: _incubator.set_status(
                        who, i, status, by="Rouh, in a chat", note=str(args.get("note") or "")))
                    out.append(f"{v['code']} is {v['status_name']}.")
            except (_incubator.NotFound, _incubator.Refused) as exc:
                out.append(f"{ident}: {exc}")
        await self._incubator_told(emit)
        return "\n".join(out) or "Say which ideas."

    async def _incubator_merge(self, args, emit):
        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        out = []
        for ident in (args.get("ids") or [])[:200]:
            try:
                v = await asyncio.to_thread(_incubator.merge, who, ident, args.get("into"), by="Rouh, in a chat")
                out.append(f"{v['code']} is merged into {v['merged_into']['code']}.")
            except (_incubator.NotFound, _incubator.Refused) as exc:
                out.append(f"{ident}: {exc}")
        await self._incubator_told(emit)
        return "\n".join(out) or "Say which ideas."

    async def _incubator_link(self, args, emit):
        return await self._incubator_change(emit, lambda who: _incubator.link(
            who, args.get("id"), kind=str(args.get("kind") or "link"), label=str(args.get("label") or ""),
            href=str(args.get("href") or ""), by="Rouh, in a chat"),
            lambda v: f"Linked {v['code']}: it has {len(v['links'])} links now.")

    async def _incubator_scores(self, args, emit):
        from .. import incubator_score

        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        action = str(args.get("action") or "explain")
        # Set in a turn the person started, a part is theirs; otherwise it is Rouh's hand, still kept.
        by = "you" if signups.PERSON_TURN.get() else "Rouh, in a chat"
        out = []
        for ident in (args.get("ids") or [])[:60]:
            try:
                if action == "set":
                    v = await asyncio.to_thread(lambda i=ident: incubator_score.set_part(
                        who, i, str(args.get("part") or ""), args.get("value"), by=by))
                    out.append(_incubator.line_for_model(v))
                elif action == "rescore":
                    v = await incubator_score.rescore(who, ident)
                    out.append(_incubator.line_for_model(v) + "\n" + incubator_score.explain(v))
                else:
                    v = await asyncio.to_thread(_incubator.one, who, ident)
                    out.append(_incubator.line_for_model(v) + "\n" + incubator_score.explain(v))
            except (_incubator.NotFound, _incubator.Refused) as exc:
                out.append(f"{ident}: {exc}")
        if action in ("set", "rescore"):
            await self._incubator_told(emit)
        return "\n\n".join(out) or "Say which ideas."
