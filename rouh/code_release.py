"""Released changes of shared rouh-core main (rouh-land/rouh-core: rouh/github_org.py), after the early-test Rouhs' 10 minutes with them.

Task 140, steps 140-18 and 140-19 (11 November 2026). The source is shared main, including changes
published by collaborators. A release boundary has passed master's checks and has run on an
authorised early-test Rouh for at least ``LIVE_FOR`` (10 minutes) with nothing put back. Initially there is one
early tester; authorised collaborators can join without changing the source branch. Local private
commits are never released: candidate() requires membership on shared main. This module moves rouh.land's
pointer (``POST /mac/code/release``) forward, at most once every ``EVERY``; nobody approves each release
(Petar, 11 November 2026). Every Rouh reads the pointer (``rouh/code_update.py``).

How a release is chosen (``candidate``):

* **Seen running.** Every look (``code_update.Watch``, every half hour) writes down the commit
  the protected core says runs now (``seen.jsonl`` in ``code-release/`` in the data folder).
* **An undo point of a change** (``kind`` "change"), whose checks passed (the frozen security
  checks and Rouh's own, `guard/rouh_guard/checks.py`), that the doctor never put back.
* **10 minutes.** It went live at least ``LIVE_FOR`` ago (24 hours until 18 November 2026, 12 hours
  until Petar, 19 November 2026: "make this cycle 10 min, not 12h. we are currently in active
  development"), and every commit seen running since then
  contains it: nothing put it back, by the doctor or by a press of Put back. The looks must
  cover that time, with no gap longer than ``GAP``: time this Rouh was not running is not time
  it ran. The Creator Rouh looks every ``LOOK_EVERY`` so a release comes about ``LIVE_FOR`` after
  the change went live.
* **Master checked.** Tests on main at GitHub succeeded for this exact commit, including both
  container platforms. An unavailable or unsuccessful result keeps it waiting.
* **Public.** It is on rouh-core's main, as the protected core keeps it fetched into /code
  (``refs/upstream/heads/main``), so every Rouh can download it.
* **Forward only.** It contains the release before it.

**The urgent track** (30 December 2026, ``urgent``, `urgent_release`) is the other way a release is made: the
release before it with only a repair on it, so what waits on main holds up no repair. It skips the 10 minutes
here and everything not released yet, and none of the tests, the signature or anybody's undo point.

The newest such point is the release. Its notes are the subjects of the commits since the release
before, in plain words with the task numbers taken off (``notes``).

The request is signed with this Rouh's daily key, as its relay requests are (`relay._signed_post`),
and rouh.land takes it only from a Rouh whose registry id it lists as a release maker.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import logging
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

from . import github_org, urgent_release

log = logging.getLogger("rouh.code_release")

#: How long a checked change on shared main must run on an authorised early-test Rouh: the one
#: setting for the release wait. 10 minutes since Petar, 19 November 2026 ("make this cycle 10 min,
#: not 12h"); it was 24 hours, then 12 from 18 November. rouh.land's own floor (``RELEASE_WAIT``
#: there) is set a little under it, so this one decides. Raise it here, or with the variable.
LIVE_FOR = float(os.environ.get("ROUH_RELEASE_LIVE_FOR", str(10 * 60)))
#: The longest gap between two looks that still counts as running throughout.
GAP = float(os.environ.get("ROUH_RELEASE_GAP", str(3 * 3600)))
#: At most one publish in this long: the release wait itself, so the cycle is the wait.
EVERY = float(os.environ.get("ROUH_RELEASE_EVERY", str(LIVE_FOR)))
#: How often the Creator Rouh looks (``code_update.Watch``): often enough to cover the wait.
LOOK_EVERY = max(60.0, min(1800.0, LIVE_FOR / 2))
UPSTREAM = "refs/upstream/heads/main"
KEEP_SEEN = 10 * 86400
MOST_NOTES = 12
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "Rouh releases"}


def waited(seconds: float | None = None) -> str:
    """The release wait in words: "10 minutes", "12 hours", "1 hour"."""
    secs = LIVE_FOR if seconds is None else seconds
    if secs >= 3600 and secs % 3600 == 0:
        n, unit = int(secs // 3600), "hour"
    elif secs >= 60:
        n, unit = round(secs / 60), "minute"
    else:
        n, unit = round(secs), "second"
    return f"{n} {unit}" + ("" if n == 1 else "s")


def folder() -> Path:
    from .config import config

    return Path(os.environ.get("ROUH_CODE_RELEASE_DIR") or os.path.join(config.data_dir, "code-release"))


def _code() -> Path:
    from .code_update import code_dir

    return code_dir()


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(_code()), capture_output=True, text=True,
                          timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def _contains(newer: str, older: str) -> bool:
    """Whether commit `newer` has `older` in its history (or is it)."""
    return bool(newer and older) and _git("merge-base", "--is-ancestor", older, newer).returncode == 0


def _state() -> dict:
    try:
        got = json.loads((folder() / "state.json").read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(**fields) -> dict:
    s = {**_state(), **fields}
    folder().mkdir(parents=True, exist_ok=True)
    tmp = folder() / "state.tmp"
    tmp.write_text(json.dumps(s, indent=1, ensure_ascii=False))
    tmp.replace(folder() / "state.json")
    return s


# --- seen running --------------------------------------------------------------------------------


def seen() -> list[dict]:
    rows = []
    with contextlib.suppress(OSError):
        for line in (folder() / "seen.jsonl").read_text().splitlines():
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict) and row.get("commit"):
                    rows.append(row)
    return rows


def observe(commit: str, now: float | None = None) -> None:
    """Write down that `commit` runs now; the log is kept for ten days."""
    now = now or time.time()
    rows = [r for r in seen() if now - float(r.get("at") or 0) < KEEP_SEEN]
    rows.append({"at": round(now), "commit": commit})
    folder().mkdir(parents=True, exist_ok=True)
    tmp = folder() / "seen.tmp"
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
    tmp.replace(folder() / "seen.jsonl")


def ran_throughout(commit: str, since: float, now: float, looks: list[dict]) -> str:
    """"" when every look from `since` to `now` saw code containing `commit`, with no gap longer
    than GAP; else why not, in a few words."""
    after = sorted((r for r in looks if float(r["at"]) >= since), key=lambda r: float(r["at"]))
    if not after:
        return "not seen running since it went live"
    times = [since] + [float(r["at"]) for r in after] + [now]
    if max(b - a for a, b in zip(times, times[1:])) > GAP:
        return f"not seen running for part of the {waited()}"
    for r in after:
        if r["commit"] != commit and not _contains(r["commit"], commit):
            return f"put back at {dt.datetime.fromtimestamp(float(r['at']), dt.timezone.utc):%d %b %H:%M} UTC"
    return ""


# --- the choice ----------------------------------------------------------------------------------


#: The key Tests on main signs "this commit of main passed" with (deploy/container/mac_release.py,
#: `make_code_pass`; the secret ROUH_MAC_STACK_SIGNING_KEY at GitHub), as guard/bin/rouh-code-install
#: holds it for a first start.
PASS_KEYS = {"rouh-mac-stack-1": "XyU09FKab+ZrKEvIfHSaYvnLF3F8FSOnIdX8frWCjiA="}


def passed_on_site_commit() -> str:
    """The commit rouh.land's signed record names as the newest of main that passed Tests on main, or ""."""
    from . import code_update

    with contextlib.suppress(Exception):
        commit = str(code_update._get_json(f"{code_update.site()}/mac/code/newest.json").get("commit") or "")
        if commit and passed_on_site(commit):
            return commit
    return ""


