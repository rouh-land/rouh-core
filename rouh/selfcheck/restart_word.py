"""A planned restart says Evolving on the page, never Reconnecting.

Petar, 25 December 2026: "Whenever Rouh restarts because of a new feature, it shouldn't be reconnecting. It
should say 'evolving.' We had that right before, but it somehow reverted now." It had been right while the
way in was a proxy of its own, and went wrong the day his address moved to the relay, whose client here
died of the same signal as Rouh (`rouh/restarts.py`). Nothing failed that day, so these two do, in the
**own** group, which every change passes before it goes live:

- a real Rouh, reached through a stand-in for the relay's client started exactly as the real one is, is
  stopped as a deploy stops it, by a signal to its whole process group: the open page must hear that Rouh is
  about to start again, then the 1012 close, and the way in must still answer that Rouh is down;
- the page's own two decisions (`wentOnPurpose` and `probeOnPurpose` in `rouh/static/app/helpers.js`) are
  run in Node over a planned restart seen every way it can be, and over real losses, which stay Reconnecting.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import check, expect

CODE = Path(__file__).resolve().parents[2]
MODULE = CODE / "rouh" / "static" / "app" / "helpers.js"

#: The relay's client, stood in for: carries every connection to Rouh, answers 502 when Rouh takes none (as
#: frpc does), and ends at a plain SIGTERM. It says which port it took in a file beside its settings.
CLIENT = """#!{python}
import asyncio, os, re, sys
cfg = sys.argv[sys.argv.index("-c") + 1]
port = int(re.search(r"localPort = (\\d+)", open(cfg).read()).group(1))

