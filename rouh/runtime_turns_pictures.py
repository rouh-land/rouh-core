"""Pictures asked for with the picture controls rather than in words (`Pictures`).

Drawn by `rouh/imaging.py`, held here rather than by the tab that asked, and written into the chat as an
exchange of its own.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its tabs, its files, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import TYPE_CHECKING

from . import attachments, imaging, llmlog
from .config import config
from .runtime_turns_queue import Turns

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


class Pictures:
    """Pictures asked for with the picture controls, rather than in words.

    Three presses come here, all answered by the server without a model deciding
    anything (`rouh/imaging.py`): the composer switched to a picture, with the
    words typed into it and the settings beside them (`picture_make`); the
    editor's Change, with the picture, the area painted on it and what should be
    there instead (`picture_edit`); and More like this, which is an edit with no
    area and no words (`picture_edit` with `variation`).

    Each is written into the chat as an exchange of its own: what the person
    asked, under their name, and the pictures, or the sentence saying why there
    are none, as Rouh's answer. So the model reads what was drawn when it is
    next asked anything, and a reload draws it all again. The question is
    written down the moment it is pressed, unless the chat is in the middle of
    a turn, and the answer once the pictures are done, after whatever turn is
    running there has ended: a row put between a tool call and its result
    breaks the conversation for every turn after it (`memory.repair_history`).

    The work is held here rather than by the tab that asked, so a reload in the
    middle of a picture does not stop it: it goes on, and lands in the chat.
    """

    working: set[asyncio.Task] = set()

    @classmethod
    def start(cls, tab: "Session", msg: dict) -> None:
        task = asyncio.get_running_loop().create_task(cls._run(tab, msg))
        cls.working.add(task)
        task.add_done_callback(cls.working.discard)

    @staticmethod
    async def to_chat(chat: str, message: dict, *, skip: "Session | None" = None) -> None:
        """One message to every tab standing in a chat, or keeping it beside the
        one on screen on its strip of forks, the same as a turn (`Turn.tabs`).

        Petar, 29 September 2026 (fr_762a21c0ccc1): "I tried generating images
        but they don't get generated." He asked for four in a task's chat and
        slid to its fork while they were drawn. The page keeps the chat slid
        away from as it was and holds what arrives for it (`forkHold` in
        app.js), but only a tab standing in the chat was sent the pictures, so
        the kept chat came back with its empty frames still saying Drawing,
        for good, and the four pictures were kept on the server and never
        shown.
        """
        from .runtime import Hub

        message = dict(message, chat=chat)
        for tab in [s for s in list(Hub.sockets)
                    if not s.closed and (s.session_id == chat or chat in s.beside)]:
            if tab is skip:
                continue
            with contextlib.suppress(Exception):
                await tab.send(message)

    @classmethod
    async def _run(cls, tab: "Session", msg: dict) -> None:
        from .runtime import after_a_turn, files, memory
        from .runtime_turns_turn import Turn

        chat = tab.session_id
        rid = str(msg.get("rid") or "")[:40]
        set_id = imaging.new_set()

        async def send(message: dict) -> None:
            await cls.to_chat(chat, dict(message, rid=rid))

        try:
            if not chat:
                raise imaging.ImageFailed("Open a chat first, so the picture has somewhere "
                                          "to go.")
            provider = imaging.provider_for(config, str(msg.get("provider") or ""),
                                            getattr(tab.me, "org_id", None) or None,
                                            model=str(msg.get("model") or ""))
            ask, question, extra = await asyncio.to_thread(cls._ask, msg, chat, provider)
            if msg.get("type") == "picture_make":
                # The words typed are read with the conversation before them, so
                # "now make it blue" keeps what was settled (`imaging.with_conversation`).
                # Read before the ask is written down, so it is not read twice.
                before = await asyncio.to_thread(memory.history, chat, imaging.CONTEXT_MESSAGES)
                ask = await imaging.with_conversation(ask, before, who=tab.me, session_id=chat)
        except imaging.ImageFailed as exc:
            await send({"type": "pictures", "set": set_id, "state": "failed", "said": exc.said})
            return
        except Exception as exc:                   # noqa: BLE001 - said, never left drawing
            log.exception("a picture could not be asked for")
            from . import error_details

            await send({"type": "pictures", "set": set_id, "state": "failed",
                        "said": "That picture could not be asked for. "
                                + error_details.plain_words(exc, who="The picture service"),
                        "details": error_details.of(exc, service="the picture service",
                                                    where="asking for a picture")})
            return
        # The ask, on every other screen of the chat, as the person's own words:
        # the tab that pressed has drawn it already.
        await cls.to_chat(chat, {"type": "transcript_add", "role": "user",
                                 "text": Turn._plain(question),
                                 "attachments": attachments.markers_in(question),
                                 "ts": time.time()}, skip=tab)
        asked = None
        if Turns.of(chat) is None:
            asked = memory.add_message(chat, "user", question)
            # A chat that was only a draft is a chat now, and the rail says so.
            after_a_turn(chat)
        try:
            with llmlog.about(purpose="picture", session_id=chat):
                answer = await imaging.draw(provider, ask, config, store=files, chat=chat,
                                            send=send, set_id=set_id, extra=extra)
        except imaging.ImageFailed as exc:
            answer = [{"type": "text", "text": imaging.said_failed(exc)}]
        await cls._written(chat, question, answer, asked)

    @staticmethod
    def _ask(msg: dict, chat: str, provider) -> tuple:
        """What the press asks for, the question to write down, and what the
        pictures are to say about themselves besides."""
        from .runtime import files, memory

        kind = msg.get("type")
        extra: dict = {}
        if kind == "picture_make":
            ids = [str(i) for i in (msg.get("references") or [])[:imaging.MOST] if i]
            found, _missing = files.resolve(chat, ids)
            pictures = [r for r in found if r.get("media_type") in imaging.EDITABLE]
            ask = imaging.ask_from(msg, provider=provider, editing=bool(pictures))
            ask.references = [imaging.source_from(files.read(r), name=r["name"], id=r["id"])
                              for r in pictures]
            return ask, attachments.stored_content(found, ask.prompt), extra

        # An edit: of a picture in this chat, or one shown in it from the chat
        # it came from (a fork's), which is what reading it back could show.
        where = str(msg.get("source_chat") or chat)
        if where != chat and memory.chat(where) is None:
            raise imaging.ImageFailed("That picture is not in a chat any more.")
        source = files.get(where, str(msg.get("source") or ""))
        if source is None:
            raise imaging.ImageFailed("That picture is not there any more.")
        # The copy the editor worked on, when the picture itself would not do:
        # too big, or a photo the browser had to turn the right way up. Always
        # uploaded into this chat, beside the area painted on it.
        image = files.get(chat, str(msg.get("image") or "")) if msg.get("image") else source
        if image is None:
            raise imaging.ImageFailed("The picture to change did not arrive. Try again.")
        if image is not source:
            files.mark(image, {"kind": "work", "from": source["id"]})
        variation = bool(msg.get("variation"))
        said = dict(msg)
        if variation:
            said["prompt"] = imaging.variation_prompt((source.get("made") or {}).get("prompt")
                                                      or "")
        ask = imaging.ask_from(said, provider=provider, editing=True)
        ask.variation = variation
        if variation:
            ask.title = imaging.variation_title(source)
        ask.source = imaging.source_from(files.read(image), name=image["name"],
                                         id=source["id"])
        if msg.get("mask"):
            mask = files.get(chat, str(msg["mask"]))
            if mask is None:
                raise imaging.ImageFailed("The area to change did not arrive. Try again.")
            files.mark(mask, {"kind": "mask", "from": source["id"]})
            ask.mask = files.read(mask)
            imaging.check_mask(ask.mask, ask.source)
            imaging.area_model(provider, ask)
            extra["mask"] = mask["id"]
        if where != chat:
            extra["from_chat"] = where
        preview = files.get(chat, str(msg.get("preview") or "")) if msg.get("preview") else None
        if preview is not None:
            preview = files.mark(preview, {"kind": "area", "from": source["id"]}) or preview
        shown = (attachments.marker(preview, {"kind": "area", "from": source["id"]})
                 if preview is not None else
                 attachments.marker(source, {"kind": "ref"}))
        words = "More like this" if variation else ask.prompt
        return ask, [shown, {"type": "text", "text": words}], extra

    @staticmethod
    async def _written(chat: str, question: list, answer: list, asked: int | None) -> None:
        """The exchange, written down once no turn is running in the chat."""
        from .runtime import after_a_turn, memory

        while (running := Turns.of(chat)) is not None and running.task is not None:
            await asyncio.wait({running.task})
        # Nothing is awaited from here to the writes, so no turn can start in
        # between. A chat deleted meanwhile is not made again.
        if memory.chat(chat) is None:
            return
        if asked is None:
            asked = memory.add_message(chat, "user", question)
        memory.add_message(chat, "assistant", answer, root=asked)
        after_a_turn(chat)
