"""A stand-in for the Messages API, so a test can read what was really sent.

Rouh talks to the model through Anthropic's own SDK, and the SDK is what
turns a message into bytes on the wire. A test that replaces `run_turn`, or
patches the client, never sees those bytes: it proves that Rouh meant to send
a picture, not that a picture was sent.

So this is a real HTTP server that speaks enough of `POST /v1/messages` to be
the other end of that SDK. Point `ANTHROPIC_BASE_URL` at it and Rouh is
unchanged - same client, same serialisation, same streaming - while every
request body lands in a directory as a file the test can open.

The reply is not fixed text. It is written from what actually arrived: the
sizes and digests of the images, the words found inside the PDF, the first line
of each text file. That is what lets a browser test assert on screen that the
file reached the model, rather than asserting it against a mock it wrote itself.

It also calls a tool when the person's own words tell it to. A line like

    TOOL delegate_task {"task": "sleep 600", "title": "A long job"}

typed into the box comes back as a real `tool_use` block (with `"__plan": "words"` among its
arguments, those words are written as text before it, the plan line of `first-line`), so a test can drive a
whole tool turn - Rouh runs the tool, sends the result back, and this answers
in words - without a real model deciding anything. The words the test types are
the trigger, so the test reads as what the person did. Several `TOOL` lines in
one message are called one after another, a round each, the way a real model
reads something and then draws it.

And it stands in for Anthropic's web search and web fetch, and it stands in for
them honestly: it applies the rule that broke them. A server tool is only the
model's to call when its `allowed_callers` says `direct`. Without that, and
with a code execution tool declared beside it, the tool exists only as a
function inside the code sandbox, and that sandbox has no network - which is
exactly why Rouh answered a question about today's prices from memory. So
when the tools in the request are wrong this server refuses to search and says
it is answering from memory, and when they are right it really fetches the page
over HTTP and answers out of the bytes that came back. A test can then tell the
two apart from the screen.

And it has a context window, as the real one does: a request longer than the
model it names can read is refused with the real API's own 400 and its own
words (`too_long`), so what a reader is told about a page too big for the
model can be seen on screen.

And it has a prompt cache, as the real one does, kept by the same rule: a
prefix is written at the blocks marked `cache_control` and read back by a later
request whose prompt is the same up to there, byte for byte (`cache_usage`).
The usage on every reply says what was read, what was written and what was
sent at the full price, and every request's numbers are also written down one
line each beside the requests (`usage_file`). A change that moves a breakpoint,
or puts something in front of one that changes between requests, shows here as
it would on the bill.

    python -m rouh.testing.fake_model --port 8099 --record /tmp/requests

Everything is here behind one door, and each part is a module beside this one: how a request is read
(`fake_model_reading.py`), what its words ask for (`fake_model_cues.py`), what the API would refuse in it
and its prompt cache would bill (`fake_model_cache.py`), the web (`fake_model_web.py`), Rouh's side errands
in one table (`fake_model_errands.py`) and the events themselves (`fake_model_wire.py`). This file has the
server that puts them together, and every name they hold can be read from here.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import re
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..turnmarks import CUT_OFF_MID_THOUGHT, STILL_THINKING
# Every name the stand-in has, wherever it now lives.
from .fake_model_cache import (  # noqa: F401
    _GENERATION, _generation, refuses, _thinks_always, BYTES_A_TOKEN, _attached_bytes, context_window,
    too_long, MOST_BREAKPOINTS, LOOKBACK, MIN_CACHED, TTL_SECONDS, _cached, _ttl_of, _positions,
    CITATION_NULLABLE, citation_refusal, server_call_refusal, as_read, NO_SYSTEM_MESSAGES,
    system_message_refusal, cache_refusal, cache_usage, usage_file,
)
from .fake_model_cues import (  # noqa: F401
    TOOL_LINE, REPLY_LINE, TOGETHER_LINE, OVERLOAD_LINE, BADREQUEST_LINE, SPENTCAP_LINE, SPENTCAP_WORDS,
    DROP_LINE, THINKING, thinking_asked_for, HANG_LINE, HANG_SECONDS, MARK_INSTRUCTION, MARKS_BY_WORD,
    MARK_WORDS, turn_mark, _overloads, BUSY_FILE, failing, _drops, dropping, SLOW_MARK, SLOW_ANSWER,
    NOTES_LINE, asks_for_notes, notes_said, SLOW_WORD_SECONDS, LONG_LINE, asks_for_long, long_answer,
    is_slow, tool_lines, wanted_tool, wanted_tools, _typed_calls, offered_tools, REMIND_ME, REMIND_AT,
    REMIND_IN, a_reminder_asked, reminder_said, clock_answer, an_offer_of_work,
)
from .fake_model_errands import (  # noqa: F401
    NAMING, TITLE_EMOJI, TITLE_DEFAULT, TITLE_SKIP, TITLE_FILE, is_naming, a_title, TRIAGE, TRIAGE_FILE,
    TRIAGE_KINDS, is_triage, a_decision, STEP_NAMING, is_step_naming, step_names, TRIAL_TESTER,
    TESTER_REFUSES, is_trial_step, tester_refuses, COMPUTER_STEP, is_computer_step, CHAT_CHECK,
    is_chat_check, a_chat_check, a_viber_step, a_computer_step, a_trial_step, FILING, FILING_FILE,
    FILING_SKIP, is_filing, _filing_words, a_filing, SUMMING, SUMMARY_FILE, is_summing, a_summary, PHONE,
    PHONE_FILE, PHONE_SLOW_S, is_phone, a_phone_answer, TITLING, TITLING_FILE, is_titling, a_reminder_title,
    HEARTBEAT_CHECKING, HEARTBEAT_CHECK_FILE, is_heartbeat_checking, a_heartbeat_check, RECALL_PICK,
    RECALL_PICK_FILE, RECALL_SLOW, RECALL_SLOW_S, is_recall_pick, a_recall_pick, CLUSTER_NAMING,
    CLUSTER_FILE, is_cluster_naming, a_cluster_naming, SHAPED_FILE, is_shaped, a_shaped_answer, REVISING, REVISE_FILE, is_revising, a_revision,
    SPLITTING, SPLIT_FILE, is_splitting, a_split, BRIEF_WORLD, BRIEF_AI, BRIEF_HISTORY, BRIEF_SLACK,
    BRIEF_FILE, is_briefing, a_slack_reading, a_history_pick, a_brief_part, errands_in,
)
from .fake_model_errands_pages import (  # noqa: F401
    SPACE_WORK, is_space_work, a_space_plan, PAGE_WORK, is_page_work, a_page_plan, COMMENT_PASS, PASS_FILE,
    _THREAD, _MESSAGE, _ELEMENT, _WORDS, _OPTIONS, _PART, _PERSON, _FILE, is_comment_pass, a_comment_pass,
    SOURCES, SOURCES_FILE, is_sources, a_sources, PAGE_LISTEN, PAGE_LISTEN_FILE, LISTEN_PART_S,
    is_page_listen, a_narration, DEFINE, DEFINE_FILE, DEFINE_WAIT_S, is_defining, a_definition,
    PICTURE_PROMPT, PICTURE_PROMPT_FILE, is_picture_prompt, a_picture_prompt, CONTACT_PICTURE,
    CONTACT_PICTURE_FILE, is_contact_picture, a_contact_picture, GENE_WRITER, GENE_EVAL, GENE_MATCH,
    GENE_LOG_FILE, SECOND_NAME, is_gene_log, a_gene_log_answer, GENE_ASK, GENE_ASK_FILE, is_gene_question,
    a_gene_answer,
)
from .fake_model_errands_people import (  # noqa: F401
    MEETING_BRIEFING, MEETING_BRIEF_FILE, MEETING_BRIEF_CORRECTED, MEETING_BRIEF_FACTS, is_meeting_briefing,
    a_meeting_brief, MEETING_SLACK, MEETING_SLACK_FILE, is_meeting_slack, a_meeting_slack, MEETING_NEXT,
    MEETING_NEXT_FILE, is_meeting_next, a_meeting_next, SLACK_PROMISES, SLACK_PROMISES_FILE, _WEEKDAYS,
    _KEPT_WORDS, is_slack_promises, a_slack_promises, SLACK_DECISIONS, SLACK_DECISIONS_FILE, _DECIDED,
    is_slack_decisions, a_slack_decisions, ANSWERED, ANSWERED_FILE, _DECIDING, is_answered, an_answered,
    GATE, GATE_FILE, is_gate, a_gate, JOB_REQUEST, JOB_REQUEST_FILE, is_job_request, a_job_request,
    ACTION_READ, ACTION_READ_FILE, ACTION_ASK, ACTION_ASK_FILE, _HANDS, is_action_read, is_action_ask,
    an_action_read, an_action_answer, MEETING_PICK, MEETING_PICK_FILE, is_meeting_pick, a_meeting_pick,
)
from .fake_model_reading import (  # noqa: F401
    OWNER, ME, _MARKS, _owned, says, partition, _flat, last_user_text, last_user_blocks, MAIL_BRIEF,
    MAIL_BACK, CASE_BRIEF, is_mail_brief, is_clock_note, STEP_NOTE, is_step_note,
)
from .fake_model_web import (  # noqa: F401
    URL_IN_TEXT, ASKS_THE_WEB, FINDS_NOTHING, SEARCH_FAILS, SEARCHING, SEARCH_SECONDS, search_results,
    _CALL_NUMBER, web_refusal, fetch_page, page_items, MOST_FOUND, web_blocks,
)
from .fake_model_wire import (  # noqa: F401
    _sse, DELTA_USAGE, _call_ids, _block_start, _block_stop, _input_json, _text,
)


def describe(body: dict) -> str:
    """What the last user message carried, in words a test can look for.

    Every fact here is read out of the request itself, so if the file did not
    arrive the sentence cannot mention it.

    The blocks come from `last_user_blocks`, which reads a message whose content
    is a plain string as one text block. A turn spoken to Rouh carries blocks;
    a question typed into the Ask AI drawer on a workspace page carries a string,
    which this used to describe as "nothing" - the stand-in saying the question
    had not arrived when it had.
    """
    said: list[str] = []
    for block in last_user_blocks(body):
        kind = block.get("type")
        if kind == "image":
            raw = base64.b64decode(block.get("source", {}).get("data", ""))
            said.append(
                f"image {block['source'].get('media_type', '?')} "
                f"{len(raw)} bytes sha256:{hashlib.sha256(raw).hexdigest()[:16]}"
            )
        elif kind == "document":
            raw = base64.b64decode(block.get("source", {}).get("data", ""))
            # The words a PDF draws are in plain view between brackets in
            # its content stream, which is enough to prove the pages came
            # across rather than a path to them.
            words = b" ".join(re.findall(rb"\(([ -~]{3,})\)", raw)[:8]).decode("ascii", "replace")
            said.append(
                f"document application/pdf {len(raw)} bytes "
                f"sha256:{hashlib.sha256(raw).hexdigest()[:16]} reading {words}"
            )
        elif kind == "text":
            # The whole block on one line, not its first line: a text file
            # arrives under a heading that names it, and the words of the
            # file itself are below that.
            flat = " ".join((block.get("text") or "").split())
            said.append("text " + flat[:400])
        elif kind == "tool_result":
            # What a tool handed back, on its way to the model. A real model
            # would read this and answer out of it, so saying it back is what
            # lets a browser test see a tool's answer arrive on the screen
            # rather than only on the tool's own chip, which is one truncated
            # line.
            said.append("tool result " + _flat(block.get("content"))[:1200])
    return "I received: " + ("; ".join(said) if said else "nothing")


def build_app(record_dir: str) -> FastAPI:
    app = FastAPI()
    os.makedirs(record_dir, exist_ok=True)

    # A key is judged by its own words, the way the first run's brain screen meets real ones
    # (`rouh/web/firstrun.py`): one with WRONG in it is a key Anthropic does not know, and one
    # with NOCREDIT in it is a right key on an account with no credit.
    def _refused_key(request: Request, asking: bool):
        key = request.headers.get("x-api-key", "")
        if "WRONG" in key:
            return JSONResponse(status_code=401, content={
                "type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
        if asking and "NOCREDIT" in key:
            return JSONResponse(status_code=400, content={"type": "error", "error": {
                "type": "invalid_request_error",
                "message": "Your credit balance is too low to access the Anthropic API. Please go to "
                           "Plans & Billing to upgrade or purchase credits."}})
        return None

    @app.get("/v1/models")
    async def models_list(request: Request):
        refused = _refused_key(request, asking=False)
        if refused is not None:
            return refused
        return JSONResponse({"data": [{"type": "model", "id": "claude-haiku-4-5", "display_name": "Claude Haiku 4.5",
                                       "created_at": "2025-10-01T00:00:00Z"}],
                             "has_more": False, "first_id": "claude-haiku-4-5", "last_id": "claude-haiku-4-5"})

    @app.post("/v1/messages")
    async def messages(request: Request):
        raw = await request.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        # The request as it went, for its cache and its refusals, and as the model reads it,
        # for the answer: a system message inside `messages` is read as more system prompt.
        wire = body
        body = as_read(body)
        refused = _refused_key(request, asking=True)
        if refused is not None:
            return refused
        # The errands this request is, asked in the table's own order: the first of them names its
        # recording and, but for a comment pass, writes the reply (`fake_model_errands.py`).
        errands = errands_in(body)
        for one in errands:
            seconds = one.wait(body) if one.wait else 0
            if seconds:
                await asyncio.sleep(seconds)
        kinds = {one.is_it for one in errands}
        naming, passing, listening = (is_it in kinds for is_it in (is_naming, is_comment_pass, is_page_listen))
        errand = bool(errands)
        # Written whole and unparsed: the point of this server is the bytes.
        #
        # A naming request is written under a name of its own. It is a side
        # errand that follows a turn rather than part of one, and it lands
        # whenever the model gets round to it, so a test reading "the last
        # request" for the picture it attached must not be handed the request
        # that asked for a title instead. `Live.model_requests` reads the
        # turns and `Live.title_requests` reads these.
        lead = errands[0].lead if errands else ""
        name = f"{lead}{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
        with open(os.path.join(record_dir, name), "wb") as fh:
            fh.write(raw)
        # Written down first and refused second, on purpose: the request that
        # was refused is the one somebody will have to read. That is true of
        # both kinds of refusal below.
        why = (refuses(body) or too_long(raw, body) or cache_refusal(wire)
               or system_message_refusal(wire) or server_call_refusal(body) or citation_refusal(body))
        if why:
            return JSONResponse(status_code=400, content={
                "type": "error",
                "error": {"type": "invalid_request_error", "message": why},
            })
        # A refusal a test asked for in words, for the retries: a test about
        # them is a test about how many identical bodies went out.
        trouble = None if naming else failing(body)
        if trouble is None and not naming and os.path.exists(os.path.join(record_dir, BUSY_FILE)):
            # The whole model busy, whatever is typed, while `BUSY` is in the records folder: for a
            # tester who types ordinary words (task 232, R3).
            trouble = (529, "overloaded_error", "overloaded_error")
        if trouble is not None:
            status, kind, words = trouble
            return JSONResponse(
                {"type": "error", "error": {"type": kind, "message": words}},
                status_code=status,
                # Nothing is waited out in a test that can help it.
                headers={"retry-after": "0"})
        # What this request reads out of the cache and writes to it, worked
        # out once it is certain to be answered, because a refused request
        # caches nothing. Written down a line each, beside the requests.
        cached = cache_usage(wire)
        with open(usage_file(record_dir), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "file": name, "model": body.get("model") or "",
                "breakpoints": sum(1 for _d, _s, ttl in _positions(wire) if ttl),
                **cached}) + "\n")
        # Worked out before the stream opens, because by the time it is open
        # the status has already gone out as 200 and cannot be taken back -
        # which is the point of it.
        drop = "" if errand else dropping(body)
        hanging = not errand and bool(HANG_LINE.search(
            " ".join(b.get("text") or "" for b in last_user_blocks(body)
                     if b.get("type") == "text")))
        answer = next((one.answer for one in errands if one.answer is not None), None)
        reply = (answer(body) if answer is not None
                 else clock_answer(body) or reminder_said(body) or describe(body))
        if not errand and asks_for_notes(body):
            reply = notes_said(body)
        if not errand and not naming:
            reply += an_offer_of_work(body)
        if not errand and asks_for_long(body):
            reply = long_answer()
        # The words a test wants Rouh's answer to be, typed on a line of their own:
        # "REPLY: Once it's done I'll email her." A real model writes its own; this
        # lets a test give Rouh a sentence to have said, after any TOOL lines run.
        told = None if errand else REPLY_LINE.search(_typed_calls(body)[2])
        if told:
            # A written "\n" is a new line, so a test can give an answer of several lines from one box,
            # such as one ending with suggested replies (`rouh/suggested_replies.py`).
            reply = told.group(1).strip().replace("\\n", "\n")
        # Whether the person had finished asking, which the real model answers
        # with the first character of its reply (`rouh/turnmarks.py`). An
        # unfinished one writes the mark and nothing else at all: no words, no
        # tool, no thinking, and nothing for Rouh to say or store.
        mark = "" if errand else turn_mark(body)
        unfinished = mark in (CUT_OFF_MID_THOUGHT, STILL_THINKING)
        # Both ways a test drives this, worked out before the stream opens.
        # A `TOOL ...` line is the most deliberate of the two, so it wins.
        calls = [] if (errand or unfinished) else wanted_tools(body)
        if passing:
            calls = [("answer_comments", a_comment_pass(body))]
        call = calls[0] if calls else None
        thinks = not errand and not unfinished and thinking_asked_for(body)
        web = ([] if (errand or unfinished or call is not None)
               else list(web_blocks(body, 1 if thinks else 0)))
        slow = (not errand and not unfinished and call is None and not web
                and is_slow(body))
        if slow:
            reply = SLOW_ANSWER
        if unfinished:
            reply = mark
        elif mark:
            reply = f"{mark} {reply}"
        # The API's own safety stop: nothing written, and why it stopped.
        stop = "refusal" if tester_refuses(body) else "end_turn"
        if stop == "refusal":
            reply = ""

        # The last word on the usage, which is the one the SDK keeps: the
        # three totals, the way the real API repeats them at the end.
        delta_usage = {**DELTA_USAGE, **{k: v for k, v in cached.items()
                                         if k != "cache_creation"}}
        # And what was written, about four characters a token, rather than
        # one: the cost of a turn and the log of requests (`rouh/llmlog.py`)
        # then have a sensible number to show for it in a world.
        written = (len(reply) + (len(THINKING) if thinks else 0)
                   + sum(len(json.dumps(args)) for _, args in calls))
        delta_usage["output_tokens"] = max(1, written // 4)

        if errand and not body.get("stream"):
            # Asked without a stream, as Synapse asks Claude for a structured answer (`synapse/ai.py`,
            # automatic recall's second reader): the whole message at once, as the real API sends it.
            return JSONResponse({
                "id": "msg_fake", "type": "message", "role": "assistant",
                "model": body.get("model", "claude-sonnet-5"),
                "content": [{"type": "text", "text": reply}],
                "stop_reason": "end_turn", "stop_sequence": None,
                "usage": {**{k: v for k, v in cached.items() if k != "cache_creation"},
                          "output_tokens": delta_usage["output_tokens"]}})

        def stream():
            start = {
                "type": "message_start",
                "message": {
                    "id": "msg_fake", "type": "message", "role": "assistant",
                    "model": body.get("model", "claude-sonnet-5"), "content": [],
                    "stop_reason": None, "stop_sequence": None,
                    "usage": {**cached, "output_tokens": 1},
                },
            }
            yield _sse("message_start", start)
            if drop:
                # Broken inside the stream, before a word of the reply. The
                # event is the shape the real API sends and the SDK turns it
                # into an `APIStatusError` whose status_code is 200, because
                # that is what this response's status is.
                kind, words = drop, drop
                if drop == "prompt_too_long_error":
                    kind = "invalid_request_error"
                    words = "prompt is too long: 1344192 tokens > 1000000 maximum"
                yield _sse("error", {
                    "type": "error",
                    "error": {"details": None, "type": kind, "message": words},
                    "request_id": "req_fake_dropped"})
                return
            # Thinking comes first in a real reply, before the words and
            # before any tool call, and it streams as `thinking_delta` and not
            # as `text_delta`. That difference is the whole of what keeps it
            # out of the voice, so this sends it the way the API does.
            if thinks:
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": 0,
                    "content_block": {"type": "thinking", "thinking": "",
                                      "signature": ""}})
                yield _sse("content_block_delta", {
                    "type": "content_block_delta", "index": 0,
                    "delta": {"type": "thinking_delta", "thinking": THINKING}})
                yield _sse("content_block_delta", {
                    "type": "content_block_delta", "index": 0,
                    "delta": {"type": "signature_delta", "signature": "fake-signature"}})
                yield _sse("content_block_stop", {"type": "content_block_stop", "index": 0})
            if hanging:
                # The turn is open and stays open. Nothing more is written, so
                # the server that is holding it is still holding it when a test
                # kills it, which is the whole point.
                time.sleep(HANG_SECONDS)
                return
            at = 1 if thinks else 0
            # A plan line before the step, as the rule `first-line` asks of a real model: a call typed
            # with `"__plan": "Checking whether the invoice was paid."` in its arguments has those words
            # written first, as text, and the argument left out of the call itself.
            plans = [str(a.pop("__plan")) for _n, a in calls if isinstance(a, dict) and "__plan" in a]
            if plans:
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": at,
                    "content_block": {"type": "text", "text": ""}})
                yield _sse("content_block_delta", {
                    "type": "content_block_delta", "index": at,
                    "delta": {"type": "text_delta", "text": " ".join(plans)}})
                yield _sse("content_block_stop", {"type": "content_block_stop", "index": at})
                at += 1
            for n, (name, args) in enumerate(calls):
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": at + n,
                    "content_block": {"type": "tool_use", "id": next(_call_ids),
                                      "name": name, "input": {}}})
                # The input streams in as JSON text, the way the real API sends
                # it, so the SDK puts the block back together rather than being
                # handed one already assembled.
                yield _sse("content_block_delta", {
                    "type": "content_block_delta", "index": at + n,
                    "delta": {"type": "input_json_delta",
                              "partial_json": json.dumps(args)}})
                yield _sse("content_block_stop", {"type": "content_block_stop",
                                                  "index": at + n})
            if calls:
                yield _sse("message_delta", {
                    "type": "message_delta",
                    "delta": {"stop_reason": "tool_use", "stop_sequence": None},
                    "usage": delta_usage})
                yield _sse("message_stop", {"type": "message_stop"})
                return
            if web:
                for piece in web:
                    if piece is SEARCHING:
                        time.sleep(SEARCH_SECONDS)
                        continue
                    yield piece
            elif slow:
                # A word at a time, with a real pause between them, so the turn
                # is still being written and still being spoken while a test
                # reaches for Escape. Starlette runs a sync generator in a
                # thread, so sleeping here holds up nothing but this response.
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": at,
                    "content_block": {"type": "text", "text": ""}})
                for word in reply.split(" "):
                    yield _sse("content_block_delta", {
                        "type": "content_block_delta", "index": at,
                        "delta": {"type": "text_delta", "text": word + " "}})
                    time.sleep(SLOW_WORD_SECONDS)
                yield _sse("content_block_stop", {"type": "content_block_stop", "index": at})
            elif listening:
                # A part at a time, as a narration of a long page comes from a real model.
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": at,
                    "content_block": {"type": "text", "text": ""}})
                for piece in re.split(r'(?<=\}), (?=\{"say")', reply):
                    time.sleep(LISTEN_PART_S)
                    yield _sse("content_block_delta", {
                        "type": "content_block_delta", "index": at,
                        "delta": {"type": "text_delta", "text": piece + ", "}})
                yield _sse("content_block_stop", {"type": "content_block_stop", "index": at})
            else:
                yield _sse("content_block_start", {
                    "type": "content_block_start", "index": at,
                    "content_block": {"type": "text", "text": ""}})
                yield _sse("content_block_delta", {
                    "type": "content_block_delta", "index": at,
                    "delta": {"type": "text_delta", "text": reply}})
                yield _sse("content_block_stop", {"type": "content_block_stop", "index": at})
            yield _sse("message_delta", {
                "type": "message_delta",
                "delta": {"stop_reason": stop, "stop_sequence": None},
                "usage": delta_usage})
            yield _sse("message_stop", {"type": "message_stop"})

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--record", required=True)
    args = ap.parse_args()
    uvicorn.run(build_app(args.record), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
