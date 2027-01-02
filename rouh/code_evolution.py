"""Take shared main's released changes individually, respecting this Rouh's evolution.

The ledger is durable before any proposal, including across the restart each undo point causes.
Each file of a change is taken on its own (17 November 2026, after a Rouh's update stuck for days
on a vendored three.js of 700 KB on one line, which the adapting job only ever saw as cut-off text):

- **copied exactly**: this Rouh's file is the one the change started from (or the file is new), so
  git puts the release's blob in place, byte for byte, and its hash is checked against the release.
  A library, a picture, a font or a minified file is never handed to a model as text.
- **merged by git**: this Rouh changed other lines of the file, and the change's own lines fit
  beside them (a three-way merge with no clash), so they go in with no model.
- **adapted**: only a file whose lines clash with this Rouh's own goes to a background adapting job
  on this Rouh's own Claude or ChatGPT plan and never on a paid API key (`ask_plan`), whose model must
  belong to the published standard's Smart tier, told which files are already in place. A file that
  can only be copied whole and that this Rouh changed itself waits, and says so.

An exact change spends nothing. The protected core executes the proposed proof and owns the
database rehearsal and real migration; from core 1.1 it checks every exact copy against the
release commit itself, and then a security change copied exactly needs no model's proof.

**All or nothing** (26 December 2026). A release goes in as ONE undo point and one restart, or not at
all. It is prepared in a copy beside the running Rouh (``take_all``), and only the finished whole goes to the
protected core; until that is live, the Rouh runs on, whole, on the version it had. Until then each change went
live by itself, so an update could end part way: a Rouh was left with 26 of a release's 75 changes. What is
prepared is kept (``PREPARED``), so a restart or a power cut goes on where it was. A release put back is set
aside, and the next one is taken.

**As it ends, and never held by one change** (2 January 2027). ‹owner›, of a release of 32 changes that waited
behind one: "one feature shouldn't stop everything ... Th root cause needs to be found and we need to resolve this
for all kinds of situations". The root cause: each change was fitted by itself, on the code as it was at that
change, with a test of it as it was then, and all those tests ran on the finished release. Where a later change of
the release had reworked an earlier one, no answer could pass, however often a model was asked. So now the release
is fitted once, as the one change it is from the release this Rouh has to the finished one (``one_change``): a model
sees and writes only the files that clash, and its test is of the code that will run. And when that cannot be done
either, the release goes in all the same with only the clashing change of this Rouh's own set aside, whole
(``set_aside``), which is then put back by itself, one at a time (``give_back``).

**In order, never around a waiting change** (19 November 2026; ``repair_alone`` is the one exception). Taking a later change past one that
waits made mixes of code that never ran anywhere, and installed Rouhs broke. A database change copied
exactly into a Rouh whose migrations are shared main's own needs no model: the protected core
rehearses it with a fixed plan and proof (``exact_database``). A failed model call is kept in the
provider's own words (``failure_said``). A Rouh brought to a whole release at once by
``rouh-catch-up --stuck`` counts every change up to it as taken (``caught_up``).

**What a Rouh's own features cost an update** (28 December 2026). The owner of a hardly used Rouh asked why its
updates clashed at all. Its nightly run had: each night adds features to that Rouh's own code, and three things
then read as clashes, each a question to a model, asked again at every retry and every release. So now
- a feature with a table of its own leaves the release's migrations exact, and one empty migration joins the
  two (``own_schema``, ``join_migrations``);
- two additions at the same place are both kept, the release's first (``_merge_beside``);
- the same question is asked at most ``MOST_ASKED`` times, and an answer is kept until its change is in (``fit``);
- what an earlier update left behind counts as shared main's again, never as this Rouh's own (``_settled``).

**Observable.** A walk is driven by a run (``code_update.start_run``), one call of its
``update_step`` tool at a time, so its every step is on the run's record as it goes.
"""
from __future__ import annotations

import ast
import asyncio
import builtins
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import symtable
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from . import code_update as u
from . import github_org

USE = "code_adapt"
TAKEN = ("copied", "adapted")
STATUS = {"copied": "Copied exactly", "adapted": "Adapted for this Rouh",
          "waiting": "Not taken yet", "depends": "Waiting for an earlier change"}
SENSITIVE = re.compile(r"security|vulnerab|CVE-|CSRF|XSS|SSRF|permission|authentication|authorization|credential", re.I)
SECURITY_PATHS = ("guard/", "rouh/auth", "rouh/tenancy", "rouh/encryption", "rouh/workerkey",
                  "rouh/untrusted", "rouh/checkface", "rouh/password", "rouh/job_policy")
#: This update step copies a released file exactly. The protected core 1.1 reads this line, with
#: UPDATE_STEP, to know whether a Rouh's update step can take such a file (guard/rouh_guard/updatestep.py).
EXACT_COPIES = 1
#: The files of the update step itself. The protected core brings exactly these to the newest
#: release when a Rouh's own copies are released versions it never changed and lack EXACT_COPIES.
#: So they run over a Rouh's code from any earlier release, weeks of changes behind them: anything
#: they use from the rest of Rouh's code that an earlier release did not have yet is looked up with
#: a fallback (`_newer`), never imported plainly. On 11 December 2026 a Rouh 538 changes behind
#: stopped on its very first one with "ImportError: cannot import name 'checks_refuse' from
#: 'rouh.codechanges'": the step was the newest, codechanges.py still the 22 November one.
UPDATE_STEP = ("rouh/code_evolution.py", "rouh/github_org.py")


def _newer(module: str, name: str):
    """`name` from `rouh.<module>`, or None when this Rouh's code is from before it was added
    (see UPDATE_STEP): the update step runs over code from any earlier release."""
    import importlib

    try:
        return getattr(importlib.import_module("rouh." + module), name)
    except (ImportError, AttributeError):
        return None
#: A file with a line longer than this, or larger than OPAQUE_SIZE, or binary, is copied whole and
#: never read as text: a vendored library, a minified file, a picture, a font.
OPAQUE_LINE = 2000
#: Past this a file is only ever copied whole, whatever it holds. It was 512 KB until 20 November 2026,
#: when Rouh's own rouh/static/app/runs.js (hand-written, 18,000 lines of at most 237 characters) grew
#: to 783 KB and was read as a library: every Rouh whose copy differed waited on 6ceef460 for good.
OPAQUE_SIZE = 8 * 1024 * 1024
#: A file with long lines no larger than this, and UTF-8 text, is still text the adapting job can
#: fit when it clashes (a JSON file of rules), rather than copied whole only.
OPAQUE_TEXT = 512 * 1024
#: Prose keeps a paragraph on one line (docs/design-notes.md has lines of 3,000 characters): a prose file is
#: opaque by its lines only past this, so its lines still merge beside this Rouh's own.
PROSE = (".md", ".markdown", ".txt", ".rst")
OPAQUE_PROSE_LINE = 50000
#: The ledger's classification of a change; a waiting row from before is classified again.
#: 3: a prose file's long paragraphs no longer make it opaque.
#: 4: a test's own files no longer make a change a database change, and a name in the message
#:    (updates.security-database-frontier) no longer makes it a security change (125a033e, 19 November 2026).
#: 5: a large text file is no longer copy-whole only by its size (OPAQUE_SIZE, 20 November 2026).
CLASSIFIED = 5
#: A change's message is read for security words outside names: a check's id, a path or a variable.
NAME_IN_MESSAGE = re.compile(r"[\w-]+(?:[./_][\w-]+)+")
#: How often a waiting urgent security change is tried again before it waits a day like the rest.
URGENT_TRIES = 3

#: Shared main's history was rewritten once (task 98, step 98-26, 25 November 2026: a real person's
#: name out of every public commit), which gave every commit of rouh-core a new id. The map of old
#: ids to new ones is published beside main, on rouh-core's branch ``history-map``, in the file
#: ``commit-map`` (git filter-repo's own format: "old new" per line, ids only). A Rouh that finds the
#: release it came from is no longer on shared main reads it once (``follow_rewrite``)
#: and keeps it in its update folder (history-map.json), so an id it holds in its own commits (a ``Rouh-release:`` line,
#: rouh-installed.json) is read as the commit it now is.
HISTORY_MAP_REF = "refs/heads/history-map"
HISTORY_MAP_FILE = "commit-map"


def test_file(f: str) -> bool:
    """A test's own file, which never runs in a Rouh: tests/..., a tests/ folder, test_*.py.
    Rouh's own committed checks (rouh/selfcheck/) and the protected core's frozen ones are not this."""
    name = Path(f).name
    return f.startswith("tests/") or "/tests/" in f or name.startswith("test_") or name.endswith("_test.py")


#: Why a change that was put back with an earlier undo point waits.
PUT_BACK = ("Put back with an earlier undo point (by the doctor, because Rouh did not answer after it, or in "
            "Changes), so the update does not take it again by itself: it comes in with the next release. "
            "Changes can put it back in place.")


def was_put_back(row: dict) -> bool:
    """Whether a change waits because an earlier undo point was put back over it (the doctor or its
    person). A row put back before 19 November 2026 says so only in its reason."""
    return bool(row.get("put_back")) or (row.get("status") not in TAKEN and
                                         str(row.get("reason") or "").startswith("Put back with an earlier undo point"))


def ledger() -> dict:
    return u._read(u.folder() / "ledger.json")


def save(doc: dict) -> None:
    u._write(u.folder() / "ledger.json", doc)


def _in_code(commit: str, head: str) -> bool | None:
    """Whether `head` holds `commit`: git's own yes (0) or no (1), and None when git could not say
    (any other exit, asked twice). A change is only ever judged put back on a plain no: on 25 December
    2026 one such failure, right after a start, called a change of two that were the very same commit
    put back, and the update stopped there as if the doctor had taken it out."""
    for _ in range(2):
        r = u._git("merge-base", "--is-ancestor", commit, head, cwd=u.code_dir())
        if r.returncode in (0, 1):
            return r.returncode == 0
        u.log.warning("update: git could not say whether %s is in the code that runs: %s", commit[:12],
                      (r.stderr or "").strip()[:300] or f"exit {r.returncode}")
        time.sleep(0.5)
    # A commit this repository does not have at all (exit 1) is in no code of it.
    return False if u._git("cat-file", "-e", commit, cwd=u.code_dir()).returncode == 1 else None


@contextlib.contextmanager
def _recording():
    """The ledger read, changed and saved by one at a time. The update's run asks how it stands every few
    seconds, and each asking may save the ledger (`reconcile_ledger`); one that had read it just before a release
    was written down as live (`finish`) saved its older copy over that, so the release was fitted a second time
    and lost its undo point (31 December 2026; most likely what failed the stack test three times that day). A file's lock, because the
    Rouh that stops and the one that starts on the release both write it. Never taken inside itself."""
    with open(u.folder() / "ledger.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        yield


def reconcile_ledger() -> None:
    """An undo point put back by its person or doctor is no longer a taken master change."""
    if not ledger():
        return
    with _recording():
        _reconcile_ledger()


def _reconcile_ledger() -> None:
    doc = ledger()
    if not doc:
        return
    head = u._git("rev-parse", "HEAD", cwd=u.code_dir()).stdout.strip()
    if not head:
        return
    # Unstuck (guard/rouh_guard/unstuck.py) laid a whole release over this Rouh and started it again:
    # the changes up to that release are here, and the record says so at this start, not at the next
    # update's walk. Until then Meta, Changes went on saying "Your Rouh is stuck" with 107 changes
    # waiting on a Rouh that was already on the newest release (Alex Morgan's test Rouh, 2 December
    # 2026), and only a press of Update to the newest Rouh put the record right.
    if master_repo().exists() and any(r.get("status") not in TAKEN for r in doc.get("changes", [])):
        b = u.base()
        was = [r.get("status") for r in doc["changes"]]
        caught_up(doc, b, master_repo())
        if [r.get("status") for r in doc["changes"]] != was:
            doc["through"] = _through(doc)
            save(doc)
    if head == doc.get("last_running"):
        return
    if doc.get("history") and doc.get("installed") and \
            u._git("merge-base", "--is-ancestor", doc["installed"], head, cwd=u.code_dir()).returncode:
        # A whole copy of Rouh's history (the Creator Rouh) whose /code was rewritten with shared
        # main (98-26): its taken changes are under new ids, not put back. Follow the rewrite first;
        # without the map, nothing here is judged against a history it is not about.
        if not master_repo().exists() or not _rewritten(master_repo(), doc["installed"], head, u.code_dir()):
            return
        doc = ledger()
    changed = unsaid = False
    for row in doc["changes"]:
        judged = row.get("local") and (row.get("status") in TAKEN or was_put_back(row))
        here = _in_code(row["local"], head) if judged else None
        if judged and here is None:
            unsaid = True
        elif row.get("status") in TAKEN and here is False:
            # Put back by the doctor (Rouh did not answer after it) or by its person. Never taken
            # again by the update on its own: a change that stopped Rouh starting would stop it again,
            # fifteen minutes at a time, with each walk (19 November 2026).
            row.update(status="waiting", put_back=row["status"],
                       reason=PUT_BACK)
            changed = True
        elif row.get("status") not in TAKEN and here:
            # Its person pressed Put the change back in Changes: it runs again.
            row.update(status=row.get("put_back") or "copied", put_back=None, reason="Put back in place in Changes.")
            changed = True
    if changed:
        through = doc["installed"]
        for row in doc["changes"]:
            if row.get("status") not in TAKEN:
                break
            through = row["master"]
        doc["through"] = through
    if not unsaid:                  # else the same head is judged again, the next time it is asked
        doc["last_running"] = head
    save(doc)


def stuck(rows: list[dict]) -> dict | None:
    """Where this Rouh's update is stuck (task 98, gap G20, 25 November 2026), or None.

    A release comes in whole or not at all, so one change that cannot be taken holds all of it
    (``hold_after``), so a Rouh can sit behind one change for good, security fixes too. This says which
    change that is, why, how many wait behind it and how many of all those are security fixes, for the
    "Your Rouh is stuck" sign on Meta, Changes; the owner's Unstuck press (``code_update.unstuck``)
    is the way out. Nothing here takes or skips a change.

    Only a change the walk really stopped at is stuck: one it tried and could not take, or one put
    back. A change merely not reached yet ("Waiting for its turn.") is queued, not stuck: until
    10 December 2026 every new release made the sign say "Your Rouh is stuck" at its first change,
    even while an update was copying that very change in (Maria's Rouh, reject_gene)."""
    for row in rows:
        if row.get("status") in TAKEN or row.get("status") == "depends":
            continue
        if row.get("status") != "waiting" or not stopped_at(row):
            return None
        behind = [r for r in rows if r is not row and r.get("status") not in TAKEN]
        security = [r for r in [row, *behind] if r.get("security") or r.get("urgent")]
        return {"master": row.get("master"), "purpose": row.get("purpose") or "", "reason": row.get("reason") or "",
                "since": row.get("at"), "tries": int(row.get("tries") or 0), "put_back": was_put_back(row),
                "plan_wait": row.get("plan_wait"),
                "security_itself": bool(row.get("security") or row.get("urgent")),
                "behind": len(behind), "security": len(security),
                "security_purposes": [r.get("purpose") or "" for r in security][:5]}
    return None


#: What a listed change says before any walk has tried it.
NOT_TRIED = "Waiting for its turn."


def stopped_at(row: dict) -> bool:
    """Whether a walk tried this change and stopped at it, rather than not having reached it yet."""
    return bool(int(row.get("tries") or 0) or was_put_back(row)
                or (row.get("reason") or NOT_TRIED) != NOT_TRIED)


def shown() -> dict:
    doc = ledger()
    rows = doc.get("changes", [])
    counts = {k: sum(r.get("status") == k for r in rows) for k in STATUS}
    return {"installed": doc.get("installed"), "through": doc.get("through"), "seen": doc.get("seen"),
            "counts": counts, "waiting": counts["waiting"] + counts["depends"], "stuck": stuck(rows),
            "changes": [{k: r.get(k) for k in ("master", "purpose", "status", "reason", "urgent", "point", "at")}
                        | {"status_label": STATUS.get(r.get("status"), "Not taken yet")} for r in rows]}


def master_repo() -> Path:
    return u.folder() / "master.git"


def sources() -> list[str]:
    """Where shared main is fetched from, in the order to try: ROUH_CODE_MASTER, else rouh-core on
    GitHub (rouh/github_org.py)."""
    return github_org.every(os.environ.get("ROUH_CODE_MASTER") or "https://github.com/{org}/rouh-core.git")


#: A git lock this many seconds old was left by one that was cut off: git holds one for seconds.
LOCK_LEFT = 900


def free_locks(git_dir: Path) -> None:
    """Git's lock files that a stopped machine left behind, taken away: with one there, git refuses
    every later write to what it locks, and so every later update (26 December 2026)."""
    for lock in [*git_dir.glob("*.lock"), *(git_dir / "refs").rglob("*.lock")]:
        try:
            if time.time() - lock.stat().st_mtime >= LOCK_LEFT:
                lock.unlink()
                u.log.warning("update: %s was left by a git that was cut off, and is taken away", lock)
        except OSError:
            continue


def _sound(repo: Path) -> bool:
    """Whether the copy of shared main can be read: a machine that stopped while it was written may
    leave it half made. Asked only when a fetch failed."""
    if u._git("rev-parse", "--git-dir", cwd=repo).returncode:
        return False
    if u._git("rev-parse", "-q", "--verify", "refs/heads/main", cwd=repo).returncode:
        return not (repo / "refs/heads/main").exists()  # nothing fetched yet, or a ref that cannot be read
    return u._git("rev-list", "--objects", "--quiet", "refs/heads/main", cwd=repo).returncode == 0


def _fetch_main(repo: Path) -> None:
    """Shared main into repo, from the first of sources() that gives it. The copy is only a copy: one
    that a stopped machine left broken is made again."""
    try:
        _fetch_from(repo)
    except u.Refused:
        if _sound(repo):
            raise
        u.log.warning("update: this Rouh's copy of shared main was left broken, so it is made again")
        shutil.rmtree(repo, ignore_errors=True)
        u._git("init", "--bare", "-q", str(repo), cwd=repo.parent, check=True)
        _fetch_from(repo)


def _fetch_from(repo: Path) -> None:
    why = ""
    for url in sources():
        r = u._git("fetch", "-q", url, "+refs/heads/main:refs/heads/main", cwd=repo)
        if r.returncode == 0:
            return
        why = (r.stderr or r.stdout).strip()[-300:]
    raise u.Refused(f"git fetch failed: {why}")


def _git(*args, **kw):
    return u._out(*args, cwd=kw.get("cwd", master_repo()))


ID = re.compile(r"\b[0-9a-f]{40}\b")


def history_map() -> dict:
    """Old commit of shared main -> the commit it is since a rewrite of its history; {} before any."""
    return u._read(u.folder() / "history-map.json").get("map") or {}


def current(commit: str | None) -> str:
    """A commit of shared main as it is called now, after any rewrite of its history."""
    return history_map().get(commit or "", commit or "")


def _published_map(repo: Path) -> dict:
    """Shared main's published map of old commit ids to new ones (HISTORY_MAP_REF), fetched into
    repo; {} when there is none. Only pairs of whole ids are read, and a commit the rewrite dropped
    (a new id of zeros) is left out."""
    for url in sources():
        if u._git("fetch", "-q", url, f"+{HISTORY_MAP_REF}:{HISTORY_MAP_REF}", cwd=repo).returncode == 0:
            break
    else:
        return {}
    text = u._git("show", f"{HISTORY_MAP_REF}:{HISTORY_MAP_FILE}", cwd=repo).stdout
    pairs = {}
    for line in text.splitlines():
        old, _, new = line.strip().partition(" ")
        new = new.strip()
        if ID.fullmatch(old) and ID.fullmatch(new) and old != new and set(new) != {"0"}:
            pairs[old] = new
    return pairs


def follow_rewrite(repo: Path, held: str) -> bool:
    """When shared main's history was rewritten (HISTORY_MAP_REF), every id this Rouh's update
    holds is read as the commit it now is, once: the ledger (installed, seen, through, each change's
    master and parent, and local where a change is master's own commit) and the update's state (the
    kept release, a continuation, a retry). Ids of this Rouh's own commits are not in the map and stay.
    `held` is the commit the walk starts from; False when the map does not name it, and nothing changes."""
    pairs = _published_map(repo)
    if held not in pairs:
        return False
    known = history_map()
    # An earlier rewrite's new ids may themselves have been rewritten again.
    known = {old: pairs.get(new, new) for old, new in known.items()} | pairs
    u._write(u.folder() / "history-map.json", {"map": known, "at": time.time(),
                                               "map_commit": u._git("rev-parse", HISTORY_MAP_REF, cwd=repo).stdout.strip()})
    with u._state_lock:
        for name in ("ledger.json", "state.json"):
            path = u.folder() / name
            if path.exists():
                doc = json.loads(ID.sub(lambda m: known.get(m.group(0), m.group(0)), path.read_text()))
                if name == "ledger.json":
                    doc["history_rewritten"] = {"at": time.time(), "from": held, "to": known[held]}
                u._write(path, doc)
    _RELEASED.clear()
    u.log.info("update: shared main's history was rewritten; %s is now %s, and the update's records follow it",
               held[:12], known[held][:12])
    return True


#: What the copy of a repair in an urgent release says (`urgent_release.COPY_OF`, which this file may run without).
REPAIR = re.compile(r"^Urgent-repair-of: [0-9a-f]{40}$", re.M)


def ahead_of(release: str) -> bool:
    """Whether this Rouh began on newer code than `release`, which then has nothing to list for it."""
    doc = ledger()
    return bool(release) and doc.get("looked") == release and bool(doc.get("through")) and \
        all(r.get("status") in TAKEN for r in doc.get("changes", []))


def _rewritten(repo: Path, held: str, ref: str, cwd: Path) -> bool:
    """Whether `held` is no longer in `ref`'s history because shared main was rewritten, in which
    case the update's records have now followed the rewrite."""
    return bool(held) and ID.fullmatch(held) is not None and \
        u._git("merge-base", "--is-ancestor", held, ref, cwd=cwd).returncode != 0 and follow_rewrite(repo, held)


def scan(release: dict, b: dict, *, report: bool = True) -> dict:
    """A release is a forward-only boundary on shared main, never another Rouh's private tree."""
    repo = master_repo()
    repo.parent.mkdir(parents=True, exist_ok=True)
    if not repo.exists():
        u._git("init", "--bare", "-q", str(repo), cwd=repo.parent, check=True)
    free_locks(repo)
    free_locks(u.code_dir() / ".git")
    if report:
        u._step("reading the released changes on shared main")
    release = {**release, "commit": current(release["commit"])}
    if b.get("release"):
        b = {**b, "release": current(b["release"])}
    if b.get("how") == "history":
        held = ledger() if ledger().get("installed") else record_start(b, repo)
        if held.get("installed") and _rewritten(repo, held["installed"], "HEAD", u.code_dir()):
            # The Creator Rouh's own /code was rewritten with shared main (98-26).
            held = ledger()
            release = {**release, "commit": current(release["commit"])}
        if held.get("installed") and u._git("merge-base", "--is-ancestor", release["commit"], "HEAD",
                                            cwd=u.code_dir()).returncode == 0:
            # This Rouh's own history already holds the release: nothing to fetch or list.
            held["looked"] = release["commit"]
            save(held)
            return held
    if release["commit"] not in (ledger().get("seen"), ledger().get("looked")):
        _fetch_main(repo)
    held = ledger().get("seen") or ledger().get("installed") or b.get("release") or \
        u._read(u.code_dir() / ".git/rouh-installed.json").get("commit") or ""
    if _rewritten(repo, current(held), "refs/heads/main", repo) and b.get("release"):
        b = {**b, "release": current(b["release"])}
    end = current(release["commit"])
    doc = ledger()
    if not doc.get("installed") and b.get("how") == "history":
        doc = record_start(b, repo) or doc
    # A one-time update (140-08) names its release in a Rouh-release trailer; its first install's
    # record still names the commit it was installed from, which may be on the old history.
    installed = doc.get("installed") or (b.get("release") if b.get("how") == "update" else "") \
        or current(u._read(u.code_dir() / ".git/rouh-installed.json").get("commit")) or b.get("release")
    first = doc.get("history_first_point") or ""
    if not installed:
        raise u.Refused("This Rouh has no record of its installed master version; its history must be established before updating.")
    doc = doc or {"v": 1, "installed": installed, "through": installed, "changes": [],
                  "history_first_point": first}
    start = doc.get("seen") or doc["installed"]
    if start != end and u._git("merge-base", "--is-ancestor", end, start, cwd=repo).returncode == 0:
        # The release is already inside what this Rouh started from (the Creator Rouh, ahead of
        # its own release): nothing to list, and nothing to fetch again for it.
        caught_up(doc, b, repo)
        doc["through"] = _through(doc)
        doc["looked"] = end
        save(doc)
        return doc
    on_main = [u._git("merge-base", "--is-ancestor", c, "refs/heads/main", cwd=repo).returncode == 0 for c in (start, end)]
    if start != end and all(on_main) and REPAIR.search(_git("show", "-s", "--format=%B", end)) and \
            u._git("merge-base", "--is-ancestor", start, end, cwd=repo).returncode:
        # An urgent release starts from the release before it, and this Rouh began on main as it was after that:
        # it has the repair, or gets it with the next ordinary release, which holds both.
        doc["looked"] = end
        save(doc)
        return doc
    for older, newer in ((start, end), (end, "refs/heads/main")):
        if u._git("merge-base", "--is-ancestor", older, newer, cwd=repo).returncode:
            raise u.Refused("The released changes are not a continuation of shared main. Nothing was copied.")
    known = {r["master"] for r in doc["changes"]}
    for sha in _git("rev-list", "--first-parent", "--reverse", f"{start}..{end}").splitlines():
        if sha in known:
            continue
        parent = _git("rev-parse", sha + "^1")
        message = _git("show", "-s", "--format=%B", sha)
        all_files = _git("diff", "--name-only", "--no-renames", parent, sha).splitlines()
        files = list(all_files)
        # A first install omits release infrastructure; it remains outside this Rouh's own code.
        files = [f for f in files if not any((f == p or f.startswith(p + "/")) and
                  u._git("cat-file", "-e", f"{b.get('local') or 'HEAD'}:{p}", cwd=u.code_dir()).returncode
                  for p in u.LEFT_OUT)]
        kind = classify(sha, parent, all_files, message)
        purpose = message.splitlines()[0]
        already_here = bool(doc.get("history_first_point") or doc.get("history")) and u._git(
            "merge-base", "--is-ancestor", sha, "HEAD", cwd=u.code_dir()).returncode == 0
        doc["changes"].append({"master": sha, "parent": parent, "purpose": purpose, "files": files, **kind,
                               "outside_own_code": [f for f in all_files if f not in files],
                               **({"repair": True} if REPAIR.search(message) else {}),
                               "depends_on": re.findall(r"^Depends-on:\s*([0-9a-f]{7,40})", message, re.M),
                               "status": "copied" if already_here else "waiting",
                               "local": sha if already_here else None,
                               "reason": "Already present as this master commit in this Rouh's recorded history."
                               if already_here else NOT_TRIED})
    for row in doc["changes"]:
        # A row listed before 17 November 2026 read a vendored library's words as a security change.
        if row.get("status") not in TAKEN and row.get("classified") != CLASSIFIED:
            with contextlib.suppress(Exception):
                all_files = _git("diff", "--name-only", "--no-renames", row["parent"], row["master"]).splitlines()
                row.update(classify(row["master"], row["parent"], all_files,
                                    _git("show", "-s", "--format=%B", row["master"])))
    caught_up(doc, b, repo)
    doc["through"] = _through(doc)
    doc["seen"] = end
    save(doc)
    return doc


def caught_up(doc: dict, b: dict, repo: Path) -> None:
    """Every change a whole release brought at once is taken. rouh-catch-up --stuck lays the newest
    release over a Rouh whose walk is stuck, outside the walk, with a Rouh-release: line; the
    changes up to that release are then in this Rouh's code, and are never walked again."""
    release = b.get("release") if b.get("how") == "update" else ""
    if not release or u._git("cat-file", "-e", release + "^{commit}", cwd=repo).returncode:
        return
    for row in doc["changes"]:
        if row.get("status") in TAKEN:
            continue
        if u._git("merge-base", "--is-ancestor", row["master"], release, cwd=repo).returncode == 0:
            row.update(status="copied", local=b.get("local"), point=None, at=time.time(), put_back=None,
                       blocked_by=None, reason=f"Came in with the whole release {release[:8]} at once (rouh-catch-up).")


# --- The whole release at once, the normal way (13 December 2026) -------------------------------------
#
# Petar, 12 December 2026, of a second Rouh, 541 changes behind and 15 hours into its walk: "It is way too
# slow, for a system that needs to get directly the code from the new version. Being on one commit and
# pulling latest commits is almost immediate. a second Rouh has never been edited manually. If it ever did
# a feature or two those might be small differences to merge." The walk took every released change as a
# commit of its own, file by file, so this Rouh's code never shared a commit with main again; once one
# change had been adapted the files drifted, and most later changes went to a model.
#
# This Rouh's code is shared main at `through` (the last change its ledger took) plus its own lines. So
# git merges the release in at once, from there: base main at `through`, ours this Rouh's code, theirs the
# release (release tooling an install never has left out of both). When nothing of its own clashes, the
# result goes to the protected core as one proposal for every change still to take, each named on a
# Rouh-master-change: line, its migrations rehearsed on a copy of the database, one undo point and one
# restart. Only when its own lines really clash with the release's are the changes prepared one by one
# (`take_all`), with its adapting model for the change that clashes, and then too they go in as one.

#: The release tooling an install's code never has, left out of both sides of the merge.
TOOLING = tuple(u.LEFT_OUT)


def _tree_without(work: Path, commit: str) -> str:
    """A commit with commit's files but the release tooling an install never has (TOOLING)."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_TERMINAL_PROMPT": "0",
               "GIT_AUTHOR_NAME": "Rouh", "GIT_AUTHOR_EMAIL": "rouh@localhost",
               "GIT_COMMITTER_NAME": "Rouh", "GIT_COMMITTER_EMAIL": "rouh@localhost"}

        def git(*args: str) -> str:
            r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(work), env=env,
                               capture_output=True, text=True, timeout=600)
            if r.returncode:
                raise u.Refused(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}")
            return r.stdout.strip()

        git("read-tree", commit)
        git("rm", "-r", "-f", "-q", "--cached", "--ignore-unmatch", "--", *TOOLING)    # Of an index of its own, never a file.
        tree = git("write-tree")
        return git("commit-tree", tree, "-m", f"{commit[:12]} without its release tooling")


def _tree_with(work: Path, tree: str, files: dict) -> str:
    """`tree` with each of `files` as given: {path: "mode blob", or "" for none}."""
    wanted = "".join(f"{have or '0 ' + '0' * 40}\t{f}\0" for f, have in files.items())
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_TERMINAL_PROMPT": "0"}
        for args, given in ((("read-tree", tree), ""), (("update-index", "-z", "--index-info"), wanted), (("write-tree",), "")):
            r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(work), env=env, input=given,
                               capture_output=True, text=True, timeout=600)
            if r.returncode:
                raise u.Refused(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def _have(repo: Path, revision: str, file: str) -> str:
    """"mode blob" of a file at a revision, "" when it is not there."""
    got = _blob(repo, revision, file).split()
    return f"{got[0]} {got[2]}" if len(got) == 3 else ""


#: A commit of this Rouh's code that brought released content, by the line each of them carries: a released
#: change its updates took, a whole release, the protected core's copy of the update step.
RELEASED_COMMIT = ("^Rouh-master-change:", "^Rouh-release:", "^Rouh-update-step:")


def own_commits(work: Path, through: str, *files: str) -> list[str]:
    """This Rouh's own commits, oldest first: a feature its nightly run built, a change its owner asked for.
    Never what an update brought, fitted by a model or not, and never the install itself."""
    r = u._git("log", "--reverse", "--no-merges", "--min-parents=1", "--full-history", "--format=%H", "--invert-grep",
               *("--grep=" + x for x in RELEASED_COMMIT), "HEAD", "^" + through, "--", *files, cwd=work)
    if r.returncode:
        raise u.Refused("this Rouh's own commits could not be read: " + (r.stderr or "").strip()[-300:])
    # One set aside is in the history and not in the code: laid over a release again in part, it would be half a change.
    # Put back to the undo point before that release, it is in the code again, and counted again.
    off = {c["master"] for c in (ledger().get("set_aside") or {}).get("commits", [])
           if u._git("merge-base", "--is-ancestor", c["release"], through, cwd=work).returncode == 0}
    return [c for c in r.stdout.split() if c not in off]


def brought_back(work: Path, through: str, f: str) -> bool:
    """Whether a commit of this Rouh's own put a file back to an earlier version of shared main's: a feature a
    release took out and its owner wanted again. An update that once left an old version behind went forward."""
    for commit in own_commits(work, through, f):
        was, now = (released_in(f, _blob_id(work, c, f)) for c in (commit + "^", commit))
        if was and now and was != now and _git_ok("merge-base", "--is-ancestor", now, was):
            return True
    return False


def _settled(work: Path, through: str, release: str, base: str) -> tuple[str, dict]:
    """This Rouh's code with what is not its own as shared main has it at `through` (`base`): (the tree, {path:
    "mode blob"} of a file it has already from later than the release).

    What an update left behind is drift, not an edit: a file as shared main once had it, one that went missing,
    and, on a Rouh that never had a commit of its own, whatever a model once wrote to fit a change. Kept as if it
    were this Rouh's own, each piece clashed with the next release and was fitted by a model again, for good.
    With commits of its own, a file a model fitted stays: its own lines may be what it holds. A migration always
    stays, since the database it made is the one that runs."""
    ours, later = {}, {}
    nothing_own = not own_commits(work, through)
    told = u._git("diff", "--raw", "-z", "--no-abbrev", "--no-renames", base, "HEAD", cwd=work, check=True).stdout.split("\0")
    for meta, f in zip(told[::2], told[1::2]):
        _, mode, _, blob, _ = meta.lstrip(":").split()
        if migration_file(f) or any(f == p or f.startswith(p + "/") for p in TOOLING):
            continue
        here = "" if set(blob) == {"0"} else blob
        came = "" if brought_back(work, through, f) else released_in(f, here)
        if came and not _git_ok("merge-base", "--is-ancestor", came, release):
            later[f] = f"{mode} {here}"
        elif came or nothing_own or (not here and not own_commits(work, through, f)):
            ours[f] = _have(work, base, f)
    return _tree_with(work, "HEAD", {**ours, **{f: _have(work, base, f) for f in later}}), later


def _fit_file(work: Path, f: str, through: str, base: str, ours: str, theirs: str, but: frozenset = frozenset()) -> str:
    """"mode blob" of one file whose lines git calls a clash, fitted with no model, or "" when they truly are one:
    both sides' additions kept (`_merge`), else this Rouh's own commits of it laid over the release's file one by
    one, every one of them or none. That second way leaves behind what an earlier fit wrote and keeps all this
    Rouh's owner has."""
    b, h, t = (_have(work, x, f) for x in (base, ours, theirs))
    if not (b and h and t and b.split()[0] == h.split()[0] == t.split()[0]) or migration_file(f):
        return ""
    mode = t.split()[0]

    def blob(data: bytes) -> str:
        r = subprocess.run(["git", "-c", "safe.directory=*", "hash-object", "-w", "--stdin"], cwd=str(work), input=data,
                           capture_output=True, timeout=120)
        return r.stdout.decode().strip()

    if opaque(work, ours, f) or opaque(work, theirs, f):
        merged = _merge_long(work, h.split()[1], b.split()[1], t.split()[1], f)
        return f"{mode} {blob(merged)}" if merged is not None else ""
    merged = _merge(work, h.split()[1], b.split()[1], t.split()[1], f)
    if merged is not None:
        return f"{mode} {blob(merged)}"
    now, own = t.split()[1], [c for c in own_commits(work, through, f) if c not in but] if through else []
    for commit in own:
        before, after = _blob_id(work, commit + "^", f), _blob_id(work, commit, f)
        merged = _merge(work, now, before, after, f) if before and after else None
        if merged is None:
            return ""
        now = blob(merged)
    return f"{mode} {now}" if own else ""


