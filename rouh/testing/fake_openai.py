"""A stand-in for OpenAI's Responses API, so a Luna turn can be driven for real.

The same idea as `fake_model.py`, for the other company: Rouh talks to Luna
through OpenAI's own SDK (`rouh/luna.py`), and a test that patched the client
would prove that Rouh meant to send something, not that it was sent. So this is
a real HTTP server that speaks enough of `POST /v1/responses`, streamed, to be
the far end of that SDK. Point `OPENAI_BASE_URL` at it, give Rouh any
`OPENAI_API_KEY`, and every request body lands in the record directory as a
file named `luna-...json` that can be opened.

It answers the way the stand-in in front of Anthropic does, so the same words
drive both, and it holds Rouh to what the real API would refuse:

- Every reply starts with one of the turn marks when the instructions ask for
  them, and `NOTFINISHED`, `STILLTHINKING` and `THATSALL` in what the person
  said pick which (`rouh/turnmarks.py`).
- `TOOL name {json}` in the person's words comes back as a real function call,
  one a round, the way `fake_model.py` does it.
- `LUNASEARCH some words` runs OpenAI's own web search: a `web_search_call`
  that says what it searched only when it is done, and an answer whose words
  carry `url_citation` annotations to two pages. `LUNAOPEN https://...` opens
  one page instead, which Rouh draws as web_fetch.
- `SLOWLY` writes the answer a word at a time, for the Stop button.
- Synapse's explanations (a JSON shape named `synapse_explanation`) say which
  label and place they were asked about, and a rewrite says how many came
  before it, so each press of 🤷‍♂️ is seen to bring a new one; one asked
  with a question repeats the question, so it is seen to be built around it.
- A function declared with `defer_loading` is only called once it is loaded:
  with OpenAI's own `tool_search` declared, the same response first searches
  for it and loads it, as OpenAI's hosted search does; with the search run
  by the caller (`execution: "client"`), the response is only the search, and
  the call comes once the next request hands back its `tool_search_output`.
  Functions may sit in namespaces, and a call says which it was in.
- A namespace under a name OpenAI keeps for its own tools (`RESERVED`) is
  refused with the real API's words, which is what every Luna turn met on
  26 September 2026 when Rouh's web tools were in a namespace called `web`.
- `DESCRIPTIONLIMIT` refuses any function description over 1,024 characters,
  with the words OpenAI's older APIs used, which is how Rouh's fallback for
  that (`luna.shortened`) is seen working.
- `OVERLOAD n` answers 503 to the next n requests with those words, and
  `DROP n` opens the stream and then fails inside it, the way a response that
  breaks after its headers does.
- Every response carries a reasoning item with encrypted content, and a
  request that hands back one of this server's function calls without the
  reasoning that came with it is refused with the real API's complaint, as is
  a tool output with no call in front of it, a function whose schema is not an
  object, and any field of Anthropic's own (`input_schema`, `cache_control`,
  `system`, `messages`, `max_tokens`) that has strayed into the request.
- The usage says what a real cache would: the part of this request that is the
  same as the one before it was read from the cache, and the rest written.

The Images API is here too, `POST /v1/images/generations` and
`POST /v1/images/edits`: what it draws, and the words that steer it, are at the
top of `fake_openai_pictures.py`.

And enough of the Decisions API, `POST /v1/decisions`, to be the far end of
`llm.decide_model` (the router's choice of tier, Synapse's hosted decisions):

- It takes what OpenAI's reference takes and nothing else: `model` (only
  gpt-6-luna), `input`, and 1 to 400 `questions`, each a predicate, a choice
  of 2 to 255 different values or a score of 2 to 10 levels, with names that
  are each their own. Any other field is refused with the real API's words for
  an unknown parameter, which is what the spec's `purpose` and `state` met.
- `DECIDE <value>` in the input picks that choice or level at 0.8 (or at the probability
  after it, `DECIDE easy 0.95`), `ROUTE CHEAPER` the router's easy at 0.95 and `ROUTE
  SMART` its hard, and a
  predicate at 0.9 for `DECIDE YES`; otherwise the first choice, the lowest
  level and 0.5.
- `DECISIONSDOWN` answers 500 and `DECISIONSREFUSED` 403 with the words this
  key met on 3 October 2026, `DECISIONSSLOW` takes five seconds, so the
  router's fallback to Smart can be seen.
- The usage is input alone, and `output_tokens` 0, as the real API sends it.
- Every request is written to the record directory as `decision-...json`.

    python -m rouh.testing.fake_openai --port 8098 --record /tmp/requests

This file has the server that puts the parts together, and each part is a module beside this one, as the
model stand-in's are: what the API refuses (`fake_openai_rules.py`), the events and the usage
(`fake_openai_events.py`), what is answered (`fake_openai_answers.py`) and the pictures
(`fake_openai_pictures.py`).
"""
from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..turnmarks import CUT_OFF_MID_THOUGHT, STILL_THINKING
from .fake_openai_answers import (
    DROP_LINE, OPEN_LINE, OVERLOAD_LINE, PAGES, SEARCH_LINE, SLOW_ANSWER, SLOW_MARK, SLOW_WORD_SECONDS,
    _decision_answer, _last_user, _texts, claude_errand, countdown, declared, describe, loaded, search_mode,
    shaped_answer, turn_mark, wanted_tool,
)
# Read from here by the stand-in for Claude (`fake_model_errands.a_recall_pick`).
from .fake_openai_answers import recall_pick  # noqa: F401
from .fake_openai_events import _ids, _sse, usage_of
from .fake_openai_pictures import _add_pictures
from .fake_openai_rules import DESCRIPTION_MAX, MODEL, _decision_refuses, _error, refuses


