"""What a turn says, to the screens and aloud (`TurnWords`, a part of `runtime_turns_turn.Turn`).

Who is shown a turn and every message of it (`emit`), the turn as a page arriving in the middle of it is
handed it (`picture`), which exchange it is writing into, its end, and the voice. Beside them, the orb's core
(`own_state`) and a card's place in the conversation (`place_card`).

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its tabs, its voice, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from . import artifacts, heartbeat, modeloutcomes, panel_chats, plan_lines, worklabel
from .config import config
from .runtime_turns_queue import Turns
from .speech import SpeechError

if TYPE_CHECKING:
    from .runtime import Session

log = logging.getLogger("rouh")


def own_state(said: str | None = None) -> None:
    """Set the orb's core to what Rouh is really doing, across every thread.

    A turn that is running wins over anything a tab says about itself. A tab
    reporting "I am idle" because nobody is talking into it must not put out
    the light for a turn still being written in a thread nobody is looking at,
    and that is exactly the state the page is in the moment somebody walks away
    from an answer.
    """
    from .runtime import OwnWork, TreeFeed

    state = None
    for turn in Turns.running.values():
        if turn.state == "speaking":
            state = "speaking"
        elif turn.state == "thinking" and state is None:
            state = "thinking"
    if state is None and said and said != "idle":
        state = said
    if state != OwnWork.state:
        OwnWork.state = state
        TreeFeed.poke()


def place_card(chat: str, spec, after_call: str | None, in_answer: bool = False):
    """A card about to be put at the end of a chat's conversation, with its
    place there written down, so a reload draws it where it was seen.

    The page puts a card it is sent at the end of the conversation, under the
    line of the call that drew it when there is one (`after_call`), and the
    words written after it below it. Until 5 October 2026 nothing but the
    first drawing was kept, so a card revised or asked for again was at the
    bottom live and back where it began after a reload, an exchange up and
    above the words about it (fr_6b1852e8f32e). Never raises: a place that
    could not be written must not keep the card off the screen.
    """
    from .runtime import memory

    if not isinstance(spec, dict) or not spec.get("card_id") or not artifacts.enabled():
        return spec
    try:
        after = memory.last_message_id(chat)
        if artifacts.place(spec["card_id"], after_message_id=after, after_call=after_call,
                           in_answer=in_answer,
                           held_by=lambda mid: memory.holds_message(chat, mid)):
            spec = dict(spec, after_message_id=after)
            spec.pop("after_call", None)
            spec.pop("in_answer", None)
            if after_call:
                spec["after_call"] = after_call
            elif in_answer:
                spec["in_answer"] = True
    except Exception:
        log.warning("where card %s sits in %s could not be kept", spec.get("card_id"), chat,
                    exc_info=True)
    return spec


class TurnWords:
    """What a turn sends: to the tabs in its thread, and to the one tab it is spoken in."""

    #: What belongs to the one screen rather than to the thread. Which chat is
    #: being talked in is the person's and is shared by every device; where
    #: that screen's canvas is pointed and which of its columns are open are
    #: that screen's, and two screens can reasonably stand at different
    #: distances from the same conversation. These go to the tab that asked and
    #: nowhere else, and nowhere at all when it has gone.
    ONE_SCREEN = ("canvas", "panels")

    # --- who hears it -------------------------------------------------------

    def tabs(self) -> list["Session"]:
        """Every tab that should be shown this turn: the ones in its thread.

        None is a perfectly good answer. The person opened something else and
        this turn is now being answered into a thread nobody has on screen;
        it goes on being answered, and what it writes is in the thread when
        they come back.

        A tab whose strip of forks has this thread on it is one of them too,
        whichever chat of the strip it is in. The page keeps every chat of a
        strip it has shown as it was, and applies what arrives for one when
        it is slid back into view: Petar, 26 September 2026 (fr_a3aadda7007c),
        "as I was waiting for a response on a child chat, I saw tool calls and
        I went to reread parent and when I came back the list of tool calls
        was missing - which is a sign of loaded chat anew". The page throws
        away what arrives for a chat it is keeping nothing of (`forkHold` in
        app.js).

        The tab that asked is included whether or not the hub knows about it,
        which is what lets a turn be driven with no socket registry in front of
        it. In the running server it is always one of the others anyway.
        """
        from .runtime import Hub

        tabs = [t for t in Hub.sockets
                if not t.closed and (t.session_id == self.chat or self.chat in t.beside)]
        asked = self.asked_by
        if (asked is not None and asked not in tabs and not asked.closed
                and asked.session_id == self.chat):
            tabs.append(asked)
        return tabs

    def one_screen(self) -> list["Session"]:
        """The tab this turn was asked in, while it is still here and still in
        this thread. See `ONE_SCREEN`."""
        asked = self.asked_by
        if asked is None or asked.closed or asked.session_id != self.chat:
            return []
        return [asked]

    async def emit(self, message: dict) -> None:
        """One message of this turn, to whoever is looking at its thread.

        Every one of them carries the thread it belongs to and the number of
        the turn that wrote it. The thread is what lets a page throw away
        anything that arrives for a conversation it has just left, which is a
        race nothing else can settle: the switch and the message pass each
        other on the wire.
        """
        from .runtime import memory, OwnWork
        from . import answers_now

        answers_now.beat(getattr(self, "answer_id", ""))
        if message.get("type") == "assistant_delta":
            self.said.append(message.get("text") or "")
            self.held, self.worded = list(message.get("plan") or []), True
        elif message.get("type") == "tool_start" and not message.get("orb_only"):
            # Words before a step are settled by it: the lines said for it stay held, anything else is the reply's.
            if self.worded:
                self.held, self.worded = list(message.get("plan") or []), False
        elif message.get("type") == "assistant_plan":
            # Lines of plan that are over leave what a page arriving now is told was written (`plan_lines.py`).
            self.said = [plan_lines.taken_out("".join(self.said), message.get("lines") or [])]
            self.held = []
        if self.trace is not None:
            try:
                self.trace.saw(message)
            except Exception:
                log.exception("a turn's timeline could not take a %s", message.get("type"))
        if self.also is not None:
            try:
                self.also(message)
            except Exception:
                log.exception("a turn's listener failed on a %s", message.get("type"))
        message = dict(message, chat=self.chat)
        message.setdefault("turn_id", self.turn_id)
        if message.get("type") == "tool_start":
            # What the call does in plain words, for its line on the page.
            message["plain"] = message.get("plain") or worklabel.plain_doing(message.get("name"))
        # Once for the message rather than once per tab: this is the orb's
        # record of what Rouh itself did, not a copy of what each screen saw.
        OwnWork.note(message)
        # And a beat's record of the tools it called (`heartbeat.saw`).
        heartbeat.saw(message)
        # And the chat's record of the lines its tool calls drew, so a chat
        # read back draws them where they were (fr_3f1814427840).
        # Automatic recall's look-ups are the orb's alone (`orb_only`).
        if message.get("type") in ("tool_start", "tool_update", "tool_end") and not message.get("orb_only"):
            memory.note_tool(self.chat, message)
        if message.get("type") == "tool_start" and (message.get("id") or message.get("name")):
            self.last_call = str(message.get("id") or message.get("name"))
        # A card put at the end of the conversation sits there when it is read
        # back too, under the call that drew it (fr_6b1852e8f32e).
        if message.get("type") == "ui" and not message.get("in_place"):
            message["spec"] = place_card(self.chat, message.get("spec"), self.last_call,
                                         in_answer=True)
        for tab in (self.one_screen() if message.get("type") in self.ONE_SCREEN
                    else self.tabs()):
            await tab.send(message)
        # And the side panel of Rouh in Your Browser, when it is showing this chat (`rouh/panel_chats.py`).
        panel_chats.forward(message)

    async def say_state(self, value: str) -> None:
        """Tell the thread's tabs what this turn is doing now."""
        self.state = value
        own_state(value)
        await self.emit({"type": "state", "value": value})

    def picture(self, upto: int | None = None) -> dict:
        """This turn, for a page that has just arrived in the middle of it.

        Sent when a thread is opened and with the handshake, so coming back to
        a thread that is still being answered shows it still being answered,
        with the words it has written so far, and picks the rest up live.
        `upto` is the last row the page is handed with it: a question written
        after that one is not in its history yet.
        """
        written = self.question_written and (upto is None or not self.message_id or self.message_id <= upto)
        return {"turn_id": self.turn_id, "state": self.state,
                "said": "".join(self.said), "plan": list(self.held), "started_at": self.started_at,
                # The exchange it is writing into, when it is one being
                # answered again: the page has just drawn that exchange's old
                # answer out of the history, and this is what tells it the
                # words arriving are the replacement rather than a second one.
                "root": self.slot.root if self.again else None,
                # The question, only while the conversation does not have it
                # yet: sending it twice would draw it twice.
                "asked": "" if written else self.asked,
                "asked_files": [] if written else self.asked_files,
                # And its timeline so far, so a page that arrives mid-turn draws it (`turntrace`).
                "trace": self.trace.snapshot() if self.trace is not None else None,
                # And what the person sent since that the model has not read
                # yet, drawn waiting at the bottom as it was where it was sent.
                "waiting": [{"id": w["id"], "text": w["text"], "attachments": w["files"]}
                            for w in [*self.flying.values(), *self.waiting]]}

    def took_their_words(self, message_id: int | None = None) -> None:
        """Their words are written down, so they are no longer pending.

        On the tab that said them, because that is where the pending list is:
        the browser hears where a sentence ends and the model decides where the
        question does, and until it has, what they said is still theirs to add
        to (`rouh/turnmarks.py`).

        It is also the first moment the exchange has a number, so it is where
        the thread's tabs are told which one this turn is writing into. Without
        it a message drawn live has nothing under it to press: retry and edit
        both name an exchange, and until the question is stored there is not
        one to name.
        """
        self.question_written = True
        if message_id is not None:
            self.message_id = int(message_id)
        # Only a question of theirs stops being pending. An exchange being
        # answered again was asked minutes ago and is not what they are in the
        # middle of saying now, so a retry must not swallow it, and a note of
        # Rouh's own is not anything they said.
        if self.asked_by is not None and not self.again and not self.note:
            self.asked_by.pending.clear()
        if message_id is None and self.slot.root is None:
            return
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(self.say_exchange())

    async def say_exchange(self) -> None:
        """Which exchange this turn is writing into, and how many tries it has,
        and how its model was decided (the "Model decision" line under the answer)."""
        from .runtime import memory

        root = self.slot.root
        if root is None:
            return
        if self.route is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(modeloutcomes.note_root, self.turn_id, root)
        decided = {}
        with contextlib.suppress(Exception):
            decided = await asyncio.to_thread(self.decided)
            if decided:
                await asyncio.to_thread(memory.note_route, self.turn_id, self.chat, decided, root)
        with contextlib.suppress(Exception):
            said = dict(memory.exchange(root), type="exchange")
            if decided:
                # The timeline is kept with it, and sent on its own (`trace`).
                said["route"] = {k: v for k, v in decided.items() if k != "trace"}
            if self.note:
                # Began by a note of Rouh's own, so none of the person's
                # messages on the screen is its question (`onExchange`).
                said["note"] = True
            await self.emit(said)

    async def turn_is_over(self, was_the_current_one: bool) -> None:
        """Say that this turn has ended, however it ended.

        Every way out of `_run` comes through here, including the ways that are
        not endings anybody asked for: an exception, a stop, a turn replaced by
        the next question. Before this, the end of a turn was announced only
        when it was still the current one, so a turn that had been superseded
        or cancelled told the browser nothing at all and the page was left with
        the Stop control on screen and Rouh's own line on the orb lit, with
        nothing on any clock to correct it.

        A turn that is still its thread's current one ends with `state: idle`,
        which is what it always was. One that is not is announced by its number
        instead: saying "idle" for a turn that has already been replaced would
        put out the light for the turn now running.
        """
        from .runtime import memory

        self.state = "idle"
        own_state()
        # The chat's newest row now that everything of this turn is written,
        # so every tab that watched it knows it is up to date and none of them
        # reads it back again when it next catches up (`catchUp` in
        # app/transcript.js). Left out when it cannot be read.
        ended: dict = {}
        with contextlib.suppress(Exception):
            last = await asyncio.to_thread(memory.last_message_id, self.chat)
            if last is not None:
                ended["last_id"] = last
        if was_the_current_one:
            await self.emit({"type": "state", "value": "idle", **ended})
        else:
            await self.emit({"type": "turn_end", **ended})

    # --- the voice ----------------------------------------------------------

    def listener(self) -> "Session | None":
        """The tab this turn may speak into, or None when there is not one.

        Speaking follows the person, not the thread. An answer that finishes
        while they are reading another thread must not start talking over what
        they are doing, so the voice stops the moment the tab that asked has
        moved somewhere else - or has gone, which is what a reload is. The rest
        of the answer is written into the thread in silence, and it is there to
        read when they come back.
        """
        tab = self.asked_by
        if tab is None or tab.closed or tab.session_id != self.chat:
            return None
        return tab if tab.voice_replies else None

    async def _speak_loop(self, queue: asyncio.Queue) -> None:
        """Turn finished sentences into audio, in order, while the model writes."""
        from .runtime import voice

        announced = False
        try:
            while True:
                sentence = await queue.get()
                if sentence is None:
                    break
                from . import answers_now

                answers_now.beat(getattr(self, "answer_id", ""))
                # Three ways this turn can be over before its words are: it was
                # replaced by a later one, the person stopped it, or they are
                # no longer anywhere it can be said to. A stopped turn drops
                # whatever is still in the queue unspoken, which is the whole
                # of what "no further speech from that turn" means.
                if not self.is_the_current_one() or self.was_stopped():
                    break
                # Petar, 19 September 2026: "if it is muted, no request needs
                # to go to elevenlabs. i don't want muted to mean calling
                # elevenlabs and just volume-ing it 0." Read here, on every
                # sentence, because the switch can be thrown in the middle of
                # an answer and every sentence after it is one nobody will
                # hear and every one of them would have been billed. The same
                # goes for walking away from the thread.
                tab = self.listener()
                if tab is None:
                    break
                try:
                    async for chunk in voice.stream(sentence):
                        if not self.is_the_current_one() or self.was_stopped():
                            return
                        tab = self.listener()
                        if tab is None:
                            return
                        if not announced:
                            # To the tab the bytes are going to and to no
                            # other: a page that is handed `audio_start` and
                            # never given the audio sits waiting for a sound
                            # that was never meant for it. That the turn is
                            # speaking is everybody's business and is said
                            # below; the sound itself is one tab's.
                            self.speaking_to = tab
                            await tab.send({"type": "audio_start",
                                            "chat": self.chat,
                                            "turn_id": self.turn_id,
                                            "sample_rate": config.tts_sample_rate})
                            await self.say_state("speaking")
                            announced = True
                        await tab.send_audio(chunk)
                except SpeechError as exc:
                    log.warning("speech: %s", exc)
                    fix = exc.button()
                    from . import error_details

                    await self.emit({"type": "error", "message": exc.said("speak"), "fatal": False,
                                     "lasting": fix is not None, "link": fix,
                                     "details": error_details.of(exc, service="the voice service",
                                                                 where="speaking the answer")})
                    break
        except asyncio.CancelledError:
            raise
        finally:
            if announced and self.speaking_to is not None:
                await self.speaking_to.send({"type": "audio_end",
                                             "chat": self.chat,
                                             "turn_id": self.turn_id})
                self.speaking_to = None