def passed_on_site(commit: str) -> bool:
    """Whether rouh.land's signed record of the newest commit of main that passed Tests on main
    (/mac/code/newest.json, the one a new install starts from) names this very commit.

    Read first because it needs no GitHub: the Creator Rouh's unsigned reads of GitHub's API share
    one address's 60 an hour with every run on the machine, and from 29 November to 1 December 2026
    each look said "master's check result could not be read (HTTPError)", so nothing was released
    even once main passed. Only the newest passed commit is named there; an older one is still
    asked of GitHub."""
    import base64

    from . import code_update

    try:
        got = code_update._get_json(f"{code_update.site()}/mac/code/newest.json")
        env = got.get("record")
        raw = PASS_KEYS.get(str((env or {}).get("key")))
        if got.get("commit") != commit or not raw or env.get("format") != 1:
            return False
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(base64.b64decode(raw)).verify(
            base64.b64decode(env["signature"]), str(env["payload"]).encode())
        r = json.loads(env["payload"])
    except Exception:  # noqa: BLE001 - not read, not signed, or not this commit: GitHub is asked
        return False
    return r.get("kind") == "rouh-code-pass" and r.get("branch") == "main" and r.get("commit") == commit


def master_checked(commit: str) -> tuple[bool, str]:
    """The exact source boundary passed all of master's checks, not just a tester's checks.

    Tests on main publishes only after its quick, protected-core and two-platform stack jobs
    pass. A later green commit does not bless an earlier broken one. This public read needs no
    person's GitHub credential; a failed read keeps the release waiting.
    """
    if passed_on_site(commit) or commit in set(_state().get("main_checks", {}).get("passed") or []):
        return True, ""
    query = urllib.parse.urlencode({"head_sha": commit, "status": "success", "per_page": 10})
    url = MAIN_RUNS + query
    try:
        doc = github_org.read_json(url, headers=GITHUB_HEADERS, most=2 * 1024 * 1024)
        if any(r.get("head_sha") == commit and r.get("head_branch") == "main"
               and r.get("event") in ("push", "workflow_dispatch") and r.get("conclusion") == "success"
               for r in doc.get("workflow_runs", [])):
            return True, ""
        return False, f"{commit[:12]} has not passed master's Tests on main"
    except Exception as exc:  # noqa: BLE001 - said in words
        return False, "master's check result could not be read: " + unread_why(exc)


