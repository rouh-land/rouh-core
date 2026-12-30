"""A chat's name, written in the background from its first message and else from its first exchange (`ChatNames`).

What the model is asked for a name with is `rouh/chats.py`; when a turn is over, `runtime_chats.after_a_turn`
asks for one where it is still missing.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import chats as chatnames, conversations, memory as memory_mod
from .runtime_chats_tabs import _announce_workspace, announce_chats, announce_objects

log = logging.getLogger("rouh")


class ChatNames:
    """A chat named in the background, from its first message and else from its first exchange.

    It starts the moment the person's first words in a new chat arrive, beside
    the answer and never in front of it (`early`): Petar, 17 December 2026, "It
    bugs me that a new chat gets title and emoji only after the answer has come
    back." Naming is a nicety and the answer is not: the call is never waited
    for by the turn, and a naming that fails or is slow leaves the turn
    untouched. When it gave nothing, the chat is named after the turn from its
    first exchange, as it always was (`maybe_name`).

    A chat is named once. `titled` is what says whether it has been, so a title
    the person typed themselves is never written over, nor one Rouh gave it
    because they asked (`rename_this_chat`), and a chat whose naming
    failed is tried again after the next turn - which is what "still untitled
    after a couple of turns" means in practice. Nothing retries inside one
    attempt: if the model is down, the next turn is soon enough.
    """

    #: Chats being named this instant, so two turns finishing together do not
    #: ask for the same title twice.
    working: set[str] = set()

    @classmethod
    def maybe_name(cls, chat_id: str) -> None:
        """Name this chat if it still needs one. Returns at once."""
        from .runtime import memory

        if not chat_id or chat_id in cls.working:
            return
        row = memory.chat(chat_id)
        if row is None or row["titled"] or row["messages"] < 2:
            return
        from . import incognito

        if incognito.quiet(chat_id):   # its words go to no model but the one answering in it
            return
        from . import freechat

        if freechat.is_free(chat_id):  # named after its first message, by nobody (`freechat._name_it`)
            return
        cls.working.add(chat_id)
        try:
            task = asyncio.ensure_future(cls._name(chat_id))
        except RuntimeError:                       # no loop: nothing to name on
            cls.working.discard(chat_id)
            return
        task.add_done_callback(lambda _t: cls.working.discard(chat_id))

    #: How long a title written from the first message waits for the chat to be
    #: written down. The question is written once the answer starts, and the
    #: title is usually back before that; a turn that never answers leaves it
    #: to the naming after the next one.
    EARLY_WAIT = 120.0

    @classmethod
    def early(cls, chat_id: str, words: str) -> None:
        """Name this chat from its first message, now, beside the answer. Returns at once.

        Only a chat with nothing said in it yet and no title, and never General, which is
        always called General. A task's own
        conversation is called after its task, and anything already named or
        already talked in is `maybe_name`'s.
        """
        from .runtime import memory

        if (not chat_id or chat_id == conversations.GENERAL or chat_id in cls.working
                or not (words or "").strip()):
            return
        try:
            row = memory.chat(chat_id)
        except Exception:  # noqa: BLE001 - a title is never worth a turn
            log.exception("chat %s could not be read to name it", chat_id)
            return
        if row is None or row["titled"] or row["messages"]:
            return
        from . import incognito

        if incognito.quiet(chat_id):
            return
        from . import freechat

        if freechat.is_free(chat_id):
            return
        cls.working.add(chat_id)
        try:
            task = asyncio.ensure_future(cls._name_early(chat_id, words))
        except RuntimeError:
            cls.working.discard(chat_id)
            return
        task.add_done_callback(lambda _t: cls.working.discard(chat_id))

    @classmethod
    async def _name_early(cls, chat_id: str, words: str) -> None:
        from .runtime import memory

        named = False
        try:
            began = time.monotonic()
            try:
                title = await chatnames.suggest(chatnames.first_words_text(words), memory_mod.MAX_TITLE,
                                                session_id=chat_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - no model to ask is the case words_name is for
                log.info("chat %s could not be named by a model: %s", chat_id, exc)
                title = ""
            # No model could name it (chat not set up, or the call failed): named from the person's
            # own first words rather than left as one more "New chat" (words_name, `rouh/first_ready.py`).
            from_words = False
            if not title:
                from . import first_ready

                if await asyncio.to_thread(first_ready.on_here, "words_name"):
                    title = chatnames.ensure_emoji(first_ready.words_title(words))
                    from_words = bool(title)
            if not title:
                return
            # The chat is a draft until its question is written, which is when
            # the answer starts; the title waits for it rather than being lost.
            while True:
                row = await asyncio.to_thread(memory.chat, chat_id)
                if row is None:
                    return
                if not row.get("draft"):
                    break
                if time.monotonic() - began > cls.EARLY_WAIT:
                    log.info("chat %s was never written; its early title %r is dropped", chat_id, title)
                    return
                await asyncio.sleep(0.25)
            named = await cls._give(chat_id, title)
            if named:
                log.info("named chat %s %r from its first message in %.1f s", chat_id, title,
                         time.monotonic() - began)
                if from_words:
                    from . import first_ready

                    await asyncio.to_thread(first_ready.named, chat_id, title)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a title is never worth an error
            log.warning("could not name chat %s from its first message: %s", chat_id, exc)
        finally:
            if not named:
                # The turn may have finished while this was asking, and its
                # naming was left to this one: it is the exchange's turn now.
                cls.working.discard(chat_id)
                cls.maybe_name(chat_id)

    @classmethod
    async def _give(cls, chat_id: str, title: str) -> bool:
        """Give the chat this title unless somebody named it meanwhile, and tell every page."""
        from .runtime import memory

        # Checked again here: the person may have typed a name of their own
        # while the model was writing one, and what they typed wins.
        row = memory.chat(chat_id)
        if row is None or row["titled"]:
            return False
        memory.rename_chat(chat_id, title)
        # A chat made a task before it had a name made an "Untitled task",
        # and the name it has now is the task's too.
        if await asyncio.to_thread(conversations.name_untitled_task, chat_id, title):
            await _announce_workspace()
            await announce_objects()
        await announce_chats()
        return True

    @classmethod
    async def _name(cls, chat_id: str) -> None:
        try:
            # How the chat began, and not how it is going: the newest rows of
            # a turn that called a few tools are tool calls with no words in
            # them, which named nothing, and a later quiet exchange then named
            # the chat after itself (`conversations.opening`).
            exchange = await asyncio.to_thread(
                lambda: chatnames.exchange_text(
                    conversations.opening(chat_id, chatnames.TURNS)))
            if not exchange:
                return
            title = await chatnames.suggest(exchange, memory_mod.MAX_TITLE, session_id=chat_id)
            if title and await cls._give(chat_id, title):
                log.info("named chat %s %r", chat_id, title)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a title is never worth an error
            log.warning("could not name chat %s: %s", chat_id, exc)
