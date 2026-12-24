# SPDX-License-Identifier: Apache-2.0
"""The live line to a device that stays online: the browser extension, the Mac.

Petar, 5 December 2026, "Rouh in Your Browser" (task 218's sibling, first of three computer-reach
specs): "Rouh decides each step and sends it to the extension over a WebSocket ... Nothing listens on
the person's computer." The phone is reached by a sealed push (`rouh/mobile_relay.py`); a device that
is online while its computer is on keeps one socket open to its Rouh instead, and this is that socket,
one for every kind of device (the Chrome extension and Rouh for Mac use it alike).

The device is the same record as a phone (`rouh/mobile.py`): it pairs through `/api/mobile/pair` with
its own platform ("chrome", "macos"), its three P-256 keys, and the person's Confirm on the Devices
page. Nothing here rides on a cookie.

Wire (JSON text frames, `/ws/device`):

* device -> Rouh, first, within `HELLO_S`: ``{"type": "hello", "device", "time", "nonce", "sig"}``,
  ``sig`` being the device key's ECDSA P-256 SHA-256 over
  ``mobile.request_text("WS", "/ws/device", time, nonce, b"")`` (raw r||s or DER, base64url). Checked
  by `mobile.check_request`, so the time window, the single-use nonce and the paired state are the
  phone's own rules. Answered ``{"type": "welcome", "device", "rouh_name"}`` or closed with 4401.
* Rouh -> device: ``{"type": "cmd", "id", "cmd", "args", "deadline"}``.
* device -> Rouh: ``{"type": "result", "id", "ok": true, "data"}`` or ``{"type": "result", "id",
  "ok": false, "error", "code"?}``. A large answer may come in parts: each part's ``data`` carries
  ``{"chunk", "seq", "last"}``; the parts are joined in order and handed over as one ``data`` whose
  ``chunk`` is the whole.
* Rouh -> device: ``{"type": "command", "body", "sig"}``: a command of the shared device command
  framework (`rouh/mobile_commands.py`), the exact text Rouh signed with its own key for this device
  (``rouh-cmd-v1``) and the signature; this socket is that framework's transport (`send_command`). The
  device answers ``{"type": "command_result", "id", "ok", "data"?, "summary"?, "error"?, "code"?}``,
  handed to `mobile_commands.result`; Rouh answers ``{"type": "command_taken", "id", "ok", "said"}``.
* Rouh -> device: any other frame a module sends with `send_frame` (the browser's signed grants).
* device -> Rouh: ``{"type": "event", "kind", ...}``, handed to whatever registered for that kind
  (`on_event`); the browser's activity entries come this way.
* either way: ``{"type": "ping"}`` / ``{"type": "pong"}``. The extension pings every 20 s, which is
  also what keeps Chrome's service worker alive.

Rules:

* **One socket per device.** A second hello for the same device closes the first.
* **Revoking cuts it at once.** `mobile.revoke` calls `drop`, which closes the socket; every result is
  only taken while the device is still paired.
* **Commands wait for a closed device, for a while.** `call` waits up to its timeout for the device to
  come online, then sends; if it never does, the answer is a clean ``{"ok": false, "code": "offline"}``,
  never a guess.
* **One process.** Rouh runs as one uvicorn process, so the live sockets are kept in memory here.
"""
from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from channels.generic.websocket import AsyncWebsocketConsumer

log = logging.getLogger("rouh.device_socket")

PATH = "/ws/device"
#: Seconds the device has to say hello before the socket is closed.
HELLO_S = 10
#: The most a single frame may be (the Mac sends files in 256 KB parts).
FRAME_MOST = 8 * 1024 * 1024
#: The most a joined, chunked answer may be.
JOINED_MOST = 64 * 1024 * 1024
#: Close codes the device reads.
NOT_SIGNED, REPLACED, REVOKED_CODE = 4401, 4409, 4403

