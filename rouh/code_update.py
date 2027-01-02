"""Rouh's updates: this Rouh's own code brought to the newest release of Rouh, with its own changes kept.

Task 140, step 140-18 (11 November 2026). Petar: "one time click that updates your code from our
repo", and "an option to stay in sync with the creator rouh ... people that will be happy to just
ride along". Since 23 October 2026 a Rouh's code is its own (``/code``, a git repository its genes
and the Rouh itself change, each change through its protected core, guard/README.md), and nothing
brought newer code to it after its first start. This is that, for whoever wants it.

**The choice** (Anatomy, Meta, Changes, the card "Rouh's updates"; the ``update_rouh`` tool):

* ``ride`` - "Ride along": this Rouh takes each new release by itself, at a quiet moment (no turn
  in progress, no run going, no deploy waiting), at most once a day. The default.
* ``press`` - "Update when I press": nothing comes in until the person presses "Update to the
  newest Rouh", which shows the version they have, the newest, and a short list of what is new.
* ``own`` - "My own path": this Rouh never takes a release by itself; the button still works.

A release can say, inside what is signed, that it is a repair (``code_release.repair``). Ride along takes
that one at its next look at a quiet moment, whatever came in today; under the other two it is not taken,
and the owner is told once that it is there (``repair_waiting``, 26 December 2026). An urgent release
(`urgent_release`, 30 December 2026) is such a release with nothing else in it.

A Rouh on its own (Independent, 140-13) asks nobody anything by itself, so it never rides along and
never looks for a release until its person presses a button here.

**A release** is a checked boundary on the shared main branch of rouh-core (rouh/github_org.py), after its
changes have run for 10 minutes (``code_release.LIVE_FOR``) on the early-test Rouhs. Collaborators publish on that branch too.

**An update** prepares each released change in order (``code_evolution.py``), file by file, in a copy
beside the running code, and puts the whole release in as one undo point, or nothing of it. A file
this Rouh has as the change found it is copied exactly by git, its hash checked against the release
(a vendored library, a picture or a minified file is only ever copied whole); a file whose other
lines this Rouh changed takes the change's own lines by a git merge; only a clash goes to a frontier
model, which adapts it and proves its purpose against this Rouh. Database and security changes need
frontier checks, a protected rehearsal or a failing-before/passing-after security proof,
respectively, unless (core 1.1) a security change is nothing but exact copies. When a change cannot be
fitted the release waits, says why, and this Rouh runs on the version it had, whole (26 December 2026).

**Every update is a run** (Petar, 19 November 2026: "updating should be started as a Claude code or
codex run so you can observe it"). The button, ``update_rouh`` and Ride along all start one
(``start_run``); it drives the walk one step a call through its tools ``update_status``,
``update_step`` and ``update_done`` (``act``, rouh/worker_mcp.py), so each step and its result is on
its record as it goes, and General's note at the end links to it. Nothing updates out of sight: a
run that cannot start means no update, with the reason, and a run that ends before it says the
update is over is written down as stopped, with where it got to (``check_run``).

**After the restart.** A change that goes live starts Rouh again, which cuts off whatever started it,
so the update is written down first (``state.json``, ``pending``) and the next start reads what the
protected core did with it and says so once in General: "Rouh updated itself to ..." or "Rouh did
not update ... because ..." (``reconcile``).

A Rouh with no protected core beside it (on a server, in a test world) shows the choice and the
releases, and says that its code is updated by land.sh there.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import fcntl
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger("rouh.code_update")

ROUTE = "/anatomy/meta/changes"
MODES = {"ride": "Ride along", "press": "Update when I press", "own": "My own path"}
DEFAULT_MODE = "ride"
#: As rouh-code-install: release tools a Rouh never runs. Left out only where this Rouh's code has
#: none of them already (a whole checkout keeps its own).
LEFT_OUT = ("guard", "mac", ".github", "deploy/container")
#: A change of these may need libraries the base does not have.
LIBRARIES = ("uv.lock", "one/requirements.txt")
MOST = 400 * 1024 * 1024
UA = "rouh-code-update/1"
#: How often the ride along looks, and how long a release read from rouh.land is kept.
EVERY = float(os.environ.get("ROUH_CODE_UPDATE_EVERY", "1800"))
FRESH = float(os.environ.get("ROUH_CODE_UPDATE_FRESH", "3600"))
#: At most one update by itself in this long ("at most once a day", with room for the clock).
DAY = float(os.environ.get("ROUH_CODE_UPDATE_DAY", str(20 * 3600)))
#: A release that changes the database waits for a nightly copy younger than this.
COPY_AT_MOST = float(os.environ.get("ROUH_CODE_UPDATE_COPY_AGE", str(26 * 3600)))
#: A run whose row has not moved for this long is not counted as going (a run left behind).
RUN_STALE = 6 * 3600
#: How long an update handed to the protected core is waited for before it is called lost.
PENDING_MOST = 3 * 3600
#: A change handed to the protected core that it is not checking, and neither took nor refused, after
#: this long was cut off by a restart of the core, and is proposed again.
LOST_AFTER = float(os.environ.get("ROUH_CODE_UPDATE_LOST_AFTER", "600"))
KEEP_BACKUPS = 3
TRAILER = "Rouh-release"
#: This start of Rouh: an update it began is its own until it starts again (a pid may come back).
THIS_START = uuid.uuid4().hex
STARTED_AT = time.time()
#: An update a restart cut off (the Mac slept, its Linux machine started again) goes on this soon, this
#: many times for one release; after that it waits half an hour a time, as after a failure.
RESUME_AFTER = float(os.environ.get("ROUH_CODE_UPDATE_RESUME_AFTER", "60"))
RESUMES = 6


class Refused(ValueError):
    """An update that is not done, with the reason as a sentence."""


# --- where things are ------------------------------------------------------------------------


def code_dir() -> Path:
    return Path(os.environ.get("ROUH_APP_DIR") or Path(__file__).resolve().parents[1])


def folder() -> Path:
    from .config import config

    return Path(os.environ.get("ROUH_CODE_UPDATE_DIR") or os.path.join(config.data_dir, "code-update"))


def site() -> str:
    return (os.environ.get("ROUH_SITE_URL") or "https://rouh.land").strip().rstrip("/")


def release_url() -> str:
    return os.environ.get("ROUH_CODE_RELEASE_URL") or f"{site()}/mac/code/release.json"


def _read(path: Path) -> dict:
    try:
        got = json.loads(path.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=1, ensure_ascii=False))
        fh.flush()
        os.fsync(fh.fileno())  # on the disk before it takes the old one's place, or a power cut leaves it empty
    os.chmod(tmp, 0o600)
    tmp.replace(path)


_state_lock = threading.Lock()


def state() -> dict:
    return _read(folder() / "state.json")


def current(commit: str | None) -> str:
    """A commit of shared main as it is called now, after any rewrite of its history
    (``code_evolution.current``)."""
    from . import code_evolution

    return code_evolution.current(commit)


def _change(**fields) -> dict:
    with _state_lock:
        s = state()
        for k, v in fields.items():
            if v is None:
                s.pop(k, None)
            else:
                s[k] = v
        _write(folder() / "state.json", s)
        return s


def know(name: str) -> None:
    """Something said to the owner once, not to be said again."""
    _change(**{name: time.time()})


def mode() -> str:
    got = str(_read(folder() / "settings.json").get("mode") or "")
    return got if got in MODES else DEFAULT_MODE


def _say_mode() -> None:
    """The protected core told how this Rouh takes releases, so that it brings them itself should this code break."""
    from . import guardface

    with contextlib.suppress(guardface.Refused, guardface.Unavailable):       # One from before core 1.4.3 does not know it.
        guardface.ask("riding", mode="own" if on_its_own() or makes_releases() else mode())


def set_mode(who, value: str) -> str:
    _admin(who)
    if value not in MODES:
        raise Refused("Choose Ride along, Update when I press or My own path.")
    _write(folder() / "settings.json", {"mode": value, "at": time.time(), "by": getattr(who, "name", "") or ""})
    return value


def _admin(who) -> None:
    if who is None:
        raise Refused("Sign in first.")
    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh changes how its code is updated.")


def on_its_own() -> bool:
    """Whether this Rouh chose to be on its own (Independent): it then asks nobody by itself."""
    from . import relay

    try:
        return relay.chose_connected() is False
    except Exception:  # noqa: BLE001 - a Rouh with no owner yet is not on its own
        return False


# --- git -------------------------------------------------------------------------------------


def _git(*args: str, cwd: Path, check: bool = False, timeout: float = 600) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(cwd), capture_output=True, text=True,
                       timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                                             "GIT_AUTHOR_NAME": "Rouh", "GIT_AUTHOR_EMAIL": "rouh@localhost",
                                             "GIT_COMMITTER_NAME": "Rouh", "GIT_COMMITTER_EMAIL": "rouh@localhost"})
    if check and r.returncode:
        raise Refused(f"git {args[0]} failed: {_git_said(r)}")
    return r


def _git_said(r: subprocess.CompletedProcess) -> str:
    """What git said when it failed: its own error and fatal lines first, then the end of the rest.
    The end alone was git's hints ("Clone succeeded, but checkout failed ... retry with ..."), or
    nothing at all, and never the cause (the stack test, 15 November 2026)."""
    said = (r.stderr or r.stdout or "").strip()
    cause = [l.strip() for l in said.splitlines() if l.startswith(("error:", "fatal:"))]
    if cause:
        return "; ".join(cause)[:500]
    return said[-300:] or f"exit {r.returncode}, nothing said"


def _out(*args: str, cwd: Path) -> str:
    return _git(*args, cwd=cwd, check=True).stdout.strip()


def base(code: Path | None = None) -> dict:
    """Which release this Rouh's code came from: {"release": its commit of rouh-core, "local": the
    commit here that holds exactly that release's files, "how"}; or {"how": "history"} for a whole
    copy of Rouh's history (the Creator Rouh, a server checkout), or {"how": "unknown"}."""
    code = code or code_dir()
    if not (code / ".git").exists():
        return {"how": "unknown"}
    log_ = _git("log", "--format=%H%x1f%(trailers:key=" + TRAILER + ",valueonly,separator=)%x1e", "HEAD",
                cwd=code)
    for rec in log_.stdout.split("\x1e"):
        sha, _, said = rec.strip().partition("\x1f")
        said = said.strip()
        if sha and re.fullmatch(r"[0-9a-f]{40}", said):
            return {"how": "update", "release": current(said), "local": sha}
    installed = _read(code / ".git" / "rouh-installed.json")
    roots = _git("rev-list", "--max-parents=0", "HEAD", cwd=code).stdout.split()
    if re.fullmatch(r"[0-9a-f]{40}", str(installed.get("commit") or "")) and len(roots) == 1:
        return {"how": "install", "release": current(installed["commit"]), "local": roots[0]}
    if _git("rev-list", "--count", "HEAD", cwd=code).stdout.strip() not in ("", "0", "1"):
        return {"how": "history"}
    return {"how": "unknown"}


