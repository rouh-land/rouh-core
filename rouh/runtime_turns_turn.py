"""A turn itself (`Turn`): what it holds, what was sent while it runs, its start and its cancel.

The answer it writes is `rouh/runtime_turns_answer.py` and what it says to the screens and aloud is
`rouh/runtime_turns_words.py`, each a part of the one class here. Every turn running now, and the one way to
start one, is `rouh/runtime_turns_queue.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its voice, its memory - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from typing import TYPE_CHECKING

from . import attachments, memory as memory_mod, replymode, stopping, telegram_chat, thoughts, turntrace, uploads
from .runtime_turns_answer import TurnAnswer
from .runtime_turns_queue import Turns
from .runtime_turns_words import own_state, TurnWords

if TYPE_CHECKING:
    from .runtime import Session


class Turn(TurnAnswer, TurnWords):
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
        #: The lines at the end of those words that are held back from the reply as a plan (`rouh/plan_lines.py`),
        #: and whether words came since the last step.
        self.held: list[str] = []
        self.worded = False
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

    # --- what was sent while it runs ---------------------------------------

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
