"""The rescue service: the recovery page, and this Rouh's address while Rouh itself is not there.

Part of the protected core (guard/README.md, "The recovery page"). It runs in the core's container
from the first second of its start until its end, beside Rouh and never inside it, on the protected
core's own files alone. Three doors, all of which end here:

- ``web.sock``: a request for /recover that Rouh's own server handed over, connection and all
  (``guard/front/sitecustomize.py``).
- **Rouh's own port**, whenever Rouh is not on it: while it starts, when it stopped, when it cannot
  start. /recover is the same page; every other address says that Rouh is starting or not running, with
  the way to /recover. /healthz answers 503, so nothing takes this for Rouh.
- **Rouh's address through the relay**, whenever Rouh's own tunnel is not up: with the settings Rouh
  last used, so the address on a phone answers then too. Rouh's own tunnel always goes first.

``control.sock`` is how the start script, Rouh's server and its tunnel say where they are.

What it may do is a short list: ask the guard to go back, to update or to look at the screen; end
Rouh's process, which starts it again; send one problem report. It writes nothing to anyone's data.
A Rouh that answers nothing for three minutes is ended too, so that it starts again.
"""
from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import os
import platform
import re
import secrets
import signal
import subprocess
import time
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from . import land, page, people

RUN = Path(os.environ.get("ROUH_RESCUE_RUN", "/run/rouh-rescue"))
PORT = int(os.environ.get("ROUH_PORT") or "8021")
HOST = os.environ.get("ROUH_HOST", "0.0.0.0")
GUARD = os.environ.get("ROUH_GUARD_SOCKET", "/run/guard/guard.sock")
#: The start script's own process, which becomes rouh-guard-run: its end is the container's.
MAIN = int(os.environ.get("ROUH_RESCUE_MAIN", "0") or 0)
BODY = 64 * 1024
#: How long something big sent to Rouh while it is away is read before it is told so.
AWAY_READ = 25.0
FORM = "rouh_rescue"
#: A Rouh that was up and answers nothing this many looks in a row, `LOOK` seconds apart, is ended.
LOOK = float(os.environ.get("ROUH_RESCUE_LOOK") or "10")
DEAF = int(os.environ.get("ROUH_RESCUE_DEAF") or "18")
#: How long Rouh's own tunnel may be away before this one opens: Rouh gone, and Rouh there without one.
TUNNEL_GONE = float(os.environ.get("ROUH_RESCUE_TUNNEL_AFTER") or "8")
TUNNEL_MISSING = 90.0
#: The same after a stop on purpose: nobody waits for a Rouh that said it goes.
TUNNEL_PLANNED = 1.0
#: The mark a Rouh leaves as it stops on purpose (rouh/restarts.py), and how long it is about this start.
MARK, MARK_FOR = "stopped-on-purpose.json", 1200
#: What Rouh wrote down of what it is changing as it went (rouh/evolving.py), and how long it is about this restart.
CHANGED, CHANGED_FOR = "evolving.json", 1200
#: Rouh Mobile's own page, which asks across origins (rouh/web/mobile.py, the same list and headers). Nothing said
#: to it here is anybody's, and no call rides on a cookie.
APP_ORIGINS = frozenset({"capacitor://localhost", "ionic://localhost", "https://localhost", "http://localhost"})
APP_HEADERS = "Content-Type, Rouh-Device, Rouh-Time, Rouh-Nonce, Rouh-Signature, Rouh-App"
#: What the evolving screen draws Rouh with: its own script beside this file, and two files of the release's that
#: the image keeps a copy of (guard/Dockerfile); in a checkout they are read where Rouh has them.
_THEIRS = Path(__file__).resolve().parents[2] / "rouh" / "static"
ORB = {"orb.js": (page.ORB / "orb.js",), "three.js": (page.ORB / "three.module.min.js", _THEIRS / "three" / "three.module.min.js"),
       "rules.json": (page.ORB / "orb-branching.json", _THEIRS / "orb-branching.json")}
_packed: dict[str, bytes] = {}


def inside(path) -> str:
    """An address of this Rouh's own to go back to, or its front page: never another site's."""
    path = str(path or "")
    if not (path.startswith("/") and path.isascii() and path.isprintable() and len(path) < 1000) or path[1:2] == "/" or "\\" in path or " " in path:
        return "/"
    if path.split("?")[0].rstrip("/") in ("/m/enter", "/login", "/healthz"):
        return "/"
    return path


def alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
    except (OSError, IndexError):
        return False


async def ask_guard(op: str, timeout: float = 20, **more) -> dict:
    """One question to the guard; {} when it does not answer."""
    async def one() -> dict:
        r, w = await asyncio.open_unix_connection(GUARD, limit=16 * 1024 * 1024)
        try:
            w.write((json.dumps({"contract": 1, "op": op, **more}) + "\n").encode())
            await w.drain()
            got = json.loads(await r.readline() or b"{}")
            return got if isinstance(got, dict) else {}
        finally:
            w.close()
    try:
        return await asyncio.wait_for(one(), timeout)
    except (OSError, ValueError, asyncio.TimeoutError):
        return {}


