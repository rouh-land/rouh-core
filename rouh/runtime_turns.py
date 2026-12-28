"""The turns: one answer being written, and what else is put into a chat like one.

`Turn` is one answer, owned by the chat it was asked in and not by the tab that asked; `Turns` is every one
running now, by its chat, and the one way to start one. Beside them, what a turn needs - the orb's core
(`own_state`), a card's place in the conversation (`place_card`) - and the things that reach a chat without
being typed into it: what the person did on a card (`tell_thread`, `InboxNotes`) and the pictures asked for
with the picture controls (`Pictures`).

What the model does inside a turn is `rouh/brain.py`; the tab a turn is heard in is `runtime.Session`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what this needs of the process - its tabs, its brain, its voice, its memory - is imported from
`runtime` inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from typing import TYPE_CHECKING

from . import (artifacts, attachments, chatkinds, chief_drafter, clock, conversations, dbwork, events, heartbeat,
               imaging, llmlog, memory as memory_mod, modeldefaults, modeloutcomes, modelstandard, panel_chats,
               plan_lines, replymode, searching, signups, stopping, telegram_chat, thoughts, turnmarks, turntrace,
               uploads)
from .config import config, model_name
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


def _whose_turn() -> tuple[str, str]:
    """The person a turn is answered for, and their organisation (`tenancy.speaker`), else the one person."""
    from .tenancy import Tenancy, speaker

    who = speaker()
    if who is None:
        with contextlib.suppress(Exception):
            who = Tenancy().only_person()
    if who is None:
        return "", modeldefaults.org_now()
    return str(who.user_id or ""), str(who.org_id or "") or modeldefaults.org_now()


class Turn:
    """One answer, owned by the thread it was asked in.

    A turn used to belong to the browser tab that asked for it: the task hung
    off the `Session`, and everything that stood a session's turn down killed
    it. Opening another thread did (`switch_chat` cancelled the turn in every
    tab), opening a task did, and so did the socket going away on a reload. So
    an answer the person did not sit and watch was never given at all: they
    came back to their own question with nothing under it, and nothing anywhere
    said why (20 September 2026).

    A turn now belongs to the chat. It is registered in `Turns` under that
    chat's id, it runs to the end whatever the screen is showing, and its
    answer is written into that chat's history as it completes, so the thread
    has it when the person comes back and after a reload. What it sends goes to
    whichever tabs are looking at that thread at that moment, which may be
    three, one or none.

    Two things still end a turn early, and only these two:

    - the person stopping it, which is the Stop control and Escape
      (`rouh/stopping.py`), and
    - the next question in the same thread, which is them talking over their
      own answer (`Turns.cancel`).

    Leaving the thread is neither of those.
    """

    @staticmethod
    def _plain(content) -> str:
        """The words of a question, for a page that has to draw it again."""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                str(b.get("text") or "") for b in content
                if isinstance(b, dict) and b.get("type") == "text").strip()
        return ""

    def __init__(self, chat: str, turn_id: int, asked_by: "Session | None",
                 model: str, speak: bool, asked=None,
                 slot: "memory_mod.Slot | None" = None, note: bool = False,
                 also=None, heard: str = "", person: bool = False, theirs: str = ""):
        self.chat = chat
        self.turn_id = turn_id
        #: The person's own words though no tab of theirs asked it: what they typed before a
        #: restart (`_answer_held`), or a reply from their phone's push (`_push_reply`).
        self.person = person
        #: The person's own words inside a turn that is not theirs whole: their answer to a
        #: task's question, said in its chat (`his_word.GIVEN`).
        self.theirs = theirs
        #: How the person's words came: said into the microphone, a Telegram
        #: voice note, typed, a Telegram text, or a note of Rouh's own
        #: (`rouh/replymode.py`). Given by the doorway they came in at, or read
        #: off `thoughts.HOW`, which each doorway sets; unknown is typed.
        self.heard = replymode.heard_as(heard or thoughts.HOW.get(), note=note)
        #: Something besides the screens that is given every message this turn
        #: sends, whoever is looking: the answer on Telegram to a message from
        #: the phone is made from it (`telegram_chat.Heard`). None for a turn
        #: nobody but the screens is waiting on, which is nearly every turn.
        self.also = also
        #: What this turn answers is a note of Rouh's own software - a job's
        #: report, a run's question, a press on a card - and not anything the
        #: person said. It is written down as one (`memory.add_message`), and
        #: nothing of it is ever put on a screen as theirs.
        self.note = note
        #: Which exchange of the conversation this turn is writing into, and
        #: which try it is (`memory.Slot`). An empty one is a new question; one
        #: with a root is the person asking the same thing again, or the same
        #: thing reworded, and its answer takes the old answer's place in the
        #: stream rather than being added to the end of it.
        self.slot = slot if slot is not None else memory_mod.Slot()
        #: Whether this turn answers an exchange again, read once here: the
        #: question of a new exchange is given its root the moment it is
        #: written (`brain.Question.write`), after which `slot.again` says yes
        #: for it too. Until 21 October 2026 `took_their_words` read it then,
        #: so an answered spoken question was never taken off the pending
        #: words and was asked again in front of whatever was said next.
        self.again = self.slot.again
        #: What was asked, and whether it has reached the conversation yet.
        #: Nothing of a turn is stored until the model has said the question
        #: was a whole one (`brain.Question`), so for the first few seconds of
        #: a turn the question exists nowhere but here - and a page that
        #: arrives in that window would otherwise draw an answer with nothing
        #: above it saying what it answers.
        self.asked = "" if note else self._plain(asked)
        #: And the files that came with it.
        self.asked_files = [] if note else attachments.markers_in(asked)
        self.question_written = False
        #: The row of the question this turn wrote, once it has (`took_their_words`), for its record.
        self.message_id: int | None = None
        #: The tab that asked. It is where the voice goes and whose pending
        #: words this turn is writing down, and it is allowed to disappear: a
        #: reload closes it and the turn carries on without it.
        self.asked_by = asked_by
        #: None until a chat on Auto has routed this turn (`route`).
        self.model = model
        #: What Balanced's router decided for this turn, or None for a chat on a fixed tier.
        self.route = None
        #: Every step of this turn as it happens, sent live and kept with it (`rouh/turntrace.py`).
        self.trace: turntrace.Trace | None = None
        #: Set once what the person said was weighed against the call before it
        #: (`modeloutcomes.heard`), which the router's note of this turn waits for.
        self.heard_done = asyncio.Event()
        #: The tier the person picked for this answer, or "" (`Turns.start`).
        self.picked_tier = ""
        #: Cheap, Smart or Auto when the chat is set to one beside the composer, or "" when it
        #: follows the Models page (`chatkinds.own_choice`).
        self.chat_choice = ""
        #: The turn's name in the log of requests, which its call is kept under
        #: (`rouh/llmlog.py`, `rouh/modeloutcomes.py`).
        self.turn_id = "turn-" + uuid.uuid4().hex[:12]
        self.speak = speak
        self.started_at = time.time()
        #: The pictures this turn's tools drew and put on the screen
        #: (`imaging.SHOWN`), written into the chat as one message of Rouh's
        #: when the turn ends, however it ends.
        self.shown: list[dict] = []
        #: What this turn is doing, in the page's own words. Handed to a tab
        #: that arrives in the middle (`picture`).
        self.state = "thinking"
        #: The words so far, so a tab that comes back to this thread mid-turn
        #: is shown the half-written answer and then goes on receiving it live,
        #: rather than joining at whatever word happens to be next.
        self.said: list[str] = []
        self.task: asyncio.Task | None = None
        self.tts_task: asyncio.Task | None = None
        self.tts_queue: asyncio.Queue | None = None
        #: The tab the sound of this turn is going to, while it is going. The
        #: audio is one tab's and the rest of the turn is the thread's.
        self.speaking_to: "Session | None" = None
        #: Whether this turn reached the end of its own accord. False for one
        #: that was replaced or cut short, which is what keeps a thread from
        #: being marked as having something new when it has not.
        self.answered = False
        #: The newest call this turn has started, by the id its line is drawn
        #: under. A card the turn puts on the screen sits under it, and the
        #: words written after it go below the card (`place_card`).
        self.last_call: str | None = None
        #: What the person typed and sent while this turn was running, oldest
        #: first, and not read by the model yet (`wait_in`). The model takes
        #: it in at its next step (`brain.Brain._take_steer`); what it has not
        #: taken when the answer ends is the next turn (`follow_on`).
        self.waiting: list[dict] = []
        #: Those already handed to Claude Code, which has not read them yet, by the name each was
        #: written under (`claude_code_chats.steer_in`). Still waiting, as far as the person sees.
        self.flying: dict[str, dict] = {}
        #: Whether a message sent now can still be read by this turn. False
        #: from the moment the model is done, even while the answer is still
        #: being spoken: a message then is the next question, as it always was.
        self.steerable = True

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
        elif message.get("type") == "assistant_plan":
            # Lines of plan that are over leave what a page arriving now is told was written (`plan_lines.py`).
            self.said = [plan_lines.taken_out("".join(self.said), message.get("lines") or [])]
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
                "said": "".join(self.said), "started_at": self.started_at,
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

    def wait_in(self, content, *, sid: str, text: str, files: list[dict],
                by: "Session | None") -> bool:
        """Hold a message the person sent while this turn is running, for the
        model to read at its next step. Says whether it was taken: a turn whose
        model is already done cannot read anything more, and the message is
        the next question instead.

        Never awaits, so the turn cannot end between being asked and holding
        it, which is what makes sure no message is dropped on the way between
        this turn and the next (`follow_on`).
        """
        if not self.steerable:
            return False
        self.waiting.append({"id": sid, "content": content, "text": text,
                             "files": files, "by": by})
        return True

    def take_waiting(self) -> list[dict]:
        """Everything waiting, handed to the model and off the queue."""
        taken, self.waiting = self.waiting, []
        return taken

    async def take_back(self, sid: str) -> bool:
        """Cancel, pressed on a message that is still waiting: it goes as if it was never sent.
        False when the model has read it, or may have: it is never said to be gone unless it is.

        One already handed to Claude Code is asked back from its queue, which says whether it was
        still there (`one/claude_live.py` `Pool.unsteer`).
        """
        def held() -> bool:
            for i, w in enumerate(self.waiting):
                if w["id"] == sid:
                    self._unsent(self.waiting.pop(i))
                    return True
            return False

        if held():
            return True
        for _ in range(20):
            uid = next((u for u, w in self.flying.items() if w["id"] == sid), "")
            if not uid or "handed" in self.flying[uid]:
                break
            await asyncio.sleep(0.1)    # being written into the process at this moment
        if not uid:
            return held()
        from .one_client import OneClient

        got = {}
        with contextlib.suppress(Exception):
            got = await OneClient(timeout=10).ask("claude_live", do="unsteer", chat=self.chat,
                                                  user=self.flying[uid]["user"], uid=uid)
        gone = self.flying.pop(uid, None) if got.get("gone") else None
        if gone is not None:
            self._unsent(gone)
            return True
        # Dropped, or the answer was cut off meanwhile and it is on the queue again.
        return held()

    def _unsent(self, one: dict) -> None:
        """Its files are not searchable as given, as before it was sent."""
        for f in one.get("files") or []:
            with contextlib.suppress(Exception):
                uploads.forget(f.get("session_id") or self.chat, str(f.get("id") or ""))

    async def follow_on(self) -> None:
        """Answer what was sent while this turn ran and was never read, as the
        next turn: the first message is its question and the rest go in under
        it before the model reads anything (`brain.Brain._take_steer`).

        Started the moment this turn's model is done, without waiting for the
        last of its answer to be spoken: a message sent during an answer is the
        person moving on.
        """
        from .runtime import voice

        if not self.waiting:
            return
        first = self.waiting[0]
        tab = first.get("by")
        # The tab may have closed meanwhile (a phone locked, a connection dropped): the message is
        # still theirs, so the turn keeps the tab it was typed in and only does not speak. Until
        # 24 December 2026 it was dropped here, so the turn was nobody's (`signups.PERSON_TURN`),
        # and a build asked for in it had none of the owner's words behind it: refused rouh.land,
        # it asked them for what they had just asked for (Decision 581).
        speak = bool(tab is not None and not tab.closed and tab.voice_replies and voice.ready)
        await Turns.start(self.chat, first["content"], asked_by=tab, speak=speak,
                          answer_now=True, follows=self, heard="typed")

    def was_stopped(self) -> bool:
        """Did the person stop this turn?

        Read wherever something of a turn is about to reach them: a sentence
        about to be synthesised, audio about to be sent. A stop means none of it
        arrives, including the part that was already written and queued.
        """
        return stopping.stops.is_stopped(self.chat, self.turn_id)

    def is_the_current_one(self) -> bool:
        """Whether this is still the turn of its thread, or a replaced one."""
        return Turns.running.get(self.chat) is self

    # --- running it ---------------------------------------------------------

    def begin(self, user_content, answer_now: bool, stop: asyncio.Event | None) -> None:
        """Start the work. Registered in `Turns` before this is called."""
        self.tts_queue = asyncio.Queue()
        if self.speak:
            self.tts_task = asyncio.create_task(self._speak_loop(self.tts_queue))
        self.task = asyncio.create_task(self._run(user_content, stop, answer_now))
        # An answer in progress, until both its answer and its speaking are over: no deploy
        # restarts Rouh under it (`rouh/answers_now.py`).
        from . import answers_now, mail_turn

        kind = ("telegram" if telegram_chat.FROM_PHONE.get() is not None
                else "mail" if mail_turn.CURRENT.get() is not None
                else "note" if self.note else "chat")
        self.answer_id = answers_now.begin(kind, self.chat, tasks=[self.task, self.tts_task])

    async def _run(self, user_content, stop: asyncio.Event | None,
                   answer_now: bool) -> None:
        # Somebody is waiting on this: work nobody waits on holds back until it
        # is answered (`dbwork.foreground`).
        with dbwork.foreground():
            await self._answer(user_content, stop, answer_now)

    async def _answer(self, user_content, stop: asyncio.Event | None,
                      answer_now: bool) -> None:
        from .runtime import after_a_turn, brain, branch_redraw, memory, open_tabs

        queue = self.tts_queue
        started = time.monotonic()
        first_word = None
        # Which thread everything this turn writes down belongs to, for the
        # code that is never told - a card drawn from inside a tool
        # (`memory.ANSWERING`). Set here rather than around the task that was
        # created, so it is this turn's own context and cannot be read back by
        # a turn running beside it in another thread.
        memory_mod.ANSWERING.set(self.chat)
        # And whether it answers a note rather than the person, which holds a note
        # answered in the Heartbeat chat to the heartbeat's rules (`heartbeat.held`).
        heartbeat.TURN_NOTE.set(self.note)
        # And whether the person started it, with their own words: typed or spoken on a
        # screen of theirs, or written from their own Telegram. Only those words can
        # authorize a sign-up, and only in such a turn (`rouh/signups.py`); a note of
        # Rouh's software - a job's report, a hand-back, an email, a reminder - never.
        person = not self.note and (self.asked_by is not None or self.person
                                    or telegram_chat.FROM_PHONE.get() is not None)
        signups.PERSON_TURN.set(person)
        # And whether the note is a message Mini Me sent by itself, which is nobody's yes (`rouh/chief_guess.py`).
        from . import chief_guess

        chief_guess.GUESSED.set(await asyncio.to_thread(
            chief_guess.draft_of, self.chat, memory_mod._plain(self.asked)) if self.note else 0)
        if not self.note and not self.again and not chatkinds.of_case():
            # Whatever way their words came in - typed, the phone, the Chrome side panel, the Mac's Ask bar, kept while
            # offline - what was drafted for them in this chat gives way to them. Already done for the page's own.
            await chief_drafter.Desk.moved_on(self.chat, memory_mod._plain(self.asked), files=self.asked_files)
        # What the person says inside this turn besides its question, kept with a run it starts
        # (`his_word.words_now`): an answer of theirs it carries, and what they send while it runs.
        from . import his_word

        his_word.GIVEN.set([self.theirs] if self.theirs else [])
        # Asked at a tab while demo mode is on: the turn is on the stage, in front of an
        # audience. It is drawn as it is, told nothing of the person's memory, rules or
        # words, and offered only tools that see nothing of theirs (`rouh/demo.py`).
        if person and telegram_chat.FROM_PHONE.get() is None:
            try:
                from . import demo
                from .tenancy import speaker

                me = getattr(self.asked_by, "me", None) if self.asked_by is not None else speaker()
                preview = bool(getattr(self.asked_by, "demo_preview", False))
                if me is not None and (preview or await asyncio.to_thread(demo.is_on, me)):
                    demo.stage_turn(self.turn_id, self.chat)
                    # Every tab of theirs hears it, so this turn's words are drawn as they are.
                    asyncio.ensure_future(demo.broadcast(me))
                    demo.STAGE.set(True)
                    demo.STAGE_LENS.set(await asyncio.to_thread(demo.lens_for, me, preview))
            except Exception:
                log.exception("demo: whether this turn is on the stage could not be decided")
        # The turn's timeline, from this moment: the message has reached the server
        # (`rouh/turntrace.py`). In this turn's own context, so the router's task below and
        # every request and tool of the turn find it.
        self.trace = turntrace.Trace(self.chat, self.turn_id, self.emit, started_at=self.started_at,
                                     asked="" if self.note else self.asked, note=self.note)
        turntrace.CURRENT.set(self.trace)
        if self.slot.again:
            self.trace.root = self.slot.root
        if self.model is not None:
            with contextlib.suppress(Exception):
                fixed = await asyncio.to_thread(self.decided)
                self.trace.route = {k: v for k, v in fixed.items() if k != "trace"}
                self.trace.decided(self.model, fixed.get("tier") or "")
        self.trace.touch(now=True)
        # In Balanced, the router's decision is started first, before anything else the
        # turn does, and waited for by the brain only once its memory look-ups are
        # under way too (`Brain.run_turn`): the two run side by side, and neither
        # waits for the other (`rouh/modelrouter.py`).
        model = self.model if self.model is not None else \
            asyncio.ensure_future(self.routed(user_content))
        try:
            if person:
                signups.heard(self.chat, user_content)
                if not self.slot.again:
                    # Asking the last thing again, or saying it was wrong, is how a
                    # call to a model is found wanting (`rouh/modeloutcomes.py`).
                    with contextlib.suppress(Exception):
                        await asyncio.to_thread(modeloutcomes.heard, self.chat, user_content)
        except BaseException:
            # Stopped before the brain took the decision over: nothing waits for it.
            if asyncio.isfuture(model):
                model.cancel()
            raise
        finally:
            self.heard_done.set()
        # And where a tool that draws a picture leaves it, for the end of the
        # turn to write down (`imaging.SHOWN`), the same way.
        imaging.SHOWN.set(self.shown)
        # Written down before the turn and cleared in the `finally` below,
        # however it ends. The only way a row survives is the process going
        # away mid-turn, and that is the case it exists for: `startup` turns
        # what is left here into a sentence in the transcript rather than
        # leaving the person with a question and no reply, ever (memory.py).
        memory.begin_turn(self.chat, user_content, note=self.note)
        saving = ""
        # How the turn ended, for its record (`rouh/turnrecords.py`).
        ended, failure = "", ""
        try:
            if self.slot.again:
                # Said before a word of the new answer is written, because the
                # page has to take the old answer down and point the new one at
                # the place it came out of. Every tab in the thread hears it:
                # the question was changed for the conversation, not for one
                # screen.
                await self.emit({"type": "retry", "root": self.slot.root,
                                 "version": self.slot.version,
                                 "text": self.asked})
            await self.say_state("thinking")

            async def on_sentence(sentence: str) -> None:
                nonlocal first_word
                if first_word is None:
                    first_word = time.monotonic()
                    if self.trace is not None:
                        self.trace.spoken()
                if self.speak and queue is not None:
                    # A task's number is said as its name (`searching.spoken`).
                    try:
                        sentence = await asyncio.to_thread(searching.spoken, sentence)
                    except Exception:
                        log.exception("could not say the task numbers in a sentence by name")
                    await queue.put(sentence)

            await brain.run_turn(
                self.chat,
                user_content,
                self.emit,
                on_sentence if self.speak else None,
                model=model,
                turn_id=self.turn_id,
                stop=stop,
                answer_now=answer_now,
                # Their words stop being pending the moment they are written
                # down, so a question that has been answered is never asked
                # again as part of the next one.
                taken=self.took_their_words,
                slot=self.slot,
                note=self.note,
                steer=self.take_waiting,
                heard=self.heard,
            )
            self.answered = True
            ended = "stopped" if self.was_stopped() else "finished"
            if ended == "finished" and person:
                # Maybe a blind comparison of this answer, once it is shown and only with
                # the opt-in on: in the background, never in the answer's way
                # (`rouh/modelvotes.py`).
                with contextlib.suppress(Exception):
                    from . import modelvotes
                    from .tenancy import speaker

                    root, chat = self.slot.root, self.chat
                    modelvotes.after_turn(
                        chat, self.turn_id, root, speaker(), chatkinds.use_for(chat), self.asked,
                        lambda: memory.history(chat, modelvotes.HISTORY, before=root),
                        lambda message: Pictures.to_chat(chat, message))
            # What follows the answer, until the turn is over (`turntrace`).
            saving = self.trace.start("step", "Saving the answer")
        except turnmarks.Unfinished as unfinished:
            ended = "stopped" if self.was_stopped() else "unfinished"
            if self.was_stopped():
                # Stop, pressed in the moment the model was deciding. There is
                # nothing to stop by then - nothing was said, shown or stored -
                # but what they had said is dropped rather than answered
                # twenty seconds later by a clock nobody can see.
                self.took_their_words()
            elif self.asked_by is not None:
                await self.asked_by.not_finished_yet(unfinished)
        except asyncio.CancelledError:
            # Stopped, or talked over and replaced by the next question.
            ended = "stopped" if self.was_stopped() else "replaced"
            raise
        except Exception as exc:
            log.exception("turn failed")
            ended, failure = "failed", f"{type(exc).__name__}: {exc}"
            from . import providerkeys

            if not await asyncio.to_thread(providerkeys.chats_can_answer):
                # No key for any provider: said plainly, with where to add one, and kept on
                # the screen until closed (a new Rouh's first run, 24 October 2026).
                # Since 22 November 2026 (review 51) the page shows it as the chat's own plain note
                # with one button, not as a red notice (`chat_setup`, PROTOCOL.md).
                setup = await asyncio.to_thread(providerkeys.chat_setup)
                # And the Guide's lessons about what they asked (`rouh/first_help.py`, guide_answers).
                if setup is not None:
                    from . import first_help
                    from .tenancy import speaker

                    with contextlib.suppress(Exception):
                        guide = await asyncio.to_thread(first_help.guide_for, self.asked, speaker())
                        if guide:
                            setup = dict(setup, guide=guide)
                await self.emit({"type": "error", "message": providerkeys.where_to_add_a_key(),
                                 "fatal": False, "lasting": True, "chat_setup": setup})
            else:
                # Plain words, never the exception's own (task 232, R3); the log above keeps those.
                from . import plain_failure

                from . import error_details

                await self.emit({"type": "error", "fatal": False,
                                 "message": plain_failure.words(str(exc)[:600], who="Rouh"),
                                 "details": error_details.of(exc, service="Rouh", where="chat answer")})
        finally:
            # A turn that ended before the brain took the router's decision over.
            if asyncio.isfuture(model) and not model.done():
                model.cancel()
            # The model is done, so a message sent from here on is the next
            # question rather than something this turn can still read.
            self.steerable = False
            with contextlib.suppress(Exception):
                memory.end_turn(self.chat)
            # The pictures the turn drew, after the last of its own rows and
            # in the same exchange, so they go wherever it goes: taken down by
            # a retry with the rest of the answer, and back with it. Before
            # the turn is off the register, so nothing else can be written in
            # this chat in between.
            if self.shown and self.slot.root is not None:
                try:
                    memory.add_message(self.chat, "assistant", list(self.shown),
                                       root=self.slot.root, version=self.slot.version)
                except Exception:
                    log.exception("the pictures a turn drew could not be written down")
            # What the person sent while it ran and the model never got to: the
            # next turn, straight away. Only from the turn still on the
            # register: one that was replaced has handed its queue to the turn
            # that replaced it (`Turns.start`).
            if self.waiting and self.is_the_current_one():
                try:
                    await self.follow_on()
                except Exception:
                    log.exception("what was sent during a turn could not be answered")
            if saving and self.trace is not None:
                self.trace.end(saving)
            if self.speak and queue is not None:
                await queue.put(None)  # tell the voice there is nothing more
                if self.tts_task:
                    speaking = (self.trace.start("step", "Speaking")
                                if self.trace is not None and not self.tts_task.done() else "")
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await self.tts_task
                    if speaking:
                        self.trace.end(speaking)
            if self.trace is not None:
                self.trace.finish(ended or "failed", failure)
            # The flag is dropped last. Until this line a stop can still land on
            # this turn and be read by the voice; after it, the number belongs
            # to nothing and a late press finds nothing to stop, which is the
            # answer it should get.
            stopping.stops.end(self.chat, self.turn_id)
            # Read before it is taken off the register, because that is the
            # question `turn_is_over` answers with: a turn that is still its
            # thread's own ends with "idle", and one that was replaced says so
            # by number instead.
            was_the_current_one = self.is_the_current_one()
            Turns.forget(self)
            # And the thread's tabs are told, whatever became of this turn. See
            # `turn_is_over`: the guard that used to be here announced only the
            # turns that ended tidily.
            with contextlib.suppress(Exception):
                await self.turn_is_over(was_the_current_one)
            # "never" would be wrong when spoken replies are simply switched
            # off, and this line exists to be trusted at a glance.
            if not self.speak:
                spoken_at = "voice off"
            elif first_word:
                spoken_at = f"{first_word - started:.1f}s"
            else:
                spoken_at = "never - nothing was said aloud"
            log.info(
                "turn %s finished: %.1fs total, first words at %s",
                self.turn_id, time.monotonic() - started, spoken_at,
            )
            # How long the answer took and whether it came, whose turn it was
            # (`rouh/events.py`): the person's, or a note of Rouh's software.
            events.emit("turn.finished", actor="person" if person else "rouh",
                        source=("telegram" if telegram_chat.FROM_PHONE.get() is not None
                                else "web" if self.asked_by is not None else "server"),
                        chat_id=self.chat, object_type="chat", object_id=self.chat, owner=True,
                        duration_ms=(time.monotonic() - started) * 1000,
                        props={"ok": bool(self.answered), "spoken": bool(self.speak),
                               "first_word_ms": (int((first_word - started) * 1000)
                                                 if first_word else None)})
            # And what the exchange looks like now it has been answered: one
            # more try behind it than it had, which is what the counter under
            # the message says.
            if self.slot.root is not None:
                with contextlib.suppress(Exception):
                    await self.say_exchange()
            # An exchange answered again is a branch of the conversation from it:
            # every tab in the chat is shown the branch it is on now, what came
            # after the old answer gone with it and every card as this branch has
            # it (`branch_redraw`). Only once the question was written: a try
            # stopped before that changed nothing.
            if self.slot.again and self.slot.root is not None:
                changed = memory.took_branch(self.chat, self.slot.root)
                if changed:
                    with contextlib.suppress(Exception):
                        await branch_redraw(self.chat, self.slot.root, changed)
            # Everything it took, kept for good, and kept again with whatever arrives
            # after it (`rouh/turnrecords.py`).
            if self.trace is not None:
                self.trace.keep = self._keep_trace
                await self._record()
            # An answer that landed in a thread the person is not looking at
            # leaves a quiet mark on that thread in the rail, and nothing else:
            # it is not spoken, and it does not take the view back. They
            # asked, they walked off, and this is how they find out it came
            # (`memory.mark_unread`). The list goes out below.
            if self.answered and not any(tab.session_id == self.chat
                                         for tab in open_tabs()):
                with contextlib.suppress(Exception):
                    memory.mark_unread(self.chat)
            # The question and its answer are both stored by now, which is the
            # first moment this chat can be named from what it is about. It is
            # tried again after the next turn if it did not work, so a chat that
            # is still untitled a couple of turns in gets another go.
            after_a_turn(self.chat)
            # Their reply to it, drafted while they read (`rouh/chief_drafter.py`): in the background, and only where
            # nothing they sent meanwhile is being answered already. Never for somebody else's mail, a heartbeat's
            # chat, or in front of an audience.
            from .demo import STAGE

            if ended == "finished" and not Turns.busy(self.chat) and not chatkinds.of_case() \
                    and not chatkinds.of_heartbeat(self.chat) and not STAGE.get():
                chief_drafter.Desk.answered_soon(self.chat, note=self.note)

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

    async def routed(self, user_content) -> str:
        """Pick this turn's tier on Auto, once, before it starts: a model reads the
        message with what came before it (`rouh/modelrouter.py`). The turn keeps
        that model through every tool loop. Written down with the turn's call."""
        from .runtime import memory
        from . import modelrouter

        def before() -> list:
            try:
                return modelrouter.history_of(memory.history(self.chat, 8))
            except Exception:
                return []

        org = modeldefaults.org_now()
        trace = self.trace
        lane = {}

        def asking(router: str) -> None:
            # The router's bar starts the moment the Decisions API is asked (`turntrace`).
            if trace is not None:
                lane["id"] = trace.start("router", "Choosing the model", model=router)

        # Everything it reads, on its own threads and side by side, so it is never
        # behind the memory look-ups started beside it (`modelrouter.off`).
        self.route = await modelrouter.decide(self.chat, user_content, modelrouter.off(before),
                                              turn_id=self.turn_id, org_id=org, cfg=config,
                                              on_start=asking)
        self.model = self.route.model
        if trace is not None:
            d = self.route
            if lane.get("id"):
                trace.end(lane["id"], turntrace.DONE if d.ok else turntrace.FAILED,
                          pick=d.tier, pick_name=modeldefaults.TIER_NAMES.get(d.tier, d.tier),
                          picked=d.model, picked_name=model_name(d.model), easy=d.easy, bar=d.bar,
                          tokens_in=d.tokens_in or None, cost=d.cost, outcome=d.outcome,
                          error=d.error or None, result=d.reason or None)
            # Said the moment it is decided, with the person's message, never only once the
            # question is written (23 October 2026: the line came after the answer).
            trace.route = modelrouter.timeline(d, self.started_at, chat=self.chat_choice)
            trace.decided(d.model, d.tier)
            trace.touch(now=True)
        # Written after what the person said was weighed against the call before
        # it (`modeloutcomes.heard`), which would otherwise find this one.
        await self.heard_done.wait()
        await modelrouter.off(modeloutcomes.note_route, self.turn_id, session_id=self.chat,
                              use=chatkinds.use_for(self.chat), org_id=org, decision=self.route)
        # The turn goes on with its model now; the "Model decision" line under its
        # answer is kept and said beside it, not in front of it.
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(self._say_route())
        return self.model

    async def _say_route(self) -> None:
        """Keep how the model was decided with the turn, and say it again if the
        question was written while the router was still reading."""
        from .runtime import memory
        from . import modelrouter

        with contextlib.suppress(Exception):
            await modelrouter.off(memory.note_route, self.turn_id, self.chat, self.decided(),
                                  self.slot.root)
        if self.slot.root is not None and self.question_written:
            await self.say_exchange()

    async def _keep_trace(self) -> None:
        """The finished turn's model decision and record kept again, with what arrived after it ended."""
        from .runtime import memory
        from . import modelrouter

        if self.slot.root is not None:
            with contextlib.suppress(Exception):
                await modelrouter.off(memory.note_route, self.turn_id, self.chat, self.decided(),
                                      self.slot.root)
        await self._record()

    async def _record(self) -> None:
        """This turn's record, whole: its timeline, its times, its answer and what it cost
        (`rouh/turnrecords.py`). Never worth a failure of the turn."""
        from . import modelrouter, turnrecords

        trace = self.trace
        if trace is None:
            return
        try:
            kept = trace.kept()
            route = kept.get("route") or {}
            facts = {
                "turn_id": self.turn_id, "session_id": self.chat, "message_id": self.message_id,
                "root": self.slot.root, "version": self.slot.version, "note": bool(self.note),
                "heard": self.heard or "", "started_at": self.started_at,
                "ended_at": trace.started_at + kept["elapsed_ms"] / 1000, "total_ms": kept["elapsed_ms"],
                "status": kept.get("outcome") or "", "error": kept.get("error") or "",
                "tier": kept.get("tier") or route.get("tier") or "", "model": kept.get("model") or "",
                "mode": route.get("mode") or "", "trace": kept,
            }
            facts["user_id"], facts["org_id"] = _whose_turn()
            await modelrouter.off(turnrecords.save, facts)
        except Exception:
            log.exception("the record of turn %s could not be kept", self.turn_id)

    def decided(self) -> dict:
        """How this turn's model was decided, as the "Model decision" line under its
        answer draws it (`modelrouter.timeline`): the router's steps on Auto, or the
        chat's own fixed tier."""
        from . import modelrouter

        # The timeline itself is the turn's record's (`rouh/turnrecords.py`), not this line's.
        more = {"version": self.slot.version}
        if self.route is not None:
            return dict(modelrouter.timeline(self.route, self.started_at, chat=self.chat_choice), **more)
        if self.picked_tier:
            return dict(modelrouter.timeline(None, self.started_at, tier=self.picked_tier,
                                             model=self.model or "", chosen=True), **more)
        if self.chat_choice in chatkinds.CHOICE_TIER:
            # The chat is set to Cheap or Smart: its tier, and no router at all.
            return dict(modelrouter.timeline(None, self.started_at,
                                             tier=chatkinds.CHOICE_TIER[self.chat_choice],
                                             model=self.model or "", chat=self.chat_choice), **more)
        mode = ""
        try:
            use = chatkinds.use_for(self.chat)
            now = modeldefaults.Now(modeldefaults.org_now(), config)
            tier = now.kind(use)
            if modelstandard.routed(use, now.doc) and use not in now.locked:
                mode = now.mode
        except Exception:
            tier = ""
        if tier == modeldefaults.AUTO:
            # In Balanced, and not routed yet: the line waits for the router.
            return {}
        return dict(modelrouter.timeline(None, self.started_at, tier=tier, model=self.model or "",
                                         mode=mode), **more)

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

    async def cancel(self) -> None:
        """End this turn where it stands, because something replaced it.

        An answer still being written is an answer to a question the person had
        not finished asking, so what the model wrote of it is taken back and
        what they say next joins the question instead. A finished answer that
        happens still to be being spoken is left alone: it was written for the
        whole of what they said, and the turn that wrote it is already over by
        the time it is heard.
        """
        from .runtime import memory

        with contextlib.suppress(Exception):
            memory.drop_what_was_written(self.chat, self.started_at)
        Turns.forget(self)
        for task in (self.task, self.tts_task):
            if task and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self.state = "idle"
        own_state()
        # Said again here rather than trusted to the cancelled task. It costs
        # one small message, and the page acts on the second copy of it exactly
        # as it acts on the first, which is not at all.
        with contextlib.suppress(Exception):
            await self.emit({"type": "turn_end"})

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