async def carry(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except OSError:
        pass
    finally:
        w.close()

async def one(r, w):
    try:
        r2, w2 = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        await r.readuntil(b"\\r\\n\\r\\n")
        w.write(b"HTTP/1.1 502 Bad Gateway\\r\\nContent-Length: 0\\r\\nConnection: close\\r\\n\\r\\n")
        await w.drain()
        w.close()
        return
    await asyncio.gather(carry(r, w2), carry(r2, w))

async def main():
    server = await asyncio.start_server(one, "127.0.0.1", 0)
    said = os.path.join(os.path.dirname(cfg), "port")
    with open(said + ".tmp", "w") as f:
        f.write(str(server.sockets[0].getsockname()[1]))
    os.replace(said + ".tmp", said)
    await server.serve_forever()

asyncio.run(main())
"""


def _until(what, most: float, why):
    """What `what` answers once it answers something, looked at for `most` seconds; else `why`, asked only then."""
    end = time.monotonic() + most
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.2)
    expect(False, why() if callable(why) else why)


def _status(url: str) -> int:
    """The status an address answers with, 0 for no answer at all."""
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


async def _page(port: int, cookie: str, stop) -> tuple[list[str], int, int]:
    """An open page of a signed-in person, through the client: the kinds of message it heard from when
    `stop` was called, the code its socket closed with, and what `/healthz` then answered."""
    import websockets

    heard: list[str] = []
    ws = await websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=None, additional_headers={
        "Cookie": cookie, "Origin": f"http://127.0.0.1:{port}"})
    await ws.send(json.dumps({"type": "hello", "client": "selfcheck"}))
    while json.loads(await asyncio.wait_for(ws.recv(), 60)).get("type") != "ready":
        pass
    stopping = asyncio.create_task(asyncio.to_thread(stop))
    with contextlib.suppress(websockets.ConnectionClosed):
        while True:
            said = await asyncio.wait_for(ws.recv(), 90)
            if isinstance(said, str):
                heard.append(str(json.loads(said).get("type")))
    after = await asyncio.to_thread(_status, f"http://127.0.0.1:{port}/healthz")
    await stopping
    code = ws.close_code
    return heard, int(code or 1006), after


@check("own", "a planned restart is told to every open page, through the relay too",
       "Rouh stopped as a deploy stops it tells an open page that it is about to start again, closes it with "
       "the code that says so, and its way in still answers that Rouh is down, so the page says Evolving and "
       "never Reconnecting (rouh/restarts.py)", needs_db=True)
def planned_restart_is_told() -> None:
    from django.conf import settings
    from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
    from django.contrib.sessions.backends.db import SessionStore

    from rouh.models import User

    from .own import _free_port

    name = f"check-{uuid.uuid4().hex[:8]}"
    port = _free_port()
    proc = user = session = None
    with tempfile.TemporaryDirectory(prefix="rouh-restart-") as d:
        data = Path(d) / "data"
        (data / "relay").mkdir(parents=True)
        client = Path(d) / "client"
        client.write_text(CLIENT.replace("{python}", sys.executable))
        client.chmod(0o755)
        (data / "relay" / "state.json").write_text(json.dumps({
            "on": True, "hostname": "still-heron.localhost", "aliases": [], "server_addr": "127.0.0.1",
            "server_port": 1, "user": "still-heron", "mark": "check"}))
        env = dict(os.environ, ROUH_DATA_DIR=str(data), ROUH_HOST="127.0.0.1", ROUH_PORT=str(port),
                   # The key the session below is signed with. Nothing else gives it one where a database change
                   # is rehearsed (guard/rouh_guard/updatecheck.py, env): with a data folder of its own the Rouh
                   # started here made another, and answered the page 4401, not signed in.
                   ROUH_SECRET_KEY=str(settings.SECRET_KEY),
                   ROUH_APP_DIR=str(CODE), ROUH_VENV=sys.prefix, PYTHONDONTWRITEBYTECODE="1", PYTHONFAULTHANDLER="1", ROUH_FRPC=str(client), ROUH_RELAY="1", ROUH_RELAY_DOMAIN="localhost",
                   ROUH_RELAY_URL="http://127.0.0.1:1/relay/", ROUH_ACME_DIRECTORY="http://127.0.0.1:1/")
        log = Path(d) / "server.log"
        try:
            user = User.objects.create_user(username=name, password=uuid.uuid4().hex)
            session = SessionStore()
            session[SESSION_KEY] = str(user.pk)
            session[BACKEND_SESSION_KEY] = "rouh.accounts.CaseInsensitiveBackend"
            session[HASH_SESSION_KEY] = user.get_session_auth_hash()
            session.save()
            with open(log, "wb") as out:
                # A process group of its own, as rouh-guard-run gives it.
                # No core file: `not_up` ends it by SIGABRT, and one would be written into the code.
                proc = subprocess.Popen(["sh", "-c", 'ulimit -c 0; exec sh "$0"', str(CODE / "deploy" / "run-server.sh")], cwd=str(CODE), env=env,
                                        stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            said = data / "relay" / "port"

            def not_up() -> str:
                """What was missing, and the log as it is when the wait is over."""
                gone, at = proc.poll(), _status(f"http://127.0.0.1:{port}/healthz")
                text, stood = log.read_text(errors="replace")[-600:], ""
                if gone is None:
                    # Where it stands: PYTHONFAULTHANDLER writes every thread's stack at this signal, the main one last.
                    os.kill(proc.pid, signal.SIGABRT)
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        proc.wait(timeout=10)
                    main = re.split(r"(?m)^(?:Current thread|Thread) 0x", log.read_text(errors="replace"))[-1]
                    stood = ", standing at " + " < ".join(
                        f"{Path(f).name}:{n} {w}" for f, n, w in re.findall(r'File "(.+?)", line (\d+) in (\S+)', main)[:4])
                # The first 300 characters are what an update that was refused says (guard/rouh_guard/changes.py).
                return ("Rouh did not come up with its relay client: "
                        + (f"it ended with {gone}, " if gone is not None else "it runs, ")
                        + f"/healthz answers {at}, the client " + ("is up" if said.exists() else "never said its port")
                        + f"{stood}; its log: {text}")

            _until(lambda: said.exists() and _status(f"http://127.0.0.1:{port}/healthz") == 200, 180, not_up)
            way_in = int(said.read_text())
            wait = data / "deploy-wait"

            def stop() -> None:
                """As a deploy does it: ask, wait until Rouh says it is ready, and signal the whole group."""
                (wait / "ask.json").write_text(json.dumps({"id": "check", "at": time.time(), "who": "core", "why": "check"}))

                def ready() -> bool:
                    with contextlib.suppress(OSError, ValueError):
                        return json.loads((wait / "state.json").read_text()).get("ready_for") == "check"
                    return False

                _until(ready, 60, "Rouh never said it was ready to be restarted")
                time.sleep(1)
                os.killpg(proc.pid, signal.SIGTERM)

            heard, code, after = asyncio.run(_page(way_in, f"rouh_session={session.session_key}", stop))
            wrong = []
            if "evolving" not in heard:
                wrong.append("the open page was not told that Rouh is about to start again")
            if code != 1012:
                wrong.append(f"the open page's connection closed with {code}, not 1012, so it cannot tell a restart "
                             "from a lost connection")
            if after < 500:
                wrong.append("the way in stopped answering before Rouh had gone, so a page that asks why hears nothing"
                             if not after else f"/healthz answered {after} while Rouh was going")
            expect(not wrong, "; ".join(wrong))
        finally:
            if proc is not None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=40)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
            if session is not None and session.session_key:
                session.delete()
            if user is not None:
                User.objects.filter(pk=user.pk).delete()


@check("own", "what Rouh is changing names a chat only to somebody who may open it",
       "the lines under Evolving give the chat's name, its address and the sentence written from what was asked in it "
       "to a person of this Rouh's own, and none of the three to anybody else (rouh/evolving.py)")
def evolving_keeps_chats_private() -> None:
    from rouh import evolving
    from rouh.tenancy import DEFAULT_ORG_ID, Identity

    changes = [evolving._entry("Asked in private words", "Private chat name", chat="chat-private", plain="A plain change",
                               icon="\N{BUG}", task="7 Private task"),
               *(evolving._entry(f"Change {n}", "A Rouh update") for n in range(evolving.MOST))]
    own = evolving.for_person(changes, Identity(user_id="1", org_id=DEFAULT_ORG_ID))
    expect(own["changes"][0] == {"what": "Asked in private words", "from": "Private chat name", "chat": "chat-private",
                                  "icon": "\N{BUG}", "task": "7 Private task"},
           "a person of this Rouh's own is not told which chat a change came from")
    expect(len(own["changes"]) == evolving.MOST and own["more"] == 1, "the changes not named are not counted")
    for who in (Identity(user_id="2", org_id="another"), None):
        said = json.dumps(evolving.for_person(changes, who))
        expect("rivate" not in said and "u1f41b" not in said.lower() and "A plain change" in said,
               "somebody who may not open the chat is told of it")


NOW = 1_800_000_000_000
BOOT = {"started": NOW - 3_600_000, "assets": "aaaa"}
#: An open page whose connection just went with no word why, on a Rouh that said nothing.
DROP = {"known": False, "code": 1006, "told": 0, "kept": 0, "opened": True, "now": NOW}

#: What happened, what the page knows of it, what `/healthz` then answered, and whether it is a planned restart.
CASES = (
    ("Rouh closed the page's connection as it stopped", {"code": 1012}, None, True),
    ("Rouh had said it was about to start again and the close was lost on the way", {"told": NOW - 4_000}, None, True),
    ("a try that fails while Rouh is still down", {"known": True}, None, True),
    ("a page reloaded while Rouh is down, in a browser that was told", {"opened": False, "kept": NOW - 30_000}, None, True),
    ("a page reloaded four minutes into a long update", {"opened": False, "kept": NOW - 240_000}, None, True),
    ("a drop, and what stands in front of Rouh says Rouh is down", {}, {"status": 502, "said": None}, True),
    ("a drop, and the recovery page's service says Rouh is evolving", {},
     {"status": 503, "said": {"ok": False, "starting": True, "evolving": True}}, True),
    ("a drop, and the recovery page's service says Rouh stopped", {},
     {"status": 503, "said": {"ok": False, "starting": False, "evolving": False}}, False),
    ("a drop, and the recovery page's service says Rouh is starting after a crash", {},
     {"status": 503, "said": {"ok": False, "starting": True, "evolving": False}}, False),
    ("a drop, and the Rouh that answers started since, after stopping on purpose", {},
     {"status": 200, "said": {"started": NOW - 5_000, "planned": True, "assets": "aaaa"}}, True),
    ("a drop, and the Rouh that answers serves a new version", {},
     {"status": 200, "said": {"started": NOW - 5_000, "planned": False, "assets": "bbbb"}}, True),
    ("the network went, and nothing answers", {}, {"status": 0, "said": None}, False),
    ("the network went, and the same Rouh answers", {}, {"status": 200, "said": {**BOOT, "planned": True}}, False),
    ("Rouh crashed and came back on the same version", {},
     {"status": 200, "said": {"started": NOW - 5_000, "planned": False, "assets": "aaaa"}}, False),
    ("the network went ten minutes after a restart that never came", {"told": NOW - 600_000},
     {"status": 0, "said": None}, False),
    ("an open page's network went, in a browser told of another page's restart", {"kept": NOW - 30_000},
     {"status": 0, "said": None}, False),
)

RUN = """
let given = '';
for await (const part of process.stdin) given += part;
const { source, cases } = JSON.parse(given);
const { wentOnPurpose, probeOnPurpose } = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
console.log(JSON.stringify(cases.map((c) => wentOnPurpose(c.drop) || (!!c.probe && probeOnPurpose(c.probe)))));
"""


@check("own", "the page says Evolving for a planned restart and Reconnecting for a lost connection",
       "the page's own decision, over a planned restart seen every way it can be, and over a dead network, a "
       "crash and a restart that never came")
def page_picks_the_word() -> None:
    whole = MODULE.read_text(encoding="utf-8")
    source = ""
    for name in ("wentOnPurpose", "probeOnPurpose"):
        at = whole.find(f"export function {name}(")
        expect(at >= 0, f"helpers.js has no {name} to decide what a dropped connection is called")
        source += whole[at:whole.index("\n}\n", at) + 3]
    given = {"source": source, "cases": [{"drop": {**DROP, **d}, "probe": p and {**p, "was": BOOT}}
                                         for _, d, p, _ in CASES]}
    r = subprocess.run(["node", "--input-type=module", "-e", RUN], input=json.dumps(given), text=True,
                       capture_output=True, timeout=60)
    expect(r.returncode == 0, "the page's decision could not be run: " + r.stderr.strip()[-300:])
    words = {True: "Evolving", False: "Reconnecting"}
    wrong = [f"{what}: the page would say {words[got]} and should say {words[should]}"
             for (what, _, _, should), got in zip(CASES, json.loads(r.stdout), strict=True) if got != should]
    expect(not wrong, "; ".join(wrong))
    # And the socket asks these two, rather than a judgement of its own.
    socket = (MODULE.parent / "socket.js").read_text(encoding="utf-8")
    expect("S.renewing = wentOnPurpose(" in socket and "if (probeOnPurpose(" in socket and "case 'evolving':" in socket,
           "app/socket.js no longer asks wentOnPurpose and probeOnPurpose what a drop is, or no longer hears `evolving`")