class Ask:
    """One request, read whole: its parts, and who sent it."""

    def __init__(self, method: str, target: str, headers: dict, body: bytes, peer: str):
        self.method, self.headers, self.body, self.peer = method, headers, body, peer
        parts = urlsplit(target if target.startswith("/") else "/")
        self.path = parts.path.rstrip("/") or "/"
        self.search = parts.query
        self.query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.form = {}
        if method == "POST":
            self.form = {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True).items()}
        self.cookies = {}
        with contextlib.suppress(CookieError):
            self.cookies = {k: v.value for k, v in SimpleCookie(headers.get("cookie", "")).items()}
        local = peer in ("", "::1") or peer.startswith("127.")
        # Only the tunnel, which is on this machine, may say whose address it brings.
        sent = headers.get("x-forwarded-for") or headers.get("x-real-ip") or ""
        self.ip = (sent.split(",")[-1].strip() or peer) if local else peer
        said = headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        self.https = said == "https" if said else "x-rouh-relay" in headers or "x-rouh-edge" in headers

    def from_here(self) -> bool:
        """A form sent by a page of this very address, as the browser itself says."""
        site = self.headers.get("sec-fetch-site")
        if site and site != "same-origin":
            return False
        origin = self.headers.get("origin")
        if not origin or origin == "null":
            return site == "same-origin"
        return urlsplit(origin).netloc.lower() == self.headers.get("host", "").lower() or site == "same-origin"


class Answer:
    def __init__(self, body: str | bytes = "", status: int = 200, kind: str = "text/html; charset=utf-8", headers=(), nonce: str = "",
                 scripts: str = "", keep: str = "no-store"):
        self.body = body.encode() if isinstance(body, str) else body
        self.status, self.headers = status, [("Content-Type", kind), *headers]
        self.nonce, self.scripts, self.keep = nonce, scripts, keep

    def raw(self, head: bool = False) -> bytes:
        words = {200: "OK", 204: "No Content", 303: "See Other", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
                 413: "Content Too Large", 503: "Service Unavailable"}
        csp = (f"default-src 'none'; style-src 'nonce-{self.nonce}'; script-src 'nonce-{self.nonce}'{self.scripts}; connect-src 'self'; "
               "img-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        lines = [f"HTTP/1.1 {self.status} {words.get(self.status, 'OK')}",
                 *(f"{k}: {v}" for k, v in self.headers), f"Content-Length: {len(self.body)}", "Connection: close",
                 f"Cache-Control: {self.keep}", "X-Content-Type-Options: nosniff", "Referrer-Policy: same-origin",
                 "X-Robots-Tag: noindex", f"Content-Security-Policy: {csp}"]
        return "\r\n".join(lines).encode() + b"\r\n\r\n" + (b"" if head else self.body)


def to(where: str, *cookies: str) -> Answer:
    return Answer("", 303, headers=[("Location", where), *(("Set-Cookie", c) for c in cookies)])


