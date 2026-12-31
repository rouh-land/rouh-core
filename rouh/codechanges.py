"""Changes: what this Rouh's own code is, how a change of it goes live, and how it is put back.

Task 98, step 98-23 (24 October 2026). In a container a Rouh has a protected core beside it
(``guard/README.md``): a change of its code goes live only through the core's change step, which
checks it, keeps an undo point the Rouh cannot delete, and starts Rouh again on it, and a doctor
that puts the code back when Rouh stops answering right after a change. This module is the
Rouh's side of that, through ``rouh/guardface.py``:

* ``public(who)`` is what Meta, Changes shows (``/anatomy/meta/changes``, ``changespage.js``):
  the protected core and its contracts, the undo point that runs, every undo point, changes
  waiting for a newer core, and what the doctor last did.
* ``undo(who, n)`` puts the code back to undo point ``n``: an administrator's press only.
* ``Watch`` picks up a change a run proposes. A run in the worker cannot reach the core's socket,
  and only reads /code, so it works in a clone and leaves its commits as a git bundle in the shared
  folder ``/run/one/proposals`` (``guard/bin/rouh-propose``); this fetches them into /code and
  proposes them, and writes the core's answer back beside the bundle for the run to read. It tells
  the person only when a change did not go live, or waits for a Rouh update, and once when the
  doctor put the code back; a change that passed and is live is an undo point on Changes, unsaid.

A Rouh with no protected core beside it (the server it runs on, a test world) says so, and
changes reach it through land.sh as before.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

from . import guardface

log = logging.getLogger("rouh.codechanges")

ROUTE = "/anatomy/meta/changes"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


class Refused(ValueError):
    """A press that is not done, with the reason as a sentence."""


def proposals_dir() -> Path:
    return Path(os.environ.get("ROUH_PROPOSALS_DIR", "/run/one/proposals"))


def code_dir() -> Path:
    return Path(os.environ.get("ROUH_APP_DIR") or Path(__file__).resolve().parents[1])


def _admin(who) -> None:
    if who is None:
        raise Refused("Sign in first.")
    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh puts its code back.")


def public(who) -> dict:
    """Meta, Changes: everything about this Rouh's code and its protected core."""
    if who is None:
        raise Refused("Sign in first.")
    if not guardface.here():
        return {"guard": False, "said": "This Rouh has no protected core beside it: it runs on a server, "
                                        "where changes of its code land through land.sh."}
    try:
        status = guardface.ask("status")
        points = guardface.ask("points").get("points") or []
    except guardface.Unavailable as exc:
        return {"guard": True, "answering": False, "said": f"The protected core did not answer: {exc}"}
    return {"guard": True, "answering": True, "version": status.get("version"),
            "contracts": status.get("contracts") or {}, "code": status.get("code") or {},
            "busy": status.get("busy") or "", "pending": status.get("pending") or [],
            "events": status.get("events") or [], "doctor": status.get("doctor") or {},
            "notice": status.get("notice"), "points": points,
            "admin": bool(getattr(who, "is_admin", False))}


def undo(who, n: int) -> dict:
    _admin(who)
    try:
        got = guardface.ask("undo", point=int(n), by=f"{getattr(who, 'name', '') or 'a person'}, on Changes",
                            timeout=120.0)
    except guardface.Refused as exc:
        raise Refused(str(exc)) from None
    except guardface.Unavailable as exc:
        raise Refused(f"The protected core did not answer: {exc}") from None
    return {"said": got.get("said") or f"Put back to undo point {n}. Rouh starts again on it in a moment."}


# --- a run's proposals -----------------------------------------------------------------------


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(code_dir()),
                          capture_output=True, text=True)


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    tmp.replace(path)