def whole_merge(work: Path, through: str, release: str) -> tuple[str, list[str]]:
    """git's merge of the release into this Rouh's code, from shared main at `through`: (the merged
    tree, []) when nothing of its own clashes, else ("", the files where its own lines clash). What is not
    this Rouh's own counts as shared main's (`_settled`), and two additions at one place are no clash (`_fit_file`)."""
    base, theirs = _tree_without(work, through), _tree_without(work, release)
    tree, later = _settled(work, through, release, base)
    ours = _git("commit-tree", tree, "-p", "HEAD", "-m", "this Rouh's code, what is not its own as released", cwd=work)
    merged, stopped = _merged(work, base, ours, theirs, through)
    return (_tree_with(work, merged, later) if merged and later else merged), stopped


def _merged(work: Path, base: str, ours: str, theirs: str, through: str = "", but: frozenset = frozenset()) -> tuple[str, list[str]]:
    """What `ours` changed since `base`, laid over `theirs`: (the tree, []), or ("", the files that truly clash)."""
    stopped: list[str] = []
    # A file the release took out is first merged as taken out, and its own lines follow its code (`carry`); then
    # with git's own guess at which one file it became, whose clash names that file.
    for more in (["-X", "no-renames"], []):
        r = u._git("merge-tree", "--write-tree", "--name-only", "--no-messages", *more, f"--merge-base={base}",
                   theirs, ours, cwd=work)
        lines = r.stdout.splitlines()
        if r.returncode not in (0, 1) or not lines:
            raise u.Refused("git could not merge the release: " + (r.stderr or r.stdout).strip()[-300:])
        clashes = sorted({f for f in lines[1:] if f.strip()}) if r.returncode else []
        fitted = _fit_all(work, clashes, lines[0].strip(), base, ours, theirs, through, but)
        if all(x is not None for x in fitted.values()):
            return _tree_with(work, lines[0].strip(), fitted) if fitted else lines[0].strip(), []
        stopped = stopped or [f for f in clashes if fitted[f] is None]
    return "", stopped


def _write(work: Path, mode: str, data: bytes | None) -> str:
    """"mode blob" of these bytes, kept in `work`; "" for a file taken out."""
    if data is None:
        return ""
    r = subprocess.run(["git", "-c", "safe.directory=*", "hash-object", "-w", "--stdin"], cwd=str(work), input=data,
                       capture_output=True, timeout=120, check=True)
    return f"{mode} {r.stdout.decode().strip()}"


def _fit_all(work: Path, clashes: list[str], tree: str, base: str, ours: str, theirs: str, through: str,
             but: frozenset = frozenset()) -> dict:
    """{path: "mode blob", or "" for none} of every file to put over git's merge `tree`: each clash fitted with no
    model (`_fit_file`, `carry`) and each file that a carried line now stands in. None for a clash that is one."""
    fitted: dict = {f: _fit_file(work, f, through, base, ours, theirs, but) or None for f in clashes}
    now: dict = {}

    def read(f: str) -> bytes | None:
        if f in now:
            return now[f]
        have = fitted[f] if f in fitted else _have(work, tree, f)
        return _bytes(work, "cat-file", "blob", have.split()[1]) if have else None

    for f in [f for f, x in fitted.items() if x is None]:
        shut = tuple(x for x in clashes if x != f and fitted[x] is None and x not in now)
        got = carry(work, f, base, ours, theirs, {x: read(x) for x in moved_to(work, base, theirs, f)}, shut)
        if got is None or not got.whole:
            return fitted
        now.update(got.files)
        fitted[f] = ""
    now.update(still_reached(work, base, ours, theirs, read))
    for f, data in now.items():
        fitted[f] = _write(work, (_have(work, theirs, f) or _have(work, tree, f) or "100644").split()[0], data)
    return fitted


def whole_release(doc: dict, rel: dict, by: str, work: Path) -> bool:
    """Every change still to take, in at once by git (above); True when it went to the protected core.
    False when they are prepared one by one instead (`take_all`), with why kept in the ledger as `whole_release`."""
    commit = rel["commit"]
    rows = [r for r in doc["changes"] if r.get("status") not in TAKEN]
    tried = doc.get("whole_release") or {}
    through = doc.get("through") or doc.get("installed") or ""
    start = _git("rev-parse", "HEAD", cwd=work)
    # Tried on this very code already; one that was refused before this Rouh's code moved on is tried again.
    if not rows or (tried.get("release") == commit and tried.get("start") == start) or not through or \
            any(was_put_back(r) for r in rows):
        return False
    if u._git("merge-base", "--is-ancestor", through, commit, cwd=work).returncode:
        return False
    if len(rows) == 1 and not sort_files(rows[0], work)["clash"]:
        return False  # One change alone is prepared by itself, with its own proof or rehearsal (`take_all`).

    def no(why: str) -> bool:
        doc["whole_release"] = {"release": commit, "start": start, "at": time.time(), "why": why[:600]}
        save(doc)
        u.log.info("update: the changes to %s are prepared one by one: %s", commit[:12], why[:300])
        return False

    own_db = next((r for r in rows if r.get("database")), None)
    if own_db is not None and (own_schema({"parent": through}, work) or any(_refused_here(r, start) for r in rows)):
        # Its migrations are not shared main's own: a database change is fitted to its schema by the
        # adapting job, as `take_all` does (`own_schema`). This Rouh stands at `through`, so its migrations
        # are held against shared main's there, never against main's where a later change starts: until
        # 25 December 2026 they were, so a release with two database changes always read as a schema of
        # this Rouh's own (the second's start already has the first's migration).
        return no(f"this Rouh's migrations are not shared main's, and “{own_db['purpose'][:120]}” must be fitted to them")
    try:
        tree, clashes = whole_merge(work, through, commit)
    except u.Refused as exc:
        return no(str(exc))
    if clashes:
        return no("this Rouh's own lines clash with the release's in " + ", ".join(clashes[:6])
                  + (" and more" if len(clashes) > 6 else ""))
    tree = _git("rev-parse", tree + "^{tree}", cwd=work)
    if tree == _git("rev-parse", start + "^{tree}", cwd=work):
        return False  # Nothing of this Rouh's own code changes: `take_all` writes that down, with no restart.
    # Copied exactly when every file the changes touched is the release's own version here.
    theirs = _tree_without(work, commit)
    touched = u._git("diff", "--name-only", "--no-renames", _tree_without(work, through), theirs, cwd=work).stdout.split()
    exact = not touched or not u._git("diff", "--name-only", "--no-renames", theirs, tree, "--", *touched,
                                      cwd=work).stdout.strip()
    u._step(f"bringing in the whole release {commit[:12]} at once: {len(rows)} change{'' if len(rows) == 1 else 's'}")
    said = (f"The whole release {commit[:12]} merged in at once by git, from shared main at {through[:12]}, "
            f"with this Rouh's own lines kept: {len(rows)} change{'' if len(rows) == 1 else 's'} as one undo point.")
    entries = [{"master": r["master"], "status": "copied" if exact else "adapted", "reason": said, "git": True,
                "database": bool(r.get("database")), "proof": EXACT_DB_PROOF if r.get("database") else ""} for r in rows]
    refused = hand_over(doc, rows, entries, rel, by, work, start, tree)
    if refused is not None:
        no("the protected core refused the whole release at once: " + refused)
        doc["whole_release"]["refused_tree"] = tree
        save(doc)
        return False
    # Went in, or the protected core went away while it checked (the machine slept or was started again):
    # nothing is written down against the release then, so the next step hands it over whole again.
    return True


def hand_over(doc: dict, rows: list[dict], entries: list[dict], rel: dict, by: str, work: Path, start: str,
              tree: str) -> str | None:
    """The finished whole, as one proposal; None when it went (or the protected core went away while it
    checked, which the next start settles), else what it was refused for. Migrations copied exactly are
    fitted for the two refusals that have a known fit (`_fit_whole`)."""
    fits: set = set()
    changed: set = set()
    if any(f in u.LIBRARIES for r in rows for f in r["files"]):
        u._git("read-tree", "-u", "--reset", tree, cwd=work, check=True)
        try:
            u._libraries(work)
        except u.Refused as exc:
            return str(exc)
    refused = ""
    while True:
        u._git("reset", "--hard", start, cwd=work, check=True)
        u._git("clean", "-fdq", cwd=work, check=True)
        u._git("read-tree", "-u", "--reset", tree, cwd=work, check=True)
        rows[-1].pop("fitted", None)
        joined_by = join_migrations(work, rel["commit"])
        if joined_by and "joined to the release's" not in entries[-1]["reason"]:
            entries[-1] = {**entries[-1], "reason": entries[-1]["reason"] + " This Rouh's own migrations joined to the "
                           "release's by " + ", ".join(Path(f).name for f in joined_by) + "."}
        kept: dict = {}
        if fits:
            fitted, kept = _fit_whole(rows, work, rel["commit"], NOT_EXPANDED in fits, sorted(changed))
            if not fitted or (changed and not kept):
                break
            rows[-1]["fitted"] = fitted
            entries[-1] = {**entries[-1], "reason": entries[-1]["reason"].split(" Its migrations fitted, ")[0]
                           + " Its migrations fitted, with Django's schema the release's: "
                           + ", ".join(sorted(Path(f).name for f in fitted)) + "."}
            save(doc)
            u._step(f"bringing in the release {rel['commit'][:12]}, its migrations fitted to this Rouh's database")
        try:
            _propose(rows, entries, rel, by, work, kept)
            return None
        except (u.Refused, ValueError) as exc:
            refused = str(exc)
            found = {NOT_EXPANDED} if NOT_EXPANDED in refused else set()
            tables = set(CHANGED_ROWS.findall(refused))
            if not (found - fits or tables - changed):
                break
            changed |= tables
            fits |= found | ({"changed"} if tables else set())
    rows[-1].pop("fitted", None)
    u._git("reset", "--hard", start, cwd=work, check=True)
    u._git("clean", "-fdq", cwd=work, check=True)
    return refused


def _fit_whole(rows: list[dict], work: Path, commit: str, expand: bool, tables: list[str]) -> tuple[dict, dict]:
    """The migrations a whole release brings, fitted in work for what the protected core refused of them
    (`fit_expand`, `fit_keep`): ({path: released blob}, {table: its copy})."""
    copied = {}
    for f in sorted({f for r in rows if r.get("database") for f in r["files"] if migration_file(f)}):
        blob = _blob_id(work, commit, f)
        if blob and blob == u._git("rev-parse", "--verify", "-q", ":" + f, cwd=work).stdout.strip():
            copied[f] = blob
    fitted = fit_expand(rows[-1], work, copied) if expand else {}
    kept: dict = {}
    if tables:
        got, kept = fit_keep(rows[-1], work, copied, tables)
        fitted.update({f: b for f, b in got.items() if f not in fitted})
    return fitted, kept


def _bytes(repo: Path, *args: str) -> bytes:
    r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(repo), capture_output=True, timeout=600)
    return r.stdout if r.returncode == 0 else b""


def opaque(repo: Path, revision: str, file: str) -> bool:
    """Whether a file at a revision can only be copied whole: binary, too large, or with a line
    longer than OPAQUE_LINE (a vendored or minified library, a picture, a font). A prose file's
    paragraphs are long lines and still text: its limit is OPAQUE_PROSE_LINE."""
    blob = _blob_id(repo, revision, file)
    if not blob:
        return False
    size = u._git("cat-file", "-s", blob, cwd=repo).stdout.strip()
    if size.isdigit() and int(size) > OPAQUE_SIZE:
        return True
    data = _bytes(repo, "cat-file", "blob", blob)
    if b"\0" in data[:8000]:
        return True
    limit = OPAQUE_PROSE_LINE if file.lower().endswith(PROSE) else OPAQUE_LINE
    return any(len(line) > limit for line in data.split(b"\n"))


def database_file(f: str) -> bool:
    """A file that says what the database is: a migration, a model, the schema."""
    return "/migrations/" in f or "/models/" in f or f.endswith("schema.sql")


def migration_file(f: str) -> bool:
    """A migration: what a database change copied exactly must keep byte for byte. A model or schema
    file may be merged beside this Rouh's own lines: the protected core's rehearsal runs this Rouh's
    own check that the models and the migrations agree (makemigrations --check) on the result."""
    return "/migrations/" in f and not test_file(f)


def classify(sha: str, parent: str, all_files: list[str], message: str) -> dict:
    """Database, security and which files are opaque. Opaque files' bytes are not read for words:
    three.js says "credentials", and that is not a change to how this Rouh keeps anyone's."""
    repo = master_repo()
    whole = [f for f in all_files if opaque(repo, sha, f) or opaque(repo, parent, f)]
    code = [f for f in all_files if f not in whole and (Path(f).name == ".env" or Path(f).suffix in (
        ".py", ".js", ".html", ".sh", ".toml", ".yml", ".yaml", ".json", ".ini", ".cfg", ".sql", ".env"))]
    # The code's own lines are read for security words; a library's licence ("Permission is hereby
    # granted") or a page of prose is not a security change. A test's lines still count for security
    # (a hardening's test may be the only place that says so), never for the database: a test's
    # made-up migration is not one. Its message always counts, its words and not the names in it.
    diff = _git("diff", "--no-ext-diff", parent, sha, "--", *code) if code else ""
    runs = [f for f in code if not test_file(f)]
    run_diff = _git("diff", "--no-ext-diff", parent, sha, "--", *runs) if runs else ""
    database = any(database_file(f) for f in all_files if not test_file(f))
    database = database or bool(re.search(r"\b(?:ALTER|CREATE|DROP)\s+(?:TABLE|INDEX|SCHEMA)\b", run_diff))
    security = bool(SENSITIVE.search(NAME_IN_MESSAGE.sub(" ", message)) or SENSITIVE.search(diff) or
                    any(f.startswith(SECURITY_PATHS) for f in all_files))
    return {"database": database, "security": security, "urgent": security, "opaque": whole,
            "classified": CLASSIFIED}