# --- what Tests on main said, read once a look (21 December 2026) ---------------------------------
#
# From 16 to 21 December 2026 no release was made, and every look said only "master's check result
# could not be read (HTTPError)". Two things were behind it. Tests on main had failed on every change
# since the release (a stack check that a change to the Trials page broke), and the look asked GitHub
# once for every change waiting since the release: with more than a hundred waiting, the 60 unsigned
# reads an hour GitHub gives this machine's address were gone in the first minutes of every hour, so
# the look never even said the tests were failing. Now one look reads Tests on main once (two reads
# at most), keeps every commit that passed (a pass never stops being one), says why it could not read
# in words, and a release held back for more than a day is said by the morning's watch (`held_back`,
# `job_watch`).

MAIN_RUNS = (os.environ.get("ROUH_RELEASE_MAIN_RUNS")
             or "https://api.github.com/repos/{org}/rouh-core/actions/workflows/main-tests.yml/runs?")
#: Tests on main are read again no sooner than this.
READ_EVERY = 5 * 60
#: The passing runs alone are read again no sooner than this (a pass older than the newest 100 runs).
READ_PASSES_EVERY = 3600
#: How many passed commits are kept.
KEEP_PASSES = 400
#: A change on main left without a release for longer than this is said by the morning's watch.
HELD_FOR = float(os.environ.get("ROUH_RELEASE_HELD_FOR", str(24 * 3600)))


def unread_why(exc: BaseException) -> str:
    """Why GitHub could not be read, in words a person reads."""
    code = getattr(exc, "code", None)
    headers = getattr(exc, "headers", None)
    left = headers.get("x-ratelimit-remaining") if headers is not None else None
    if code == 429 or (code == 403 and left == "0"):
        return "GitHub's limit of 60 reads an hour from this machine's address was used up"
    if code:
        return f"GitHub refused to answer (it said {code})"
    return "GitHub did not answer"


def _runs(**query) -> list[dict]:
    q = urllib.parse.urlencode({"branch": "main", **query})
    doc = github_org.read_json(MAIN_RUNS + q, headers=GITHUB_HEADERS, most=4 * 1024 * 1024)
    return [r for r in doc.get("workflow_runs") or [] if isinstance(r, dict) and r.get("head_branch") == "main"
            and r.get("event") in ("push", "workflow_dispatch")]


def main_checks(now: float | None = None, *, read: bool = True) -> dict:
    """What Tests on main said, kept in the state: {"passed": [commits], "newest": {"commit", "status",
    "conclusion", "at"}, "last_pass_at", "read_at", "error"}. Read from GitHub at most every
    ``READ_EVERY``, in one read (and the passing runs alone at most hourly); when GitHub cannot be read
    the kept answer stands, with why it could not be read."""
    now = now or time.time()
    kept = dict(_state().get("main_checks") or {})
    if not read or now - float(kept.get("read_at") or 0) < READ_EVERY:
        return kept
    passed = list(kept.get("passed") or [])
    try:
        runs = _runs(per_page=100)
        got = [r for r in runs if r.get("conclusion") == "success"]
        if not got and now - float(kept.get("passes_read_at") or 0) >= READ_PASSES_EVERY:
            got = _runs(status="success", per_page=100)
            kept["passes_read_at"] = now
        for r in sorted(got, key=lambda r: str(r.get("created_at") or "")):
            sha = str(r.get("head_sha") or "")
            if sha and sha not in passed:
                passed.append(sha)
            kept["last_pass_at"] = max(str(kept.get("last_pass_at") or ""), str(r.get("created_at") or ""))
        top = runs[0] if runs else {}
        kept.update(passed=passed[-KEEP_PASSES:], read_at=now, error="",
                    newest={"commit": str(top.get("head_sha") or ""), "status": str(top.get("status") or ""),
                            "conclusion": str(top.get("conclusion") or ""), "at": str(top.get("created_at") or "")})
    except Exception as exc:  # noqa: BLE001 - the kept answer stands, and why is said
        log.info("Tests on main could not be read: %s", exc)
        kept.update(read_at=now, error=unread_why(exc))
    _save(main_checks=kept)
    return kept


def _day(stamp: str) -> str:
    try:
        d = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%B %Y')}"