def take(bundle: Path) -> dict:
    """One proposal: its commits into /code, then the protected core's answer."""
    name = bundle.stem
    meta_file = bundle.with_suffix(".json")
    try:
        meta = json.loads(meta_file.read_text()) if meta_file.is_file() else {}
    except ValueError:
        meta = {}
    why = str(meta.get("why") or "")[:500]
    ref = f"refs/proposals/{name}"
    if not NAME.match(name):
        return {"ok": False, "refused": "a proposal's name is letters, digits, dots and dashes"}
    got = _git("fetch", "-q", str(bundle), f"+HEAD:{ref}")
    if got.returncode:
        return {"ok": False, "refused": "its commits could not be read into this Rouh's code: "
                                        + (got.stderr or got.stdout).strip()[-300:]}
    commit = _git("rev-parse", ref).stdout.strip()
    base = _git("rev-parse", "HEAD").stdout.strip()
    if base and commit and _git("merge-base", "--is-ancestor", commit, base).returncode == 0:
        # Already in the code that runs (asked again after a restart, say): proposing it again
        # could only move the code back.
        try:
            point = (guardface.ask("status").get("code") or {}).get("point")
        except (guardface.Refused, guardface.Unavailable):
            point = None
        return {"ok": True, "commit": commit, "point": point, "said": "It is already in the code that runs."}
    if base and commit and _git("merge-base", "--is-ancestor", base, commit).returncode != 0:
        # Made on top of older code: another change went live while this one waited its turn.
        # Running it would take that change out again (11 November 2026: undo point 174 was made on
        # 172 while 173 was being checked, and put 173's change out of the code that ran). The run's
        # landing fits it on top of the code that runs and hands it over again (bin/rouh-land).
        return {"ok": False, "commit": commit, "moved_on": base,
                "refused": f"it is not on top of the code that runs ({base[:12]}): another change went live "
                           "while it waited, so it has to be fitted on top of that one first"}
    refused = checks_refuse(base, commit, meta.get("design_record"))
    if refused:
        return {"ok": False, "commit": commit, "refused": refused, "checks": False}
    from . import evolving

    commits = (_git("rev-list", "--reverse", f"{base}..{commit}").stdout.split() if base else []) or [commit]
    by = str(meta.get("by") or "")
    evolving.handed(by[4:].strip() if by.startswith("run ") else "", commits)
    try:
        answer = guardface.ask("propose", commit=commit, why=why, by=(by or "a run")[:80],
                               timeout=3600.0)
    except guardface.Refused as exc:
        return {"ok": False, "commit": commit, "refused": str(exc), "why": why}
    except guardface.Unavailable as exc:
        return {"ok": False, "commit": commit, "error": str(exc)}
    _keep_landing(by, commits)
    return {"ok": True, "commit": commit, "commits": commits, "point": answer.get("point"),
            "said": answer.get("said", "")}


#: The checks of rouh/buildchecks.py run here, in the core: every "diff" check, and the page's types.
CORE_CHECKS = frozenset({"secrets", "numbers", "urgent", "types", "owners", "design"})


def checks_refuse(base: str, commit: str, design_record=None, skip: tuple = (), why_skipped: str = "") -> str:
    """The checks of `rouh/buildchecks.py` that read only git, on base..commit, with the code that
    runs (never the proposed code: nothing of it is executed in the core). The sentence that refuses
    the change, or "" when they pass.

    Every proposal comes through here, whoever handed it - a run through bin/rouh-land, a bundle
    from guard/bin/rouh-propose, anything else put in the folder - so this is where the containers'
    route holds the same checks as land.sh (Petar, 28 November 2026: "everything needs to be
    streamlined through one build process"). The checks that run code are the protected core's,
    on its sandboxed copy (rouh/selfcheck/own.py)."""
    from . import buildchecks

    if not base or not commit:
        return ""
    ctx = buildchecks.Ctx(repo=str(code_dir()), before=base, after=commit,
                          record_json=json.dumps(design_record) if isinstance(design_record, dict) else "",
                          home=buildchecks.HOME)
    # The diff checks, and the page's types: tsc only reads the change's files, with the checker of
    # the code that runs, so it executes nothing of the change either.
    got = buildchecks.run(ctx, kinds=("diff", "code"), only=CORE_CHECKS, skip=set(skip))
    if why_skipped and skip:
        log.info("codechanges: %s skipped for %s: %s", ", ".join(skip), commit[:12], why_skipped)
    if got.get("ok"):
        return ""
    why = (got.get("failed") or {}).get("why") or "a check before a change goes live did not pass"
    return why.replace("Nothing was pushed", "It was not checked further", 1)


def _keep_landing(by: str, commits: list[str]) -> None:
    """Which run a change came from, for the gene log (`rouh/genelog.py`, `landings`), the same line
    land.sh writes as it pushes on the server (`keep_landing`): the time, the run, its commits."""
    import time

    from .config import config

    run = by[4:].strip() if by.startswith("run ") else ""
    if not run or not commits:
        return
    try:
        folder = Path(config.land_dir)
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "landed.tsv", "a", encoding="utf-8") as fh:
            fh.write(f"{int(time.time())}\t{run}\t{' '.join(commits)}\n")
    except OSError:
        log.warning("which run a change came from could not be written down", exc_info=True)
    # A run that changed Rouh's own code is a mutation, whatever it was started as.
    try:
        from . import runs

        runs.changed_rouh(run)
    except Exception:
        log.warning("run %s could not be moved to Mutations", run, exc_info=True)