def _own_commits(code: Path, local: str) -> int:
    from . import code_evolution

    r = _git("rev-list", "--no-merges", "--invert-grep", "--grep=^Rouh-master-change:",
             "--grep=^Rouh-release:", f"{local}..HEAD", cwd=code)
    master = {row["master"] for row in code_evolution.ledger().get("changes", [])
              if row.get("status") in code_evolution.TAKEN and row.get("local") == row["master"]}
    return len(set(r.stdout.split()) - master) if r.returncode == 0 else 0


# --- the release, from rouh.land ---------------------------------------------------------------


def _get_json(url: str, where: str = "rouh.land") -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            got = json.loads(r.read(512 * 1024))
    except urllib.error.HTTPError as e:
        try:
            said = json.loads(e.read()).get("error") or ""
        except ValueError:
            said = ""
        if e.code == 404:
            raise Refused(f"{where} has no release of Rouh's code yet.") from None
        raise Refused(f"{where} answered {e.code}{': ' + said if said else ''}.") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Refused(f"{where} could not be reached ({getattr(e, 'reason', e)}).") from None
    if not isinstance(got, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(got.get("commit") or "")):
        raise Refused(f"{where}'s answer named no release.")
    return got


#: Where a release is read when rouh.land does not answer (task 98, gap G21): rouh-core's GitHub
#: Releases, each of which carries the signed file rouh.land served for it (code-release.json).
GITHUB_RELEASES = os.environ.get("ROUH_CODE_RELEASES_GITHUB") or "https://api.github.com/repos/{org}/rouh-core/releases?per_page=30"
RELEASE_ASSET = "code-release.json"
RELEASE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
FIELDS = ("commit", "version", "number", "released_at", "live_since", "notes", "signed", "repair")


def _checked(got: dict, *, need_signature: bool) -> dict:
    """release.json with every row's words taken from its own signature (rouh/release_signature.py).
    A row whose signature is there and does not check refuses the whole answer; a row with none is
    kept as rouh.land said it only where `need_signature` is false (releases from before 26 November
    2026, which nobody signed)."""
    from . import release_signature

    def row(r: dict) -> dict | None:
        if not isinstance(r, dict):
            return None
        if r.get("signed"):
            try:
                return {k: v for k, v in release_signature.checked_row(r).items() if k in FIELDS + ("signed_by",)}
            except release_signature.Bad as exc:
                raise Refused(f"A release of {str(r.get('commit') or '')[:8] or 'Rouh'} was refused: {exc}.") from None
        if need_signature:
            return None
        return {k: r.get(k) for k in FIELDS if k not in ("signed", "repair")}

    top = row(got)
    if top is None:
        raise Refused("The release names no signature this Rouh trusts.")
    recent = [x for x in (row(r) for r in got.get("recent") or []) if x]
    if not any(r.get("commit") == top["commit"] for r in recent):
        recent.insert(0, {k: v for k, v in top.items() if k != "recent"})
    return {**top, "recent": recent}


def from_github() -> dict:
    """The newest release from rouh-core's GitHub Releases, its signature checked; raises Refused."""
    from . import github_org

    try:
        listed = github_org.read_json(GITHUB_RELEASES, headers={"Accept": "application/vnd.github+json", "User-Agent": UA})
    except Exception as exc:  # noqa: BLE001 - said
        raise Refused(f"GitHub's releases could not be read ({type(exc).__name__}).") from None
    for rel in listed if isinstance(listed, list) else []:
        if rel.get("draft") or not RELEASE_TAG.match(str(rel.get("tag_name") or "")):
            continue
        asset = next((a for a in rel.get("assets") or [] if a.get("name") == RELEASE_ASSET), None)
        if not asset:
            continue
        url = str(asset.get("browser_download_url") or "")
        if not url.startswith("https://"):
            continue
        got = _checked(_get_json(url, where="GitHub"), need_signature=True)
        return {**got, "from": "github", "tag": rel.get("tag_name")}
    raise Refused("GitHub has no signed release of Rouh's code yet.")


def newest(*, fresh: bool = False) -> dict:
    """The newest release, kept for an hour: rouh.land's, or when rouh.land cannot be reached or
    answers with an error, the newest GitHub Release's signed file. Raises Refused."""
    s = state()
    kept = s.get("release") or {}
    if not fresh and kept and time.time() - float(s.get("checked_at") or 0) < FRESH:
        return kept
    try:
        got = _checked(_get_json(release_url()), need_signature=False)
        got["from"] = "rouh.land"
    except Refused as exc:
        try:
            got = from_github()
        except Refused as also:
            said = f"{exc} {also}"
            _change(checked_at=time.time(), check_error=said)
            raise Refused(said) from None
        log.info("rouh.land gave no release (%s); took %s from GitHub", exc, got.get("tag"))
    got = {k: got.get(k) for k in FIELDS + ("recent", "from", "tag", "signed_by")}
    _change(release=got, checked_at=time.time(), check_error="")
    return got


# --- Shared main past the newest release (Petar, 20 December 2026) -----------------------------
#
# Another Rouh was days behind, and Meta, Changes said it was up to date: it was, with the newest
# *release*, while 137 changes waited on shared main because main's tests had not passed since the
# release before (a release is only cut from a commit that passed, ``code_release.master_checked``).
# So the card says how far main is past the release, and why those changes are not released yet,
# read from rouh-core's public GitHub and kept beside the release for as long (``FRESH``).

GITHUB_COMPARE = (os.environ.get("ROUH_CODE_MAIN_COMPARE")
                  or "https://api.github.com/repos/{org}/rouh-core/compare/{release}...main")
GITHUB_TESTS = (os.environ.get("ROUH_CODE_MAIN_TESTS")
                or "https://api.github.com/repos/{org}/rouh-core/actions/workflows/main-tests.yml/runs?{query}")
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": UA}


def _tests_on_main(**query) -> list[dict]:
    from . import github_org

    q = urllib.parse.urlencode({"branch": "main", "per_page": 1, **query})
    doc = github_org.read_json(GITHUB_TESTS.replace("{query}", q), headers=GITHUB_HEADERS, timeout=15)
    return [r for r in (doc.get("workflow_runs") or []) if isinstance(r, dict)]


def main_why(ahead: int, passed: dict, newest_run: dict, rel: dict) -> str:
    """Why `ahead` changes of main are not released yet, as the rest of a sentence."""
    from . import code_release

    passed_at = str(passed.get("created_at") or "")
    released_at = str(rel.get("released_at") or "")
    if passed.get("head_sha") and passed.get("head_sha") != rel.get("commit") and passed_at > released_at:
        return (f"the newest one that passed the checks is tried for {code_release.waited()} on the Rouhs that "
                "test changes first, and is released after that")
    day = _day(passed_at)
    since = (f"the checks every release must pass have failed since {day}, so no new release was made" if day
             else "the checks every release must pass have failed since this release, so no new release was made")
    if newest_run.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
        return since + "; they are running again on the newest change now"
    return since


_AHEAD_FAILED: dict[str, float] = {}


