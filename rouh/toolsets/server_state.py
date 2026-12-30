"""How this server is: the readings `server_health` answers with, and the handlers of `server_health`, `read_rouh_log`
and `connection_status`.

`ServerStateTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. The registry declares the three
tools itself, in its own order (`ToolRegistry._build`), and `rouh.tools` keeps the name `server_health`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time

from .. import clock, machine_load, untrusted
from ..version import get_version

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")

# --- this machine's health --------------------------------------------------
#
# Read straight off the box rather than shelled out to, so this works with the
# shell tool switched off. Every section is gathered on its own and a failure is
# reported in place: a box whose /proc is unreadable still has a disk worth
# talking about, and one dead section must not take the rest with it.

GB = 1024 ** 3


def _gb(n: float) -> str:
    """Bytes as something sayable: one decimal place, always in GB."""
    return f"{n / GB:.1f} GB"


def _spoken_duration(seconds: float) -> str:
    """Seconds as days, hours and minutes, with the empty parts left out."""
    total = max(int(seconds), 0)
    days, rest = divmod(total, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = []
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    if hours:
        parts.append(f"{hours} hour" + ("s" if hours != 1 else ""))
    if minutes or not parts:
        parts.append(f"{minutes} minute" + ("s" if minutes != 1 else ""))
    return ", ".join(parts)


def _read_output(argv: list[str], timeout: int = 5) -> str:
    import subprocess

    out = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return out.stdout


def _disk_section(path: str = "/") -> dict:
    """The same reading the orb's outer ring is drawn from (machine_load.py), said in words too."""
    section = machine_load.disk_reading(path)
    return dict(
        section,
        total_human=_gb(section["total_bytes"]),
        used_human=_gb(section["used_bytes"]),
        free_human=_gb(section["free_bytes"]),
    )


def _memory_section() -> dict:
    """The same numbers the orb is drawn from, said in words as well.

    The reading itself lives in machine_load.py, which the page polls on a
    timer for the orb. There is one way of asking this machine how much memory
    is in use, and both callers use it.
    """
    section = machine_load.memory_section()
    return dict(
        section,
        total_human=_gb(section["total_bytes"]),
        used_human=_gb(section["used_bytes"]),
        free_human=_gb(section["free_bytes"]),
    )


def _load_section() -> dict:
    try:
        one, five, fifteen = os.getloadavg()
    except Exception:
        with open("/proc/loadavg") as fh:
            one, five, fifteen = (float(x) for x in fh.read().split()[:3])
    cpus = os.cpu_count() or 1
    return {
        "one_minute": round(one, 2),
        "five_minutes": round(five, 2),
        "fifteen_minutes": round(fifteen, 2),
        "cpu_count": cpus,
        "human": f"{one:.2f} over one minute, {five:.2f} over five, "
                 f"{fifteen:.2f} over fifteen, on {cpus} CPUs",
    }


def _uptime_section() -> dict:
    try:
        with open("/proc/uptime") as fh:
            seconds = float(fh.read().split()[0])
    except Exception:
        # `uptime -p` already says "up 3 days, 4 hours", so there is nothing
        # left to compute; the raw number is simply not available this way.
        text = _read_output(["uptime", "-p"]).strip()
        if not text:
            raise
        return {"seconds": None, "human": text[3:].strip() if text.startswith("up ") else text}
    return {
        "seconds": round(seconds, 1),
        "human": _spoken_duration(seconds),
        "booted_at": clock.stamp(time.time() - seconds),
    }


def _version_section() -> dict:
    """Which build of Rouh is answering: the release number it is on (task 98, gap G10), when it
    knows one, and the commit, read once at startup and cached."""
    got = get_version()
    try:
        from .. import code_update

        number = code_update.number_here()
    except Exception:  # noqa: BLE001 - only a label
        number = ""
    if number:
        got = {**got, "release": number, "human_readable": f"Rouh {number}, " + got.get("human_readable", "")}
    return got


def _sandbox_section() -> dict:
    """Whether commands are running inside the box, in words a person can act on.

    On server_health because it is the honest answer to "is this machine safe
    to run things on", and because a sandbox that quietly stopped working
    would otherwise be invisible until somebody went looking for it.
    """
    from .. import sandbox as sandboxing

    if os.environ.get("ROUH_SHELL") == "worker":
        return _worker_sandbox_section()
    return sandboxing.current.state()


