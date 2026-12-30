"""The door every connection of Rouh's browsers goes out through (`rouh/browsing.py`).

`Gatekeeper` is the SOCKS proxy that lets a browser reach the public internet and nothing else,
`is_public` the question it asks of every address, and `_not_reached` what is said of a page it
turned away. In the containers the way out is the browser container's instead: `remote` says
whether there is one, and `chromium` connects to it, or starts a browser here.
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import socket
import struct
import time

from .browsing_words import CannotBrowse

log = logging.getLogger("rouh.browsing")


def _allowed_list(said: str) -> set[str]:
    """`ROUH_BROWSER_ALLOW`: host:port pairs a test world may reach anyway."""
    return {part.strip().lower() for part in (said or "").split(",") if part.strip()}


def remote(cfg=None) -> str:
    """The browser container's address (`browser_remote`), or "" where a browser is started
    beside Rouh itself."""
    if cfg is None:
        from .config import config as cfg
    return str(getattr(cfg, "browser_remote", "") or "").strip()


async def chromium(driver, cfg=None, **launch):
    """A Chromium for any of Rouh's browsers: the browser container's, over Playwright's own
    protocol, where there is one (`remote`), else one started here with `launch`.

    In the containers the core holds the keys and the database, so no browser runs beside
    it (deploy/stack/compose.yml, the browser service). Each connection is a browser of its
    own as far as Rouh can tell: its contexts are invisible to every other connection and
    closed with it, and closing the browser closes the connection. What a launch would say
    - the proxy, the switches - is the browser container's to say
    (guard/bin/rouh-browser-server), so nothing in `launch` is used there.
    """
    endpoint = remote(cfg)
    if not endpoint:
        return await driver.chromium.launch(**launch)
    try:
        return await driver.chromium.connect(endpoint, timeout=30000)
    except Exception as exc:  # noqa: BLE001 - said as it is
        log.warning("the browser container did not answer at %s: %s", endpoint, exc)
        raise CannotBrowse("the browser's own container did not answer ("
                           + (str(exc).splitlines() or ["no reason given"])[0][:160] + ")") from None


def _not_reached(gate: "Gatekeeper", host: str, since: float, exc: Exception) -> str:
    """Why a page would not load, when it was the way out that turned it away; "" otherwise.

    Here the gatekeeper says so itself. In the containers the way out is the key proxy
    (guard/rouh_guard/keyproxy.py), which refuses anything not on the public internet and
    answers for a site it cannot reach, and Chromium reports either as a tunnel it could
    not make; which of the two it was is the proxy's to know."""
    if gate.was_refused(host, since):
        return (f"{host} is not on the public internet - it is this machine or a private "
                "network - and the browser may not go there")
    if "ERR_TUNNEL_CONNECTION_FAILED" in str(exc):
        return (f"the browser's way out did not take it to {host}: it is not on the public "
                "internet, where the browser may not go, or it did not answer")
    return ""


def is_public(address: str) -> bool:
    """Whether an IP address is somewhere on the public internet.

    `is_global` is the whole of the test, with the one thing it misses said
    out loud: an IPv6 address that carries an IPv4 one inside it is judged by
    the IPv4 address, so ::ffff:127.0.0.1 is this machine and not the world.
    """
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global and not ip.is_multicast)