class Rescue:
    def __init__(self):
        self.phase, self.step, self.phase_at = "starting", "", time.time()
        self.app = 0                # Rouh's own server's process, once it said hello
        self.app_has_port = False
        self.was_up = False         # it answered at least once
        self.quiet = 0              # looks in a row it did not answer
        self.server: asyncio.Server | None = None
        self.tunnel: subprocess.Popen | None = None
        self.their_tunnel = 0       # Rouh's own frpc
        self.tunnel_gone = time.monotonic()
        self.guard: dict = {}
        self.guard_at = 0.0
        self.last_restart = 0.0
        self.broken_said = 0.0
        self.name = ""
        self.said: dict = {}        # one line for the next look of the page, after something was pressed
        self.port_lock = asyncio.Lock()
        self.known: dict[str, tuple[float, dict | None]] = {}      # who a session is, for a minute
        self.went_at = 0.0          # when Rouh stopped on purpose, while it is not back; 0 for never
        self.recall()
        self.planned()

    def recall(self) -> None:
        """Where Rouh is, from the rescue service before this one in the same container, if it ended."""
        try:
            was = json.loads((RUN / "state.json").read_text())
        except (OSError, ValueError):
            return
        if was.get("main") == MAIN:
            self.phase, self.step, self.app, self.their_tunnel = was["phase"], was["step"], was["app"], was["tunnel"]
            self.app_has_port = self.was_up = bool(was["has_port"])
            self.went_at = float(was.get("went") or 0)

    def planned(self) -> bool:
        """Whether Rouh is away because it said so as it went, which is what an update does. Its next start takes
        the mark away, so it is kept here until Rouh answers again."""
        if not self.went_at and not self.app_has_port:
            with contextlib.suppress(OSError):
                at = (people.DATA / MARK).stat().st_mtime
                if 0 <= time.time() - at < MARK_FOR:
                    self.went_at = at
        return bool(self.went_at)

    def keep(self) -> None:
        with contextlib.suppress(OSError):
            tmp = RUN / "state.tmp"
            tmp.write_text(json.dumps({"main": MAIN, "phase": self.phase, "step": self.step, "app": self.app,
                                       "has_port": self.app_has_port, "tunnel": self.their_tunnel, "went": self.went_at}))
            tmp.replace(RUN / "state.json")

    # --- where Rouh is ---------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self.app_has_port and alive(self.app) and self.was_up and self.quiet < 3

    def about(self) -> dict:
        """Rouh as the pages say it: the guard's account of the versions, and this one's of the process."""
        g = self.guard or {}
        s = {"name": self.name, "running": self.running, "newer": g.get("newer") or "", "broken": bool(g.get("broken")),
             "trail": g.get("trail") or [], "back": g.get("back"), "going": g.get("going"), "starting": self.starting(), "step": self.step}
        cur = g.get("current") or {}
        label = cur.get("label") or "this version"
        back = s["back"] or {}
        again = str(g.get("failed") or "").startswith("Going back did not work") and s["newer"]
        fix = "back" if back.get("ok") and not again else "update" if s["newer"] else "restart"
        if not s["running"] and not (s["starting"] and not s["broken"]):
            for r in s["trail"]:
                r["label"] = r["label"].replace(", running now", ", the version it is on")
            s.update(broken=True, headline="Rouh is not running", main=fix if g else "restart",
                     lead=self.step if self.phase == "down" and self.step else "It stopped, and has not started again.")
            if not g:
                s["lead"] += " The part that changes versions does not answer either. Starting again often helps."
        elif not s["running"]:
            for r in s["trail"]:
                r["label"] = r["label"].replace(", running now", ", the version it is on")
            s.update(headline="Rouh is starting", lead=self.step or "It opens by itself when it is ready.", main="open")
        elif s["broken"]:
            s["main"] = fix
            s["headline"] = "Rouh’s screen does not open" + (" since the last update" if cur.get("update") else "")
            s["lead"] = {"back": "", "update": ""}.get(
                fix, ("There is no newer version yet." if back else "There is no earlier version to go back to and no newer one yet.")
                + " Rouh looks for a repaired one every ten minutes and takes it by itself.")
        elif not g:
            s.update(main="open", headline="Rouh is running", lead="The part that changes versions does not answer just now, so only "
                     "starting again and the report are here.")
        else:
            s["main"] = "open"
            opened = bool(cur.get("opened"))
            s["headline"] = {"auto": "Rouh works, on the version before", "owner": f"Rouh works, and is back on {label}"}.get(
                cur.get("went_back") or "", "Rouh works") if opened else "Rouh is running"
            s["lead"] = {"auto": "Rouh went back by itself. Nothing was lost. The version that did not open is not installed again by itself.",
                         "owner": "Nothing was lost. The version you left is not installed again by itself."}.get(cur.get("went_back") or "", "") if opened else "Its screen has not been tried yet on this version."
            if opened and not s["newer"]:
                s["lead"] = " ".join(x for x in (s["lead"], f"It is on the newest version, {g['newest']}." if g.get("newest") else
                                                 "Whether there is a newer version is not known: rouh.land did not answer." if g.get("newest_unknown") else "") if x)
        s["mark"] = people._keyed("mark", json.dumps([s["headline"], s["main"], s["newer"], s["running"], s["going"] and s["going"].get("step"), s["trail"]]))[:12]
        return s

    def starting(self) -> bool:
        """Whether Rouh is on its way: a start that is not taking longer than one does."""
        return self.phase in ("starting", "server") and time.time() - self.phase_at < 1200 and not self.failing()

    def failing(self) -> bool:
        """Whether Rouh keeps stopping as it starts: the last three starts within an hour all failed."""
        return len([t for t in self._fails() if time.time() - t < 3600]) >= 3

    def _fails(self) -> list:
        try:
            got = json.loads((people.DATA / "rescue" / "fails.json").read_text())
            return [float(t) for t in got][-10:]
        except (OSError, ValueError, TypeError):
            return []

    def _write_fails(self, fails: list) -> None:
        with contextlib.suppress(OSError):
            path = people.DATA / "rescue" / "fails.json"
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_text(json.dumps(fails[-10:]))

    async def look(self, *, fresh: bool = False) -> None:
        """The guard's account, kept for a few seconds."""
        if not fresh and time.monotonic() - self.guard_at < 2:
            return
        self.guard_at = time.monotonic()
        got = await ask_guard("rescue", 8)
        self.guard = got if got.get("ok") else {}

    # --- the port --------------------------------------------------------------------------------

    async def take_port(self) -> None:
        async with self.port_lock:
            if self.server is None:
                with contextlib.suppress(OSError):
                    self.server = await asyncio.start_server(self.from_port, HOST, PORT)
                    print("rescue: Rouh is not on its port; the recovery page answers there", flush=True)

    async def leave_port(self) -> None:
        async with self.port_lock:
            if self.server is not None:
                self.server.close()
                self.server = None

    async def control(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            words = (await asyncio.wait_for(reader.readline(), 5)).decode(errors="replace").split(None, 1)
            what, rest = (words + ["", ""])[:2]
            rest = rest.strip()
            if what == "say":               # the start script: where the start is
                if self.phase != "down" or rest != self.step:
                    self.phase, self.step, self.phase_at = "starting", rest[:300], time.time()
            elif what == "server":          # Rouh's server is about to start: the port is let go of, whoever it is
                self.phase, self.step, self.phase_at, self.app = "server", "", time.time(), 0
                await self.leave_port()
            elif what == "hello":           # its server is here and has the door: the port is held for it until it asks
                self.app, self.app_has_port, self.was_up, self.quiet = int(rest or 0), False, False, 0
                await self.take_port()
            elif what == "yield" and rest == "port":
                self.app_has_port = True
                await self.leave_port()
            elif what == "yield" and rest.startswith("tunnel"):
                self.their_tunnel = int(rest.split()[1])
                await asyncio.to_thread(self.end_tunnel)
            elif what == "down":            # the start script or rouh-guard-run: it stopped and is not there
                self.phase, self.step, self.phase_at, self.app, self.app_has_port = "down", rest[:300], time.time(), 0, False
                self._write_fails([*self._fails(), time.time()])
                await self.take_port()
            self.keep()
            writer.write(b"ok\n")
            await writer.drain()
        except (OSError, ValueError, IndexError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    async def watch(self) -> None:
        """Takes the port back when Rouh goes, sees whether Rouh answers, keeps the address open."""
        last_look = 0.0
        while True:
            try:
                if self.app_has_port and self.was_up and alive(self.app) and not await self.port_answers():
                    # It let go of its port and is still here: it is finishing on purpose, which takes up to half a
                    # minute, and whoever asks meanwhile is answered here.
                    self.phase, self.step, self.phase_at = "starting", "", time.time()
                    self.went_at, self.app, self.app_has_port = time.time(), 0, False
                    await self.take_port()
                if self.app and not alive(self.app):
                    if self.app_has_port:
                        self.phase, self.step, self.phase_at = "starting", "", time.time()
                    self.app, self.app_has_port = 0, False
                    await self.take_port()
                if self.phase == "starting" and self.server is None and not self.app:
                    await self.take_port()
                await asyncio.to_thread(self.keep_tunnel)
                if self.app_has_port and time.monotonic() - last_look >= (LOOK if self.was_up else 1):
                    last_look = time.monotonic()
                    await self.probe()
            except Exception as exc:  # noqa: BLE001 - one bad look never stops the next
                print(f"rescue: a look stumbled: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(0.5)

    async def port_answers(self) -> bool:
        """Whether anything takes a connection on Rouh's port. A slow Rouh does; only a closed port does not."""
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", PORT), 5)
            w.close()
        except ConnectionRefusedError:
            return False
        except (OSError, asyncio.TimeoutError):
            return True
        return True

    async def probe(self) -> None:
        """Whether Rouh's server answers at all: its own loop hands /recover/ping over, or it does not."""
        try:
            async def one() -> bytes:
                r, w = await asyncio.open_connection("127.0.0.1", PORT)
                try:
                    w.write(b"GET /recover/ping HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                    await w.drain()
                    return await r.read(2000)
                finally:
                    w.close()
            ok = b"rouh-recover-pong" in await asyncio.wait_for(one(), 8)
        except (OSError, asyncio.TimeoutError):
            ok = False
        if ok:
            if not self.was_up:
                self.phase, self.step, self.phase_at, self.went_at = "up", "", time.time(), 0.0
            self.was_up, self.quiet = True, 0
            if self._fails() and time.time() - self.phase_at > 120:
                self._write_fails([])
            return
        if not self.was_up:
            return
        self.quiet += 1
        if self.quiet >= DEAF:
            print(f"rescue: Rouh has answered nothing for {int(DEAF * LOOK)} seconds; it is started again", flush=True)
            self.quiet = 0
            self.restart()

    def restart(self) -> None:
        """End Rouh's process: its container ends with it, and Docker starts it again."""
        self.last_restart = time.time()
        if self.phase in ("server", "up"):
            os.kill(MAIN, signal.SIGTERM)       # rouh-guard-run: it lets Rouh finish, then ends it
        else:
            os.kill(MAIN, signal.SIGKILL)       # a start that hangs or failed: a script waiting for its step

    # --- the address ------------------------------------------------------------------------------

    def _relay(self) -> dict:
        try:
            held = json.loads((people.DATA / "relay" / "state.json").read_text())
            return held if isinstance(held, dict) else {}
        except (OSError, ValueError):
            return {}

    def keep_tunnel(self) -> None:
        """Rouh's address, with the settings its own tunnel last had, while that one is not there."""
        if alive(self.their_tunnel):
            self.tunnel_gone = time.monotonic()
            return
        if self.tunnel is not None and self.tunnel.poll() is None:
            if not self._relay().get("on"):
                self.end_tunnel()
            return
        if time.monotonic() - self.tunnel_gone < (TUNNEL_MISSING if self.app_has_port else TUNNEL_PLANNED if self.planned() else TUNNEL_GONE):
            return
        self.tunnel_gone = time.monotonic()     # one try, then as long again
        held, cfg = self._relay(), people.DATA / "relay" / "frpc.toml"
        if not held.get("on") or not held.get("hostname") or not cfg.is_file():
            return
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(cfg.parent), "ROUH_FRP_TOKEN": land.unseal(held.get("auth_token") or ""),
               "ROUH_FRP_SECRET": land.unseal(held.get("secret") or ""), "ROUH_FRP_ADMIN": secrets.token_urlsafe(18)}
        proxy = os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY") or ""
        if proxy:
            env["http_proxy"] = proxy
        with open(cfg.parent / "frpc.log", "ab") as out:
            self.tunnel = subprocess.Popen(["setpriv", "--pdeathsig", "TERM", "--", os.environ.get("ROUH_RESCUE_FRPC", "/usr/local/bin/frpc"), "-c", str(cfg)],
                                           stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True)
        print("rescue: Rouh's own tunnel is not there; the rescue service keeps its address open", flush=True)

    def end_tunnel(self) -> None:
        if self.tunnel is not None and self.tunnel.poll() is None:
            self.tunnel.terminate()
            try:
                self.tunnel.wait(4)
            except subprocess.TimeoutExpired:
                self.tunnel.kill()
                self.tunnel.wait()
        self.tunnel = None

    # --- requests -----------------------------------------------------------------------------------

    async def from_port(self, reader, writer) -> None:
        peer = (writer.get_extra_info("peername") or ("",))[0]
        await self.serve(reader, writer, peer)

    async def from_rouh(self, reader, writer) -> None:
        try:
            line = (await asyncio.wait_for(reader.readline(), 10)).decode(errors="replace").split()
        except (OSError, ValueError, asyncio.TimeoutError):
            line = []
        if not line or line[0] != "ROUH-RESCUE":
            writer.close()
            return
        await self.serve(reader, writer, line[1] if len(line) > 1 else "")

    async def serve(self, reader, writer, peer: str) -> None:
        try:
            ask = await asyncio.wait_for(self.read(reader, peer), 30)
            if isinstance(ask, Ask):
                try:
                    answer = await self.answer(ask)
                except people.NoDatabase:
                    answer = self.simple(ask, "Rouh’s data does not answer", "A new sign-in needs it. A browser that was already signed in "
                                         "can still use this page. If it stays so, restart the computer Rouh runs on.", 503, button="Try again")
                except (people.Not, land.Refused) as exc:
                    answer = self.simple(ask, "That was not done", str(exc), 400)
                except Exception as exc:  # noqa: BLE001 - said to the person, and in the log
                    print(f"rescue: {ask.method} {ask.path} broke: {type(exc).__name__}: {exc}", flush=True)
                    answer = self.simple(ask, "The recovery page stumbled", "Nothing was changed. Try again.", 503)
                writer.write(answer.raw(ask.method == "HEAD"))
            elif ask is not None:
                writer.write(ask.raw())
            await asyncio.wait_for(writer.drain(), 30)
        except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            writer.close()

    async def read(self, reader, peer: str):
        head = await reader.readuntil(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) != 3:
            return None
        headers = {}
        for ln in lines[1:]:
            k, sep, v = ln.partition(":")
            if sep:
                headers[k.strip().lower()] = v.strip()
        size = headers.get("content-length", "0")
        if "transfer-encoding" in headers or not size.isdigit() or int(size) > BODY:
            path = urlsplit(parts[1] if parts[1].startswith("/") else "/").path
            if path == page.ROOT or path.startswith(page.ROOT + "/"):
                return Answer("Too much was sent.", 413, "text/plain; charset=utf-8")
            # Something for Rouh, such as a photo for a chat: Rouh is away, and it is not too big. What is sent
            # is taken off the line first (the caller waits 30 s at most), since a browser whose sending is cut
            # off hears no answer at all.
            with contextlib.suppress(OSError, asyncio.TimeoutError):
                await asyncio.wait_for(self.swallow(reader, int(size) if size.isdigit() else 0), AWAY_READ)
            return self.away()
        body = await reader.readexactly(int(size)) if int(size) else b""
        return Ask(parts[0].upper(), parts[1], headers, body, peer)

    @staticmethod
    async def swallow(reader, size: int) -> None:
        """Read what was sent and keep none of it."""
        while size > 0 and (got := await reader.read(min(size, BODY))):
            size -= len(got)

    def away(self) -> Answer:
        return Answer("Rouh is not running just now.", 503, "text/plain; charset=utf-8", [("Retry-After", "5")])

    def simple(self, ask: Ask, title: str, said: str, status: int = 200, button: str = "Back") -> Answer:
        n = secrets.token_urlsafe(12)
        return Answer(page.simple(title, said, nonce=n, name=self.name, button=button), status, nonce=n)

    async def answer(self, ask: Ask) -> Answer:
        n = secrets.token_urlsafe(12)
        path = ask.path
        if path == "/recover/ping":
            return Answer("rouh-recover-pong", kind="text/plain")
        if path.startswith(page.ROOT + "/orb/"):
            return await self.orb(ask, path.rsplit("/", 1)[1])
        if path != page.ROOT and not path.startswith(page.ROOT + "/"):
            return await self.not_rouh(ask, n)
        if ask.method not in ("GET", "HEAD", "POST"):
            return Answer("", 405)
        key = ask.cookies.get(people.COOKIE, "")
        who = await asyncio.to_thread(people.signed_in, key)
        if path == "/recover/state":
            if who is None:
                return Answer(json.dumps({"running": self.running, "starting": self.starting(), "mark": ""}), kind="application/json")
            await self.look()
            s = self.about()
            return Answer(json.dumps({"running": s["running"], "starting": s["starting"], "mark": s["mark"]}), kind="application/json")
        if path == "/recover/sign-in":
            return await self.sign_in(ask, n) if who is None or ask.method == "POST" else to(page.ROOT)
        if who is None:
            return to("/recover/sign-in") if ask.method != "POST" else self.simple(ask, "Sign in first", "You were signed out. Nothing was changed.", 403)
        await self.look(fresh=ask.method == "GET")
        s = self.about()
        token = people.form_token(key)
        what = path.removeprefix(page.ROOT).strip("/")
        if ask.method == "POST":
            if what == "broken":        # the dead page itself, by sendBeacon: no form, so the browser's word alone
                if not ask.from_here():
                    return Answer("", 403)
                if time.time() - self.broken_said > 20:
                    self.broken_said = time.time()
                    await ask_guard("look", by="the page of a browser it did not open in")
                return Answer(json.dumps({"ok": True}), kind="application/json")
            if not ask.from_here() or not people.right_token(key, ask.form.get("token", "")):
                return self.simple(ask, "That page was too old", "Nothing was changed. Open the recovery page again and press once more.", 403)
            if what in page.ACTIONS:
                return await self.act(ask, what, s)
            if what == "report":
                return await self.report(ask, n, s, who, token)
            return self.simple(ask, "There is no such thing here", "Nothing was changed.", 404)
        if what == "":
            if s.get("going"):
                return Answer(page.going(s, nonce=n), nonce=n)
            said, self.said = (self.said, {}) if ask.method == "GET" else ({}, self.said)
            failed = (self.guard or {}).get("failed") or ""
            return Answer(page.home(s, token=token, nonce=n, said=said.get("said") or failed, wrong=bool(said.get("wrong") or (failed and not said))), nonce=n)
        if what in page.ACTIONS:
            why = self.cannot(what, s)
            if why:
                return self.simple(ask, "Not just now", why)
            return Answer(page.sure(s, what, token=token, nonce=n), nonce=n)
        if what == "report":
            text = await self.facts()
            if not who["database"]:
                return Answer(page.report(s, text, token=token, nonce=n, ready=False, said="Rouh’s data does not answer, so the report cannot be sent "
                                          "from here. This is what it would say, to copy into an email."), nonce=n)
            return Answer(page.report(s, text, token=token, nonce=n), nonce=n)
        return self.simple(ask, "There is no such page here", "The recovery page has everything there is.", 404)

    async def changed(self, ask: Ask) -> dict | None:
        """What is being changed, with the chats it was asked for in: for the owner's own signed-in browser, and
        nobody else. A visitor, and a Rouh that did not go on purpose, are told nothing."""
        key = ask.cookies.get(people.COOKIE, "")
        if not key or not self.planned():
            return None
        try:
            kept = json.loads((people.DATA / CHANGED).read_text())
            if not 0 <= time.time() - float(kept["at"]) < CHANGED_FOR:
                return None
            # A page asks every few seconds; who it is, is looked up once a minute.
            at, who = self.known.get(key, (0.0, None))
            if time.time() - at > 60:
                who = await asyncio.to_thread(people.signed_in, key)
                self.known = {k: v for k, v in self.known.items() if time.time() - v[0] < 60}
                self.known[key] = (time.time(), who)
            if who is None:
                return None
            said = kept["own"] if who.get("org") in ("", kept["org"]) else kept["others"]
            return said if isinstance(said, dict) and said.get("changes") else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    async def not_rouh(self, ask: Ask, n: str) -> Answer:
        """Any other address of this Rouh, while Rouh is not there to answer it."""
        again = [("Retry-After", "5")]
        if ask.path == "/healthz":
            said = {"ok": False, "starting": self.starting(), "evolving": self.starting() and self.planned()}
            what = await self.changed(ask)
            return Answer(json.dumps({**said, "changed": what} if what else said), 503, "application/json", again)
        if ask.path.startswith("/api/mobile/"):
            return self.app_asks(ask, again)
        if "text/html" not in ask.headers.get("accept", "") or ask.method not in ("GET", "HEAD"):
            return self.away()
        nxt = ask.query.get("next", "/") if ask.path == "/m/enter" else ask.path + (f"?{ask.search}" if ask.search else "")
        s = {"starting": self.starting(), "planned": self.planned(), "since": time.time() - (self.went_at or self.phase_at),
             "changed": await self.changed(ask)}
        return Answer(page.evolving(s, nonce=n, next=inside(nxt), app="RouhMobile/" in ask.headers.get("user-agent", "")), 503,
                      headers=again, nonce=n, scripts=" 'self'")

    def app_asks(self, ask: Ask, again: list) -> Answer:
        """Rouh Mobile, asking Rouh itself. Its first question is for an address that signs its web view in, and with
        no answer it can read it says that Rouh cannot be reached (‹owner›, 31 December 2026: "This is very wrong. If
        it is evolving, it should tell me so"). So it is given this very address, where the screen says what is going
        on and goes on to Rouh; it signs nobody in."""
        origin = ask.headers.get("origin", "")
        ours = [("Access-Control-Allow-Origin", origin), ("Vary", "Origin")] if origin in APP_ORIGINS else []
        if ask.method == "OPTIONS":
            if not ours:
                return Answer("", 403, "text/plain")
            return Answer("", 204, "text/plain", [*ours, ("Access-Control-Allow-Methods", "GET, POST"), ("Access-Control-Allow-Headers", APP_HEADERS), ("Access-Control-Max-Age", "600")])
        if ask.path == "/api/mobile/session" and ask.method == "POST":
            try:
                nxt = json.loads(ask.body or b"{}").get("next")
            except (ValueError, AttributeError):
                nxt = "/"
            return Answer(json.dumps({"url": "/m/enter?next=" + quote(inside(nxt), safe="")}), 200, "application/json", ours)
        said = "Rouh is evolving. Try again in a minute or two." if self.starting() and self.planned() else "Rouh is starting. Try again in a minute or two." if self.starting() else "Rouh is not running just now."
        return Answer(json.dumps({"error": said}), 503, "application/json", [*ours, *again])

    async def orb(self, ask: Ask, name: str) -> Answer:
        """The three files the evolving screen draws Rouh with. They are in every Rouh and are nobody's."""
        where = next((p for p in ORB.get(name, ()) if p.is_file()), None)
        if where is None or ask.method not in ("GET", "HEAD"):
            return Answer("", 404, "text/plain")
        if name not in _packed:
            _packed[name] = await asyncio.to_thread(lambda: gzip.compress(where.read_bytes(), 6, mtime=0))
        return Answer(_packed[name], 200, "application/json" if name.endswith("json") else "text/javascript; charset=utf-8",
                      [("Content-Encoding", "gzip")], keep="public, max-age=3600")

    async def sign_in(self, ask: Ask, n: str) -> Answer:
        browser = ask.cookies.get(FORM, "")
        more = []
        if not re.fullmatch(r"[A-Za-z0-9_-]{32}", browser):
            browser = secrets.token_urlsafe(24)
            more = [("Set-Cookie", f"{FORM}={browser}; Path=/recover; HttpOnly; SameSite=Lax; Max-Age=3600" + ("; Secure" if ask.https else ""))]
        token = people.form_token("sign-in " + browser)

        def show(**kw) -> Answer:
            return Answer(page.sign_in(nonce=n, name=self.name, token=token, other=self.running, **kw), headers=more, nonce=n)

        if ask.method != "POST":
            return show(step="password" if ask.query.get("with") == "password" else "email", email=ask.query.get("email", "")[:254])
        step, email = ask.form.get("step", ""), ask.form.get("email", "").strip()[:254]
        if not ask.from_here() or not people.right_token("sign-in " + browser, ask.form.get("token", "")):
            return show(said="That page was too old. Try once more.", wrong=True, email=email)
        try:
            if step == "code":
                key = await asyncio.to_thread(people.by_code, email, ask.form.get("code", ""))
            elif step == "password":
                key = await asyncio.to_thread(people.by_password, email, ask.form.get("password", ""))
            else:
                if not email:
                    return show(said="Type your email first. The code comes to it.", wrong=True)
                if not await asyncio.to_thread(land.can_send):
                    if self.running:
                        return show(said="This Rouh sends its sign-in emails itself. Sign in on Rouh’s own page, below, or use your password.", wrong=True, email=email)
                    return show(step="password", email=email, said="This Rouh cannot send a code while it is not running. Use your password.", wrong=True)
                await asyncio.to_thread(people.send_code, email, ask.ip, land.letter)
                return show(step="code", email=email)
        except people.Not as exc:
            return show(step=step if step in ("code", "password") else "email", email=email, said=str(exc), wrong=True)
        return to(page.ROOT, f"{people.COOKIE}={key}; Path=/; HttpOnly; SameSite=Lax; Max-Age={people.AGE}" + ("; Secure" if ask.https else ""))

    # --- the three actions, and the report ------------------------------------------------------------

    def cannot(self, what: str, s: dict) -> str:
        """Why this cannot be done now, in a sentence; "" when it can."""
        if s.get("going"):
            return "Something is being done already. The recovery page says how it goes."
        if what == "restart":
            if self.phase == "starting" and time.time() - self.phase_at < 1200:
                return "Rouh is starting already. If it is still starting in twenty minutes, it can be started again from here."
            return "Rouh was started again a moment ago." if time.time() - self.last_restart < 20 else ""
        if not self.guard:
            return "The part that changes versions does not answer. Start Rouh again, then try once more."
        if what == "back":
            back = s.get("back") or {}
            return "" if back.get("ok") else back.get("why") or "There is no earlier version to go back to."
        return "" if s.get("newer") else "There is no newer version than the one Rouh is on."

    async def act(self, ask: Ask, what: str, s: dict) -> Answer:
        why = self.cannot(what, s)
        if why:
            return self.simple(ask, "Not just now", why)
        if what == "restart":
            self.said = {"said": "Rouh is starting again."}
            asyncio.get_running_loop().call_later(1.0, self.restart)
        else:
            got = await ask_guard("go_back" if what == "back" else "update_now", 60, by="the owner, on the recovery page")
            if not got.get("ok"):
                self.said = {"said": str(got.get("refused") or got.get("error") or "The part that changes versions did not answer.")[:500], "wrong": True}
        self.guard_at = 0.0
        return to(page.ROOT)

    async def facts(self) -> str:
        """What a problem report says about this Rouh: versions and errors, nothing of the person's."""
        g = self.guard or {}
        rows = [r for r in (g.get("trail") or [])]
        lines = [f"Rouh’s screen: {'did not open' if g.get('broken') else 'opened' if (g.get('current') or {}).get('opened') else 'not tried yet'}",
                 f"Rouh itself: {'running' if self.running else 'starting' if self.starting() else 'not running'}"]
        if g.get("why"):
            lines.append(f"What was seen: {str(g['why'])[:600]}")
        for r in rows:
            at = time.strftime("%d %B %Y, %H:%M UTC", time.gmtime(r["at"])) if r.get("at") else ""
            lines.append(f"{r['label']}: {str(r.get('said', '')).replace('{at}', at)}")
        if self.step and not self.running:
            lines.append(f"The start: {self.step}")
        if (g.get("back") or {}).get("why"):
            lines.append(f"Going back: {g['back']['why']} {g['back'].get('detail') or ''}".strip())
        lines.append(f"Runs on: {platform.system()}, {platform.machine()}; recovery part {g.get('core') or 'not answering'}")
        return "\n".join(lines)

    async def report(self, ask: Ask, n: str, s: dict, who: dict, token: str) -> Answer:
        text, words = await self.facts(), ask.form.get("words", "").strip()[:4000]
        if not who["database"]:
            return self.simple(ask, "The report was not sent", "Rouh’s data does not answer, so there is nothing to send it with yet.", 503)
        sent = await asyncio.to_thread(land.report, who, (words + "\n\n" if words else "") + "From the recovery page:\n" + text,
                                       str((self.guard.get("current") or {}).get("label") or ""))
        title, said = (("The report is sent", "Rouh’s makers answer to your sign-in email.") if sent else
                       ("The report is saved", "Rouh’s makers could not be reached just now. Rouh sends it by itself once it runs."))
        return self.simple(ask, title, said, button="Back to the recovery page")

    # --- all of it -----------------------------------------------------------------------------------

    async def look_for_guard(self) -> None:
        """The guard asks for one thing: a short sign-in of the owner's, to open the screen with (opened.py)."""
        while True:
            try:
                got = await ask_guard("open_check", 8)
                if got.get("wanted") and os.environ.get("ROUH_GUARD_OPEN", "1") == "0":
                    await ask_guard("open_check_session", 8, id=got["wanted"], session="", none="the looks are turned off in this installation's settings")
                elif got.get("wanted"):
                    try:
                        who = await asyncio.to_thread(people.owner)
                        key = await asyncio.to_thread(people.session, who, 900) if who else ""
                        await ask_guard("open_check_session", 8, id=got["wanted"], session=key, none="" if key else "nobody owns this Rouh yet")
                    except people.NoDatabase:
                        await ask_guard("open_check_session", 8, id=got["wanted"], session="", none="the database does not answer")
                if got.get("ended"):
                    await asyncio.to_thread(people.end_session, got["ended"])
            except Exception as exc:  # noqa: BLE001 - asked again in a moment
                print(f"rescue: the guard's question stumbled: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(3)

    async def remember(self) -> None:
        """Who is signed in, and this Rouh's name, for when the database is away."""
        while True:
            try:
                await asyncio.to_thread(people.remember)
                self.name = await asyncio.to_thread(self._name)
            except people.NoDatabase:
                await asyncio.sleep(10)
                continue
            except Exception as exc:  # noqa: BLE001 - tables that are not there yet
                print(f"rescue: could not note who is signed in: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(300)

    @staticmethod
    def _name() -> str:
        with people.database() as c:
            b = land.born(c)
        return str((b or {}).get("name") or "")

    async def run(self) -> None:
        for name, what in (("web.sock", self.from_rouh), ("control.sock", self.control)):
            path = RUN / name
            path.unlink(missing_ok=True)
            await asyncio.start_unix_server(what, str(path))
            os.chmod(path, 0o600)
        await self.take_port()
        print("rescue: the recovery page is at /recover", flush=True)
        await asyncio.gather(self.watch(), self.look_for_guard(), self.remember())


def main() -> int:
    try:
        asyncio.run(Rescue().run())
    except KeyboardInterrupt:
        pass
    return 0
