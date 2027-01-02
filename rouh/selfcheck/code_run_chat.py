"""The code run chat keeps its Claude Code session in step with the chat.

Petar, 4 December 2026 (task 216), after an audit of the chat answered by a live Claude Code session
(`rouh/claude_code_chats.py`, `one/claude_live.py`): "fix all of those", with tests on a stand-in Claude Code
that can be stopped, so they stay fixed. The stand-in is the program's own (`one/tests/fake_claude.py`): a
live process that answers message after message, can be interrupted, folds in a message written while it
answers, says back every message it takes, shortens on /compact, forks, and counts tokens and list price for
its whole process as the real one does (Claude Code 2.1.316, watched that day).

These hold, on the one program's pool of live sessions and on the core's record of each chat:

- a stopped answer keeps the session and its process, and the next message carries on from it;
- a message written while it answers is folded into that answer;
- each turn's cost is that turn's, never the process's running total, and a turn says whether it was paid on a
  subscription ("plan", no price shown) or an API key ("api"), from what Claude Code said it answers with;
- a session that cannot be carried on is started fresh with the conversation, never knowing nothing;
- a side question (/btw) leaves the session exactly as it was; /compact is said, never silent;
- a sign-in that ran out is said as "not connected", so the chat says how to connect again;
- the core's record moves past every message the session was given, whatever became of its answer, and a
  new session is given the conversation a turn on the API reads (a fork's parent chat with it);
- the chat's commands are told apart from its words, and a chat that is not an administrator's is never
  told it has Rouh's tools.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

from . import check, expect

CODE = Path(__file__).resolve().parent.parent.parent
FAKE = CODE / "one" / "tests" / "fake_claude.py"


def _pool():
    from one import claude_live

    root = Path(tempfile.mkdtemp(prefix="rouh-check-live-"))
    fake = root / "claude"
    fake.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE} \"$@\"\n")
    fake.chmod(0o755)
    settings = types.SimpleNamespace(claude=str(fake), data=str(root), runs_dir=str(root), workspace="",
                                     access="full", socket=str(root / "s.sock"))
    signed = root / "free-chat" / "users" / "u1" / "claude"
    signed.mkdir(parents=True, exist_ok=True)
    (signed / ".fake-signed-in").touch()
    return claude_live.Pool(settings, None, {})


def _t(words: str) -> list[dict]:
    return [{"type": "text", "text": words}]


@check("code_run_chat", "a code run chat's session survives Stop, steering, loss and side questions",
       "on a stand-in Claude Code: Stop keeps the session and the next message carries on; a message sent while "
       "it answers is folded in; each turn costs its own; a lost session is told the conversation; /btw leaves the "
       "session as it was; /compact is said; a sign-in that ran out says not connected")
def live_pool() -> None:
    expect(FAKE.is_file(), f"the stand-in Claude Code is not at {FAKE}")
    os.environ["FAKE_CLAUDE_WORD_SECONDS"] = "0.15"
    from one import rules

    async def go() -> None:
        pool = _pool()
        events: list[dict] = []
        push = events.append
        try:
            a = await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("hello one"), push=push)
            expect("start of our session" in a["text"], f"the first answer was {a['text'][:120]!r}")
            expect(any(e.get("k") == "sent" for e in events), "the program never said the session had the message")
            session = a["session"]
            b = await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("second"), session=session,
                                push=push)
            expect(b["live"], "the second message did not reach the same live process")
            expect(abs(b["list_usd"] - 0.02) < 1e-6, f"the second turn cost {b['list_usd']}, not its own 0.02")
            # Paid how, from what Claude Code said it answers with: a subscription's sign-in is "plan".
            expect(a.get("billing") == "plan" and b.get("billing") == "plan",
                   f"a subscription's turns were said paid by {a.get('billing')!r} and {b.get('billing')!r}, not plan")
            # Steering: written while it answers, folded into the same answer.
            turn = asyncio.ensure_future(pool.turn(chat_id="c1", user="u1", connection="own",
                                                   message=_t("SLOW third"), session=session, push=push))
            await asyncio.sleep(0.6)
            took = await pool.steer(chat_id="c1", user="u1", message=_t("steered words"))
            c = await turn
            expect(took and "steered words" in c["text"], f"the steered message was not folded in: {c['text'][:200]!r}")
            # Stop: the answer is interrupted, the process and the session go on.
            turn = asyncio.ensure_future(pool.turn(chat_id="c1", user="u1", connection="own",
                                                   message=_t("SLOW fourth"), session=session, push=push))
            await asyncio.sleep(0.6)
            turn.cancel()
            try:
                await turn
            except asyncio.CancelledError:
                pass
            d = await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("fifth"), session=session,
                                push=push)
            expect(d["live"], "after Stop the process was not kept")
            expect("Before that you said: SLOW fourth" in d["text"], f"after Stop the session lost its place: {d['text'][:200]!r}")
            # /compact is said.
            events.clear()
            await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("/compact"), session=session,
                            push=push)
            expect(any(e.get("k") == "compacted" for e in events), "/compact was not said")
            # /btw: a fork; the session itself does not keep it.
            f = await pool.btw(chat_id="c1", user="u1", connection="own", message=_t("BTWWORDS what colour"),
                               session=session, push=push)
            expect(f["forked"] and f["session"] != session, "/btw did not run on a fork of the session")
            g = await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("after the fork"),
                                session=session, push=push)
            expect("BTWWORDS" not in g["text"], f"the session kept the side question: {g['text'][:200]!r}")
            # A lost session: started fresh, told the conversation.
            await pool.close(user="u1", chats=["c1"])
            h = await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("after a loss"),
                                session="00000000-0000-4000-8000-000000000000", push=push,
                                history="The person: earlier words")
            expect(h["lost"] and "given the conversation so far" in h["text"],
                   f"a lost session was not told the conversation: {h['text'][:200]!r}")
            # A sign-in that ran out.
            try:
                await pool.turn(chat_id="c1", user="u1", connection="own", message=_t("SIGNEDOUT"),
                                session=h["session"], push=push)
                expect(False, "a sign-in that ran out was answered as if nothing was wrong")
            except rules.Refused as exc:
                expect(str(exc).startswith("not-connected"), f"a sign-in that ran out said {exc}")
        finally:
            await pool.close(user="u1")

    asyncio.run(asyncio.wait_for(go(), 120))


def _say(chat_id: str, *lines: str) -> None:
    from rouh.models.memory import TranscriptMessage

    for i, text in enumerate(lines):
        mine = i % 2 == 0
        TranscriptMessage.objects.create(session_id=chat_id, ts=time.time(), role="user" if mine else "assistant",
                                         content=json.dumps(text if mine else [{"type": "text", "text": text}]))


@check("code_run_chat", "the chat's record of what its session has seen stays in step",
       "the record moves past every message the session was given; a session that carries on is sent only what "
       "came since; a new one the conversation a turn on the API reads, a fork's parent with it; /new starts from "
       "the next message; a deleted chat's record goes", needs_db=True)
def session_record() -> None:
    from rouh import claude_code_chats as cc, conversations, forks
    from rouh.runtime import memory

    brain = types.SimpleNamespace(memory=memory, cfg=None)
    who = types.SimpleNamespace(org_id="", user_id="selfcheck-cc")
    chat = "chat-selfcheck-cc-" + str(int(time.time() * 1000))
    conversations.ensure_chat(chat)
    _say(chat, "the parent says plums", "Noted, plums.")
    expect("plums" in cc._missed(brain, chat, {}), "a new session is not told the conversation")
    record: dict = {}
    cc._seen(who, chat, record, "11111111-1111-4111-8111-111111111111", {"model": "m"})
    expect(cc._missed(brain, chat, cc._record(who, chat)) == "", "a session is sent what it has seen again")
    _say(chat, "and figs", "Figs too.")
    expect("figs" in cc._missed(brain, chat, cc._record(who, chat)) and
           "plums" not in cc._missed(brain, chat, cc._record(who, chat)),
           "a session that carries on is not sent only what came since")
    fork = forks.make(chat)
    expect("plums" in cc._missed(brain, fork, {}), "a fork's new session is not told its parent's conversation")
    expect(cc._parents_due(brain, fork, {})[0] == "", "a fork's new session is told its parents twice")
    # A fork's session that carries on without its parents (started before it was told them) is told them, once.
    late = {"session": "22222222-2222-4222-8222-222222222222", "upto": 0}
    due, now = cc._parents_due(brain, fork, late)
    expect("plums" in due and now and now[0][0] == chat, "a fork's session that was never told its parent is not")
    expect(cc._parents_due(brain, fork, dict(late, parents=now))[0] == "", "a fork's session is told its parent again")
    cc._after_command(who, chat, "/new", True)
    expect(cc._missed(brain, chat, cc._record(who, chat)) == "", "after /new the session is sent the old conversation")
    asyncio.run(cc.forget_chats(who, [chat]))
    expect(cc._record(who, chat) == {}, "a deleted chat's record is still kept")


@check("code_run_chat", "the chat's commands and tools are said truly",
       "Rouh's commands are told apart from words and from paths; anybody's chat but an administrator's is told "
       "it has no Rouh tools; a tool's picture reaches Claude Code as a picture")
def commands_and_words() -> None:
    from rouh import claude_code_chats as cc

    expect(cc.command_of("/usage") == ("/usage", ""), "/usage is not a command")
    expect(cc.command_of("/model sonnet") == ("/model", "sonnet"), "/model sonnet is not read")
    expect(cc.command_of("what is /usage") is None, "words with a slash were taken for a command")
    expect(cc.bare_of("/context") and not cc.bare_of("/home/rouh/file"), "Claude Code's own commands or paths misread")
    own = cc.system_for("own", {})
    expect(cc.NO_TOOLS in own and "mcp__rouh__show_on_screen" not in own,
           "a chat on a person's own plan is told it has Rouh's tools")
    expect("mcp__rouh__" in cc.system_for("rouh", {}), "an administrator's chat is not told of Rouh's tools")
    images, rest = cc.pictures_of([{"type": "text", "text": "a shot"},
                                   {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}])
    expect(images == [{"data": "AAAA", "mimeType": "image/png"}] and len(rest) == 2,
           "a tool's picture is not handed on as a picture")


@check("code_run_chat", "a run started from the chat names itself, so its progress card is drawn",
       "a call of Rouh's that starts a run (improve_myself, assistant_job, delegate_task, one_start) is ended with "
       "the run's id, as on the API, whether the bridge saw the tool's answer or only what Claude Code was handed "
       "back, whole, wrapped in words or cut short; any other call, or a failed one, names no run")
def run_card() -> None:
    from rouh import claude_code_chats as cc

    answer = json.dumps({"id": "r-4b97cbc3", "status": "starting", "title": "A change", "workspace": ""})

    async def go() -> None:
        async def call(name, args, emit, call_id=""):
            return answer if name == "improve_myself" else "fine"

        brain = types.SimpleNamespace(tools=types.SimpleNamespace(call=call))
        bridge = cc.Bridge(brain, "chat-x", None, None)
        bridge.saw_call(cc.MCP_PREFIX + "improve_myself", "toolu_1")
        bridge.saw_call(cc.MCP_PREFIX + "read_card", "toolu_2")
        await bridge.call("improve_myself", {"brief": "x"})
        await bridge.call("read_card", {})
        expect(bridge.runs == {"toolu_1": "r-4b97cbc3"}, f"the bridge kept {bridge.runs}, not the run it started")

    asyncio.run(asyncio.wait_for(go(), 20))
    expect(cc.run_of_call("improve_myself", "said differently", True, "r-seen") == "r-seen",
           "the run the bridge saw is not the one named")
    for out in (answer, "Started:\n" + answer, answer[:30] + "…", "<rouh-said>\n" + answer + "\n</rouh-said>"):
        expect(cc.run_of_call("one_start", out, True) == "r-4b97cbc3", f"no run read off {out!r}")
    expect(cc.run_of_call("one_start", answer, False) == "", "a failed call named a run")
    expect(cc.run_of_call("read_card", answer, True) == "", "a call that starts nothing named a run")
    expect(cc.run_of_call("assistant_job", '{"title": "x", "nested": {"id": "not-the-run"}}', True) == "",
           "an id far inside an answer was taken for the run")
    # A run given more work has its card at that message too, live and read back from what was kept (2 January 2027).
    sent = json.dumps({"id": "r-4b97cbc3", "where": "the one program", "sent": "x" * 400, "now": "y" * 7000})[:6000]
    for out in (sent, sent[:160] + "…", "id: r-4b97cbc3"):
        expect(cc.run_of_call("one_say", out, True) == "r-4b97cbc3", f"no run read off {out[:40]!r}")
    expect(cc.run_of_call("one_say", "The one program said no: there is no run 'r-4b97cbc3'", True) == "",
           "words that reached no run named one")


@check("code_run_chat", "a chat's work that collides is handed to its session, merged and landed, or said to be not live",
       "work a chat committed that collides with main is told to the chat's own session in the same answer, merged "
       "there and landed again; with a session that does not merge it, the chat keeps it after two tries; the words after an answer's suggested replies are shown, and work that is "
       "not live is said so in plain words")
def work_that_collides() -> None:
    from one import claude_chat, claude_live
    from rouh import freechat, suggested_replies

    tail = suggested_replies.Tail()
    shown = tail.take("Done.\n<replies mode=\"one\">\nShow it\n</rep") + tail.take("lies>\n\n**Not live yet.** x") + tail.flush()
    expect("Not live yet" in shown and "Show it" not in shown, f"the words after the replies were not shown: {shown!r}")
    said = freechat.landed_words({"landed": False, "clash": True, "reason": "land/pre/cc-x/1"})
    expect(said.startswith("**Not live yet.**") and "land/pre" not in said, f"held work was said as {said!r}")

    landings = [{"landed": False, "clash": True, "reason": "x"}, {"landed": True, "sha": "abc"}]
    told: list[str] = []

    class Checkout:
        async def land(self, words, *, commits_only=False, merged=False):
            expect(merged == bool(told), "a landing after a merge is not checked for conflict markers")
            return landings.pop(0) if len(landings) > 1 else landings[0]

        async def merge_words(self, before=False):
            return "merge it"

        async def tidy(self):
            return True

    async def go() -> None:
        pool = _pool()
        events: list[dict] = []

        async def ask(one, words, got, push, wait):
            told.append(words)
            return True

        pool._ask_more = ask
        one = claude_live.Live("c-clash", "u-one", "rouh", "cc-c-clash")
        one.alive = lambda: True
        one.checkout, got = Checkout(), {}
        await pool._land(one, "x", got, events.append, 30)
        expect(told == ["merge it"] and got["landed"]["landed"] and one.checkout is None,
               f"a clash was not merged and landed: told {told}, {got}")
        expect(any(e.get("k") == "merging" for e in events), "the person was not told it is merging")
        landings[:] = [{"landed": False, "clash": True, "reason": "x"}]
        told.clear()
        one.checkout, got = Checkout(), {}
        Checkout.land = lambda self, words, **k: _soon(landings[0])
        await pool._land(one, "x", got, events.append, 30)
        expect(len(told) == claude_chat.MERGES and got["landed"]["landed"] is False and one.checkout is not None,
               f"a clash nobody merges was tried {len(told)} times and left as {got}")

    asyncio.run(asyncio.wait_for(go(), 30))


async def _soon(value):
    return value