def not_passed_why(commit: str, checks: dict) -> str:
    """Why `commit` is not released for want of a pass, in words."""
    if checks.get("error"):
        return f"master's check result could not be read: {checks['error']}"
    newest = checks.get("newest") or {}
    since = _day(str(checks.get("last_pass_at") or ""))
    if newest.get("conclusion") in ("failure", "timed_out", "startup_failure") or (
            newest.get("status") == "completed" and newest.get("conclusion") != "success"):
        return (f"{commit[:12]} has not passed master's Tests on main, which have failed on every change"
                + (f" since {since}" if since else "") + f" (the newest, {str(newest.get('commit'))[:12]}, too)")
    if newest.get("status") and newest.get("status") != "completed":
        return f"{commit[:12]} has not passed master's Tests on main; they are running on {str(newest.get('commit'))[:12]} now"
    return f"{commit[:12]} has not passed master's Tests on main"


def held_back(now: float | None = None, most: float | None = None) -> dict:
    """{"since": when the oldest change waiting on main landed, "waiting": how many, "said": the last
    look's words, "release": the release's commit} when a change on rouh-core's main has waited longer
    than ``HELD_FOR`` (or ``most`` seconds) without a release, else {}."""
    now = now or time.time()
    s = _state()
    rel = str((s.get("released") or {}).get("commit") or "")
    up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
    if not rel or not up or not _contains(up, rel):
        return {}
    waiting = _git("rev-list", "--first-parent", "--reverse", f"{rel}..{up}").stdout.split()
    if not waiting:
        return {}
    first = float(_git("show", "-s", "--format=%ct", waiting[0]).stdout.strip() or now)
    if now - first < (HELD_FOR if most is None else most):
        return {}
    return {"since": first, "waiting": len(waiting), "said": str(s.get("said") or ""), "release": rel}


def candidate(points: list[dict], published: str, now: float | None = None,
              looks: list[dict] | None = None) -> tuple[dict | None, str]:
    """(the undo point to release, "") or (None, why there is none)."""
    now = now or time.time()
    looks = seen() if looks is None else looks
    up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
    if not up:
        return None, "rouh-core's main is not fetched here"
    why = f"nothing newer than the release has run here {waited()} yet"
    # Read once for the whole look, and only when a change is otherwise ready (one read of GitHub, not one
    # a change: see "what Tests on main said" below).
    site: str | None = None
    checks: dict | None = None
    for p in sorted(points, key=lambda p: -float(p.get("at") or 0)):
        commit = str(p.get("commit") or "")
        if published and (commit == published or _contains(published, commit)):
            return None, why
        if p.get("kind") != "change" or not (p.get("checked") or {}).get("passed") or p.get("doctored"):
            continue
        if now - float(p.get("at") or 0) < LIVE_FOR:
            continue
        if not _contains(up, commit):
            why = f"{commit[:12]} is not on rouh-core's main"
            continue
        if published and not _contains(commit, published):
            why = f"{commit[:12]} does not contain the release before it"
            continue
        said = ran_throughout(commit, float(p["at"]), now, looks)
        if said:
            why = f"{commit[:12]} was {said}"
            continue
        if published and _brought(published, commit):
            why = "an urgent release brought all there is"
            continue
        if site is None:
            site = passed_on_site_commit()
        if commit != site:
            if checks is None:
                checks = main_checks(now)
            if commit not in set(checks.get("passed") or []):
                why = not_passed_why(commit, checks)
                continue
        return p, ""
    return None, why


def _brought(published: str, commit: str) -> bool:
    """Whether all that is on main since the release is what that release, an urgent one, brought already: the
    repair's own commit there, the merge that ties the two, and the changelog."""
    told = urgent_release.copied(_code(), published)
    rows = _git("log", "--no-merges", "--format=%H %s", f"{published}..{commit}").stdout.splitlines()
    return bool(told) and all(r[:40] in told or r[41:].startswith("Changelog: ") for r in rows)


_SKIP = re.compile(r"^(Step number:|Merge |Revert \"Merge|fixup!|squash!)", re.I)
_TASK = re.compile(r"\s*\((?:[^()]*\b(?:task|step|night)\b[^()]*)\)\s*$", re.I)
_NIGHT = re.compile(r"^Night \d+ \([^)]*\):\s*", re.I)


def notes(since: str, commit: str) -> list[str]:
    """What is new from `since` to `commit`, one plain line a change, newest first."""
    if not since:
        return ["The first release that a Rouh can update itself to."]
    r = _git("log", "--no-merges", "--format=%H %s", f"{since}..{commit}")
    told = urgent_release.copied(_code(), since)        # a repair an urgent release brought is not new again
    lines: list[str] = []
    for row in r.stdout.splitlines():
        sha, _, subject = row.partition(" ")
        if sha in told or not subject.strip() or _SKIP.match(subject):
            continue
        text = _NIGHT.sub("", _TASK.sub("", subject)).strip().rstrip(".")
        text = text[:1].upper() + text[1:]
        if len(text) > 290:
            text = text[:287].rstrip() + "..."
        if text and text not in lines:
            lines.append(text)
    if len(lines) > MOST_NOTES:
        lines = lines[:MOST_NOTES] + [f"And {len(lines) - MOST_NOTES} smaller changes"]
    return lines or ["Small fixes"]


