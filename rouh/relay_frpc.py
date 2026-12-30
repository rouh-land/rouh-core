"""frpc, frp's client, which keeps the line to the relay: the program found or fetched and checked
(`frpc_path`), its settings file (`frpc_config`), what it is started under, and what its log says went
wrong (`frpc_problems`). `rouh/relay_supervisor.py` starts it and keeps it running.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import platform
import re
import shutil
import socket
import tarfile
import tempfile
import time

log = logging.getLogger("rouh.relay")


def _build() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(machine, machine)
    return f"{system}_{arch}"


def frpc_path() -> str:
    """frpc: the setting, the one on the PATH (the base image has it), or the pinned release
    fetched once into the data folder and checked against its sha256."""
    named = os.environ.get("ROUH_FRPC", "").strip()
    if named:
        return named
    found = shutil.which("frpc")
    if found:
        return found
    build = relay._build()
    want = relay.FRP_SHA256.get(build)
    if not want:
        raise relay.Refused(f"There is no frp client for this machine ({build}).")
    target = os.path.join(relay.folder(), "bin", f"frpc-{relay.FRP_VERSION}")
    if os.path.exists(target):
        return target
    import httpx

    url = relay.FRP_DOWNLOAD.format(v=relay.FRP_VERSION, build=build)
    try:
        got = httpx.get(url, follow_redirects=True, timeout=120.0)
        got.raise_for_status()
    except httpx.HTTPError as exc:
        raise relay.Refused(f"The frp client could not be fetched ({type(exc).__name__}).") from None
    if hashlib.sha256(got.content).hexdigest() != want:
        raise relay.Refused("The frp client that came was not the one this Rouh pins, so it was not used.")
    with tarfile.open(fileobj=io.BytesIO(got.content), mode="r:gz") as tar:
        member = next((m for m in tar.getmembers() if m.isfile() and m.name.endswith("/frpc")), None)
        if member is None:
            raise relay.Refused("The frp release had no client in it.")
        data = tar.extractfile(member).read()
    os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target))
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, 0o700)
    os.replace(tmp, target)
    log.info("relay: frpc %s fetched for %s", relay.FRP_VERSION, build)
    return target


def _toml(value: str) -> str:
    return json.dumps(str(value))


def frpc_config(held: dict, admin_port: int, local: str) -> str:
    """frpc's settings for this Rouh. The token, the secret and the admin password are read from
    frpc's own environment, so none of them is ever written to a file."""
    names = relay.hostnames(held)
    mark = held["mark"]
    # The https side only for names the certificate covers; port 80 for all, for the HTTP-01 check.
    locked = [n for n in names if n in relay._cert_names(held)]
    lines = [
        f"serverAddr = {relay._toml(held['server_addr'])}",
        f"serverPort = {int(held['server_port'])}",
        f"user = {relay._toml(held['user'])}",
        "loginFailExit = false",
        'auth.method = "token"',
        'auth.token = "{{ .Envs.ROUH_FRP_TOKEN }}"',
        'metadatas.token = "{{ .Envs.ROUH_FRP_SECRET }}"',
        "transport.tls.enable = true",
        "transport.heartbeatInterval = 30",
        "transport.heartbeatTimeout = 90",
        'webServer.addr = "127.0.0.1"',
        f"webServer.port = {admin_port}",
        'webServer.user = "rouh"',
        'webServer.password = "{{ .Envs.ROUH_FRP_ADMIN }}"',
        'log.to = "console"',
        # Warnings only: Rouh asks frpc's own status page every few seconds, and at info every
        # one of those asks would be a line.
        'log.level = "warn"',
        "",
        "[[proxies]]",
        'name = "http"',
        'type = "http"',
        f"customDomains = [{', '.join(relay._toml(n) for n in names)}]",
        f"localIP = {relay._toml(local.split(':')[0])}",
        f"localPort = {int(local.split(':')[1])}",
        f"requestHeaders.set.{relay.MARK_HEADER} = {relay._toml(mark)}",
        'requestHeaders.set.x-forwarded-proto = "http"',
    ]
    if held.get("ca"):
        # The relay's own certificate authority, from the claim: frpc trusts only it, so nobody in
        # between can pose as the relay and take this Rouh's pass.
        ca = os.path.join(relay._tls_dir(), "relay-ca.pem")
        with open(ca, "w", encoding="utf-8") as fh:
            fh.write(held["ca"])
        at = lines.index("transport.tls.enable = true") + 1
        lines[at:at] = [f"transport.tls.trustedCaFile = {relay._toml(ca)}",
                        f"transport.tls.serverName = {relay._toml(held.get('server_name') or held['server_addr'])}"]
    if relay.has_cert(held):
        cert, key = relay.cert_paths()
        lines += [
            "",
            "[[proxies]]",
            'name = "https"',
            'type = "https"',
            f"customDomains = [{', '.join(relay._toml(n) for n in locked)}]",
            "[proxies.plugin]",
            'type = "https2http"',
            f"localAddr = {relay._toml(local)}",
            f"crtPath = {relay._toml(cert)}",
            f"keyPath = {relay._toml(key)}",
            f"requestHeaders.set.{relay.MARK_HEADER} = {relay._toml(mark)}",
            'requestHeaders.set.x-forwarded-proto = "https"',
        ]
    return "\n".join(lines) + "\n"


def _ends_with_rouh() -> list[str]:
    """What frpc is started under so that it never outlives Rouh, now that it is not in Rouh's process
    group: Linux ends it when Rouh is gone, however Rouh went. Nothing where there is no such tool (a
    Mac's own shell), where the machine's own service manager ends it."""
    tool = shutil.which("setpriv")
    return [tool, "--pdeathsig", "TERM", "--"] if tool and platform.system() == "Linux" else []


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_ANSI = re.compile(r"\x1b\[[0-9;]*m")
# frpc's own lines: "2026-11-22 20:24:07.336 [W] [client/service.go:346] [1180aae5e3cea775] connect to
# server error: dial tcp 169.58.54.187:7000: i/o timeout". The source file and the run id are dropped.
_FRPC_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)? \[([WE])\] (?:\[[^\]]*\.go:\d+\] )?(?:\[[0-9a-f]{8,}\] )?(.*)$")


def _span(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds} s" if seconds < 120 else f"{seconds // 60} min"


def frpc_problems(since: float, path: str | None = None, most: int = 4) -> str:
    """frpc's warnings and errors from `since` on, each kind once with how often, newest kinds
    last: "dial tcp 169.58.54.187:7000: i/o timeout (x12); connection write timeout (x9)".
    Only the end of the file is read. Empty when it said nothing, or there is no log."""
    path = path or os.path.join(relay.folder(), "frpc.log")
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 256_000))
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return ""
    counts: dict[str, int] = {}
    for raw in text.splitlines():
        m = relay._FRPC_LINE.match(relay._ANSI.sub("", raw).strip())
        if not m:
            continue
        try:
            # frpc writes its own clock's local time, which is this process's too.
            at = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            continue
        if at < since:
            continue
        what = m.group(3).strip()[:160]
        # Answers to a request that this Rouh broke off itself are not the relay's doing.
        if not what or "context canceled" in what:
            continue
        counts[what] = counts.pop(what, 0) + 1
    if not counts:
        return ""
    kinds = list(counts.items())[-most:]
    return "; ".join(f"{what} (x{n})" if n > 1 else what for what, n in kinds)


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
