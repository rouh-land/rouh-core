"""A chat always has Rouh's tools to hand work over with, whatever a run does to the worker's key.

Petar, 22 December 2026, of a chat that built a change to Rouh inside itself "because the tool that
starts a separate build job wasn't available": "Fix this, this is bad". A run's check had started a copy
of Rouh that wrote its own address into the key file every chat and run reads (`rouh/workerkey.py`), and
from then until Rouh's next start no chat had improve_myself, assistant_job or any other of its tools.

These hold it: a copy of Rouh never writes over the live one's key, the core puts its own back, and a
chat's tool server (`rouh/worker_mcp.py`) lists what it listed last while Rouh is away and holds a call
until Rouh is there, once. Nothing here leaves this process but a stand-in Rouh on 127.0.0.1.
"""
from __future__ import annotations

import contextlib
import http.server
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from . import check, expect
from .tools_191 import _worker_mcp

HAND_OVER = ("improve_myself", "assistant_job", "check_tasks", "one_say")


@contextlib.contextmanager
def _env(**values):
    """These environment variables for a while: None takes one out."""
    was = {k: os.environ.get(k) for k in values}

    def put(said):
        for k, v in said.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    put(values)
    try:
        yield
    finally:
        put(was)


@check("chat_tools", "only the Rouh a worker reaches writes the worker's key",
       "a copy of Rouh started by a check leaves the live Rouh's key file alone, and the core puts its own "
       "key back within seconds of anything changing or removing the file")
def key_is_kept() -> None:
    from rouh import workerkey as wk

    with tempfile.TemporaryDirectory() as base:
        path = os.path.join(base, "rouh-worker.json")
        live = {"url": "http://core:8021", "token": "the-live-key"}
        Path(path).write_text(json.dumps(live))
        with _env(ROUH_INTERNAL_URL=None, ROUH_PORT="39515"):
            expect(not wk.ensure(path) and json.loads(Path(path).read_text()) == live,
                   "a copy of Rouh wrote its own address over the live Rouh's key")
            expect(not wk.keep(path), "a copy of Rouh keeps the live Rouh's key file")
            expect(wk._not_ours(wk.SHARED, "http://127.0.0.1:39515"),
                   "a copy of Rouh may write the stack's own key file")
        was = wk._keeping, wk._held, wk.KEEP_SECONDS
        wk._keeping, wk.KEEP_SECONDS = None, 0.1
        try:
            with _env(ROUH_INTERNAL_URL=live["url"]):
                expect(wk.ensure(path) and wk.keep(path), "the core does not keep its key")
            for spoil in (lambda: Path(path).write_text('{"url": "http://127.0.0.1:39515", "token": "x"}'),
                          lambda: os.unlink(path)):
                time.sleep(0.3)
                spoil()
                expect(wk.token(path) == live["token"], "the core let in the key of whoever changed the file")
                end = time.monotonic() + 5
                while time.monotonic() < end and wk._read(path) != live:
                    time.sleep(0.05)
                expect(wk._read(path) == live, "the core did not put its key back")
        finally:
            wk._stop.set()
            wk._keeping.join(5)
            wk._stop.clear()
            wk._keeping, wk._held, wk.KEEP_SECONDS = was


class _Rouh(http.server.BaseHTTPRequestHandler):
    """A stand-in for Rouh's gateway: it lists the hand-over tools and counts the calls it is made."""

    calls: list = []

    def do_POST(self):  # noqa: N802
        said = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers.get("X-Rouh-Worker-Key") != "k":
            self.send_response(403)
            self.end_headers()
            return
        if said.get("action") == "list":
            out = {"ok": True, "tools": [{"name": n, "inputSchema": {"type": "object"}} for n in HAND_OVER]}
        else:
            type(self).calls.append(said.get("tool"))
            out = {"ok": True, "text": "started"}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_a):
        pass


@check("chat_tools", "a chat has its hand-over tools while Rouh is away, and the work still gets there",
       "a chat's tool server that finds Rouh not answering lists what it listed last, waits with a call "
       "until Rouh answers and makes it once, and says the list changed only when it did; another job is "
       "listed nothing of a chat's")
def chat_keeps_its_tools() -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Rouh)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _Rouh.calls = []
    with tempfile.TemporaryDirectory() as base:
        path = os.path.join(base, "rouh-worker.json")
        good = json.dumps({"url": f"http://127.0.0.1:{server.server_port}", "token": "k"})

        def fresh(job: str):
            os.environ["ONE_RUN"] = job
            wm = _worker_mcp()
            wm.ASK_AGAIN_SECONDS, wm.sent = (0.2,), []
            wm._send = wm.sent.append
            return wm

        def names(wm) -> set:
            return {t["name"] for t in wm.handle({"id": 1, "method": "tools/list"})["result"]["tools"]}

        def until(ok) -> bool:
            end = time.monotonic() + 8
            while time.monotonic() < end and not ok():
                time.sleep(0.05)
            return ok()

        with _env(ROUH_WORKER_KEY_FILE=path, ONE_RUN="", ROUH_JOB=None, ROUH_OUTBOX_URL=None,
                  ONE_SOCKET=os.path.join(base, "none.sock")):
            try:
                Path(path).write_text(good)
                wm = fresh("cc-first")
                expect(names(wm) >= set(HAND_OVER), "a chat is not listed its tools")
                expect(until(lambda: os.path.exists(wm._kept_file())), "a chat's list is not kept")
                # The live Rouh's key gone for an address nobody answers at, as on 22 December 2026.
                Path(path).write_text('{"url": "http://127.0.0.1:1", "token": "x"}')
                wm = fresh("cc-second")
                expect(names(wm) >= set(HAND_OVER), "a chat started while Rouh is away has no tool to hand "
                                                    "work over with")
                expect(not names(fresh("a1b2c3d4")) & set(HAND_OVER), "a job was listed a chat's tools")
                threading.Timer(1.5, lambda: Path(path).write_text(good)).start()
                said = wm.gateway_call("improve_myself", {})
                expect(said == ("started", False) and _Rouh.calls == ["improve_myself"],
                       f"a call made while Rouh was away was not made once: {said}, {_Rouh.calls}")
                expect(until(lambda: wm._listed is not None) and not wm.sent,
                       "the same list was told as a changed one")
                # With another list kept, the real one is told once Rouh gives it.
                Path(wm._kept_file()).write_text('[{"name": "check_tasks"}]')
                Path(path).write_text('{"url": "http://127.0.0.1:1", "token": "x"}')
                wm = fresh("cc-third")
                names(wm)
                Path(path).write_text(good)
                expect(until(lambda: bool(wm.sent)) and names(wm) >= set(HAND_OVER),
                       "a chat is not told its whole list once Rouh answers")
            finally:
                server.shutdown()
                server.server_close()