def repair(since: str, commit: str) -> str:
    """What the release mends for Rouhs that are broken now, or "": the ``Release-repair:`` line of a
    commit in it, or ``Release-urgent:`` of a repair that no urgent release has brought yet. It goes into
    what is signed, so nobody but a holder of the key can hurry a Rouh."""
    if not since:
        return ""
    told = urgent_release.copied(_code(), since)
    keys = "".join(f"%(trailers:key={k},valueonly,separator=%x20)%x1f" for k in (urgent_release.MENDS, urgent_release.ASKED))
    for row in _git("log", f"--format=%H%x1f{keys}", f"{since}..{commit}").stdout.splitlines():
        sha, *said = row.split("\x1f")
        text = next((" ".join(x.split()) for x in said if x.strip()), "")
        if text and sha not in told:
            return text[:300]
    return ""


# --- the urgent track ------------------------------------------------------------------------------


def _tests_passed_on(commit: str, now: float) -> tuple[bool, str]:
    """Whether Tests on main passed, whole, on an urgent release, which is on a branch of its own. A pass is
    kept; GitHub is asked at most every ``READ_EVERY``."""
    kept = _state().get("urgent_checks") or {}
    if kept.get("commit") != commit:
        kept = {"commit": commit}
    if kept.get("passed") or now - float(kept.get("read_at") or 0) < READ_EVERY:
        return bool(kept.get("passed")), "" if kept.get("passed") else str(kept.get("why") or "")
    try:
        q = urllib.parse.urlencode({"head_sha": commit, "per_page": 30})
        doc = github_org.read_json(MAIN_RUNS + q, headers=GITHUB_HEADERS, most=2 * 1024 * 1024)
        passed = any(r.get("head_sha") == commit and str(r.get("head_branch") or "").startswith(urgent_release.BRANCH)
                     and r.get("event") == "workflow_dispatch" and r.get("conclusion") == "success"
                     for r in doc.get("workflow_runs") or [] if isinstance(r, dict))
        kept.update(passed=passed, why="" if passed else "it has not passed Tests on main")
    except Exception as exc:  # noqa: BLE001 - said, and read again
        kept.update(passed=False, why=f"its check result could not be read: {unread_why(exc)}")
    kept["read_at"] = now
    _save(urgent_checks=kept)
    return bool(kept["passed"]), str(kept["why"])


def urgent_here(released: str) -> str:
    """An urgent release tied to rouh-core's main that is not in `released`, or "". Git alone."""
    up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
    if not up or not released or not _contains(up, released):
        return ""
    try:
        return urgent_release.tied(_code(), released, up)
    except ValueError as exc:
        log.warning("whether an urgent release waits could not be read: %s", exc)
        return ""


def urgent(rel: dict, since: str, now: float | None = None) -> tuple[dict | None, str]:
    """(the urgent release to publish as a point, "") or (None, why there is none now; "" when none is asked for).

    It never ran here, and that is the one thing it is spared. What it holds is made again here from the
    release and main's own repairs and must be the same (`urgent_release.refused`), and the tests must have
    passed on that very commit."""
    now = now or time.time()
    commit = urgent_here(since)
    if not commit:
        return None, ""
    kept = _state().get("urgent_held") or {}
    if kept.get("key") == commit + since:
        why = str(kept.get("why") or "")
    else:
        try:
            why = urgent_release.refused(_code(), since, UPSTREAM, commit)
        except ValueError as exc:
            return None, f"the urgent release {commit[:12]} could not be read: {exc}"
        _save(urgent_held={"key": commit + since, "why": why})
        if why:
            log.warning("the urgent release %s is not published: %s", commit[:12], why)
    if why:
        return None, f"the urgent release {commit[:12]} is not published: {why}"
    passed, why = _tests_passed_on(commit, now)
    if not passed:
        return None, f"the urgent release {commit[:12]} waits: {why}"
    # rouh.land takes no release that says it is from before the one that is out.
    at = max(float(_git("show", "-s", "--format=%ct", commit).stdout.strip() or 0), _when(rel.get("live_since")))
    return {"commit": commit, "at": at, "n": None, "checked": {"passed": True}, "urgent": True}, ""


#: How long an ordinary release waits for a repair that is on its way by itself: its tests take about half an hour.
REPAIR_FIRST = 90 * 60.0