def _worker_sandbox_section() -> dict:
    """In the containers commands run in the worker, so its box is the one that counts: the one
    program writes it beside its socket as it starts (`one/shell.py`)."""
    import json

    from ..one_client import SOCKET

    path = os.path.join(os.path.dirname(os.environ.get("ROUH_ONE_SOCKET", SOCKET)), "sandbox.json")
    try:
        with open(path) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {"on": False, "mode": "unknown", "kind": "", "where": "worker",
                "said": "commands run in the worker, which has not said yet what box they run in"}
    return {"on": bool(state.get("on")), "mode": str(state.get("mode") or ""),
            "kind": str(state.get("kind") or ""), "where": "worker",
            "said": "in the worker: " + str(state.get("said") or "")}


def _backups_section() -> dict:
    """The nightly copies of the database and the weekly one off the machine, in words: whether
    there are any, and when the newest was made (`rouh/offsite.py`)."""
    from .. import offsite

    nightly, away = offsite.nightly(), offsite.describe()
    return {"newest_copy_at": nightly.get("made_at"), "offsite_set_up": away["on"],
            "human": nightly["human"] + " " + away["human"]}


def _jobs_section() -> dict:
    """Whether each of Rouh's scheduled jobs really ran and worked last time, as the core's
    half-hourly check last found it (`rouh/job_watch.py`)."""
    from .. import job_watch

    return job_watch.describe()


def _repairs_section() -> dict:
    """What of Rouh's own is broken and which job repairs it by itself (`rouh/self_repair.py`)."""
    from .. import self_repair

    return self_repair.describe()


#: What each of the key proxy's grant kinds opens, in plain words (deploy/grants/host/rouh-grant).
_GRANT_WORDS = {"all": "the internet: any public server, any port (office network stays closed)",
                "ssh": "ssh to any public server", "servers": "the owner's own servers, any port",
                "lan": "the office network and the host itself, any port"}