#: This start of Rouh, written beside every proposal it is checking.
THIS_START = uuid.uuid4().hex


def _left_by_an_earlier_start(result: Path) -> bool:
    """A proposal still "checking" whose Rouh was started again meanwhile - by the change before it
    going live, which restarts the core - never gets its answer written by that Rouh: this one asks
    the protected core again. The core answers at once if the change is already the code that runs."""
    try:
        got = json.loads(result.read_text())
    except (OSError, ValueError):
        return False
    return got.get("state") == "checking" and got.get("by") != THIS_START


def quiet(got: dict) -> tuple[str, str] | None:
    """What the person is told about one proposal's answer, as (title, body), or None for a
    change that passed its checks and is live: that one is only an undo point on Changes."""
    said = told(got)
    return None if said is None else (said[0], said[1])


#: What every change that did not go live says first: the protected core never moves the code that runs
#: to a change it refused (`guard/rouh_guard/changes.py`, `propose`), so nothing of it is in use.
NOT_PUT_IN = "It was not put in, so nothing changed: Rouh runs as it did before. The work is kept."


def told(got: dict) -> tuple[str, str, str] | None:
    """What the person is told about one proposal's answer, in the two layers of `rouh/error_details.py`
    (item 15 of task 197-09): (title, plain words, details for whoever helps), or None for a change that
    passed its checks and is live. The plain words always say that the change was not put in and that
    Rouh runs as before; the protected core's own words, which are a commit and git's, are the details."""
    if got.get("ok") or got.get("moved_on"):
        # A change made on older code is fitted again and handed over by its own landing.
        return None
    refused = str(got.get("refused") or "")
    error = str(got.get("error") or "")
    commit = str(got.get("commit") or "")[:12]
    raw = "\n".join(x for x in (f"Commit: {commit}" if commit else "", f"What the protected core said: {refused}"
                                if refused else "", f"Error: {error}" if error else "") if x)
    if refused.startswith("Waiting for a Rouh update"):
        return ("A change of Rouh's code waits for a Rouh update",
                "It needs a newer protected core, the part of Rouh that checks every change, than this Rouh has. "
                "It is kept, and goes in by itself after the next Rouh update. Nothing changed meanwhile.", raw[:900])
    failed = _failed_checks(refused, str(got.get("why") or ""))
    if failed:
        # Which checks failed are the details' (the core's own words are there whole).
        return ("A change Rouh made to itself did not pass its tests",
                failed.split(" What failed: ", 1)[0] + " Open this notice to see which tests failed.", raw[:900])
    if error and not refused:
        return ("A change of Rouh's code did not go live",
                "The protected core, the part of Rouh that checks every change, did not answer. " + NOT_PUT_IN
                + " Rouh tries it again later.", raw[:900])
    return ("A change of Rouh's code did not go live",
            "The protected core, the part of Rouh that checks every change, refused it. " + NOT_PUT_IN
            + " Open Changes to see it.", raw[:900])


#: The protected core's own words for a change whose checks failed (`guard/rouh_guard/changes.py`):
#: "<commit> did not pass its checks, so it does not run. What failed: ... It is kept on the branch <b>."
_FAILED = re.compile(r"^(?P<commit>[0-9a-f]{7,40}) did not pass its checks, so it does not run\. "
                     r"What failed: (?P<what>.*?)(?: It is kept on the branch (?P<branch>\S+?)\.)?$", re.S)


def _failed_checks(refused: str, why: str = "") -> str:
    """The protected core's refusal of a change that failed its checks, in plain words, or "" for any
    other refusal.

    Workspace task 197, step 197-22 (item 15 of 197-09, the ten likely failures): the core said
    "<commit> did not pass its checks, so it does not run ... kept on the branch ...", a number and two
    words of git a newcomer cannot read. The core is the part a Rouh cannot change, and its words wait
    for its next release, so they are said again here, in Rouh's own code, the way Rouh says them (step
    197-29): what the change was, that nothing changed, that the work is kept, then what failed."""
    found = _FAILED.match(refused.strip())
    if not found:
        return ""
    what = " ".join(why.split()).rstrip(".")
    named = f"Rouh's change \"{what[:160]}\"" if what else "A change Rouh made to its own code"
    kept = f" (on the branch {found['branch']})" if found["branch"] else ""
    return (f"{named} did not pass its tests, so it was not put in. Nothing changed: Rouh runs as before. "
            f"The work is kept{kept}. What failed: {found['what'].strip()}")


