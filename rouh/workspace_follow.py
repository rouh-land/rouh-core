"""One workspace for Rouh and its runs in the containers, and its copy on GitHub.

On the server the workspace is the person's own repository on GitHub, and two checkouts follow
it: Rouh's live one, which `land.sh` moves onto every landing (`update-all.sh --workspace`), and
the one program's, which follows main every minute. In the containers every Rouh instance runs
(deploy/stack/compose.yml) there was no GitHub and no deploy: the core's workspace (/data/
workspace) and the runs' (in the worker) were two repositories that never met, and what a run
made never reached Rouh's page (CONTAINERS.md, `workspace.one`).

So in the stack the workspace's main is a bare repository in a volume the core and the worker
both mount (`ROUH_WORKSPACE_ORIGIN`, /workspace-origin/workspace.git). The core's start makes it
from the core's workspace on the first start (guard/bin/rouh-core-entrypoint), Rouh's saves land
there (`rouh/saving.py`, `ROUH_SAVE_WORKSPACE`), the runs land there (one/asuser.py), and this
keeps Rouh's live checkout on it, the way `update-all.sh --workspace` does on the server: after
Rouh's own pending saves have gone, a main that moved is checked out over it, and files nobody
has saved yet are left where they are.

And when the owner names a repository for it (`ROUH_WORKSPACE_REMOTE`, an https address with
`ROUH_WORKSPACE_REMOTE_TOKEN`, or any address git reaches), main is kept level with it: new work
here is pushed there, and new work there (the person's laptop, say) is taken when it is a
fast-forward. When the two have each moved, neither main is changed, and Rouh's is kept on a branch
of its own there (`APART_BRANCH`), so the copy off the machine goes on until somebody joins the two.

How that goes is a job of the morning check (`copy_health`, `rouh/job_watch.py`). From 9 to 24
December 2026 the key was gone after the machine was set up again, and it was said only as a line in
the log every half minute, 2,600 a day, that nobody read.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from urllib.parse import quote, urlsplit, urlunsplit

from . import gitutil
from .config import config

log = logging.getLogger("rouh.workspace_follow")

EVERY = float(os.environ.get("ROUH_WORKSPACE_FOLLOW_EVERY", "30"))
REMOTE = os.environ.get("ROUH_WORKSPACE_REMOTE", "").strip()
#: Or, for an ssh address, a key that may write to that one repository (a deploy key), kept in the
#: core's data volume. The Creator Rouh's (task 161): GitHub's API makes a deploy key, and nobody
#: has to make a token by hand.
KEY_FILE = os.environ.get("ROUH_WORKSPACE_REMOTE_KEY_FILE", "").strip()
#: Rouh's main in the owner's repository while the two mains are apart.
APART_BRANCH = "rouh-main"
#: A repository that cannot be reached for less than this is a blip, not a fault.
UNREACHED_SAID_AFTER = 600.0

_thread: threading.Thread | None = None
_wake = threading.Event()
#: What the last pass found, for the stack test and anyone who asks: {"at", "head", "remote"}, with
#: "why" and "since" while the owner's repository does not have Rouh's main.
state: dict = {}


def enabled() -> bool:
    return os.environ.get("ROUH_WORKSPACE_FOLLOW", "") == "1" and bool(config.assistant_repo)


def _git(*args: str, where: str | None = None, timeout: float = 120, feed: str | None = None):
    return gitutil.run(where or config.assistant_repo, *args, timeout=timeout, feed=feed)


def _remote_url() -> str:
    """The owner's repository, with the token in it for https; never logged. Read when it is
    asked, so one set in Settings, Keys is used from the next pass (`rouh/service_keys.py`)."""
    remote = os.environ.get("ROUH_WORKSPACE_REMOTE", "").strip()
    token = os.environ.get("ROUH_WORKSPACE_REMOTE_TOKEN", "").strip()
    if not remote:
        return ""
    if token and remote.startswith("https://"):
        parts = urlsplit(remote)
        return urlunsplit(parts._replace(netloc=f"x-access-token:{quote(token, safe='')}@{parts.hostname}"
                                         + (f":{parts.port}" if parts.port else "")))
    return remote


def _key_file() -> str:
    """The key for the owner's repository: the one the settings name, else the one in Rouh's data
    directory, which every copy of a Rouh carries (`rouh/bundle.py`) and a key anywhere else is not."""
    kept = os.path.join(config.data_dir, "workspace_key")
    return KEY_FILE if not os.path.exists(kept) else kept


def _ssh() -> tuple[str, ...]:
    """git's settings for the owner's repository over ssh with its own key, when one is set."""
    key = _key_file()
    if not key:
        return ()
    known = os.path.join(os.path.dirname(key), "known_hosts")
    return ("-c", f"core.sshCommand=ssh -i {key} -o IdentitiesOnly=yes -o BatchMode=yes "
                  f"-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile={known}")


def _git_why(got) -> str:
    """Why git could not, in one line and with no login in it."""
    lines = [ln.strip() for ln in (got.stderr or got.stdout or "").splitlines() if ln.strip()]
    best = next((ln for ln in lines if re.search(r"denied|fatal|error|rejected|timed out|refused", ln, re.I)),
                lines[-1] if lines else "git gave no reason")
    return re.sub(r"//[^/@\s]+@", "//", best)[:200]


def _not_level(remote: str, why: str) -> None:
    """Rouh's main is not in the owner's repository: kept with why and since when, and logged when it
    starts or its reason changes, never on every pass."""
    if (state.get("remote"), state.get("why")) != (remote, why):
        log.warning("the workspace's copy in the owner's repository: %s: %s", remote, why)
    since = state.get("since") if state.get("remote") != "apart" else 0
    state.update(remote=remote, why=why, since=since or time.time())


def _is_level(remote: str) -> None:
    if state.get("why"):
        log.info("the workspace's copy in the owner's repository is kept again")
    state.update(remote=remote, why="", since=0)


def copy_health(now: float | None = None) -> tuple[bool | None, str] | None:
    """Whether the owner's repository holds Rouh's main, for the morning check: (ok, in words), or None
    when there is no such repository. Not yet known, and a failure of a few minutes, are neither."""
    if not enabled() or not _remote_url():
        return None
    remote, why = state.get("remote"), state.get("why") or ""
    if not remote:
        return None, "not looked at yet since Rouh started"
    if not why:
        return True, "it holds the newest save"
    if remote == "apart":
        return None, why
    if (now or time.time()) - float(state.get("since") or 0) < UNREACHED_SAID_AFTER:
        return None, f"{why}, for a few minutes now"
    return False, why


def follow_once() -> str:
    """One pass: Rouh's saves first, then the owner's repository, then Rouh's live checkout.
    Returns what it did, in a few words."""
    from . import saving

    saving.poke()
    saving.wait(90)
    did = take_landings()
    url = _remote_url()
    origin = _git("remote", "get-url", "origin").stdout.strip()
    if url and origin:
        did.append(_level_with_remote(origin, url))
    head, said = move_live()
    did.append(said)
    state.update(at=time.time(), head=head)
    return "; ".join(d for d in did if d) or "level"


#: How long a change in the live checkout that main does not have holds the move onto main. Past
#: it, the save had its turn and did not take it (a merge that met in the same lines, said in the
#: log by `rouh/saving.py`), and the checkout moves as it always did.
HOLD_SECONDS = float(os.environ.get("ROUH_WORKSPACE_FOLLOW_HOLD", "300"))


def unsaved(want: str) -> list[str]:
    """The files of Rouh's live checkout that hold a change main at `want` does not have, made in
    the last `HOLD_SECONDS`: what moving the checkout onto `want` would throw away.

    The move is `git checkout --force`, which puts every tracked file back as main has it. Every
    save of Rouh's moves main, so the next pass moved the checkout onto the save, and a change
    made between the save and the move was gone: the owner's Done on a task's open item, written
    a moment after Rouh saved the notes (the stack test's gene.open-items, 1 December 2026). A
    file whose content is already main's is not held: saved, or changed the same way there."""
    changed = _git("diff", "--name-only", "--relative", "-z", "HEAD").stdout
    paths = [p for p in changed.split("\0") if p]
    if not paths:
        return []
    now = time.time()
    root = config.assistant_repo
    fresh = []
    for rel in paths:
        try:
            if now - os.stat(os.path.join(root, rel)).st_mtime <= HOLD_SECONDS:
                fresh.append(rel)
        except OSError:
            continue  # taken away here: nothing of it to lose
    if not fresh:
        return []
    mine = _git("hash-object", "--stdin-paths", feed="\n".join(fresh) + "\n").stdout.split()
    theirs = {}
    listed = _git("ls-tree", "-z", want, "--", *fresh).stdout
    for row in listed.split("\0"):
        info, _, rel = row.partition("\t")
        if rel and info:
            theirs[rel] = info.split()[-1]
    if len(mine) != len(fresh):
        return fresh
    return [rel for rel, blob in zip(fresh, mine) if theirs.get(rel) != blob]


def move_live() -> tuple[str, str]:
    """Rouh's live checkout moved onto the workspace's main. Returns (the commit it holds now, what
    it did in a few words, "" when it was already there); the commit is "" when main could not be
    read."""
    got = _git("fetch", "--quiet", "origin")
    if got.returncode:
        return "", "could not fetch the workspace's main: " + (got.stderr or got.stdout).strip()[:200]
    want = _git("rev-parse", "--verify", "-q", "origin/main").stdout.strip()
    head = _git("rev-parse", "--verify", "-q", "HEAD").stdout.strip()
    if not want or want == head:
        return want or head, ""
    held = unsaved(want)
    if held:
        # A change made in the live checkout since Rouh's last save: saved first, then moved.
        from . import saving

        saving.poke()
        saving.wait(60)
        if _git("fetch", "--quiet", "origin").returncode == 0:
            want = _git("rev-parse", "--verify", "-q", "origin/main").stdout.strip() or want
        if want == head:
            return head, ""
        held = unsaved(want)
        if held:
            more = f" (and {len(held) - 1} more)" if len(held) > 1 else ""
            return head, f"held where it is: {held[0]}{more} has a change not saved yet"
    moved = _git("checkout", "--quiet", "--force", "-B", "main", want)
    if moved.returncode:
        return head, "could not move onto main: " + (moved.stderr or moved.stdout).strip()[:200]
    _git("branch", "--quiet", "--set-upstream-to=origin/main", "main")
    _changed()
    _tell_moved(head, want)
    return want, f"moved onto main at {want[:7]}"


#: Who hears that the live checkout moved, with `moved(head, want)`'s answer: Rouh's open tabs
#: (`runtime.startup`), so a page of the workspace open on the canvas shows its new files without
#: being reloaded by hand. Called on this follower's own thread; a listener must not block.
MOVED: list = []

#: The most files one move names, and the most pages it works out a change in place for.
MOST_FILES = 2000
MOST_PATCHES = 12
#: A page larger than this is sent again rather than patched.
PATCH_BYTES = 1_500_000


def moved(head: str, want: str) -> dict:
    """What a move of the live checkout from `head` to `want` changed, for the pages open on it:
    {"head", "files", "patches"}. `files` are the paths that changed, relative to the workspace;
    `patches` gives, for each changed page that can take it, the change made on the page where it
    stands (`askai.patch_of`, the same an edit by Ask AI sends), with `from`, the version of the
    page it applies to, so a page that is not that version is sent again instead.

    Petar, 10 December 2026, watching a step's slides while a chat changed them: "the page should
    be refreshing automatically when you make changes ... it even updated without full refresh".
    """
    out: dict = {"head": want, "files": [], "patches": {}}
    if not head:
        return out
    listed = _git("diff", "--name-only", "-z", "--no-renames", head, want, "--").stdout
    files = [p for p in listed.split("\0") if p]
    out["files"] = files[:MOST_FILES]
    out["more"] = len(files) > MOST_FILES
    pages = [p for p in files if p.lower().endswith((".html", ".htm"))][:MOST_PATCHES]
    if not pages:
        return out
    from . import askai

    for rel in pages:
        try:
            before = _git("show", f"{head}:{rel}").stdout
            after = _git("show", f"{want}:{rel}").stdout
            if not before or not after or max(len(before), len(after)) > PATCH_BYTES:
                continue
            patch = askai.patch_of(before, after)
        except Exception:  # noqa: BLE001 - that page is sent again instead
            log.warning("a changed page's patch could not be worked out: %s", rel, exc_info=True)
            continue
        if patch:
            patch["from"] = askai.page_version(before)
            out["patches"][rel] = patch
    return out


def _tell_moved(head: str, want: str) -> None:
    if not MOVED:
        return
    try:
        said = moved(head, want)
    except Exception:  # noqa: BLE001 - the move itself stands
        log.warning("what the move changed could not be read", exc_info=True)
        said = {"head": want, "files": [], "patches": {}, "unknown": True}
    for hear in list(MOVED):
        try:
            hear(said)
        except Exception:  # noqa: BLE001 - one listener failing never stops the follower
            log.warning("a listener of the workspace's moves failed", exc_info=True)


def _made_live(land: dict, target: str = "main") -> dict:
    """land.sh's answer for a run's workspace landing, told what became of the live checkout.

    The core lands a run's work with `--no-deploy`, because land.sh's own move of the live
    workspace is `update-all.sh` on the server, which the containers do not have; this file moves
    it. land.sh then says "moving the live workspace was turned off for this landing ... left where
    it is", and that sentence went back to the run as the truth, although the next lines here moved
    the checkout seconds later (28 November 2026, job b3a76711: the run and its record said the
    live workspace was not moved, and it was). So the checkout is moved here, before the answer is
    written, and the answer says where it is."""
    if not isinstance(land, dict) or not land.get("landed") or land.get("deployed"):
        return land
    sha = str(land.get("sha") or "")
    if (target or "main") != "main":
        return land
    said = str(land.get("reason") or "")
    old = str(land.get("deploy_reason") or "")
    what = said
    for tail in (f", and it is NOT live: {old}", f", and {old}"):
        if old and said.endswith(tail):
            what = said[: -len(tail)]
            break
    what = what or f"landed {sha[:7]} on main"
    head, did = move_live()
    short = sha[:7] or head[:7]
    if sha and head and (head == sha or gitutil.run(config.assistant_repo, "merge-base", "--is-ancestor",
                                                   sha, head, timeout=60).returncode == 0):
        why = (f"the live workspace holds {short}" + (f" (at {head[:7]}, which includes it)" if head != sha else "")
               + " and nothing was restarted, because nothing runs what is in it")
        return dict(land, deployed=True, deploy="content", deploy_reason=why, reason=f"{what}, and {why}")
    why = f"the live workspace could not be moved onto {short}: {did or 'it is still on ' + head[:7]}"
    return dict(land, deployed=False, deploy="not-live", deploy_reason=why, reason=f"{what}, and it is NOT live: {why}")


def _level_with_remote(origin: str, url: str) -> str:
    """The bare main and the owner's repository's main, made the same where one is ahead."""
    def bare(*args, timeout=120):
        try:
            return gitutil.run(origin, *_ssh(), *args, timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(args, 124, "", f"fatal: no answer in {timeout:.0f} seconds")

    key = _key_file()
    if key and not url.startswith("https://") and not os.path.exists(key):
        _not_level("could not be reached", f"its key is not on this machine ({key})")
        return ""
    got = bare("fetch", "--quiet", url, "+refs/heads/main:refs/remotes/github/main", timeout=180)
    if got.returncode:
        theirs = ""
        if "couldn't find remote ref" not in (got.stderr or "") and "not found" not in (got.stderr or "").lower():
            _not_level("could not be reached", f"it could not be reached: {_git_why(got)}")
            return ""
    else:
        theirs = bare("rev-parse", "-q", "--verify", "refs/remotes/github/main").stdout.strip()
    ours = bare("rev-parse", "-q", "--verify", "refs/heads/main").stdout.strip()
    if not ours or theirs == ours:
        _is_level("level")
        return ""
    if theirs and bare("merge-base", "--is-ancestor", ours, theirs).returncode == 0:
        bare("update-ref", "refs/heads/main", theirs, ours)
        _is_level("taken")
        return f"took the owner's repository's main at {theirs[:7]}"
    if not theirs or bare("merge-base", "--is-ancestor", theirs, ours).returncode == 0:
        pushed = bare("push", "--quiet", url, "refs/heads/main:refs/heads/main", timeout=180)
        if pushed.returncode == 0:
            _is_level("pushed")
            return f"saved main at {ours[:7]} to the owner's repository"
        _not_level("push refused", f"it refused main: {_git_why(pushed)}")
        return ""
    if state.get("remote") == "apart" and state.get("copied") == ours:
        return ""
    pushed = bare("push", "--quiet", url, f"refs/heads/main:refs/heads/{APART_BRANCH}", timeout=600)
    if pushed.returncode:
        _not_level("push refused", f"the two mains have each moved, and it refused {APART_BRANCH}: {_git_why(pushed)}")
        return ""
    state["copied"] = ours
    _not_level("apart", f"the two mains have each moved, so neither is changed; every save is kept there on the "
                        f"branch {APART_BRANCH}")
    return f"saved main at {ours[:7]} to the owner's repository, on {APART_BRANCH}"


def _changed() -> None:
    """Rouh's own idea of the tree brought up to the files that just arrived: the next save
    reads the rows from the disk first (`saving`, `owning.sync`), and the task list and every
    other listener is told the tree changed."""
    from . import objecttree, saving

    saving.poke()
    for hook in list(objecttree.WRITTEN):
        if getattr(hook, "__name__", "") == "poke":
            continue
        try:
            hook()
        except Exception:  # noqa: BLE001 - following main never stops for what comes after it
            log.warning("a listener of the tree failed after main moved", exc_info=True)


LANDINGS = os.environ.get("ROUH_LANDINGS_DIR", "").strip()


def take_landings() -> list[str]:
    """Every run's work the worker handed over (bin/rouh-land), landed onto main with land.sh in
    a checkout of the core's own, and the answer written beside it. Returns what each said."""
    import glob
    import json
    import shutil
    import tempfile

    if not LANDINGS or not os.path.isdir(LANDINGS):
        return []
    origin = _git("remote", "get-url", "origin").stdout.strip()
    said = []
    for bundle in sorted(glob.glob(os.path.join(LANDINGS, "*.bundle"))):
        name = bundle[: -len(".bundle")]
        result = name + ".result.json"
        if os.path.exists(result) and not _cut_off(result):
            continue
        try:
            with open(name + ".json", encoding="utf-8") as fh:
                about = json.load(fh)
        except (OSError, ValueError):
            about = {}
        _write(result, {"state": "landing", "start": _START})
        work = tempfile.mkdtemp(prefix="landing-", dir=config.data_dir)
        try:
            got = gitutil.run(work, "clone", "-q", origin, ".", timeout=600)
            if got.returncode == 0:
                got = gitutil.run(work, "fetch", "-q", bundle, "+HEAD:refs/heads/landing", timeout=300)
            if got.returncode == 0:
                got = gitutil.run(work, "checkout", "-q", "landing", timeout=120)
            if got.returncode:
                _write(result, {"state": "done", "error": "the run's work could not be read: "
                                + (got.stderr or got.stdout).strip()[:300]})
                continue
            argv = ["bash", os.path.join(config.app_dir or "/code", "land.sh"), "--path", work,
                    "--target", str(about.get("target") or "main"), "--quiet", "--no-deploy"]
            for flag, key in (("--run", "run"), ("--title", "title"), ("--from", "from")):
                if about.get(key):
                    argv += [flag, str(about[key])]
            if about.get("merge"):
                argv.append("--merge")
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=1800,
                                  env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
            lines = [line for line in proc.stdout.splitlines() if line.strip()]
            try:
                land = json.loads(lines[-1]) if lines else {}
            except ValueError:
                land = {}
            if not isinstance(land, dict) or "state" not in land:
                _write(result, {"state": "done", "error": "land.sh said nothing readable: "
                                + (proc.stderr or proc.stdout).strip()[-300:]})
            else:
                land = _made_live(land, str(about.get("target") or "main"))
                _write(result, {"state": "done", "land": land})
                said.append(f"{os.path.basename(name)}: {land.get('state')}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return said


#: This start of Rouh. A landing it began and never finished is its own; one another start began and
#: left at "landing" was cut off by a restart (19 November 2026: a landing handed over as Rouh started
#: again on new code sat at "landing" for an hour, and its run waited the whole of it), and is taken again.
_START = f"{os.getpid()}-{time.time():.0f}"


def _cut_off(result: str) -> bool:
    import json

    try:
        with open(result, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(got, dict) and got.get("state") == "landing" and got.get("start") != _START


def _write(path: str, data: dict) -> None:
    import json

    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def poke() -> None:
    _wake.set()


def _loop() -> None:
    time.sleep(10)
    while True:
        try:
            said = follow_once()
            if said != "level":
                log.info("the workspace: %s", said)
        except Exception:  # noqa: BLE001 - one pass failing is said and the next one runs
            log.warning("following the workspace's main failed", exc_info=True)
        _wake.wait(EVERY)
        _wake.clear()


def start() -> bool:
    global _thread
    if _thread is not None or not enabled():
        return _thread is not None
    _thread = threading.Thread(target=_loop, name="workspace-follow", daemon=True)
    _thread.start()
    log.info("Rouh's workspace follows its main%s", " and the owner's repository" if REMOTE else "")
    return True
