"""Puts the recovery page's door in front of Rouh's own server, inside the process that serves it.

Part of the protected core (guard/README.md, "The recovery page"). The core's start script starts
Rouh's server with this folder on ``PYTHONPATH``, so Python runs this file before anything of
Rouh's, in that one process and no other. It changes two things of uvicorn's (the web server the
base image brings), and nothing of Rouh's:

1. **The door.** A request for ``/recover`` is handed, connection and all, to the rescue service's
   own socket, before Rouh's code sees it. Whatever an update did to Rouh's addresses, its sign-in
   or its screens, that address is not theirs. Every other request goes on as it always did, with
   nothing between it and Rouh.
2. **The port.** While Rouh is not running the rescue service answers on its port. Just before the
   server takes the port, it is asked to let go of it.

If any of it cannot be done, Rouh starts as it always did: the rescue service sees that nobody said
hello and keeps away from the port. Standard library only, and never an exception out of here.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.environ.get("ROUH_RESCUE_RUN", "/run/rouh-rescue")


def _not_for_children():
    """Only this process: what Rouh starts gets the environment without this folder."""
    left = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p and os.path.abspath(p) != HERE]
    if left:
        os.environ["PYTHONPATH"] = os.pathsep.join(left)
    else:
        os.environ.pop("PYTHONPATH", None)


def _tell(line, wait=0.0):
    """One line to the rescue service, and its answer when `wait` seconds are given for one."""
    import socket

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(wait or 1.0)
            s.connect(os.path.join(RUN, "control.sock"))
            s.sendall(line.encode() + b"\n")
            return s.recv(100).decode(errors="replace").strip() if wait else ""
    except OSError:
        return ""


def _install():
    import asyncio

    import uvicorn.server
    from uvicorn.protocols.http import auto

    Theirs = auto.AutoHTTPProtocol
    ASKS = tuple(m + b" /recover" for m in (b"GET", b"HEAD", b"POST"))

    def for_rescue(data):
        for a in ASKS:
            if data.startswith(a):
                return data[len(a):len(a) + 1] in (b" ", b"/", b"?")
        return False

    class Back(asyncio.Protocol):
        """The rescue service's end of a connection handed over."""

        def __init__(self, front):
            self.front = front

        def data_received(self, data):
            if not self.front.transport.is_closing():
                self.front.transport.write(data)

        def connection_lost(self, exc):
            if not self.front.transport.is_closing():
                self.front.transport.close()

    class Door(Theirs):
        _rescue = None      # the transport to the rescue service, once this connection is its own
        _early = None       # what came before that transport was there

        def data_received(self, data):
            if self._early is not None or self._rescue is not None:
                if self._rescue is not None:
                    self._rescue.write(data)
                elif len(self._early) < 1 << 20:
                    self._early += data
                return
            cycle = getattr(self, "cycle", None)
            if (cycle is None or cycle.response_complete) and for_rescue(data):
                self._early = bytearray(data)
                self._unset_keepalive_if_required()
                self._going = self.loop.create_task(self._hand_over())
                return
            super().data_received(data)

        async def _hand_over(self):
            try:
                peer = (self.transport.get_extra_info("peername") or ("",))[0]
                rescue, _ = await self.loop.create_unix_connection(lambda: Back(self), os.path.join(RUN, "web.sock"))
                rescue.write(b"ROUH-RESCUE " + str(peer).encode() + b"\n" + bytes(self._early))
                self._rescue = rescue
            except Exception:  # noqa: BLE001 - said to the browser, never raised into Rouh's loop
                said = b"The recovery page does not answer just now. Try again in a minute."
                self.transport.write(b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/plain; charset=utf-8\r\n"
                                     b"Connection: close\r\nContent-Length: %d\r\n\r\n%s" % (len(said), said))
                self.transport.close()

        def connection_lost(self, exc):
            if self._rescue is not None:
                self._rescue.close()
            super().connection_lost(exc)

    auto.AutoHTTPProtocol = Door

    start = uvicorn.server.Server.startup

    async def startup(self, *a, **kw):
        ready = self.lifespan.startup

        async def then_the_port(*b, **k):
            await ready(*b, **k)
            await asyncio.to_thread(_tell, "yield port", 5.0)

        self.lifespan.startup = then_the_port
        return await start(self, *a, **kw)

    uvicorn.server.Server.startup = startup
    # Rouh's page asks this before it sends anyone to /recover (rouh/rescuepage.py): a protected core
    # from before 1.3 has no such page.
    if _tell("hello %d" % os.getpid(), 3.0) == "ok":
        os.environ["ROUH_RESCUE_PAGE"] = "/recover"


try:
    _not_for_children()
    _asked = getattr(sys, "orig_argv", [])
    if "uvicorn" in _asked and any(a.endswith("server:app") for a in _asked):
        _install()
except Exception as exc:  # noqa: BLE001 - Rouh starts whatever happens here
    print("rescue: the recovery page's door could not be put in (%s: %s); Rouh starts without it"
          % (type(exc).__name__, exc), flush=True)
