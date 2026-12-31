"""One turn of an ordinary chat, answered by its live Claude Code session (`turn`): what the session is told, the
message sent, what arrives while it answers, what the person sends meanwhile, Stop, a failure, and the end.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid

from . import chat_landings, error_details, plain_failure, plan_lines
from .claude_code_chats_bridge import _BRIDGES, MCP_PREFIX, Bridge, run_of_call
from .claude_code_chats_done import _done, _say, bare_of, command_of
from .claude_code_chats_history import _history_words, _missed, _parents_due
from .claude_code_chats_options import (
    TURN_SECONDS, _changes, _model_note, _process_options, applied, options_for)
from .claude_code_chats_records import RECORD, _put, _record, _seen, job_of
from .claude_code_chats_words import _asked, _came_line, _k, _system_now, compacted_words, could_not_answer, merging_line

log = logging.getLogger("rouh.claude_code_chats")


# ---------------------------------------------------------------------------------------------
# A turn
# ---------------------------------------------------------------------------------------------

async def turn(brain, session_id: str, question, user_content, emit, stop, on_sentence=None,
               found: str = "", remembered: str = "", model=None, steer=None, bare: bool = False) -> str:
    """One turn of an ordinary chat, answered by its live Claude Code session. What `Brain._turn` is for the
    API; `found` and `remembered` are what the turn's seeds and Background memory brought (`memory_for_turn`).
    `model` is the model the turn was started on (a tier picked beside the message box, the Auto router's
    decision), `steer` hands over what the person sends while it answers (`runtime.Turn.take_waiting`), and
    `bare` sends the message as it is, with nothing before it: a slash command of Claude Code's own."""
    from . import turn_reach

    if turn_reach.somebody_elses():
        # Held here as well as where the engine is chosen: this session reaches every file and a shell.
        raise RuntimeError("A message from somebody else is never answered by the owner's Claude Code session.")
    from . import attachments, chief_guess, chief_of_staff, freechat
    from .brain import _split_sentences
    from .one_client import OneClient, OneRefused, OneUnavailable
    from .tenancy import speaker

    who = speaker()
    record = await asyncio.to_thread(_record, who, session_id)
    from . import turntrace

    trace = turntrace.current()
    if trace is not None:
        # How the chat is paid, as its Claude Code last said; no price shown until it is known (`_done`).
        trace.billing = str(record.get("billing") or "")
    picked = model if isinstance(model, str) else ""
    opts = await asyncio.to_thread(options_for, session_id, str(who.user_id), brain.cfg, picked, record)
    if opts["where"] == "workspace" and not await asyncio.to_thread(freechat.may_use_workspace, str(who.user_id)):
        opts["where"] = "own"
    connection = await asyncio.to_thread(freechat.connection_for, str(who.user_id))
    # On an API key an answer is paid per use: held by the spending limit and counted (`rouh/claude_code_paid.py`).
    from . import claude_code_paid

    meter = claude_code_paid.Meter(who, opts["model"], session_id)
    if claude_code_paid.pays(connection, record):
        refused = await claude_code_paid.refusal(who)
        if refused:
            question.write()
            await claude_code_paid.say_refused(emit, refused)
            return ""
    job = job_of(session_id) if connection == "rouh" else ""
    if job:
        # What the person asked, kept as their words for the chat's job (`freechat._keep_words`).
        with contextlib.suppress(Exception):
            from . import his_word

            words = freechat._all_words(user_content)
            if chief_of_staff.sent_for(words):
                words = ""  # Mini Me sent it by itself: never the owner's words
            if words:
                await asyncio.to_thread(his_word.keep, job, [(words, his_word.SAID, "")], who)
    if job and not record:
        # The chat's record is what tells the job gateway whose job ``cc-<chat>`` is (`scope`), and a new
        # session's MCP server asks for its tools the moment it starts: written now, never after it.
        record["opened"] = time.time()
        await asyncio.to_thread(_put, who.org_id, who.user_id, RECORD + session_id, dict(record))
    from .brain import _reads

    reads = await asyncio.to_thread(_reads, session_id)
    now_applied = applied(reads, opts)
    # A message edited, or answered again: the session starts again from before it, so Claude Code never holds
    # the old question and its answer (Petar, 4 December 2026, task 216).
    rewind = bool(getattr(question.slot, "again", False))
    session = "" if rewind else str(record.get("session") or "")
    before = record.get("applied") if session and isinstance(record.get("applied"), dict) else {}
    changed = _changes(before, now_applied)
    model_note = _model_note(now_applied, before if session else (record.get("applied") or {}))
    root = question.slot.root if rewind else None
    missed = await asyncio.to_thread(_missed, brain, session_id, record, rewind=rewind, before=root)
    # The parent chats a fork carries, when the session has not been told them (`_parents_due`).
    parents_words, parents_now = ("", None) if bare else await asyncio.to_thread(
        _parents_due, brain, session_id, record, rewind=rewind)
    # What a session started again because the one asked for was lost is told (`one/claude_live.py`).
    history = await asyncio.to_thread(_history_words, brain, session_id) if session and not bare else ""
    again = "" if bare else await asyncio.to_thread(_asked, brain, session_id, user_content, question.note)
    # Another chat the person's message names by its link or id, read now (`rouh/chat_refs.py`).
    from . import chat_refs

    named = "" if bare else await asyncio.to_thread(chat_refs.block, brain.memory, brain.cfg, session_id,
                                                    user_content)
    system, now_text = await _system_now(brain, connection, opts, found=found, remembered=remembered,
                                         again=again, named=named)
    message = attachments.hydrate([{"role": "user", "content": user_content}], brain.files)[0]["content"]
    if isinstance(message, str):
        message = [{"type": "text", "text": message}]
    context = []
    if parents_words:
        context.append("The parent chats this chat was forked from, up to where it came off, which this session "
                       "has not been told yet. They are part of this conversation, above its first message:\n\n"
                       + parents_words)
    if missed:
        context.append("This chat's conversation so far, which this session has not seen yet:\n\n" + missed)
    if now_text.strip():
        context.append(now_text.strip())
    came = _came_line(now_text)
    if came:
        context.append(came)
    if context and not bare:
        message = [{"type": "text", "text": "<rouh_context>\n" + "\n\n".join(context) + "\n</rouh_context>"}] \
            + list(message)
    said: list[str] = []
    names: dict[str, str] = {}
    ended_calls: set[str] = set()
    spoken = {"buffer": ""}
    starting = {"id": "", "at": 0.0, "resuming": False}
    #: Whether the process has the message (`sent`), the session it is in, and the compaction line open.
    state = {"sent": False, "session": session, "compacting": "", "merging": False}
    #: What the person sent during this answer that is in the process and not read by it yet, by the name it was
    #: written under. Kept on the turn, so the page still shows each waiting and can take it back.
    owner = getattr(steer, "__self__", None)
    flying: dict[str, dict] = owner.flying if isinstance(getattr(owner, "flying", None), dict) else {}

    def write_question() -> None:
        # Written the moment the answer is under way, as on the API, where it is written once the model says the
        # question is whole: a spoken question talked over before then is still the person's to add to, and is
        # never written twice (gap 7 of task 216).
        if not question.written:
            question.write()

    async def end_starting(ok: bool = True, why: str = "") -> None:
        if not starting["id"]:
            return
        took = time.monotonic() - starting["at"]
        await emit({"type": "tool_end", "id": starting["id"], "name": "Claude Code", "ok": ok,
                    "summary": (("Resumed" if starting["resuming"] else "Started") + f" in {took:.1f} s")
                    if ok else ("could not start: " + why.split(". ")[0].rstrip(".")[:120] if why else "could not start"),
                    "where": "claude_code"})
        starting["id"] = ""

    async def on_event(m: dict) -> None:
        k = m.get("k")
        if k == "starting":
            starting.update(id=f"cc-start-{int(time.time() * 1000)}", at=time.monotonic(),
                            resuming=bool(m.get("resuming")))
            what = "Resuming the Claude Code session" if m.get("resuming") else "Starting a Claude Code session"
            await emit({"type": "tool_start", "id": starting["id"], "name": "Claude Code", "input": "",
                        "what": what, "plain": "Getting ready", "setup": True, "detail": str(m.get("session") or "")[:8],
                        "where": "claude_code"})
        elif k == "sent":
            state["sent"] = True
        elif k == "cost":
            await meter.heard(m)
        elif k == "took":
            await took(str(m.get("uuid") or ""))
        elif k == "text":
            await end_starting()
            write_question()
            piece = str(m.get("text") or "")
            said.append(piece)
            await emit({"type": "assistant_delta", "text": piece})
            if on_sentence is not None:
                spoken["buffer"] += piece
                sentences, spoken["buffer"] = _split_sentences(spoken["buffer"])
                for sentence in sentences:
                    await on_sentence(sentence)
        elif k == "tool":
            await end_starting()
            write_question()
            name, call = str(m.get("name") or "tool"), str(m.get("id") or "")
            names[call] = name
            from . import worklabel

            bridge.saw_call(name, call)
            args = freechat._parse(m.get("input"))
            if chief_guess.reads_outside(name, args):
                await asyncio.to_thread(chief_of_staff.outside_read, session_id)
            # One of Rouh's own tools is said as the API's chat says it.
            own = name[len(MCP_PREFIX):] if name.startswith(MCP_PREFIX) else ""
            step = worklabel.describe_step(own or name, args if isinstance(args, dict) else {})
            shown = {"command": args["command"]} if isinstance(args, dict) and name == "Bash" and "command" in args \
                else args
            await emit({"type": "tool_start", "id": call, "name": own or name,
                        "input": json.dumps(shown, ensure_ascii=False)[:400] if not isinstance(shown, str) else shown,
                        "what": step.get("what") or own or name, "detail": step.get("detail") or "",
                        "where": "rouh" if own else "claude_code"})
        elif k == "tool_done":
            call = str(m.get("id") or "")
            ended_calls.add(call)
            out = str(m.get("out") or "")
            full = names.get(call, "tool")
            own = full[len(MCP_PREFIX):] if full.startswith(MCP_PREFIX) else ""
            end = {"type": "tool_end", "id": call, "name": own or full, "ok": bool(m.get("ok")),
                   "summary": ("" if m.get("ok") else "failed: ") + (out.splitlines()[0][:120] if out.strip() else "done"),
                   "where": "rouh" if own else "claude_code"}
            if names.get(call) == "Bash":
                end["output"] = out
            # A call of Rouh's that started a run names it, as the API's chat does, so the page draws how far the
            # run is under the call's line, live and after a reload (`app/build_wait.js`).
            run = run_of_call(own, out, bool(m.get("ok")), bridge.runs.pop(call, ""))
            if run:
                end["results"] = [{"run": run}]
            await emit(end)
        elif k == "session":
            await end_starting()
            if m.get("session"):
                state["session"] = str(m["session"])
            if m.get("session") and m.get("session") != record.get("session"):
                record["session"] = str(m["session"])
                await asyncio.to_thread(_put, who.org_id, who.user_id, RECORD + session_id, dict(record))
        elif k == "compacting":
            await end_starting()
            state["compacting"] = f"cc-compact-{int(time.time() * 1000)}"
            await emit({"type": "tool_start", "id": state["compacting"], "name": "Claude Code", "input": "",
                        "what": "Shortening the conversation", "plain": "Tidying up the conversation", "detail": "",
                        "where": "claude_code"})
        elif k == "compacted":
            line = compacted_words(m)
            if not state["compacting"]:
                state["compacting"] = f"cc-compact-{int(time.time() * 1000)}"
                await emit({"type": "tool_start", "id": state["compacting"], "name": "Claude Code", "input": "",
                            "what": "Shortening the conversation", "plain": "Tidying up the conversation",
                            "detail": "", "where": "claude_code"})
            sizes = (f"From {_k(int(m.get('pre') or 0))} to {_k(int(m.get('post') or 0))} tokens"
                     if m.get("pre") and m.get("post") else "Done")
            await emit({"type": "tool_end", "id": state["compacting"], "name": "Claude Code", "ok": True,
                        "summary": sizes if m.get("trigger") == "manual" else line, "where": "claude_code"})
            state["compacting"] = ""
            if m.get("trigger") == "manual":
                write_question()
                said.append(line + "\n\n")
                await emit({"type": "assistant_delta", "text": line + "\n\n"})
            record["context"] = {"used": int(m.get("post") or 0), "window": int((record.get("context") or {}).get("window") or 0)}
        elif k == "busy":
            # The model busy and Claude Code trying again by itself: one plain line, once a turn (task 232, R3).
            write_question()
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + "*" + str(m.get("text") or "") + "*\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})
        elif k == "merging":
            state["merging"] = True
            for line in merging_line():
                await emit(line)
        elif k in ("limit", "lost"):
            write_question()
            note = ("Claude Code could not carry on this chat's earlier session, so it started a fresh one and was "
                    "given the conversation so far." if k == "lost" else "**Claude subscription:** " + str(m.get("text") or ""))
            note = ("" if not said or "".join(said).endswith("\n\n") else "\n\n") + note + "\n\n"
            said.append(note)
            await emit({"type": "assistant_delta", "text": note})

    async def steer_in() -> None:
        """What the person sent while this answer is being written, into the same process (`Pool.steer`), which
        folds it into the answer, and into the conversation where it was taken, as the API's chat does. One the
        process cannot take now (its answer has just ended) goes back on the queue, the next message's."""
        if steer is None or not state["sent"]:
            return
        waiting = steer()
        while waiting:
            one, rest = waiting[0], waiting[1:]
            if command_of(one.get("content")) is not None or bare_of(one.get("content")):
                # A command waits for the answer to end, and is answered then, as a message of its own.
                put_back(waiting)
                return
            # The others stay on the turn while this one is handed over, so each can still be taken back.
            put_back(rest)
            content = attachments.hydrate([{"role": "user", "content": one["content"]}], brain.files)[0]["content"]
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            uid = str(uuid.uuid4())
            one.pop("handed", None)
            one["user"] = str(who.user_id)
            flying[uid] = one
            got = {}
            try:
                with contextlib.suppress(Exception):
                    got = await OneClient(timeout=30).ask("claude_live", do="steer", chat=session_id,
                                                          user=str(who.user_id), message=content, uid=uid)
            finally:
                one["handed"] = bool(got.get("taken"))
            if not got.get("taken"):
                if flying.pop(uid, None) is not None:
                    put_back([one])
                return
            waiting = steer()

    def put_back(some: list) -> None:
        if isinstance(getattr(owner, "waiting", None), list):
            owner.waiting[0:0] = list(some)

    async def took(uid: str) -> None:
        """Claude Code has read one of them now: only from here is it part of the conversation, so until here the
        person can take it back (`runtime.Turn.take_back`)."""
        one = flying.pop(uid, None)
        if one is not None:
            write_question()
            await brain._take_steer(session_id, question, lambda: [one], emit)

    if changed:
        # A change in Chat Options since the last answer: the session is carried on in a new process told the
        # new options (`one/claude_live.py`, the stamp), and the chat says so rather than changing in silence.
        line = f"cc-options-{int(time.time() * 1000)}"
        await emit({"type": "tool_start", "id": line, "name": "Chat Options", "input": "",
                    "what": "Chat Options changed", "plain": "Updating the chat settings",
                    "detail": "; ".join(changed)[:200], "where": "claude_code"})
        await emit({"type": "tool_end", "id": line, "name": "Chat Options", "ok": True,
                    "summary": "Carried into the Claude Code session: " + "; ".join(changed),
                    "where": "claude_code"})
    if rewind and record.get("session"):
        line = f"cc-rewind-{int(time.time() * 1000)}"
        await emit({"type": "tool_start", "id": line, "name": "Claude Code", "input": "",
                    "what": "Starting the session again from before this message", "plain": "Getting ready",
                    "detail": "", "where": "claude_code"})
        await emit({"type": "tool_end", "id": line, "name": "Claude Code", "ok": True,
                    "summary": "The old answer is not in it", "where": "claude_code"})
    if model_note:
        said.append(model_note + "\n\n")
        await emit({"type": "assistant_delta", "text": model_note + "\n\n"})
    bridge = Bridge(brain, session_id, emit, stop)
    _BRIDGES[session_id] = bridge
    _WARM.pop(session_id, None)
    client = OneClient(timeout=TURN_SECONDS + 120)
    asking = asyncio.ensure_future(client.stream(
        "claude_live", on_event, do="turn", chat=session_id, user=str(who.user_id), connection=connection,
        message=message, session=session, job=job, history=history,
        options=_process_options(opts, reads, now_applied), system=system,
        timeout=TURN_SECONDS))
    stopping = asyncio.ensure_future(stop.wait()) if stop is not None else None
    freechat._ANSWERING.add(session_id)
    ended = "failed"
    try:
        waiting = {asking} | ({stopping} if stopping is not None else set())
        while True:
            done, _ = await asyncio.wait(waiting, timeout=0.4, return_when=asyncio.FIRST_COMPLETED)
            if done or meter.stopped:
                break
            try:
                await steer_in()
            except Exception:  # noqa: BLE001 - a message not steered is answered next, never lost
                log.exception("a message sent during a Claude Code answer in %s could not be steered in", session_id)
        if asking not in done and stopping not in done:
            # The spending limit, reached part of the way: the answer is interrupted as by Stop, what it wrote
            # stays, and the chat says why it stopped.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await end_starting(False)
            ended = "limit"
            write_question()
            await claude_code_paid.end_calls(emit, names, ended_calls)
            note = ("\n\n" if said else "") + claude_code_paid.STOPPED
            await emit({"type": "assistant_delta", "text": note})
            text = "".join(said).strip() + note
            brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                     root=question.slot.root, version=question.slot.version)
            await _done(brain, session_id, emit, text, {}, opts)
            await claude_code_paid.say_refused(emit, meter.stopped)
            return text
        if asking not in done:
            # Stop: the connection closes, and the program interrupts the answer and keeps the session.
            asking.cancel()
            with contextlib.suppress(BaseException):
                await asking
            await end_starting(False)
            ended = "stopped"
            write_question()
            if state["merging"]:
                # Stopped while its finished work was being merged: the answer never says it is live.
                note = "\n\n" + freechat.landed_words({"landed": False, "clash": True})
                said.append(note)
                await emit({"type": "assistant_delta", "text": note})
            return await brain._abandon(session_id, said, said, emit, question.slot)
        try:
            got = asking.result()
        except (OneUnavailable, OneRefused) as exc:
            words = str(exc)
            await end_starting(False, "" if words.startswith("not-connected") else words)
            log.warning("a chat's turn on Claude Code could not be answered: %s", words)
            write_question()
            if words.startswith("not-connected-rouh"):
                note = ("Rouh's Claude Code connection is not signed in, so this chat cannot be answered by Claude Code. "
                        "Sign it in again under **Anatomy, Connections**, or turn on **Answer "
                        "with API** in Chat Options (Settings, beside the message box) to have it answered by the API.")
            elif words.startswith("not-connected"):
                note = ("Your Claude subscription is not connected, so this chat cannot be answered by Claude Code. "
                        "Connect it again at /free, or turn on **Answer with API** in Chat Options (Settings, beside "
                        "the message box).")
            else:
                await emit({"type": "error", "fatal": False, "lasting": True,
                            "message": could_not_answer(words),
                            "details": error_details.of_text(words, service="Claude Code", where="chat answer, Claude Code")})
                text = "".join(said).strip()
                if text:
                    brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                             root=question.slot.root, version=question.slot.version)
                return await _done(brain, session_id, emit, text, {}, opts)
            return await _say(brain, session_id, question, emit, note)
        ended = "finished"
        for uid in list(flying):
            await took(uid)
    finally:
        if flying:
            # The answer was cut off before these were read: they wait again, and are the next message.
            put_back(list(flying.values()))
            flying.clear()
        freechat._ANSWERING.discard(session_id)
        if _BRIDGES.get(session_id) is bridge:
            _BRIDGES.pop(session_id, None)
        for task in (asking, stopping):
            if task is not None and not task.done():
                task.cancel()
        if ended != "finished":
            # What the calls of an answer that was stopped or failed cost is counted all the same.
            with contextlib.suppress(BaseException):
                await asyncio.shield(meter.write(status="stopped" if ended != "failed" else "error",
                                                 text="".join(said)))
        if state["sent"] and ended != "finished":
            # The process had the message, whatever became of its answer: the record moves past it, so the next
            # message never sends this exchange again (gap 2 of task 216). Shielded: a turn talked over is
            # cancelled, and this must still be written.
            with contextlib.suppress(BaseException):
                if job:
                    # Work it committed before it was cut off is landed by itself later; work of an answer the
                    # person stopped waits for their next message (`rouh/chat_landings.py`).
                    await asyncio.shield(asyncio.to_thread(chat_landings.ended, who, session_id, ended == "stopped"))
                await asyncio.shield(asyncio.to_thread(_seen, who, session_id, record, state["session"], now_applied,
                                                         parents=parents_now))
    if on_sentence is not None and spoken["buffer"].strip():
        await on_sentence(spoken["buffer"].strip())
    text = "".join(said).strip() or str(got.get("text") or "").strip()
    landed = freechat.landed_words(got.get("landed"), chat_landings.AGAIN)
    if job:
        await asyncio.to_thread(chat_landings.answered, who, session_id, got.get("landed"))
    if landed:
        landed = ("\n\n" if text else "") + landed
        text += landed
        await emit({"type": "assistant_delta", "text": landed})
    if got.get("error") and str(got["error"]).strip() not in text:
        error = ("\n\n" if text else "") + "**Claude Code stopped:** " + plain_failure.words(str(got["error"]).strip())
        text += error
        await emit({"type": "assistant_delta", "text": error})
    write_question()
    if text:
        brain.memory.add_message(session_id, "assistant", plan_lines.blocks(text),
                                 root=question.slot.root, version=question.slot.version)
    await asyncio.to_thread(_seen, who, session_id, record, str(got.get("session") or state["session"]), now_applied,
                            got, opts, rewind, parents=parents_now)
    if trace is not None:
        # How the answer's process was found, for the turn's timing record: started ahead of the message (`warm`,
        # "open" or "spare"), live from an earlier message, resumed or started new for it.
        ahead = got.get("warm") if isinstance(got.get("warm"), dict) else None
        trace.process = {"how": ("ready_" + str(ahead.get("how") or "open")) if ahead else
                         "live" if got.get("live") else "resumed" if got.get("resumed") else "new",
                         **({"ready_s": ahead.get("ready_s")} if ahead else {})}
    await meter.write(got=got, effort=opts["effort"], text=text)
    # The next new chat's process, now that this one has answered (`warm_spare`): its own chat's turn has taken it.
    if who is not None:
        spare = asyncio.ensure_future(warm_spare(brain, who))
        spare.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
    return await _done(brain, session_id, emit, text, got, opts, record)


# Imported last: `claude_code_chats` imports this module at its own bottom, so either loads first.
from .claude_code_chats_warm import _WARM, warm_spare  # noqa: E402