def main_ahead(rel: dict, *, fresh: bool = False, kept_only: bool = False) -> dict:
    """How far rouh-core's shared main is past the newest release `rel`, and why: {"ahead": n,
    "why": "...", "said": "137 changes on main are not released yet: ...", "at": time}, kept with
    the release for ``FRESH``. {} when it cannot be read; the last answer for this release is kept
    then, so a moment of GitHub's rate limit does not take the line away."""
    commit = str((rel or {}).get("commit") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        return {}
    kept = state().get("main") or {}
    if kept.get("release") != commit:
        kept = {}
    if kept_only or (kept and not fresh and time.time() - float(kept.get("at") or 0) < FRESH):
        return kept
    if not fresh and time.time() - _AHEAD_FAILED.get(commit, 0) < 300:
        return kept         # GitHub said no a moment ago: every look at the page asking again only makes it say no longer
    from . import github_org

    try:
        doc = github_org.read_json(GITHUB_COMPARE.replace("{release}", commit), headers=GITHUB_HEADERS, timeout=15)
        ahead = int(doc.get("ahead_by") or 0)
        got = {"release": commit, "ahead": ahead, "at": time.time(), "why": "", "said": ""}
        if ahead:
            passed = (_tests_on_main(status="success") or [{}])[0]
            newest_run = (_tests_on_main() or [{}])[0]
            got["why"] = main_why(ahead, passed, newest_run, rel)
            got["passed_at"] = str(passed.get("created_at") or "")
            got["said"] = (f"{ahead} newer change{'s' if ahead != 1 else ''} to Rouh {'are' if ahead != 1 else 'is'} "
                           f"not released yet: {got['why']}.")
    except Exception as exc:  # noqa: BLE001 - only a line on the card; the release itself stands
        log.info("how far main is past the release could not be read: %s", exc)
        _AHEAD_FAILED.clear()
        _AHEAD_FAILED[commit] = time.time()
        return kept
    _change(main=got)
    return got


def number_of(commit: str, release: dict | None = None) -> str:
    """The release number of `commit` ("1.1.3"), as the releases this Rouh has read say it; else ""."""
    rel = (state().get("release") or {}) if release is None else release
    for r in [rel, *(rel.get("recent") or [])]:
        if commit and r.get("commit") == commit and r.get("number"):
            return str(r["number"])
    return ""


_NUMBER_HERE: dict = {}


def number_here() -> str:
    """The number of the release this Rouh's code is on, or "" when it is on none it knows. A whole
    copy of Rouh's history (the Creator Rouh) is on the newest release its code contains. Kept for
    five minutes, as every page asks it."""
    s = state()
    key = (str((s.get("release") or {}).get("commit") or ""), s.get("checked_at"))
    if _NUMBER_HERE.get("key") == key and time.time() - _NUMBER_HERE.get("at", 0) < 300:
        return _NUMBER_HERE["number"]
    number = _number_here()
    _NUMBER_HERE.update(key=key, at=time.time(), number=number)
    return number


def _number_here() -> str:
    try:
        from . import code_evolution

        b = base()
        here = code_evolution.shown().get("through") or b.get("release") or ""
        found = number_of(here)
        if found or b.get("how") != "history":
            return found
        # A whole copy of the history also keeps a recorded start (`record_start`), which is no release:
        # the releases its code contains say the number (21 December 2026, the Creator Rouh had none).
        rel = state().get("release") or {}
        for r in [rel, *(rel.get("recent") or [])]:
            c = str(r.get("commit") or "")
            if r.get("number") and c and _git("merge-base", "--is-ancestor", c, "HEAD", cwd=code_dir(), timeout=20).returncode == 0:
                return str(r["number"])
    except Exception:  # noqa: BLE001 - only a label
        return ""
    return ""


def _day(iso: str) -> str:
    try:
        when = dt.datetime.strptime(str(iso), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return ""
    return f"{when.day} {when:%B %Y}"


def label(commit: str, release: dict | None = None) -> str:
    """A release as a person reads it: "Rouh 1.1.3, of 26 November 2026 (fff88ca6)", or for a
    release from before numbers, "Rouh of 11 November 2026 (fff88ca6)"."""
    if not commit:
        return "unknown"
    for r in [release or {}, *((release or {}).get("recent") or [])]:
        if r.get("commit") != commit:
            continue
        day = _day(r.get("released_at") or "")
        if r.get("number"):
            return f"Rouh {r['number']}" + (f", of {day}" if day else "") + f" ({commit[:8]})"
        if day:
            return f"Rouh of {day} ({commit[:8]})"
    return f"Rouh {commit[:8]}"


def whats_new(release: dict, since: str, most: int = 12, have: set | frozenset = frozenset()) -> list[str]:
    """The notes of every release newer than `since`, newest first, at most `most` lines. A release
    this Rouh already has (`have`: the changes it took) ends the list too, so a Rouh that stopped
    between two releases is not told again what came in."""
    lines: list[str] = []
    for r in release.get("recent") or [release]:
        if r.get("commit") == since or r.get("commit") in have:
            break
        for n in r.get("notes") or []:
            if n not in lines:
                lines.append(str(n))
    if len(lines) > most:
        lines = lines[:most] + [f"and {len(lines) - most} more"]
    return lines


# --- what the page and the tool say -------------------------------------------------------------


def _guard() -> bool:
    from . import guardface

    return guardface.here()


def makes_releases() -> bool:
    try:
        from .base_patches import makes_releases as m

        return bool(m())
    except Exception:  # noqa: BLE001 - only a label
        return False


def public(who, *, look: bool = False) -> dict:
    """Everything the card and the tool say: the choice, the version here, the newest, what is new,
    whether it can be taken now and why not, and how the last update went."""
    if who is None:
        raise Refused("Sign in first.")
    if (state().get("run") or {}).get("id"):
        with contextlib.suppress(Exception):
            check_run()
    s = state()
    b = base()
    from . import code_evolution

    if b.get("how") == "history" and _guard() and not code_evolution.ledger().get("installed"):
        with contextlib.suppress(Exception):
            code_evolution.record_start(b)
    evolution = code_evolution.shown()
    own = on_its_own()
    from . import rescuepage

    out = {"recovery": rescuepage.link(), "mode": mode(), "modes": MODES, "admin": bool(getattr(who, "is_admin", False)), "on_its_own": own,
           "guard": _guard(), "how": b.get("how"),
           "busy": s.get("busy") or ({"step": "working through the released changes"} if run_going(s) else None),
           "run": _run_public(s),
           "pending": s.get("pending") or None,
           "last": s.get("last") or None, "checked_at": s.get("checked_at"), "check_error": s.get("check_error") or "",
           "makes_releases": False, "ride": s.get("ride") or None, "ledger": evolution}
    if b.get("how") == "history" and makes_releases():
        out["makes_releases"] = True
        from . import code_release

        out["publishing"] = code_release.public()
    rel: dict = {}
    if look or not own:
        try:
            rel = newest(fresh=look)
        except Refused as exc:
            out["check_error"] = str(exc)
    else:
        rel = s.get("release") or {}
    if rel:
        try:
            code_evolution.observe(rel, b)
        except Refused as exc:
            out["check_error"] = str(exc)
        evolution = code_evolution.shown()
        out["ledger"] = evolution
    here = evolution.get("through") or b.get("release") or ""
    own_base = b.get("local") or evolution.get("installed")
    out["current"] = {"commit": here, "label": label(here, rel) if here else "", "number": number_of(here, rel) if here else "",
                      "own_commits": _own_commits(code_dir(), own_base) if own_base else 0}
    if not here and b.get("how") == "history" and rel:
        # A whole copy of Rouh's history (the Creator Rouh): the newest release its code contains (G10).
        n = number_here()
        got = next((r for r in [rel, *(rel.get("recent") or [])] if n and r.get("number") == n), None)
        if got:
            head = _out("rev-parse", "HEAD", cwd=code_dir())
            out["current"].update(number=n, label=label(got["commit"], rel)
                                  + ("" if head == got["commit"] else ", and changes made after it"))
    if rel:
        out["newest"] = {"commit": rel["commit"], "label": label(rel["commit"], rel), "number": rel.get("number") or "",
                         "released_at": rel.get("released_at"), "live_since": rel.get("live_since")}
        out["release_from"] = rel.get("from") or "rouh.land"
        if b.get("how") == "history":
            has = _git("cat-file", "-e", f"{rel['commit']}^{{commit}}", cwd=code_dir()).returncode == 0
            out["up_to_date"] = has and _git("merge-base", "--is-ancestor", rel["commit"], "HEAD",
                                               cwd=code_dir()).returncode == 0
            if not out["up_to_date"] and evolution.get("installed"):
                out["up_to_date"] = here == rel["commit"] and not evolution["waiting"]
        else:
            out["up_to_date"] = here == rel["commit"] and not evolution["waiting"] or code_evolution.ahead_of(rel["commit"])
        have = {r.get("master") for r in evolution.get("changes") or []
                if r.get("status") in code_evolution.TAKEN} | {evolution.get("installed"), b.get("release")}
        out["whats_new"] = [] if out["up_to_date"] else whats_new(rel, here, have=have)
        if not out["makes_releases"]:
            out["main"] = main_ahead(rel, fresh=look, kept_only=own and not look) or None
    out["why_not"] = why_not(b, rel, s)
    out["stuck"] = stuck_public(evolution, out)
    from . import update_report

    # Whether an update has failed and Rouh's makers know, for the card where its owner can tell them.
    out["failed"] = update_report.card(who) if out["admin"] and not out["makes_releases"] else None
    return out


# --- Your Rouh is stuck, and Unstuck (task 98, gap G20, 25 November 2026) -------------------------
#
# Released changes come in strictly in order, and a release waits whole at the first one it cannot fit
# (code_evolution.hold_after; letting later ones come in around it broke Rouhs on 19 November 2026,
# so there is no lane that skips it, for security fixes either). Meta, Changes says so, as "Your Rouh is
# stuck", and the owner's Unstuck press runs the catch-up in the protected core (guard/rouh_guard/unstuck.py):
# a copy of the database, the newest release in place, this Rouh's own changes kept where they fit,
# anything left out named and kept in its history, as one undo point that Put back reverses.
#
# Rouh unsticks itself (10 December 2026). Petar, of Maria's Rouh: "The changes are supposed to copy
# automatically ... even if rouh did something different like build something, the merge should have
# happened automatically. not asking us to unstuck. and also - I remember we made it so one stuck change
# doesn't stop everything after it." That was the walk of 17 November 2026, which took later changes
# around a waiting one and broke Rouhs two days later; what keeps both promises is the whole release
# at once, which ran as released: so once the walk has really stopped at a change (tried twice, or
# stopped for AUTO_UNSTUCK_AFTER), the ride along asks the protected core for Unstuck by itself
# (``auto_unstuck``), at a quiet moment, once a day at most for the same change. The owner's press
# stays, for now. A Rouh on My own path, or on its own, is never unstuck by itself.

#: For a protected core older than 1.2, which has no Unstuck: the same, typed at the machine.
UNSTUCK_BY_HAND = {
    "mac": "curl -fsSL https://raw.githubusercontent.com/rouh-land/rouh-core/main/bin/rouh-catch-up-mac | bash -s stuck",
    "linux": "docker exec \"$(docker ps -qf label=com.docker.compose.service=backup | head -1)\" /opt/rouh-guard/bin/rouh-backup now"
             " && curl -fsSL https://raw.githubusercontent.com/rouh-land/rouh-core/main/bin/rouh-catch-up"
             " | docker exec -i \"$(docker ps -qf label=com.docker.compose.service=guard | head -1)\" python3 -I - --stuck",
}


def _core() -> dict:
    """The protected core's own word on Unstuck: whether it has it, and how the last one went."""
    from . import guardface

    if not guardface.here():
        return {}
    try:
        got = guardface.ask("status", timeout=10)
    except (guardface.Refused, guardface.Unavailable):
        return {}
    return {"version": got.get("version") or "", "can": (got.get("features") or {}).get("unstuck") == 1,
            "unstuck": got.get("unstuck") or None}


#: How long the walk stands stopped at one change before Rouh unsticks itself.
AUTO_UNSTUCK_AFTER = float(os.environ.get("ROUH_AUTO_UNSTUCK_AFTER", "3600"))


def _updating(s: dict) -> bool:
    return bool(run_going(s) or s.get("pending") or s.get("continue_update")
                or (s.get("busy") and _busy_alive(s["busy"])))


def auto_unstuck_when(where: dict | None, s: dict | None = None) -> float | None:
    """When Rouh unsticks itself from this stop (a time, possibly past), or None if it never will by itself."""
    if not where or not _guard() or mode() == "own" or on_its_own():
        return None
    s = s if s is not None else state()
    tried = s.get("auto_unstuck") or {}
    if tried.get("master") == where.get("master") and time.time() - float(tried.get("at") or 0) < DAY:
        return float(tried["at"]) + DAY
    if where.get("plan_wait"):
        # It waits for the owner's own plan to be full again (`code_evolution.PlanWait`): a day of that, no more.
        return float(where["plan_wait"]) + DAY
    if int(where.get("tries") or 0) >= 2 or where.get("put_back"):
        return time.time()
    return float(where.get("since") or time.time()) + AUTO_UNSTUCK_AFTER


def auto_unstuck() -> str:
    """Rouh unsticks itself: the protected core brings it to the newest release, as the owner's press
    does, once the walk has really stopped. Returns what it did, or "" when there was nothing to do."""
    s = state()
    if _updating(s):
        return ""
    from . import code_evolution, guardface

    where = code_evolution.shown().get("stuck")
    at = auto_unstuck_when(where, s)
    if at is None or time.time() < at:
        return ""
    core = _core()
    if not core.get("can") or (core.get("unstuck") or {}).get("going"):
        return ""
    busy = quiet()
    if busy:
        return "Unstuck waits for a quiet moment: " + busy
    _change(auto_unstuck={"master": where["master"], "at": time.time()})
    try:
        guardface.ask("unstuck", by="Rouh by itself, stopped at " + where["master"][:12], timeout=60)
    except (guardface.Refused, guardface.Unavailable) as exc:
        log.warning("unstuck by itself: the protected core said no: %s", exc)
        return f"Unstuck refused: {exc}"
    log.info("unstuck by itself: stopped at %s behind %s changes", where["master"][:12], where.get("behind"))
    return "started Unstuck by itself"


def stuck_public(evolution: dict, got: dict, core: dict | None = None) -> dict | None:
    """The "Your Rouh is stuck" sign's facts, or None when nothing is stuck and no Unstuck is to be told.
    While an update is going nothing is stuck: the walk may be taking that very change (10 December 2026)."""
    where = (evolution or {}).get("stuck")
    if where and ((got.get("run") or {}).get("going") or got.get("busy") or got.get("pending")):
        where = None
    core = _core() if core is None and (where or _guard()) else (core or {})
    last = core.get("unstuck") or None
    if last and not last.get("going") and not last.get("started_at"):
        last = None
    if not where and not (last and (last.get("going") or (last.get("finished_at") or 0) > time.time() - 7 * 86400)):
        return None
    out = {"where": where, "unstuck": last, "core": core.get("version") or "", "can": bool(core.get("can")),
           "admin": bool(got.get("admin")), "why_not": ""}
    if where:
        auto = auto_unstuck_when(where)
        if auto is not None:
            out["auto_at"] = auto
        if last and last.get("going"):
            out["why_not"] = "Unstuck is going now."
        elif not _guard():
            out["why_not"] = "This Rouh has no protected core beside it, so there is nothing to unstick it with here."
        elif not core.get("can"):
            out["why_not"] = (f"This Rouh's protected core ({core.get('version') or 'an older one'}) has no Unstuck yet; it comes "
                              "with the next base update. Until then it can be done by hand, below.")
            out["by_hand"] = UNSTUCK_BY_HAND
    return out


def unstuck(who, *, by: str = "a press on Changes") -> dict:
    """The owner's Unstuck press: the protected core brings this Rouh to the newest release (unstuck.py).
    Raises Refused with why not. Never called by Rouh itself."""
    _admin(who)
    from . import guardface

    got = public(who)
    st = got.get("stuck") or {}
    if not st.get("where"):
        raise Refused("Nothing is stuck: this Rouh's update is not waiting behind a change it cannot take.")
    if st.get("why_not"):
        raise Refused(st["why_not"])
    try:
        started = guardface.ask("unstuck", by=f"{getattr(who, 'name', '') or 'the owner'}, {by}"[:80], timeout=60)
    except guardface.Refused as exc:
        raise Refused(f"The protected core said no: {exc}") from None
    except guardface.Unavailable as exc:
        raise Refused(str(exc)) from None
    where = st["where"]
    log.info("unstuck: started by %s, stuck at %s behind %s changes", by, (where.get("master") or "")[:12], where.get("behind"))
    return {"said": "Unstuck started. First a copy of the database, then the newest release, checked by the protected core. "
                    "It takes a few minutes, and Rouh starts again on it.", "name": started.get("name")}


def _run_public(s: dict) -> dict | None:
    """The update's run, for the page: its id, where it is, and whether it is going."""
    run = s.get("run") or {}
    if not run.get("id"):
        return None
    going = run_going(s) is not None
    out = {"id": run["id"], "going": going, "label": label((run.get("release") or {}).get("commit", ""), run.get("release")),
           "at": run.get("at"), "state": run_word(run["id"]) or ""}
    if going:
        with contextlib.suppress(Exception):
            out["progress"] = progress(s)["said"]
    return out


def said(got: dict) -> str:
    """`public`'s answer as a few plain sentences, for the update_rouh tool."""
    parts = [f"How updates come: {MODES.get(got.get('mode'), '?')}."]
    cur, new = got.get("current") or {}, got.get("newest") or {}
    if got.get("makes_releases"):
        parts.append("This Rouh makes Rouh's releases; " + ((got.get("publishing") or {}).get("said") or "none yet."))
    if cur.get("label"):
        parts.append(f"This Rouh has {cur['label']}"
                     + (f", with {cur['own_commits']} change{'s' if cur['own_commits'] != 1 else ''} of its own"
                        if cur.get("own_commits") else "") + ".")
    if new:
        if got.get("up_to_date") and cur.get("commit") and cur.get("commit") != new.get("commit"):
            parts.append(f"It already contains the newest release, {new['label']}.")
        elif got.get("up_to_date"):
            parts.append(f"That is the newest release, {new['label']}.")
        else:
            parts.append(f"The newest release is {new['label']}.")
            if got.get("whats_new"):
                parts.append("What is new: " + "; ".join(got["whats_new"]) + ".")
        if (got.get("main") or {}).get("said"):
            parts.append(got["main"]["said"])
        if got.get("release_from") == "github":
            parts.append("rouh.land did not answer, so the release was read from Rouh's GitHub Releases, its signature checked.")
    elif got.get("check_error"):
        parts.append(f"The newest release is not known: {got['check_error']}")
    run = got.get("run") or {}
    if run.get("going"):
        parts.append(f"An update is on its way, in the run {run['id']}: {run.get('progress') or 'starting'}")
    elif got.get("busy"):
        parts.append(f"An update is on its way: {got['busy'].get('step') or 'starting'}.")
    elif got.get("why_not") and not got.get("up_to_date"):
        parts.append(f"An update cannot start now: {got['why_not']}")
    last = got.get("last") or {}
    if last:
        parts.append("Last time: " + note(last))
    where = (got.get("stuck") or {}).get("where")
    if where:
        sec = where.get("security") or 0
        parts.append(f"This Rouh is stuck at “{where['purpose']}”: it and the {where['behind']} "
                     f"change{'s' if where['behind'] != 1 else ''} after it wait"
                     + (f", {sec} of them security fix{'es' if sec != 1 else ''}" if sec else "") + ". "
                     + ("Rouh brings itself to the newest release by itself, at a quiet moment; the owner can also press "
                        "Unstuck on Meta, Changes." if (got.get("stuck") or {}).get("auto_at")
                        else "The owner unsticks it with Unstuck on Meta, Changes."))
    return " ".join(parts)


def why_not(b: dict, rel: dict, s: dict | None = None) -> str:
    """Why an update cannot start now, as a sentence, or "" when it can."""
    s = s if s is not None else state()
    going = run_going(s)
    if going:
        return f"An update is already on its way, in the run {going['id']}."
    if s.get("busy") and _busy_alive(s["busy"]):
        return "An update step is already going."
    if s.get("pending"):
        return "The last update is still with the protected core."
    if _guard() and ((_core().get("unstuck") or {}).get("going")):
        return "Unstuck is bringing this Rouh to the newest release; updates wait until it is done."
    if not _guard():
        return ("This Rouh has no protected core beside it: it runs on a server, where its code is "
                "updated by land.sh.")
    from . import code_evolution

    if b.get("how") == "history" and not code_evolution.ledger().get("installed"):
        with contextlib.suppress(Exception):
            code_evolution.record_start(b)
        if not code_evolution.ledger().get("installed"):
            return "This Rouh needs its protected core's recorded starting version before it can take master changes."
    if b.get("how") == "history" and rel and _git("merge-base", "--is-ancestor", rel["commit"], "HEAD",
                                                  cwd=code_dir()).returncode == 0:
        return "This Rouh already has the newest release."
    if b.get("how") not in ("install", "update", "history"):
        return "This Rouh's code does not say which release it came from, so it cannot be updated this way."
    if not rel:
        return "The newest release is not known yet."
    progress = code_evolution.shown()
    if current(rel.get("commit")) == (progress.get("through") or b.get("release")) and not progress["waiting"]:
        return "This Rouh already has the newest release."
    if code_evolution.ahead_of(current(rel.get("commit"))):
        return "This Rouh already runs newer code than the newest release."
    return ""


def _busy_alive(busy: dict) -> bool:
    return busy.get("start") == THIS_START


#: How long, after a change went live, the start of Rouh that took it waits to be started again on it
#: before the walk goes on in it anyway (the protected core waits at most ten minutes for answers).
RESTART_WAIT = float(os.environ.get("ROUH_CODE_UPDATE_RESTART_WAIT", "900"))


def _restarting(s: dict) -> bool:
    """A change just went live, and this start of Rouh, which took it, is about to be started again on
    it. The next step waits for the new start: begun here, its git commands were cut off by the
    restart (exit -15) and the change written down as waiting, as the stack test saw on 26 November
    2026 ("git reset failed", "git bundle failed")."""
    cont = s.get("continue_update") or {}
    return bool(cont.get("start")) and cont.get("start") == THIS_START \
        and time.time() - float(cont.get("at") or 0) < RESTART_WAIT


# --- an update -----------------------------------------------------------------------------------

_run_lock = threading.Lock()


class Hooks:
    """What the runtime lends this module (`runtime._code_update_hooks`). None until it sets them."""

    #: async (**starting.start kwargs) -> {"id", ...}: one run started.
    start = None


hooks = Hooks()

#: The Models page pick an update run is started on (`modeldefaults.USES`).
RUN_USE = "code_update_run"
#: A run's states that mean it is over.
RUN_ENDED = ("done", "failed", "lost", "reaped", "killed")
#: A run sitting at its prompt this long, with its update not done, has stopped working on it.
RUN_IDLE_MOST = float(os.environ.get("ROUH_CODE_UPDATE_RUN_IDLE", "600"))
#: A run the register does not know, this long after it was started, is not going.
RUN_UNKNOWN_MOST = 600.0


async def update(who, *, by: str = "a press") -> dict:
    """Start an update to the newest release, as a run of its own (Petar, 19 November 2026:
    "updating should be started as a Claude code or codex run so you can observe it"). The run
    drives the walk one step at a time through its own tools, so every step, tool call and result
    is on its record as it goes, and Rouh's check_tasks and look_at_task can say where it got to.
    Raises Refused with why not, and never updates out of sight instead."""
    if who is not None:
        _admin(who)
    rel = await asyncio.to_thread(newest, fresh=True)
    b = await asyncio.to_thread(base)
    reason = why_not(b, rel)
    if reason:
        raise Refused(reason)
    run = await start_run(rel, by, who=who)
    return {"said": f"Updating to {label(rel['commit'], rel)}, in the run {run}. It takes a few minutes; "
                    "Rouh starts again on it once, and says in its Rouh updates chat how it went.",
            "release": rel["commit"], "run": run}


def run_url(run_id: str) -> str:
    """The run's own page, as a whole address: a chat's words link only http and https."""
    from .config import config

    base = str(getattr(config, "public_url", "") or "").rstrip("/")
    return f"{base}/run/{run_id}" if base.startswith(("http://", "https://")) else f"/run/{run_id}"


def _run_row(run_id: str):
    from . import runs

    with contextlib.suppress(Exception):
        return runs.get(run_id) if run_id else None
    return None


def run_word(run_id: str) -> str:
    """The run's state in the task list's words ("running", "idle", "done" ...), or "" unknown."""
    from . import runs

    row = _run_row(run_id)
    if row is None:
        return ""
    with contextlib.suppress(Exception):
        return runs.status_of(row)
    return ""


def run_going(s: dict | None = None) -> dict | None:
    """The update run that is going, or None. A run that is over, or sits at its prompt with its
    update not done (RUN_IDLE_MOST), is not going."""
    s = s if s is not None else state()
    run = s.get("run") or {}
    if not run.get("id") or run.get("done"):
        return None
    word = run_word(run["id"])
    if word in RUN_ENDED:
        return None
    if word == "idle":
        # At its prompt: still at work on the update while it called its tools lately.
        row = _run_row(run["id"])
        since = max(float(getattr(row, "updated_at", 0) or 0) if row is not None else 0,
                    float(run.get("tool_at") or 0))
        if since and time.time() - since > RUN_IDLE_MOST:
            return None
    if not word and time.time() - float(run.get("at") or 0) > RUN_UNKNOWN_MOST:
        # A run is in the register from its start (`starting.start`): one it does not know is gone.
        return None
    return run


def run_brief(rel: dict, by: str, continuing: bool) -> str:
    """What the update run is told: drive the walk with its tools, and say plainly how it went."""
    target = label(rel["commit"], rel)
    return f"""Update this Rouh's own code to the newest release of Rouh, {target} (commit {rel['commit']}).
{'This continues an update that was already under way.' if continuing else 'It was started by ' + by + '.'}

You change no file yourself and run no git, deploy or land command: Rouh does every step of the
update itself, inside its own core, and you drive it and watch it, so that every step, its result
and where the update stopped are on your record. Your three tools, on the `rouh` MCP server:

- `update_status`: where the update is now, what came in, what waits and why, and what to do next.
- `update_step`: bring the release in. Rouh prepares every released change in a copy beside the
  code that runs (copied exactly, merged, or adapted), its protected core checks the finished whole,
  and, if it passes, makes it the code that runs and Rouh starts again on it. A release comes in
  whole or not at all: when a change cannot be fitted, this Rouh stays as it is and what is ready
  is kept for the next try. It is normally one step.
- `update_done`: say, once and last, how the update ended, in plain words.

Do this:
1. Call `update_status`, then `update_step`.
2. Then call `update_status` again and follow its "Next:" line exactly. While Rouh starts again on
   what it just took, its tools answer that Rouh is not answering: that is expected. Wait with
   `sleep 30` in the shell and ask `update_status` again; a start can take up to fifteen minutes,
   so keep waiting while it says so. Never call `update_step` while a step is still going.
3. Repeat until `update_status` says the update has finished, or has stopped. Then call
   `update_done` with the outcome (updated, stopped or failed), the release it reached, how many
   changes came in, and, if it stopped, the change it stopped at and why, in Rouh's own words.
4. End with a short message saying the same: where it got to and why it stopped, if it did.

If something goes wrong that the tools do not explain, call `update_done` with outcome failed and
what you saw. Never work round a refusal, and never ask the person anything: an update that cannot
go on stops on the last code that ran, which is the right outcome, and Rouh tells them.
"""


async def start_run(rel: dict, by: str, *, who=None, continuing: bool = False) -> str:
    """The update's run, started; its id. Raises Refused with why it could not start."""
    s = state()
    going = run_going(s)
    if going:
        raise Refused(f"An update is already on its way, in the run {going['id']}.")
    if hooks.start is None:
        raise Refused("This Rouh cannot start runs here, and an update is always a run of its own, "
                      "so it cannot update now.")
    org_id = str(getattr(who, "org_id", "") or "")
    if not org_id:
        from . import relay

        with contextlib.suppress(Exception):
            org_id = str(getattr(relay.owner(), "org_id", "") or "")
    try:
        got = await hooks.start(brief=run_brief(rel, by, continuing), title=f"Update Rouh to {label(rel['commit'], rel)}",
                                preset="code_update", use=RUN_USE, org_id=org_id, standing_rules=False,
                                made_by="" if who is not None else "process:code-update")
    except Exception as exc:  # noqa: BLE001 - said as the reason, nothing updated out of sight
        raise Refused(f"its run could not be started: {str(exc) or type(exc).__name__}") from None
    run_id = str((got or {}).get("id") or "")
    if not run_id:
        raise Refused("its run could not be started: nothing took it.")
    _change(run={"id": run_id, "release": rel, "by": by, "at": time.time(), "passes": 0,
                 "continuing": continuing}, retry_release=None if continuing else s.get("retry_release"))
    log.info("update: run %s is updating this Rouh to %s (%s)", run_id, rel["commit"][:12], by)
    return run_id


# --- the run's tools (`rouh/worker_mcp.py`, /internal/codeupdate) --------------------------------


def _pass(rel: dict, by: str) -> None:
    """One pass of the walk, for the run's update_step, off Rouh's event loop."""
    try:
        _apply(rel, by)
    finally:
        _run_lock.release()


async def _after(fut) -> None:
    with contextlib.suppress(Exception):
        fut.result()
    await tell()


def _short(text: str, most: int = 70) -> str:
    """A change's purpose cut at a word, for a line that names several."""
    text = str(text or "").strip()
    if len(text) <= most:
        return text
    return text[:most].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def progress(s: dict | None = None) -> dict:
    """Where the update is, for the run and the page: {"phase", "said", "next"}."""
    from . import code_evolution

    s = s if s is not None else state()
    run = s.get("run") or {}
    rel = run.get("release") or {}
    doc = code_evolution.ledger()
    rows = doc.get("changes", [])
    before = set((doc.get("session") or {}).get("before", []))
    came = [r for r in rows if r.get("status") in code_evolution.TAKEN and r["master"] not in before]
    waiting = [r for r in rows if r.get("status") not in code_evolution.TAKEN]
    first = next((r for r in waiting if r.get("status") != "depends"), waiting[0] if waiting else None)
    here = doc.get("through") or ""
    head = [f"Target: {label(rel.get('commit', ''), rel)}." if rel else "",
            f"This Rouh now has shared main through {here[:12]}." if here else "",
            f"Came in with this update: {len(came)}"
            + (" (" + "; ".join(_short(r["purpose"]) for r in came[-3:]) + ("; and more" if len(came) > 3 else "") + ")"
               if came else "") + ".",
            f"Not taken yet: {len(waiting)}." if waiting else ""]
    said = " ".join(x for x in head if x)
    busy = s.get("busy") if s.get("busy") and _busy_alive(s["busy"]) else None
    last = s.get("last") or {}
    if busy:
        return {"phase": "working", "said": f"Working: {busy.get('step') or 'starting'}. {said}",
                "next": "Wait with sleep 30, then call update_status again."}
    if s.get("pending"):
        p = s["pending"]
        named = next((r["purpose"] for r in rows if r["master"] == p.get("master_change")), "") or str(p.get("master_change", ""))[:12]
        return {"phase": "restarting",
                "said": f"The protected core has the change “{_short(named, 80)}” "
                        f"(commit {str(p.get('commit'))[:12]}): it is checking it, or Rouh is starting again on it. {said}",
                "next": "Wait with sleep 30, then call update_status again. Do not call update_step yet."}
    if _restarting(s):
        return {"phase": "restarting",
                "said": f"The last change is in place, and Rouh is starting again on it. {said}",
                "next": "Wait with sleep 30, then call update_status again. Do not call update_step yet."}
    if s.get("continue_update"):
        return {"phase": "ready", "said": f"The last change is in place and Rouh runs it. {said}",
                "next": "Call update_step once more: it brings in anything left, or says the update is finished."}
    if run.get("passes") and last and float(last.get("at") or 0) >= float(run.get("at") or 0):
        stop = last.get("stopped_at") or {}
        if last.get("ok"):
            phase = "finished"
        else:
            phase = "stopped"
        text = note(last)
        if stop and not last.get("evolution_failure"):
            text += f" It stopped at “{stop.get('purpose')}” ({str(stop.get('master'))[:8]}): {stop.get('reason')}"
        return {"phase": phase, "said": text + " " + said,
                "next": "The update is over. Call update_done with outcome "
                        + ("updated" if phase == "finished" else "stopped") + ", then end."}
    if not run.get("passes"):
        return {"phase": "ready", "said": "Nothing has been taken yet in this run. " + said,
                "next": "Call update_step to bring the release in."}
    if first is not None and first.get("reason"):
        said += f" The first change not taken: “{first['purpose']}”: {first['reason']}"
    return {"phase": "ready", "said": said, "next": "Call update_step."}


def _step_now(s: dict) -> str:
    """update_step: one pass started, or why not now."""
    run = s.get("run") or {}
    rel = run.get("release") or {}
    if not rel.get("commit"):
        raise Refused("This run has no release to update to.")
    if s.get("pending"):
        reconcile()
        s = state()
        if s.get("pending"):
            raise Refused("The protected core still has the last change (checking it, or Rouh is starting again on "
                          "it). Wait, and call update_status.")
    if _restarting(s):
        raise Refused("Rouh is starting again on the change it just took. Wait, and call update_status.")
    if run.get("passes") and not s.get("continue_update"):
        got = progress(s)
        if got["phase"] in ("finished", "stopped"):
            raise Refused("The update is over: " + got["said"])
    if not _run_lock.acquire(blocking=False):
        raise Refused("A step is already going. Wait, and call update_status.")
    _change(busy={"step": "starting", "since": time.time(), "start": THIS_START, "by": run.get("by") or ""},
            run={**run, "passes": int(run.get("passes") or 0) + 1, "step_at": time.time()})
    return "Started the next step. Wait with sleep 30, then call update_status."


async def finish_run(s: dict, args: dict) -> str:
    """update_done: the run's own account kept, and the result said in General with its link."""
    run = s.get("run") or {}
    outcome = str(args.get("outcome") or "").strip().lower()
    if outcome not in ("updated", "stopped", "failed"):
        raise Refused("Say the outcome: updated, stopped or failed.")
    said = str(args.get("said") or "").strip()[:1500]
    got = progress(s)
    _change(run={**run, "done": {"outcome": outcome, "said": said, "at": time.time(), "phase": got["phase"]}})
    last = s.get("last") or {}
    guessed = last.get("id") == f"run-ended-{run['id']}"
    if guessed and outcome == "updated":
        _change(retry_release=None, retry_at=None)
    if guessed or float(last.get("at") or 0) < float(run.get("at") or 0):
        # The run ended before the walk said anything, or Rouh only guessed that it had ended: what
        # it saw is the outcome.
        last = {"ok": outcome == "updated", "at": time.time(), "release": (run.get("release") or {}).get("commit"),
                "label": label((run.get("release") or {}).get("commit", ""), run.get("release")),
                "said": said or got["said"], "by": run.get("by") or "", "id": f"run-{run['id']}",
                "evolution_failure": outcome != "updated"}
    _change(last={**last, "run": run["id"], "told": False})
    await tell()
    return "Kept. Rouh says it in its Rouh updates chat, with a link to this run. You can end now."


async def act(job: str, action: str, args: dict) -> dict:
    """One tool call from a run, answered {"ok", "text"}. Never raises."""
    s = state()
    run = s.get("run") or {}
    if not job or run.get("id") != job:
        return {"ok": False, "update": False, "text": "This run is not updating Rouh, so these tools do nothing for it."}
    if action == "whoami":
        return {"ok": True, "update": True, "actions": ["status", "step", "done"],
                "text": f"The run updating this Rouh to {label((run.get('release') or {}).get('commit', ''), run.get('release'))}."}
    if run.get("done") and action != "status":
        done = run["done"]
        if action == "done" and done.get("by_rouh") and done.get("outcome") in ("updated", "stopped"):
            # Rouh wrote the finished update down a moment before its run said so (`check_run`).
            return {"ok": True, "text": "Kept. Rouh had already written this update down as "
                                        f"{done['outcome']}, and says it in its Rouh updates chat. You can end now."}
        if action == "done" and done.get("by_rouh"):
            # Rouh took this run for ended while it was still at work (`check_run`), and wrote the update
            # down as failed. Its own word replaces that guess (the stack test, 23 December 2026).
            try:
                return {"ok": True, "text": await finish_run(state(), args if isinstance(args, dict) else {})}
            except Refused as exc:
                return {"ok": False, "text": str(exc)}
        return {"ok": False, "text": "This update has already been said to be over."}
    if not run.get("done"):
        _change(run={**run, "tool_at": time.time()})
    args = args if isinstance(args, dict) else {}
    try:
        if action == "status":
            await asyncio.to_thread(reconcile)
            got = await asyncio.to_thread(progress)
            return {"ok": True, "text": got["said"] + " Next: " + got["next"], "phase": got["phase"]}
        if action == "step":
            text = await asyncio.to_thread(_step_now, state())
            run = state().get("run") or {}
            fut = asyncio.get_running_loop().run_in_executor(None, _pass, run["release"], run.get("by") or "a run")
            fut.add_done_callback(lambda f: asyncio.ensure_future(_after(f)))
            return {"ok": True, "text": text}
        if action == "done":
            return {"ok": True, "text": await finish_run(state(), args)}
    except Refused as exc:
        return {"ok": False, "text": str(exc)}
    except Exception as exc:  # noqa: BLE001 - said to the run, never raised into Rouh
        log.exception("update %s for run %s failed", action, job)
        return {"ok": False, "text": f"That did not work: {type(exc).__name__}: {str(exc)[:200]}"}
    return {"ok": False, "text": f"There is no action {action!r}."}


def ended_short(run_id: str) -> bool:
    """Whether this run was an update of Rouh that ended before every change was in: its report is
    then never headed "Done"."""
    run = state().get("run") or {}
    return bool(run_id) and run.get("id") == run_id and \
        (run.get("done") or {}).get("outcome") in ("stopped", "failed")


def check_run() -> str:
    """An update whose run is over without saying so is written down as stopped, with where it got to."""
    s = state()
    run = s.get("run") or {}
    if not run.get("id") or run.get("done") or run_going(s):
        return ""
    if s.get("busy") and _busy_alive(s["busy"]):
        return ""
    if _restarting(s):
        # Between a change going live and Rouh starting again on it nothing is busy, and the run only
        # waits: it is not over (the stack test, 26 November 2026: "update_done was not kept").
        return ""
    if s.get("pending"):
        # The finished whole is with the protected core, whose answer ends this update (`reconcile`), run or no run.
        return ""
    got = progress(s)
    word = run_word(run["id"]) or "gone"
    if got["phase"] in ("finished", "stopped"):
        # The walk is over and its record says how it went; only the run's own word is missing. That is
        # the outcome, not a failure to retry (the stack test on Arm, 8 December 2026: Rouh wrote "ended
        # before it finished" ten seconds before a finished update's run said update_done).
        outcome = "updated" if got["phase"] == "finished" else "stopped"
        _change(run={**run, "done": {"outcome": outcome, "said": got["said"], "at": time.time(),
                                     "phase": got["phase"], "by_rouh": True}},
                last={**(s.get("last") or {}), "run": run["id"]})
        log.info("update: its run %s ended (%s) without saying so, after the update was over (%s)",
                 run["id"], word, outcome)
        return ""
    said = (f"its run {run['id']} ended ({word}) before it finished. Where it got to: {got['said']}")
    rel = run.get("release") or {}
    cut = s.get("cut_off") or {}
    times = int(cut.get("times") or 0) + 1 if cut.get("release") == rel.get("commit") else 1
    cut_at = max(STARTED_AT, float(s.get("lost_at") or 0))
    if max(float(run.get("tool_at") or 0), float(run.get("at") or 0)) < cut_at and times <= RESUMES \
            and mode() == "ride" and not on_its_own():
        # Rouh was started again while it ran, or the protected core was while it had the whole (`reconcile`),
        # and it has not been heard from since: cut off, not failed,
        # so there is nothing to tell anybody. It goes on in a minute. Until 25 December 2026 this waited
        # half an hour and said the update had failed, so a laptop that sleeps often never got to the end.
        _change(run={**run, "done": {"outcome": "failed", "said": said, "at": time.time(), "phase": got["phase"],
                                     "by_rouh": True, "cut_off": True}},
                continue_update=None, retry_release=rel or None, retry_at=time.time() + RESUME_AFTER,
                cut_off={"release": rel.get("commit"), "times": times})
        log.warning("update: cut off by a restart (%d of %d), it goes on: %s", times, RESUMES, said)
        return said
    _change(run={**run, "done": {"outcome": "failed", "said": said, "at": time.time(), "phase": got["phase"],
                                 "by_rouh": True}},
            continue_update=None, retry_release=rel or None, retry_at=time.time() + 1800,
            last={"ok": False, "at": time.time(), "release": rel.get("commit"), "label": label(rel.get("commit", ""), rel),
                  "said": said, "by": run.get("by") or "", "kept": [], "id": f"run-ended-{run['id']}",
                  "evolution_failure": True, "run": run["id"], "told": False})
    log.warning("update: %s", said)
    return said


def _step(text: str) -> None:
    s = state().get("busy") or {}
    _change(busy={**s, "step": text, "start": THIS_START})
    log.info("update: %s", text)


def _fail(rel: dict, by: str, said: str) -> None:
    log.warning("update to %s did not happen: %s", str(rel.get("commit"))[:12], said)
    ident = "fail-" + hashlib.sha256((str(rel.get("commit")) + said).encode()).hexdigest()[:20]
    previous = state().get("last") or {}
    _change(busy=None, pending=None, continue_update=None,
            retry_release=rel, retry_at=time.time() + 1800,
            last={"ok": False, "at": time.time(), "release": rel.get("commit"), "label": label(rel.get("commit", ""), rel),
                  "said": said, "by": by, "kept": [], "id": ident, "evolution_failure": True,
                  "told": previous.get("id") == ident and previous.get("told", False)})


def _apply(rel: dict, by: str) -> None:
    """One pass through the released changes. An outcome is always written."""
    work = folder() / "work"
    try:
        folder().mkdir(parents=True, exist_ok=True)
        lock = open(folder() / ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        _fail(rel, by, f"another update holds its folder, or the folder cannot be written ({exc}).")
        return
    try:
        _apply_locked(rel, by, work)
    except Refused as exc:
        _fail(rel, by, str(exc))
    except Exception as exc:  # noqa: BLE001 - said in plain words, the details in the log
        log.exception("the update stumbled")
        _fail(rel, by, f"something went wrong while it was being prepared ({type(exc).__name__}: {str(exc)[:200]}).")
    finally:
        with contextlib.suppress(Exception):
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        with contextlib.suppress(Exception):
            if work.exists() and not state().get("pending"):
                shutil.rmtree(work)


def _apply_locked(rel: dict, by: str, work: Path) -> None:
    from . import code_evolution

    code_evolution.advance(rel, by, work)


def _plain_refusal(said: str) -> str:
    said = said.strip()
    if not said:
        return "the protected core did not say why."
    if "What failed:" in said:
        return "it did not pass its checks. What failed:" + said.split("What failed:", 1)[1][:600].rstrip()
    return said[:600]


def _done(pending: dict, point: dict) -> None:
    if pending.get("master_change"):
        from . import code_evolution

        code_evolution.finish(pending, point)
        return
    code = code_dir()
    with contextlib.suppress(Exception):
        _git("update-ref", "refs/rouh/release", pending["local_release"], cwd=code)
    _change(busy=None, pending=None,
            last={"ok": True, "at": time.time(), "release": pending["release"], "label": pending["label"],
                  "from_label": pending.get("from_label") or "", "kept": pending.get("kept") or [],
                  "own": pending.get("own") or 0, "by": pending.get("by") or "", "point": (point or {}).get("n"),
                  "id": f"ok-{pending['commit'][:12]}", "told": False})


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read(MOST + 1)
    except (urllib.error.URLError, OSError) as e:
        raise Refused(f"the release could not be downloaded ({getattr(e, 'reason', e)}).") from None
    if len(data) > MOST:
        raise Refused("the release is larger than an update takes.")
    return data


def _unpack(data: bytes, into: Path, commit: str) -> None:
    """As rouh-code-install: GitHub's tarball of one commit, which must say it is that commit; its top
    folder taken off; nothing outside `into`, no links out."""
    try:
        tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
    except tarfile.TarError:
        raise Refused("the download is not a release of Rouh.") from None
    with tar:
        said = (tar.pax_headers or {}).get("comment", "")
        if said != commit:
            raise Refused(f"the download is not commit {commit[:12]} (it says {said[:12] or 'nothing'}).")
        members = []
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            rel = parts[1]
            if rel.startswith("/") or ".." in rel.split("/"):
                raise Refused(f"the download holds a path that climbs out ({rel[:80]}).")
            if m.issym() or m.islnk():
                target = os.path.normpath(os.path.join(os.path.dirname(rel), m.linkname))
                if m.linkname.startswith("/") or target.startswith(".."):
                    raise Refused(f"the download holds a link that points out ({rel[:80]}).")
            elif not (m.isfile() or m.isdir()):
                continue
            m.name = rel
            members.append(m)
        tar.extractall(into, members=members, filter="tar")


def _genes_of(work: Path, local: str, head: str, path: str) -> list[str]:
    """The genes of this Rouh's own commits that changed `path`, by their Gene: lines; else what the
    gene map says owns it; else "a change of this Rouh's own"."""
    r = _git("log", "--no-merges", "--format=%(trailers:key=Gene,valueonly,separator=%x1f)", f"{local}..{head}",
             "--", path, cwd=work)
    genes = []
    for line in r.stdout.splitlines():
        for g in line.split("\x1f"):
            g = g.strip()
            if g and g not in genes:
                genes.append(g)
    if genes:
        return [f"the gene {g}" for g in genes[:4]]
    with contextlib.suppress(Exception):
        from .genes import owners

        found = owners.owners_of(path)
        if found:
            return [f"a change of its own to the gene {x}" for x in list(found)[:2]]
    return ["a change of its own"]


def _libraries(work: Path) -> None:
    tool = Path(os.environ.get("ROUH_GUARD_BIN", "/opt/rouh-guard/bin")) / "rouh-code-install"
    if not tool.is_file():
        raise Refused("the release needs libraries, and this Rouh's protected core cannot add them.")
    r = subprocess.run(["python3", "-I", str(tool), "--extra-only", str(work)], capture_output=True, text=True,
                       timeout=1800)
    if r.returncode:
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Refused("the libraries the release needs could not be added"
                      + (f": {said[-1][:300]}" if said else "."))


def _backup(code: Path, database_changes: bool) -> dict:
    """The whole of /code as a git bundle, and the newest nightly copy of the database kept aside,
    each in code-update/backups, the newest few kept."""
    keep = folder() / "backups"
    keep.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + f"-{time.time_ns() % 1000000:06d}"
    bundle = keep / f"code-{stamp}.bundle"
    _git("bundle", "create", "-q", str(bundle), "--all", cwd=code, check=True)
    out = {"code": str(bundle), "database": "", "database_at": None}
    from .management.commands.export_rouh import newest_nightly

    nightly = newest_nightly()
    age = time.time() - os.path.getmtime(nightly) if nightly else None
    if database_changes and (age is None or age > COPY_AT_MOST):
        bundle.unlink(missing_ok=True)
        raise Refused("the release changes the database, and its newest copy is "
                      + ("missing" if age is None else f"{int(age // 3600)} hours old")
                      + ". It waits for tonight's copy rather than change the database without a fresh one.")
    if nightly:
        copy = keep / f"database-{stamp}.dump"
        shutil.copyfile(nightly, copy)
        os.chmod(copy, 0o600)
        out.update(database=str(copy), database_at=os.path.getmtime(nightly))
    for prefix in ("code-", "database-"):
        old = sorted(p for p in keep.iterdir() if p.name.startswith(prefix))
        for p in old[:-KEEP_BACKUPS]:
            p.unlink(missing_ok=True)
    return out


# --- after a restart -----------------------------------------------------------------------------


def reconcile() -> None:
    """What the protected core did with an update this Rouh handed it before it started again."""
    from . import code_evolution

    code_evolution.reconcile_ledger()
    s = state()
    p = s.get("pending")
    if not p:
        if s.get("busy") and not _busy_alive(s["busy"]):
            _change(busy=None)
        return
    if s.get("busy") and _busy_alive(s["busy"]):
        return
    from . import guardface

    try:
        st = guardface.ask("status")
    except (guardface.Refused, guardface.Unavailable):
        if time.time() - float(p.get("at") or 0) > PENDING_MOST:
            _fail({"commit": p["release"]}, p.get("by") or "", "the protected core never answered about it.")
        return
    cur = ((st.get("code") or {}).get("point") or {})
    if cur.get("commit") == p["commit"]:
        _done(p, cur)
        return
    for ev in st.get("events") or []:
        if ev.get("commit") == p["commit"] and ev.get("what") in ("refused", "waiting"):
            _fail({"commit": p["release"], "released_at": ""}, p.get("by") or "", _plain_refusal(str(ev.get("said") or "")))
            return
    if p["commit"][:12] in str(st.get("busy") or ""):
        return
    if not st.get("busy") and time.time() - float(p.get("at") or 0) > LOST_AFTER:
        # The protected core answers, is checking nothing, and neither took nor refused this change:
        # its check was cut off (Restart Rouh, or the Mac slept, while it ran). The walk goes on and
        # proposes it again, rather than waiting hours for an answer that will never come.
        log.warning("update: the protected core lost the check of %s; it is proposed again", p["commit"][:12])
        _change(pending=None, busy=None, lost_at=time.time())
        return
    if time.time() - float(p.get("at") or 0) > PENDING_MOST:
        _fail({"commit": p["release"]}, p.get("by") or "",
              "the protected core never made it live, and did not say why. Meta, Changes lists what it did.")


def note(last: dict) -> str:
    """The line said in General about the last update."""
    if last.get("screen"):
        return "Rouh's update: " + str(last["said"])
    if last.get("evolution_failure"):
        return ("Rouh could not finish this update: " + str(last.get("said") or "the check could not finish").rstrip(". ")
                + ". Anatomy, Meta, Changes shows what came in and what is waiting. It will be tried again.")
    if "waiting" in last:
        text = "Rouh's update: " + last["said"]
        for status, label in (("copied", "Copied exactly"), ("adapted", "Adapted for this Rouh")):
            purposes = [r["purpose"] for r in last.get("came_in", []) if r["status"] == status]
            if purposes:
                text += " " + label + ": " + "; ".join(purposes[:5])
                if len(purposes) > 5:
                    text += f"; and {len(purposes) - 5} more"
                text += "."
        own = last.get("aside") or []
        if own:
            text += (" Set aside for now, because it and the release change the same places: " + "; ".join(f"“{p}”" for p in own[:5])
                     + ". Nothing it kept is lost, and Rouh puts it back by itself.")
        stop = last.get("stopped_at") or {}
        if stop:
            others = max(0, len(last["waiting"]) - 1)
            text += f" It stopped at “{stop.get('purpose')}”: {str(stop.get('reason') or 'it could not be taken').rstrip('.')}."
            if others:
                text += (f" The other {others} change{'s' if others != 1 else ''} wait{'' if others != 1 else 's'} with it,"
                         " because a release comes in whole or not at all.")
            text += " This Rouh runs on, whole, on the version it had."
        else:
            for row in last["waiting"]:
                text += (" Urgent security update" if row.get("urgent") else " Waiting") + ": " + row["purpose"] + ": " + row["reason"] + "."
        return text + " Anatomy, Meta, Changes has the full record. Waiting changes are tried again."
    if last.get("ok"):
        text = f"Rouh updated itself to {last.get('label') or 'the newest release'}"
        if last.get("from_label"):
            text += f", from {last['from_label']}"
        text += "."
        own = int(last.get("own") or 0)
        if own:
            text += f" Your Rouh's own {own} change{'s' if own != 1 else ''} came along."
        for k in last.get("kept") or []:
            who = " and ".join(k.get("genes") or ["a change of its own"])
            text += (f" {who[:1].upper()}{who[1:]} stayed as it was in {k['file']}: the new release changed the "
                     "same lines, so that file kept your version and did not take the release's.")
        return text + " Anatomy, Meta, Changes has an undo point for it."
    said = str(last.get("said") or "").strip()
    if said and not said.endswith((".", "!", "?")):
        said += "."
    return f"Rouh did not update itself to {last.get('label') or 'the newest release'}: {said} Nothing was changed."


_say = None


def wire(say) -> None:
    """How a line reaches General (`runtime._say_in_chat`), given at start."""
    global _say
    _say = say


async def _say_in_updates(text: str) -> None:
    """One line in the standing chat for Rouh's own updates: it was General until 17 December 2026."""
    from . import conversations

    if _say is not None:
        with contextlib.suppress(Exception):
            chat = await asyncio.to_thread(conversations.standing, "updates", "\N{CLOCKWISE DOWNWARDS AND UPWARDS OPEN CIRCLE ARROWS} Rouh updates")
            await _say(chat, text)


async def tell() -> None:
    """Say the last update's outcome in General once, and as a notice when it did not happen."""
    s = state()
    last = s.get("last") or {}
    if not last or last.get("told"):
        return
    run = s.get("run") or {}
    if run.get("id") and not run.get("done") and float(last.get("at") or 0) >= float(run.get("at") or 0):
        # The walk ended inside a run: the run says how it went (update_done), and the note follows
        # it once, with its link; a run that never says is written down by check_run.
        return
    from . import notices, rescuepage

    if last.get("ok"):
        # Done means that a browser opened the screen on it, not that the server answers (Petar, 26 December
        # 2026). The protected core looks within a minute or two; the word waits for it, half an hour at most.
        seen = await asyncio.to_thread(rescuepage.screen)
        if seen.get("looking") and time.time() - float(last.get("at") or 0) < 1800:
            return
        if float(seen.get("went_back") or 0) > float(last.get("at") or 0):
            # The notice of it is the protected core's own (rouh/codechanges.py); here it is said once more, in the chat.
            last = {**last, "ok": False, "screen": True, "noticed": True, "said": "The new version came in, but its screen did not open, so Rouh went "
                    "back to the version before. Nothing of yours was lost."}
        elif seen.get("failed"):
            last = {**last, "ok": False, "screen": True, "said": "The new version came in, but its screen does not open. "
                    "What can be done is on the recovery page, /recover on this Rouh's address."}
    text = note(last)
    if not last.get("ok"):
        # Rouh's makers are told at once, where this Rouh tells them, and the owner reads what they can do.
        from . import update_report

        with contextlib.suppress(Exception):
            text = f"{text} {await asyncio.to_thread(update_report.owner_line)}".rstrip()
    if last.get("run"):
        text += f" [The update's run, step by step]({run_url(last['run'])})."
    await _say_in_updates(text)
    if not last.get("ok") and not last.get("noticed"):
        with contextlib.suppress(Exception):
            await notices.notify(title="Rouh did not update itself", body=text[:900],
                                 link=f"/run/{last['run']}" if last.get("run") else ROUTE,
                                 link_label="The update's run" if last.get("run") else "Changes",
                                 kind="rouh", key=f"code-update-{last.get('id')}")
    _change(last={**last, "told": True})


# --- the ride along ------------------------------------------------------------------------------


def quiet() -> str:
    """Why now is not a quiet moment, or ""."""
    from . import answers_now

    if answers_now.in_progress():
        return "an answer is in progress"
    if answers_now.holding():
        return "a restart is waiting"
    with contextlib.suppress(Exception):
        from .runtime import Turns

        if Turns.anything_running():
            return "a turn is in progress"
    with contextlib.suppress(Exception):
        from . import runs

        now = time.time()
        for row in runs._live_runs(now):
            if row.ended_at is None and runs.status_of(row) in ("running", "starting") and \
                    now - float(row.updated_at or row.started_at or 0) < RUN_STALE:
                return "a run is going"
    return ""


#: What a look says when a release is due and only a quiet moment is missing, before what is going on.
BUSY = "waiting for a quiet moment: "


async def quiet_soon(most: float, every: float = 60.0) -> None:
    """Until this Rouh is quiet, `most` seconds at most. A release that is due was looked at again only
    half an hour later, so the more a Rouh was used, the more of those looks found it busy and the
    later it was updated (25 December 2026)."""
    end = time.monotonic() + most
    await asyncio.sleep(min(every, most, 5.0))
    while quiet() and time.monotonic() < end:
        await asyncio.sleep(max(0.0, min(every, end - time.monotonic())))


async def ride_once() -> str:
    """One look of the ride along; what it did, as a few words, kept for the page."""
    said = await _ride_once()
    _change(ride={"at": time.time(), "said": said})
    return said


def _commit(release) -> str:
    return str(release.get("commit") or "") if isinstance(release, dict) else str(release or "")


def screen_hold() -> str:
    """The releases Rouh went back from, because its screen did not open on them or the owner chose to, are
    not taken again by themselves: the same release would break it again, every day. Returns why the newest one
    waits, or "". The next release goes in as ever, and the owner's own Update now takes any."""
    from . import rescuepage

    seen = rescuepage.screen()
    went = float(seen.get("went_back") or 0)
    s = state()
    if not went:
        # No answer from the protected core is no news; an answer without it means that Rouh moved on.
        if seen and s.get("screen_hold"):
            _change(screen_hold=None)
        return ""
    hold = s.get("screen_hold") or {}
    if hold.get("at") != went:
        left = {_commit(seen.get("left")), _commit((s.get("run") or {}).get("release")), _commit((s.get("last") or {}).get("release"))} - {""}
        hold = {"at": went, "releases": sorted(left)}
        _change(screen_hold=hold, continue_update=None, retry_release=None)
    try:
        rel = newest()
    except Refused:
        return "no release"
    return "the newest release did not work here, so the next one is waited for" if _commit(rel) in hold["releases"] else ""


def repair_waiting() -> dict | None:
    """{"commit", "number", "repair"} when a release this Rouh does not have yet says that it is a repair; the
    commit is the newest release's, which holds it."""
    from . import code_evolution

    try:
        rel = newest()
    except Refused:
        return None
    here = base().get("release") or ""
    doc = code_evolution.ledger()
    have = {current(c) for c in (here, doc.get("through"), doc.get("installed")) if c}
    for row in [rel, *(rel.get("recent") or [])]:
        if current(row.get("commit")) in have:
            return None
        if row.get("repair"):
            return {"commit": rel["commit"], "number": rel.get("number") or "", "repair": row["repair"]}
    return None


def newer_step(mends: dict) -> str:
    """Before a repair is taken on a Rouh whose update stopped: the protected core is asked to bring the release's
    update step now, not at its next look some hours on, for the repair may be of the updater itself. Once a
    release; what it says when Rouh starts again on it, else ""."""
    from . import code_evolution, guardface

    kept = state().get("repair") or {}
    if kept.get("stepped") == mends["commit"] or not code_evolution.shown().get("stuck"):
        return ""
    _change(repair={**kept, "stepped": mends["commit"]})
    try:
        got = guardface.ask("update_step", timeout=1800)
    except (guardface.Refused, guardface.Unavailable) as exc:
        log.info("the protected core did not bring the release's update step: %s", exc)
        return ""
    return "Rouh starts again on the release's update step" if got.get("what") == "taken" else ""


async def tell_repair(mends: dict) -> None:
    """A repair waits for the owner's own press, by their choice of how releases come: said once."""
    if (state().get("repair") or {}).get("told") == mends["commit"]:
        return
    from . import notices

    await notices.notify(title="A repair for Rouh is ready", body=f"{mends['repair'].rstrip('.')}. Releases come here only when you "
                         "press, so it waits for you: Update to the newest Rouh.", link=ROUTE, link_label="Changes",
                         kind="rouh", key=f"code-repair-{mends['commit'][:12]}")
    _change(repair={**(state().get("repair") or {}), "told": mends["commit"]})


async def _ride_once() -> str:
    from . import rescuepage

    await asyncio.to_thread(reconcile)
    await asyncio.to_thread(check_run)
    await tell()
    await rescuepage.tell_once()
    s = state()
    if run_going(s):
        # The run drives the walk, one step a call; nothing here takes a change out of its sight.
        return "a run is updating"
    held = await asyncio.to_thread(screen_hold)
    if held:
        return held
    s = state()
    # A walk that really stopped is not left for anybody to unstick (10 December 2026).
    unstuck_said = await asyncio.to_thread(auto_unstuck)
    if unstuck_said:
        return unstuck_said
    if not s.get("continue_update") and not s.get("pending") and mode() != "own" and not on_its_own() and _guard() \
            and not (_core().get("unstuck") or {}).get("going") and not quiet():
        # What Unstuck left out of its own goes back where its code now is, on the release it brought.
        from . import code_evolution, guardface

        with contextlib.suppress(guardface.Refused, guardface.Unavailable, Refused):
            back = await asyncio.to_thread(code_evolution.put_back_own)
            if back:
                return back
            back = await asyncio.to_thread(code_evolution.give_back)
            if back:
                await _say_in_updates(back)
                return back
    continuation = s.get("continue_update")
    retry = s.get("retry_release") if time.time() >= float(s.get("retry_at") or 0) else None
    if continuation or retry:
        urgent = any(r.get("urgent") for r in (s.get("last") or {}).get("waiting", []))
        if continuation or (urgent and mode() != "own" and not on_its_own()) or (mode() == "ride" and not on_its_own()):
            if continuation and _restarting(s):
                return "waiting for Rouh to start again on the change it took"
            if (_core().get("unstuck") or {}).get("going"):
                return "Unstuck is bringing this Rouh to the newest release"
            if not s.get("pending") and not quiet():
                rel = continuation["release"] if continuation else retry
                # The newest release, not the one first tried hours ago: several come out in a day, and an
                # update that was cut off has taken nothing, so nothing holds it to the older one.
                with contextlib.suppress(Refused):
                    rel = await asyncio.to_thread(newest) or rel
                by = continuation.get("by", "riding along") if continuation else "retrying a waiting change"
                try:
                    await start_run(rel, by, continuing=bool(continuation))
                except Refused as exc:
                    _change(retry_at=time.time() + 1800)
                    return f"refused: {exc}"
                return "started a run to continue the update"
    if on_its_own() or not _guard():
        return "not riding"
    mends = await asyncio.to_thread(repair_waiting)
    if mode() != "ride":
        if mends:
            await tell_repair(mends)
        return "not riding"
    s = state()
    if time.time() - float(s.get("auto_at") or 0) < DAY and \
            (not mends or (s.get("repair") or {}).get("tried") == mends["commit"]):
        return "already today"
    try:
        rel = await asyncio.to_thread(newest)
    except Refused:
        return "no release"
    b = await asyncio.to_thread(base)
    from . import code_evolution

    try:
        await asyncio.to_thread(code_evolution.observe, rel, b)
    except Refused as exc:
        _change(check_error=str(exc))
        return "waiting: " + str(exc)
    if why_not(b, rel, s):
        return "nothing to take"
    busy = quiet()
    if busy:
        log.info("a newer Rouh is waiting for a quiet moment (%s)", busy)
        return BUSY + busy
    if mends:
        stepped = await asyncio.to_thread(newer_step, mends)
        if stepped:
            return stepped
        s = state()
    _change(auto_at=time.time(), **({"repair": {**(s.get("repair") or {}), "tried": mends["commit"]}} if mends else {}))
    try:
        await update(None, by="riding along")
    except Refused as exc:
        return f"refused: {exc}"
    return "started"


class Watch:
    """The ride along, the Creator Rouh's releases, and the note after a restart."""

    def __init__(self, every: float = EVERY) -> None:
        self.every = every
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._loop(), name="code_update")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self.task
            self.task = None

    async def _loop(self) -> None:
        await asyncio.sleep(20)
        while True:
            said = ""
            try:
                if _guard():
                    await asyncio.to_thread(_say_mode)
                    said = await ride_once()
                if makes_releases():
                    from . import code_release

                    await asyncio.to_thread(code_release.once)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad look never stops the next
                log.exception("the look for a newer Rouh stumbled; continuing")
            every = self.every
            if makes_releases():
                from . import code_release

                every = min(every, code_release.LOOK_EVERY)
            s = state()
            out = (s.get("pending") or s.get("continue_update") or ((s.get("run") or {}).get("id") and not s["run"].get("done"))
                   or ((s.get("run") or {}).get("done") or {}).get("cut_off")
                   or (s.get("last") or {}).get("told") is False)      # said once its screen has opened (`tell`)
            if not out and said.startswith(BUSY):
                await quiet_soon(every)
                continue
            # While an update's run is out, a minute at most: a run that died is written down as stopped soon.
            await asyncio.sleep(min(every, 60) if out else every)