class Turns:
    """Every turn being answered right now, by the thread it belongs to.

    One per thread: a second question asked in the same thread is the person
    talking over their own answer, and it replaces the turn that was running.
    Two different threads can be answered at once, which is the whole point -
    ask something, walk away to another thread, ask something there, and both
    answers land where they were asked.
    """

    running: dict[str, "Turn"] = {}
    #: The last turn of each thread, running or over. What "is this thread
    #: busy" is asked of is `running`; this is for the caller that wants the
    #: turn itself - to wait for it, or to read what it was - a moment after it
    #: has ended.
    latest: dict[str, "Turn"] = {}
    _last = 0

    @classmethod
    def of(cls, chat: str) -> "Turn | None":
        """The turn running in this thread, or None."""
        return cls.running.get(chat)

    @classmethod
    def busy(cls, chat: str) -> bool:
        return cls.of(chat) is not None

    @classmethod
    def anything_running(cls) -> bool:
        return bool(cls.running)

    @classmethod
    def forget(cls, turn: "Turn") -> None:
        """Take a turn off the register, if it is still the one on it."""
        if cls.running.get(turn.chat) is turn:
            cls.running.pop(turn.chat, None)

    @classmethod
    async def cancel(cls, chat: str) -> bool:
        """End the turn running in this thread, because something replaced it.

        Called for the two things that are allowed to: the next question in the
        same thread, and a deliberate interruption. Never for anything the
        person did with the screen.
        """
        turn = cls.running.get(chat)
        if turn is None:
            return False
        await turn.cancel()
        return True

    @classmethod
    async def start(cls, chat: str, user_content, *, asked_by: "Session | None",
                    speak: bool, answer_now: bool = False,
                    slot: "memory_mod.Slot | None" = None,
                    note: bool = False, also=None,
                    follows: "Turn | None" = None, heard: str = "",
                    tier: str = "", person: bool = False, theirs: str = "") -> "Turn":
        """Every turn starts here, so a deploy about to restart Rouh holds new ones back here
        (`rouh/answers_now.py`): the turn waits, and what the person asked on a screen is
        kept on disk too, so a restart that comes first does not lose it. A turn that carries
        on the one before it (`follows`) is part of that answer and is never held."""
        from . import answers_now

        starting = answers_now.enter("starting", chat)
        if not starting and follows is None:
            keep = None
            if asked_by is not None and telegram_chat.FROM_PHONE.get() is None and slot is None:
                keep = answers_now.person_turn(chat, user_content, note=note,
                                               heard=heard or thoughts.HOW.get() or "",
                                               who=getattr(asked_by, "me", None))
            while not starting:
                await answers_now.admit("chat", chat, keep=keep)
                keep = None
                starting = answers_now.enter("starting", chat)
        try:
            return await cls._start(chat, user_content, asked_by=asked_by, speak=speak,
                                    answer_now=answer_now, slot=slot, note=note, also=also,
                                    follows=follows, heard=heard, tier=tier, person=person,
                                    theirs=theirs)
        finally:
            answers_now.end(starting)

    @classmethod
    async def _start(cls, chat: str, user_content, *, asked_by: "Session | None",
                     speak: bool, answer_now: bool = False,
                     slot: "memory_mod.Slot | None" = None,
                     note: bool = False, also=None,
                     follows: "Turn | None" = None, heard: str = "",
                     tier: str = "", person: bool = False, theirs: str = "") -> "Turn":
        """Answer this, in this thread, and hand the turn back.

        The thread may be a draft - a task opened, or New chat pressed, with
        nothing said in it yet - and this is the moment it stops being one: the
        chat is written under the id the page already has, owned by what it
        was for, and every tab is told there is a chat, and who holds it now.

        Who answers is the thread's to say and nobody else's: its tier's model,
        General's or every other chat's (`chatkinds.model_for`). Whichever tab asked, and whatever woke it - a
        job's report, an email, a press on a card - the same chat is answered
        by the same model.

        `heard` is how the person's words came (`rouh/replymode.py`); left
        empty, it is read off `thoughts.HOW`, which the doorway set.

        `note` is `user_content` being a note of Rouh's own software rather
        than the person's words (`Turn.note`). `also` is given every message
        the turn sends (`Turn.also`).

        `tier` is a tier the person picked for this one answer (Cheaper, Daily
        or Best beside the "Model decision" line, Petar, 21 October 2026): the
        chat's use on that tier answers, with no router, whatever the chat is on.

        Whatever the person sent while the turn being replaced was running,
        and it never read, is carried into this one and read at its first step
        (`Turn.waiting`). `follows` is the turn whose model has just finished
        with messages still waiting (`Turn.follow_on`): it is not cancelled,
        because it is ending by itself, and the first of its messages is this
        turn's question, whatever `user_content` was handed in.
        """
        from .runtime import announce_chats, announce_objects

        made = await asyncio.to_thread(conversations.make, chat)
        # A chat on Auto has no model until its turn has read the message and
        # picked a tier (`Turn.route`, `rouh/modelrouter.py`).
        tier = modelstandard.tier_id(tier) if tier else ""
        tier = tier if tier in modeldefaults.TIERS else ""
        # Cheap, Smart or Auto when the chat is set to one beside the composer, or starts on one
        # (`chatkinds.choice_now`): Smart and Cheap answer on their tier with no router, Auto always routes.
        own = "" if tier else await asyncio.to_thread(chatkinds.choice_now, chat)
        # A free chat's model is its own option, and no router is asked (`rouh/freechat.py`).
        from . import freechat

        free = await asyncio.to_thread(freechat.model_of, chat)
        if free:
            model = free
        elif tier:
            model = await asyncio.to_thread(chatkinds.tier_model, chat, tier, config)
        elif own in chatkinds.CHOICE_TIER:
            model = await asyncio.to_thread(chatkinds.tier_model, chat, chatkinds.CHOICE_TIER[own], config)
        elif own == chatkinds.AUTO:
            model = None
        else:
            routes = await asyncio.to_thread(chatkinds.routes, chat, config)
            model = None if routes else await asyncio.to_thread(chatkinds.model_for, chat, config)
        before = cls.running.get(chat)
        if follows is not None:
            if before is not follows or not follows.waiting:
                # Replaced meanwhile, and the turn that replaced it carried its
                # messages; or the model took them at its very last step.
                return follows
            cls.forget(follows)
        else:
            await cls.cancel(chat)
        # Read after the cancel and with nothing awaited from here until the
        # new turn is on the register, so a message sent in between is either
        # in this list or held by the new turn, and never by neither.
        carried: list[dict] = []
        if before is not None:
            carried, before.waiting = before.waiting, []
        question_of = None
        if follows is not None:
            question_of, carried = carried[0], carried[1:]
            user_content = question_of["content"]
        cls._last += 1
        turn = Turn(chat, cls._last, asked_by, model=model, speak=speak,
                    asked=user_content, slot=slot, note=note, also=also, heard=heard,
                    person=person, theirs=theirs)
        turn.picked_tier = tier
        turn.chat_choice = own
        turn.waiting = carried
        cls.running[chat] = turn
        cls.latest[chat] = turn
        # The turn is registered as stoppable before anything of it runs, so
        # Stop pressed in the same breath as the question still lands on it.
        stop = stopping.stops.begin(chat, turn.turn_id)
        turn.begin(user_content, answer_now, stop)
        if question_of is not None:
            # The message that was waiting is this turn's question now: the
            # page takes the mark off it and puts it under the answer it waited
            # behind (`steer_taken`).
            with contextlib.suppress(Exception):
                await turn.emit({"type": "steer_taken", "question": True, "root": None,
                                 "taken": [{"id": question_of["id"], "message_id": None,
                                            "text": question_of["text"],
                                            "attachments": question_of["files"]}]})
        # The rail says which threads are being answered, and one of them has
        # just started. Scheduled rather than awaited, and for two reasons:
        # it is a nicety that must never hold a question up, and a `start_turn`
        # that gave the loop a turn before it returned would let the whole
        # answer happen inside it.
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(announce_chats())
            if made is not None:
                # A task that had nothing under it has a chat now, which is
                # what its row in the tree and the count on its page are drawn
                # from.
                asyncio.get_running_loop().create_task(announce_objects())
        return turn