def record_start(b: dict, repo: Path | None = None) -> dict:
    """The starting version of a Rouh that carries Rouh's whole history (the Creator Rouh): the
    commit of shared main its code started from, written in the ledger as ``installed``.

    It is the protected core's first undo point, as shared main has it, when that point is in this
    Rouh's history; else the newest commit of shared main this Rouh's code contains, as the
    protected core keeps main fetched into /code (refs/upstream/heads/main). rouh-core went public
    on 7 November 2026 with a fresh history, so a first undo point from before then is on neither.
    {} when neither can be said; an existing record is never replaced."""
    doc = ledger()
    if doc.get("installed") or b.get("how") != "history":
        return doc if doc.get("installed") else {}
    code = u.code_dir()
    first = ""
    from . import guardface

    with contextlib.suppress(Exception):
        first = next((p.get("commit", "") for p in guardface.ask("points").get("points", [])
                      if p.get("n") == 1 and p.get("kind") == "first"), "")
    installed, how = "", ""
    if first and u._git("merge-base", "--is-ancestor", first, "HEAD", cwd=code).returncode == 0:
        if repo is not None and repo.exists():
            u._git("fetch", "-q", str(code), first, cwd=repo)
            installed = u._git("merge-base", first, "refs/heads/main", cwd=repo).stdout.strip()
        if not installed:
            installed = u._git("merge-base", first, "refs/upstream/heads/main", cwd=code).stdout.strip()
        how = "the protected core's first undo point, as shared main has it"
    if not installed:
        first = ""
        installed = u._git("merge-base", "HEAD", "refs/upstream/heads/main", cwd=code).stdout.strip()
        how = "the newest commit of shared main this Rouh's code contains"
    if not re.fullmatch(r"[0-9a-f]{40}", installed):
        return {}
    doc = {"v": 1, "installed": installed, "through": installed, "changes": [], "history": True,
           "history_first_point": first, "start_how": how, "start_at": time.time()}
    save(doc)
    return doc


def observe(release: dict, b: dict) -> None:
    """List released purposes before a press, without applying code or spending on a model."""
    if release.get("commit") in (ledger().get("seen"), ledger().get("looked")) or not u._guard():
        return
    if not u._run_lock.acquire(blocking=False):
        return
    try:
        scan(release, b, report=False)
    finally:
        u._run_lock.release()


def frontier(model: str) -> bool:
    """The bar follows the model standard, never a name guessed from the model's spelling."""
    from . import modelstandard

    bar = os.environ.get("ROUH_CODE_UPDATE_MODEL_TIER", "smart")
    if bar != "smart":
        raise u.Refused("The update model bar must be the frontier (Smart) tier.")
    return bool(model and model in modelstandard.tier_pick("smart"))


class PlanWait(u.Refused):
    """This Rouh's own plans cannot answer just now (a limit reached): the update waits for them."""


#: Where to go when neither plan is signed in here.
NO_PLAN = ("needs this Rouh's own Claude or ChatGPT plan, and neither is signed in here: sign in with Claude in "
           "Connections. It is never asked of a paid API key.")
#: Until when Claude Code's answers would be billed on top of the used-up plan, so none is asked.
_BILLED = {"until": 0.0}
#: The longest one question may take on a plan (`one/claude_ask.py`, MOST_SECONDS).
ASK_SECONDS = 600
#: When an update whose plan was at its limit is tried again: a Claude plan's session limit comes back within five hours.
PLAN_RETRY = 4 * 3600


def _org() -> str:
    from . import relay

    return str(getattr(relay.owner(), "org_id", "") or "")


def model_pick(org: str | None = None) -> list[str]:
    """The frontier models the Models page has for this use, in its order. Raises Refused without one."""
    from . import modeldefaults

    now = modeldefaults.Now(org or _org() or None)
    models = [m for m in now.candidates(modeldefaults.BY_ID[USE], now.choice(USE)) if frontier(m)]
    if not models:
        raise u.Refused("needs a frontier model")
    return models


def plan_roads(org: str) -> list[tuple[str, str]]:
    """Which of this Rouh's own plans the adapting job is asked on, first asked first: ("claude" or "codex",
    the model). Claude Code on the owner's Claude plan, then Codex on their ChatGPT plan with their consent.

    There is no other road. Petar, 28 December 2026, of a Rouh hardly used that spent $20 a day here: "it
    probably needs to go under their subscriptions. Not api calls". It is decided in this file, and not left to
    the LLM service, because this file runs over a Rouh's code from any earlier release (UPDATE_STEP), whose
    service would still ask the paid API."""
    from . import modeldefaults

    models = model_pick(org)
    claude_on, codex_on, codex_here, model_for = (
        _newer("claude_plan", "on"), _newer("codex_plan", "on"), _newer("codex_plan", "here"),
        _newer("codex_plan", "model_for"))
    roads = []
    claude = next((m for m in models if modeldefaults.company(m) == modeldefaults.ANTHROPIC), "")
    if claude and claude_on and claude_on() is True and time.time() >= _BILLED["until"]:
        roads.append(("claude", claude))
    if codex_on and codex_on() is True and codex_here(org):
        model = next((m for m in models if modeldefaults.company(m) == modeldefaults.OPENAI), "") \
            or model_for(models[0], org, USE)
        if frontier(model):
            roads.append(("codex", model))
    return roads


async def _plans_known() -> None:
    """Asks the worker now which plans are signed in, so a sign-in of a minute ago counts."""
    for module in ("claude_plan", "codex_plan"):
        know = _newer(module, "know")
        if know:
            await know(force=True)


def ask_plan(org: str, system: str, question: str, subject: str):
    """The adapting job's one question, on this Rouh's own plans (`plan_roads`): an `llm.Answer`. Raises
    PlanWait when a plan is there and at its limit, Refused when none can answer. Not a coroutine: which plan
    may be asked is read from the database, which Django refuses inside one."""
    from . import llm

    roads = plan_roads(org)
    if not roads:
        if time.time() < _BILLED["until"]:
            raise PlanWait("The Claude plan here is used up, and more would be billed on top of it, so this waits "
                           "until the plan is full again.")
        raise u.Refused(NO_PLAN)
    ask_codex, plan_out, codex_allowed = (_newer("codex_plan", "ask"), _newer("codex_plan", "plan_out") or (lambda _: False),
                                          _newer("codex_plan", "allowed") or (lambda *_: False))
    said = {"purpose": USE, "subject": subject, "org_id": org}
    why, limit = "", False
    for road, model in roads:
        try:
            if road == "claude":
                got = asyncio.run(llm.ask_claude_code(
                    model, llm.standard_effort(model, org), system=system, messages=question, timeout=ASK_SECONDS,
                    use=USE, subject=subject, said=said))
            else:
                got = asyncio.run(ask_codex(
                    model, system=system, messages=question, timeout=ASK_SECONDS, use=USE, subject=subject,
                    said=said, why=why or "Claude Code is not on a Claude plan here"))
        except llm.Cannot as exc:
            why = str(exc)
            limit = limit or plan_out(why)
            if road == "claude" and plan_out(why) and codex_allowed(USE, org):
                break  # The LLM service has already asked Codex once, for a use on the plan.
            continue
        if (got.usage or {}).get("overage"):
            # The plan is used up and Anthropic bills this answer on top of it: it is used, and no more are asked.
            until = float((got.usage or {}).get("resets_at") or 0)
            _BILLED["until"] = until if time.time() < until < time.time() + 8 * 86400 else time.time() + 3600
        return got
    if limit:
        raise PlanWait(f"This Rouh's own plan cannot answer just now, and it is never asked of a paid API key: {why[:300]}")
    raise u.Refused(f"The adapting job could not finish: {why[:400]}")


def _blob(repo: Path, revision: str, file: str) -> str:
    r = u._git("ls-tree", revision, "--", file, cwd=repo)
    return r.stdout.strip().split("\t", 1)[0]


def _blob_id(repo: Path, revision: str, file: str) -> str:
    """The blob's hash alone: what an exact copy must have."""
    got = _blob(repo, revision, file).split()
    return got[2] if len(got) == 3 else ""


def _merge(work: Path, here: str, base: str, theirs: str, name: str = "") -> bytes | None:
    """A three-way merge of one file's blobs: this Rouh's, the change's start and its end. The
    merged bytes, or None when the lines clash (and their words clash too, `_merge_fine`)."""
    r = subprocess.run(["git", "-c", "safe.directory=*", "merge-file", "--object-id", "-p", "-q", here, base, theirs],
                       cwd=str(work), capture_output=True, timeout=120)
    if r.returncode == 0:
        return r.stdout
    fine = _merge_fine(work, here, base, theirs, name)
    return fine if fine is not None else _merge_beside(work, here, base, theirs, name)


#: What one side of a clash adds, by name: a function, a class, a constant, or a key of a table.
ADDED_NAME = re.compile(rb"(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|class|function\*?|const|let|var)\s+([A-Za-z_$][\w$]*)"
                        rb"|[\"']?([A-Za-z_$][\w$.-]*)[\"']?\s*[:=](?![:=])")
MARKER = re.compile(rb"^(?:<{7}|\|{7}|={7}|>{7})(?:\s|$)", re.M)


def _added_names(block: bytes) -> set:
    """The names a block of added lines gives at its outermost level."""
    lines = [x for x in block.splitlines() if x.strip()]
    outer = min((len(x) - len(x.lstrip()) for x in lines), default=0)
    found = (ADDED_NAME.match(x.lstrip()) for x in lines if len(x) - len(x.lstrip()) == outer)
    return {m.group(1) or m.group(2) for m in found if m}


def _beside(here: bytes, base: bytes, theirs: bytes) -> bytes | None:
    """One clash in which one side only added whole lines and left the others as they were: both sides, the
    release's addition first. None when both changed the same line, or both added a thing of the same name."""
    if not base:
        return None if _added_names(here) & _added_names(theirs) else theirs + here
    for adds, other in ((here, theirs), (theirs, here)):
        # An empty side took these lines out: what was added among them has lost its place.
        if other and len(adds) > len(base) and (adds.startswith(base) or adds.endswith(base)):
            before, after = (b"", adds[len(base):]) if adds.startswith(base) else (adds[:-len(base)], b"")
            return None if _added_names(before + after) & (_added_names(other) - _added_names(base)) \
                else before + other + after
    return None


def _merge_beside(work: Path, here: str, base: str, theirs: str, name: str = "") -> bytes | None:
    """A three-way merge of one file's blobs where a clash is only two additions at the same place, or an
    addition right beside a line the other side changed: both are kept. None for any other clash.

    git calls it a clash when two sides add lines at one place, though neither touched a line of the other.
    Rouh is built by adding: a feature's page is one more line of urls.py, its script goes at the end of a
    module, its styles at the end of a sheet. So a Rouh whose nightly run had added one feature clashed with
    nearly every release, in lines its owner never saw, and each clash was a question to a model (28 December
    2026, of a Rouh hardly used: "why would there be so many clashes if they haven't really changed anything?").
    The whole result must still read as a file of its kind, and the protected core checks it like any other."""
    blobs = [_bytes(work, "cat-file", "blob", b) for b in (here, base, theirs)]
    if any(b"\0" in b or MARKER.search(b) for b in blobs):
        return None
    r = subprocess.run(["git", "-c", "safe.directory=*", "merge-file", "--object-id", "-p", "-q", "--diff3", "-L", "here",
                        "-L", "base", "-L", "theirs", here, base, theirs], cwd=str(work), capture_output=True, timeout=120)
    if not 0 < r.returncode < 128:
        return None
    out, at = [], 0
    for m in CLASH.finditer(r.stdout):
        fitted = _beside(*m.groups())
        if fitted is None:
            fitted = _fine_clash(*m.groups())
        if fitted is None:
            return None
        out += [r.stdout[at:m.start()], fitted]
        at = m.end()
    merged = b"".join([*out, r.stdout[at:]])
    return merged if not MARKER.search(merged) and _reads(merged, name, *blobs) else None


def _merge_long(work: Path, here: str, base: str, theirs: str, name: str = "") -> bytes | None:
    """The merge of a file with a line past OPAQUE_LINE: by clauses, and, where it is text with a few long lines
    among many, two additions at one place kept as in any other file. None for a clash, and for a library's.

    rouh/project/urls.py, the file `_merge_beside` was written for, has a line of 2,800 characters since it lists
    every section, so it was read as a library: a Rouh with one page address of its own beside a release's new one
    stopped there, and with no model to ask it was stuck (31 December 2026)."""
    fine = _merge_fine(work, here, base, theirs, name)
    if fine is not None or not all(_text(work, x) for x in (here, base, theirs)):
        return fine
    return _merge_beside(work, here, base, theirs, name)


def _fine_clash(*sides: bytes) -> bytes | None:
    """One clash whose sides changed different clauses of the same lines (`_merge_fine`), or None."""
    r = _clauses([FINE_CUT.sub(FINE_MARK, s) for s in sides])
    return r.stdout.replace(FINE_MARK, b"") if r.returncode == 0 else None


def _reads(data: bytes, name: str, here: bytes, base: bytes, theirs: bytes) -> bool:
    """Whether a merged file is still a file of its kind. One of a kind nothing here can read must at least
    close every bracket, as the release's does."""
    try:
        if name.endswith(".py"):
            compile(data, name, "exec")
            return True
        if name.endswith(".json"):
            json.loads(data)
            return True
    except (SyntaxError, ValueError):
        return False
    node = shutil.which("node") if name.endswith((".js", ".mjs")) else None
    if node:
        with tempfile.TemporaryDirectory(prefix="rouh-merge-") as tmp:
            module = re.search(rb"^(?:import|export)\b", data, re.M)
            path = Path(tmp) / ("merged.mjs" if module else "merged.cjs")
            path.write_bytes(data)
            return subprocess.run([node, "--check", str(path)], capture_output=True, timeout=120).returncode == 0
    if name.endswith((".md", ".txt")):
        return True

    def left_open(x: bytes) -> list[int]:
        return [x.count(a) - x.count(b) for a, b in ((b"{", b"}"), (b"(", b")"), (b"[", b"]"))]

    return all(d == (h + t - b if t or h or b else 0) for d, h, b, t in
               zip(left_open(data), left_open(here), left_open(base), left_open(theirs)))


#: Where `_merge_fine` cuts a line: after a clause (", ", "; "), a sentence (". "), an opening bracket
#: ("{ ", "( ", "[ ") or a line break written inside a string ("\n" as two characters, as a JSON file
#: keeps a long text).
FINE_CUT = re.compile(rb"(?<=, )|(?<=; )|(?<=\. )|(?<=[{(\[] )|(?<=\\n)")
#: Marks a cut `_merge_fine` made, and is taken out again after the merge.
FINE_MARK = b"\x1e\n"


def _text(repo: Path, blob: str) -> bool:
    """Whether a blob is UTF-8 text no larger than OPAQUE_TEXT whose long lines are a few among many
    (a JSON file of long texts), not a minified file, which is a few long lines and little else."""
    size = u._git("cat-file", "-s", blob, cwd=repo).stdout.strip()
    if not size.isdigit() or int(size) > OPAQUE_TEXT:
        return False
    data = _bytes(repo, "cat-file", "blob", blob)
    if b"\0" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    lines = data.split(b"\n")
    return sum(len(line) > OPAQUE_LINE for line in lines) * 20 <= len(lines)


#: One clash of `git merge-file --diff3 -L here -L base -L theirs`, by its three sides.
CLASH = re.compile(rb"<<<<<<< here\n(.*?)\|\|\|\|\|\|\| base\n(.*?)=======\n(.*?)>>>>>>> theirs\n", re.S)
NAME = re.compile(r"[A-Z][a-z]+")


def _names_only(merged: bytes, here_file: bytes = b"", base_file: bytes = b"", theirs_file: bytes = b"") -> bytes | None:
    """Every clash resolved to the release's side when this Rouh's side differs from where the change
    started only by one capitalised name in place of another, word for word; None when any clash is
    more than that.

    Shared main's history was rewritten on 25 November 2026 to take real people's names out ("Maria"
    became "Irena" in every commit), and a Rouh installed before keeps the old words: not an edit of
    its own, yet every later change of those lines clashed (eecf222e on a second Rouh, which takes
    them out altogether: "a family member's")."""
    import difflib

    # A name written in lower case ("maria received it", in a quote) counts when the same file writes
    # it as a name somewhere, capitalised, on its own side; or when it is a word of its side alone,
    # found nowhere in the other side's file nor in the release's (the rewrite put one word in place
    # of another all through, and the release took the line out).
    words = [set(re.findall(r"\w+", f.decode("utf-8", "replace"))) for f in (here_file, base_file, theirs_file)]

    def name(word: str, own: int) -> bool:
        if NAME.fullmatch(word):
            return True
        if not (word.isalpha() and word.islower()):
            return False
        return word.capitalize() in words[own] or (word not in words[1 - own] and word not in words[2])

    def swap_only(here: bytes, base: bytes) -> bool:
        a = re.findall(r"\w+|[^\w\s]", here.decode("utf-8", "replace"))
        b = re.findall(r"\w+|[^\w\s]", base.decode("utf-8", "replace"))
        ops = [op for op in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes() if op[0] != "equal"]
        return bool(ops) and all(tag == "replace" and i2 - i1 == j2 - j1 and
                                 all(name(x, 0) and name(y, 1) and x.lower() != y.lower()
                                     for x, y in zip(a[i1:i2], b[j1:j2]))
                                 for tag, i1, i2, j1, j2 in ops)

    clashes = list(CLASH.finditer(merged))
    if not clashes or not all(swap_only(m.group(1), m.group(2)) for m in clashes):
        return None
    out = CLASH.sub(lambda m: m.group(3), merged)
    return None if b"<<<<<<< " in out or b">>>>>>> " in out else out


#: Keys whose value is only a stamp of the version a JSON file is (rouh/rule_defaults_fallback.json's
#: "revision"): when both sides changed one, the release's is taken (`_merge_json`).
STAMPS = ("revision",)


class _Clash(Exception):
    pass


def _merge_json(blobs: list, name: str) -> bytes | None:
    """A three-way merge of a JSON file by its structure: objects key by key, a list of objects
    each with its own "key" (a rule) item by item, and anything else only where one side alone
    changed it; None when both changed the same value, but for a version stamp (STAMPS), where the
    release's is taken. Written back in the release's own layout, or None when that layout cannot
    be told. rouh/rule_defaults_fallback.json is the reason (a second Rouh, 12 December 2026): a rule's
    sentence of her own gene beside the release's new rules, and "revision" changed on both sides."""
    here, base, theirs = (json.loads(b.replace(FINE_MARK, b"")) for b in blobs)
    raw = blobs[2].replace(FINE_MARK, b"").decode("utf-8")
    layout = None
    for indent in (1, 2, 4, None):
        for ascii_ in (False, True):
            for end in ("\n", ""):
                if json.dumps(theirs, indent=indent, ensure_ascii=ascii_) + end == raw:
                    layout = (indent, ascii_, end)
    if layout is None:
        return None
    gone = object()

    def keyed(items) -> dict | None:
        if not isinstance(items, list) or not all(isinstance(i, dict) and isinstance(i.get("key"), str) for i in items):
            return None
        out = {i["key"]: i for i in items}
        return out if len(out) == len(items) else None

    def merge(b, h, t, key=""):
        if h == t:
            return h
        if h == b:
            return t
        if t == b:
            return h
        if isinstance(h, dict) and isinstance(t, dict) and isinstance(b, dict):
            out = {}
            for k in list(t) + [k for k in h if k not in t]:
                v = merge(b.get(k, gone), h.get(k, gone), t.get(k, gone), k)
                if v is not gone:
                    out[k] = v
            return out
        kb, kh, kt = keyed(b), keyed(h), keyed(t)
        if kb is not None and kh is not None and kt is not None:
            order = [i["key"] for i in t] + [i["key"] for i in h if i["key"] not in kt]
            out = []
            for k in order:
                v = merge(kb.get(k, gone), kh.get(k, gone), kt.get(k, gone))
                if v is not gone:
                    out.append(v)
            return out
        if all(isinstance(x, list) and all(isinstance(i, str) for i in x) and len(set(x)) == len(x) for x in (b, h, t)):
            # A list of names (a gene's files): each side's own additions and removals.
            return [i for i in t if i in h or i not in b] + [i for i in h if i not in t and i not in b]
        if key in STAMPS and not isinstance(t, (dict, list)) and t is not gone:
            return t
        raise _Clash(key)

    try:
        merged = merge(base, here, theirs)
    except _Clash:
        return None
    indent, ascii_, end = layout
    return (json.dumps(merged, indent=indent, ensure_ascii=ascii_) + end).encode("utf-8")


def _clauses(sides: list) -> subprocess.CompletedProcess:
    """git's merge of three texts, this Rouh's, the change's start and its end, each cut at its clauses."""
    with tempfile.TemporaryDirectory(prefix="rouh-merge-") as folder:
        paths = []
        for label, data in zip(("here", "base", "theirs"), sides):
            path = Path(folder) / label
            path.write_bytes(data)
            paths.append(str(path))
        return subprocess.run(["git", "merge-file", "-p", "-q", "--diff3", "-L", "here", "-L", "base", "-L", "theirs",
                               *paths], capture_output=True, timeout=120)


def _merge_fine(work: Path, here: str, base: str, theirs: str, name: str = "") -> bytes | None:
    """A three-way merge of one file's blobs by clauses rather than whole lines; None when even
    those clash, or when the result is not a valid file of its kind.

    A Rouh far behind shared main (Ilina's, 12 December 2026: 541 changes) has lines of its own in
    files shared main changes again and again: a gene of its own adds a name to a line of exports,
    or a rule's sentence to rouh/rule_defaults_fallback.json, whose rules are each one line of
    thousands of characters (so it was copy-whole only, and every change of it waited for good).
    git merges whole lines, so a change of another part of the same line was a clash that only the
    adapting job could take. Cut at clauses, the two edits are on lines of their own: git merges
    them exactly as it merges lines, and where they are still the same words it is still a clash.
    The cuts are taken out again, so nothing but the two sides' own edits changes. A merged Python
    file must still compile, and a JSON file still parse."""
    blobs = []
    for blob in (here, base, theirs):
        data = _bytes(work, "cat-file", "blob", blob)
        if not data or b"\0" in data or FINE_MARK[:1] in data:
            return None
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        blobs.append(FINE_CUT.sub(FINE_MARK, data))
    r = _clauses(blobs)
    out = r.stdout if r.returncode == 0 else _names_only(r.stdout, *blobs) if r.returncode > 0 else None
    if out is None:
        return _merge_json(blobs, name) if name.endswith(".json") else None
    merged = out.replace(FINE_MARK, b"")
    try:
        if name.endswith(".py"):
            compile(merged, name, "exec")
        elif name.endswith(".json"):
            json.loads(merged)
    except (SyntaxError, ValueError):
        return None
    return merged


#: The release being taken, while advance walks it: [its commit].
_END: list[str] = []


# --- Code a release moved to other files ------------------------------------------------------------
#
# 30 December 2026: a release cut rouh/objecttree.py, 2,500 lines, into nine files, and a Rouh with a change
# of its own in it could not take the release. git compares a file with the same file, so to it every moved
# line was taken out, and a line of this Rouh's own among them a clash. The model asked to fit it saw the old
# file in excerpts, and could not touch the files the code had moved to, which were locked as exact copies;
# all it could do was write the old file anew, which is refused for a file it read in parts, and stays refused.
#
# So the release's own files are the ground, and this Rouh's changes to the old file are what is moved: each is
# looked for by the lines around it in every file the release put that code in, and laid there (`carry`). A
# Python name a carried line needs is imported where it now stands. All of a file's changes find their place, or
# those that did are put there and a model is given only the rest (`own_changes_left` in `brief`), with the
# places the code moved to open to small exact edits. Nothing of this Rouh's own is ever left out in silence.

#: Lines of the code around a change that are compared, each way.
AROUND = 10
#: The fewest telling lines (`_telling`) that say a place is the same place.
ENOUGH = 3


class Own(NamedTuple):
    """One change of this Rouh's own in a file: lines `at` to `to` of what the file was, and what stands there now."""
    at: int
    to: int
    now: tuple


class Carried(NamedTuple):
    files: dict        # {path: bytes, or None for a file the release took out}: the release's, with what found its place
    left: list         # [(Own, [(path, line)])]: what did not, with the nearest places the code around it went to
    notes: list        # what a model must still see to, in words

    @property
    def whole(self) -> bool:
        return not self.left and not self.notes


def _telling(line: str) -> bool:
    return len(re.sub(r"\W", "", line)) >= 5


def _lines(data: bytes) -> list[str] | None:
    try:
        return None if b"\0" in data else data.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        return None


