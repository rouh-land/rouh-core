"""The program's two message connections: the browser's websocket, and the socket on the server.

Both carry the same messages to a `protocol.Client`. A browser is let in by its paired device's
token; whoever opens the socket on the server has logged in to the machine already. `web.py`
puts the first under its address, and `program.py` opens the second.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

from .protocol import Client
from .web_http import _browser_device, _header_map, _program, came_from

if TYPE_CHECKING:  # pragma: no cover
    from .program import Program

#: The web address's one logger, whichever of its files is speaking.
log = logging.getLogger("one.web")


class _Socket:
    """The browser's connection: the same messages as the program's socket."""

    @staticmethod
    def consumer():
        from channels.generic.websocket import AsyncWebsocketConsumer
        from django.http.cookie import parse_cookie

        class OneSocket(AsyncWebsocketConsumer):
            client = None

            async def connect(self) -> None:
                program = _program()
                cookies = parse_cookie(_header_map(self.scope).get("cookie", ""))
                dev = _browser_device(cookies)
                if dev is None:
                    # Accepted first, so the browser is told why. Closed before
                    # it is accepted, a socket reaches the browser as a refused
                    # handshake with no reason, and Rouh's page could not tell
                    # "not paired" from "the program is down" (D45).
                    await self.accept()
                    await self.close(code=4401)
                    return
                # A run's own process may not drive the program with a device's token it read
                # from a file: every run is the same Linux user (one/peers.py, task 191).
                from . import peers

                pid = await asyncio.to_thread(peers.tcp_peer_pid, self.scope.get("client"),
                                              self.scope.get("server"))
                whose = program.door.whose(pid) if pid else peers.OUTSIDE
                if whose == peers.UNKNOWN or whose not in peers.NOT_RUNS:
                    program.door.note_attempt("a run opened the program's socket with a device's "
                                              "token", run=whose)
                    await self.accept()
                    await self.close(code=4403)
                    return
                await self.accept()

                async def send(message: dict) -> None:
                    await self.send(text_data=json.dumps(message, default=str))

                self.client = Client(program, send, local=False, device=dev,
                                     at=came_from(self.scope), peer=whose)
                program.clients.add(self.client)

            async def receive(self, text_data=None, bytes_data=None) -> None:
                if self.client is None or text_data is None:
                    return
                try:
                    message = json.loads(text_data)
                except ValueError:
                    return
                if isinstance(message, dict):
                    await self.client.handle(message)

            async def disconnect(self, code) -> None:
                client, self.client = self.client, None
                if client is not None:
                    await client.close()

        class Elsewhere(AsyncWebsocketConsumer):
            async def connect(self) -> None:
                await self.close()

        return OneSocket, Elsewhere


class SocketServer:
    """The socket, and every connection open on it, so all of them can be closed at once.

    Python 3.12's ``wait_closed`` waits for every connection a server is
    still handling, so a program that only closed the server would wait for
    ever on a terminal that is still attached.
    """

    def __init__(self, server: asyncio.AbstractServer, writers: set) -> None:
        self.server = server
        self.writers = writers

    def close(self) -> None:
        self.server.close()
        for writer in list(self.writers):
            with contextlib.suppress(Exception):
                writer.close()

    async def wait_closed(self) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self.server.wait_closed(), 5)


#: The longest one message on the control socket may be. Rouh's core sends a chat's turn over it whole
#: (``claude_live``, `rouh/claude_code_chats.py`), with its pictures and files in base64: up to
#: `rouh/attachments.py` INLINE_BUDGET (80 MB, about 107 MB on the wire) and the conversation besides,
#: and the files a chat hands to a run (`rouh/runfiles.py`, the same 80 MB). At 8 MB a message with a
#: big screenshot made the program drop the connection unread, and the chat said "Rouh could not be
#: reached" (10 December 2026).
SOCKET_LINE_LIMIT = 160 << 20  # and `rouh/one_client.py` LINE_LIMIT, which refuses a longer one in words


async def serve_socket(program: "Program", path: str) -> SocketServer:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    writers: set = set()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writers.add(writer)
        async def send(message: dict) -> None:
            writer.write((json.dumps(message, default=str) + "\n").encode("utf-8"))
            await writer.drain()

        from . import peers

        pid = peers.peer_pid(writer.get_extra_info("socket"))
        client = Client(program, send, local=True,
                        peer=program.door.whose(pid) if pid else peers.OUTSIDE)
        program.clients.add(client)
        try:
            while True:
                try:
                    line = await reader.readline()
                except ValueError:
                    # Longer than SOCKET_LINE_LIMIT: the rest of it cannot be read, so the connection
                    # ends, and says why here rather than only as a reset at the other end.
                    log.warning("a message on the control socket was over %d MB, so its connection "
                                "was closed unread", SOCKET_LINE_LIMIT >> 20)
                    break
                if not line:
                    break
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    await client.handle(message)
        except (ConnectionResetError, asyncio.IncompleteReadError, BrokenPipeError):
            pass
        finally:
            writers.discard(writer)
            await client.close()
            with contextlib.suppress(Exception):
                writer.close()

    old = os.umask(0o177)
    try:
        server = await asyncio.start_unix_server(handle, path=path, limit=SOCKET_LINE_LIMIT)
    finally:
        os.umask(old)
    return SocketServer(server, writers)