def repair_first(since: str, commit: str, now: float) -> str:
    """Why an ordinary release waits for a repair that goes out ahead of it, or "". 2 January 2027: a repair's tests took
    25 minutes, two ordinary releases went out meanwhile, and each time the repair had to be laid on the newer one and
    tested again. A release that holds the repair itself waits for nothing, and nothing waits longer than REPAIR_FIRST."""
    try:
        for c in urgent_release.wanted(_code(), since, UPSTREAM) if since else []:
            landed = float(_git("show", "-s", "--format=%ct", c).stdout.strip() or 0)
            if now - landed < REPAIR_FIRST and not _contains(commit, c) and not urgent_release.why_not(_code(), c):
                return f"the repair {c[:12]} goes out first, and its tests are on their way"
    except ValueError as exc:
        log.warning("whether a repair is on its way could not be read: %s", exc)
    return ""


def _when(stamp) -> float:
    try:
        return dt.datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return 0.0


# --- publishing ----------------------------------------------------------------------------------


def as_now(commit: str) -> str:
    """The published release as rouh-core's main calls it now. After a rewrite of main's history
    (task 98, step 98-26) the release rouh.land still names is an old id that no new commit
    contains, and nothing would ever be released again: the map published beside main says what
    it became (``code_evolution.follow_rewrite``, which also brings this Rouh's update records along)."""
    from . import code_evolution, code_update

    now = code_evolution.current(commit)
    if not commit or now != commit:
        return now
    up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
    if up and not _contains(up, commit):
        with contextlib.suppress(Exception):
            repo = code_evolution.master_repo()
            if not repo.exists():
                repo.parent.mkdir(parents=True, exist_ok=True)
                code_update._git("init", "--bare", "-q", str(repo), cwd=repo.parent, check=True)
            if code_evolution.follow_rewrite(repo, commit):
                return code_evolution.current(commit)
    return commit


def published() -> dict:
    """The release rouh.land serves now, or {} for none."""
    from . import code_update

    try:
        return code_update.newest(fresh=True)
    except code_update.Refused:
        return {}


# --- the release's number (task 98, gap G10) ------------------------------------------------------
#
# Petar, 25 November 2026: "g10 - okay do it". Every release has a number like 1.1.3. The last part
# goes up for an ordinary release, the middle one (and the last back to 0) for a release that changes
# the database or the settings an installation is set up with. pyproject.toml's version is the
# number of the newest release on main (the GitHub workflow code-release.yml writes it there with
# CHANGELOG.md), and a person who sets it higher by hand (2.0.0) makes the next release that number.

FIRST = "1.1.0"
#: The files an installation's settings are read from: a change to one is a change of the settings.
SETTINGS = ("rouh/config.py", "one/config.py", "rouh/settings.py", "deploy/installation.env.example",
            "deploy/stack/")
_PYPROJECT_VERSION = re.compile(r'^version\s*=\s*"([^"]*)"', re.M)


def changes_kind(since: str, commit: str) -> dict:
    """{"database": bool, "settings": bool}: what the changes from `since` to `commit` touch."""
    from .code_evolution import database_file

    if not since:
        return {"database": False, "settings": False}
    files = [f for f in _git("diff", "--name-only", since, commit).stdout.splitlines() if f.strip()]
    return {"database": any(database_file(f) for f in files),
            "settings": any(f == s or (s.endswith("/") and f.startswith(s)) for f in files for s in SETTINGS)}


def floor(commit: str) -> str:
    """pyproject.toml's version at `commit`, when it is a release number; else ""."""
    from . import release_signature

    m = _PYPROJECT_VERSION.search(_git("show", f"{commit}:pyproject.toml").stdout)
    try:
        return m[1] if m and release_signature.number_key(m[1]) else ""
    except release_signature.Bad:
        return ""


def next_number(before: str, kind: dict, at_least: str = "") -> str:
    """The number of the release after `before` ("" for the first): its last part up, or its
    middle one for a change of the database or the settings; never below `at_least`."""
    from .release_signature import number_key

    if before:
        major, minor, patch = number_key(before)
        bumped = f"{major}.{minor + 1}.0" if kind.get("database") or kind.get("settings") else f"{major}.{minor}.{patch + 1}"
    else:
        bumped = FIRST
    if at_least and number_key(at_least) > number_key(bumped):
        return at_least
    return bumped