_live: dict[str, "DeviceSocket"] = {}
_online: dict[str, threading.Event] = {}
_pending: dict[str, dict] = {}
_handlers: dict[str, list] = {}
_lock = threading.Lock()
_ids = itertools.count(1)
_loop: asyncio.AbstractEventLoop | None = None
#: The socket's own threads for the database work of a frame. Not the event loop's shared pool: a tool
#: that waits for a device's answer sits in a thread, and when the shared pool is full of such waits the
#: very answer they wait for would queue behind them until they give up.
_tasks: set = set()
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="device-socket")


async def _off(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(_POOL, lambda: fn(*args))


def _event_for(device_id: str) -> threading.Event:
    with _lock:
        return _online.setdefault(device_id, threading.Event())


def online(device_id: str) -> bool:
    return device_id in _live


def on_event(kind: str, fn) -> None:
    """Call ``fn(rec, frame)`` (in a thread) for every ``{"type": "event", "kind": kind}`` a device
    sends. ``rec`` is the device's record as it is now (paired)."""
    with _lock:
        _handlers.setdefault(kind, [])
        if fn not in _handlers[kind]:
            _handlers[kind].append(fn)


def wait_online(device_id: str, seconds: float) -> bool:
    """Wait, from a thread, up to `seconds` for this device to connect."""
    _event_for(device_id).wait(seconds)
    return online(device_id)


def send_frame(device_id: str, frame: dict) -> bool:
    """Send one frame to this device if it is connected, from any thread. True when it went out."""
    sock = _live.get(device_id)
    if sock is None or _loop is None:
        return False
    text = json.dumps(frame, ensure_ascii=False)
    try:
        if asyncio.get_running_loop() is _loop:
            asyncio.ensure_future(sock.send(text_data=text))
            return True
    except RuntimeError:
        pass
    fut = asyncio.run_coroutine_threadsafe(sock.send(text_data=text), _loop)
    try:
        fut.result(10)
        return True
    except Exception:  # noqa: BLE001
        return False


def send_command(rec: dict, signed: dict) -> bool:
    """The shared command framework's transport for devices that stay online
    (`mobile_commands.register_transport`): True when the device was connected and took the frame."""
    return send_frame(rec["id"], {"type": "command", "body": signed["body"], "sig": signed["sig"]})


def drop(device_id: str, code: int = REVOKED_CODE) -> None:
    """Close this device's socket now, from any thread. `mobile.revoke` calls it."""
    sock = _live.get(device_id)
    if sock is None or _loop is None:
        return
    with contextlib.suppress(RuntimeError):
        asyncio.run_coroutine_threadsafe(sock.close(code=code), _loop)


def _paired(device_id: str) -> dict | None:
    from . import mobile

    rec = mobile._device(device_id)
    return rec if rec and rec.get("state") == mobile.PAIRED else None


def call(device_id: str, cmd: str, args: dict | None = None, *, timeout: float = 30.0,
         wait_online: float | None = None) -> dict:
    """Send one command to a device and wait for its answer, from a thread (a tool runs in one).

    Waits up to `wait_online` (default: the whole timeout) for a device that is not connected to
    connect. Always returns a dict with ``ok``; never raises for the device's sake.
    """
    if _paired(device_id) is None:
        return {"ok": False, "code": "not_paired", "error": "That device is not paired with this Rouh."}
    start = time.monotonic()
    if not online(device_id):
        _event_for(device_id).wait(timeout if wait_online is None else min(wait_online, timeout))
    if not online(device_id) or _loop is None:
        return {"ok": False, "code": "offline",
                "error": "The browser is not open, or the extension is off, so nothing was done."}
    left = max(1.0, timeout - (time.monotonic() - start))
    fut = asyncio.run_coroutine_threadsafe(acall(device_id, cmd, args, timeout=left), _loop)
    try:
        return fut.result(left + 5)
    except Exception as exc:  # noqa: BLE001
        fut.cancel()
        return {"ok": False, "code": "timeout", "error": f"No answer from the device ({type(exc).__name__})."}


async def acall(device_id: str, cmd: str, args: dict | None = None, *, timeout: float = 30.0) -> dict:
    """The same, from the event loop: the device must be online now."""
    sock = _live.get(device_id)
    if sock is None:
        return {"ok": False, "code": "offline", "error": "The device is not connected."}
    ident = f"c{next(_ids)}"
    fut = asyncio.get_running_loop().create_future()
    _pending[ident] = {"device": device_id, "future": fut, "parts": [], "size": 0}
    try:
        await sock.send(text_data=json.dumps({"type": "cmd", "id": ident, "cmd": cmd, "args": args or {},
                                              "deadline": int(time.time() + timeout)}))
        return await asyncio.wait_for(fut, timeout)
    except asyncio.TimeoutError:
        return {"ok": False, "code": "timeout", "error": f"No answer from the device in {int(timeout)} s."}
    except Exception as exc:  # noqa: BLE001 - the socket went away mid-send
        return {"ok": False, "code": "offline", "error": f"The device went away ({type(exc).__name__})."}
    finally:
        _pending.pop(ident, None)


class DeviceSocket(AsyncWebsocketConsumer):
    """One device's socket. Accepted, then closed unless a signed hello comes first."""

    device_id: str = ""

    async def connect(self) -> None:
        global _loop
        _loop = asyncio.get_running_loop()
        try:
            from . import your_browser  # noqa: F401 - registers the browser's catalog, transport and events
        except ImportError:
            pass

        await self.accept()
        self._hello_timer = asyncio.get_running_loop().call_later(HELLO_S, self._no_hello)

    def _no_hello(self) -> None:
        if not self.device_id:
            asyncio.ensure_future(self.close(code=NOT_SIGNED))

    async def receive(self, text_data=None, bytes_data=None) -> None:
        if not text_data or len(text_data) > FRAME_MOST:
            return
        try:
            frame = json.loads(text_data)
        except ValueError:
            return
        if not isinstance(frame, dict):
            return
        kind = frame.get("type")
        if not self.device_id:
            if kind == "hello":
                await self._hello(frame)
            else:
                await self.close(code=NOT_SIGNED)
            return
        if kind == "ping":
            await self.send(text_data='{"type":"pong"}')
        elif kind == "result":
            await self._result(frame)
        elif kind == "command_result":
            await self._command_result(frame)
        elif kind == "event":
            await self._event(frame)

    async def _hello(self, frame: dict) -> None:
        from . import mobile

        headers = {"Rouh-Device": str(frame.get("device") or ""), "Rouh-Time": str(frame.get("time") or ""),
                   "Rouh-Nonce": str(frame.get("nonce") or ""), "Rouh-Signature": str(frame.get("sig") or ""),
                   # What a Mac says of itself here: its app's version and its system (the extension says
                   # its version as `version`, below).
                   "Rouh-App": str(frame.get("app_version") or ""), "Rouh-OS": str(frame.get("os") or "")}
        try:
            rec = await _off(mobile.check_request, "WS", PATH, headers, b"")
        except mobile.Refused as exc:
            await self.send(text_data=json.dumps({"type": "refused", "words": exc.words, "code": exc.code}))
            await self.close(code=NOT_SIGNED)
            return
        self._hello_timer.cancel()
        self.device_id = rec["id"]
        old = _live.get(self.device_id)
        _live[self.device_id] = self
        _event_for(self.device_id).set()
        if old is not None and old is not self:
            with contextlib.suppress(Exception):
                await old.close(code=REPLACED)
        await self.send(text_data=json.dumps({"type": "welcome", "device": rec["id"],
                                              "rouh_name": mobile._rouh_name()}))
        log.info("device %s (%s) online", rec["id"], rec.get("platform"))
        if frame.get("version"):
            with contextlib.suppress(Exception):
                await _off(mobile.note_app_version, rec["id"], frame.get("version"))
        await self._dispatch(rec, {"type": "event", "kind": "online"})

    async def _result(self, frame: dict) -> None:
        got = _pending.get(str(frame.get("id") or ""))
        if got is None or got["device"] != self.device_id or got["future"].done():
            return
        if await _off(_paired, self.device_id) is None:
            got["future"].set_result({"ok": False, "code": "revoked", "error": "The device was removed."})
            await self.close(code=REVOKED_CODE)
            return
        data = frame.get("data")
        if frame.get("ok") and isinstance(data, dict) and "seq" in data and "chunk" in data:
            part = str(data.get("chunk") or "")
            got["size"] += len(part)
            if got["size"] > JOINED_MOST:
                got["future"].set_result({"ok": False, "code": "too_big", "error": "The answer is too big."})
                return
            got["parts"].append((int(data.get("seq") or 0), part))
            if not data.get("last"):
                return
            whole = dict(data)
            whole["chunk"] = "".join(p for _, p in sorted(got["parts"]))
            whole.pop("seq", None)
            frame = {**frame, "data": whole}
        out = {"ok": bool(frame.get("ok"))}
        if out["ok"]:
            out["data"] = frame.get("data")
        else:
            out["error"] = str(frame.get("error") or "The device refused.")[:2000]
            if frame.get("code"):
                out["code"] = str(frame.get("code"))[:40]
            if isinstance(frame.get("data"), dict):
                out["data"] = frame["data"]
        got["future"].set_result(out)

    async def _command_result(self, frame: dict) -> None:
        from . import mobile, mobile_commands

        ident = str(frame.get("id") or "")

        def take():
            rec = _paired(self.device_id)
            if rec is None:
                return None
            return mobile_commands.result(rec, ident, frame)
        try:
            got = await _off(take)
        except mobile.Refused as exc:
            log.info("device %s: the answer to command %s was not taken: %s", self.device_id, ident, exc.words)
            await self.send(text_data=json.dumps({"type": "command_taken", "id": ident, "ok": False,
                                                  "said": exc.words}))
            return
        if got is None:
            await self.close(code=REVOKED_CODE)
            return
        await self.send(text_data=json.dumps({"type": "command_taken", "id": ident, "ok": True,
                                              "said": got.get("said") or ""}))

    async def _event(self, frame: dict) -> None:
        rec = await _off(_paired, self.device_id)
        if rec is None:
            await self.close(code=REVOKED_CODE)
            return
        await self._dispatch(rec, frame)

    async def _dispatch(self, rec: dict, frame: dict) -> None:
        kind = str(frame.get("kind") or "")
        for fn in list(_handlers.get(kind, ())):
            try:
                if asyncio.iscoroutinefunction(fn):
                    # Beside the socket, never in its way: a handler that starts a turn of Rouh's (the
                    # side panel's "Tell Rouh") may wait for this very device's answers, which arrive here.
                    task = asyncio.ensure_future(fn(rec, frame))
                    _tasks.add(task)
                    task.add_done_callback(_tasks.discard)
                else:
                    await _off(fn, rec, frame)
            except Exception:  # noqa: BLE001 - one handler never stops the socket
                log.warning("device event %s handler failed", kind, exc_info=True)

    async def disconnect(self, code) -> None:
        with contextlib.suppress(Exception):
            self._hello_timer.cancel()
        if self.device_id and _live.get(self.device_id) is self:
            del _live[self.device_id]
            _event_for(self.device_id).clear()
            with contextlib.suppress(Exception):
                from . import panel_chats

                panel_chats.forget(self.device_id)
            for got in list(_pending.values()):
                if got["device"] == self.device_id and not got["future"].done():
                    got["future"].set_result({"ok": False, "code": "offline",
                                              "error": "The device disconnected before it answered."})
            log.info("device %s offline (%s)", self.device_id, code)


__all__ = ["DeviceSocket", "PATH", "acall", "call", "drop", "on_event", "online", "send_command", "send_frame",
           "wait_online"]