def own_changes(work: Path, was: str, here: str, lines: list[str]) -> list[Own]:
    """What this Rouh changed in a file, from its two blobs; `lines` is the file as it is here."""
    said = u._git("diff", "--no-ext-diff", "--no-color", "--diff-algorithm=histogram", "-U0", was, here, cwd=work, check=True).stdout
    out = []
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", said, re.M):
        a, n, c, k = (int(x) if x is not None else 1 for x in m.groups())
        a, c = a - (n > 0), c - (k > 0)          # git counts from 1, and names the line before for none
        out.append(Own(a, a + n, tuple(lines[c:c + k])))
    return out


def _same(x: list[str], y: list[str], i: int, j: int, step: int) -> int:
    n = 0
    while n < AROUND and 0 <= i < len(x) and 0 <= j < len(y) and x[i] == y[j]:
        n, i, j = n + 1, i + step, j + step
    return n


def _places(own: Own, was: list[str], there: list[str], where: dict, middle: list[str]) -> list[tuple[int, int]]:
    """[(how many telling lines agree, line)] of each place in `there` where `middle`, what stood in the place of
    a change, stands between the same lines as in `was`."""
    n, out = len(middle), []
    if n:
        mark = next((i for i, x in enumerate(middle) if _telling(x)), 0)
        at = [p - mark for p in where.get(middle[mark], [])]
        at = [p for p in at if p >= 0 and there[p:p + n] == middle]
    else:
        at = [p + 1 for p in where.get(was[own.at - 1], [])] if own.at else [0]
    for p in at:
        before, after = _same(was, there, own.at - 1, p - 1, -1), _same(was, there, own.to, p + n, 1)
        if not n and not (before or not own.at) or not n and not after:
            continue
        told = was[own.at - before:own.at] + middle + was[own.to:own.to + after]
        score = sum(map(_telling, told))
        if score >= ENOUGH and (before or after):
            out.append((score, p))
    return out


def _after_block(own: Own, was: list[str], there: list[str], where: dict) -> list[tuple[int, int]]:
    """As `_places`, for whole functions added between two that the release put in different files: right after the
    one before them."""
    code = [x for x in own.now if x.strip()]
    last = next((i for i in range(own.at - 1, -1, -1) if was[i].strip()), None)
    if own.to != own.at or last is None or not code:
        return []
    deep = min(len(x) - len(x.lstrip()) for x in code)

    def outside(lines: list[str], i: int) -> bool:
        x = next((x for x in lines[i:] if x.strip()), "")
        return len(x) - len(x.lstrip()) <= deep

    if not re.match(r"\s*(?:@|(?:async )?def |class )", code[0]) or len(code[0]) - len(code[0].lstrip()) != deep or \
            not outside(was, own.to):
        return []
    out = []
    for p in where.get(was[last], []):
        score = sum(map(_telling, was[last + 1 - _same(was, there, last, p, -1):last + 1]))
        if score >= ENOUGH and outside(there, p + 1):
            out.append((score, p + 1))
    return out


def _block(own: Own, there: list[str], p: int) -> tuple:
    """Whole functions, with the blank lines Python code has between them, for right after line p."""
    code = list(own.now)
    while code and not code[0].strip():
        code.pop(0)
    while code and not code[-1].strip():
        code.pop()
    return ("",) * (1 if code[0][:1].isspace() else 2) + tuple(code)


def moved_to(work: Path, base: str, theirs: str, f: str) -> list[str]:
    """The files a release put code of `f` in, or [] when it did not move any: lines gone from `f` that stand,
    new, in others."""
    was = _bytes(work, "cat-file", "blob", _blob_id(work, base, f)).split(b"\n")
    now = set(_bytes(work, "cat-file", "blob", _blob_id(work, theirs, f)).split(b"\n")) if _blob_id(work, theirs, f) else set()
    gone = {x for x in was if x not in now and _telling(x.decode("utf-8", "replace"))}
    if len(gone) < ENOUGH:
        return []
    out, found = [], set()
    told = u._git("diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=AM", base, theirs, cwd=work, check=True).stdout.split("\0")
    for meta, other in zip(told[::2], told[1::2]):
        _, _, old, new, _ = meta.lstrip(":").split()
        if other == f or Path(other).suffix != Path(f).suffix or migration_file(other):
            continue
        here = gone.intersection(_bytes(work, "cat-file", "blob", new).split(b"\n"))
        if len(here) >= ENOUGH and set(old) != {"0"}:
            here -= set(_bytes(work, "cat-file", "blob", old).split(b"\n"))
        if len(here) >= ENOUGH:
            out.append(other)
            found |= here
    return out if len(found) * 3 >= len(gone) else []


def carry(work: Path, f: str, base: str, here: str, theirs: str, now: dict | None = None, shut: tuple = ()) -> Carried | None:
    """This Rouh's own changes to `f` laid over the release, where the release moved that code; None when it moved
    none of it. `base`, `here` and `theirs` are the commits the release started from, this Rouh's and the
    release's; `now` what a file already is in the merge ({path: bytes}), else the release's own; `shut` the files
    whose own lines clash too, where nothing is laid."""
    b, h = _blob_id(work, base, f), _blob_id(work, here, f)
    if not b or not h or migration_file(f):
        return None
    was, mine = (_lines(_bytes(work, "cat-file", "blob", x)) for x in (b, h))
    places = [x for x in moved_to(work, base, theirs, f) if x not in shut] if was and mine else []
    if not places:
        return None
    now = now or {}
    there: dict = {}
    for name in ([f] if _blob_id(work, theirs, f) else []) + places:
        data = now[name] if now.get(name) is not None else _bytes(work, "cat-file", "blob", _blob_id(work, theirs, name))
        there[name] = _lines(data) or []
    index: dict = {}
    for name, lines in there.items():
        for i, x in enumerate(lines):
            index.setdefault(name, {}).setdefault(x, []).append(i)
    python = f.endswith(".py")
    given = _imports("\n".join(mine)) if python else None
    if python and given is None:
        return None
    imports = [_imports("\n".join(was)) or {}, given or {}]
    whole = [x.encode() for x in ("\n".join(mine), "\n".join(was), "\n".join("\n".join(v) for v in there.values()))]
    laid: dict = {name: [] for name in there}
    left, notes = [], []
    for own in own_changes(work, b, h, mine):
        old = was[own.at:own.to]
        if python and _only_imports(old, imports[0]) and _only_imports(list(own.now), imports[1]):
            continue                    # An import is wanted where the code that needs it now is (`_names`).
        found = [(s, name, p, len(old), own.now) for name, lines in there.items()
                 for s, p in _places(own, was, lines, index.get(name, {}), old)]
        found = found or [(s, name, p, 0, _block(own, lines, p)) for name, lines in there.items() if python
                          for s, p in _after_block(own, was, lines, index.get(name, {}))]
        found.sort(key=lambda x: -x[0])
        if found and (len(found) == 1 or found[0][0] > found[1][0]):
            _, name, p, n, text = found[0]
            laid[name].append((p, n, text))
            continue
        if any(map(_telling, own.now)) and any(
                _places(own, was, lines, index.get(name, {}), list(own.now)) for name, lines in there.items()):
            continue                    # The release has this very change too.
        if old and _names_only(_as_clash(own.now, old), *whole) is not None:
            continue                    # Another person's name in the same words: the release's (`_names_only`).
        left.append((own, _near(own, was, there, index)))
    files: dict = {}
    for name, puts in laid.items():
        lines, puts = list(there[name]), sorted(puts, key=lambda x: (x[0], x[1]))
        if any(p + n > q for (p, n, _), (q, _, _) in zip(puts, puts[1:])):
            return None                 # Two changes at one place, which each stood apart before.
        for p, n, text in reversed(puts):
            lines[p:p + n] = text
        if puts:
            files[name] = "\n".join(lines).encode()
    if f not in files:
        files[f] = "\n".join(there[f]).encode() if f in there else None
    if python:
        notes += _names(work, f, theirs, here, files, {k: "\n".join(v).encode() for k, v in there.items()}, "\n".join(mine), imports)
    elif Path(f).suffix in (".js", ".mjs"):
        notes += _script_names(files, there, laid, mine)
    for name, data in files.items():
        if data is not None and data != "\n".join(there.get(name, [])).encode() and not _still_reads(data, name, there[name], laid[name], was, mine):
            notes.append(f"{name} no longer reads as a file of its kind with this Rouh's own lines in it")
    return Carried(files, left, notes)


def _as_clash(here, was) -> bytes:
    """One change of this Rouh's own as `_names_only` reads a clash."""
    def text(x) -> str:
        return "".join(line + "\n" for line in x)

    return f"<<<<<<< here\n{text(here)}||||||| base\n{text(was)}=======\n{text(was)}>>>>>>> theirs\n".encode()


def _near(own: Own, was: list[str], there: dict, index: dict) -> list[tuple[str, int]]:
    """Where the code around a change that found no place of its own went: up to three (file, line), the nearest first."""
    votes: dict = {}
    for far in range(3 * AROUND):
        for i in {own.at - 1 - far, own.at + far}:
            if 0 <= i < len(was) and _telling(was[i]):
                for name in there:
                    at = index.get(name, {}).get(was[i], [])
                    if len(at) == 1:
                        votes.setdefault(name, []).append(at[0])
    return [(name, at[0] + 1) for name, at in sorted(votes.items(), key=lambda x: -len(x[1]))[:3]]


def _still_reads(data: bytes, name: str, before: list[str], laid: list, was: list[str], mine: list[str]) -> bool:
    if Path(name).suffix in (".py", ".json", ".js", ".mjs"):
        return _reads(data, name, b"", b"", b"")
    ground = "\n".join(before).encode()          # Of any other kind, it opens and closes as many brackets more as the own lines do.
    taken = "\n".join("\n".join(before[p:p + n]) for p, n, _ in laid).encode()
    put = "\n".join("\n".join(text) for _, _, text in laid).encode()
    return all(data.count(x) == ground.count(x) - taken.count(x) + put.count(x) for x in (b"{", b"}", b"(", b")")) and \
        put.count(b"{") - put.count(b"}") == taken.count(b"{") - taken.count(b"}")


# The names a carried line needs.


def _statements(tree: ast.Module) -> list:
    """The statements that run when a module is imported, those inside an if, a try or a with among them."""
    out, todo = [], list(tree.body)
    while todo:
        node = todo.pop(0)
        out.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for part in ("body", "orelse", "finalbody"):
                todo += [x for x in getattr(node, part, []) if isinstance(x, ast.stmt)]
            todo += [x for h in getattr(node, "handlers", []) for x in h.body]
    return out


def _parsed(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


def _imports(text: str) -> dict | None:
    """{name: (the line that imports it, the lines its statement takes)} of a module; None when it is not Python."""
    tree = _parsed(text)
    if tree is None:
        return None
    out = {}
    for node in _statements(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                given = a.name + (f" as {a.asname}" if a.asname else "")
                line = f"import {given}" if isinstance(node, ast.Import) else \
                    f"from {'.' * node.level}{node.module or ''} import {given}"
                out[a.asname or a.name.split(".")[0]] = (line, "\n".join(text.split("\n")[node.lineno - 1:node.end_lineno]))
    return out


def _only_imports(lines: list[str], imports: dict) -> bool:
    """Whether every line of a change is part of an import statement."""
    held = {x for _, whole in imports.values() for x in whole.split("\n")}
    return all(not x.strip() or x in held for x in lines)


def _given(tree: ast.Module) -> set:
    """The names a module makes itself: its functions, classes and values, never what it imports."""
    out = set()
    for node in _statements(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(node.name)
        elif not isinstance(node, (ast.Import, ast.ImportFrom)):
            own = [node] if not hasattr(node, "body") else [getattr(node, x) for x in ("target", "items") if hasattr(node, x)]
            for part in own:
                for one in part if isinstance(part, list) else [part]:
                    out |= {x.id for x in ast.walk(one) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
                    out |= {x.optional_vars.id for x in [one] if isinstance(getattr(x, "optional_vars", None), ast.Name)}
    return out


def _wanted(text: str, name: str) -> set:
    """The names a module uses and neither makes, imports nor finds in Python itself."""
    tree = _parsed(text)
    if tree is None:
        return set()
    used, todo = set(), [symtable.symtable(text, name, "exec")]
    while todo:
        table = todo.pop()
        todo += table.get_children()
        used |= {s.get_name() for s in table.get_symbols() if s.is_referenced() and (s.is_global() or table.get_type() == "module")}
    return used - _given(tree) - set(_imports(text) or {}) - set(dir(builtins)) - {"__file__", "__path__", "__class__"}


def _rebound(tree: ast.Module) -> set:
    """The module's own values that a function of it sets again (`global`): a copy imported elsewhere would go stale."""
    return {n for x in ast.walk(tree) if isinstance(x, ast.Global) for n in x.names}


def _reaches(texts: dict, start: str, end: str) -> bool:
    """Whether importing `start` imports `end`, among these files of one folder."""
    stems = {Path(k).stem: k for k in texts}
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name == end:
            return True
        if name in seen or not texts.get(name):
            continue
        seen.add(name)
        for node in _statements(_parsed(texts[name].decode()) or ast.Module([], [])):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                named = [node.module] if node.module else [a.name for a in node.names]
                todo += [stems[x] for x in named if x in stems]
    return False


def _with_import(text: str, line: str) -> str:
    """The module with one more import, after the last of those it begins with."""
    lines, last = text.split("\n"), 0
    for i, node in enumerate(_parsed(text).body):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            last = node.end_lineno
        elif not i and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            last = node.end_lineno
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            break
    return "\n".join([*lines[:last], line, *lines[last:]])


def _used_in(work: Path, rev: str, name: str, but: set) -> list[str]:
    r = u._git("grep", "-lwF", "-e", name, rev, "--", "*.py", cwd=work)
    return [x for x in (y.partition(":")[2] for y in r.stdout.splitlines()) if x not in but]


def _names(work: Path, f: str, theirs: str, here: str, files: dict, ground: dict, mine: str, imports: list) -> list[str]:
    """Each name a carried line needs, imported in the file it now stands in (`files` is changed); what could not be, in words."""
    notes: list[str] = []
    for _ in range(4):
        texts, more = {**ground, **files}, False
        trees = {k: _parsed(v.decode()) for k, v in texts.items() if v is not None}
        if not all(trees.values()):
            return notes + ["the carried lines do not read as Python where they now stand"]
        for name in [k for k, v in files.items() if v is not None]:
            text = files[name].decode()
            for want in sorted(_wanted(text, name) - _wanted(ground[name].decode(), name)):
                makers = [k for k, t in trees.items() if want in _given(t)]
                line = ""
                if want in imports[1] and Path(name).parent == Path(f).parent:
                    line = imports[1][want][0]
                elif len(makers) == 1 and Path(makers[0]).parent == Path(name).parent and want not in _rebound(trees[makers[0]]) \
                        and not _reaches(texts, makers[0], name):
                    line = f"from .{Path(makers[0]).stem} import {want}"
                if line:
                    text, more = _with_import(text, line), True
                else:
                    said = f"{name} now uses {want}" + (f", which is in {', '.join(makers)}" if makers else "")
                    notes += [said] if said not in notes else []
            files[name] = text.encode()
        if not more:
            break
    for name in [k for k, v in files.items() if v is not None and k in ground]:
        old, new = _given(_parsed(ground[name].decode())), _given(_parsed(files[name].decode()))
        for gone in sorted(old - new):
            if _used_in(work, theirs, gone, {name}):
                notes.append(f"this Rouh took {gone} out, and the release uses it outside {name}")
        for added in sorted(new - old) if name != f else ():
            # Others reach it by the old file's name, as they did here.
            if not _used_in(work, here, added, {f}):
                continue
            if files.get(f) is None:
                notes.append(f"{added} is in {name} now, and other files here look for it in {f}, which the release took out")
            elif added not in _imports(files[f].decode()):
                files[f] = _with_import(files[f].decode(), f"from .{Path(name).stem} import {added}  # noqa: F401").encode()
    # An import this Rouh added that no carried line needs is for others who reach it by the old file's name.
    for added in sorted(set(imports[1]) - set(imports[0])):
        if files.get(f) is not None and Path(f).name != "__init__.py" and \
                not any(v and added in (_imports(v.decode()) or {}) for v in files.values()) and _used_in(work, here, added, {f}):
            files[f] = _with_import(files[f].decode(), imports[1][added][0] + "  # noqa: F401").encode()
    return notes


SCRIPT_NAME = re.compile(r"^(?:export\s+)?(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)", re.M)
SCRIPT_IMPORT = re.compile(r"^import\s+([^;'\"]*?)\s+from\b", re.M | re.S)


def _script_top(text: str) -> set:
    """The names at the top of a script: what it makes and what it imports."""
    return set(SCRIPT_NAME.findall(text)) | {x for m in SCRIPT_IMPORT.finditer(text) for x in re.findall(r"[A-Za-z_$][\w$]*", m[1])} - {"as"}


def _script_names(files: dict, there: dict, laid: dict, mine: list[str]) -> list[str]:
    """What a script's carried lines use of its old file that the new one does not have: a script says so only when it runs."""
    known, notes = _script_top("\n".join(mine)), []
    for name, puts in laid.items():
        used = {x for _, _, text in puts for x in re.findall(r"(?<![.\w$])[A-Za-z_$][\w$]*", "\n".join(text))}
        missing = (used & known) - _script_top((files.get(name) or b"").decode())
        notes += [f"{name} now uses {', '.join(sorted(missing))}, which it does not import"] if missing else []
        made = set(SCRIPT_NAME.findall("\n".join("\n".join(t) for _, _, t in puts))) - _script_top("\n".join(there[name]))
        lost = {x for x in made for other, v in files.items() if other != name and v and re.search(rf"(?<![.\w$]){re.escape(x)}\b", v.decode())}
        notes += [f"{', '.join(sorted(lost))} is in {name} now, and is used in another file"] if lost else []
    return notes


def still_reached(work: Path, base: str, ours: str, theirs: str, read) -> dict:
    """A file of this Rouh's own that takes a name from a file whose code the release moved still finds it:
    {path: bytes} of the files changed for that. `read(path)` is a file as merged, None for none.

    That own file is no clash, so nothing else looks at it, and it stops this Rouh's start: `from .objecttree
    import _skip`, where the release kept in objecttree.py only the names its own files take from it."""
    mine = u._git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=AM", base, ours, "--", "*.py", cwd=work, check=True).stdout.split("\0")
    cut = u._git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=MD", base, theirs, "--", "*.py", cwd=work, check=True).stdout.split("\0")
    cut = {str(Path(f).with_suffix("")).replace("/", "."): f for f in cut if f and not migration_file(f) and not test_file(f)}
    asked: dict = {}                    # {the cut file: {name: [(own file, its statement)]}}
    for f in filter(None, mine):
        tree = _parsed((read(f) or b"").decode("utf-8", "replace"))
        package = list(Path(f).parent.parts)
        known = {}
        for node in ast.walk(tree) if tree else ():
            if isinstance(node, ast.ImportFrom):
                at = ".".join([*(package[:len(package) - node.level + 1] if node.level else []), *([node.module] if node.module else [])])
                for a in node.names:
                    if at in cut:
                        asked.setdefault(cut[at], {}).setdefault(a.name, []).append((f, node))
                    elif f"{at}.{a.name}" in cut:
                        known[a.asname or a.name] = cut[f"{at}.{a.name}"]
        for node in ast.walk(tree) if known else ():
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in known:
                asked.setdefault(known[node.value.id], {}).setdefault(node.attr, []).append((f, None))
    out: dict = {}
    for f, names in asked.items():
        was, now = _parsed(_bytes(work, "cat-file", "blob", _blob_id(work, base, f)).decode("utf-8", "replace")), out.get(f) or read(f)
        if was is None or now is None:
            continue
        had, has = _given(was), _parsed(now.decode())
        lost = {n for n in names if n in had} - (_given(has) | set(_imports(now.decode()) or {}) if has else set())
        texts = {k: read(k) for k in moved_to(work, base, theirs, f)} if lost else {}
        for name in sorted(lost):
            makers = [k for k, v in texts.items() if v and (t := _parsed(v.decode())) and name in _given(t)]
            if len(makers) == 1 and Path(makers[0]).parent == Path(f).parent:
                now = _with_import(now.decode(), f"from .{Path(makers[0]).stem} import {name}  # noqa: F401").encode()
                out[f] = now
    return out


def failure_said(exc: BaseException, most: int = 600) -> str:
    """What a failed model call said, from the provider's own error body when there is one: its
    status, type and message, such as "400 invalid_request_error: prompt is too long ..."."""
    body = getattr(exc, "body", None)
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict) and error.get("message"):
        text = f"{error.get('type') or 'error'}: {error['message']}"
    elif isinstance(body, dict) and body.get("message"):
        text = str(body["message"])
    else:
        text = str(getattr(exc, "message", "") or exc or "")
    head = f"{type(exc).__name__}" + (f" {status}" if status else "")
    return (f"{head}: {text}" if text else head)[:most]


#: The fixed proof of a database change copied exactly: after the protected core's rehearsal (and its
#: real migration), no migration of the code is left unapplied. The core runs it on the copies, with
#: the check user's rights only; the core itself checks every table's rows were kept, and runs this
#: Rouh's own checks on the migrated copy with the new code and with the code still running.
EXACT_DB_PROOF = """import sys
import django
django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
left = MigrationExecutor(connection)
left = left.migration_plan(left.loader.graph.leaf_nodes())
print("ROUH-PROOF unapplied migrations:", [str(m) for m, _ in left])
sys.exit(1 if left else 0)
"""


def exact_database(said: str) -> dict:
    """The plan of a database change copied exactly: no table renamed (every existing table and
    column must keep its rows), the fixed proof, and the restore path the core keeps."""
    return {"reason": said + " A database change copied exactly: the protected core rehearsed its migration on a "
                             "full copy of this Rouh's database, checked every table kept its rows, and ran this "
                             "Rouh's own checks on it before migrating for real.",
            "proof": EXACT_DB_PROOF, "exact_database": True,
            "database_plan": {"tables": {}, "columns": {},
                              "restore": "Put back the undo point before this change, then restore the protected "
                                         "backup taken just before the migration (immediately-before.dump) into a "
                                         "new database and switch to it."}}


#: The protected core's refusal of a migration the code still running cannot use (expand and contract).
NOT_EXPANDED = "cannot use the migrated copy"


#: A default given as a callable that makes an empty value, and the constant the column keeps
#: instead (`expand_migration`): 0287_watch_again_tags adds JSONFields with default=list.
EMPTY_DEFAULTS = {"list": "[]", "dict": "{}"}


def expand_migration(text: str) -> str | None:
    """A released migration fitted so the code still running can use the database it makes, with
    Django's own view of the schema left exactly the release's; None when there is nothing to fit.

    Django adds a column with a default and then drops that default from the database, so code from
    before the column, still running while the new undo point is checked and until it starts, cannot
    insert a row any more: "null value in column ... violates not-null constraint". The protected core
    rehearses exactly that (its "expand and contract" check), and on a second Rouh, 12 December 2026,
    it refused 5039cb52's `kind` of trial_requests for that reason, as it would every released
    migration written the same way. Each such AddField, of a constant default and no db_default, is
    made a SeparateDatabaseAndState: Django's state gets the release's own AddField, untouched, so the
    models and migrations agree as on shared main, and the database gets the same field with the
    default kept on the column as well, which the old code's inserts then take."""
    import ast

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    lines = text.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))

    def at(node, end=False):
        return starts[(node.end_lineno if end else node.lineno) - 1] + (node.end_col_offset if end else node.col_offset)

    edits = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "AddField"):
            continue
        field = next((k.value for k in node.keywords if k.arg == "field"), None)
        if field is None and len(node.args) >= 3:
            field = node.args[2]  # AddField("model", "name", models.X(...)), as 0310_link_invite_kept has it
        if not isinstance(field, ast.Call):
            continue
        given = {k.arg: k.value for k in field.keywords}
        default = given.get("default")
        if isinstance(default, ast.Constant) and default.value is not None:
            kept = repr(default.value)
        elif isinstance(default, ast.Name) and default.id in EMPTY_DEFAULTS:
            kept = EMPTY_DEFAULTS[default.id]  # a JSONField's default=list or dict: '[]' or '{}' on the column
        else:
            continue
        if "db_default" in given or (isinstance(given.get("null"), ast.Constant) and given["null"].value is True):
            continue
        whole = text[at(node):at(node, True)]
        before = text[at(field):at(default)]
        cut = before.rfind("default")
        fitted_field = text[at(field):at(field) + cut] + "db_default=" + kept + ", " \
            + text[at(field) + cut:at(field, True)]
        database = text[at(node):at(field)] + fitted_field + text[at(field, True):at(node, True)]
        edits.append((at(node), at(node, True), "migrations.SeparateDatabaseAndState(\n"
                      "            state_operations=[" + whole + "],\n"
                      "            database_operations=[" + database + "])"))
    if not edits:
        return None
    for start, end, said in sorted(edits, reverse=True):
        text = text[:start] + said + text[end:]
    try:
        compile(text, "migration", "exec")
    except SyntaxError:
        return None
    return text


