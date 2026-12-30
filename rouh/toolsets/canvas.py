"""The registry's tools for the person's workspace and the canvas: a file read, a page shown, the page open beside the
chat changed, and the canvas pointed at a task or a step.

`CanvasTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_workspace_tools` declares its tools
through the registry's `_own`, only where this machine has the workspace, called in the registry's own order
(`ToolRegistry._build`), and the handlers they run follow it. `_task_and_step`, which turns "56" or "30-06" into a
place, is used by other parts too.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import contextlib
import os

from .. import untrusted


class CanvasTools:
    """Tools that read the workspace, show its pages and point the canvas."""

    def _workspace_tools(self) -> None:
        """The workspace read, a page shown, the open page changed, and the canvas."""
        self._own(
            "read_workspace",
            "Search or read the person's assistant workspace, where their "
            "company, people, tasks and decisions are written down: this "
            "server's own copy, which moves onto every job's work as it lands. "
            "Read-only and instant. Give search to "
            "find a name or word: it looks through the company background "
            "(_context/), the task list (_tasks.md) and every task's own record "
            "(its AGENTS.md), and returns "
            "the lines holding every word you give, case-insensitive, each with "
            "its file and line number. Give path to read one file, for example "
            "work/acme/35.founders-final-interview/AGENTS.md, and start_line "
            "to read on where a long file was cut off. Use it before answering any "
            "question about the person's company, people, tasks or decisions.",
            {
                "type": "object",
                "properties": {
                    "search": {
                        "type": "string",
                        "description": "A name or a few words to find.",
                    },
                    "path": {
                        "type": "string",
                        "description": "One file, relative to the workspace.",
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "Where to start reading. Default 1.",
                    },
                },
            },
            self._read_workspace,
            brief="Search or read the person's workspace: tasks, people, notes",
        )
        # A page from the workspace, whole and working, on the canvas. The
        # rules for what may be shown are pages.py's, the same the route
        # that serves it follows.
        self._own(
            "show_workspace_page",
            "Put a whole page from the person's assistant workspace on the screen, "
            "working, in a frame they can scroll and click through: the research, "
            "explainers and plans their assistant makes, one index.html per step. "
            "Give path, relative to the workspace and ending in .html, for example "
            "private/personal/38.home-garden/38-01.soil-and-planting/index.html. "
            "When you "
            "do not know it, find it with read_workspace: each task's AGENTS.md names "
            "its steps. Use this whenever the person asks to see a page, a visual or "
            "an explainer, rather than describing it or offering to publish it.",
            {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "The page, relative to the workspace, ending in .html.",
                    },
                    "title": {
                        "type": "string",
                        "description": "Heading for the card. Default: the page's own title.",
                    },
                },
                "required": ["path"],
            },
            self._show_workspace_page,
            brief="Show a workspace page on the screen, working",
        )
        # The page open on the canvas beside the chat, changed from the one box: Ask AI's own edit,
        # for the owner, in the one conversation (`rouh/page_in_chat.py`, Petar, 15 November 2026).
        from .. import page_in_chat

        _edit = page_in_chat.tool_definition()
        self._own(_edit["name"], _edit["description"], _edit["input_schema"], self._edit_page,
                  area="tasks", brief="Change the page open on the canvas beside this chat")
        # And the exact pieces of a long page's source, which is not sent whole (`page_in_chat.read_piece`).
        _piece = page_in_chat.PIECE_TOOL
        self._own(_piece["name"], _piece["description"], _piece["input_schema"], self._read_page_source,
                  area="tasks", brief="Read exact pieces of the open page's HTML source")
        # A fact told beside a page of a task, kept in the task's notes (`rouh/page_facts.py`).
        from .. import page_facts

        _fact = page_facts.TOOL
        self._own(_fact["name"], _fact["description"], _fact["input_schema"], self._keep_fact,
                  area="tasks", brief="Keep a fact told beside a task's page in the task's notes")
        # What the canvas can be pointed at. Two modes and no more: the
        # tasks, and now. Opening one task or one step is not a third mode
        # - it is what to load, and it is loaded exactly as a click on it
        # loads it. This is how the numbers the person already says out
        # loud become the address of everything: "show me thirty dash six"
        # loads that step, "show me thirty" loads the task, and "what have
        # I got on" opens the browser.
        self._own(
            "show_canvas",
            "Point the canvas at what the person is asking for.\n"
            "- Give task to load one task. The number on its own is enough: \"30\". "
            "Use it when they name a task number.\n"
            "- Give step to load one step. The number on its own is enough: "
            "\"30-06\". Use it when they name a step number, which they say as "
            "\"thirty dash six\".\n"
            "- Give mode tasks for the task browser: every task in the workspace, by "
            "category. Use it when they do not know the number, or ask what they "
            "have on.\n"
            "- Give mode now for live work, the orb large, anything waiting on them.\n"
            "Give exactly one of step, task or mode. Loading a task or a step also "
            "makes that task's thread the one they are talking in. Say one short "
            "sentence about what is now on screen; do not read it out.",
            {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": ["tasks", "now"],
                        "description": ("The task browser, or the live work. Leave it "
                                        "out when naming a task or a step."),
                    },
                    "task": {
                        "type": "string",
                        "description": ("One task to load, by its number: \"30\". "
                                        "Its folder works too."),
                    },
                    "step": {
                        "type": "string",
                        "description": ("One step to load, by its number: "
                                        "\"30-06\". Its folder works too."),
                    },
                },
            },
            self._show_canvas,
            brief="Point the canvas at a task, a step, the task list or now",
        )

    def _workspace(self) -> str:
        """The person's workspace, if it is on this machine."""
        root = getattr(self.cfg, "assistant_repo", "") or ""
        return root if root and os.path.isdir(root) else ""

    def _read_workspace(self, args, emit):
        """Search or read the person's assistant workspace. Read-only, instant."""
        from .. import workspace

        # Rouh's own voice, not the workspace's, so it is not boxed as a
        # quoted file on the way out (rouh/untrusted.py).
        root = getattr(self.cfg, "assistant_repo", "") or ""
        if not root or not os.path.isdir(root):
            return untrusted.ours(
                "The person's assistant workspace is not on this machine "
                f"(looked for {root or 'nothing, none is configured'}).")
        path = str(args.get("path") or "").strip()
        query = str(args.get("search") or "").strip()
        try:
            if path:
                return workspace.read(root, path, args.get("start_line") or 1)
            if query:
                return workspace.search(root, query)
        except workspace.Refused as exc:
            return untrusted.ours(f"Refused. {exc}")
        return untrusted.ours(
            "Give search to find a word or name, or path to read one file.")

    async def _task_and_step(self, root: str, task, step,
                             lost: str = "") -> tuple[str, str, str]:
        """The task and the step these words name, as workspace paths.

        Returns ``(task, step, missing)``: ``missing`` is the sentence to say
        when a number names nothing, with ``lost`` after it saying where to
        look, and the two paths are empty then. A path given as a path is
        handed back as it was, checked by whatever reads it next. This is how
        every tool that takes "56" or "30-06" turns it into a place, so the
        numbers the person says mean the same thing to all of them.
        """
        from .. import steps
        from ..tools import _STEP_NUMBER, _TASK_NUMBER

        prefix = root.rstrip("/") + "/"
        task = str(task or "").strip()
        step = str(step or "").strip()
        if task.startswith(prefix):
            task = task[len(prefix):]
        if step.startswith(prefix):
            step = step[len(prefix):]
        task, step = task.strip("/"), step.strip("/")
        # A step named where a task belongs, and the other way round, is the
        # commonest thing to get wrong about addresses that are all numbers.
        # Both are taken rather than refused.
        if _STEP_NUMBER.fullmatch(task) and not step:
            step, task = task, ""
        if _TASK_NUMBER.fullmatch(step) and not task:
            task, step = step, ""
        # The number is the address. "30" and "30-06" are what the person says
        # out loud, and what turns one into a folder is the object row, not a
        # scan of folder names: a task is under whatever projects own it now,
        # so there is nowhere to scan without walking the whole tree, and the
        # row is what everything else in Rouh joins on anyway.
        if task and _TASK_NUMBER.fullmatch(task):
            found = await asyncio.to_thread(steps.folder_of, root, int(task))
            if not found:
                return "", "", f"There is no task {task} in the person's workspace.{lost}"
            task = found
        if step and _STEP_NUMBER.fullmatch(step):
            number = step.split("-")[0]
            found = await asyncio.to_thread(steps.folder_of, root, int(number))
            if not found:
                return "", "", (f"There is no task {number} in the person's workspace, "
                                f"so no step {step}.{lost}")
            named = await asyncio.to_thread(steps.step_named, root, found, step)
            if not named:
                return "", "", (f"Task {number} has no step {step}. Give task {number} "
                                "on its own to see the steps it does have.")
            task, step = found, named
        elif step and not task:
            task = steps.task_part(step)
        return task, step, ""

    async def _show_canvas(self, args, emit):
        """Point the canvas at the tasks, at one of them, or back at now.

        Two modes, ``tasks`` and ``now``, and neither of them is how a task or
        a step is opened: naming one is what loads it, exactly as clicking it
        does. The four modes that used to be here - index, task, page and
        source - went on 21 September 2026 along with the dial that pressed
        them, and nothing anywhere may ask for them again.
        """
        from .. import steps

        root = getattr(self.cfg, "assistant_repo", "") or ""
        if not root or not os.path.isdir(root):
            return ("The person's assistant workspace is not on this machine "
                    f"(looked for {root or 'nothing, none is configured'}).")
        mode = str(args.get("mode") or "").strip().lower()
        if mode and mode not in ("tasks", "now"):
            return ("Refused. The canvas has two modes, tasks and now. To open one "
                    "task or one step, give task or step instead.")
        task, step, missing = await self._task_and_step(
            root, args.get("task"), args.get("step"),
            " Call show_canvas with mode tasks to see what there is.")
        if missing:
            return missing

        if mode == "now":
            await emit({"type": "canvas", "mode": "now", "task": "", "step": ""})
            return "The canvas is back on now: live work and anything waiting on them."
        try:
            if step:
                read = await asyncio.to_thread(steps.read_step, root, step)
            elif task:
                read = await asyncio.to_thread(steps.task_detail, root, task)
            else:
                read = {}
        except steps.Refused as exc:
            return f"Refused. {exc}"
        await emit({"type": "canvas", "mode": "tasks", "task": task, "step": step})
        if step:
            return (f"The canvas is showing step {read.get('folder') or step}, "
                    f"{read.get('title') or 'untitled'}, and that task's thread is now "
                    "the one they are talking in. Say one short sentence about it; do "
                    "not read it out.")
        if task:
            return (f"The canvas is showing task {read.get('name') or task} and its "
                    f"{read.get('step_count', 0)} steps, and that task's thread is now "
                    "the one they are talking in.")
        return ("The canvas is showing the task browser: every task in the workspace, "
                "by category. Say one short sentence; do not read the list out.")

    async def _edit_page(self, args, emit):
        """Change the page open beside this chat (`rouh/page_in_chat.py`), and tell the tab to draw it again."""
        from .. import page_in_chat

        said, changed = await asyncio.to_thread(page_in_chat.edit, args if isinstance(args, dict) else {})
        if changed:
            with contextlib.suppress(Exception):
                await emit({"type": "page_changed", **changed})
        return said

    async def _read_page_source(self, args, emit):
        """Exact pieces of the open page's source (`rouh/page_in_chat.py`)."""
        from .. import page_in_chat

        return await asyncio.to_thread(page_in_chat.read_piece, args if isinstance(args, dict) else {})

    async def _keep_fact(self, args, emit):
        """A fact the owner told beside the open page, kept in its task's notes (`rouh/page_facts.py`)."""
        from .. import page_in_chat

        return await asyncio.to_thread(page_in_chat.keep_fact, args if isinstance(args, dict) else {})

    async def _show_workspace_page(self, args, emit):
        """A page from the person's workspace, whole, in a sandboxed frame on a card."""
        from .. import pages

        root = getattr(self.cfg, "assistant_repo", "") or ""
        if not root or not os.path.isdir(root):
            return ("The person's assistant workspace is not on this machine "
                    f"(looked for {root or 'nothing, none is configured'}).")
        path = str(args.get("path") or "").strip()
        # The prompt names the workspace's folder on this machine, so a path
        # may come back starting with it. Anything else absolute is refused.
        prefix = root.rstrip("/") + "/"
        if path.startswith(prefix):
            path = path[len(prefix):]
        if not path.lower().endswith(".html"):
            return (f"Refused. {path or 'Nothing'} is not a page: only a file ending in "
                    ".html can be shown this way.")
        try:
            target = pages.check(root, path)
        except pages.Missing:
            near = pages.pages_near(root, path)
            hint = (f" Pages in that task: {', '.join(near)}." if near
                    else " Find its path with read_workspace first.")
            return f"There is no page at {path} in the workspace.{hint}"
        except pages.Refused as exc:
            return f"Refused. {exc}"
        page_title = pages.title_of(target)
        title = str(args.get("title") or "").strip() or page_title or path
        # The title already carries the page's own name; this says where it is.
        description = f"a page from the workspace, at {path}"
        spec = {"title": title, "description": description,
                "blocks": pages.blocks_for(path, title,
                                           getattr(self.cfg, "assistant_review_url", ""))}
        card_id, spec = await asyncio.to_thread(self._keep, spec)
        await emit({"type": "ui", "spec": spec})
        # And the page itself is opened on the canvas, which is where a page is
        # read, at full width. The card is the record of what was shown and the
        # way back to it later: a tile that opens the page, never the page
        # squeezed inside it (`frame` in app.js). This opened the canvas only
        # for `tasks/NN/step/index.html`, four parts, and every page since the
        # workspace was reshaped into projects has five or more, so the card
        # was the only place the page was seen at all.
        await emit({"type": "canvas", "mode": "tasks", "page": path})
        return (f"Shown on screen: the page {path} is open on the canvas, whole and "
                f"working, and card {card_id} in the conversation opens it again. Say "
                "in one short sentence what it is; do not read the page out.")