async def inboxes_hear(who, changed: dict) -> None:
    """Tell every tab of this person's that a message in their mailbox changed.

    Archived, read or unread, by a press on an inbox card or by Rouh itself -
    reading an email, archiving the conversation once a reply went - so every
    inbox card on every screen of theirs follows (`card_inbox_changed`), and
    what the card shows is what Gmail now holds.
    """
    from .runtime import Hub

    if who is None or not changed:
        return
    said = {"type": "card_inbox_changed", **changed}
    for tab in list(Hub.sockets):
        me = getattr(tab, "me", None)
        if tab.closed or me is None or (me.user_id, me.org_id) != (who.user_id, who.org_id):
            continue
        await tab.emit(said)


async def tell_thread(chat: str, note: str, *, pressed_in: "Session | None" = None) -> None:
    """Tell a thread what the person just did on a card, as a note of Rouh's own.

    A press on a card that did something outside Rouh - saved a contact, sent
    an email - is put to the thread the card was drawn in, so the assistant
    says it is done and knows not to do it a second time. That is a turn of
    its own, answered now, and it stands down whatever was being said there,
    because the person has just done the thing it was about. An inbox card's
    archive or mark is not one of these: it is written down without a turn
    (`InboxNotes`).

    Written down as a note (`Turn.note`): it is the model's to read and never
    the person's, so it is never drawn under their name. The card buttons used
    to start it as though the person had typed it, and reading the chat back
    showed "[A note from Rouh's own software...]" as something they had said,
    the very thing feedback fr_2f27e92125ba was about.

    The tab it answers into is the one that pressed, when that tab is in the
    thread, and otherwise the newest tab that is; with none, it is answered in
    silence, there to read when they come back.
    """
    from .runtime import Hub, memory, voice

    if not note or not chat or memory.chat(chat) is None:
        return
    here = [s for s in list(Hub.sockets) if not s.closed and s.session_id == chat]
    tab = pressed_in if pressed_in in here else (
        max(here, key=lambda s: getattr(s, "opened_at", 0.0)) if here else None)
    await Turns.start(chat, f"{turnmarks.NOTE} {note}]", asked_by=tab,
                      speak=bool(tab is not None and tab.voice_replies and voice.ready),
                      answer_now=True, note=True)