_RELEASED: dict = {}


def fitted_migrations() -> dict:
    """{path: the released blob} of every migration this Rouh took fitted (`expand_migration`,
    `keep_migration`) or adapted from a released change of the same name.

    An adapted one counts too: on a second Rouh, 12 December 2026, the adapting job took b0f268de by
    writing 0297_trial_outside_screens its own way, and from then on every later database change was
    read as meeting a schema of this Rouh's own (`own_schema`) and sent to the adapting job, though its
    migrations were shared main's next ones. The protected core still rehearses each of them on a copy
    of the database and checks that the models and migrations agree."""
    out: dict = {}
    for row in ledger().get("changes", []):
        if row.get("status") not in TAKEN:
            continue
        if row.get("status") == "adapted" and row.get("database"):
            for f in row.get("files", []):
                if migration_file(f) and f.endswith(".py"):
                    key = (row["master"], f)
                    if key not in _RELEASED:
                        r = u._git("rev-parse", "--verify", "-q", f"{row['master']}:{f}", cwd=master_repo())
                        _RELEASED[key] = r.stdout.strip() if r.returncode == 0 else ""
                    if _RELEASED[key]:
                        out[f] = _RELEASED[key]
        out.update(row.get("fitted") or {})
    return out


def fit_expand(row: dict, work: Path, copied: dict) -> dict:
    """The change's exactly copied migrations fitted by `expand_migration` in work; {path: released
    blob} of each one fitted, {} when none needed it."""
    out = {}
    for f, blob in copied.items():
        if not blob or "/migrations/" not in f or not f.endswith(".py") or test_file(f):
            continue
        fitted = expand_migration((work / f).read_text())
        if fitted is not None:
            (work / f).write_text(fitted)
            u._git("add", "--", f, cwd=work, check=True)
            out[f] = blob
    return out


#: The protected core's refusal of a migration that changes rows already there, table by table.
CHANGED_ROWS = re.compile(r"([\w.]+): the migration lost or changed existing memory")


def keep_migration(text: str, tables: list[str], number: str) -> tuple[str, dict] | None:
    """A released migration fitted to keep a copy of each table it changes the rows of, as they were,
    before it runs: `<table>_before_<number>`, made by its first operation and dropped by its reverse;
    the text and {table: its copy} for the plan's destinations, or None when it cannot be fitted.

    The protected core takes a migration only when every row of every table is still somewhere
    afterwards ("Never discard existing data: preserve an old representation in an archive column or
    table when transforming it"), so a released data migration that rewrites values is refused on a
    Rouh that has such rows: 0297_trial_outside_screens rewrote trial_problems.screen on a second Rouh,
    12 December 2026. The copy is that archive, named in the plan as where the old rows went; Django's
    schema is unchanged (a RunSQL), and the table itself goes on as the release has it."""
    import ast

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    ops = next((n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.List)
                and any(isinstance(t, ast.Name) and t.id == "operations" for t in n.targets)), None)
    if ops is None:
        return None
    keep, sql = {}, []
    for table in tables:
        schema, _, name = table.rpartition(".")
        copy = f"{name}_before_{number}"[:63]
        if not re.fullmatch(r"\w+", name) or (schema and not re.fullmatch(r"\w+", schema)):
            return None
        where = f'"{schema}".' if schema else ""
        keep[table] = (schema + "." if schema else "") + copy
        sql.append("            migrations.RunSQL(%r, %r),\n" % (
            f'CREATE TABLE {where}"{copy}" AS TABLE {where}"{name}"', f'DROP TABLE IF EXISTS {where}"{copy}"'))
    lines = text.splitlines(keepends=True)
    at = sum(len(x) for x in lines[:ops.lineno - 1]) + ops.col_offset + 1
    fitted = text[:at] + "\n" + "".join(sql) + text[at:]
    try:
        compile(fitted, "migration", "exec")
    except SyntaxError:
        return None
    return fitted, keep


def fit_keep(row: dict, work: Path, copied: dict, tables: list[str]) -> tuple[dict, dict]:
    """The change's first exactly copied migration fitted by `keep_migration` in work: {path: released
    blob} and {table: its copy} for the plan, or ({}, {}) when it cannot be."""
    for f in sorted(copied):
        name = Path(f).name
        if not copied[f] or "/migrations/" not in f or not f.endswith(".py") or test_file(f) or not name[:4].isdigit():
            continue
        out = keep_migration((work / f).read_text(), tables, name[:4])
        if out is None:
            return {}, {}
        (work / f).write_text(out[0])
        u._git("add", "--", f, cwd=work, check=True)
        return {f: copied[f]}, out[1]
    return {}, {}


def own_schema(row: dict, work: Path) -> bool:
    """Whether this Rouh lacks a migration shared main has where the change starts, or has it changed.
    Then a database change must be fitted to this Rouh's schema by the adapting job; otherwise the
    release's migrations are copied exactly.

    A migration this Rouh has besides them, of a feature of its own, is no such difference: it makes its own
    tables, the release's run beside it (`join_migrations`), and the protected core still rehearses every one
    of them on a full copy of the database. Until 28 December 2026 it was, so one feature with a table of its
    own sent every later database change of every release to a model, for good."""
    fitted = fitted_migrations()

    def migrations(repo: Path, rev: str, own: bool) -> set:
        out = set()
        for line in u._git("ls-tree", "-r", rev, cwd=repo).stdout.splitlines():
            meta, _, path = line.partition("\t")
            if "/migrations/" in path and not test_file(path):
                # A released migration this Rouh only fitted to run beside the code before it
                # (`expand_migration`) is still the release's for the schema's lineage.
                out.add((path, fitted.get(path, meta.split()[2]) if own else meta.split()[2]))
        return out
    return not migrations(master_repo(), row["parent"], False) <= migrations(work, "HEAD", True)


#: A migration names the one before it like this, in its dependencies.
MIGRATION_DEP = re.compile(r"""\(\s*["'](\w+)["']\s*,\s*["'](\w+)["']\s*\)""")


def join_migrations(work: Path, release: str) -> list[str]:
    """A migration of this Rouh's own and the release's newest both follow the same earlier one: Django
    refuses to migrate a database with two last migrations. Each such app of `work` gets one more, which
    follows both and changes nothing, as Django's own `makemigrations --merge` writes it. The files made."""
    made = []
    for folder in sorted({str(Path(f).parent) for f in _git("ls-files", "--", "*/migrations/*.py", cwd=work).splitlines()
                          if not test_file(f)}):
        texts = {p.stem: p.read_text(errors="replace") for p in (work / folder).glob("*.py") if p.stem[:4].isdigit()}
        app = Path(folder).parent.name
        followed = {n for text in texts.values() for label, n in MIGRATION_DEP.findall(text) if label == app}
        last = sorted(set(texts) - followed)
        if len(last) < 2 or all(_blob(work, release, f"{folder}/{n}.py") for n in last):
            continue
        name = f"{max(int(n[:4]) for n in texts) + 1:04d}_own_and_released"
        after = "".join(f'        ("{app}", "{n}"),\n' for n in last)
        path = work / folder / f"{name}.py"
        path.write_text('"""Joins this Rouh\'s own migrations to the release\'s: it follows both and changes nothing."""\n'
                        "from django.db import migrations\n\n\nclass Migration(migrations.Migration):\n\n"
                        f"    dependencies = [\n{after}    ]\n\n    operations = []\n")
        u._git("add", "--", f"{folder}/{name}.py", cwd=work, check=True)
        made.append(f"{folder}/{name}.py")
    return made


_RELEASED: dict = {}


def _git_ok(*args: str) -> bool:
    return u._git(*args, cwd=master_repo()).returncode == 0


def released_in(file: str, blob: str) -> str:
    """The commit of shared main that first had this exact version of a file, or "" when shared main
    never had it: a version this Rouh has without having edited it itself (taken earlier, or older)."""
    if not blob:
        return ""
    key = (file, _git("rev-parse", "refs/heads/main"))
    # Main's own line first. Only a version that never was on it is looked for on the sides too, all of them
    # (--full-history): an urgent release is tied to main by a merge that changes nothing, which git leaves out.
    for sides in (["--first-parent"], ["--full-history"]):
        got = _versions(key, tuple(sides)).get(blob, "")
        if got:
            return got
    return ""


def _versions(key: tuple[str, str], sides: tuple[str, ...]) -> dict:
    """{blob: the commit that first had it} of a file on shared main (`released_in`), kept for this start."""
    file = key[0]
    key = (*key, *sides)
    if key not in _RELEASED:
        seen: dict = {}
        log_ = u._git("log", *sides, "--reverse", "--format=%x1e%H", "--raw", "--no-abbrev", "--no-renames",
                      "refs/heads/main", "--", file, cwd=master_repo()).stdout
        for rec in log_.split("\x1e")[1:]:
            lines = rec.strip().splitlines()
            if not lines:
                continue
            for line in lines[1:]:
                parts = line.split()
                if len(parts) >= 5 and parts[3] not in seen and set(parts[3]) != {"0"}:
                    seen[parts[3]] = lines[0]
        _RELEASED[key] = seen
    return _RELEASED[key]


def _refused_here(row: dict, code: str) -> bool:
    """Whether the exact copy of this database change was refused by the protected rehearsal on
    this code. Until 12 December 2026 the mark was only True, for good, whatever the code became;
    such an old mark is tried once more, and then holds for the code it was refused on."""
    return bool(code) and row.get("exact_db_refused") == code


def sort_files(row: dict, work: Path) -> dict:
    """Each file of a change, by how it can be taken here (the master commit already fetched into work):
    exact (this Rouh's file is the one the change started from, or already the one it ends with),
    merged (the change's own lines fit beside this Rouh's, {file: bytes}), clash (adapting job, and
    every migration, model or schema file a database change brings: it must fit this Rouh's schema),
    whole (a file only copied whole that this Rouh changed itself: it waits). And `carried`, {file: bytes, or
    None for one taken out}: where the change moved the code of a file whose lines clash to other files, those files
    with this Rouh's own lines laid in them (`carry`); in `parts`, the file is still a clash, for what is left of it."""
    master = master_repo()
    out: dict = {"exact": [], "merged": {}, "clash": [], "whole": [], "already": [], "older": [], "carried": {},
                 "parts": {}, "opened": []}
    # A database change whose migration, copied exactly, did not pass the protected rehearsal on this
    # very code (`exact_db_refused`) must be fitted by the adapting job too: locked as a copy, the job
    # that is asked to make it pass may not touch it (a second Rouh, 11 December 2026: "The adapting
    # job changed rouh/migrations/0274_trial_request_kind.py, which was copied exactly from the
    # release; nothing was taken", on every try).
    own = bool(row.get("database")) and (own_schema(row, work) or
                                         _refused_here(row, _START[0] if _START else _git("rev-parse", "HEAD", cwd=work)))
    for f in row["files"]:
        base, here, theirs = (_blob(master, row["parent"], f), _blob(work, "HEAD", f), _blob(master, row["master"], f))
        came = released_in(f, here.split()[2]) if here and here not in (base, theirs) \
            and not brought_back(work, row["parent"], f) else ""
        if here and here != theirs and _END and here == _blob(master, _END[0], f):
            # Already the release's own final version (the protected core's update step brings its
            # files so): every change before it is in it.
            out["already"].append(f)
        elif came and _git_ok("merge-base", "--is-ancestor", row["master"], came):
            # A later version shared main had (an earlier walk took a later change out of order):
            # this change is in it already, so the file stays as it is.
            out["already"].append(f)
        elif came:
            # An earlier version shared main had (this Rouh's code is older than its record): not an
            # edit of its own, so the release's version is copied exactly over it.
            out["exact"].append(f)
            out["older"].append(f)
        elif here != theirs and row.get("database") and database_file(f) and not opaque(master, row["master"], f) \
                and own:
            # A database change's migration must fit this Rouh's own schema (its own tables, its own
            # newest migration), so the adapting job may change it; it is never locked as a copy.
            out["clash"].append(f)
        elif here == base or here == theirs:
            out["exact"].append(f)
        elif here and not base and not theirs:
            # The change has no such file before or after it (a name from before shared main's history
            # was rewritten, listed with the change by this Rouh's record): this Rouh's own, kept.
            out["already"].append(f)
        elif not here and base and theirs and not database_file(f):
            # A file this Rouh does not have at all, which the change only edits: brought in as the
            # release has it (a second Rouh has rouh/synapse/seeds/irena.json only under its name from
            # before shared main's history was rewritten, maria.json; eecf222e edits it).
            out["exact"].append(f)
        elif f in (row.get("opaque") or []) or opaque(work, "HEAD", f):
            # Copied whole, unless it is text whose clauses merge (a JSON file of long lines).
            merged = _merge_long(work, here.split()[2], base.split()[2], theirs.split()[2], f) \
                if base and here and theirs and base.split()[0] == here.split()[0] == theirs.split()[0] else None
            if merged is not None:
                out["merged"][f] = merged
            elif _text(work, here.split()[2]) and _text(master, theirs.split()[2]):
                # Text with long lines (rouh/rule_defaults_fallback.json, whose rules are a line each), not
                # a library or a picture: its clash is the adapting job's, as any other file's. Until 12
                # December 2026 it waited for good (a second Rouh, a rule of its own gene beside the
                # release's: "revision" changed on both sides).
                out["clash"].append(f)
            else:
                out["whole"].append(f)
        elif base and here and theirs and base.split()[0] == here.split()[0] == theirs.split()[0]:
            merged = _merge(work, here.split()[2], base.split()[2], theirs.split()[2], f)
            if merged is None:
                out["clash"].append(f)
            else:
                out["merged"][f] = merged
        else:
            out["clash"].append(f)
    for f in [] if own else list(out["clash"]):
        if not (_blob(master, row["parent"], f) and _blob(work, "HEAD", f)):
            continue
        shut = tuple(x for x in out["clash"] + out["whole"] + out["already"] if x != f and x not in out["parts"])
        got = carry(work, f, row["parent"], "HEAD", row["master"], {**out["merged"], **out["carried"]}, shut)
        if got is None:
            continue
        out["carried"].update(got.files)
        places = [x for x in moved_to(work, row["parent"], row["master"], f) if x not in shut]
        if got.whole and not _carry_refused(row, work):
            out["clash"].remove(f)
        else:
            out["parts"][f] = got
            out["opened"] += [x for x in places if x not in out["opened"]]
    out["exact"] = [f for f in out["exact"] if f not in out["carried"]]
    out["merged"] = {f: data for f, data in out["merged"].items() if f not in out["carried"]}
    return out


def _carry_refused(row: dict, work: Path) -> bool:
    """Whether this change, with every line of this Rouh's own laid where its code went, did not pass the checks on
    this very code: a model then sees to it, with those lines in place."""
    return _refused_here({"exact_db_refused": row.get("carry_refused")}, _START[0] if _START else _git("rev-parse", "HEAD", cwd=work))


def copy_exact(row: dict, work: Path, files: list[str]) -> dict:
    """The release's own blobs into work, by git, and each checked against the release: {file: blob
    hash, or "" for a file the change deletes}. Never through text."""
    master, out = master_repo(), {}
    for f in files:
        want = _blob(master, row["master"], f)
        if want:
            u._git("restore", "--source=" + row["master"], "--staged", "--worktree", "--", f, cwd=work, check=True)
        else:
            u._git("rm", "-q", "--ignore-unmatch", "--", f, cwd=work, check=True)
        got = u._git("ls-files", "-s", "--", f, cwd=work).stdout.strip()
        mode_blob = " ".join(got.split()[:2]) if got else ""
        if mode_blob != (" ".join(want.split()[0:3:2]) if want else ""):
            raise u.Refused(f"The copy of {f} did not come out exactly as the release has it; nothing was taken.")
        out[f] = want.split()[2] if want else ""
    return out


def check_exact(work: Path, copied: dict) -> None:
    """After an adapting job: every exact copy still is one."""
    for f, blob in copied.items():
        path = work / f
        got = u._git("hash-object", "--", f, cwd=work).stdout.strip() if path.is_file() or path.is_symlink() else ""
        if got != blob:
            raise u.Refused(f"The adapting job changed {f}, which was copied exactly from the release; nothing was taken.")


def _rule() -> str:
    """Read the editable Agent rule now, including local improvements to it."""
    from . import agent_instructions, relay

    who = relay.owner()
    if who is None:
        raise u.Refused("The adapting job has no owner whose agent rule it can read.")
    for row in agent_instructions.agent_rules(str(who.org_id)):
        if (row.get("upstream") or {}).get("key") == "adapt-master-change" or row.get("title") == "Adapting a released master change":
            return str(row["text"])
    # Import the shared default through the same Rules machinery, never a private code prompt.
    from . import ruledefaults
    ds = agent_instructions.owner_master(str(who.org_id))
    if ds:
        defaults = ruledefaults.fallback()
        ruledefaults.take(ds, {**defaults, "rules": [r for r in defaults["rules"] if r["key"] == "adapt-master-change"]})
        for row in agent_instructions.agent_rules(str(who.org_id)):
            if (row.get("upstream") or {}).get("key") == "adapt-master-change" or row.get("title") == "Adapting a released master change":
                return str(row["text"])
    raise u.Refused("The adapting job's agent rule is missing or switched off.")


def _excerpt(text: str, diff: str, limit: int) -> tuple[str, dict]:
    """Keep imports and changed neighbourhoods; large files remain available by inspection."""
    lines = text.splitlines(keepends=True)
    info = {"complete": len(text) <= limit, "lines": len(lines), "characters": len(text)}
    if info["complete"]:
        return text, info
    wanted = set(range(min(30, len(lines))))
    anchors = {s[1:].strip() for s in diff.splitlines() if s[:1] in (" ", "-", "+") and len(s.strip()) > 15}
    functions = re.findall(r"@@.*?@@.*?(?:def|class|function)\s+(\w+)", diff)
    positions: dict[str, list[int]] = {}
    for i, line in enumerate(lines):
        if line.strip() in anchors:
            positions.setdefault(line.strip(), []).append(i)
    centres = [where[0] for where in positions.values() if len(where) == 1]
    if not centres:
        centres = [i for i, line in enumerate(lines) if any(
            re.search(r"\b(?:def|class|function)\s+" + re.escape(f) + r"\b", line) for f in functions)]
    for i in centres:
        wanted.update(range(max(0, i - 12), min(len(lines), i + 24)))
    chunks, used, previous = [], 0, -1
    for i in sorted(wanted):
        if used + len(lines[i]) > limit:
            break
        if previous >= 0 and i != previous + 1:
            chunks.append(f"\n[... omitted; next is line {i + 1} ...]\n")
        chunks.append(lines[i])
        used += len(lines[i])
        previous = i
    return "".join(chunks), info