def signed_release(point: dict, since: str, before: str, seed: bytes, public: str) -> dict:
    """The release as the signed envelope rouh.land serves and its GitHub Release carries."""
    from . import release_signature

    key_id = next((k for k, v in release_signature.keys().items()
                   if v.get("type") == "ed25519" and v.get("key") == public), "")
    if not key_id:
        raise RuntimeError("this Rouh's key is not one of the keys that sign Rouh's releases (rouh/code_release_keys.json)")
    kind = changes_kind(since, point["commit"])
    now = dt.datetime.now(dt.timezone.utc)
    payload = {"kind": release_signature.KIND, "format": 1, "commit": point["commit"],
               "number": next_number(before, kind, floor(point["commit"])), "since": since or "",
               "live_since": dt.datetime.fromtimestamp(float(point["at"]), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "signed_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "notes": notes(since, point["commit"]), **kind,
               "repair": repair(since, point["commit"])}
    return release_signature.sign_ed25519(payload, seed, key_id)


def publish(point: dict, since: str, before: str = "") -> dict:
    """POST /mac/code/release, signed with this Rouh's daily key in the relay client's format (the key
    in the body, the four X-Rouh headers). Not `relay._signed_post`, which asks the first run's
    Connected choice: the Creator Rouh is older than that question, and rouh.land judges it by its
    registry id alone."""
    import httpx

    from . import relay
    from .site import url as site_url

    user = relay.owner()
    if user is None:
        raise RuntimeError("this Rouh has no owner yet")
    me, _row = relay._identity(user)
    live = dt.datetime.fromtimestamp(float(point["at"]), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    signed = signed_release(point, since, before, me["seed"], me["public"])
    said = json.loads(signed["payload"])
    payload = {"v": 1, "public_key": me["public"], "commit": point["commit"], "live_since": live,
               "notes": said["notes"], "number": said["number"], "signed": signed,
               "checks": {"passed": (point.get("checked") or {}).get("passed"), "point": point.get("n")}}
    url = os.environ.get("ROUH_CODE_RELEASE_PUBLISH") or site_url("/mac/code/release")
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    got = httpx.post(url, content=raw, timeout=30, headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh releases",
        **relay._signed(me["seed"], "POST", url, raw)})
    try:
        answer = got.json() or {}
    except ValueError:
        answer = {}
    if got.status_code >= 400:
        raise RuntimeError(str(answer.get("error") or f"rouh.land answered {got.status_code}"))
    return answer


def once(now: float | None = None, *, force: bool = False) -> dict:
    """One look: write down what runs, and once a day publish the newest release there is."""
    from . import guardface

    now = now or time.time()
    try:
        status = guardface.ask("status")
        points = guardface.ask("points").get("points") or []
    except (guardface.Refused, guardface.Unavailable) as exc:
        return _save(said=f"The protected core did not answer: {exc}", looked_at=now)
    cur = ((status.get("code") or {}).get("point") or {}).get("commit") or ""
    if cur:
        observe(cur, now)
    s = _state()
    early = not force and now - float(s.get("tried_at") or 0) < EVERY
    # An urgent release does not wait for its turn; the release this Rouh made last says whether one is there.
    if early and not urgent_here(as_now(str((s.get("released") or {}).get("commit") or ""))):
        return s
    rel = published()
    since = as_now(str(rel.get("commit") or ""))
    point, held = urgent(rel, since, now)
    if point is None and early:
        return _save(urgent_said=held)
    why = ""
    if point is None:
        point, why = candidate(points, since, now)
        if point is not None and not force and (first := repair_first(since, point["commit"], now)):
            point, why = None, first
        why = "; ".join(x for x in (why, held) if x)
    if point is None:
        return _save(tried_at=now, said=f"No new release: {why}.", looked_at=now)
    try:
        got = publish(point, since, str(rel.get("number") or ""))
    except Exception as exc:  # noqa: BLE001 - said, and tried again tomorrow
        log.warning("the release could not be published: %s", exc)
        return _save(tried_at=now, said=f"The release of {point['commit'][:12]} could not be published: {exc}",
                     looked_at=now)
    log.info("released %s %s (undo point %s) on rouh.land", got.get("number") or "", point["commit"][:12], point.get("n"))
    with contextlib.suppress(Exception):
        from . import code_update

        code_update.newest(fresh=True)
    return _save(tried_at=now, looked_at=now, urgent_said="",
                 released={"commit": point["commit"], "at": now, "point": point.get("n"), "urgent": bool(point.get("urgent"))},
                 said=f"Released {(got.get('number') or '') + ' ' if got.get('number') else ''}{point['commit'][:12]} ({got.get('state') or 'published'}).")


def public() -> dict:
    s = _state()
    looks = seen()
    return {"said": s.get("said") or "", "released": s.get("released"), "tried_at": s.get("tried_at"),
            "seen_since": looks[0]["at"] if looks else None}


# --- a release by hand ---------------------------------------------------------------------------
#
# Petar, 12 November 2026: "There's nothing to update to." The automatic choice looks only at this
# Rouh's own undo points of kind "change", and the newest of those old enough (593e6cf99981) was not
# on rouh-core's main, so nothing was ever released. A release by hand takes the commits of
# rouh-core's main itself: the newest that passed master's Tests on main, has run here ``LIVE_FOR``
# (rouh.land refuses one younger than its own floor, set a little under it)
# and contains the release before it. One step, from the core:
#
#     python manage.py code_release --publish            the newest such commit
#     python manage.py code_release --publish <commit>   that commit, if it qualifies
#
# or from a job, ``core_command code_release_publish`` (`rouh/core_commands.py`).


def _passed_on_main(most: int = 100) -> set[str]:
    """The commits of rouh-core's main whose Tests on main succeeded, in one read of GitHub."""
    query = urllib.parse.urlencode({"branch": "main", "status": "success", "per_page": most})
    doc = github_org.read_json(MAIN_RUNS + query, headers=GITHUB_HEADERS)
    return {str(r.get("head_sha")) for r in doc.get("workflow_runs", [])
            if r.get("head_branch") == "main" and r.get("event") in ("push", "workflow_dispatch")
            and r.get("conclusion") == "success"}


def _went_live(commit: str, points: list[dict]) -> float:
    """When `commit` went live here: its undo point's time, else its commit time on main."""
    point = next((p for p in points if p.get("commit") == commit), {})
    return float(point.get("at") or _git("show", "-s", "--format=%ct", commit).stdout.strip() or 0)


def newest_checked(since: str = "", points: list[dict] | None = None, now: float | None = None) -> tuple[str, str]:
    """(the newest commit on rouh-core's main that passed Tests on main, has run here ``LIVE_FOR``
    and contains `since`, "") or ("", why not)."""
    now = now or time.time()
    points = points or []
    up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
    if not up:
        return "", "rouh-core's main is not fetched here"
    # rouh.land's signed record first, which needs no GitHub (`passed_on_site`): from 2 to 8 December 2026
    # the Creator's unsigned reads of GitHub were refused (HTTPError, its 60 an hour shared with every
    # run on the machine), so a release by hand could not be made even once main passed.
    site = passed_on_site_commit()
    kept = set(main_checks(read=False).get("passed") or [])
    try:
        passed = _passed_on_main() | ({site} if site else set()) | kept
    except Exception as exc:  # noqa: BLE001 - said, unless the signed record or the kept passes name one
        if not site and not kept:
            return "", f"master's check results could not be read: {unread_why(exc)}"
        passed = ({site} if site else set()) | kept
    why = "no commit on rouh-core's main newer than the release has passed master's Tests on main"
    for commit in _git("rev-list", "--first-parent", "--max-count=200", up).stdout.split():
        if since and not _contains(commit, since):
            break
        if commit == since:
            break
        if commit not in passed:
            continue
        if now - _went_live(commit, points) < LIVE_FOR:
            why = f"{commit[:12]} passed, and has not run here {waited()} yet"
            continue
        return commit, ""
    return "", why


def publish_by_hand(commit: str = "", now: float | None = None) -> dict:
    """Publish `commit` (or the newest that qualifies) as the release now. {"said", "commit"}."""
    now = now or time.time()
    rel = published()
    since = as_now(str(rel.get("commit") or ""))
    if commit:
        up = _git("rev-parse", "--verify", "-q", UPSTREAM).stdout.strip()
        full = _git("rev-parse", "--verify", "-q", commit + "^{commit}").stdout.strip()
        if not full:
            raise RuntimeError(f"{commit[:12]} is not a commit this Rouh has")
        if not up or not _contains(up, full):
            raise RuntimeError(f"{full[:12]} is not on rouh-core's main")
        if since and (full == since or not _contains(full, since)):
            raise RuntimeError(f"{full[:12]} does not come after the release {since[:12]}")
        passed, why = master_checked(full)
        if not passed:
            raise RuntimeError(why)
        commit = full
    from . import guardface

    points: list[dict] = []
    with contextlib.suppress(Exception):
        points = guardface.ask("points").get("points") or []
    if not commit:
        commit, why = newest_checked(since, points, now)
        if not commit:
            raise RuntimeError(why)
    point = next((p for p in points if p.get("commit") == commit), {})
    when = _went_live(commit, points) or now
    got = publish({"commit": commit, "at": when, "n": point.get("n"),
                   "checked": {"passed": (point.get("checked") or {}).get("passed", True)}}, since,
                  str(rel.get("number") or ""))
    log.info("released %s by hand on rouh.land", commit[:12])
    with contextlib.suppress(Exception):
        from . import code_update

        code_update.newest(fresh=True)
    said = f"Released {commit[:12]} by hand ({got.get('state') or 'published'})."
    _save(tried_at=now, looked_at=now, released={"commit": commit, "at": now, "point": point.get("n"), "by_hand": True},
          said=said)
    return {"said": said, "commit": commit, "answer": got}