class InboxNotes:
    """What the person did on an inbox card, written into its thread.

    Most of what the card does is written down without a word. Archiving,
    putting back, marking read or unread - anything that only moves a message
    in the mailbox - used to start a turn that said it back out loud, and Petar
    did not want that (25 September 2026): the card already shows it, and a
    sentence about every press talks over the person going down their inbox. So those are kept as a note of Rouh's own in
    the conversation and nothing else: no turn, nothing spoken, nothing drawn.
    The next turn reads the note with the rest of the history, which is how
    Rouh still knows what was archived when it is asked, and knows not to do
    it a second time.

    A person going down their inbox archives one message after another, a
    second or two apart, so the presses in a thread are gathered into one note
    once they stop for a moment (`WAIT`). The note is never written in the
    middle of a turn in that thread: a row put between a tool call and its
    result breaks the conversation for every turn after it
    (`memory.repair_history`), so it waits for the turn to end.

    A send is the one that is still answered (`inbox.Answer.turn`): it is told
    at once as a turn of its own, and Rouh says in a sentence what went, as the
    draft card's Send does. Whatever was waiting to be written down is written
    first, so the thread holds everything in the order it happened.
    """

    #: How long after the last press the note is written.
    WAIT = 4.0

    pending: dict[str, list[str]] = {}
    #: When the first of the waiting presses in each thread was made.
    since: dict[str, float] = {}
    timers: dict[str, asyncio.TimerHandle] = {}
    #: The notes on their way, held so none is collected half told.
    telling: set[asyncio.Task] = set()

    @classmethod
    def add(cls, chat: str, line: str, *, pressed_in: "Session | None" = None,
            turn: bool = False) -> None:
        if not chat or not line:
            return
        waiting = cls.timers.pop(chat, None)
        if waiting is not None:
            waiting.cancel()
        if turn:
            cls._run(cls._told(chat, line, pressed_in, cls._take(chat)))
            return
        cls.pending.setdefault(chat, []).append(line)
        cls.since.setdefault(chat, time.time())
        cls.timers[chat] = asyncio.get_running_loop().call_later(
            cls.WAIT, lambda: cls._run(cls._written(chat, cls._take(chat))))

    @classmethod
    def _take(cls, chat: str) -> tuple[list[str], float]:
        """The presses waiting in this thread, and when the first was made."""
        cls.timers.pop(chat, None)
        return cls.pending.pop(chat, []), cls.since.pop(chat, 0.0)

    @classmethod
    def _run(cls, work) -> None:
        task = asyncio.get_running_loop().create_task(work)
        cls.telling.add(task)
        task.add_done_callback(cls.telling.discard)

    @classmethod
    async def _written(cls, chat: str, waiting: tuple[list[str], float]) -> None:
        """Write the presses into the thread as a note, and start nothing."""
        from .runtime import memory

        lines, at = waiting
        if not lines:
            return
        while (running := Turns.of(chat)) is not None and running.task is not None:
            await asyncio.wait({running.task})
        # Nothing is awaited from here to the write, so no turn can start in
        # this thread in between and the note lands between two turns. The
        # chat is asked after the wait: one deleted meanwhile is not made again.
        if memory.chat(chat) is None:
            return
        note = (f"{turnmarks.NOTE} at {clock.stamp(at or time.time())} the person used "
                "the inbox card on the screen, and this was done in their mailbox: "
                + "; then ".join(lines)
                + ". Nothing was said about it, because the card already shows it and "
                "the person does not want it confirmed. This is here so you know it was "
                "done if it comes up. Do not answer this note or bring it up, and do not "
                "do any of it again.]")
        memory.add_message(chat, "user", note, note=True)

    @classmethod
    async def _told(cls, chat: str, line: str, tab: "Session | None",
                    waiting: tuple[list[str], float]) -> None:
        """A send: what was waiting written down first, then a turn about it."""
        if waiting[0]:
            # The send's own turn stands down whatever is running here anyway
            # (`Turns.start`), and doing it first is what lets what was
            # pressed before it go in ahead of it.
            await Turns.cancel(chat)
            await cls._written(chat, waiting)
        note = ("the person used the inbox card on the screen rather than asking out "
                "loud, and Rouh did this in their mailbox: " + line
                + ". Say in one short sentence what was done. Do not do any of it again.")
        await tell_thread(chat, note, pressed_in=tab)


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
