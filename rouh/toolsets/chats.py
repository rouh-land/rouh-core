"""The registry's tools for the conversation and the page it is on: its name, the person's location asked for on a
card, and the columns and the orb.

`ChatTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_chat_name_tool` and `_screen_tools`
declare its tools through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the
handlers they run follow. The registry holds which chats' browsers refused a location (`_location_refused`).
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from .. import artifacts, asking, clock, conversations, location, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class ChatTools:
    """Tools that name this chat, ask its browser for the location and open or close its columns."""

    def _chat_name_tool(self) -> None:
        """This chat's name."""
        self._own(
            "rename_this_chat",
            "Give the conversation you are in a new name, because the person has just "
            "asked you to: 'call this chat Budget 2025', 'rename this to something about "
            "the trip'. The new name is on their screen at once, wherever the chat is "
            "listed, and it is kept: nothing names this chat by itself after it.\n\n"
            "Every chat's name starts with one emoji and then a few words, because the "
            "list is read by its pictures. When they said the name itself, give their "
            "words exactly as they said them, with one emoji that fits in front unless "
            "they chose one. When they described it, write it yourself in the same "
            "shape: one fitting emoji, then two to five words, no full stop. At most 60 "
            "characters.\n\n"
            "Only on the person's own words. Confirm it in a few words, with the name.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string",
                             "description": "The whole new name, starting with its emoji."},
                },
                "required": ["name"],
            },
            self._rename_this_chat,
            brief="Rename this chat, when asked",
        )

    def _screen_tools(self) -> None:
        """The location, asked for on a card and answered by the browser, and the page's columns."""
        # Share my location, pressed on the card the tool below draws: the
        # browser's own question, then the point it gave (`rouh/location.py`).
        asking.register("share_location", self._location_pressed, no=location.declined,
                        what="asked the browser for the location",
                        no_note=("nothing was shared. Carry on without their location: if "
                                 "the answer needs a place, ask them to name it. Do not ask "
                                 "for the location again unless they ask you to."))
        self._own(
            "ask_for_location",
            "Ask the person's browser where they are, when where they are right now "
            "matters to what they asked - the weather here, what is nearby, how far "
            "something is, directions, the local time - and the clock line does not "
            "already give a location reported in the last few minutes. Never guess "
            "where they are, and do not make them type it when the browser can say.\n\n"
            "It draws a card in the chat with a Share my location button. Pressing it "
            "is what makes the browser ask its own permission; nothing is asked until "
            "then. Say in one short sentence that you have asked and wait: you are told "
            "in a note what came back, a place and coordinates or why the browser would "
            "not say. If a location was reported in the last few minutes it answers with "
            "that at once and draws nothing. If the browser refused earlier in this "
            "chat it draws nothing and says so; ask them to name the place instead.",
            {
                "type": "object",
                "properties": {
                    "why": {"type": "string",
                            "description": ("What it is for, a few words shown on the card "
                                            "after 'Rouh would like to know where you are': "
                                            "'to find a pharmacy open near you'.")},
                    "asked_again": {"type": "boolean",
                                    "description": ("True only when the person has just "
                                                    "asked you to try again after the "
                                                    "browser refused in this chat.")},
                },
            },
            self._ask_for_location,
            brief="Ask the browser where the person is, when it matters",
        )
        self._own(
            "set_panels",
            "Open or close the panels: the task list on the left, the transcript (the chat) "
            "and the canvas. Each hides itself from its own head and leaves a rail at its side "
            "that brings it back, and one of the two always stays open: closing the transcript gives the canvas the whole "
            "screen, closing the canvas gives it to the chat. Use it when asked to hide, show, "
            "open or close any of them, or to make the canvas or the chat bigger. It also moves the orb, which lives as a small bubble in "
            "the bottom-left corner of the screen and is never drawn on the canvas "
            "itself. orb open opens it over the whole screen, orb closed "
            "puts it back in its corner - for \"show me the orb\" or \"put the orb away\".",
            {
                "type": "object",
                "properties": {
                    "tasks": {"type": "string", "enum": ["open", "closed"]},
                    "transcript": {"type": "string", "enum": ["open", "closed"]},
                    "canvas": {"type": "string", "enum": ["open", "closed"]},
                    "orb": {"type": "string", "enum": ["open", "closed"]},
                },
            },
            self._set_panels,
            brief="Open or close the task list, the transcript and the canvas",
        )

    async def _ask_for_location(self, args, emit):
        """The card that asks for the browser's location, or the location already known.

        The press is answered by `_location_pressed`; this only draws. A chat
        whose browser refused is not asked again unless the person asks,
        because a refused permission answers every later ask with the same no
        and a card that keeps coming back is nagging (`_location_refused`).
        """
        from ..tenancy import Tenancy, speaker

        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        chat = self.memory.answering_chat()
        known = await asyncio.to_thread(location.recent, who)
        if known is not None:
            return untrusted.ours(
                f"Already known, reported {clock.ago(known.get('at'))}: the person is in "
                f"{location.said(known)}. Nothing was asked.")
        refused = self._location_refused.get(chat)
        if refused and not args.get("asked_again"):
            return untrusted.ours(
                f"Not asked: earlier in this chat the browser would not say ({refused}). "
                "Ask the person to name the place instead.")
        if not artifacts.enabled():
            return ("The location cannot be asked for from here on this machine. Ask the "
                    "person to name the place.")
        card = location.asking_card(str(args.get("why") or ""))
        card = dict(card, blocks=list(card["blocks"]) + [asking.block(
            "share_location", {}, who, chat, yes="Share my location", no="Not now",
            hint="your browser asks first")])
        card["blocks"][-1]["locate"] = True
        number, spec = await asyncio.to_thread(self._keep, card)
        await emit({"type": "ui", "spec": spec})
        return untrusted.ours(
            f"Card {number} is on the screen asking for the location. Say in one short "
            "sentence that you have asked, and wait for the note saying what came back.")

    async def _location_pressed(self, args: dict, press) -> "asking.Done":
        """Share my location, pressed: keep the point the page sent, or say why there is none.

        `press.given` is what the browser answered, measured by the page: a
        point, or `failed` with one of `location.FAILED`. Every value is
        checked by `location.keep` before it is kept.
        """
        from ..tenancy import Identity

        given = press.given or {}
        who = Identity(user_id=press.user_id, org_id=press.org_id)
        failed = str(given.get("failed") or "")
        if not failed:
            kept = await asyncio.to_thread(
                location.keep, who, given.get("lat"), given.get("lon"), given.get("accuracy"),
                source="browser", device_zone=str(given.get("zone") or ""), asked=True)
            if kept is None:
                failed = "unavailable"
            else:
                self._location_refused.pop(press.chat, None)
                where = location.said(kept)
                return asking.Done(True, where, location.shared_card(kept), note=(
                    f"their browser shared their location: {where}. Rouh has kept it, and the "
                    "clock line will carry it from now on. Carry on with what they asked, "
                    "using it, without asking where they are."))
        words = location.FAILED.get(failed, location.FAILED["unavailable"])
        if failed == "denied":
            self._location_refused[press.chat] = "the browser refused permission"
        return asking.Done(True, words, location.not_shared_card(
            words + " You can tell Rouh the place instead."), note=(
            f"their browser did not give a location: {words} Say so plainly in a sentence, "
            "then carry on without it: if the answer needs a place, ask them to name it. "
            "Do not ask for the location again unless they ask you to."))

    async def _rename_this_chat(self, args, emit):
        """This conversation, called what the person asked for it to be called.

        The turn's thread and not the thread on screen, for the reason
        `_make_a_task` gives. Through `memory.rename_chat`, the same call the
        pencil on the page makes, so the emoji, the length and the move to the
        top of the list are the same whoever did the renaming, and the chat is
        titled from then on, which is what keeps the automatic naming off it
        (`ChatNames`).

        The list goes out to every tab here rather than when the turn ends, so
        the name has changed on the screen before Rouh says that it has.

        General is never renamed, and the model is told why rather than told it
        worked: it is called General because of which thread it is, so a title
        written into it would be a change nobody could see. A task's own
        conversation was refused for the same reason until 24 September 2026,
        when it was drawn only under the task's name. It is on the Chats list
        under its own name since then, and on the task's page, so its name is
        one the person reads (`railName` in app.js).
        """
        # Imported here, not at the top: runtime.py imports this module.
        from ..runtime import announce_chats

        said = " ".join(str(args.get("name") or "").split())
        if conversations.is_untitled(said):
            return "Nothing was renamed: no name was given."
        chat_id = self.memory.answering_chat()
        row = await asyncio.to_thread(self.memory.chat, chat_id)
        if row is None or row.get("draft"):
            return "Nothing was renamed: there is no chat here to rename yet."
        if chat_id == conversations.GENERAL:
            return ("Nothing was renamed. This is General, the thread that is always "
                    "there, and it is always called General; a conversation with a "
                    "name of its own is a chat of its own, started with New chat.")
        renamed = await asyncio.to_thread(self.memory.rename_chat, chat_id, said)
        if renamed is None:
            return "Nothing was renamed: this chat is not there any more."
        log.info("chat %s renamed to %r, because the person asked", chat_id,
                 renamed["title"])
        with contextlib.suppress(Exception):
            await announce_chats()
        return f"This chat is now called {renamed['title']}."

    async def _set_panels(self, args, emit):
        want = {}
        # `transcript` on the wire too: `chat` on a message is the chat it
        # belongs to, and the id written there took the place of this.
        for key, name in (("tasks", "tasks"), ("transcript", "transcript"), ("canvas", "canvas"),
                          ("orb", "orb")):
            value = args.get(key)
            if value in ("open", "closed"):
                want[name] = value == "open"
        if not want:
            return "Nothing to change. Say which column, or the orb, and open or closed."
        # One of the chat and the canvas is always on the screen: asked to close
        # both, the canvas stays.
        if want.get("transcript") is False and want.get("canvas") is False:
            want["canvas"] = True
        await emit({"type": "panels", **want})
        words = {
            "tasks": ("the task list open", "the task list closed"),
            "transcript": ("the transcript open", "the transcript closed"),
            "canvas": ("the canvas open", "the canvas closed"),
            "orb": ("the orb open over the whole screen", "the orb back in its corner"),
        }
        said = ", ".join(words[k][0 if v else 1] for k, v in want.items())
        return f"Done: {said}."
