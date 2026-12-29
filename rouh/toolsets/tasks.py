"""The registry's tools for numbered work: a chat made a task, a task or a step moved or renamed, a pin, and the Active
list.

`TaskTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_task_tools` declares its tools
through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the handlers they run
follow it. Where a task goes is `filing`'s to find and `owning`'s to do; a change tells every open tab.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from .. import activelist, artifacts, conversations, filing, mail_turn, owning, step_move, task_rename, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")

#: Where a task goes, as the person named it (`filing.find`), for the two tools
#: that put one somewhere: `make_a_task` and `move_task`.
PROJECT_SCHEMA = {
    "type": "string",
    "description": "The project it belongs in, as the person named it: Acme, Garden, "
                   "Health, or a workspace path such as work/acme. Leave it out when "
                   "they named none.",
}

CATEGORY_SCHEMA = {
    "type": "string",
    "description": "The column the project is in, Work or Personal: when they said it and the "
                   "project's name alone could be two projects, when they named no project "
                   "but the column (\"a task in Work\"), and always with new_project.",
}

NEW_PROJECT_SCHEMA = {
    "type": "boolean",
    "description": "True to make the project they named, in the column category gives, when "
                   "there is none by that name: they asked for a new project, or said yes to one.",
}


class TaskTools:
    """Tools that make, move, rename and pin the person's numbered work."""

    def _task_tools(self) -> None:
        """A task made, moved, renamed; a step moved; a pin; the Active list."""
        from ..tools import FAMILY

        self._own(
            "make_a_task",
            "Make numbered work in the person's workspace out of this conversation, "
            "because they have just asked you to. Nothing here happens by itself, and "
            "that is the point of the tool: a chat stays a chat, and a card stays a "
            "card, until they say otherwise.\n\n"
            "With no card number: this thread becomes a task. It takes the next free "
            "number and a folder, keeps every message - it is the same conversation, "
            "nothing is copied - and everything it has drawn goes in with it as that "
            "task's numbered steps. Say the number back to them.\n"
            "With a card number: that one card is written into the task this thread "
            "already is, as its next numbered step. Use it for 'file that', 'put that "
            "on the record', 'save that as a step'.\n\n"
            "Where it goes: whenever they name a project in the same breath - 'a new "
            "task, Messaging, part of Acme', 'make this a task under Health' - "
            "give that project, and the task is made inside it from the start. Name it "
            "the way they said it: Acme, Garden, Health, or a path in the workspace "
            "such as work/acme. Work and Personal are the two columns the projects "
            "sit in, not projects; give one as category only when the project's name "
            "alone could be two, or when they named only the column. If the name fits no "
            "project, or more than one, nothing is made and you are told which projects "
            "there are: ask them which one, never pick one yourself. A new project they "
            "ask for is made with new_project. Having no projects yet is never a reason "
            "to refuse a task or to ask for a project's name first: call this, and a "
            "project is made for it where there is none. With no project it lands unfiled "
            "and is sorted into a project for them. If this thread is already a task, "
            "naming a project moves it there.\n\n"
            "Only ever on the person's own words - 'make a task out of this', 'this is "
            "work now', 'file that one'. Never because something looks like work, and "
            "never to tidy up after yourself.",
            {
                "type": "object",
                "properties": {
                    "card": {"type": "integer",
                             "description": "The card number to file as a step. Leave it "
                                            "out to make the whole thread a task."},
                    "title": {"type": "string",
                              "description": "What to call the task, if the person said. "
                                             "The thread's own name is used otherwise."},
                    "project": PROJECT_SCHEMA,
                    "category": CATEGORY_SCHEMA,
                    "new_project": NEW_PROJECT_SCHEMA,
                },
            },
            self._make_a_task,
            brief="Make numbered work in the workspace from this chat, when asked",
        )
        self._own(
            "move_task",
            "Move a numbered task into another project, because the person has just "
            "asked: 'put this in Acme', 'move 58 under Health', 'that belongs in "
            "Garden'. Its folder moves with everything in it - its conversation, its "
            "steps, its files - and it is under that project in the task browser at "
            "once. Use it for a task that landed unfiled or in the wrong project.\n\n"
            "Name the project the way they said it, as for make_a_task. If the name "
            "fits no project, or more than one, nothing moves and you are told which "
            "projects there are: ask them which one. A new project they ask for is made "
            "with new_project. A task with a job still working "
            "in it is not moved, and you are told so: say it can be moved when the job "
            "is done.\n\n"
            "Only on the person's own words. Say where it is now, in a few words.",
            {
                "type": "object",
                "properties": {
                    "project": PROJECT_SCHEMA,
                    "category": CATEGORY_SCHEMA,
                    "new_project": NEW_PROJECT_SCHEMA,
                    "task": {"type": "integer",
                             "description": "The number of the task to move. Leave it "
                                            "out for the task this thread is."},
                },
                "required": ["project"],
            },
            self._move_task,
            brief=FAMILY["task_moves"],
        )
        # Rename a task (night 24, `rouh/task_rename.py`): a task or a step renamed in words.
        self._own(task_rename.TOOL_NAME, task_rename.DESCRIPTION, task_rename.SCHEMA,
                  self._rename_task,
                  brief=FAMILY["task_moves"])
        # Move a step (night 25, `rouh/step_move.py`): a step into another task, or out, in words.
        self._own(step_move.TOOL_NAME, step_move.DESCRIPTION, step_move.SCHEMA, self._move_step,
                  brief=FAMILY["task_moves"])
        self._own(
            "pin",
            "Pin a task or a step, unpin one, or say what is pinned, because they have "
            "just asked: 'pin 58', 'prioritise 62 dash 18', 'unpin 19', 'pin this', "
            "'what have I pinned'. A pin marks the task in the rail's Pinned section and "
            "keeps it whole in the offline copy.\n\n"
            "A pin is on exactly the one thing named, at any depth: a task (58), a step "
            "(62-18), or a step inside a step (19-4-1). Pinning a step never needs its "
            "task pinned, and unpinning a task never unpins a step pinned inside it, so "
            "say only what changed. There is no limit on pins.\n\n"
            "Give `what` the way they said it: a number such as 58, 62-18 or '62 dash 18', "
            "or the words of a name, or leave it out for the task this chat is in. If a "
            "name fits several, nothing changes and you are told which: ask them which "
            "one. Only on the person's own words. Say what is pinned now, in a few words.",
            {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["pin", "unpin", "list"],
                               "description": "pin, unpin, or list what is pinned."},
                    "what": {"type": "string",
                             "description": "The task or step: 58, 62-18, '62 dash 18', "
                                            "19-4-1, or its name. Leave it out for the task "
                                            "this chat is in, and for list."},
                },
                "required": ["action"],
            },
            self._pin,
            brief=FAMILY["task_moves"],
        )
        # The Active list, read and changed from any chat (`rouh/activelist.py`).
        self._own(activelist.TOOL, activelist.DESCRIPTION, activelist.SCHEMA, self._active_list,
                  area="tasks", brief="The Active list: what is on it and what each is doing; add, edit, move, done, undo")

    async def _make_a_task(self, args, emit):
        """Numbered work out of this conversation, because the person asked for it.

        The two shapes of the one asking. Without a card the thread itself
        becomes a task, which is `conversations.promote` and the same call the
        item in the chat menu makes. With a card, that card is written into the
        task this thread already is as its next numbered step, which is
        `artifacts.file_as_step` and the same call the button on the card
        makes. Neither of them happens anywhere else: this is the tool that
        exists because nothing does either by itself any more.

        The turn's thread and not the thread on screen, like everything else a
        turn does: a turn goes on after the person has walked away from it
        (`memory.ANSWERING`).
        """
        from ..tools import _said

        chat_id = self.memory.answering_chat()
        turn = mail_turn.now()
        if turn is not None and turn.mode and args.get("card") in (None, ""):
            # A redone email's case reuses the task an earlier attempt made
            # (card 1307): never a second one.
            from .. import mail_cases

            refused = await asyncio.to_thread(mail_cases.redo_task_refusal, turn)
            if refused:
                return untrusted.ours(refused)
        if args.get("card") not in (None, ""):
            return await self._file_a_card(chat_id, args.get("card"), emit)
        if chat_id == conversations.GENERAL:
            return ("General is the thread that is always there and is never "
                    "numbered. Tell them to start a chat for this and make that one "
                    "a task.")
        # Where it goes is found before anything is made, so a name that fits
        # no project, or two, makes nothing at all rather than a task in
        # `unfiled/` the person then has to go and find.
        # With no project anywhere, one is made for it (`filing.home`): a new
        # person's first task is never refused for want of a project.
        named = bool(_said(args.get("project")) or _said(args.get("category")))
        home = await asyncio.to_thread(self._project_named, args)
        if home.choice is None:
            if named:
                return f"{home.why} Nothing was made."
            home = None
        # Asked before, because promotion hands back the task a chat already
        # has rather than making a second one, and "it is now task 19" about a
        # thread that has been task 19 all week is a lie the person would
        # act on.
        task = await asyncio.to_thread(conversations.task_of, chat_id)
        if task is not None and home is not None:
            # "Make this a task in Acme" about a thread that already is one:
            # what is new in that is where it goes, so that is what is done.
            return await self._put_task(task, home.choice, already=True) + self._project_made(home)
        made = await asyncio.to_thread(
            self.memory.promote_chat, chat_id, title=str(args.get("title") or ""),
            project=home.choice.id if home else "")
        if made is None:
            return ("No task could be made: the workspace refused it, and the log "
                    "says why. Tell them it did not work.")
        where = made.get("rel") or "no folder on this machine"
        if task is not None:
            return (f"This thread is already task {made['number']}, {made['name']}, "
                    f"at {where}. Nothing was made; say which one it is.")
        if turn is not None and getattr(turn, "case_id", 0):
            # Made in a mail or Telegram case's own chat, so for whoever wrote: kept on its
            # row now, which keeps it out of the owner's own views (`rouh/task_origin.py`).
            from .. import task_origin

            await asyncio.to_thread(task_origin.sweep_quietly)
        if home is not None:
            return (f"This thread is now task {made['number']}, {made['name']}, in "
                    f"{home.choice.name} at {where}. Everything it has drawn went in "
                    f"with it as its numbered steps.{self._project_made(home)} Say the "
                    "number and the project.")
        return (f"This thread is now task {made['number']}, {made['name']}, at "
                f"{where}. Everything it has drawn went in with it as its numbered "
                "steps. Say the number.")

    def _project_named(self, args) -> "filing.Named":
        """The project `project` and `category` name, one made where there was none, or why not."""
        return filing.home(conversations.store(), str(args.get("project") or ""),
                           str(args.get("category") or ""), new=args.get("new_project") is True)

    @staticmethod
    def _project_made(home: "filing.Named") -> str:
        """What to say when the project was made for this task. "" when it was there already."""
        if not home.made:
            return ""
        return (f" There was no such project yet, so {home.choice.name} was made in "
                f"{home.choice.column} for it: say so in a few words, and that it can be moved or "
                "renamed.")

    async def _pin(self, args, emit):
        """Pin, unpin, or list the pins (`rouh/pinning.py`). Every tab is told at once, so the rail's
        Pinned section and the task browser all draw the pin as it now is."""
        from .. import pinning
        from ..runtime import Hub, _announce_workspace, announce_objects, task_list

        action = str(args.get("action") or "pin").strip().lower()

        def pins_now() -> str:
            got = pinning.listing()
            if not got:
                return "Nothing is pinned now."
            lines = [f"- {p['number']} {p['title']}".replace("-  ", "- ")
                     + (f" (a step of {p['in']})" if p.get("in") else "")
                     + (" - done" if p["state"] == "done" else "")
                     for p in got]
            return f"Pinned now, {len(got)}:\n" + "\n".join(lines)

        if action == "list":
            return await asyncio.to_thread(pins_now)
        if action not in ("pin", "unpin"):
            return "That is not something the pin tool does: pin, unpin or list."
        what = str(args.get("what") or "").strip()
        if what:
            found = await asyncio.to_thread(pinning.find, what)
            if not found.get("ok"):
                more = found.get("choices") or []
                return (found.get("why") or "That could not be found.") + (
                    " It could be: " + "; ".join(more) + "." if more else "") + " Nothing changed."
            ident = found["id"]
        else:
            task = await asyncio.to_thread(conversations.task_of, self.memory.answering_chat())
            if task is None:
                return ("This chat is not a task, so say which task or step to "
                        f"{action}, by number. Nothing changed.")
            ident = task.id
        done = await asyncio.to_thread(pinning.pin, ident, action == "pin")
        if not done.get("ok"):
            return (done.get("why") or "The pin could not be written down.") + " Nothing changed."
        for tell in (announce_objects, _announce_workspace):
            with contextlib.suppress(Exception):
                await tell()
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
        return f"{done['did']}.\n" + await asyncio.to_thread(pins_now)

    async def _active_list(self, args, emit):
        """The person's Active list read or changed, every open tab told (`rouh/activelist.py`)."""
        who = await self._thought_who()
        if who is None:
            return "Nobody is signed in, so there is no Active list."
        chat = (self.memory.answering_chat() or "") if self.memory is not None else ""
        return await activelist.run(who, args or {}, chat=chat)

    async def _rename_task(self, args, emit):
        """A task or a step given the name the person said (`rouh/task_rename.py`), and every
        tab told, as Rename in its three dots tells them."""
        from .. import pinning
        from ..runtime import Hub, _announce_workspace, announce_chats, announce_objects, task_list
        from ..tenancy import speaker

        who = speaker()
        if who is None or not await asyncio.to_thread(task_rename.on, who):
            return "Renaming a task is switched off (Rename a task, in Evolution, Mutations)."
        what = str(args.get("what") or "").strip()
        if what:
            found = await asyncio.to_thread(pinning.find, what)
            if not found.get("ok"):
                more = found.get("choices") or []
                return (found.get("why") or "That could not be found.") + (
                    " It could be: " + "; ".join(more) + "." if more else "") + " Nothing was renamed."
            ident = found["id"]
        else:
            task = await asyncio.to_thread(conversations.task_of, self.memory.answering_chat())
            if task is None:
                return ("This chat is not a task, so say which task or step to rename, by its "
                        "number. Nothing was renamed.")
            ident = task.id
        done = await asyncio.to_thread(task_rename.rename, who, ident, str(args.get("name") or ""))
        if not done.get("ok"):
            return done.get("why") or "It could not be renamed."
        for tell in (announce_objects, _announce_workspace, announce_chats):
            with contextlib.suppress(Exception):
                await tell()
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
        kind = "Step" if done["step"] else "Task"
        return (f"{kind} {done['number']} is now called {done['now']} (it was {done['was']}). "
                "Its folder and every link to it stay as they were. Say the new name.")

    async def _move_step(self, args, emit):
        """A step moved where the person said (`rouh/step_move.py`), and every tab told, as Move
        in its three dots tells them."""
        from .. import pinning
        from ..runtime import Hub, _announce_workspace, announce_chats, announce_objects, task_list
        from ..tenancy import speaker

        who = speaker()
        if who is None or not await asyncio.to_thread(step_move.on, who):
            return "Moving a step is switched off (Move a step, in Evolution, Mutations)."
        what = str(args.get("what") or "").strip()
        if what:
            found = await asyncio.to_thread(pinning.find, what)
            if not found.get("ok"):
                more = found.get("choices") or []
                return (found.get("why") or "That could not be found.") + (
                    " It could be: " + "; ".join(more) + "." if more else "") + " Nothing was moved."
            ident = found["id"]
        else:
            task = await asyncio.to_thread(conversations.task_of, self.memory.answering_chat())
            if task is None:
                return ("This chat is not a step, so say which step to move, by its number. "
                        "Nothing was moved.")
            ident = task.id
        done = await asyncio.to_thread(step_move.move, who, ident, str(args.get("to") or ""),
                                       str(args.get("name") or ""))
        if not done.get("ok"):
            return done.get("why") or "It could not be moved."
        for tell in (announce_objects, _announce_workspace, announce_chats):
            with contextlib.suppress(Exception):
                await tell()
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
        return (f"Step {done['was']}, {done['title']}, is now {done['now']}, in {done['into']}. "
                f"Searching {done['was']} still finds it. Say where it is now.")

    async def _move_task(self, args, emit):
        """A numbered task into the project the person named, at once.

        For the task that landed where nobody wanted it - `unfiled/`, or the
        project the filing model picked - and for "that belongs in Garden" about
        any task by its number. Through `owning.move`, which is the one move
        path the drag in the task browser takes too: the owner link, then the
        folder with `git mv`, then every row and artifact under it.
        """
        from ..tools import _said

        if not (_said(args.get("project")) or _said(args.get("category"))):
            return "Nothing was moved: no project was named."
        chat_id = self.memory.answering_chat()
        number = args.get("task")
        if number not in (None, ""):
            try:
                number = int(number)
            except (TypeError, ValueError):
                return "That is not a task number. Nothing was moved."
            task = await asyncio.to_thread(
                lambda: conversations.store().numbered_task(number))
            if task is None:
                return f"There is no task {number}. Nothing was moved."
        else:
            task = await asyncio.to_thread(conversations.task_of, chat_id)
            if task is None:
                return ("This thread is not a task, so there is nothing to move. If "
                        "they want it to be one, call make_a_task with the project.")
        home = await asyncio.to_thread(self._project_named, args)
        if home.choice is None:
            return f"{home.why} Nothing was moved."
        return await self._put_task(task, home.choice) + self._project_made(home)

    async def _put_task(self, task, choice, *, already: bool = False) -> str:
        """Put one task under one project, and tell every tab. What to say.

        Refused while a job is still running in the task: it is working in a
        checkout that says the folder is where it was, and a move under it
        makes its work land in the old place or collide on the way in. The
        person is told and can ask again when it is done.
        """
        # Imported here, not at the top: runtime.py imports this module.
        from ..runtime import _announce_workspace, announce_chats, announce_objects

        said = (f"This thread was already task {task.number}, {task.title}, so "
                "nothing new was made. " if already else "")
        store = conversations.store()
        owner = await asyncio.to_thread(store.owner_of, "task", task.id)
        if (owner or ("", ""))[1] == choice.id and (task.folder or "").startswith(
                f"{choice.folder}/"):
            return (f"{said}Task {task.number}, {task.title}, is already in "
                    f"{choice.name}, at {task.folder}. Nothing was moved.")
        going = await asyncio.to_thread(owning.running_in, task.id)
        if going:
            jobs = ", ".join(f"“{run['title']}”" for run in going)
            return (f"{said}Task {task.number} was not moved: "
                    f"{'a job is' if len(going) == 1 else f'{len(going)} jobs are'} "
                    f"still working in it ({jobs}), and moving its folder now would "
                    "move it out from under that work. It stays at "
                    f"{task.folder}. Say so, and that it can go into {choice.name} "
                    "once the work is done.")
        done = await asyncio.to_thread(owning.move, task.id, choice.id)
        if not done.get("ok"):
            return (f"{said}Task {task.number} could not be moved into {choice.name}: "
                    f"{done.get('why') or 'the workspace refused it'}.")
        filing.placed_by_person(task.id)
        log.info("task %s moved into %s, because the person asked", task.number,
                 choice.folder)
        for tell in (_announce_workspace, announce_objects, announce_chats):
            with contextlib.suppress(Exception):
                await tell()
        now = await asyncio.to_thread(store.get_task, task.id)
        where = (now.folder if now is not None else "") or choice.folder
        return (f"{said}Task {task.number}, {task.title}, is now in {choice.name}, "
                f"at {where}. Its conversation, its steps and its files went with it. "
                "Say where it is now.")

    async def _file_a_card(self, chat_id: str, card, emit) -> str:
        """One card, written into the task this thread is, as its next step."""
        if not artifacts.enabled():
            return ("Cards cannot be filed on this machine yet. There is nothing to "
                    "say but that.")
        try:
            number = int(card)
        except (TypeError, ValueError):
            return "That is not a card number. Call what_was_on_screen to get one."
        if not self.memory.task_of(chat_id):
            return ("This thread is not a task, so there is nowhere to file it. Ask "
                    "them whether to make the thread itself a task - call this again "
                    "with no card - and everything it has drawn goes in with it.")
        got = await asyncio.to_thread(
            artifacts.file_as_step, number, root=self._workspace())
        if got is None:
            return (f"There is no card {number}. Call what_was_on_screen to see what "
                    "there is.")
        filed = got.pop("filed_into", None)
        # `card_filed` rather than `ui`: the card is already on the screen and
        # says what it always said, so it keeps its place in the conversation
        # and only the chip on it changes (`cardFiled` in app.js).
        await emit({"type": "card_filed", "spec": got})
        if filed:
            return (f"Card {number} is filed into {filed['task']} as step "
                    f"{filed['number']}. Say the step number.")
        if got.get("filed"):
            return (f"Card {number} was already filed, as step {got['filed']}. "
                    "Nothing was written twice.")
        return (f"Card {number} could not be filed: the workspace is not on this "
                "machine, or that card belongs to no task.")
