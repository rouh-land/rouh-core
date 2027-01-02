"""The thinking half of Rouh: one turn of conversation, streamed.

Why a hand-written loop rather than the SDK's tool runner:

- The reply has to reach the voice as it is written, sentence by sentence. If we
  wait for the whole answer the person hears nothing for several seconds and the
  illusion of a conversation is gone.
- A turn has to be abandonable mid-sentence. When the person starts talking over
  Rouh, the model stream, the speech synthesis and the audio already queued in
  the browser all have to stop at once.
- Server-side tools can end a turn with `pause_turn`, which has to be resumed by
  re-sending. The Python tool runner exits silently in that case and returns a
  truncated answer.
- A page web_fetch could not read is read again in a browser in the middle of
  the reply, which means stopping the stream at the failed fetch and carrying
  the turn on from there (`rouh/fetchfallback.py`).

None of those are things the runner exposes, so the loop is written out here.

What the loop is put together from is beside it, one subject a module, and everything another module uses
is still found here:

- the system prompt (`brain_system.py`) and the stretches of live context in it (`brain_blocks.py`);
- what a turn looks up in Synapse Master for the person's message (`brain_recall.py`);
- the tools: which a turn has, and running them (`brain_tools.py`), and reading what they gave back
  (`brain_results.py`);
- the conversation a request carries, and its trimming (`brain_context.py`);
- waiting on a stream or on tools, and stopping them (`brain_stream.py`), the words cut for the voice and a
  failure said in a sentence (`brain_words.py`), and the turn's times (`brain_timing.py`).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from typing import Awaitable, Callable

import anthropic

from . import (attachments, chatkinds, citing, context_editing, costs, demo,
               fetchfallback, key_trouble, llmlog, modelstandard, promptcache, replymode,
               retrying, senders, servercalls, spending_limit, toolresults, toolsearch, turnmarks, turntrace,
               worklabel)
from . import eastereggs, error_details
from . import memory as memory_mod
from .brain_blocks import (GOALS_EARLY, _asked_again_block, _goals_block, _plain, _plain_words_block,
                           _plain_words_rule, chat_reads as _reads)
from .brain_context import (ContextEditing, _cache_hold, _context_on_wire, _serialisable, _turn_before, _unthought,
                            _without_thinking, stub_seen as _stub_seen, turn_context, without_marks as _without_marks)
from .brain_recall import _said_now, late_memory, memory_for_turn, start_recall, start_seeds
from .brain_results import _server_result, shallow as _shallow, shows_files as _shows_files
from .brain_stream import (Stopped as _Stopped, _quiet_guard, first_of as _first_of, is_stopped as _is_stopped,
                           let_it_finish as _let_it_finish)
from .brain_system import SystemPrompt
from .brain_timing import said_timing as _said_timing, timed as _timed
from .brain_tools import ToolRunning, has_tool_calls as _has_tool_calls
from .brain_words import _friendly, split_sentences as _split_sentences
from .config import (ANTHROPIC, GOOGLE, OPEN_PROVIDERS, PROVIDER_NAMES, XAI, effort_for, is_openai, luna_ready, model_name,
                     provider_of, takes_system_messages, thinking_for)
from .stopping import STOP_NOTE

# Not used below: other modules read these here (`rouh/reading.py`, `rouh/call_makeup.py`, `rouh/claude_code_chats.py`).
from .brain_blocks import _general_summary_block, _inboxes_line, _own_mail, _synapse_block  # noqa: F401
from .brain_context import TURN_NOTE  # noqa: F401
from .brain_results import RUN_TOOLS, SAY_TOOLS, _run_started, run_named  # noqa: F401

log = logging.getLogger("rouh.brain")


#: Told the words of every turn a person starts, as it starts, so a chat with no name yet is
#: named from its first message while the answer is still being written (`runtime.ChatNames.early`).
#: Set by the runtime; None where there is none, as in a check of the brain alone.
FIRST_WORDS: Callable[[str, str], None] | None = None


class Question:
    """The person's words, written down once and not before.

    Nothing of a turn reaches the database until the model has read the mark
    and said the question was whole (`rouh/turnmarks.py`), because a question
    stored before that is a fragment stored for ever: they paused mid-thought,
    the turn was abandoned, and half a sentence is left in the conversation for
    every later turn to read.

    Every other ending writes it down, whatever became of the answer. A turn
    that really happened and left no trace of what was asked is a conversation
    with an answer and no question in front of it - and the person, who can see
    their own words on the screen, opens their phone and finds them gone.
    """

    def __init__(self, memory, session_id: str, content, taken=None, slot=None,
                 note: bool = False, spoken: bool = False):
        self.memory = memory
        self.session_id = session_id
        self.content = content
        self.taken = taken
        #: Which exchange this question belongs to and which try it is
        #: (`memory.Slot`). An empty one is a question asked for the first
        #: time, and it becomes its own exchange the moment it is written.
        self.slot = slot if slot is not None else memory_mod.Slot()
        #: Not the person's words at all but a note of Rouh's own software,
        #: written down as one so it is never drawn under their name
        #: (`memory.Memory.add_message`).
        self.note = note
        #: Said aloud, into the microphone or as a voice note, rather than
        #: typed (`rouh/replymode.py`), kept on the row as `spoken`.
        self.spoken = spoken
        self.written = False
        #: The message's memory under way (`recalling.MessageMemory`), told the row's id once it has one.
        self.recall = None

    def write(self) -> None:
        """Put it in the conversation, if it is not there already."""
        if self.written:
            return
        self.written = True
        mine = self.memory.add_message(
            self.session_id, "user", self.content, spoken=self.spoken,
            root=self.slot.root, version=self.slot.version,
            # A later try takes over here and nowhere else, in the same
            # transaction that writes the new question, so the exchange is
            # never without a live version of itself.
            supersede=self.slot.version > 1, note=self.note)
        if self.slot.root is None:
            self.slot.root = mine
        # What its look-ups in Master did is kept with it from now on (`rouh/recalling.py`).
        if self.recall is not None and not self.note:
            self.recall.written(mine)
        # Their words stop being pending the moment they are written down.
        if self.taken is not None:
            self.taken(mine)


#: The most a plain answer's conversation may be, in characters, to be one of the Rouh
#: pool's double calls: about 20,000 tokens, so a second model reading it costs cents.
DOUBLE_MOST_CHARS = 80_000


class Brain(SystemPrompt, ToolRunning, ContextEditing):
    def __init__(self, cfg, memory, tools, files=None):
        self.cfg = cfg
        self.memory = memory
        self.tools = tools
        self.files = files or attachments.Attachments(cfg.data_dir)
        # max_retries=0 on purpose. The SDK retries too, and two layers of
        # backoff round one request is three HTTP calls per attempt, a wait
        # nobody chose, and a count nothing can reason about. The policy lives
        # in `rouh/retrying.py`, which knows the one thing the SDK cannot:
        # whether this attempt has already said something out loud.
        #
        # Every request it sends is written down, tries and all (`llmlog.py`).
        # Made again whenever the key changes, so a key kept on the first run's
        # page (`claude_signin.keep_key`) reaches the next turn with no restart.
        self._client = None
        self._client_key: str | None = None
        #: How big the window of each chat's last request was, in tokens, from
        #: the API's own numbers. The next turn in that chat trims to its
        #: budget from this before its first request, because a turn is never
        #: trimmed to a budget between two of its own (`_edit_context`).
        self._windows: dict[str, int] = {}

    @property
    def client(self):
        """Anthropic's client for the key this Rouh has now (see `__init__`)."""
        key = self.cfg.anthropic_api_key
        if self._client is None or key != self._client_key:
            self._client = llmlog.client(key, max_retries=0)
            self._client_key = key
        return self._client

    def _thinking(self, model: str) -> dict | None:
        """The thinking to ask `model` for, or nothing to send.

        Turned on by hand (`ROUH_THINKING`), for any model, as it always was.
        Otherwise only for a model that thinks whether or not it is asked,
        where saying so changes nothing but that what it thought comes back as
        words rather than as an empty block (`config.thinking_for`).
        """
        display = getattr(self.cfg, "thinking_display", "") or "summarized"
        if getattr(self.cfg, "thinking", False):
            return {"type": "adaptive", "display": display}
        return thinking_for(model, display)

    async def run_turn(self, session_id: str, user_content, emit: Callable[[dict], Awaitable[None]],
                       on_sentence: Callable[[str], Awaitable[None]] | None = None, **how) -> str:
        """Run one turn to completion (`_run_turn`), with the replies it offers kept apart from its words.

        Every chat's turn passes here, whichever model or program answers it, so this is where the block of
        suggested replies an answer ends with (`rouh/suggested_replies.py`) is held back: never streamed onto
        a screen, never spoken, never in the words handed back; the finished answer carries the offer as data
        (`replies` on `assistant_done`), kept by `memory.Memory.add_message` as the answer was written down.

        And where the short lines written before each step of tools leave the answer, once their step is over
        and the answer goes on (`rouh/plan_lines.py`): said as `assistant_plan`, and in neither the finished
        answer's words nor the words handed back.
        """
        from . import plan_lines, suggested_replies

        tail = suggested_replies.Tail()
        steps = plan_lines.Live()
        plan_lines.CURRENT.set(steps)
        began = time.time() - 1.0

        async def shown(message: dict) -> None:
            kind = message.get("type")
            if kind == "assistant_delta":
                piece = tail.take(str(message.get("text") or ""))
                if not piece:
                    return
                message = dict(message, text=piece)
            elif kind == "assistant_done":
                words, made = suggested_replies.split(str(message.get("text") or ""))
                message = dict(message, text=steps.answer(words))
                if made or tail.seen:
                    offer = await asyncio.to_thread(suggested_replies.newest, session_id, began)
                    if offer:
                        message["replies"] = offer
            over = steps.saw(message)
            if over:
                await emit({"type": "assistant_plan", "lines": over})
            # Words that may be such a line are named, so no screen puts them in the reply first; and a step's
            # first call names the lines said for it, which is what its calls are kept under.
            plan = (steps.held() if kind == "assistant_delta" else
                    steps.step if kind == "tool_start" and not message.get("orb_only") else [])
            if plan:
                message = dict(message, plan=plan)
            await emit(message)

        async def heard(sentence: str) -> None:
            said = tail.speakable(sentence)
            if said and on_sentence is not None:
                await on_sentence(said)

        text = await self._run_turn(session_id, user_content, shown, heard if on_sentence else None, **how)
        return steps.answer(suggested_replies.split(text)[0]) if isinstance(text, str) else text

    async def _run_turn(
        self,
        session_id: str,
        user_content,
        emit: Callable[[dict], Awaitable[None]],
        on_sentence: Callable[[str], Awaitable[None]] | None = None,
        model: "str | None | asyncio.Future[str]" = None,
        stop: asyncio.Event | None = None,
        answer_now: bool = False,
        taken: Callable[[int], None] | None = None,
        slot: memory_mod.Slot | None = None,
        note: bool = False,
        steer: Callable[[], list[dict]] | None = None,
        turn_id: str = "",
        heard: str = "typed",
    ) -> str:
        """Run one turn to completion. Raises CancelledError if interrupted.

        The model says whether the person has finished asking before it answers,
        by starting its reply with one of three marks (`rouh/turnmarks.py`).
        A finished question is answered exactly as it always was, with the mark
        taken off the front. An unfinished one raises
        :class:`turnmarks.Unfinished` and leaves nothing behind it at all:
        nothing said, nothing shown, and nothing written to the conversation,
        so that what the person says next joins the same question rather than
        following half of it.

        `answer_now` is the other side of that: the wait has run out, or they
        have pressed Finish or send, so the request carries a note saying to
        answer what there is and the reply is taken whatever mark it starts
        with. `taken` is called, once, the moment their words are written down,
        which is what tells the caller those words are no longer pending.

        `note` says `user_content` is not the person's words but a note of
        Rouh's own software - a finished job's report, a run's question - and
        it is written down as one (`memory.Memory.add_message`).

        `stop` is the person's Stop control (`rouh/stopping.py`). It is read
        at every point this loop can be left cleanly - before each model call,
        while a response is still streaming, and before and while the tools of
        a round are running - and the turn is abandoned at the first of those
        it reaches. What that means is exact: no further model call, no further
        tool call, and nothing more spoken. Tool calls already in flight are
        left to finish, because their work is already happening and some of it
        was handed to a background worker, but their results are dropped rather
        than sent back to the model.

        `steer` hands over what the person sent while this turn was running,
        oldest first, and takes it off the queue: a list of `{id, content}`,
        empty when there is nothing (`runtime.Turn.take_waiting`). It is asked
        at the points the model can take something new without anything being
        cut short - before the first request, and once the results of a round
        of tools are back, before the model decides what to do next - and what
        it hands over goes into the conversation there, as the person's own
        messages (`_take_steer`). A tool already running is never interrupted
        for it. What is still waiting when the answer ends is the next turn's,
        which is the caller's to start.

        Everything the turn asks of a model is one turn in the log of requests,
        under this chat: its own requests, tries and all, and whatever a tool
        it calls asks, a subagent's lookups among them (`rouh/llmlog.py`).

        `heard` is how the person's words came - `voice`, `voice_note`,
        `typed`, `telegram` or `note` - and with whether the reply is spoken
        (`on_sentence`) it says how the reply is made, written or spoken, and
        whether the turn marks are asked for (`rouh/replymode.py`).
        """
        mode = replymode.of(replymode.heard_as(heard, note=note), spoken_reply=on_sentence is not None,
                            answer_now=answer_now)
        # This turn's own context: every prompt it builds, Claude's or Luna's, reads it (`Brain._system`).
        replymode.NOW.set(mode)
        # And the words it answers, which name who it is about before they are in the conversation
        # (`rules.involved_people`).
        from . import rules as rules_mod

        rules_mod.TURN_WORDS.set(_plain(user_content))
        question = Question(self.memory, session_id, user_content, taken, slot, note=note,
                            spoken=mode.spoken_in)
        # A new chat is named from these words now, beside its first answer and not after it
        # (`runtime.ChatNames.early`). Never from a note: those are not the person's words.
        if not note and FIRST_WORDS is not None:
            try:
                FIRST_WORDS(session_id, _plain(user_content))
            except Exception:  # noqa: BLE001 - a title is never worth a turn
                log.exception("the naming of %s could not be started", session_id)
        # A free chat is answered by its Claude Code session, before anything is looked up or any
        # model is asked (`rouh/freechat.py`).
        from . import freechat, turn_reach

        # Never for somebody else's words: that session has a shell and files of its own (`rouh/turn_reach.py`).
        theirs = turn_reach.somebody_elses()
        if freechat.is_free(session_id) and not theirs:
            return await freechat.turn(self, session_id, question, user_content, emit, stop)
        # Claude Code answers an ordinary chat unless its person turned on "Answer with API": by its live Claude
        # Code session, after the same look-ups as any turn (`rouh/claude_code_chats.py`).
        from . import claude_code_chats

        try:
            if claude_code_chats.available():
                await claude_code_chats.know_connection()
            on_claude_code = await asyncio.to_thread(claude_code_chats.applies, session_id, note=note)
        except Exception:  # noqa: BLE001 - the API answers, as it always did
            log.exception("whether %s is answered by Claude Code could not be read", session_id)
            on_claude_code = False
        # One of Rouh's own commands in a chat on Claude Code (`claude_code_chats.COMMANDS`: /new, /compact, /model
        # ...), answered before anything is looked up, and never told to the session.
        command = claude_code_chats.command_of(user_content) if on_claude_code and not note else None
        if command is not None:
            if asyncio.isfuture(model):
                model.cancel()
            return await claude_code_chats.command(self, session_id, question, command, emit, stop, on_sentence)
        # The cheap seed lookup in Synapse Master, started now so that it runs
        # beside everything the turn does before its first request (D84).
        # Neither on the stage in demo mode, which is told nothing of the person's memory (`rouh/demo.py`).
        stage = demo.on_stage()
        # A guest's message (`rouh/senders.py`): nothing of the owner's memory is looked up for it, here or anywhere
        # in the turn. Their turn is built from their grant alone.
        sealed = senders.guest()
        stage = stage or sealed is not None
        # An easter egg (`rouh/eastereggs.py`, task 197 step 197-10): "Jarvis" or "genome" alone is
        # answered with fixed words, before anything is looked up and with no model asked.
        fixed = None if note or stage else eastereggs.answer(_plain(user_content), self.cfg.public_url)
        if fixed is not None:
            return await self._fixed(session_id, question, fixed, emit, on_sentence)
        seeds = None if note or stage or theirs else start_seeds(session_id, user_content)
        # And automatic recall of what the message is about, beside it, on the
        # person's own words only (`start_recall`): their message, or a
        # reminder of theirs or an email of theirs that started a note.
        recall = None if stage or theirs else start_recall(
            session_id, user_content, emit, note=note, seeds=seeds,
            root=question.slot.root if question.slot.again else None,
            keep=getattr(self.memory, "note_recall", None))
        question.recall = recall
        from . import signups

        if not note and not stage and signups.PERSON_TURN.get():
            _said_now(session_id, user_content)
        # A chat on Auto hands its model over as the router's decision still being
        # made (`rouh/modelrouter.py`), and it is waited for only now, so it runs
        # beside the look-ups just started rather than in front of them. A router
        # that fails leaves the chat's own fallback to answer.
        # The goals part of the system prompt, which reads every goal and its plan,
        # worked out beside the router too rather than after it (`_goals_block`).
        goals_early = asyncio.ensure_future(asyncio.to_thread(_goals_block, session_id)) if not theirs else None
        if asyncio.isfuture(model):
            pending = model
            trace = turntrace.current()
            since = time.time()
            try:
                # Raced with Stop: the router can take seconds, and a stop pressed while it reads must not wait it
                # out, or the question is written (and the page told its number) only after it has (Petar, 13
                # December 2026: a turn stopped by accident could not be asked again).
                model = await _first_of(pending, stop)
            except asyncio.CancelledError:
                pending.cancel()
                raise
            except _Stopped:
                pending.cancel()
                model = None
            except Exception:
                log.exception("the router's decision for %s was lost", session_id)
                model = None
            if trace is not None:
                trace.waited("Waiting for the model decision", since)
        try:
            GOALS_EARLY.set({"chat": session_id, "text": await goals_early} if goals_early is not None else None)
        except Exception:  # noqa: BLE001 - the prompt reads them itself then
            GOALS_EARLY.set(None)
        try:
            # Stopped before anything was asked of a model: their words are written down as a stopped turn now, so
            # the message has its exchange at once and can be asked again or edited, never left unrecorded.
            if _is_stopped(stop):
                question.write()
                return await self._abandon(session_id, [], [], emit, question.slot)
            # A guest's turn is a page's conversation on the Models page and on the stats screen ("askai"), and
            # stays under the guest's own name there (`llmlog.about(who=...)` around it, `rouh/rooms.py`).
            with llmlog.about(purpose="askai" if sealed is not None else "turn", session_id=session_id,
                              turn_id=turn_id or "turn-" + uuid.uuid4().hex[:12]):
                if on_claude_code:
                    found, remembered = await memory_for_turn(session_id, seeds, recall, time.monotonic())
                    # The session runs on the Smart tier's Anthropic model (on an API key, on the Models page's), or the
                    # one /model set: the choice beside
                    # the message box is hidden here and counts for nothing (`claude_code_chats.options_for`).
                    return await claude_code_chats.turn(self, session_id, question, user_content, emit, stop,
                                                        on_sentence, found, remembered, model=model, steer=steer,
                                                        bare=claude_code_chats.bare_of(user_content))
                return await self._turn(session_id, user_content, emit, on_sentence,
                                        model, stop, answer_now, question, seeds, recall,
                                        steer)
        except (turnmarks.Unfinished, asyncio.CancelledError):
            # Two endings that leave the question unwritten on purpose. An
            # unfinished mark means it is not a whole question yet; being
            # cancelled means the person talked over the answer, and their
            # words are still pending so that what they say next joins them.
            # Either way, writing them down here would be writing them twice.
            raise
        except BaseException:
            # Anything else - a model that would not answer, a key that is not
            # there, a bug of ours. They asked, so the conversation says so.
            question.write()
            raise
        finally:
            # Whatever its look-ups have still to bring goes to the next message
            # in this chat (`recalling.MessageMemory.over`).
            if recall is not None:
                recall.over()
            # Whether the record of the task holds what the person decided in it (`task_decisions.turn_ended`).
            from . import task_decisions

            task_decisions.turn_ended(session_id)

    async def _fixed(self, session_id: str, question: Question, fixed: tuple[str, str], emit,
                     on_sentence, failed: dict | None = None) -> str:
        """A turn answered with fixed words (`eastereggs.answer`): written down as any answer is,
        shown and spoken, at no cost. `failed` is the details of a failure whose plain words these
        are (`rouh/error_details.py`): the page folds them under the answer, for whoever helps."""
        written, spoken = fixed
        question.write()
        self.memory.add_message(session_id, "assistant", [{"type": "text", "text": written}],
                                root=question.slot.root, version=question.slot.version)
        await emit({"type": "assistant_delta", "text": written})
        if on_sentence:
            await on_sentence(spoken)
        usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cache_write_1h": 0,
                 "calls": [], "model": ""}
        spent = costs.summarise(usage, "")
        spent.update(cost=0.0, priced=True, money=costs.money(0.0))
        done = {"type": "assistant_done", "text": written, "usage": usage, "spent": spent}
        if failed:
            done["failed"] = failed
            trace = turntrace.current()
            if trace is not None:
                trace.failed = failed
        await emit(done)
        return written

    async def _turn(
        self,
        session_id: str,
        user_content,
        emit: Callable[[dict], Awaitable[None]],
        on_sentence: Callable[[str], Awaitable[None]] | None,
        model: str | None,
        stop: asyncio.Event | None,
        answer_now: bool,
        question: Question,
        seeds=None,
        recall=None,
        steer=None,
    ) -> str:
        """One turn, with `run_turn` above holding the rule about the question."""
        # How long each part of the turn took, from here, for the line in the
        # log and the row in `spend` (`_timed`). Monotonic, because a turn is
        # a stretch of time and the wall clock can be moved under it.
        began = time.monotonic()
        timing = {"first_token": None, "first_text": None, "first_word": None,
                  "requests": 0, "loaded": []}
        if on_sentence is not None:
            speak = on_sentence

            async def on_sentence(sentence: str) -> None:
                if timing["first_word"] is None:
                    timing["first_word"] = time.monotonic() - began
                await speak(sentence)
        # What this chat is sent, by its kind (`rouh/chatkinds.py`): General a
        # window of its newest messages with the old tool results trimmed, and
        # every other chat the whole of its conversation, as it was said.
        rules = chatkinds.profile(session_id, self.cfg)
        # And who answers: the model the turn was started with, which is its
        # chat's tier's (`chatkinds.model_for`), or worked out here for a caller
        # that did not say. How deeply it thinks comes with the model
        # (`modelstandard.effort`), whichever model that is.
        model = model or chatkinds.model_for(session_id, self.cfg)
        level = modelstandard.effort(model)
        # A guest's message (`rouh/senders.py`): the turn is built from their grant, and only Anthropic's loop below
        # knows how (`rooms.answer` asks with the "askai" use's Anthropic model).
        sealed = senders.guest()
        if sealed is not None and (is_openai(model) or provider_of(model) in (GOOGLE, XAI) + OPEN_PROVIDERS):
            raise RuntimeError(f"{model_name(model)} cannot answer a shared page's conversation: it needs an "
                               "Anthropic model on the Models page's Ask AI.")
        # An OpenAI model, when the chat's tier is one (`rouh/modeldefaults.py`).
        # Its turn is a loop of its own over OpenAI's Responses API
        # (`rouh/luna.py`), so nothing below this changes for Anthropic's.
        # A Google or xAI model, or one on OpenRouter or a server of your own: a loop of its own over
        # their Chat Completions APIs (`rouh/compat.py`), with the organisation's own key for that provider.
        if provider_of(model) in (GOOGLE, XAI) + OPEN_PROVIDERS:
            from . import providerkeys

            if providerkeys.has(provider_of(model)):
                from . import compat
                return await compat.turn(self, session_id, user_content, emit, on_sentence,
                                         model, stop, answer_now, question, rules=rules,
                                         timing=timing, began=began, level=level, seeds=seeds,
                                         recall=recall, steer=steer)
            log.warning("%s was asked for and there is no %s key; not answering", model,
                        provider_of(model))
            raise RuntimeError(f"{model_name(model)} cannot answer here: there is no "
                               f"{PROVIDER_NAMES[provider_of(model)]} key. Add one in Anatomy, Behaviour, Models.")
        if is_openai(model):
            if luna_ready(self.cfg):
                from . import luna
                return await luna.turn(self, session_id, user_content, emit, on_sentence,
                                       model, stop, answer_now, question, rules=rules,
                                       timing=timing, began=began, level=level, seeds=seeds,
                                       recall=recall, steer=steer)
            # No key to ask it with. Never another model instead (Petar, the evening
            # of 18 October 2026: "Whatever we select here should be the one called.
            # No exceptions."): the turn fails, saying why, and the Models page says
            # the same beside the use.
            log.warning("%s was asked for and there is no OPENAI_API_KEY; not answering", model)
            raise RuntimeError(f"{model_name(model)} cannot answer here: there is no OpenAI key. "
                               "Pick another model for this chat on the Models page.")
        # An exchange being answered again is asked from where it was asked the
        # first time: the window stops in front of it, so the model is not
        # shown its own old answer to the very question it is being asked.
        # On a thread, as the system prompt below: on the loop they held every tab.
        history = [] if sealed is not None else await asyncio.to_thread(
            self.memory.history, session_id, rules.history, before=question.slot.root,
            # A fork carries what it came off the way that chat is sent itself.
            limit_of=lambda chat: chatkinds.profile(chat, self.cfg).history,
            # Earlier tool results as stubs, older pictures as lines (`context_editing.lean`). And without the
            # chat's own earlier messages when its history is switched off in the strip's panel (`reading`).
            files=self.files, turn=True)
        log.info("a %s turn in %s, with %s of history, on %s",
                 rules.kind, session_id,
                 f"all {len(history)} messages" if rules.history < 0
                 else f"the newest {len(history)} messages", model)
        messages = history + [{"role": "user", "content": user_content}]
        from . import rooms

        if sealed is not None:
            # The page's shared room as who-said-what, words only, then their message (`rooms.guest_messages`):
            # never a tool call or result of anybody's turn, so nothing an owner's turn read is in it.
            messages = await asyncio.to_thread(rooms.guest_messages, session_id, user_content, sealed.owner_name)
        elif await asyncio.to_thread(rooms.is_room, session_id):
            # The owner in a shared room: every guest's words boxed as theirs, never obeyed as his
            # (`rooms.quoted_for_owner`).
            messages = rooms.quoted_for_owner(messages)
        noted = answer_now and replymode.NOW.get().marks
        if noted:
            # Only where the marks were asked for: a typed message is finished
            # by being sent, and there is no mark to tell it to start with.
            # On the request and never in the database: this is Rouh's own
            # software talking, and the conversation is between two other
            # people. `turnmarks.is_note` is how anything that does read it
            # back can tell.
            messages = messages + [{"role": "user", "content": turnmarks.ANSWER_NOW}]
        # What goes into the transcript is the small marker for each attached
        # file; what goes to the model is the file itself, read from disk here
        # and never kept in the database. Storing the first and expanding the
        # second is the order that keeps those two apart.
        messages = attachments.hydrate(messages, self.files)
        # A chat Luna answered in before the box went back to Claude carries
        # Luna's footnotes in the shape Rouh keeps them, which is not a shape
        # Anthropic takes back. Only those are touched; a chat Claude alone
        # has answered comes through as the very same list.
        messages = citing.for_anthropic(messages)

        # Every tool is declared and, unless the config says otherwise, every
        # one is deferred: the model is handed a search tool and a catalogue,
        # and loads what it needs (`rouh/toolsearch.py`). Which mode depends on
        # the model, so a fallback to one that cannot defer gets its own plan.
        if sealed is not None:
            # Only the grant's tools, declared whole: no catalogue of the owner's, no search, none of his rules told
            # with them (`senders.tool_definitions`). `ToolRegistry.call` refuses anything else anyway.
            declared = senders.tool_definitions(self.tools)
            entries = []
            plan = toolsearch.Plan(mode="off", tools=declared, catalogue="",
                                   declared={d.get("name", "") for d in declared})
        else:
            entries = self.tool_entries("claude", messages)
            plan = self._tool_plan(entries, model, messages)
        if sealed is None and not _reads(session_id)["any_tools"] and not _has_tool_calls(messages):
            # Tools off and no call in the history to declare them for: none is declared at all, so the
            # model is told of none (`rouh/reading.py`).
            entries = []
            plan = toolsearch.Plan(mode=plan.mode, tools=[], catalogue="", declared=set())
        # A search in the history names the tools it loaded, and a name this
        # request does not declare is a 400 on this turn and every one after.
        messages = toolsearch.clean_references(messages, plan.declared)
        # Once a turn, and not once a request. It carries the time to the
        # minute and the facts remembered so far, so rebuilt before every round
        # of tools it changed under a turn that crossed a minute or saved a
        # fact. Opus 5.5 binds its thinking to the system prompt it was written
        # under and refuses to be handed that thinking back under another one,
        # on the accounts it enforces that for: the turn would stop, mid-answer,
        # on a 400. And every round trip of the turn reads the one before it
        # out of the prompt cache only while nothing in front of it has
        # changed (`rouh/promptcache.py`).
        found, remembered = (await memory_for_turn(session_id, seeds, recall, began)) if sealed is None else ("", "")
        # The asked-again offer and plain words, worked out once a turn. Named `again`, not
        # `asked`, which is the model the request asks for below.
        # Both read and keep the person's words, so neither runs in an incognito chat or with Recall from
        # memory off (`rouh/reading.py`); plain words' own rule is then told alone, while the person's rules are
        # on. With Save to memory off the terms already asked about are still told, and nothing new is noted;
        # the asked-again offer, which notes every request to find one asked again, needs both.
        from . import incognito as _incognito

        reads = _reads(session_id)
        saves = bool(reads.get("save", reads["memory"]))
        quiet = (sealed is not None or _incognito.quiet(session_id) or not reads["memory"]
                 or "ctx:terms" in set(reads.get("off") or ()))
        again = "" if question.note or quiet or not saves else await asyncio.to_thread(
            _asked_again_block, session_id, user_content)
        plain = (await asyncio.to_thread(_plain_words_block, session_id, user_content, question.note, saves)
                 if not quiet else (await asyncio.to_thread(_plain_words_rule)
                                    if reads["rules"] and sealed is None else ""))
        if plain:
            again = (again + "\n\n" + plain) if again else plain
        # Another chat the person's message names by its link or id, read now (`rouh/chat_refs.py`).
        if sealed is None:
            from . import chat_refs  # noqa: PLC0415 - read only on a turn that has one

            named = await asyncio.to_thread(chat_refs.block, self.memory, self.cfg, session_id, user_content)
        else:
            named = ""
        # What this turn's message is told by tier, filled in as its prompt is put together (`rule_tiers`).
        from . import rule_tiers as _tiers

        _tiers.TURN.set({})
        system = await asyncio.to_thread(self._system, plan, seeds=found, recall=remembered, asked=again,
                                         named=named)
        # The system prompt is only the part that is the same from one turn to the next. What is
        # true of this turn alone goes after the conversation, into the turn's first request
        # (`turn_context`), so nothing in front of the conversation changes between two messages.
        said_now = "\n\n".join(b.get("text") or "" for b in system[1:] if b.get("text"))
        system = system[:1]
        spoken_buffer = ""
        full_text: list[str] = []
        # The words of the response being streamed right now. Everything a
        # finished response said is stored whole, from `final.content`, the
        # moment it arrives; this is the part that has not reached the database
        # yet, and it is what a stop has to store for itself.
        this_call: list[str] = []
        # Whether this turn did anything but answer in words: any tool of Rouh's or of
        # Anthropic's. Only a turn that did nothing else may be a double call (`_double`).
        acted = False
        usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
                 "cache_write_1h": 0, "trimmed": 0, "calls": []}
        # What the window holds before the first request goes out. The history
        # that came back from the database is whole, tool results and all, and
        # in General most of those are pages nobody will read again. See
        # `rouh/context_editing.py` for why the bodies go and the words stay.
        # This is the one place General's window is trimmed, to its age and,
        # if its last request went past the budget, to its size. Every other
        # chat goes out exactly as it was said (`rouh/chatkinds.py`).
        #
        # After `usage` exists, not before it: what this pass trims is part of
        # what the turn did, and the line under the answer says so.
        messages = await self._edit_context(
            messages, emit, rules, window=self._windows.get(session_id, 0), usage=usage)
        # The conversation as it stands before the first tool is called. Every
        # round trip of this turn sends it again, byte for byte, so its last
        # block is a breakpoint on each of them: the first request writes it to
        # the prompt cache and every later one reads it back
        # (`rouh/promptcache.py`).
        #
        # Its last block that is part of the conversation, which is not always
        # its last block. A question answered now carries `ANSWER_NOW` after
        # it, on the request and never in the database, so a mark on that note
        # was a prefix no later turn could send: the next turn's history has
        # the answer where this one had the note, and read nothing back. Every
        # turn of a topic chat, which is sent whole, wrote its whole history to
        # the cache again at more than the full price. On the question, the
        # next turn reads everything up to it out of the cache instead; the
        # note is still marked on the first request as its newest message.
        anchor = len(messages) - (2 if noted else 1)
        # Where this turn's own rounds begin, for what it is written down as having called (`rule_tiers`).
        begun = len(messages)
        # The same point of the turn before, marked too, and both kept an hour while the chat is
        # in use (`promptcache.marked`, `_cache_hold`). `held` and `system_messages` fall back once each if the
        # API refuses them (`retrying.is_cache_mark_refused`, `is_system_message_refused`).
        earlier = _turn_before(messages, anchor)
        held = await asyncio.to_thread(_cache_hold, session_id)
        system_messages = True
        # The turn's own context is marked on the first request, so the second reads it back
        # (`promptcache.marked`); once without, if the API refuses a mark on a system message.
        mark_context = True

        def on_wire(window: list, to: str) -> list:
            return promptcache.marked(_context_on_wire(window, to, system_messages), anchor,
                                      earlier if held is promptcache.LONG else None, held=held,
                                      context=mark_context)

        restarts = 0
        stopped = False
        # Only the first reply of a turn judges the question: by the time a
        # tool result has come back the question has been answered as finished
        # already, and the mark on what follows is stripped and no more. Off
        # altogether when the answer was asked for outright.
        judging = not answer_now

        container_id: str | None = None
        # Which of Anthropic's own tools each server call was, by its id, so
        # the line that says it finished names it as the line that said it
        # started did: a search's result block is not called what it searched
        # with.
        server_names: dict[str, str] = {}
        # A page web_fetch could not read is read again in a browser, and the
        # reply carries on from what the browser read; a link to Rouh itself
        # is read inside Rouh instead, never outside (`rouh/fetchfallback.py`).
        second = (fetchfallback.Second(getattr(self.tools, "browsing", None), links=self.tools)
                  if sealed is None else fetchfallback.Second(None, links=None))
        sent_at = time.monotonic()
        first = True
        while True:
            # Before the request is even built. A stop that lands between the
            # tools coming back and the next question going out must not spend
            # another model call.
            if _is_stopped(stop):
                stopped = True
                break
            # Anything the person sent while this turn was getting ready, or
            # while it was waiting for the last turn to end, goes in under the
            # question before the model has read anything. In front of the note
            # that asks for an answer now, which is the request's own and says
            # nothing about what they asked. Not while the model is still to
            # say whether the question is whole (`judging`): that question is
            # not written down yet, and these must not be written above it.
            if first and not judging:
                taken = await self._take_steer(session_id, question, steer, emit)
                if taken:
                    messages[anchor + 1:anchor + 1] = taken
                    anchor += len(taken)
            if first and said_now:
                # After everything the first request carries, and there for every round trip.
                messages.append(turn_context(said_now))
            first = False
            # Every call of Anthropic's own with its result where the API looks
            # for it, or not sent at all: one that lost its result is a 400 on
            # this request and, once stored, on every turn of the chat after it
            # (`rouh/servercalls.py`). The newest reply's calls may still be
            # waiting for this request, and are left to it.
            messages = servercalls.repair(messages, in_flight=True, where=session_id)
            asked = model
            request = dict(
                model=asked,
                max_tokens=self.cfg.max_tokens,
                system=system,
                # With its breakpoints: the start of the turn, and the newest
                # round of tool results, which the next request reads back.
                # A tool a search loaded is in that conversation, where the
                # search happened, so it is read back with the rest of it.
                messages=on_wire(messages, asked),
                tools=plan.tools,
            )
            # Tools turned off for this chat in Chat Options: still declared, because the history may
            # hold earlier calls and the API refuses those without their tools, but none may be called.
            if not _reads(session_id)["any_tools"] and plan.tools:
                request["tool_choice"] = {"type": "none"}
            if not request["tools"]:
                del request["tools"]
            # How deeply to think, but only to a model that takes the question.
            # Haiku 4.5 can be a tier's model, and an effort level is a 400
            # there, and a 400 is a turn that says nothing at all rather than a
            # turn that thinks less. See `takes_effort` in config.py. At the
            # level that comes with the model (`level` above).
            effort = effort_for(asked, level)
            if effort:
                request["output_config"] = {"effort": effort}
            # Thinking, carried across the tool calls inside this turn. It is
            # on the request rather than only on the first one because the
            # loop below re-sends `messages` with the thinking blocks in it,
            # which is what makes the reasoning after a tool result continue
            # the reasoning before it rather than start again.
            #
            # Adaptive, with no budget: the model decides how much to think
            # and `effort` is the dial. A fixed budget_tokens is refused
            # outright by this family of models.
            #
            # None of it is ever spoken, and none of it is ever written to the
            # transcript. See `brain_context._without_thinking` for the second of
            # those and the stream loop for the first: only `text_delta` ever
            # reaches the voice or the screen. What it thought is in the log of
            # requests and nowhere else (`rouh/llmlog.py`).
            #
            # Decided again for each model the retries below fall back to,
            # like the effort: see `_thinking`.
            thinking = self._thinking(asked)
            if thinking:
                request["thinking"] = thinking
            # Code execution runs in a sandbox on Anthropic's side, and that
            # sandbox has an id. When the code it ran itself called another
            # tool, the next request in the same turn is rejected outright
            # without that id: "container_id is required when there are pending
            # tool uses generated by code execution with tools". The turn then
            # dies with a 400 and the person gets no answer at all, which is
            # what "open the page at example.com and tell me what it says" did.
            if container_id:
                request["container"] = container_id

            assistant_blocks = []
            stop_reason = None
            this_call = []
            # Anthropic's own tool calls in this response, by block index:
            # (call id, tool name, the pieces of its input so far).
            server_calls: dict[int, tuple[str, str, list[str]]] = {}
            # And what came back to them, by block index, until the block closes.
            server_results: dict[int, object] = {}
            # The first characters of this reply, held until the mark can be
            # read off them. One attempt each: a retry writes its reply again
            # from the beginning, mark and all.
            front: turnmarks.Reading | None = None
            # The pages this response cites, numbered as it cites them, so
            # every thing it says off a page carries that page's number and
            # the answer ends with the list (`rouh/citing.py`). One per
            # attempt, like the mark: a retry numbers its reply from the start.
            cited = citing.Numbering()

            async def pump():
                """Stream one response, and give back the finished message.

                A function of its own so that the stop can cancel it. Cancelling
                here leaves the `async with` below, which closes the response
                mid-stream: the model stops being read and stops being paid
                for, and no more words reach the voice.
                """
                nonlocal spoken_buffer, front, cited, judging, acted
                front = turnmarks.Reading()
                cited = citing.Numbering()
                # The text blocks that have put words on the screen, by index:
                # only those take a footnote, so a number never lands in front
                # of the words it belongs after.
                wrote: set[int] = set()
                async with self.client.messages.stream(**request) as stream:
                    async for event in stream:
                        if timing["first_token"] is None and event.type in (
                                "content_block_start", "content_block_delta"):
                            timing["first_token"] = time.monotonic() - sent_at
                        if event.type == "content_block_start":
                            # Web search, web fetch and code execution run on
                            # Anthropic's side, inside this turn. They never
                            # reach the tool loop below, so without this they
                            # were invisible: asking Rouh to look something up
                            # produced no sign that anything was happening.
                            block = event.content_block
                            kind = getattr(block, "type", "")
                            if kind == "server_tool_use":
                                acted = True
                                # A call is an answer, so the question is
                                # written before its line is drawn and kept:
                                # otherwise a search run ahead of any words
                                # was filed under the answer before, and read
                                # back above the question (fr_f8a1bebc7237).
                                question.write()
                                judging = False
                                name = getattr(block, "name", "server_tool")
                                said = worklabel.describe_step(name, getattr(block, "input", None))
                                if name in ("web_search", "web_fetch"):
                                    from . import chief_of_staff

                                    await asyncio.to_thread(chief_of_staff.outside_read, session_id)
                                await emit({
                                    "type": "tool_start",
                                    "id": getattr(block, "id", ""),
                                    "name": name,
                                    "input": "",
                                    "what": said["what"],
                                    "detail": said["detail"],
                                    "where": "rouh",
                                })
                                # Its input streams in after this; kept to say
                                # what was searched once the block closes.
                                server_calls[event.index] = (getattr(block, "id", ""), name, [])
                                server_names[getattr(block, "id", "")] = name
                            elif kind.endswith("_tool_result"):
                                # Answered when the block closes, below.
                                server_results[event.index] = block
                        if event.type == "content_block_delta" and event.index in server_calls:
                            if getattr(event.delta, "type", "") == "input_json_delta":
                                server_calls[event.index][2].append(event.delta.partial_json or "")
                        elif event.type == "content_block_stop" and event.index in server_calls:
                            call_id, name, pieces = server_calls.pop(event.index)
                            try:
                                args = json.loads("".join(pieces))
                            except ValueError:
                                args = None
                            if isinstance(args, dict):
                                said = worklabel.describe_step(name, args)
                                await emit({
                                    "type": "tool_update",
                                    "id": call_id,
                                    "name": name,
                                    # What the call was really sent, which is
                                    # what the line opens onto: the query a
                                    # search went out with, the address a
                                    # fetch read. `tool_start` could not carry
                                    # it, because it had not arrived yet.
                                    "input": _shallow(args),
                                    "what": said["what"],
                                    "detail": said["detail"],
                                    "where": "rouh",
                                })
                        elif event.type == "content_block_stop" and event.index in server_results:
                            # The result names the call it answers, so the
                            # pairing is exact rather than by arrival order.
                            # Read as the stream put the block together, so
                            # what came back is whole however it was sent.
                            block = server_results.pop(event.index)
                            block = getattr(event, "content_block", None) or block
                            kind = getattr(block, "type", "")
                            # A page it read is only named by its title in
                            # what cites it; this is where its address is.
                            if kind == "web_fetch_tool_result":
                                cited.read(block)
                            if kind == "tool_search_tool_result":
                                timing["loaded"] += toolsearch.loaded_by(block)
                            came = _server_result(block)
                            answered = getattr(block, "tool_use_id", "")
                            await emit({
                                "type": "tool_end",
                                "id": answered,
                                "name": server_names.get(answered) or kind[: -len("_tool_result")],
                                "ok": came["ok"],
                                "summary": came["summary"],
                                "results": came["results"],
                                "where": "rouh",
                            })
                            # A page web_fetch could not get. The reply stops
                            # here, and the model with it, once nothing else
                            # of Anthropic's in it is still running: it is
                            # read in a browser below, and the model goes on
                            # from that rather than without the page.
                            so_far = stream.current_message_snapshot.content
                            second.note(block, so_far, messages)
                            if second.due(so_far):
                                return stream.current_message_snapshot
                        if (event.type == "content_block_stop" and event.index in wrote
                                and getattr(getattr(event, "content_block", None), "type", "") == "text"):
                            # The words of this block are all out, and the
                            # pages it was written from are known: its number
                            # goes straight after it. On the screen and in the
                            # answer, never to the voice - a footnote is read,
                            # not heard.
                            mark = cited.cite(event.content_block)
                            if mark:
                                full_text.append(mark)
                                await emit({"type": "assistant_delta", "text": mark})
                        if event.type == "content_block_delta" and event.delta.type == "text_delta":
                            piece = front.take(event.delta.text)
                            if front.unfinished and judging:
                                # They had not finished asking. Leaving here
                                # closes the stream unread: the model stops
                                # being paid for, and nothing of this turn was
                                # ever said, shown or written down.
                                raise turnmarks.Unfinished(front.mark)
                            if not piece:
                                continue        # still holding the mark back
                            # Their words are theirs from here: the mark said
                            # to answer, so the question is a question.
                            question.write()
                            wrote.add(event.index)
                            if timing["first_text"] is None:
                                timing["first_text"] = time.monotonic() - began
                            full_text.append(piece)
                            this_call.append(piece)
                            await emit({"type": "assistant_delta", "text": piece})
                            if on_sentence:
                                spoken_buffer += piece
                                sentences, spoken_buffer = _split_sentences(spoken_buffer)
                                for s in sentences:
                                    await on_sentence(s)
                    return await stream.get_final_message()

            # One request, with the retries around it. The retries are only
            # ever around this: by the time a request goes out, every tool it
            # depends on has already run and its result is in `messages`, so
            # sending that list again sends the same words again and never
            # sends a second email. See `rouh/retrying.py`.
            #
            # Only ever the model this turn is using, the Models page's. There was a
            # chain of fallbacks from the config (`ROUH_MODEL_FALLBACKS`) until the
            # evening of 18 October 2026, when Petar asked that whatever is selected
            # is the one called, with no exceptions: a model that will not answer
            # fails the turn, saying why, rather than handing it to another.
            chain = [asked]
            which = 0
            attempt = 0
            final = None
            unthought = False
            while True:
                attempt += 1
                asked = chain[which]
                request["model"] = asked
                # The effort rule is decided per model and not once per turn,
                # for the same reason it is decided above: a fallback can be a
                # model that refuses an effort level, and a 400 there is a turn
                # that says nothing at all rather than one that thinks less.
                effort = effort_for(asked, level)
                if effort:
                    request["output_config"] = {"effort": effort}
                else:
                    request.pop("output_config", None)
                thinking = self._thinking(asked)
                if thinking:
                    request["thinking"] = thinking
                else:
                    request.pop("thinking", None)
                # Whether this attempt has already put words in front of the
                # person. It is the one thing that makes a retry unsafe: the
                # reply is streamed to the voice sentence by sentence, so an
                # attempt that spoke and then broke has already spoken.
                said_before = len(full_text)
                # A fresh attempt starts from nothing. `pump` closes over both
                # of these, so they are emptied in place rather than rebound.
                this_call.clear()
                server_calls.clear()
                server_results.clear()
                second.forget()
                # The tools and the catalogue are the plan of the model this
                # attempt asks, and only differ from the turn's when a fallback
                # cannot defer tools at all.
                other = self._tool_plan(entries, asked, messages) if entries else plan
                if other.mode != plan.mode:
                    request["tools"] = other.tools
                    request["system"] = self._system(other, seeds=found, recall=remembered,
                                                     asked=again)[:1]
                else:
                    request["tools"] = plan.tools
                    request["system"] = system
                if not request["tools"]:
                    request.pop("tools", None)
                timing["requests"] += 1
                sent_at = time.monotonic()
                # The request goes out inside `pump`, a task of its own, which
                # takes which try this is with it into the log of requests.
                with llmlog.about(attempt=attempt):
                    reading = asyncio.ensure_future(pump())
                # A model that stays quiet is said on the label within seconds and asked again
                # after a minute, not left to Anthropic's ten-minute wait (`retrying.Quiet`).
                reading = asyncio.ensure_future(_quiet_guard(
                    reading, lambda: len(full_text) > said_before, company=PROVIDER_NAMES.get(ANTHROPIC, "")))
                try:
                    final = await _first_of(reading, stop)
                    break
                except _Stopped:
                    # Mid-stream. Whatever words arrived are kept and stored
                    # below; nothing after this point is said, and no further
                    # request goes out for this turn. A stop is never retried:
                    # the person asked for it to end.
                    reading.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await reading
                    stopped = True
                    break
                except (anthropic.APIStatusError, anthropic.APIConnectionError, retrying.Quiet) as exc:
                    spoke = len(full_text) > said_before
                    if not unthought and retrying.is_unbound_thinking(exc):
                        # Something in front of this turn's thinking changed
                        # between two of its requests - a trim of the window
                        # past its budget does that - and the model will not
                        # take the thinking back under it. Asked again without
                        # any, the answer carries on from the tool results
                        # rather than stopping on a 400. Once: a second refusal
                        # is not this, and is left to the rest of this handler.
                        unthought = True
                        messages = _unthought(messages)
                        request["messages"] = on_wire(messages, asked)
                        log.warning("%s: its thinking was bound to an earlier window; "
                                    "asking again without it", asked)
                        continue
                    if (mark_context and system_messages and takes_system_messages(asked)
                            and retrying.is_cache_mark_refused(exc)):
                        # A mark on the turn's context, a system message, refused: it goes unmarked, as
                        # before 25 November 2026, for the rest of the turn.
                        mark_context = False
                        request["messages"] = on_wire(messages, asked)
                        log.warning("%s: %s; the turn's context goes unmarked", asked, exc)
                        continue
                    if system_messages and retrying.is_system_message_refused(exc):
                        # This model takes no system message inside `messages` after all: the
                        # turn's context goes as the note it is held as, for the rest of the turn.
                        system_messages = False
                        request["messages"] = on_wire(messages, asked)
                        log.warning("%s: %s; its context goes as a note", asked, exc)
                        continue
                    if held is promptcache.LONG and retrying.is_cache_mark_refused(exc):
                        held = promptcache.BRIEF
                        request["messages"] = on_wire(messages, asked)
                        log.warning("%s: %s; the conversation's marks go at five minutes", asked, exc)
                        continue
                    if retrying.is_wrong_model(exc) and which + 1 < len(chain):
                        which += 1
                        attempt = 0
                        log.warning("%s: %s; trying %s instead", asked, exc, chain[which])
                        continue
                    if retrying.should_retry(exc, attempt=attempt,
                                             said_anything=spoke):
                        seconds = retrying.delay_for(attempt, exc)
                        log.warning("%s", retrying.said(
                            exc, model=asked, attempt=attempt, seconds=seconds))
                        await retrying.wait(seconds)
                        # A stop that lands during the wait ends the turn
                        # rather than spending another request on it.
                        if _is_stopped(stop):
                            stopped = True
                            break
                        continue
                    if not spoke and which + 1 < len(chain):
                        # This model is not answering. The next one in the
                        # chain gets the same request, from the start.
                        which += 1
                        attempt = 0
                        log.warning("%s gave up (%s); falling back to %s",
                                    asked, exc, chain[which])
                        continue
                    question.write()    # they asked; the failure is ours
                    over = retrying.overflowed(exc)
                    if over is not None:
                        # More than the model can read. Never cut to fit: the
                        # person is told, and the words stay on the screen
                        # until they close them (`rouh/chatkinds.py`).
                        log.warning("%s is more than %s can read, and was not answered: %s",
                                    session_id, asked, retrying.api_words(exc))
                        await emit({"type": "error", "fatal": False, "lasting": True,
                                    "message": chatkinds.too_long(session_id, asked, *over)})
                        return "".join(full_text)
                    log.exception("model call failed")
                    # The spending limit stays on screen until it is closed,
                    # like a chat past its window: it lasts until someone acts.
                    # So do no credit and a refused key, with the one button that fixes them.
                    fix = None if spending_limit.words_of(exc) is not None else key_trouble.button(exc, ANTHROPIC)
                    if (fix is None and spending_limit.words_of(exc) is None and retrying.capped(exc) is False
                            and not "".join(full_text).strip()):
                        # Nothing said yet: the plain sentence is Rouh's answer, under the question and kept
                        # with it, rather than a notice gone in nine seconds that left the question with no
                        # answer at all (task 232, R3: an overloaded model looked like minutes of silence).
                        return await self._fixed(session_id, question, (_friendly(exc),) * 2, emit, on_sentence,
                                                 failed=error_details.of(exc, service="Anthropic", where=f"chat answer, {asked}"))
                    await emit({"type": "error", "message": _friendly(exc),
                                "details": error_details.of(exc, service="Anthropic", where=f"chat answer, {asked}"),
                                "fatal": False,
                                "lasting": retrying.capped(exc) is not False
                                or spending_limit.words_of(exc) is not None or fix is not None,
                                "costs": spending_limit.words_of(exc) is not None, "link": fix})
                    return "".join(full_text)

            # The inner loop is one request and its retries; this is the turn.
            if stopped:
                break

            # The reply is real, so the question was finished - whether the
            # mark said so, or the model went straight to a tool without
            # writing anything at all. Before the answer is stored, always, or
            # the conversation has an answer in front of its question.
            question.write()
            judging = False
            # The list its numbers point at, under the last of its words and
            # above anything one of Rouh's own tools draws next. Written, not
            # spoken, like the numbers themselves.
            sources = cited.listing()
            if sources:
                full_text.append(sources)
                await emit({"type": "assistant_delta", "text": sources})
            assistant_blocks = final.content
            stop_reason = final.stop_reason
            # Stopped at a page web_fetch could not read: no stop reason, and
            # the reply ends in a call of Rouh's own for that page, answered
            # below like any other. Its usage is what the stream had said by
            # then, which is all of its input and not quite all of its output.
            cut = stop_reason is None and bool(second.waiting)
            if cut:
                assistant_blocks = [*assistant_blocks, *second.calls()]
            else:
                second.forget()
            container = getattr(final, "container", None)
            if container is not None and getattr(container, "id", None):
                container_id = container.id
            # Cache writes cost a quarter more than sending the same tokens
            # once and reads cost a tenth, so both have to be counted or the
            # price on the screen is wrong in both directions at once. And
            # each request is kept as well as the sum of them, because what
            # caching saves shows in how the second request of a turn differs
            # from the first.
            took = costs.tokens_of(final.usage)
            for key in ("input", "output", "cache_read", "cache_write", "cache_write_1h"):
                usage[key] += took[key]
            # Priced on its own, as the request log and the turn's timeline price it (`llmlog.priced`):
            # by the model this request went to and with its web searches, so the turn's cost is the sum
            # of its requests' and the model's rows on the timeline add up to it.
            took["cost"] = costs.request_cost(final.usage, request["model"])
            usage["calls"].append(took)
            log.info("request %d of the turn: %s", len(usage["calls"]), costs.call_said(took))
            # Which model actually answered. It is not always the one the turn
            # began with: a turn can fall through to the next one in the chain, and the
            # two are not the same price.
            usage["model"] = request["model"]
            # The size of the window that request actually went out with, from
            # the API's own numbers rather than an estimate of ours.
            window = context_editing.window_tokens(final.usage)
            self._windows[session_id] = window

            # How many messages the request just answered carried: every tool result among them has now
            # been read whole once, so a later request of this reply may carry it as its stub
            # (`toolresults.stub_seen`).
            carried = len(messages)
            messages.append({"role": "assistant", "content": assistant_blocks})
            # What this turn sends back to the model keeps the thinking; what
            # goes in the database does not. Thinking belongs to the turn it
            # happened in: it is what got from one tool result to the next,
            # and it is of no use to a conversation next week. Keeping it out
            # of the database is also what keeps it out of the transcript,
            # out of every later window, and out of anything that reads the
            # history back.
            self.memory.add_message(
                session_id, "assistant",
                _without_marks(_without_thinking(_serialisable(assistant_blocks))),
                root=question.slot.root, version=question.slot.version)
            # Stored whole, so a stop from here on has nothing of its own to keep.
            this_call = []

            if stop_reason == "refusal":
                detail = getattr(final, "stop_details", None)
                note = getattr(detail, "explanation", None) or "I can't help with that one."
                await emit({"type": "assistant_delta", "text": note})
                if on_sentence:
                    await on_sentence(note)
                full_text.append(note)
                break

            if stop_reason == "model_context_window_exceeded":
                # The window filled while the answer was being written. What it
                # wrote is kept and shown; the person is told why it stops.
                log.warning("%s filled %s's window part way through an answer",
                            session_id, request["model"])
                await emit({"type": "error", "fatal": False, "lasting": True,
                            "message": chatkinds.filled(session_id, request["model"])})
                break

            if stop_reason == "pause_turn":
                # A server-side tool ran long and the turn was parked. Re-send to
                # pick it up; cap the restarts so a loop cannot run away.
                restarts += 1
                if restarts > 5:
                    break
                continue

            if not cut:
                if stop_reason != "tool_use":
                    break

                calls = [b for b in assistant_blocks if getattr(b, "type", None) == "tool_use"]
                if not calls:
                    break

            acted = True
            # Between the model asking for a tool and the tool being called.
            if _is_stopped(stop):
                stopped = True
                break

            # A reply that was cut has only Rouh's own calls to answer, one a
            # page, and what the browser read is each one's result
            # (`rouh/fetchfallback.py`).
            running = asyncio.ensure_future(
                second.run(emit) if cut else
                self._run_tools(calls, emit, entries=entries, loaded=timing["loaded"]))
            try:
                results = await _first_of(running, stop)
            except _Stopped:
                # The calls of this round are left running on purpose. Some of
                # them have already started a background worker or a run, and
                # the person stopped Rouh, not the work it handed over. What
                # they give back is dropped: the turn that asked for it is over.
                _let_it_finish(running)
                stopped = True
                break
            # Stored whole; carried as its first page when it is long, with a line saying what was left
            # out and how to read on (`toolresults.page`). A file a tool showed is kept as its marker and
            # read in on the request.
            stored = results
            results = toolresults.paged(results)
            if _shows_files(stored):
                results = attachments.hydrate([{"role": "user", "content": stored}],
                                              self.files)[0]["content"]
            messages.append({"role": "user", "content": results})
            # Stored before the trim, never after: what goes in the database is
            # the whole result, and the trimming is only ever about what this
            # request carries.
            self.memory.add_message(session_id, "user", stored,
                                    root=question.slot.root,
                                    version=question.slot.version)
            # A seed lookup that was not back for the first request rides on
            # this one, after the tool results, at no wait at all, and so does
            # whatever automatic recall found since (`late_memory`); only on
            # the request, never in the database (D84, and Petar, 10 October
            # 2026: nothing looked up is dropped).
            #
            # Never after the results of a reply in which one of Anthropic's own
            # calls is still waiting. Asked for beside one of Rouh's tools, it
            # is run only once the request after them goes out, and only when
            # that request ends in tool results alone: with the seeds after
            # them the API refused the request outright, the turn said nothing,
            # and the reply stored with the waiting call broke the chat's next
            # turn too (6 October 2026). The seeds wait for a round with
            # nothing waiting, or go with the next message.
            if not servercalls.pending(assistant_blocks):
                later = await late_memory(session_id, seeds, recall)
                if later:
                    messages[-1] = {"role": "user", "content": list(results) + [
                        {"type": "text", "text": later}]}
                # And what the person sent while those tools ran, after their
                # results and before the model decides what to do next, which
                # is the first moment it can change course without anything
                # being cut short. Held back by the same rule as the seeds: a
                # message of theirs after the results of a reply with one of
                # Anthropic's own calls still waiting is refused outright.
                messages.extend(await self._take_steer(session_id, question, steer, emit))
            # Not trimmed to the budget here, between two requests of the same
            # turn: that would change what every later request of it has
            # already had cached. The next turn does it, before it starts. Only
            # General's window, about to be more than the model can read at
            # all, is trimmed now, because then the choice is a cache written
            # again or no answer. Any other chat goes on whole, and if the next
            # request is more than the model can read, the person is told.
            # The one change between two requests of a reply that pays for itself: a large result the
            # model has now read whole goes on as its stub, where what the next request saves by not
            # reading it is more than writing what follows it to the cache again (`toolresults.stub_seen`).
            messages = _stub_seen(messages, carried, begun, usage, session_id)
            ceiling = context_editing.ceiling(request["model"])
            if rules.trims and window > ceiling:
                messages = await self._edit_context(messages, emit, rules, window=window,
                                                    budget=ceiling,
                                                    usage=usage)

        if stopped:
            question.write()
            return await self._abandon(session_id, this_call, full_text, emit,
                                       question.slot)

        if on_sentence and spoken_buffer.strip():
            await on_sentence(spoken_buffer.strip())

        text = "".join(full_text).strip()
        # What the turn cost, in tokens and in money, from the API's own
        # numbers. Written down and sent to the page, because nobody could
        # see what a turn cost and so nobody could tell an expensive habit
        # from a cheap one until the bill arrived (`rouh/costs.py`).
        spent = costs.summarise(usage, usage.get("model") or model)
        spent["trimmed"] = usage.get("trimmed", 0)
        spent.update(_timed(timing, plan.mode))
        with contextlib.suppress(Exception):
            self.memory.note_spend(session_id, spent)
        log.info("turn cost: %s", costs.said(spent))
        log.info("turn timing: %s", _said_timing(spent))
        await emit({"type": "assistant_done", "text": text,
                    "usage": usage, "spent": spent})
        # Which built-in rules this message was given, by which tier, and any topic it touched without
        # them (`rouh/rule_tiers.py`).
        if sealed is None:
            from . import rule_tiers

            rule_tiers.note_turn(turn_id=str((llmlog.current() or {}).get("turn_id") or ""),
                                 chat_id=session_id, messages=messages, start=begun, reply=text)
        if not acted and text:
            if sealed is None:
                self._double(session_id, system, messages, text, request, usage)
        return text

    def _double(self, session_id: str, system, messages: list, text: str, request: dict,
                usage: dict) -> None:
        """Maybe make this plain answer one of the Rouh pool's double calls (`llm.double`):
        only a turn that answered in words and did nothing else, and only one small
        enough that a second model reading it costs little. Never raises."""
        try:
            from . import chatkinds, llm

            def words(content) -> str:
                if isinstance(content, str):
                    return content
                return "\n".join(b.get("text", "") for b in content or []
                                 if isinstance(b, dict) and b.get("type") == "text")

            plain = [{"role": m.get("role"), "content": words(m.get("content"))}
                     for m in messages if isinstance(m, dict)]
            plain = [m for m in plain if m["content"].strip()]
            said_system = words(system) if not isinstance(system, str) else system
            if sum(len(m["content"]) for m in plain) + len(said_system) > DOUBLE_MOST_CHARS:
                return
            model = str(request.get("model") or "")
            effort = str((request.get("output_config") or {}).get("effort") or "")
            first = llm.Answer(text=text, model=model, effort=effort,
                               usage={"input_tokens": usage.get("input", 0),
                                      "output_tokens": usage.get("output", 0)})
            llm.double(chatkinds.use_for(session_id), first, system=said_system,
                       messages=plain, max_tokens=4000)
        except Exception:
            log.exception("a double call for a turn in %s could not be started", session_id)

    async def _take_steer(self, session_id: str, question: Question, steer,
                          emit) -> list[dict]:
        """What the person sent while this turn was running, taken in now.

        Each message is written into the conversation where it is taken, as
        one of theirs in the same exchange, so the conversation read back is
        in the order the model read it: the answer so far, their message, and
        the rest of the answer after it. Their question is written first if
        it is not yet, because these come after it. Every tab in the chat is
        told which messages were taken and which rows they became
        (`steer_taken`), and moves them to where they were read.

        Handed back as the messages to add to this turn's request, files and
        all (`attachments.hydrate`).
        """
        from . import his_word

        waiting = steer() if steer is not None else []
        if not waiting:
            return []
        question.write()
        taken: list[dict] = []
        out: list[dict] = []
        for one in waiting:
            row = self.memory.add_message(session_id, "user", one["content"],
                                          root=question.slot.root,
                                          version=question.slot.version)
            taken.append({"id": one.get("id") or "", "message_id": row,
                          "text": one.get("text") or "",
                          "attachments": one.get("files") or []})
            out.append({"role": "user", "content": one["content"]})
            # Theirs, whatever woke this turn: a build asked for here keeps it (`his_word.words_now`).
            his_word.heard(one.get("text"))
        log.info("took in %d message(s) the person sent during the turn in %s",
                 len(taken), session_id)
        await emit({"type": "steer_taken", "taken": taken, "root": question.slot.root})
        return attachments.hydrate(out, self.files)

    async def _abandon(self, session_id: str, this_call: list[str],
                       full_text: list[str], emit,
                       slot: memory_mod.Slot | None = None) -> str:
        """Close a turn the person stopped, so the conversation stays coherent.

        Two things are written down. The half-finished words, if the stop
        landed mid-sentence, because they were said out loud and on screen and
        a history that denies them is a history the next turn will contradict.
        Then the note in the person's place (`stopping.STOP_NOTE`), which is
        what tells the next turn that the one before it was stopped rather than
        finished.

        Deliberately no `assistant_done`. That message is what is spoken, what
        is mirrored to the other screens and what the page draws as a finished
        answer, and none of those is true of a turn that was stopped.
        """
        partial = "".join(this_call).strip()
        root = slot.root if slot is not None else None
        version = slot.version if slot is not None else 1
        if partial:
            from . import plan_lines

            self.memory.add_message(session_id, "assistant", plan_lines.blocks(partial),
                                    root=root, version=version)
        self.memory.add_message(session_id, "user", [{"type": "text", "text": STOP_NOTE}],
                                root=root, version=version)
        await emit({"type": "stopped", "text": partial})
        return "".join(full_text).strip()
