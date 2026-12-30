"""The supervisor: the one task that keeps the phone address up while its owner has it on, and how often
it looks. The one there is, `relay.SUPERVISOR`, is made in `rouh/relay.py`, which starts and stops it.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import os
import secrets
import time

log = logging.getLogger("rouh.relay")

#: How often a Rouh still on an old domain asks rouh.land again when that did not move it. It has no
#: working address until it does, so minutes, not the hour it was while the old one still answered.
MOVE_GAP = 300.0
#: How often the supervisor looks at frpc, and checks the address from outside.
LOOK_EVERY = 3.0
#: Every minute since 10 December 2026 (was 10 minutes): the night every rouh.page address failed, a
#: Rouh said "connected" for hours while nobody could open it (`docs/relay-outage-2026-12-10.md`).
CHECK_EVERY = 60.0
USAGE_EVERY = 1800.0
RENEW_LOOK_EVERY = 6 * 3600.0


class Supervisor:
    """Keeps frpc running while the owner has the address on: claims first if need be, gets and
    renews the certificate, starts frpc again when it ends, and says what is happening."""

    def __init__(self):
        #: (name, until): `move_soon`.
        self._moving = ("", 0.0)
        self.task: asyncio.Task | None = None
        self.proc: asyncio.subprocess.Process | None = None
        self.admin_port = 0
        self.admin_password = ""
        self.state = "off"
        self.said = ""
        self.ever_connected = False
        self.since = 0.0
        self.restart_wanted = False
        # A name was just chosen: its certificate is asked for now, not after a backoff.
        self.cert_now = False
        # The names frpc was started with on its https side (`frpc_config`: only those the certificate
        # covered then), so a name the certificate covers since is never left off it.
        self.locked: list[str] = []
        # Every name frpc was started with, and whether its line to the relay was up at the last look.
        self.carried: list[str] = []
        self.carried_up = False

    # what the page sees

    def snapshot(self) -> dict:
        return {"state": self.state, "said": self.said, "since": self.since}

    def _set(self, state: str, said: str = "") -> None:
        if state != self.state:
            was, was_since = self.state, self.since
            log.info("relay: %s%s", state, f" ({said})" if said else "")
            self.since = time.time()
            # What frpc itself said goes into Rouh's log too: "Waiting for the relay to answer"
            # alone left the night of 22 November 2026 without a cause (frpc's dials were timing
            # out the whole time, in a file nobody reads).
            if state == "reconnecting":
                said_by_frpc = relay.frpc_problems(self.since - 60)
                if said_by_frpc:
                    log.info("relay: frpc said in the last minute: %s", said_by_frpc)
            elif state == "connected" and was in ("reconnecting", "connecting") and was_since:
                said_by_frpc = relay.frpc_problems(was_since - 60)
                if said_by_frpc:
                    log.info("relay: back after %s; frpc said meanwhile: %s",
                             relay._span(self.since - was_since), said_by_frpc)
        self.state, self.said = state, said

    def move_soon(self, name: str) -> None:
        """Its owner wants ``name``, which another of their Rouhs has: look often for it to be moved here."""
        self._moving = (name, time.time() + relay.MOVING_FOR)

    def moving_name(self, now: float | None = None) -> str:
        """The name being waited for, or ""."""
        name, until = self._moving
        return name if (time.time() if now is None else now) < until else ""

    def _heal(self, why: str) -> None:
        """This Rouh's side of the line healed: frpc started again, and written down for the owner."""
        log.warning("relay: starting frpc again to heal the address: %s", why)
        relay._change(healed_at=time.time(), healed_why=why)
        self.restart_wanted = True

    # running

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self._run(), name="relay")

    async def stop(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await self._end()
        self._set("off")

    async def _end(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

    async def _spawn(self, held: dict) -> None:
        from .config import config

        binary = await asyncio.to_thread(relay.frpc_path)
        self.admin_port = relay._free_port()
        self.admin_password = secrets.token_urlsafe(18)
        local = f"127.0.0.1:{config.port}"
        cfg = os.path.join(relay.folder(), "frpc.toml")
        text = relay.frpc_config(held, self.admin_port, local)
        self.locked = [n for n in relay.hostnames(held) if n in relay._cert_names(held)]
        self.carried = relay.hostnames(held)
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(cfg, 0o600)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": relay.folder(),
               "ROUH_FRP_TOKEN": relay._open(held, "auth_token"), "ROUH_FRP_SECRET": relay._open(held, "secret"),
               "ROUH_FRP_ADMIN": self.admin_password}
        # frpc reaches the relay through the proxy this Rouh is behind, if it is behind one
        # (frp reads http_proxy for transport.proxyURL).
        proxy = os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY") or ""
        if proxy:
            env["http_proxy"] = proxy
        logfile = os.path.join(relay.folder(), "frpc.log")
        with contextlib.suppress(OSError):
            if os.path.getsize(logfile) > 2_000_000:
                os.replace(logfile, logfile + ".1")
        out = open(logfile, "ab")  # noqa: SIM115 - handed to the child, closed below
        try:
            # In a session of its own: a deploy stops Rouh by a signal to its whole process group
            # (guard/bin/rouh-guard-run), and with frpc in that group the line to every open page was cut
            # in the same instant as Rouh was asked to stop. No page then heard the close that says it is
            # starting again, and each said Reconnecting for what was an update (25 December 2026,
            # `rouh/restarts.py`). Rouh ends it itself, last (`runtime.shutdown`).
            self.proc = await asyncio.create_subprocess_exec(*relay._ends_with_rouh(), binary, "-c", cfg,
                                                             stdin=asyncio.subprocess.DEVNULL,
                                                             stdout=out, stderr=out, env=env,
                                                             start_new_session=True)
        finally:
            out.close()
        log.info("relay: frpc started (pid %s) for %s", self.proc.pid, held["hostname"])

    async def _proxies(self) -> dict:
        """frpc's own account of its proxies: {"http": "running", ...}; {} while it is not logged in."""
        import httpx

        auth = base64.b64encode(f"rouh:{self.admin_password}".encode()).decode()
        try:
            async with httpx.AsyncClient(timeout=3.0) as http:
                got = await http.get(f"http://127.0.0.1:{self.admin_port}/api/status",
                                     headers={"Authorization": f"Basic {auth}"})
            data = got.json() if got.status_code == 200 else {}
        except (httpx.HTTPError, ValueError):
            return {}
        out = {}
        for rows in (data or {}).values():
            for row in rows or []:
                out[str(row.get("name") or "").split(".")[-1]] = str(row.get("status") or "")
        return out

    async def _run(self) -> None:
        wait = 2.0
        checked = usage_at = renew_look = 0.0
        cert_wait_until = 0.0
        cert_backoff = 900.0
        name_tries = probe_misses = 0
        chosen_look = down_look = move_look = 0.0
        # rouh.land is asked which name it holds a minute after the start, then every `RESYNC_EVERY`.
        resync_look = time.time() - relay.RESYNC_EVERY + 60.0
        while True:
            try:
                held = relay.read()
                if not held.get("on"):
                    await self._end()
                    self._set("off")
                    return
                if not held.get("hostname"):
                    self._set("connecting", "Asking the relay for this Rouh's address.")
                    # The claim at birth may still be on its way: one claim at a time.
                    await asyncio.to_thread(relay.claim_waited, relay.TIMEOUT + 5)
                    held = relay.read()
                if not held.get("hostname"):
                    try:
                        await asyncio.to_thread(relay.claim)
                    except relay.Refused as exc:
                        self._set("reconnecting" if self.ever_connected else "connecting", str(exc))
                        await asyncio.sleep(min(wait, 300))
                        wait = min(wait * 2, 300)
                        continue
                    held = relay.read()
                    if not held.get("hostname"):
                        await asyncio.sleep(max(30, int((held.get("pending") or {}).get("retry_after") or 60)))
                        continue
                if relay.on_old_domain(held) and time.time() - move_look >= relay.MOVE_GAP:
                    # An address from before rouh.is (11 December 2026): moved by itself, then
                    # frpc starts again with the new names and their certificate is got.
                    move_look = time.time()
                    if await asyncio.to_thread(relay.move_over):
                        self.restart_wanted = True
                        cert_wait_until = 0.0
                        cert_backoff = 900.0
                        held = relay.read()
                failing = bool(held.get("chosen")) and relay.name_progress(held)["state"] == "failed"
                # Down, or removed on rouh.land and off at the relay: asked every few minutes, so the card
                # says so soon, and the address is back soon after the owner brings it back there.
                failing = failing or self.state != "connected"
                every = relay.RESYNC_MOVING if self.moving_name() else relay.RESYNC_FAILING if failing else relay.RESYNC_EVERY
                if time.time() - resync_look >= every:
                    resync_look = time.time()
                    if await asyncio.to_thread(relay.resync_name):
                        self.restart_wanted = self.cert_now = True
                        held = relay.read()
                if (self.proc is not None and self.proc.returncode is None and not self.restart_wanted
                        and any(n in relay._cert_names(held) and n not in self.locked for n in relay.hostnames(held))):
                    # The certificate covers a name frpc's https side does not carry: on 21 December 2026
                    # a Mac's chosen name got its certificate and then no restart, so it never answered
                    # from outside. Whatever the cause, frpc is started again with it.
                    log.warning("relay: the certificate covers %s, which frpc does not carry yet: starting it again",
                                ", ".join(n for n in relay.hostnames(held) if n in relay._cert_names(held) and n not in self.locked))
                    self.restart_wanted = True
                if (self.proc is not None and self.proc.returncode is None and not self.restart_wanted
                        and set(relay.hostnames(held)) - set(self.carried)):
                    log.warning("relay: frpc does not carry %s yet: starting it again",
                                ", ".join(n for n in relay.hostnames(held) if n not in self.carried))
                    self.restart_wanted = True
                if self.proc is None or self.proc.returncode is not None or self.restart_wanted:
                    if self.proc is not None and self.proc.returncode is not None:
                        log.warning("relay: frpc ended (%s); starting it again", self.proc.returncode)
                    self.restart_wanted = False
                    await self._end()
                    # Read after the wish is taken: a name chosen since the top of this look goes with it.
                    held = relay.read()
                    await self._spawn(held)
                    await asyncio.sleep(1.5)
                proxies = await self._proxies()
                self.carried_up = proxies.get("http") == "running"
                now = time.time()
                if self.cert_now:
                    self.cert_now = False
                    cert_wait_until = 0.0
                    name_tries = probe_misses = 0
                    chosen_look = 0.0
                if proxies.get("http") == "running":
                    wait = 2.0
                    if relay.needs_cert(held) and now >= cert_wait_until:
                        self._set("connected" if self.ever_connected and relay.has_cert(held) else "connecting",
                                  "Getting this address's certificate from Let's Encrypt.")
                        # A name not on the certificate yet is first asked for through the relay
                        # here: until the relay routes it, Let's Encrypt is not asked (step 176-29).
                        new = [n for n in relay.hostnames(held) if n not in relay._cert_names(held)]
                        unrouted = ""
                        for n in new:
                            unrouted = await asyncio.to_thread(relay.answers_on_port_80, n)
                            if unrouted:
                                break
                        if new and not unrouted:
                            # The relay routes the new name here: the card's second step (Change).
                            relay._change(name_routed_at=now)
                        if unrouted and probe_misses < relay.PROBE_MISSES:
                            # Asked again in 5 s; after a minute of that Let's Encrypt is asked
                            # anyway, in case only this computer cannot see its own address.
                            probe_misses += 1
                            relay._change(name_said=f"Waiting for the relay to route the new name: {unrouted}.")
                            cert_wait_until = now + 5.0
                        else:
                            probe_misses = 0
                            try:
                                await asyncio.to_thread(relay.get_cert, relay.hostnames(held))
                                cert_backoff = 900.0
                                name_tries = 0
                                self.restart_wanted = True
                                continue
                            except Exception as exc:  # noqa: BLE001 - said, and tried again later
                                said = str(exc) or type(exc).__name__
                                log.warning("relay: no certificate for %s: %s", held.get("hostname"), said)
                                relay._change(cert_error=said[:300], cert_tried_at=now)
                                if relay._fresh_choice(held, now):
                                    # A name chosen a moment ago: again in seconds, not in 15 minutes.
                                    cert_wait_until = now + relay.NAME_RETRY[min(name_tries, len(relay.NAME_RETRY) - 1)]
                                    name_tries += 1
                                else:
                                    cert_wait_until = now + cert_backoff
                                    cert_backoff = min(cert_backoff * 2, 6 * 3600)
                    if relay.has_cert(held) and proxies.get("https") == "running":
                        self.ever_connected = True
                        self._set("connected")
                        chosen = str(held.get("chosen") or "")
                        if (chosen in relay._cert_names(held) and float(held.get("chosen_ok_at") or 0) < float(held.get("chosen_at") or 0)
                                and now - chosen_look >= 5.0):
                            chosen_look = now
                            await asyncio.to_thread(relay.check_chosen_from_outside, held)
                        if now - checked > relay.CHECK_EVERY:
                            checked = now
                            born_ok = await asyncio.to_thread(relay.check_from_outside)
                            if await asyncio.to_thread(relay.watch_address, born_ok) == "heal":
                                self._heal("frpc says its line is up, but the address has not answered from outside")
                        if now - usage_at > relay.USAGE_EVERY:
                            usage_at = now
                            await asyncio.to_thread(relay.usage)
                        if now - renew_look > relay.RENEW_LOOK_EVERY:
                            renew_look = now
                    elif not relay.has_cert(held):
                        error = relay.read().get("cert_error") or ""
                        self._set("connecting", f"No certificate yet: {error}" if error
                                  else "Getting this address's certificate from Let's Encrypt.")
                else:
                    self._set("reconnecting" if self.ever_connected else "connecting",
                              "Waiting for the relay to answer.")
                    # A line that stays down counts as misses too, so its owner is told and it is
                    # started again, rather than "reconnecting" for ever (10 December 2026).
                    if self.ever_connected and now - down_look > relay.CHECK_EVERY:
                        down_look = now
                        if await asyncio.to_thread(relay.watch_address, False) == "heal":
                            self._heal("frpc has not got its line to the relay back")
                    checked = 0.0
                await asyncio.sleep(relay.LOOK_EVERY)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - never ends by itself while the address is on
                log.exception("relay: the supervisor tripped")
                self._set("reconnecting" if self.ever_connected else "connecting", str(exc)[:200])
                await asyncio.sleep(min(wait, 60))
                wait = min(wait * 2, 60)


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