class Watch:
    """Picks up proposals and the doctor's notice, every few seconds, where there is a core."""

    def __init__(self, every: float = 10.0, on_live=None) -> None:
        self.every = every
        self.task: asyncio.Task | None = None
        #: Called with a change's commits as soon as it is live: the gene log's trigger
        #: (`genelog.landed`, task 185, step 185-02). Whatever it misses - cut off by the restart the
        #: change itself causes - the gene log's catch-up at the next start writes.
        self.on_live = on_live

    def start(self) -> None:
        if not guardface.here():
            return
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._loop(), name="codechanges")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self.task
            self.task = None

    async def _loop(self) -> None:
        await asyncio.sleep(5)
        while True:
            try:
                await self.once()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad look never stops the next
                log.exception("the look for proposed changes stumbled; continuing")
            await asyncio.sleep(self.every)

    async def once(self) -> None:
        await self._notice()
        folder = proposals_dir()
        if not folder.is_dir():
            return
        for bundle in sorted(folder.glob("*.bundle")):
            result = bundle.with_suffix(".result.json")
            if result.exists() and not _left_by_an_earlier_start(result):
                continue
            _write(result, {"state": "checking", "at": time.time(), "by": THIS_START})
            got = await asyncio.to_thread(take, bundle)
            got.update(state="done", at=time.time())
            _write(result, got)
            if got.get("ok") and got.get("commits") and self.on_live is not None:
                try:
                    await self.on_live(list(got["commits"]))
                except Exception:  # noqa: BLE001 - the gene log's catch-up writes it instead
                    log.exception("what a live change landed on could not be written down at once")
            await self._tell(got)

    async def _tell(self, got: dict) -> None:
        """Tell the person only what needs them or went wrong.

        Petar, 3 November 2026: "They don't carry information or action ... I don't need to
        know about it." A change that passed its checks and is live as an undo point is not
        told at all: the point is kept and listed on Changes, which is where to look. A change
        that did not go live, or waits for a Rouh update, still is, and so is the doctor's
        putting the code back (`_notice`)."""
        from . import notices
        from .notice_weight import ACTIVITY

        said = told(got)
        if said is None:
            return
        title, body, raw = said
        # Rouh's own business: nothing changed, the work is kept, and the job whose change it is says so itself when
        # it stays not live. Kept as read, on Changes and Notifications (‹owner›, 31 December 2026).
        await notices.notify(title=title, body=body, link=ROUTE, link_label="Changes", kind="rouh",
                             key=f"codechange-{str(got.get('commit') or '')[:12]}", weight=ACTIVITY,
                             details=f"**Details**, for whoever helps:\n\n```\n{raw}\n```" if raw else "")

    async def _notice(self) -> None:
        """What the doctor did, said once."""
        from . import notices

        signal = Path(os.environ.get("ROUH_GUARD_SIGNAL", "/run/guard-signal")) / "state.json"
        try:
            notice = json.loads(signal.read_text()).get("notice")
        except (OSError, ValueError):
            return
        if not notice or not notice.get("id"):
            return
        seen = Path(os.environ.get("ROUH_DATA_DIR", "/data/rouh")) / "guard-notice-seen"
        with contextlib.suppress(OSError):
            if seen.read_text().strip() == str(notice["id"]):
                return
        from . import self_repair
        from .notice_weight import ACTIVITY

        # Where Rouh repairs itself, a job starts on it below and says only when it cannot.
        await notices.notify(title=str(notice.get("title") or "The doctor put Rouh's code back"), body=str(notice.get("said") or "")[:900],
                             weight=ACTIVITY if await asyncio.to_thread(self_repair.on) else "",
                             link=ROUTE, link_label="Changes", kind="rouh", key=f"doctor-{notice['id']}",
                             phone_text=str(notice.get("said") or "")[:500])
        # What is on main and what runs are no longer the same: a repair job starts by itself.
        await asyncio.to_thread(self_repair.once, f"doctor:{notice['id']}", name="a change that was put back",
                                what="a change to Rouh did not hold, so Rouh went back to the version before it",
                                facts=[f"What the protected core said: {str(notice.get('said') or '')[:900]}"],
                                good="The change that was put back is mended", link=ROUTE)
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(str(notice["id"]))
