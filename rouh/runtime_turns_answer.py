"""The answer of a turn, from its first moment to its last (`TurnAnswer`, a part of `runtime_turns_turn.Turn`).

What is set before the model is asked, the asking, and everything that follows however it ended (`_answer`);
the model picked for it on Auto (`routed`) and how that was decided (`decided`); and the record kept of the
turn (`_record`). What the model does in between is `rouh/brain.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. What this needs of the process -
its brain, its memory, its tabs - is imported from `runtime` inside the function that uses it, and a name set on
`runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import (chatkinds, chief_drafter, dbwork, events, heartbeat, imaging, memory as memory_mod, modeldefaults,
               modeloutcomes, modelstandard, searching, signups, stopping, telegram_chat, turnmarks, turntrace)
from .config import config, model_name
from .runtime_turns_pictures import Pictures
from .runtime_turns_queue import Turns

log = logging.getLogger("rouh")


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


class TurnAnswer:
    """The answer a turn writes: running it, the model it is written with, and its record."""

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