def brief(row: dict, work: Path) -> dict:
    from . import guardface

    master = master_repo()
    local = {f: (work / f).read_text(errors="replace") if (work / f).is_file() and not (work / f).is_symlink()
             else None for f in row["files"] if f not in (row.get("opaque") or [])}
    tests = [f for f in row["files"] if ("test" in f or "selfcheck" in f or "check" in Path(f).name)
             and f not in (row.get("opaque") or [])]
    whole = set(row.get("opaque") or [])
    diffs = {f: _git("diff", "--no-ext-diff", row["parent"], row["master"], "--", f) for f in row["files"]
             if f not in whole}
    local_info, master_info = {}, {}
    for f, content in local.items():
        if content is not None:
            local[f], local_info[f] = _excerpt(content, diffs[f], max(3000, min(48000, 160000 // max(1, len(local)))))
    master_tests = {}
    for f in tests:
        master_tests[f], master_info[f] = _excerpt(u._git("show", row["master"] + ":" + f, cwd=master).stdout, diffs[f], 24000)
    def readme(text):
        words = {w.lower() for w in re.findall(r"[A-Za-z_]{5,}", row["purpose"] + " " + " ".join(row["files"]))}
        sections = re.split(r"(?m)(?=^## )", text)
        ranked = sorted(sections[1:], key=lambda s: -sum(w in s.lower() for w in words))
        return sections[0][:4000] + "\n" + "\n".join(s[:12000] for s in ranked[:2])
    from .genes import owners

    relevant_genes = {g for f in row["files"] for g in owners.owners_of(f)}
    core = guardface.ask("status")
    database_state = guardface.ask("database_inventory") if row["database"] else {}
    schema = {}
    for column in database_state.get("schema", []):
        schema.setdefault(column["table"], []).append(column["column"] + ": " + column["type"])
    readable = [f for f in row.get("all_files", row["files"]) if f not in whole]
    full_diff = _git("diff", "--no-ext-diff", row["parent"], row["master"], "--", *readable) if readable else ""
    catalogue = u._git("show", row["master"] + ":CONTAINERS.md", cwd=master).stdout
    return {"change": {k: v for k, v in row.items() if k not in ("parts", "last_proof", "message", "asked", "answer")},
            "commit_message": row.get("message") or _git("show", "-s", "--format=%B", row["master"]), **(WHOLE_SAID if row.get("whole") else OWN_SAID if row.get("own") else {}),
            "master_diff": full_diff[:100000], "master_diff_complete": len(full_diff) <= 100000,
            "master_tests": master_tests, "master_test_info": master_info,
            "master_readme": readme(u._git("show", row["master"] + ":README.md", cwd=master).stdout),
            "master_checks_catalogue": _excerpt(catalogue, full_diff, 24000)[0],
            "local_files": local, "local_file_info": local_info,
            "local_readme": readme((work / "README.md").read_text(errors="replace"))
            if (work / "README.md").is_file() and not (work / "README.md").is_symlink() else "",
            "local_changes": _git("log", "-40", "--format=%B", cwd=work),
            "genes": {p.name: p.read_text() for p in (work / "rouh/genes/manifests").glob("*.json")
                      if p.stem in relevant_genes and not p.is_symlink()},
            "all_gene_names": [p.stem for p in (work / "rouh/genes/manifests").glob("*.json")],
            "protected_core": {k: core.get(k) for k in ("version", "features")},
            "local_schema": schema,
            "local_migration_history": database_state.get("migrations", []),
            "local_migrations": {p.name: p.read_text() for p in (work / "rouh/migrations").glob("*.py")
                                 if row["database"] and not p.is_symlink()
                                 and u._git("cat-file", "-e", row["parent"] + ":rouh/migrations/" + p.name,
                                                              cwd=master).returncode},
            "database": row["database"], "security": row["security"],
            # Taken by git before this job, byte for byte or as the change's own lines: never edit these.
            "already_in_place": {"copied_exactly_from_the_release": row.get("in_place_exact", []),
                                 "merged_by_git": row.get("in_place_merged", []),
                                 "copied_whole_never_shown_as_text": sorted(whole),
                                 # a second Rouh, 12 December 2026: three adapting jobs for 1a83d796 read
                                 # "already in place" as already in the code before, marked its security
                                 # part not applicable, and every proof failed on the code before it.
                                 "what_this_means": (
                                     "These files are part of this change, put in place for you; they are not in "
                                     "this Rouh's code before the change, which is where the protected core runs "
                                     "your proof first. A hole this change closes through them is closed by this "
                                     "change: the proof must show it open before (vulnerable true, exit 1) and "
                                     "closed after. Set not_applicable only when the code before this change is "
                                     "already safe, and then the same checks must pass before and after.")},
            "files_to_adapt": row.get("to_adapt", row["files"]), **_left_to_carry(row, work)}


#: What a model is told when the changes of a release are fitted as one.
WHOLE_SAID = {"how_this_goes_in": (
    "The released changes named in change.changes go in together, as the finished release. master_diff goes from the release this Rouh "
    "has to the finished one, and shows only files_to_adapt, where this Rouh's own lines and the release's are at the same place. Every "
    "other file is in place already, as the finished release has it, with this Rouh's own lines beside it. So write only files_to_adapt: "
    "keep what the release does there and what this Rouh's own lines do. The proof runs on the finished code and nothing earlier. Read "
    "with inspect how that code really behaves before you assert it, prove the release's lines and this Rouh's own lines in "
    "files_to_adapt, and never pin the words, order or counts of a feature that lives in other files: the release's own tests "
    "cover those.")}


#: What a model is told of a change of the owner's own that a release went in without (`give_back`).
OWN_SAID = {"how_this_goes_in": (
    "This is no released change: it is one this Rouh's owner asked for. A release went in without it, because both changed the same "
    "places. change and master_diff are that own change as it was first made; local_files are the finished release, which runs now. "
    "Put the whole of the change back in files_to_adapt, so that it does for the owner what it did, and keep everything the release "
    "does there. Its other files are in place already. If the release now does the same by itself, say so as waiting.")}


def _left_to_carry(row: dict, work: Path) -> dict:
    """For a change that moved code out of a file this Rouh changed: what a model is asked, which is only to lay the
    lines that found no place of their own where that code now is."""
    if not row.get("parts"):
        return {}
    left = []
    for f, got in row["parts"].items():
        was = _lines(_bytes(work, "cat-file", "blob", _blob_id(work, row["parent"], f))) or []
        for own, near in got.left:
            left.append({"file_before": f, "line_before": own.at + 1, "before": "\n".join(was[max(0, own.at - 6):own.to + 6])[:6000],
                         "replaced": "\n".join(was[own.at:own.to])[:6000], "this_rouh_has": "\n".join(own.now)[:12000],
                         "the_code_around_it_is_now": [
                             {"file": name, "line": line, "text": "\n".join((work / name).read_text(errors="replace").split("\n")[
                                 max(0, line - 25):line + 25])[:5000]} for name, line in near if (work / name).is_file()]})
        left += [{"file_before": f, "to_see_to": note} for note in got.notes]
    return {"own_changes_left": left, "what_own_changes_left_means": (
        "The change moved code out of a file this Rouh had changed. Every file is already in place as the release has it, "
        "with each of this Rouh's own changes that found its place laid there. Only own_changes_left is still to do: put "
        "each where that code now is, in files_to_adapt, as small exact edits, and import there what it needs. Keep every "
        "one, in its own words: this_rouh_has is the owner's. If the release already does what one does, or its lines had to "
        "be written anew to fit, name it in left_out, a list of {line_before, why}. Never write a moved file's old contents back, and never return a whole file you read in parts.")}


def check_carried(view: dict, plan: dict, work: Path) -> None:
    """After an adapting job: this Rouh's own lines it was given are in the code, or it said why one is not."""
    said = {int(x["line_before"]) for x in plan.get("left_out") or [] if isinstance(x, dict) and x.get("why")
            and str(x.get("line_before")).isdigit()}
    text = {line.strip() for f in view["to_adapt"] if (work / f).is_file() for line in (work / f).read_text(errors="replace").split("\n")}
    for f, got in (view.get("parts") or {}).items():
        for own, _ in got.left:
            told = [x.strip() for x in own.now if _telling(x)]
            if own.at + 1 not in said and told and sum(x in text for x in told) * 2 < len(told):
                raise Unusable(f"The adapting job left out a change of this Rouh's own to {f}, without saying why: " + told[0][:200])


def _path(work: Path, name: str) -> Path:
    p = work / name
    resolved, root = p.resolve(), work.resolve()
    if not name or name.startswith("-") or ".git" in Path(name).parts or not resolved.is_relative_to(root) \
            or ".git" in resolved.relative_to(root).parts:
        raise Unusable("The adapting job proposed a file outside its checkout.")
    return p


def inspect_code(row: dict, work: Path, requests: list) -> list[dict]:
    out = []
    for request in requests[:6]:
        name = str(request.get("file") or "")
        side = request.get("side", "local")
        _path(work, name)  # Includes private-git and symlink boundaries for every read.
        if side == "local":
            path = work / name
            content = path.read_text(errors="replace") if path.is_file() and not path.is_symlink() else ""
        elif side == "master":
            content = _git("show", row["master"] + ":" + name)
        elif side == "diff":
            content = _git("diff", "--no-ext-diff", row["parent"], row["master"], "--", name)
        else:
            raise Unusable("The adapting job requested an unknown source of code.")
        lines = content.splitlines()
        start = max(0, int(request.get("start", 1)) - 1)
        if request.get("find"):
            start = next((max(0, i - 8) for i, line in enumerate(lines) if str(request["find"]) in line), start)
        count = min(300, max(1, int(request.get("lines", 100))))
        out.append({"side": side, "file": name, "start": start + 1, "total_lines": len(lines),
                    "text": "\n".join(lines[start:start + count])[:14000]})
    return out


def read_plan(text: str) -> dict | None:
    """The adapting job's JSON plan out of its answer: the whole answer, a fenced block, or the last
    object the answer holds. The model often says a sentence first ("Navigation now has Chat ...")
    and then gives the plan in a ```json block, which went unread on a second Rouh on 12 December 2026."""
    text = (text or "").strip()
    tries = [text]
    tries += [m.group(1) for m in re.finditer(r"```(?:json)?[ \t]*\n(.*?)\n```", text, re.S)][::-1]
    if "```" in text:
        tries.append(text.split("\n", 1)[-1].rsplit("```", 1)[0])
    for t in tries:
        try:
            plan = json.loads(t)
        except ValueError:
            continue
        if isinstance(plan, dict):
            return plan
    decoder = json.JSONDecoder()
    found = None
    for at in [i for i, c in enumerate(text) if c == "{"][:2000]:
        try:
            plan, _ = decoder.raw_decode(text, at)
        except ValueError:
            continue
        if isinstance(plan, dict) and len(json.dumps(plan)) > len(json.dumps(found or {})):
            found = plan
    return found


#: The most a model is asked to fit one change to the very same lines of this Rouh, over every try and release.
MOST_ASKED = 3


class Unusable(u.Refused):
    """A model answered, and its answer could not be used."""


class Exhausted(u.Refused):
    """A model was asked as often as it ever is, and no answer did."""


class Waits(Unusable):
    """A model answered that this change must wait, and why: asking it again at once says nothing new."""


def _question(row: dict, work: Path, files: list[str]) -> str:
    """What a question to the adapting job is about: the change, and this Rouh's own version of each file it must
    fit. The rest of this Rouh's code may move on (a night's feature, the update step) without making it new."""
    if row.get("whole"):
        # A newer release that leaves these files as they are asks nothing new, and the answer there is still fits.
        about: list = ["whole", [[_blob_id(work, rev, f) for rev in (row["parent"], "HEAD", row["master"])] + [f] for f in sorted(files)]]
    else:
        about = [row["master"], [(f, _blob_id(work, "HEAD", f)) for f in sorted(files)]]
    return hashlib.sha256(json.dumps(about + (["carried"] if row.get("parts") else [])).encode()).hexdigest()


def _asked(row: dict, key: str, said: str) -> None:
    """Writes down that an answer to this question did not do, and why."""
    was = row.get("asked") or {}
    gave = ((row.get("answer") or {}).get("plan") or {}).get("proof") or (was.get("proof") if was.get("key") == key else "")
    row["asked"] = {"key": key, "times": (int(was.get("times") or 0) if was.get("key") == key else 0) + 1,
                    "said": said[:1200], "proof": str(gave or "")[:20000], "at": time.time()}
    row.pop("answer", None)


def _answers(row: dict) -> str:
    return "refs/rouh/answers/" + ("whole" if row.get("whole") else row["master"][:16])


def _keep_answer(row: dict, key: str, plan: dict, before: str, work: Path) -> None:
    """A model's fit of one change, kept: each file it wrote, as it was before and after. An update starts from the
    beginning whenever this Rouh's code moved on or a newer release came, and each time asked it all again."""
    u._git("add", "-A", cwd=work, check=True)
    after = _git("write-tree", cwd=work)
    held = _git("commit-tree", after, "-m", "The fit of " + row["master"], cwd=work)
    u._git("fetch", "-q", str(work), f"+{held}:{_answers(row)}", cwd=master_repo(), check=True)
    names = u._git("diff", "--name-only", "-z", "--no-renames", before, after, cwd=work, check=True).stdout.split("\0")
    row["answer"] = {"key": key, "commit": held, "files": {f: [_blob_id(work, before, f), _blob_id(work, after, f)] for f in names if f},
                     "plan": {k: plan.get(k) for k in ("reason", "proof", "not_applicable", "database_plan", "model")}}


def _kept_answer(row: dict, key: str, before: str, work: Path) -> dict | None:
    """The kept fit put in place in `work`, when every file it wrote is still as it found it; else None."""
    held = row.get("answer") or {}
    if held.get("key") != key or any(_blob_id(work, before, f) != was for f, (was, _) in held["files"].items()) or \
            u._git("fetch", "-q", str(master_repo()), _answers(row), cwd=work).returncode:
        return None
    for f, (_, now) in held["files"].items():
        if now:
            u._git("restore", "--source=" + held["commit"], "--staged", "--worktree", "--", f, cwd=work, check=True)
        else:
            u._git("rm", "-q", "-f", "--ignore-unmatch", "--", f, cwd=work, check=True)
    return dict(held["plan"])


def _forget_answer(row: dict) -> None:
    """The change is in: what was asked of it is over."""
    row.pop("asked", None)
    if row.pop("answer", None):
        u._git("update-ref", "-d", _answers(row), cwd=master_repo())


def check_only_its_own(view: dict, before: str, work: Path) -> None:
    """Of a release fitted as one, a model writes the files that clash and no other that is in place already."""
    if not view.get("whole"):
        return
    u._git("add", "-A", cwd=work, check=True)
    changed = u._git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=MD", before, _git("write-tree", cwd=work), cwd=work, check=True).stdout
    other = sorted(set(filter(None, changed.split("\0"))) - set(view["to_adapt"]))
    if other:
        raise Unusable("These files are in place already, whole, and are not yours to change: " + ", ".join(other[:6]) + ". Write only files_to_adapt.")


def fit(row: dict, view: dict, work: Path, feedback: str = "") -> dict:
    """The adapting job's answer for one change, never asked the same thing twice (28 December 2026: a Rouh
    whose change could not be fitted asked the same question at every retry and every release, several a day)."""
    key = _question(view, work, view["to_adapt"])
    u._git("add", "-A", cwd=work, check=True)
    before = _git("write-tree", cwd=work)
    asked = row.get("asked") or {}
    if feedback:
        _asked(row, key, feedback)
    elif (got := _kept_answer(row, key, before, work)) is not None:
        return got
    elif asked.get("key") == key:
        feedback = asked["said"]
    if (row.get("asked") or {}).get("key") == key and row["asked"]["times"] >= MOST_ASKED:
        raise Exhausted(f"A model was asked {MOST_ASKED} times to fit this change to this Rouh's own lines, and it is not asked "
                        "the same again. The last answer did not do: " + row["asked"]["said"][:500])
    while True:
        view["last_proof"] = (row.get("asked") or {}).get("proof") or ""
        try:
            plan = adapt(view, work, feedback)
            check_carried(view, plan, work)
            check_only_its_own(view, before, work)
            break
        except Unusable as exc:
            # Told at once what was wrong with its answer, not at the next try, a day later (30 December 2026).
            _asked(row, key, str(exc))
            if isinstance(exc, Waits) or row["asked"]["times"] >= MOST_ASKED:
                raise
            feedback = str(exc)
            u._git("read-tree", "-u", "--reset", before, cwd=work, check=True)
            u._git("clean", "-fdq", cwd=work, check=True)
    _keep_answer(row, key, plan, before, work)
    return plan


def adapt(row: dict, work: Path, feedback: str = "") -> dict:
    """One bounded planning/build pass; all tests and the migration gate run in the core afterwards."""
    org = _org()
    asyncio.run(_plans_known())
    if not plan_roads(org) and time.time() >= _BILLED["until"]:
        raise u.Refused(NO_PLAN)
    context = brief(row, work)
    context["previous_check"] = feedback
    if feedback and row.get("last_proof"):
        context["the_proof_that_failed"] = row["last_proof"]
    for turn in range(8):
        raw = json.dumps(context, ensure_ascii=False)
        if len(raw) > 500_000:
            raise u.Refused("This change needs a larger adaptation job than this Rouh can prepare yet.")
        # The models are picked before every request; no cheaper fallback, and never a paid key.
        answer = ask_plan(org, _rule(), raw, row["purpose"])
        if not frontier(answer.model):
            raise u.Refused("needs a frontier model")
        plan = read_plan(answer.text)
        if plan is None:
            raise Unusable("The adapting job returned no readable plan.")
        if not plan.get("inspect"):
            break
        context["inspection"] = inspect_code(row, work, plan["inspect"])
        context["inspection_notes"] = str(plan.get("inspection_notes") or "")[:8000]
    else:
        raise Unusable("The adapting job needs more time to inspect this change; it will be tried again.")
    if plan.get("waiting"):
        if isinstance(plan.get("depends_on"), list):
            row["depends_on"] = list(set(row["depends_on"] + [str(x) for x in plan["depends_on"]]))
        raise Waits(str(plan["waiting"])[:600])
    if not plan.get("reason") or not plan.get("proof") or not isinstance(plan.get("files", {}), dict):
        raise Unusable("The adapting job left out its implementation, reasoning or master's change checks.")
    for name, content in plan.get("files", {}).items():
        path = _path(work, name)
        if content is None:
            if path.is_file() or path.is_symlink():
                path.unlink()
        elif isinstance(content, str):
            if (context.get("local_file_info", {}).get(name) or {}).get("complete") is False:
                raise Unusable("The adapting job must use exact edits for a file it only read in parts: " + name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        else:
            raise Unusable("The adapting job returned a file with no usable content.")
    for name, edits in plan.get("edits", {}).items():
        path = _path(work, name)
        content = path.read_text() if path.is_file() else ""
        for edit in edits:
            before, after = str(edit.get("before") or ""), str(edit.get("after") or "")
            if not before or content.count(before) != 1:
                raise Unusable("The adapting job's edit did not identify exactly one place in " + name + ".")
            content = content.replace(before, after, 1)
        path.write_text(content)
    plan["model"] = answer.model
    return plan


def _taken_said(row: dict, copied: dict, sort: dict) -> str:
    """What git took of a change, as a sentence for the record."""
    if not row["files"]:
        return "Release tooling only; those files are not installed in this Rouh's own code."
    parts = []
    if copied:
        parts.append(f"{len(copied)} file{'s' if len(copied) != 1 else ''} copied exactly from the release, "
                     "each checked against its hash there")
    if sort.get("already"):
        parts.append(", ".join(sorted(sort["already"])[:4]) + " already in this Rouh, as a later version shared main had")
    if sort["merged"]:
        parts.append("its own lines merged by git into this Rouh's " + ", ".join(sorted(sort["merged"])[:4])
                     + (f" and {len(sort['merged']) - 4} more" if len(sort["merged"]) > 4 else ""))
    if sort.get("carried"):
        parts.append("this Rouh's own lines carried to where the release put the code they are in: "
                     + ", ".join(sorted(sort["carried"])[:6]) + (f" and {len(sort['carried']) - 6} more" if len(sort["carried"]) > 6 else ""))
    if sort.get("older"):
        parts.append(", ".join(sorted(sort["older"])[:4]) + " brought up from an earlier version shared main had, "
                     "not an edit of this Rouh's own")
    if sort.get("already") and not parts:
        parts.append("already in this Rouh")
    said = "; ".join(parts)
    return said[:1].upper() + said[1:] + "."


def _waiting(doc: dict, row: dict, reason: str, status: str = "waiting", blocked_by: str | None = None) -> None:
    row.update(status=status, reason=reason, at=time.time(), blocked_by=blocked_by)
    save(doc)


def _through(doc: dict) -> str:
    """The newest change of shared main this Rouh has, with every change before it."""
    through = doc["installed"]
    for row in doc["changes"]:
        if row.get("status") not in TAKEN:
            break
        through = row["master"]
    return through


def hold_after(doc: dict, stopped: dict) -> None:
    """Every other change of a release waits with the one that could not be fitted (19 November and 26
    December 2026): this Rouh's code is always shared main as it was at one commit, with its own changes
    on top, and an update is the whole release or nothing. The one that waits stays the only one named."""
    at = [r["master"] for r in doc["changes"]].index(stopped["master"])
    for i, row in enumerate(doc["changes"]):
        if row is stopped or row.get("status") in TAKEN or was_put_back(row):
            continue
        row.update(status="depends", blocked_by=stopped["master"], at=time.time(),
                   reason=(f"Ready, and waits for “{stopped['purpose']}”" if i < at else f"Waits for “{stopped['purpose']}”")
                   + f" ({stopped['master'][:8]}), which is not taken yet. Released changes come in in order and all "
                     "together, or not at all: this Rouh stays, whole, on the version it has.")
    save(doc)


def repair_alone(doc: dict, rel: dict, by: str, work: Path, stopped: dict) -> bool:
    """The repairs of an urgent release (`urgent_release`), by themselves, when the release as a whole could not
    go in here; True when they went to the protected core.

    The one exception to "in order, never around a waiting change" (19 November 2026), and a narrow one. A Rouh
    that stopped at an older release would else be the last to get the repair of what stops it. What broke Rouhs
    then was later features on code that lacked the earlier ones, so a repair goes alone only when no waiting
    change touches a file of its, when it has no database change, and when git fits every line. It is one undo
    point behind all the usual checks, tried once on this code."""
    waiting = [r for r in doc["changes"] if r.get("status") not in TAKEN]
    rows = [r for r in waiting if r.get("repair") and r["files"] and not was_put_back(r)]
    start = _git("rev-parse", "HEAD", cwd=work)
    if not rows or any(r.get("alone_refused") == start or r.get("database") for r in rows) or \
            any(f in u.LIBRARIES for r in rows for f in r["files"]):
        return False
    theirs = {f for r in rows for f in r["files"] if not f.endswith(".md") and f != "rouh/genes/owners.json"}
    before = [r for r in waiting if not r.get("repair")]
    if any(theirs & set(r["files"]) for r in before):
        return False
    u._git("reset", "--hard", start, cwd=work, check=True)
    u._git("clean", "-fdq", cwd=work, check=True)
    onto = start
    tried = int(stopped.get("tries") or 0)
    refused = ""
    try:
        for row in rows:
            u._git("fetch", "-q", str(master_repo()), row["master"], cwd=work, check=True)
            tree, clashes = _merged(work, _tree_without(work, row["parent"]), _tree_without(work, row["master"]), onto)
            if clashes:
                refused = "its lines clash with this Rouh's own in " + ", ".join(clashes[:6])
                break
            onto = _git("commit-tree", tree, "-p", onto, "-m", row["purpose"], cwd=work)
        tree = _git("rev-parse", onto + "^{tree}", cwd=work)
        if not refused and tree == _git("rev-parse", start + "^{tree}", cwd=work):
            refused = "this Rouh has it already"
        if not refused:
            u._step(f"bringing in the repair in {rel['commit'][:12]} by itself")
            said = (f"A repair, merged in by git ahead of “{stopped['purpose'][:160]}”, which this Rouh does not have yet: "
                    "none of the changes that wait touches what it mends.")
            # It is another updater that tries the rest next, so what the stop counted so far says nothing of it.
            stopped["tries"] = 0
            save(doc)
            refused = hand_over(doc, rows, [{"master": r["master"], "status": "adapted", "reason": said, "git": True,
                                             "database": False, "proof": ""} for r in rows], rel, by, work, start, tree) or ""
            if not refused:
                return True
    except (u.Refused, ValueError) as exc:
        refused = str(exc)
    stopped["tries"] = tried
    for row in rows:
        row["alone_refused"] = start
    save(doc)
    u.log.info("update: the repair in %s did not go in by itself: %s", rel["commit"][:12], refused[:300])
    return False


def core_features() -> dict:
    from . import guardface

    return guardface.ask("status").get("features") or {}


class CoreRefused(u.Refused):
    """The protected core checked a proposed change and did not make it live."""


#: The proof of several adapted changes that go in together. The protected core runs one program, in the code
#: before and in the code after: this one runs each change's own, and names the one that failed (PROOF_FAILED).
#: Before, only the security changes' run, since only they are proved in the code before.
JOINED_PROOF = """import hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
PROOFS = json.loads({proofs})
SIGN = json.loads({sign})
f = Path(SIGN["file"])
after = (hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else "") == SIGN["after"]
checks, open_holes = [], 0
for p in PROOFS:
    if not after and not p["security"]:
        continue
    folder = tempfile.mkdtemp()
    program = os.path.join(folder, "proof.py")
    Path(program).write_text(p["proof"])
    r = subprocess.run([sys.executable, program], text=True, capture_output=True)
    said = next((json.loads(x.removeprefix("ROUH-SECURITY ")) for x in r.stdout.splitlines()
                 if x.startswith("ROUH-SECURITY ")), None)
    hole = bool(p["security"] and not after and not p["not_applicable"])
    ok = r.returncode == (1 if hole else 0)
    if p["security"]:
        ok = ok and bool(said) and said.get("vulnerable") is hole and bool(said.get("checks"))
        checks += [p["master"][:12] + ": " + str(c) for c in (said or dict()).get("checks") or []]
        open_holes += hole
    if not ok:
        print((r.stdout + r.stderr)[-900:])
        print("ROUH-PROOF-FAILED " + p["master"] + (" after" if after else " before") + " the change")
        sys.exit(3)
if any(p["security"] for p in PROOFS):
    print("ROUH-SECURITY " + json.dumps(dict(vulnerable=bool(open_holes), checks=checks)))
sys.exit(1 if open_holes else 0)
"""
PROOF_FAILED = re.compile(r"ROUH-PROOF-FAILED ([0-9a-f]{40})")


def joined(entries: list[dict], work: Path, start: str) -> dict:
    """The evidence of several changes handed over as one, from each one's own."""
    proved = [e for e in entries if e.get("proof") and e["proof"] != EXACT_DB_PROOF]
    database = any(e.get("database") for e in entries)
    plan = exact_database("")["database_plan"]
    for e in entries:
        got = e.get("database_plan") or {}
        for part in ("tables", "columns"):
            plan[part].update(got.get(part) or {})
        if got.get("restore") and got["restore"] not in plan["restore"]:
            plan["restore"] += " " + str(got["restore"])
    if proved:
        name = next((f for f in _git("diff", "--name-only", "--no-renames", start, "HEAD", cwd=work).splitlines()), "")
        path = work / name
        after = hashlib.sha256(path.read_bytes()).hexdigest() if name and path.is_file() else ""
        rows = [{"master": e["master"], "proof": e["proof"], "security": bool(e.get("security")),
                 "not_applicable": bool(e.get("not_applicable"))} for e in proved]
        proof = JOINED_PROOF.format(proofs=repr(json.dumps(rows)), sign=repr(json.dumps({"file": name, "after": after})))
    else:
        proof = EXACT_DB_PROOF if database else ""
    security = [e for e in proved if e.get("security")]
    return {"database": database, "database_plan": plan if database else None, "proof": proof,
            "security": bool(security), "not_applicable": bool(security) and all(e.get("not_applicable") for e in security),
            "model": next((e["model"] for e in proved if e.get("model")), "")}


#: How a refusal begins when the page's types could not be checked at all, rather than did not pass (`buildchecks`).
NO_CHECKER = "the page's types could not be checked"


def _propose(rows: list[dict], entries: list[dict], rel: dict, by: str, work: Path, keep: dict | None = None) -> bool:
    """What `work` holds, as one undo point for every change in `rows`, whose record of how each was
    taken is `entries`. True when it went live, False when the protected core went away while it checked."""
    from . import guardface

    if core_features().get("master_changes") != 1:
        raise u.Refused("needs the protected core's per-change update and database rehearsal gate")
    start = _git("rev-parse", "HEAD", cwd=work)
    u._git("add", "-A", cwd=work, check=True)
    last, only = rows[-1], entries[0] if len(entries) == 1 else {}
    if only.get("exact") and not last.get("fitted"):
        check_exact(work, only["exact"])
    u._git("commit", "-q", "--allow-empty", "-m", "; ".join(r["purpose"] for r in rows)[:400],
           "-m", "\n".join("Rouh-master-change: " + r["master"] for r in rows), cwd=work, check=True)
    commit = _git("rev-parse", "HEAD", cwd=work)
    u._git("fetch", "-q", str(work), "+HEAD:refs/rouh/update/change", cwd=u.code_dir(), check=True)
    # The release commit itself beside it, so the protected core can check an exact copy against it.
    u._git("fetch", "-q", str(master_repo()), "+" + last["master"] + ":refs/rouh/update/master",
           cwd=u.code_dir(), check=True)
    backup = u._backup(u.code_dir(), False)
    pending = {"release": rel["commit"], "label": u.label(rel["commit"], rel), "commit": commit,
               "at": time.time(), "by": by, "master_change": last["master"], "unit": [r["master"] for r in rows],
               "rows": {e["master"]: {"status": e["status"], "reason": e["reason"]} for e in entries}, "backup": backup,
               "continuation": rel, "start": getattr(u, "THIS_START", "")}
    u._change(pending=pending)
    # The protected core owns every gate. From core 1.1 it checks each exact copy of a single change against
    # the release commit; several changes, or a file brought up from an earlier version shared main had,
    # claim no exact copy, and what a model wrote among them is proved by each change's own proof.
    evidence = {"master": last["master"], "reason": "; ".join(e["reason"] for e in entries)[:4000], "exact": {},
                "merged": [], **joined(entries, work, start)}
    if keep:
        evidence["database_plan"]["tables"].update(keep)
    if only and not only.get("older") and not only.get("git") and not last.get("fitted"):
        copies = {f: b for f, b in (only.get("exact") or {}).items()}
        evidence.update(exact=copies, merged=sorted(only.get("merged") or []),
                        security=bool(only.get("security") or (last.get("security") and only["status"] == "copied"
                                                               and not evidence["database"])),
                        proof=only.get("proof") or "")
    elif not evidence["proof"]:
        evidence = None
    # The same checks every change passes (rouh/buildchecks.py, through rouh/codechanges.py: Petar,
    # 28 November 2026, "everything needs to be streamlined through one build process"), those that
    # read only git, before the protected core runs the rest. The design check is the one left out,
    # with this reason: an adapted master change carries master's own screen, designed and checked
    # where master landed it, and this Rouh has no design record of its own to give for it.
    # A Rouh whose code is from before 28 November 2026 has no such checks yet (UPDATE_STEP): the
    # protected core's own checks still run, and the change that brings these is walked like any other.
    checks_refuse = _newer("codechanges", "checks_refuse")
    base_now = u._git("rev-parse", "HEAD", cwd=u.code_dir()).stdout.strip()
    refused = checks_refuse(base_now, commit, skip=("design",),
                            why_skipped="a master change's screen was designed and checked where master landed it") \
        if checks_refuse else ""
    if NO_CHECKER in refused:
        # The checker comes from npm. A Rouh that cannot reach npm took no release at all, and its own changes were blamed
        # (found by tests/updates/replay.py). What the release brings passed this very check where it was made.
        u.log.warning("update: the page's types are not checked here, for the checker could not be had: %s", refused[:300])
        refused = checks_refuse(base_now, commit, skip=("design", "types"), why_skipped="the checker could not be fetched here")
    if not checks_refuse:
        u.log.info("update: this Rouh's code has no build checks yet; the protected core's checks hold %s", commit[:12])
    if refused:
        u._change(pending=None)
        raise CoreRefused(u._plain_refusal(refused))
    try:
        answer = guardface.ask("propose", commit=commit, why="Master change: " + "; ".join(r["purpose"] for r in rows)[:300],
                               by="Rouh's update (" + by + ")", update=evidence, timeout=3600)
    except guardface.Unavailable:
        u._change(busy=None)
        return False  # The next start reconciles the pending transaction, never guesses success.
    except guardface.Refused as exc:
        u._change(pending=None)
        raise CoreRefused(u._plain_refusal(str(exc))) from None
    if not answer.get("ok"):
        u._change(pending=None)
        raise CoreRefused(u._plain_refusal(str(answer.get("refused") or "The protected core refused it.")))
    finish(pending, answer.get("point") or {}, start=getattr(u, "THIS_START", ""))
    return True


def finish(pending: dict, point: dict, start: str = "") -> None:
    """The change is live. `start` is the start of Rouh that handed it over and is about to be started
    again on it; without it (`code_update.reconcile`) `pending` says which start that was. Until 25
    December 2026 the start that found the change already live, having been started again on it, wrote
    itself down here, and so waited RESTART_WAIT, fifteen minutes, for a restart that had already been."""
    with _recording():
        doc = ledger()
        unit = pending.get("unit") or [pending["master_change"]]
        for row in doc.get("changes", []):
            if row["master"] in unit:
                # A change handed over before 26 December 2026 has one status and reason for them all.
                how = (pending.get("rows") or {}).get(row["master"]) or \
                    {"status": pending.get("change_status") or "copied", "reason": pending.get("reason") or ""}
                row.update(**how, local=pending["commit"], point=point.get("n"), release=pending.get("release"),
                           at=time.time(), put_back=None, blocked_by=None)
                _forget_answer(row)
        through = doc["installed"]
        for row in doc["changes"]:
            if row.get("status") not in TAKEN:
                break
            through = row["master"]
        doc["through"] = through
        doc.pop("prepared", None)
        if doc.get("unit"):
            _forget_answer(doc.pop("unit"))
        save(doc)
    # Which start of Rouh took it: that start runs the code from before the change and is about to be
    # started again on it, so the walk goes on only from the next start (code_update._restarting).
    u._change(pending=None, busy=None, continue_update={"release": pending["continuation"], "by": pending["by"],
                                                        "start": start or pending.get("start") or "", "at": time.time()})


#: What an update has prepared so far, kept beside shared main's own copy, so an update that is cut off
#: (a power cut, a machine that sleeps, a restart) goes on from it.
PREPARED = "refs/rouh/prepared"
#: The code that runs, which a release is prepared on.
_START: list = []


def prepared(doc: dict, rows: list[dict], work: Path, start: str) -> list[dict]:
    """The changes an earlier pass prepared on this very code, with `work` brought to them; [] for none."""
    ready = doc.get("prepared") or {}
    entries = ready.get("rows") or []
    if not entries or ready.get("start") != start or \
            [e["master"] for e in entries] != [r["master"] for r in rows[:len(entries)]] or \
            u._git("fetch", "-q", str(master_repo()), PREPARED, cwd=work).returncode or \
            u._git("merge-base", "--is-ancestor", entries[-1]["commit"], "FETCH_HEAD", cwd=work).returncode:
        return []
    u._git("reset", "--hard", entries[-1]["commit"], cwd=work, check=True)
    return list(entries)


def _keep(doc: dict, entries: list[dict], work: Path, start: str) -> None:
    u._git("fetch", "-q", str(work), "+HEAD:" + PREPARED, cwd=master_repo(), check=True)
    doc["prepared"] = {"start": start, "rows": entries, "at": time.time()}
    save(doc)


class OwnFile(u.Refused):
    """A file only ever copied whole, which this Rouh has a version of its own of."""


def one_change(doc: dict, rows: list[dict], work: Path) -> dict:
    """The changes still to take, as the one change they are: from the release this Rouh has to the finished one.

    They go in as one undo point, so what is fitted is the finished release, once. Until 2 January 2027 each was fitted
    by itself, in order, on the code as it was then, and the test a model wrote for it ran in the end on the finished
    release, where a later change of the same release had moved on what the test described. A release whose first change
    made a packing list and whose ninth put its groups in another order could so never go in on a Rouh with lines of its
    own beside the first: the code was right, the test was of a stage nobody runs, and no answer could pass it."""
    if len(rows) == 1:
        return rows[0]
    through, end = _through(doc), rows[-1]["master"]
    if _git_ok("merge-base", "--is-ancestor", through, end) is False:
        raise u.Refused("The released changes are not a continuation of the release this Rouh has. Nothing was copied.")
    changed = set(u._git("diff", "--name-only", "-z", "--no-renames", through, end, cwd=master_repo(), check=True).stdout.split("\0"))
    files = sorted({f for r in rows for f in r["files"]} & changed)
    was = doc.get("unit") or {}
    doc["unit"] = {**{k: was[k] for k in ("asked", "answer", "exact_db_refused", "carry_refused") if k in was},
                   "whole": True, "master": end, "parent": through, "purpose": f"{len(rows)} released changes at once", "files": files,
                   "opaque": [f for f in files if opaque(master_repo(), end, f) or opaque(master_repo(), through, f)],
                   "database": any(r.get("database") for r in rows), "security": False, "depends_on": [],
                   "changes": [{"master": r["master"], "purpose": r["purpose"], "files": r["files"]} for r in rows]}
    return doc["unit"]


def _fit_more(unit: dict, work: Path, sort: dict) -> None:
    """The clashes that need no model once this Rouh's own commits are laid over the finished release (`_fit_file`)."""
    for f in [f for f in sort["clash"] if f not in sort["parts"]]:
        got = _fit_file(work, f, unit["parent"], unit["parent"], "HEAD", unit["master"])
        if got:
            sort["merged"][f] = _bytes(work, "cat-file", "blob", got.split()[1])
            sort["clash"].remove(f)
    unit["clash"] = sorted({*sort["clash"], *sort["whole"]})


def _about(unit: dict, files: list[str]) -> dict:
    """What a model is told the clash is about: the released changes that touched those files, and whether what they
    changed there is a matter of security, which then needs its own before and after."""
    rows = [c for c in unit["changes"] if set(c["files"]) & set(files)]
    message = "\n\n".join(_git("show", "-s", "--format=%B", c["master"]) for c in rows[:20])
    return {"changes": [{"master": c["master"], "purpose": c["purpose"]} for c in rows],
            "purpose": rows[0]["purpose"] if len(rows) == 1 else "; ".join(c["purpose"] for c in rows)[:600] or unit["purpose"],
            "message": message[:20000], "security": classify(unit["master"], unit["parent"], files, "\n".join(
                c["purpose"] for c in rows))["security"]}


def prepare(row: dict, work: Path, start: str, feedback: str = "") -> dict:
    """One released change committed in `work`, on the ones before it; its record for the ledger and the
    protected core. Raises Refused when it cannot be fitted."""
    here = _git("rev-parse", "HEAD", cwd=work)
    entry = {"master": row["master"], "commit": here, "status": "copied"}
    if not row["files"]:
        # Release tooling only (the protected core, the base's versions): an install has none of
        # those files, so nothing of this Rouh's code changes and there is nothing to prove.
        return {**entry, "reason": _taken_said(row, {}, {})}
    sort = sort_files(row, work)
    if row.get("whole"):
        _fit_more(row, work, sort)
    if sort["whole"]:
        raise OwnFile("This Rouh has its own version of " + ", ".join(sort["whole"][:3])
                        + (", a file" if len(sort["whole"]) == 1 else ", files")
                        + " that can only be copied whole (a library, a picture or a minified file, not text to"
                          " edit), so the release's version waits rather than replace this Rouh's own.")
    # Nothing for a model to write: every file the release's own, or merged by git beside this Rouh's own
    # lines. The protected core's checks and this Rouh's own (rouh/selfcheck/) still run on it.
    git_only = not sort["clash"] and core_features().get("exact_copies") == 1
    # A database change copied exactly, into a Rouh whose migrations are shared main's own: the
    # protected core rehearses it on a full copy of the database with a fixed plan and proof.
    exact_db = bool(row["database"]) and git_only and not _refused_here(row, start) \
        and not any(migration_file(f) for f in sort["merged"]) and not own_schema(row, work)
    if row.get("whole"):
        # What a model writes here is the clash and nothing else: the migrations go in exactly as the release has them,
        # rehearsed on a copy of the database, unless this Rouh's schema is not the release's.
        exact_db = bool(row["database"]) and core_features().get("exact_copies") == 1 and not _refused_here(row, start) and \
            not any(migration_file(f) for f in [*sort["clash"], *sort["merged"]]) and not own_schema(row, work)
    needs_model = bool(sort["clash"]) or (row["database"] and not exact_db) or (row["security"] and not git_only)
    if sort["clash"] and not _refused_here(row, start) and not own_commits(work, row["parent"]):
        # The release as it is, or not yet: there is nothing here to fit it to. (A database whose rows the
        # release's migration could not take is its owner's own, and is still fitted.)
        why = str((ledger().get("whole_release") or {}).get("why") or "")
        raise u.Refused("The release did not go in as it is, and this Rouh has no change of its own for a model to fit it to"
                        + (": " + why[:400] if why else "."))
    u._step(("adapting" if sort["clash"] else "checking" if needs_model else "copying") + ": " + row["purpose"])
    copied = copy_exact(row, work, sort["exact"])
    for f, data in {**sort["merged"], **sort["carried"]}.items():
        if data is None:
            u._git("rm", "-q", "-f", "--ignore-unmatch", "--", f, cwd=work, check=True)
            continue
        if not (work / f).exists():
            u._git("restore", "--source=" + row["master"], "--staged", "--worktree", "--", f, cwd=work, check=True)
        (work / f).write_bytes(data)
        u._git("add", "--", f, cwd=work, check=True)
    reached = still_reached(work, row["parent"], here, row["master"], lambda f: (work / f).read_bytes()
                            if (work / f).is_file() and not (work / f).is_symlink() else None)
    for f, data in reached.items():
        (work / f).write_bytes(data)
    # The files the code went to are the release's own but for what is carried there, so they are no exact copies.
    copied = {f: blob for f, blob in copied.items() if f not in reached and f not in sort["opened"]}
    touched = sorted({*sort["merged"], *sort["carried"], *reached, *sort["opened"]})
    said = _taken_said(row, copied, sort)
    if needs_model:
        model_pick()
        open_to = sort["clash"] + [f for f in sort["opened"] if f not in sort["clash"]]
        view = {**row, "files": open_to, "all_files": open_to if row.get("whole") else row["files"], "to_adapt": open_to, "parts": sort["parts"],
                "in_place_exact": sorted(copied), "in_place_merged": [f for f in touched if f not in open_to]}
        if row.get("whole"):
            view.update(_about(row, open_to), database=bool(row["database"]) and not exact_db)
        plan = fit(row, view, work, feedback)
        row["depends_on"] = view.get("depends_on", row.get("depends_on", []))
        check_exact(work, copied)
        entry.update(security=bool(view["security"]), proof=str(plan.get("proof") or ""),
                     not_applicable=bool(plan.get("not_applicable")), model=plan.get("model", ""),
                     database_plan=plan.get("database_plan"))
        said = (said + " " if copied or touched else "") + str(plan.get("reason") or "")
    elif exact_db:
        plan = exact_database(said)
        entry.update(proof=plan["proof"], database_plan=plan["database_plan"])
        said = plan["reason"]
    u._git("add", "-A", cwd=work, check=True)
    u._git("commit", "-q", "--allow-empty", "-m", "Rouh-master-change: " + row["master"], cwd=work, check=True)
    exact_only = not needs_model and not touched and not sort["clash"]
    return {**entry, "commit": _git("rev-parse", "HEAD", cwd=work), "status": "copied" if exact_only else "adapted",
            "reason": said, "database": bool(row["database"]), "exact_db": exact_db, "exact": copied, "merged": touched, "carried": bool(sort["carried"]),
            "older": sorted(sort.get("older") or [])}


def _not_taken(doc: dict, row: dict, reason: str, plan_wait: bool = False) -> dict:
    if plan_wait:
        # Nothing is wrong with the change: it waits for the plan, and Rouh does not bring itself to the newest
        # release over this Rouh's own lines meanwhile (`code_update.auto_unstuck_when`).
        row.setdefault("plan_wait", time.time())
        _waiting(doc, row, reason)
        return row
    row.pop("plan_wait", None)
    if reason == "needs a frontier model":
        reason += (" (it changes the database, so a Smart-tier model must fit and prove it)" if row["database"]
                   else " (a security change, so a Smart-tier model must prove it)" if row["security"]
                   else " (its lines clash with this Rouh's own, so a Smart-tier model must adapt them)")
    row["tries"] = int(row.get("tries") or 0) + 1
    _waiting(doc, row, reason)
    return row


def _stopped_row(rows: list[dict], unit: dict, refused: str = "") -> dict:
    """The released change a stop is told of: the first one that touches what clashed, else the first that changes the
    database when that is what was refused, else the last."""
    clash = set(unit.get("clash") or [])
    return next((r for r in rows if clash & set(r["files"])), None) or \
        (next((r for r in rows if r.get("database")), None) if "rehears" in refused or "migrat" in refused else None) or rows[-1]


def _each(rows: list[dict], unit: dict, entry: dict) -> list[dict]:
    """How each released change came in, from how the finished release did; the proof goes with the last one."""
    if not unit.get("whole"):
        return [entry]
    exact, out = set(entry.get("exact") or {}), []
    for r in rows:
        same = set(r["files"]) <= exact or not r["files"]
        out.append({"master": r["master"], "status": "copied" if same else "adapted", "git": True, "database": bool(r.get("database")),
                    "proof": EXACT_DB_PROOF if r.get("database") and entry.get("exact_db") else "",
                    "reason": "Copied exactly from the release, with the changes released beside it." if same else entry["reason"]})
    if entry.get("model"):
        out[-1].update({k: entry.get(k) for k in ("proof", "model", "security", "not_applicable")},
                       database_plan=None if entry.get("exact_db") else entry.get("database_plan"))
    return out


def take_all(doc: dict, rel: dict, by: str, work: Path, since: float) -> dict | None:
    """Every change still to take, prepared as the one change they are (`one_change`) beside the running Rouh and handed
    over as one undo point; None when it went, else the change it stopped at, with nothing of the release taken.
    `since` is when this pass began."""
    start = _git("rev-parse", "HEAD", cwd=work)
    rows = [r for r in doc["changes"] if r.get("status") not in TAKEN]
    if not rows:
        return None
    held = next((r for r in rows if was_put_back(r)), None)
    if held:
        return held
    try:
        unit = one_change(doc, rows, work)
    except u.Refused as exc:
        return _not_taken(doc, rows[0], str(exc))
    got = prepared(doc, [unit], work, start)
    told = ""               # What the protected core said of it, for the adapting job's next try.
    for attempt in range(3):
        if not got:
            try:
                got = [prepare(unit, work, start, told)]
            except Exception as exc:  # noqa: BLE001 - said on the row, and the release waits
                u._git("reset", "--hard", start, cwd=work, check=True)
                u._git("clean", "-fdq", cwd=work, check=True)
                said = str(exc)
                if not isinstance(exc, (u.Refused, ValueError)):
                    # The model's own words, never the class alone: "BadRequestError" said nothing of why
                    # every adapting job on a Rouh was refused (19 November 2026).
                    u.log.warning("update: the adapting job for %s failed: %s", unit["master"][:12], failure_said(exc, 2000))
                    said = f"The adapting job could not finish: {failure_said(exc)}"
                row = _stopped_row(rows, unit)
                row["unfit"] = isinstance(exc, (Exhausted, Waits, OwnFile))
                return _not_taken(doc, row, said, plan_wait=isinstance(exc, PlanWait))
            _keep(doc, got, work, start)
        entry = got[0]
        entries = _each(rows, unit, entry)
        tree = _git("rev-parse", "HEAD^{tree}", cwd=work)
        if tree == _git("rev-parse", start + "^{tree}", cwd=work):
            # Nothing of this Rouh's own code changes (release tooling, or changes it has already).
            for row, e in zip(rows, entries):
                row.update(status="copied", local=start, point=None, at=time.time(), reason=e["reason"],
                           release=rel["commit"], put_back=None, blocked_by=None)
            _forget_answer(unit)
            doc.pop("prepared", None)
            doc.pop("unit", None)
            doc["through"] = _through(doc)
            save(doc)
            return None
        whole = doc.get("whole_release") or {}
        # The very tree git made of the whole release a moment ago, which was just refused: not asked twice.
        refused = str(whole.get("why") or "") if whole.get("refused_tree") == tree and \
            float(whole.get("at") or 0) >= since else None
        if refused is None:
            u._step(f"checking the whole release {rel['commit'][:12]}: {len(rows)} change{'' if len(rows) == 1 else 's'}")
            refused = hand_over(doc, rows, entries, rel, by, work, start, tree)
            if refused is None:
                return None  # A restart may interrupt here. The durable continuation precedes the proposal.
        again = True
        if entry.get("exact_db") and not PROOF_FAILED.search(refused) and \
                (NOT_EXPANDED in refused or "rehearsal" in refused or CHANGED_ROWS.search(refused)):
            # Its exact copy did not pass the rehearsal: the next try gives it to the adapting job.
            unit["exact_db_refused"] = start
            refused = "Copied exactly, its migration did not pass the protected rehearsal: " + refused
        elif entry.get("model"):
            pass            # Asked again, told what did not pass.
        elif entry.get("carried"):
            # Its own lines were laid where their code went, and that did not pass: a model sees to what is wrong.
            unit["carry_refused"] = start
        else:
            again = False
        doc.pop("prepared", None)
        if not again or attempt == 2:
            # What was prepared did not pass as it is: the next try starts afresh.
            row = _stopped_row(rows, unit, refused)
            row["unfit"] = bool(entry.get("model"))     # Every answer there was did not do.
            return _not_taken(doc, row, "The release did not pass its checks here: " + refused)
        told, got = refused, []
        u._git("reset", "--hard", start, cwd=work, check=True)
        u._git("clean", "-fdq", cwd=work, check=True)
    return None


# --- One change never holds a release (2 January 2027) --------------------------------------------------
#
# ‹owner›, of a release of 32 changes that waited behind one: "one feature shouldn't stop everything. We have been
# through that." Taking a release without one of its changes is no way out: that made code that never ran anywhere, and
# broke Rouhs. The other side is: what does not fit is always a place where a change of this Rouh's own and the release
# meet, and the release runs without that one. So when a model could not fit the two, the release goes in at once, in the
# same pass, with that own change set aside whole, named, its data kept, and every other own change in place. Then it is
# put back by itself, one at a time, fitted to the code that now runs (`give_back`), which holds nothing up.
#
# Until this day the way out was Unstuck alone, up to an hour later: it starts from the release this Rouh was once
# installed from rather than the one it has, so it set aside more than had to be, and what it set aside came back only
# where git could do it alone.


def _touched(work: Path, commit: str) -> set[str]:
    return set(filter(None, u._git("diff", "--name-only", "-z", "--no-renames", commit + "^", commit, cwd=work, check=True).stdout.split("\0")))


def _clashing(work: Path, f: str, theirs: str, commits: list[str]) -> set[str]:
    """Which of this Rouh's own changes to a file do not fit on the release's version of it."""
    now, out = _blob_id(work, theirs, f), set()
    for c in commits:
        before, after = _blob_id(work, c + "^", f), _blob_id(work, c, f)
        merged = _merge(work, now, before, after, f) if now and before and after else None
        if merged is None:
            out.add(c)
        else:
            now = _write(work, "100644", merged).split()[1]
    return out


def _without(work: Path, base: str, commits: list[str], touched: dict, out: set[str], clashed: set[str]) -> dict:
    """{path: "mode blob"} of every file the changes in `out` touched, as it is with this Rouh's other changes only. One
    that stands on a change set aside goes with it. What says what the database is stays: its tables and rows do."""
    while True:
        files: dict = {}
        for f in sorted({f for c in out for f in touched[c] if f in clashed or not database_file(f)}):
            have = _have(work, base, f)
            for c in (c for c in commits if c not in out and f in touched[c]):
                before, after = _have(work, c + "^", f), _have(work, c, f)
                if have == before:
                    have = after
                    continue
                merged = _merge(work, have.split()[1], before.split()[1], after.split()[1], f) if have and before and after else None
                if merged is None:
                    out.add(c)
                    break
                have = _write(work, after.split()[0], merged)
            else:
                files[f] = have
                continue
            break
        else:
            return files


def without_clashes(work: Path, through: str, release: str, more: str = "") -> tuple[str, list[str]]:
    """The release with every change of this Rouh's own that fits beside it, and the ones that do not, oldest first:
    (tree, commits), or ("", []) when nothing of its own clashes or no such tree can be made. `more`: without those
    that changed a file the release changes too ("near"), or without any ("all")."""
    base, theirs = _tree_without(work, through), _tree_without(work, release)
    settled, later = _settled(work, through, release, base)
    commits = own_commits(work, through)
    touched = {c: _touched(work, c) for c in commits}
    near = set(filter(None, u._git("diff", "--name-only", "-z", "--no-renames", through, release, cwd=work, check=True).stdout.split("\0")))
    out: set[str] = {c for c in commits if more == "all" or (more == "near" and touched[c] & near)}
    clashed: set[str] = set()
    given: dict = _without(work, base, commits, touched, out, clashed) if out else {}
    for _ in range(len(commits) + 2):
        ours = _git("commit-tree", _tree_with(work, settled, given) if given else settled, "-p", "HEAD", "-m", "this Rouh's code", cwd=work)
        tree, clashes = _merged(work, base, ours, theirs, through, frozenset(out))
        if not clashes:
            break
        found: set[str] = set()
        for f in clashes:
            here = [c for c in commits if c not in out and f in touched[c]]
            found |= _clashing(work, f, theirs, here) or set(here)
        if not found and set(clashes) <= clashed:
            return "", []       # Neither this Rouh's own changes nor anything an earlier update wrote.
        clashed |= set(clashes)
        out |= found
        given = {**{f: _have(work, base, f) for f in clashed}, **_without(work, base, commits, touched, out, clashed)}
    else:
        return "", []
    if not out:
        return "", []
    return _tree_with(work, tree, {**later, **_owned(work, tree)}), [c for c in commits if c in out]


def _owned(work: Path, tree: str) -> dict:
    """The map of whose each file is, with the database files of a change set aside given to the update's own gene."""
    name = "rouh/genes/owners.json"
    have = _have(work, tree, name)
    main = set(_git("ls-tree", "-r", "--name-only", "refs/heads/main").splitlines())
    own = [f for f in _git("ls-tree", "-r", "--name-only", tree, cwd=work).splitlines() if database_file(f) and f not in main]
    if not have or not own:
        return {}
    doc = json.loads(_bytes(work, "cat-file", "blob", have.split()[1]))
    listed = {f for g in doc["genes"].values() for f in g.get("files", [])}
    gene = next((g for g in doc["genes"].values() if UPDATE_STEP[0] in g.get("files", [])), None)
    left = [f for f in own if f not in listed]
    if gene is None or not left:
        return {}
    gene["files"] += left
    return {name: _write(work, have.split()[0], (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode())}


def set_aside(doc: dict, rel: dict, by: str, work: Path) -> bool:
    """The release now, without the changes of this Rouh's own that could not be fitted to it; True when it went to the
    protected core. Those whose lines clash first. When that does not pass the checks either, an own change breaks the
    release without touching its lines, or the release itself is at fault: so without the ones in the files it changed,
    then without any. Nothing is set aside unless the release passes without it, and each comes back by itself."""
    tried: list = []
    for more in ("", "near", "all"):
        got = _set_aside(doc, rel, by, work, more, tried)
        if got:
            return True
        if got is None:
            return False        # The protected core itself is not there, or the release cannot be read.
    return False


def _set_aside(doc: dict, rel: dict, by: str, work: Path, more: str, tried: list) -> bool | None:
    rows = [r for r in doc["changes"] if r.get("status") not in TAKEN]
    start, through = _START[0], _through(doc)
    u._git("reset", "--hard", start, cwd=work, check=True)
    u._git("clean", "-fdq", cwd=work, check=True)
    u._step("bringing the release in without what does not fit")
    try:
        tree, commits = without_clashes(work, through, rows[-1]["master"], more)
    except (u.Refused, ValueError) as exc:
        u.log.warning("update: no release without what does not fit: %s", exc)
        return None
    if not commits or commits in tried:
        return False
    tried.append(commits)
    was = doc.get("set_aside")
    new = [{"master": c, "parent": _git("rev-parse", c + "^", cwd=work), "purpose": _git("show", "-s", "--format=%s", c, cwd=work)[:200],
            "release": rows[-1]["master"]} for c in commits]
    said = ("Came in with the whole release. Set aside meanwhile, and put back by itself once it is fitted: "
            + "; ".join(f"“{c['purpose'][:120]}”" for c in new[:6]) + ".")
    entries = [{"master": r["master"], "status": "adapted", "reason": said, "git": True, "database": bool(r.get("database")),
                "proof": EXACT_DB_PROOF if r.get("database") else ""} for r in rows]
    # Written down before it goes: the restart that follows may cut this off.
    doc["set_aside"] = {"at": time.time(), "commits": [*(c for c in (was or {}).get("commits", []) if c["master"] not in commits), *new]}
    save(doc)
    refused = hand_over(doc, rows, entries, rel, by, work, start, tree)
    if refused is None:
        return True
    doc["set_aside"] = was
    doc["aside_refused"] = refused[:1500]
    save(doc)
    u.log.warning("update: the release without what does not fit was refused: %s", refused[:300])
    return False


def aside(doc: dict | None = None) -> list[dict]:
    """This Rouh's own changes that are set aside now, oldest first."""
    doc = doc if doc is not None else ledger()
    here = _through(doc) if doc.get("changes") or doc.get("installed") else ""
    return [c for c in (doc.get("set_aside") or {}).get("commits", []) if not c.get("back")
            and here and _git_ok("merge-base", "--is-ancestor", c["release"], here)]


#: A change set aside is fitted to each newer release once, this many times in all, and no oftener than this.
BACK_TRIES, BACK_EVERY = 8, 20 * 3600
OWN_AGAIN = "Rouh-own-again"
BACK_SAID = "“{}”, which an update had set aside, is back in this Rouh, fitted to the newest version."
GIVEN_UP = ("“{}”, which an update had set aside, could not be fitted to the newest version. Its data is kept. Ask for it again here, "
            "in your own words, and Rouh builds it on the version it has now.")


def _keep_aside(change: dict) -> None:
    """One change set aside, written down in the record as it is now: fitting and checking it takes long, and what an
    update wrote meanwhile stays."""
    with _recording():
        doc = ledger()
        commits = (doc.get("set_aside") or {}).get("commits", [])
        commits[:] = [change if c["master"] == change["master"] else c for c in commits]
        save(doc)


def give_back() -> str:
    """One of this Rouh's own changes that a release went in without, back in its code. What to say of it, or ""."""
    doc, code = ledger(), u.code_dir()
    now = time.time()
    todo = aside(doc)
    if not todo:
        return ""
    for c in todo:
        if u._git("log", "-1", "--format=%H", f"--grep=^{OWN_AGAIN}: {c['master']}", "HEAD", cwd=code).stdout.strip():
            _keep_aside({**c, "back": now})     # It went live, and the restart cut off the writing down.
            return BACK_SAID.format(c["purpose"])
    change = next((c for c in todo if int(c.get("tries") or 0) < BACK_TRIES and c.get("tried_on") != _through(doc)
                   and (not c.get("tries") or now - float(c.get("at") or 0) > BACK_EVERY)), None)
    if change is None or u._git("status", "--porcelain", cwd=code).stdout.strip():
        return ""
    change.update(tries=int(change.get("tries") or 0) + 1, tried_on=_through(doc), at=now, said="It was cut off.")
    _keep_aside(change)
    try:
        said = _give_back(change, doc)
    except PlanWait as exc:
        change.update(tries=change["tries"] - 1, tried_on="", said=str(exc))
        said = None
    except Exception as exc:  # noqa: BLE001 - kept with the change, and tried on the next release
        said = str(exc) if isinstance(exc, (u.Refused, ValueError)) else failure_said(exc)
    if said is not None:
        change.update(said=said[:1500], **({} if said else {"back": time.time()}))
    _keep_aside(change)
    u.log.info("update: own change %s: %s", change["master"][:12], change["said"][:300] or "back")
    if change.get("back"):
        return BACK_SAID.format(change["purpose"])
    return GIVEN_UP.format(change["purpose"]) if change["tries"] >= BACK_TRIES else ""


def _give_back(change: dict, doc: dict) -> str:
    """"" when it is live again, else why not."""
    from . import guardface

    code, commit = u.code_dir(), change["master"]
    with tempfile.TemporaryDirectory(prefix="rouh-own-", dir=u.folder()) as tmp:
        work = Path(tmp) / "work"
        u._git("clone", "-q", "--no-hardlinks", str(code), str(work), cwd=tmp, check=True)
        u._git("fetch", "-q", str(code), commit, cwd=work, check=True)
        u._git("fetch", "-q", str(code), f"+{commit}:refs/rouh/own/{commit[:16]}", cwd=master_repo(), check=True)
        start = _git("rev-parse", "HEAD", cwd=work)
        tree, clashes = _merged(work, commit + "^", commit, start)
        if clashes:
            r = u._git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-X", "no-renames",
                       f"--merge-base={commit}^", start, commit, cwd=work)
            tree = r.stdout.splitlines()[0].strip()
            stopped = sorted({f for f in r.stdout.splitlines()[1:] if f.strip()})
            fitted = {f: _fit_file(work, f, "", commit + "^", commit, start) for f in stopped}
            clashes = [f for f in stopped if not fitted[f]]
            tree = _tree_with(work, tree, {f: fitted[f] or _have(work, start, f) for f in stopped})
        u._git("read-tree", "-u", "--reset", tree, cwd=work, check=True)
        if clashes:
            if any(opaque(work, start, f) or opaque(work, commit, f) for f in clashes):
                return "it changed a file that is only ever copied whole: " + ", ".join(clashes[:3])
            files = sorted(_touched(work, commit))
            fit(change, {"master": commit, "parent": change["parent"], "purpose": change["purpose"], "files": clashes, "all_files": files,
                         "to_adapt": clashes, "own": True, "database": False, "security": False, "opaque": [], "depends_on": [],
                         "in_place_merged": [f for f in files if f not in clashes]}, work)
        join_migrations(work, doc["through"])
        u._git("add", "-A", cwd=work, check=True)
        if _git("write-tree", cwd=work) == _git("rev-parse", start + "^{tree}", cwd=work):
            return ""           # The release does all of it already.
        genes = [x for x in _git("show", "-s", "--format=%B", commit, cwd=work).splitlines() if x.startswith("Gene: ")]
        u._git("commit", "-q", "-m", change["purpose"], "-m", "This Rouh's own change, which an update had set aside, fitted to the release that runs now.",
               "-m", "\n".join([*dict.fromkeys(genes), f"{OWN_AGAIN}: {commit}"]), cwd=work, check=True)
        new = _git("rev-parse", "HEAD", cwd=work)
        u._git("fetch", "-q", str(work), "+HEAD:refs/rouh/update/own", cwd=code, check=True)
    checks_refuse = _newer("codechanges", "checks_refuse")
    refused = checks_refuse(start, new, skip=("design",), why_skipped="its screens were this Rouh's own before") if checks_refuse else ""
    if not refused:
        try:
            answer = guardface.ask("propose", commit=new, why="This Rouh's own change, put back: " + change["purpose"][:300],
                                   by="Rouh's update", timeout=3600)
            refused = "" if answer.get("ok") else str(answer.get("refused") or "the protected core refused it")
        except guardface.Unavailable:
            return "Rouh started again while it was checked."
        except guardface.Refused as exc:
            refused = str(exc)
    if refused and change.get("answer"):
        _asked(change, change["answer"]["key"], refused)
    return refused


# --- What Unstuck left out, put back (30 December 2026) ---------------------------------------------
#
# Unstuck (guard/rouh_guard/unstuck.py) brings a stuck Rouh to the newest release and leaves out, whole, each
# of its own changes that does not fit there: kept in its history, named, and gone from the code that runs. A Rouh
# stopped by one file cut into nine so lost everything one night had built for its owner. They are laid over the
# release again here, each whole or not at all, with what `carry` can do that the catch-up cannot: at the next
# quiet moment, as one undo point through the protected core's checks, and again at each new release for what
# still did not fit.


#: How bin/rouh-catch-up begins the list of the changes it left out, in the message of its commit.
LEFT_WHOLE = "Its own changes left out whole"


def _left_out(core: dict) -> dict | None:
    """What the last Unstuck left out: {"key", "commits": [(commit, subject)]}, oldest first; None for nothing."""
    from . import guardface

    last = core.get("unstuck") or {}
    if not last.get("ok") or last.get("going") or not last.get("before") or not last.get("commit"):
        return None
    before = next((p["commit"] for p in guardface.ask("points").get("points", []) if p.get("n") == last["before"]), "")
    code = u.code_dir()
    if not before or u._git("cat-file", "-e", before, cwd=code).returncode:
        return None
    r = u._git("log", "--reverse", "--no-merges", "--min-parents=1", "--format=%H %s", "--invert-grep",
               *("--grep=" + x for x in RELEASED_COMMIT), before, cwd=code)
    own = [tuple(x.split(" ", 1)) for x in r.stdout.splitlines() if " " in x]
    if not u._git("merge-base", "--is-ancestor", before, last["commit"], cwd=code).returncode:
        # Its history goes on, and the commit names what did not come along (bin/rouh-catch-up); the protected
        # core's own record of that Unstuck does not.
        said = _git("show", "-s", "--format=%B", last["commit"], cwd=code)
        _, _, named = said.partition(LEFT_WHOLE)
        names = {x[2:].strip() for x in named.split("\n\n")[0].splitlines() if x.startswith("- ")}
        own = [x for x in own if x[1].strip() in names]
    return {"key": before + ":" + last["commit"], "commits": own} if own else None


def put_back_own() -> str:
    """This Rouh's own changes that Unstuck left out, back in its code. Says what it did, "" when nothing is to do."""
    from . import guardface

    doc = ledger()
    if not doc.get("through"):
        return ""
    core = guardface.ask("status")
    left = _left_out(core)
    was = doc.get("put_back_own") or {}
    if left is None or (was.get("key") == left["key"] and (was.get("done") or was.get("through") == doc["through"])):
        return ""
    through, code = doc["through"], u.code_dir()
    record: dict = {"key": left["key"], "through": through, "at": time.time(), "done": False, "came": [], "left": []}

    def keep(**more) -> None:
        now = ledger()
        now["put_back_own"] = {**record, **more}
        save(now)

    keep(said="It was cut off.")        # Whatever stops it, it is not tried again on this release.
    if u._git("status", "--porcelain", cwd=code).stdout.strip():
        return ""
    with tempfile.TemporaryDirectory(prefix="rouh-own-", dir=u.folder()) as tmp:
        work = Path(tmp) / "work"
        u._git("clone", "-q", "--no-hardlinks", str(code), str(work), cwd=tmp, check=True)
        start = onto = _git("rev-parse", "HEAD", cwd=work)
        genes: list[str] = []
        for commit, subject in left["commits"]:
            u._git("fetch", "-q", str(code), commit, cwd=work, check=True)
            tree, clashes = _merged(work, commit + "^", commit, onto)
            if clashes:
                record["left"].append({"subject": subject[:200], "files": clashes[:6]})
                continue
            if tree != _git("rev-parse", onto + "^{tree}", cwd=work):
                onto = _git("commit-tree", tree, "-p", onto, "-m", subject, cwd=work)
                record["came"].append(subject[:200])
                genes += [x for x in _git("show", "-s", "--format=%B", commit, cwd=work).splitlines() if x.startswith("Gene: ")]
        if not record["came"]:
            keep(done=not record["left"])
            return ""
        u._git("read-tree", "-u", "--reset", onto, cwd=work, check=True)
        join_migrations(work, through)
        u._git("add", "-A", cwd=work, check=True)
        u._git("commit", "-q", "-m", "This Rouh's own changes that an update had left out, back in its code",
               "-m", "\n".join("- " + x for x in record["came"]), *(["-m", "\n".join(dict.fromkeys(genes))] if genes else []), cwd=work, check=True)
        commit = _git("rev-parse", "HEAD", cwd=work)
        u._git("fetch", "-q", str(work), "+HEAD:refs/rouh/update/own", cwd=code, check=True)
    checks_refuse = _newer("codechanges", "checks_refuse")
    refused = checks_refuse(start, commit, skip=("design",), why_skipped="its screens were this Rouh's own before") if checks_refuse else ""
    if not refused:
        try:
            answer = guardface.ask("propose", commit=commit, why="This Rouh's own changes that an update had left out: "
                                   + "; ".join(record["came"])[:300], by="Rouh's update", timeout=3600)
        except guardface.Unavailable:
            return "Rouh starts again"  # It is in, or not: the next look at the same record says nothing more.
        except guardface.Refused as exc:
            answer = {"refused": str(exc)}
        refused = "" if answer.get("ok") else str(answer.get("refused") or "the protected core refused it")
    keep(done=not refused and not record["left"], said=refused[:1500])
    u.log.info("update: this Rouh's own changes put back: %s; left: %s; %s", len(record["came"]), len(record["left"]), refused[:300] or "live")
    return "" if refused else "put back this Rouh's own changes that an update had left out"


# --- The newest release that works here (2 January 2027) ------------------------------------------------
#
# ‹owner›, 2 January 2027: "we need to resolve this for all kinds of situations and future scenarios". A release can
# fail on a Rouh with nothing of that Rouh's own to blame: a check that does not pass on its data, a database change
# its rows do not allow. Setting its own changes aside cannot help, and until this day everything released before the
# fault waited with it. Every release was whole and passed every test, so this Rouh then takes the newest earlier one
# that passes here: never a mix, always a version that was out. The makers are told of the one that failed
# (`update_report`), and the next release is taken from there.

#: Earlier releases tried in the place of one, each once; and how long the one that failed is then left alone.
STEPS_BACK, LEFT_ALONE = 3, 20 * 3600


def _only_to(doc: dict, commit: str) -> None:
    """The record as it is for a Rouh that was told of no release after `commit`; a later look lists the rest anew."""
    at = [r["master"] for r in doc["changes"]].index(commit)
    doc["changes"] = [r if r.get("status") in TAKEN else {**r, "status": "waiting", "reason": NOT_TRIED, "tries": 0, "blocked_by": None}
                      for r in doc["changes"][:at + 1]]
    doc["seen"] = commit
    for k in ("prepared", "unit", "whole_release"):
        doc.pop(k, None)


def _earlier(doc: dict, rel: dict, stopped: dict, tried: list[str]) -> dict | None:
    """The release to try next in the place of `rel`: the newest from before the change it stopped at, then halfway
    down what is left."""
    order = [r["master"] for r in doc["changes"]]
    first = next((i for i, r in enumerate(doc["changes"]) if r.get("status") not in TAKEN), len(order))
    most = min([len(order) - 1, *(order.index(c) for c in tried if c in order)])
    out = {}
    for r in [*(rel.get("recent") or []), *((u.state().get("release") or {}).get("recent") or [])]:
        c = current(r.get("commit"))
        if c in order and first <= order.index(c) < most:
            out[order.index(c)] = {**r, "commit": c}
    if not out or len(tried) >= STEPS_BACK:
        return None
    places = sorted(out)
    before = [i for i in places if i < order.index(stopped["master"])]
    return out[places[(len(places) - 1) // 2] if tried else before[-1] if before else places[-1]]


def step_back(doc: dict, rel: dict, by: str, work: Path, stopped: dict) -> bool:
    """An earlier release in the place of one that does not pass here; True when one went to the protected core. Else
    the record is as it was."""
    kept = dict(doc)
    back = doc.get("back") or {}
    tried = list(back.get("tried") or []) if back.get("for") == rel["commit"] and back.get("on") == _START[0] else []
    whole = doc.get("whole_release") or {}
    # What the checks said of the release as git merged it; a later try may have ended on less, such as no model to ask.
    said = f"The release did not pass its checks here: {whole.get('why')}" if whole.get("refused_tree") and \
        whole.get("release") == rel["commit"] and whole.get("start") == _START[0] else str(stopped.get("reason") or "")
    why = {"for": rel["commit"], "on": _START[0], "number": str(rel.get("number") or ""), "change": stopped["master"], "reason": said[:600]}
    while (older := _earlier(kept, rel, stopped, tried)) is not None:
        tried.append(older["commit"])
        doc.clear()
        doc.update(kept)
        _only_to(doc, older["commit"])
        # Written down before it goes: the restart that follows may cut this off.
        doc["back"] = {**why, "tried": tried, "took": {k: v for k, v in older.items() if k != "recent"}, "at": time.time()}
        save(doc)
        u._git("reset", "--hard", _START[0], cwd=work, check=True)
        u._git("clean", "-fdq", cwd=work, check=True)
        _END[:] = [older["commit"]]
        u._step(f"the newest release does not pass here yet; trying the one before it, {u.label(older['commit'], older)}")
        since = time.time()
        if whole_release(doc, older, by, work):
            return True
        at = take_all(doc, older, by, work, since)
        if at is None or (not at.get("plan_wait") and set_aside(doc, older, by, work)):
            return True
        if at.get("plan_wait"):
            break
    doc.clear()
    doc.update(kept)
    doc["back"] = {**why, "tried": tried, "took": None, "at": time.time()}
    _END[:] = [rel["commit"]]
    save(doc)
    return False


def stepped_back(doc: dict | None = None) -> dict:
    """The release that did not pass here, while this Rouh runs an earlier one in its place; {} when there is none."""
    doc = doc if doc is not None else ledger()
    back = doc.get("back") or {}
    return back if back.get("took") and doc.get("changes") and _through(doc) == back["took"]["commit"] else {}


def _newest_known(rel: dict, doc: dict) -> dict:
    """`rel`, or the newer release that came out while this update was on its way: the record lists its
    changes already, and what goes in is named for the release it is."""
    new = u.state().get("release") or {}
    commit, order = current(new.get("commit")), [r["master"] for r in doc["changes"]]
    if commit not in order or (rel["commit"] in order and order.index(commit) <= order.index(rel["commit"])):
        return rel
    new = {**new, "commit": commit}
    run = u.state().get("run") or {}
    if run and not run.get("done"):
        u._change(run={**run, "release": new})
    return new


def advance(rel: dict, by: str, work: Path) -> None:
    """One pass of an update: the whole release as one protected undo point, or nothing of it."""
    reconcile_ledger()
    b = u.base()
    back = stepped_back()
    if back and back["for"] == current(rel["commit"]) and time.time() - float(back["at"]) < LEFT_ALONE:
        # An earlier release just went in in its place: this pass only writes that down.
        rel, doc = {**back["took"]}, ledger()
        _only_to(doc, rel["commit"])
        save(doc)
    else:
        doc = scan(rel, b)
        # A release named before shared main's history was rewritten is walked as the commit it now is.
        rel = _newest_known({**rel, "commit": current(rel["commit"])}, doc)
    from . import guardface

    if (guardface.ask("status").get("features") or {}).get("master_changes") != 1:
        for row in doc["changes"]:
            if row.get("status") not in TAKEN:
                _waiting(doc, row, "needs the protected core's per-change update and database rehearsal gate")
        raise u.Refused("needs the protected core's per-change update and database rehearsal gate")
    # A batch survives all of its per-change restarts; a later retry starts a fresh account
    # of what came in, rather than reporting this Rouh's lifetime totals as today's update.
    if not u.state().get("continue_update") or (doc.get("session") or {}).get("release") != rel["commit"]:
        doc["session"] = {"release": rel["commit"],
                          "before": [r["master"] for r in doc["changes"] if r.get("status") in TAKEN]}
        save(doc)
    # Mark the session before the first proposal: if it restarts us, we keep walking the list.
    u._change(continue_update={"release": rel, "by": by})
    if not u._git("status", "--porcelain", cwd=u.code_dir()).stdout.strip() == "":
        raise u.Refused("This Rouh has uncommitted work; the update will try again later.")
    if work.exists():
        shutil.rmtree(work)
    u._git("clone", "-q", "--no-hardlinks", str(u.code_dir()), str(work), cwd=work.parent, check=True)
    # Every release commit's objects beside this Rouh's code, so each file is taken by git, never as text.
    u._git("fetch", "-q", str(master_repo()), rel["commit"], cwd=work, check=True)
    _END[:] = [rel["commit"]]
    _START[:] = [_git("rev-parse", "HEAD", cwd=work)]
    for row in doc["changes"]:
        # A release that was put back is set aside, and the next one brings its changes in again.
        if was_put_back(row) and row.get("release") and current(row["release"]) != rel["commit"]:
            row.update(status="waiting", put_back=None, reason=NOT_TRIED, tries=0)
    save(doc)
    # The whole release at once when git alone can merge this Rouh's own commits with it (13 December
    # 2026); else each change is prepared beside the running Rouh, and they go in together.
    since = time.time()
    if whole_release(doc, rel, by, work):
        return  # A restart may interrupt here. The durable continuation precedes the proposal.
    stopped = take_all(doc, rel, by, work, since)
    now = u.state()
    if stopped is None and (now.get("pending") or (now.get("continue_update") or {}).get("start")):
        return
    if stopped is not None:
        if repair_alone(doc, rel, by, work, stopped):
            return  # Started again on the repair, it takes up the rest of the release once more.
        if (stopped.get("unfit") or int(stopped.get("tries") or 0) >= 2) and not stopped.get("plan_wait") and not was_put_back(stopped) \
                and u.mode() != "own" and not getattr(u, "on_its_own", lambda: False)() and set_aside(doc, rel, by, work):
            return  # The release is in. What did not fit is put back later (`give_back`), and held nothing up.
        if (stopped.get("unfit") or int(stopped.get("tries") or 0) >= 2) and not stopped.get("plan_wait") and not was_put_back(stopped) \
                and u.mode() != "own" and step_back(doc, rel, by, work, stopped):
            return  # The newest release that passes here is in.
        hold_after(doc, stopped)
    out = shown()
    earlier = set((doc.get("session") or {}).get("before", []))
    came_in = [r for r in doc["changes"] if r["master"] not in earlier and r.get("status") in TAKEN]
    counts = {k: sum(r["status"] == k for r in came_in) for k in TAKEN}
    summary = f"{counts['copied']} copied exactly, {counts['adapted']} adapted, {out['waiting']} waiting."
    back = stepped_back(doc)
    if back:
        summary += (f" Version {back['number'] or 'released after it'} did not pass its checks here, so this Rouh runs the newest one that does. "
                    "Nothing for you to do: the next version is taken by itself.")
    waiting = [r for r in doc["changes"] if r["status"] not in TAKEN]
    fingerprint = hashlib.sha256(json.dumps([(r["master"], r["status"], r.get("reason"))
                                           for r in doc["changes"]], sort_keys=True).encode()).hexdigest()[:20]
    previous = u.state().get("last") or {}
    once = stopped is not None and int(stopped.get("tries") or 0) < 2 and not was_put_back(stopped)
    last = {"ok": not waiting, "partial": bool(waiting), "at": time.time(), "release": rel["commit"],
            "label": u.label(rel["commit"], rel), "said": summary, "by": by, "id": fingerprint,
            "stopped_at": {"master": stopped["master"], "purpose": stopped["purpose"],
                           "reason": stopped.get("reason") or ""} if stopped is not None else None,
            "through": doc.get("through"), "aside": [c["purpose"] for c in aside(doc)],
            # It is tried again within the hour, and then goes in without what does not fit: nothing to alarm anybody with yet.
            "noticed": once and u.mode() == "ride",
            "told": previous.get("id") == fingerprint and previous.get("told", False),
            "came_in": [{"purpose": r["purpose"], "status": r["status"]} for r in came_in],
            "waiting": [{"purpose": r["purpose"], "reason": r["reason"], "urgent": r["urgent"]} for r in waiting]}
    # An urgent change is tried again in half an hour, a few times; one that keeps failing waits a day
    # like the rest, so a walk (and a restart for each change it takes) does not come every half hour.
    urgent = any(r["urgent"] and int(r.get("tries") or 0) < URGENT_TRIES and not was_put_back(r) for r in waiting)
    after = PLAN_RETRY if stopped is not None and stopped.get("plan_wait") else 1800 if urgent or once else 86400
    u._change(busy=None, pending=None, continue_update=None, last=last, retry_at=time.time() + after,
              retry_release=rel if waiting else None)