def _access_section() -> dict:
    """What the owner opened for the runs from their own machine, and until when: GitHub as them,
    the key proxy's grants, and their own servers' logins (rouh-open, deploy/grants/README.md).
    Read from the keys volume the key proxy reads, so nobody has to tell Rouh; never the token."""
    keys = os.environ.get("ROUH_KEYS_DIR") or "/keys"

    def load(name: str):
        try:
            with open(os.path.join(keys, name), encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    if not os.path.isdir(keys):
        return {"open": [], "human": "This machine has no keys volume, so no grants from the owner's machine apply here."}
    now = time.time()
    found: list[dict] = []

    def add(what: str, until, **extra) -> None:
        try:
            end = int(float(until))
        except (TypeError, ValueError):
            return
        if end > now:
            found.append({"what": what, "until": clock.stamp(end), "until_clock": _until_words(end), **extra})

    gh = load("github_grant.json")
    if gh:
        add(f"GitHub as {gh.get('login') or 'the owner'}", gh.get("until"), kind="github")
    for g in (load("keyproxy_grants.json") or {}).get("grants") or []:
        if not isinstance(g, dict):
            continue
        kind = g.get("kind")
        what = _GRANT_WORDS.get(kind) or (f"{g.get('name')} and every name under it, any port" if kind == "name"
                                          else f"{g.get('host')} port {g.get('port')}")
        add(what, g.get("until"), kind=str(kind))
    for e in (load("server_logins.json") or {}).get("logins") or []:
        if isinstance(e, dict) and e.get("name"):
            add(f"the {e['name']} server's login for jobs (ssh {e['name']})", e.get("until"), kind="login")
    found.sort(key=lambda f: f["until"])
    if not found:
        human = ("Nothing is opened for the runs from the owner's machine: they reach web pages and https only. "
                 "The owner opens more with rouh-open on their Mac.")
    else:
        human = "Opened for the runs by the owner: " + "; ".join(f"{f['what']} until {f['until_clock']}" for f in found) + "."
    # The switch (task 191): the five rouh-open items for the owner's own runs while Unrestricted,
    # from standing access, per run (`rouh/run_access.py`). rouh-open's timed grants above reach
    # the owner's own runs only.
    switch: dict = {}
    try:
        from .. import run_access, unrestricted

        mode = unrestricted.owner_mode()
        # What this Rouh does not have at all (rouh.land, the relay, a graphics card) is not missing.
        items = [i for i in run_access.items(None) if i.get("applies", True)]
        ready = [i["name"] for i in items if i["ready"]]
        missing = [f"{i['name']} ({i['why']})" for i in items if not i["ready"]]
        switch = {"mode": mode.said(), "ready": ready, "not_ready": missing,
                  "last_write": run_access.last()}
        human += (f" The switch is {mode.said()}: while it is Unrestricted the owner's own live runs "
                  "get " + (", ".join(ready) if ready else "none of rouh-open's items yet")
                  + (" (not yet: " + "; ".join(missing) + ")" if missing else "")
                  + "; nobody else's run gets any of them.")
    except Exception:  # noqa: BLE001 - said without it
        log.exception("the switch's access could not be read")
    return {"open": found, "human": human, "switch": switch}


def _until_words(end: float) -> str:
    """'22:55 today', '09:00 tomorrow' or 'Thu 5 Nov 09:00', on the person's clock."""
    dt, today = clock.moment(end), clock.now().date()
    if dt is None:
        return ""
    days = (dt.date() - today).days
    if days == 0:
        return f"{dt:%H:%M} today"
    if days == 1:
        return f"{dt:%H:%M} tomorrow"
    return f"{dt:%a} {dt.day} {dt:%b %H:%M}"


def _keys_section() -> dict:
    """Which services' keys are set and where they are set: Settings, Keys. Never a value."""
    from .. import service_keys

    return {"human": service_keys.status_line()}


def server_health() -> dict:
    """Disk, memory, load, uptime, running version, the sandbox, the backups and what the owner
    opened for the runs, errors reported in place."""
    out = {}
    # The sandbox first: it is the answer to "is this machine safe to run things on", and a
    # reader that cuts a long answer short (the stand-in model's echo does) still reads it.
    for key, collect in (
        ("sandbox", _sandbox_section),
        # Then memory and the backups, the other two a cut-short reader must still get, ahead of
        # the long sections (access, scheduled jobs and keys grew past the stand-in's 1,200
        # characters and hid memory from 11 November 2026).
        ("memory", _memory_section),
        ("backups", _backups_section),
        ("disk", _disk_section),
        ("load", _load_section),
        ("uptime", _uptime_section),
        ("version", _version_section),
        ("access", _access_section),
        ("scheduled_jobs", _jobs_section),
        ("repairs", _repairs_section),
        ("keys", _keys_section),
    ):
        try:
            out[key] = collect()
        except Exception as exc:
            log.warning("server_health: could not read %s: %s", key, exc)
            out[key] = {"error": f"{type(exc).__name__}: {exc}"}
    return out


class ServerStateTools:
    """What runs the tools that say how the server, its log and its connections are."""

    def _server_health(self, args, emit):
        return json.dumps(server_health())

    async def _read_rouh_log(self, args, emit):
        """Rouh's own log, read here in the core (`rouh/rouh_log.py`), masked."""
        from .. import rouh_log

        args = dict(args or {})
        words = str(args.get("words") or "").split()
        try:
            got = await asyncio.to_thread(
                rouh_log.read, words, args.get("since"), args.get("until"),
                str(args.get("level") or ""), int(args.get("limit") or 40),
                str(args.get("logger") or ""))
        except (TypeError, ValueError) as exc:
            return untrusted.ours(str(exc))
        return rouh_log.said(got, words=" ".join(words))

    async def _connection_status(self, args, emit):
        """Each connection of the person whose turn it is (`rouh/connection_status.py`)."""
        from .. import connection_status

        args = dict(args or {})
        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose connections? Nobody is signed in.")
        action = str(args.get("action") or "list").strip().lower()
        if action == "test":
            reconnect = args.get("reconnect") is True or \
                str(args.get("reconnect") or "").strip().lower() == "true"
            got = await connection_status.test(who, str(args.get("connection") or ""),
                                               reconnect=reconnect, contacts=self.contacts)
            return json.dumps(got, ensure_ascii=False)
        if action != "list":
            return untrusted.ours("action is list or test.")
        try:
            many = int(args.get("incidents") or 0)
        except (TypeError, ValueError):
            many = 0
        found = await asyncio.to_thread(connection_status.connections, who,
                                        incidents_each=many, only=str(args.get("connection") or ""))
        return connection_status.said(found)
