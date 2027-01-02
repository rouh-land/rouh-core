"""The lines drawn among an answer's words: what its tools did, what recall found, how its model was picked.

They are kept as they go past (`note_tool`, `note_recall`, `note_route`) and put back in their places when the
chat is read again (`_told`), with the lines of plan written before each step folded away
(`rouh/plan_lines.py`).

`ToolLines` is one part of `memory.Memory`: its lock and its other methods are that class's.
"""
from __future__ import annotations

import json
import logging
import time

from django.db.models import Max, Q

from . import citing, plan_lines, turnrecords, worklabel
from .brain_results import run_named
from .memory_text import _plain
from .models.memory import RecallTimeline, RouteTimeline, ToolLine, TranscriptMessage

log = logging.getLogger("rouh.memory")

#: The blocks of an answer that are a tool being called, whoever ran it.
_CALLS = ("tool_use", "server_tool_use", "mcp_tool_use")


def _call_ids(blocks) -> list[str]:
    """The ids of the calls a stored answer made, in the order it made them."""
    if not isinstance(blocks, list):
        return []
    return [str(b["id"]) for b in blocks
            if isinstance(b, dict) and b.get("type") in _CALLS and b.get("id")]


def _input_text(value) -> str:
    """What a call was sent, as the text the page read it from (`toolInput`)."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value)


def _line(row: dict) -> dict:
    """One kept tool line, in the fields `tool_start` and `tool_end` carry. A call that gave a run work names it,
    read off its answer for the lines kept before that was written with them (`brain_results.run_named`)."""
    results = row["results"] or []
    if row["done"] and not results and (run := run_named(row["name"], row["summary"], row["ok"])):
        results = [{"run": run}]
    line = {"id": row["call_id"], "name": row["name"], "plain": worklabel.plain_doing(row["name"]), "input": row["input"],
            "done": row["done"], "ok": row["ok"], "summary": row["summary"],
            "results": results}
    if row["output"] is not None:
        line["output"] = row["output"]
    return line


def _parts(blocks, by_call: dict, first: list, last: list) -> list[dict] | None:
    """One answer as the page drew it live: its words and the rows of tool
    lines between them, `[{"text"} | {"tools": [...]}]` in order, or None when
    it drew no line at all.

    `by_call` is every kept line by the id of its call, and a call of this
    answer that has one is where its line goes. `first` are lines that started
    before this answer was written and that no block of it names (Luna's own
    web search), and go at the top; `last` are lines started inside its calls
    (a helper's), and go with its own calls. Lines next to each other with no
    words between are one row, in the order they started, as they were live.
    """
    if isinstance(blocks, str):
        blocks = [{"type": "text", "text": blocks}]
    blocks = blocks if isinstance(blocks, list) else []
    cuts = [i for i, b in enumerate(blocks)
            if isinstance(b, dict) and b.get("type") in _CALLS and str(b.get("id")) in by_call]
    if not cuts and not first and not last:
        return None
    pieces = citing.footnoted_pieces(blocks, cuts)
    parts: list[dict] = []

    def tools(lines):
        if not lines:
            return
        if parts and "tools" in parts[-1]:
            parts[-1]["tools"].extend(lines)
        else:
            parts.append({"tools": list(lines)})

    def words(text):
        if text:
            parts.append({"text": text})

    tools(first)
    for k, cut in enumerate(cuts):
        words(pieces[k])
        tools([by_call[str(blocks[cut]["id"])]])
    if last:
        # With the answer's own calls, the row the helper's call is in.
        rows = [p for p in parts if "tools" in p]
        if rows:
            rows[-1]["tools"].extend(last)
            last = []
    words(pieces[-1])
    tools(last)
    for part in parts:
        if "tools" in part:
            part["tools"] = [_line(row) for row in sorted(part["tools"], key=lambda r: r["id"])]
    return parts


def _steps(blocks, planned: list[tuple[int, str]], drawn: list[dict], lanes: dict) -> list[dict]:
    """An answer's lines of plan in order, each with the ids of the calls made under it, `[{"plan", "calls"}]`.
    Calls made before the first line are first, under `""`.

    A call that is a block of the answer is under the last line written before it. An answer kept as one text
    (Claude Code's) has no calls among its words: there each call's bar in the turn's timeline says which line it
    ran under (`plan_lines.step_of`). A call neither places, a helper's, goes with the call before it."""
    steps = [{"plan": "", "calls": []}] + [{"plan": line, "calls": []} for _at, line in planned]
    at_block = {str(b["id"]): i for i, b in enumerate(blocks if isinstance(blocks, list) else [])
                if isinstance(b, dict) and b.get("type") in _CALLS and b.get("id")}
    plans = [line for _at, line in planned]
    now = 0
    for line in sorted(drawn, key=lambda row: row["id"]):
        call = str(line["call_id"])
        if call in at_block:
            now = sum(1 for place, _line_ in planned if place < at_block[call])
        elif not at_block:
            said = (lanes.get("tool-" + call) or {}).get("plan") or ""
            now = plan_lines.step_of(said, plans, now - 1) + 1
        steps[now]["calls"].append(call)
    return steps if steps[0]["calls"] else steps[1:]


class ToolLines:
    """The lines among the words, kept and put back."""

    # --- the lines tool calls drew (fr_3f1814427840) --------------------------
    #
    # "I would like in chat when I see the tool usage to also be saved in chat
    # history. Currently after refresh we no longer see old tool usage." Petar,
    # 30 September 2026. The lines were never kept: they were drawn from the
    # messages a turn sends the page and from nothing else, so a chat read back
    # was its words alone. What those messages said is kept now, as they went
    # past (`runtime.Turn.emit`), and the page is handed each line in the place
    # it had among the words.

    def note_tool(self, session_id: str, message: dict) -> None:
        """Keep what one `tool_start`, `tool_update` or `tool_end` told the page.

        Only what the page draws the line from, and read as the page reads it
        (`onToolStart`, `onToolUpdate`, `onToolEnd` in app.js), so the line read
        back is the line that was on the screen. Never raises: a line that
        could not be kept must not end the turn it belongs to.
        """
        kind = message.get("type")
        call = str(message.get("id") or message.get("name") or "")
        if not session_id or not call:
            return
        try:
            with self._lock:
                if kind == "tool_start":
                    # Never on a notice kept in the chat (`add_notice`): it is
                    # nobody's answer, and a line drawn under it would be lost.
                    after = (TranscriptMessage.objects.filter(session_id=session_id, live=True,
                                                              notice=False)
                             .aggregate(last=Max("id"))["last"])
                    ToolLine.objects.create(
                        session_id=session_id, call_id=call, after_message_id=after,
                        ts=time.time(), name=str(message.get("name") or ""),
                        input=_input_text(message.get("input")))
                    return
                line = (ToolLine.objects.filter(session_id=session_id, call_id=call)
                        .order_by("-id").first())
                if line is None:
                    return
                if kind == "tool_update":
                    if message.get("input") is None:
                        return
                    line.input = _input_text(message.get("input"))
                    if message.get("name"):
                        line.name = str(message["name"])
                elif kind == "tool_end":
                    results = message.get("results")
                    line.done = True
                    line.ok = message.get("ok") is not False
                    line.summary = str(message.get("summary") or "")
                    line.results = results if isinstance(results, list) else []
                    output = message.get("output")
                    line.output = None if output is None else str(output)
                else:
                    return
                line.save()
        except Exception:
            log.warning("a tool line of %s could not be kept", session_id, exc_info=True)

    def _told(self, session_id: str, rows: list[dict], continues: int | None = None) -> list[dict]:
        """Rows as the page draws them, each answer with the tool lines it drew.

        A line goes in the answer whose row holds its call, among the words
        where the call was: an answer written either side of a search has the
        search between its two paragraphs. A line no row names - a helper's
        call, made inside one of Rouh's own - goes with the row that was the
        newest when it started, after that row's own calls. An answer that
        called tools and said nothing is drawn too, as its lines, which is
        what was on the screen. A chat from before the lines were kept has
        none, and reads back as it always did.
        """
        answers = {int(r["id"]): json.loads(r["content"]) for r in rows
                   if r["role"] == "assistant" and not r.get("note") and not r.get("notice")}
        calls = {cid: rid for rid, blocks in answers.items() for cid in _call_ids(blocks)}
        root_of = {int(r["id"]): r.get("root") for r in rows}
        lines: list[dict] = []
        if answers:
            with self._lock:
                # bounded: the lines of the rows handed in, a page of a chat
                lines = list(ToolLine.objects
                             .filter(Q(call_id__in=list(calls))
                                     | Q(after_message_id__gte=min(root_of),
                                         after_message_id__lte=max(answers)),
                                     session_id=session_id)
                             .order_by("id").values())
        by_call = {line["call_id"]: line for line in lines if line["call_id"] in calls}
        loose_first, loose_last = self._place_transcript_tool_lines(answers, calls, root_of, lines)
        rows, plans = self._without_plan_lines(rows, answers, loose_first, continues)
        out = self._draw_transcript_messages(rows, answers, lines, by_call, loose_first, loose_last, plans)
        self._add_recall_to_transcript(session_id, out)
        self._add_routes_to_transcript(session_id, out)
        self._add_runs_to_transcript(out)
        for said in out:
            rid = int(said["id"])
            if rid in plans:
                # Each line of plan with its own calls, for the answer's one closed line (`app/steps.js`).
                drawn = [by_call[c] for c in _call_ids(answers[rid]) if c in by_call]
                drawn += loose_first.get(rid, []) + loose_last.get(rid, [])
                trace = (said.get("route") or {}).get("trace") or {}
                said["steps"] = _steps(answers[rid], plans[rid], drawn,
                                       {lane.get("id"): lane for lane in trace.get("lanes") or []})
        return out

    @staticmethod
    def _without_plan_lines(rows: list[dict], answers: dict, loose_first: dict,
                            continues: int | None) -> tuple[list[dict], dict[int, list[tuple[int, str]]]]:
        """The rows without the lines written before each step of tools, and those lines by row, each with the
        place of its block (`rouh/plan_lines.py`). `answers` is changed with them. Words written later in the same exchange are
        what makes a line over; `continues` is an exchange whose later rows are on the page after this one."""
        roots_called = {r.get("root") for r in rows if _call_ids(answers.get(int(r["id"])))}
        followed = {continues} if continues is not None else set()
        out, plans = [], {}
        for r in reversed(rows):
            rid, root = int(r["id"]), r.get("root")
            blocks = answers.get(rid)
            if blocks is not None:
                unmarked = 0
                if r["ts"] < plan_lines.UNMARKED_UNTIL and root not in roots_called:
                    unmarked = sum(line["name"] not in ("Claude Code", "Chat Options")
                                   for line in loose_first.get(rid, []))
                rest, some = plan_lines.split_at(blocks, unmarked, ended=root not in followed)
                if _plain(blocks):
                    followed.add(root)
                if some:
                    plans[rid], answers[rid] = some, rest
                    r = dict(r, content=json.dumps(rest))
            out.append(r)
        return out[::-1], plans

    @staticmethod
    def _place_transcript_tool_lines(answers: dict, calls: dict, root_of: dict,
                                     lines: list[dict]) -> tuple[dict, dict]:
        """Place calls without a named block before or after their answer."""
        # The lines no block names, by the answer they are drawn in: the one
        # that was newest when they started, or, when that was not an answer,
        # the next answer of the same exchange. One whose turn wrote no answer
        # at all is drawn nowhere, rather than in the next exchange's.
        order = sorted(answers)
        # The rows that are the last of their exchange, with a later exchange
        # after them: a line started after one of those is the next one's.
        newest: dict = {}
        for rid in sorted(root_of):
            newest[root_of[rid]] = rid
        ended = {rid for rid in newest.values() if rid < max(root_of)}
        loose_first: dict[int, list] = {}
        loose_last: dict[int, list] = {}
        for line in lines:
            after = line["after_message_id"]
            if line["call_id"] in calls or after not in root_of:
                continue
            if after in answers and after in ended:
                # Newest when it started was the answer that ended its
                # exchange, so nothing of that answer's ran it: it is the next
                # question's, started before that question was written down,
                # which is how a search run ahead of any words was kept until
                # 30 September 2026 (fr_f8a1bebc7237). It goes at the top of
                # the next exchange's answer, under the question, as live.
                owner = next((rid for rid in order
                              if rid > after and root_of[rid] != root_of[after]), None)
                if owner is not None:
                    loose_first.setdefault(owner, []).append(line)
                continue
            if after in answers:
                loose_last.setdefault(after, []).append(line)
                continue
            owner = next((rid for rid in order
                          if rid > after and root_of[rid] == root_of[after]), None)
            if owner is not None:
                loose_first.setdefault(owner, []).append(line)
        return loose_first, loose_last

    def _draw_transcript_messages(self, rows: list[dict], answers: dict, lines: list[dict],
                                  by_call: dict, loose_first: dict, loose_last: dict,
                                  plans: dict[int, list[tuple[int, str]]] | None = None) -> list[dict]:
        """Draw visible messages with their tool parts and steering marks."""
        out = []
        # The exchanges whose question has gone past. A message of the person's
        # after it, in the same exchange, is one they sent while the answer was
        # being written and the model read part way through it
        # (`brain.Brain._take_steer`): drawn as theirs, where it was read, and
        # never offered to be asked again or edited as though it were the
        # question.
        asked: set = set()
        for r in rows:
            said = self._said(r)
            if r["role"] == "user":
                if (said is not None and r.get("root") in asked
                        and not said.get("stopped")):
                    said["steered"] = True
                asked.add(r.get("root"))
            blocks = answers.get(int(r["id"]))
            if said is None and (plans or {}).get(int(r["id"])):
                # Only what it said it was doing before a step: drawn as its answer's closed line (`_told`).
                said = {"id": r["id"], "ts": r["ts"], "role": r["role"], "text": "",
                        "root": int(r["root"]) if r.get("root") is not None else None}
            if blocks is not None and lines:
                parts = _parts(blocks, by_call, loose_first.get(int(r["id"]), []),
                               loose_last.get(int(r["id"]), []))
                if parts is not None:
                    if said is None:
                        said = {"id": r["id"], "ts": r["ts"], "role": r["role"], "text": "",
                                "root": int(r["root"]) if r.get("root") is not None else None}
                    said["parts"] = parts
            if said is not None:
                out.append(said)
        return out

    @staticmethod
    def _add_runs_to_transcript(out: list[dict]) -> None:
        """Each run named by these rows' lines with how it stands (`runs.records`), on the last line naming it:
        the page holds only the newest runs (`runs.LIMIT`), and an older chat's card had nothing to say."""
        named = {}
        for row in out:
            for part in row.get("parts") or ():
                for line in part.get("tools") or ():
                    if line["results"] and isinstance(line["results"][0], dict) and line["results"][0].get("run"):
                        named[str(line["results"][0]["run"])] = line
        if not named:
            return
        from . import runs

        for run, record in runs.records(named).items():
            line = named[run]
            line["results"] = [dict(line["results"][0], record=record), *line["results"][1:]]

    def _add_recall_to_transcript(self, session_id: str, out: list[dict]) -> None:
        """Attach the kept look-up timeline to each visible user message."""
        # Under each of the person's messages, what Master's look-ups did for it (`rouh/recalling.py`).
        mine = [int(row["id"]) for row in out if row.get("role") == "user"]
        if mine:
            with self._lock:
                # bounded: one row at most for each message handed in
                drawn = dict(RecallTimeline.objects.filter(session_id=session_id, message_id__in=mine)
                             .values_list("message_id", "data"))
            for row in out:
                if row.get("role") == "user" and int(row["id"]) in drawn:
                    row["recall"] = drawn[int(row["id"])]

    def _add_routes_to_transcript(self, session_id: str, out: list[dict]) -> None:
        """Attach each answer's model decision, including older decisions."""
        # Under each answer, how its model was decided (`rouh/modelrouter.py`, the "Model decision" line).
        theirs = {row.get("root") for row in out if row.get("role") == "assistant"} - {None}
        if theirs:
            routes: dict = {}
            # Each try of an exchange keeps its own decision, by `version` (a tier
            # pressed for a redo, 21 October 2026); one from before that, the newest.
            tries: dict = {}
            live: dict = {}
            try:
                with self._lock:
                    live = dict(TranscriptMessage.objects.filter(
                        session_id=session_id, id__in=[int(row["id"]) for row in out
                                                       if row.get("role") == "assistant"])
                        .values_list("id", "version"))
                    # bounded: the decisions of the exchanges handed in
                    kept = list(RouteTimeline.objects.filter(session_id=session_id, root__in=list(theirs))
                                .order_by("ts").values("call", "root", "data"))
                    # Each turn's timeline is its record's (`rouh/turnrecords.py`); a fork's copy of the
                    # line is named after the turn it copied (`call@chat`). Older lines carry their own.
                    traces = turnrecords.traces_of(r["call"] for r in kept)
                    for r in kept:
                        data = r["data"] if isinstance(r["data"], dict) else {}
                        trace = traces.get(str(r["call"]).split("@", 1)[0])
                        if trace and not data.get("trace"):
                            data = dict(data, trace=trace)
                        routes[int(r["root"])] = data
                        if data.get("version") is not None:
                            tries[(int(r["root"]), int(data["version"]))] = data
            except Exception:
                log.warning("how the models in %s were decided could not be read", session_id, exc_info=True)
            if theirs - set(routes):
                # Answers from before the line was kept (21 October 2026): what Auto wrote down.
                from . import modeloutcomes

                try:
                    for root, said in modeloutcomes.routes_of(session_id, theirs - set(routes)).items():
                        routes.setdefault(root, said)
                except Exception:
                    log.warning("what Auto decided in %s could not be read", session_id, exc_info=True)
            for row in out:
                if row.get("role") == "assistant" and row.get("root") in routes:
                    row["route"] = tries.get((row["root"], live.get(int(row["id"])) or 1),
                                             routes[row["root"]])

    def note_recall(self, message_id: int, session_id: str, data: dict) -> None:
        """Keep a message's recall timeline with it (`recalling.MessageMemory.publish`), the newest whole."""
        with self._lock:
            RecallTimeline.objects.update_or_create(
                message_id=int(message_id),
                defaults={"session_id": session_id, "ts": time.time(), "data": data})

    def note_route(self, call: str, session_id: str, data: dict, root: int | None = None) -> None:
        """Keep how a turn's model was decided with it (`modelrouter.timeline`), and its exchange once known."""
        with self._lock:
            defaults = {"session_id": session_id, "ts": time.time(), "data": data}
            if root is not None:
                defaults["root"] = int(root)
            RouteTimeline.objects.update_or_create(call=call, defaults=defaults)