class Gatekeeper:
    """A SOCKS5 proxy that lets the browser reach the public internet and
    nothing else.

    SOCKS rather than an HTTP proxy because it is one question per connection
    whatever goes over it - http, https and websockets alike - and because
    Chromium hands a SOCKS5 proxy the name rather than an address it looked up
    itself, so the only lookup that matters is the one done here.
    """

    def __init__(self, allow: str = "") -> None:
        self.allow = _allowed_list(allow)
        self.port = 0
        self._server: asyncio.base_events.Server | None = None
        #: Every connection open through it, so stopping closes them too.
        self._open: set[asyncio.StreamWriter] = set()
        #: The names refused lately, newest last, so a page that would not
        #: load can be explained rather than reported as a network error.
        self.refused: list[tuple[float, str]] = []

    async def start(self) -> int:
        if self._server is None:
            self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
            self.port = self._server.sockets[0].getsockname()[1]
            log.info("the browser's gatekeeper is on 127.0.0.1:%d", self.port)
        return self.port

    async def stop(self) -> None:
        # The connections first. Since Python 3.12 a server's `wait_closed`
        # waits for every connection it accepted to finish, so waiting on it
        # with one still open, and closing them only after, waited for ever.
        for writer in list(self._open):
            with contextlib.suppress(Exception):
                writer.close()
        self._open.clear()
        if self._server is not None:
            self._server.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 10)
            self._server = None
            self.port = 0

    def was_refused(self, host: str, since: float) -> bool:
        host = (host or "").lower()
        return any(at >= since and name == host for at, name in self.refused)

    async def vet(self, host: str, port: int) -> str | None:
        """The address to connect to for `host:port`, or None when it may not."""
        host = (host or "").strip().lower().rstrip(".")
        if not host or not 0 < port < 65536:
            return None
        loop = asyncio.get_running_loop()
        try:
            found = await asyncio.wait_for(
                loop.getaddrinfo(host, port, type=socket.SOCK_STREAM), 10)
        except (OSError, asyncio.TimeoutError):
            return None
        addresses = [info[4][0] for info in found]
        if not addresses:
            return None
        if f"{host}:{port}" in self.allow:
            return addresses[0]
        # Every address the name has must be public, not only the first: a
        # name with one public and one private address is somebody choosing
        # which of the two the browser gets.
        if host == "localhost" or host.endswith(".localhost") or \
                not all(is_public(a) for a in addresses):
            self.refused = (self.refused + [(time.time(), host)])[-20:]
            log.warning("the browser was refused %s:%d, which is not on the public "
                        "internet", host, port)
            return None
        return addresses[0]

    async def _serve(self, reader: asyncio.StreamReader,
                     writer: asyncio.StreamWriter) -> None:
        upstream: asyncio.StreamWriter | None = None
        self._open.add(writer)
        try:
            ver, count = await asyncio.wait_for(reader.readexactly(2), 15)
            await reader.readexactly(count)
            if ver != 5:
                return
            writer.write(b"\x05\x00")                      # no authentication
            ver, cmd, _, kind = await asyncio.wait_for(reader.readexactly(4), 15)
            if kind == 1:
                host = socket.inet_ntop(socket.AF_INET, await reader.readexactly(4))
            elif kind == 4:
                host = socket.inet_ntop(socket.AF_INET6, await reader.readexactly(16))
            elif kind == 3:
                size = (await reader.readexactly(1))[0]
                # Chromium sends a name as ASCII, international ones in
                # punycode; anything else is not a name it sent.
                host = (await reader.readexactly(size)).decode("ascii")
            else:
                writer.write(b"\x05\x08\x00\x01" + b"\x00" * 6)
                return
            port = struct.unpack("!H", await reader.readexactly(2))[0]
            if cmd != 1:                                   # CONNECT only
                writer.write(b"\x05\x07\x00\x01" + b"\x00" * 6)
                return
            address = await self.vet(host, port)
            if address is None:
                writer.write(b"\x05\x02\x00\x01" + b"\x00" * 6)   # not allowed
                return
            try:
                up_reader, upstream = await asyncio.wait_for(
                    asyncio.open_connection(address, port), 20)
            except (OSError, asyncio.TimeoutError):
                writer.write(b"\x05\x05\x00\x01" + b"\x00" * 6)   # refused
                return
            writer.write(b"\x05\x00\x00\x01" + b"\x00" * 6)
            await writer.drain()
            self._open.add(upstream)
            await asyncio.gather(_pipe(reader, upstream), _pipe(up_reader, writer))
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError, OSError,
                UnicodeError):
            pass
        finally:
            for end in (upstream, writer):
                if end is not None:
                    self._open.discard(end)
                    with contextlib.suppress(Exception):
                        end.close()


async def _pipe(source: asyncio.StreamReader, sink: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await source.read(65536)
            if not chunk:
                break
            sink.write(chunk)
            await sink.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        with contextlib.suppress(Exception):
            if sink.can_write_eof():
                sink.write_eof()