def build_app(record_dir: str) -> FastAPI:
    app = FastAPI()
    os.makedirs(record_dir, exist_ok=True)
    _add_pictures(app, record_dir)

    @app.post("/v1/decisions")
    async def decisions(request: Request):
        raw = await request.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        name = f"decision-{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
        with open(os.path.join(record_dir, name), "wb") as fh:
            fh.write(raw)
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return _error(401, "You didn't provide an API key.", code="invalid_api_key")
        said = json.dumps(body.get("input") or "")
        said = said.split("The new message:")[-1]
        if "DECISIONSREFUSED" in said:
            return _error(403, "Decision API is not enabled for this user.", kind="permission_error")
        if "DECISIONSDOWN" in said:
            return _error(500, "The server had an error while processing your request.", kind="server_error")
        if "DECISIONSSLOW" in said:
            await asyncio.sleep(5)
        why = _decision_refuses(body if isinstance(body, dict) else {})
        if why:
            return _error(400, why)
        tokens = max(1, len(raw) // 4)
        return JSONResponse({"model": MODEL, "answers": [_decision_answer(q, said) for q in body["questions"]],
                             "usage": {"input_tokens": tokens,
                                       "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                                       "output_tokens": 0, "output_tokens_details": {"reasoning_tokens": 0},
                                       "total_tokens": tokens}})

    # A key is judged by its own words, the way the first run's brain screen meets real ones
    # (`rouh/web/firstrun.py`): WRONG in it is a key OpenAI does not know, NOCREDIT a right key
    # on an account with no credit.
    def _refused_key(request: Request, asking: bool):
        key = request.headers.get("authorization", "")
        if "WRONG" in key:
            return _error(401, "Incorrect API key provided. You can find your API key at "
                               "https://platform.openai.com/account/api-keys.", code="invalid_api_key")
        if asking and "NOCREDIT" in key:
            return _error(429, "You exceeded your current quota, please check your plan and billing details.",
                          kind="insufficient_quota", code="insufficient_quota")
        return None

    @app.get("/v1/models")
    async def models_list(request: Request):
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return _error(401, "You didn't provide an API key.", code="invalid_api_key")
        refused = _refused_key(request, asking=False)
        if refused is not None:
            return refused
        return JSONResponse({"object": "list", "data": [{"id": "gpt-4.1-mini", "object": "model", "created": 0,
                                                         "owned_by": "openai"}]})

    @app.post("/v1/responses")
    async def responses(request: Request):
        raw = await request.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        name = f"luna-{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
        with open(os.path.join(record_dir, name), "wb") as fh:
            fh.write(raw)
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return _error(401, "You didn't provide an API key.", code="invalid_api_key")
        refused = _refused_key(request, asking=True)
        if refused is not None:
            return refused
        why = refuses(body)
        if why is None and "DESCRIPTIONLIMIT" in json.dumps(body.get("input") or ""):
            for n, tool in enumerate(body.get("tools") or []):
                said = str(tool.get("description") or "")
                if len(said) > DESCRIPTION_MAX:
                    why = (400, f"Invalid 'tools[{n}].description': string too long. Expected a "
                                f"string with maximum length {DESCRIPTION_MAX}, but got a string "
                                f"with length {len(said)} instead.", "string_above_max_length")
                    break
        if why:
            status, message, code = why
            return _error(status, message, code=code)
        items = body.get("input") or []
        if isinstance(items, str):
            items = [{"role": "user", "content": items}]
        _at, user = _last_user(items)
        words = " ".join(_texts((user or {}).get("content")))
        if countdown(OVERLOAD_LINE, words):
            return JSONResponse(status_code=503, headers={"retry-after": "0"}, content={
                "error": {"message": "The server is overloaded.", "type": "server_error",
                          "param": None, "code": "server_is_overloaded"}})
        drop = countdown(DROP_LINE, words)
        mark = turn_mark(body, items)
        unfinished = mark in (CUT_OFF_MID_THOUGHT, STILL_THINKING)
        # A request that offers no tools can be answered by none, whatever
        # its words say: a word review quotes an email's TOOL lines as data.
        call = None if unfinished or not body.get("tools") else wanted_tool(items)
        answered_web = any(item.get("type") == "web_search_call" for item in items[_at + 1:])
        search = None if (unfinished or call) else SEARCH_LINE.search(words)
        opened = None if (unfinished or call or search) else OPEN_LINE.search(words)
        slow = not unfinished and call is None and SLOW_MARK in words
        shaped = claude_errand(body, words) or shaped_answer(body, words)
        if (((body.get("text") or {}).get("format") or {}).get("name") == "recall_pick"
                and "PICKSLOW" in words.split("THE MESSAGE:")[-1]):
            # A reading that is late, so the other company's answers first (`autorecall.ask`).
            await asyncio.sleep(3)
        usage = usage_of(raw, body)
        rid = f"resp_luna{next(_ids):04d}"
        n = next(_ids)
        summary = ([{"type": "summary_text", "text": "Fake readable reasoning summary."}]
                   if (body.get("reasoning") or {}).get("summary") == "auto" else [])

        def response(status: str, output: list) -> dict:
            return {"id": rid, "object": "response", "created_at": int(time.time()),
                    "status": status, "model": MODEL, "output": output,
                    "parallel_tool_calls": True, "tool_choice": "auto",
                    "tools": body.get("tools") or [], "usage": usage if status != "in_progress" else None,
                    "incomplete_details": None, "error": None, "store": False,
                    "reasoning": body.get("reasoning")}

        if not body.get("stream") and shaped is not None:
            # Asked for a JSON shape without a stream, the way Synapse asks
            # (`rouh/synapse/ai.py`): the whole response at once.
            part = {"type": "output_text", "text": shaped, "annotations": [], "logprobs": []}
            whole = response("completed", [
                {"type": "reasoning", "id": f"rs_luna{n:04d}", "summary": summary,
                 "encrypted_content": f"enc-{n:04d}"},
                {"type": "message", "id": f"msg_luna{next(_ids):04d}", "role": "assistant",
                 "status": "completed", "content": [part]}])
            whole["output_text"] = shaped
            return JSONResponse(whole)

        def stream():
            seq = itertools.count()

            def ev(kind: str, **fields) -> bytes:
                return _sse({"type": kind, "sequence_number": next(seq), **fields})

            output: list[dict] = []
            yield ev("response.created", response=response("in_progress", []))
            if drop:
                failed = response("failed", [])
                failed["error"] = {"code": "server_error",
                                   "message": "The model broke off part way through."}
                yield ev("response.failed", response=failed)
                return
            reasoning = {"type": "reasoning", "id": f"rs_luna{n:04d}", "summary": summary,
                         "encrypted_content": f"enc-{n:04d}"}
            yield ev("response.output_item.added", output_index=0, item=dict(reasoning))
            yield ev("response.output_item.done", output_index=0, item=reasoning)
            output.append(reasoning)

            def message(text: str, annotations: list, index: int, pause: float = 0.0):
                mid = f"msg_luna{next(_ids):04d}"
                started = {"type": "message", "id": mid, "role": "assistant",
                           "status": "in_progress", "content": []}
                yield ev("response.output_item.added", output_index=index, item=started)
                yield ev("response.content_part.added", output_index=index, item_id=mid,
                         content_index=0, part={"type": "output_text", "text": "", "annotations": []})
                pieces = text.split(" ") if pause else [text]
                written = ""
                # Each annotation is announced once, as soon as the words it
                # covers have all been written, the way the real stream does.
                announced: set[int] = set()
                for i, piece in enumerate(pieces):
                    delta = piece + (" " if pause and i < len(pieces) - 1 else "")
                    written += delta
                    yield ev("response.output_text.delta", output_index=index, item_id=mid,
                             content_index=0, delta=delta, logprobs=[])
                    for k, note in enumerate(annotations):
                        if note["end_index"] <= len(written) and k not in announced:
                            announced.add(k)
                            yield ev("response.output_text.annotation.added", output_index=index,
                                     item_id=mid, content_index=0, annotation_index=k,
                                     annotation=note)
                    if pause:
                        time.sleep(pause)
                part = {"type": "output_text", "text": text, "annotations": annotations}
                yield ev("response.output_text.done", output_index=index, item_id=mid,
                         content_index=0, text=text, logprobs=[])
                yield ev("response.content_part.done", output_index=index, item_id=mid,
                         content_index=0, part=part)
                done = {"type": "message", "id": mid, "role": "assistant",
                        "status": "completed", "content": [part]}
                yield ev("response.output_item.done", output_index=index, item=done)
                output.append(done)

            known = declared(body)
            space, definition = known.get(call[0], ("", {})) if call is not None else ("", {})
            needs_search = (call is not None and definition.get("defer_loading")
                            and call[0] not in loaded(items))
            mode = search_mode(body)
            if needs_search:
                # Deferred and not loaded: it has to be searched for first.
                ts = {"type": "tool_search_call", "id": f"ts_luna{n:04d}",
                      "execution": mode, "status": "completed",
                      "call_id": f"tsc_luna{n:04d}" if mode == "client" else None,
                      "arguments": {"query": call[0]}}
                yield ev("response.output_item.added", output_index=1,
                         item=dict(ts, status="in_progress"))
                yield ev("response.output_item.done", output_index=1, item=ts)
                output.append(ts)
                if mode == "client":
                    # The caller runs it, and calls back with what it loaded.
                    yield ev("response.completed", response=response("completed", output))
                    return
                spaced = definition.get("_space") or {}
                fn = {k: v for k, v in definition.items() if k != "_space"}
                found = ({"type": "namespace", "name": spaced.get("name"),
                          "description": spaced.get("description", ""), "tools": [fn]}
                         if spaced else fn)
                tso = {"type": "tool_search_output", "id": f"tso_luna{n:04d}",
                       "execution": "server", "call_id": None, "status": "completed",
                       "tools": [found]}
                yield ev("response.output_item.added", output_index=2, item=dict(tso))
                yield ev("response.output_item.done", output_index=2, item=tso)
                output.append(tso)
            if call is not None:
                tool, args = call
                # A line of plan before the step, as the other stand-in writes it (`fake_model.py`, "__plan").
                plan = str(args.pop("__plan", ""))
                if plan:
                    yield from message(plan, [], 1)
                fc = {"type": "function_call", "id": f"fc_luna{n:04d}",
                      "call_id": f"call_luna{n:04d}", "name": tool, "arguments": "",
                      "status": "in_progress"}
                if space:
                    fc["namespace"] = space
                yield ev("response.output_item.added", output_index=1, item=dict(fc))
                arguments = json.dumps(args)
                yield ev("response.function_call_arguments.delta", output_index=1,
                         item_id=fc["id"], delta=arguments)
                yield ev("response.function_call_arguments.done", output_index=1,
                         item_id=fc["id"], arguments=arguments, name=tool)
                fc.update(arguments=arguments, status="completed")
                yield ev("response.output_item.done", output_index=1, item=fc)
                output.append(fc)
            elif (search or opened) and not answered_web:
                ws_id = f"ws_luna{n:04d}"
                yield ev("response.output_item.added", output_index=1,
                         item={"type": "web_search_call", "id": ws_id, "status": "in_progress"})
                yield ev("response.web_search_call.in_progress", output_index=1, item_id=ws_id)
                yield ev("response.web_search_call.searching", output_index=1, item_id=ws_id)
                time.sleep(0.5)
                yield ev("response.web_search_call.completed", output_index=1, item_id=ws_id)
                if search:
                    query = search.group(1).strip()
                    action = {"type": "search", "query": query,
                              "sources": [{"type": "url", "url": u} for u, _t in PAGES]}
                else:
                    action = {"type": "open_page", "url": opened.group(1)}
                ws = {"type": "web_search_call", "id": ws_id, "status": "completed",
                      "action": action}
                yield ev("response.output_item.done", output_index=1, item=ws)
                output.append(ws)
                if search:
                    first = f"{mark} The first page says the price is nineteen euros."
                    second = " The second page agrees with it."
                    text = first + second
                    annotations = [
                        {"type": "url_citation", "start_index": 2, "end_index": len(first),
                         "url": PAGES[0][0], "title": PAGES[0][1]},
                        {"type": "url_citation", "start_index": len(first) + 1,
                         "end_index": len(text), "url": PAGES[1][0], "title": PAGES[1][1]},
                    ]
                else:
                    text = f"{mark} That page says what Luna read on it."
                    annotations = [{"type": "url_citation", "start_index": 2,
                                    "end_index": len(text), "url": opened.group(1),
                                    "title": "The page Luna opened"}]
                yield from message(text, annotations, 2, pause=0.02)
            else:
                if unfinished:
                    text = mark
                elif slow:
                    text = f"{mark} {SLOW_ANSWER}" if mark else SLOW_ANSWER
                elif shaped is not None:
                    text = shaped
                else:
                    said = describe(items)
                    text = f"{mark} {said}" if mark else said
                yield from message(text, [], 1, pause=SLOW_WORD_SECONDS if slow else 0.0)
            yield ev("response.completed", response=response("completed", output))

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
