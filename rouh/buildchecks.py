"""The checks a change of Rouh's code passes before it goes live: one list, run by every route.

Petar, 28 November 2026: "everything needs to be streamlined through one build process, yes?" Until
then the checks were written in `land.sh` (ten guard functions in bash) and only there. A run in the
containers lands through `bin/rouh-land`, which ran land.sh with every guard turned off when it had
to fit the work, ran none of them when it did not, and only its own copy of the design check; a
bundle handed with `guard/bin/rouh-propose` reached the protected core with no check at all; and the
protected core's own check of Rouh (`rouh/selfcheck/own.py`) ran two of the ten. The Apps screens
(e00939c5, 8c545287) went live that way.

So the checks are written here, once, and every route only calls this:

- **land.sh** (a checkout on a server) runs every check before it pushes (`build_checks`).
- **bin/rouh-land** (a run in the containers' worker) runs every check before it hands the change
  over, fitted or not, and sends the design record with it.
- **rouh/codechanges.py** (the core, every proposal whoever handed it) runs the `diff` checks with
  the code that runs, before it asks the protected core: they read only git, so nothing of the
  proposed change is executed in the core. `rouh/code_evolution.py` does the same for a master
  change it adapts.
- **rouh/selfcheck/own.py** (inside the protected core's sandbox, on a copy of the proposed commit)
  runs every `code` check with `--all`: they execute the change's own code, which the sandbox is for.

Two kinds of check:

- `diff` checks read git only (what changed between two commits, and their files): a box's secret
  committed, one number for one task, every file owned by a gene, the design record. They run the
  modules of the `--home` folder (the code that runs, or a copy of the change on a worker).
- `code` checks run the change's own code, in a copy of it (`git archive` of `--after`, or the
  folder given with `--tree`): the page's types, the mail replay, the LLM service, the old server's
  layout, the gene contract, the use signals.

Each check runs only when the change touches its paths, as each guard did, unless `--all`.

    python -m rouh.buildchecks run --repo R --before B --after A [--record F | --record-json J]
                                   [--kinds diff,code] [--all] [--tree DIR] [--home DIR]
    python -m rouh.buildchecks list

It prints one line per check on stderr and a last line on stdout, `BUILDCHECKS {...}`: `ok`, the
checks that ran and passed, and on a failure `failed` with its `key`, the `flag` land.sh answers with
(`types=false`, `duplicate=true` ...) and `why`, the sentence that is said. It answers at the first
failure, as land.sh did; with `--tree` the checks run side by side. Standard library only, so it runs from a bare copy.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

HOME = Path(__file__).resolve().parents[1]

#: The page's own script and what it is typed against (land.sh's TYPED_PATHS).
TYPED_PATHS = ("rouh/static/app.js", "rouh/static/app", "rouh/static/vad.d.ts", "tsconfig.json", "tools/typecheck")
#: How Rouh handles trusted contacts' mail and messages (MAIL.md, D9; land.sh's MAIL_PATHS).
MAIL_PATHS = ("rouh/mail_cases.py", "rouh/mail_ledger.py", "rouh/mail_outbox.py", "rouh/mail_replay.py",
              "rouh/case_desk_*.py",  # the parts of mail_cases.py
              "rouh/mail_alerts_*.py",  # the parts of mail_alerts.py
              "rouh/mail_turn.py", "rouh/mail_alerts.py", "rouh/grants.py", "rouh/trusted.py", "rouh/reminders.py",
              "rouh/telegram_guests.py", "rouh/telegram_chat.py", "rouh/case_dry_run.py", "rouh/case_fixes.py",
              "rouh/case_trace.py", "rouh/case_trace_*.py", "rouh/decision_sources.py", "rouh/sources",
              "rouh/testing/mail_replay.json",
              "rouh/management/commands/case_follow_up.py", "rouh/clockwork_grants.py", "rouh/timekeeper.py",
              "rouh/case_actions.py", "rouh/capabilities.py", "rouh/capabilities.lock.json",
              "rouh/capability_grants.py", "rouh/genes/manifests")
#: The gene registry and the page that draws its navigation (land.sh's GENE_PATHS).
GENE_PATHS = ("rouh/genes", "rouh/templates/rouh/index.html", "rouh/templates/rouh/_nav_row.html",
              "rouh/static/app", "rouh/static/app.js")
PYTHON = ("rouh/*.py", "rouh/**/*.py")
#: Rouh's code without the page: what a Python check needs of the change.
NO_PAGE = ("rouh", ":!rouh/static", ":!rouh/templates")


class Failed(Exception):
    """A check that did not pass: the sentence said, and the flag land.sh answers with."""

    def __init__(self, why: str, flag: str = "") -> None:
        super().__init__(why)
        self.why = why
        self.flag = flag


@dataclass
class Ctx:
    repo: str = ""
    before: str = ""
    after: str = ""
    record: str = ""
    record_json: str = ""
    every: bool = False
    tree: str = ""
    home: Path = HOME
    #: Whether a failure a machine can mend is mended here and checked again (`--repair`): only
    #: where the change's checkout is on disk at `after` and a test world can be stood up, which is
    #: land.sh and bin/rouh-land, never the core.
    repair: bool = False
    py: str = sys.executable or "python3"
    said: list[str] = field(default_factory=list)
    _tmp: list[str] = field(default_factory=list)

    def say(self, text: str) -> None:
        self.said.append(text)
        print(f"buildchecks: {text}", file=sys.stderr, flush=True)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-c", "safe.directory=*", "-C", self.repo, *args],
                              capture_output=True, text=True)

    def has(self, path: str) -> bool:
        """Whether the change holds this file (the commit `after`, or the tree)."""
        if self.tree:
            return (Path(self.tree) / path).exists()
        return self.git("cat-file", "-e", f"{self.after}:{path}").returncode == 0

    def changed(self, *paths: str) -> list[str]:
        """The files of `paths` this change touches; everything under `--all`."""
        if self.every:
            return [paths[0] if paths else "(every file)"]
        got = self.git("diff", "--name-only", self.before, self.after, "--", *paths)
        return [p for p in got.stdout.split("\n") if p.strip()]

    def copy(self, *specs: str) -> Path:
        """A folder holding the change's files under `specs`: the tree itself, or an archive of it."""
        if self.tree:
            return Path(self.tree)
        out = Path(tempfile.mkdtemp(prefix="buildchecks-"))
        self._tmp.append(str(out))
        arch = subprocess.run(["git", "-c", "safe.directory=*", "-C", self.repo, "archive", self.after, "--", *specs],
                              capture_output=True)
        subprocess.run(["tar", "-x", "-C", str(out)], input=arch.stdout, capture_output=True)
        return out

    def module(self, where: Path, *args: str, env: dict | None = None) -> tuple[int, str]:
        got = subprocess.run([self.py, *args], cwd=str(where), capture_output=True, text=True,
                             env={**os.environ, **(env or {})})
        return got.returncode, (got.stdout + got.stderr)

    def clean(self) -> None:
        for d in self._tmp:
            shutil.rmtree(d, ignore_errors=True)


def _last(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines[-1].strip() if lines else ""


def _first_fail(text: str) -> str:
    return next((ln for ln in text.splitlines() if ln.startswith("FAIL")), _last(text))


# --- the checks, in the order land.sh asked them ---------------------------------------------


def secrets(c: Ctx) -> str:
    """A box handed to a job is never committed, in any commit about to be pushed."""
    if c.tree:
        found = sorted(str(p.relative_to(c.tree)) for p in Path(c.tree).rglob(".secrets"))[:3]
    else:
        names = c.git("log", "--format=", "--name-only", f"{c.before}..{c.after}").stdout.split("\n")
        found = sorted({n for n in names if re.search(r"(^|/)\.secrets(/|$)", n)})[:3]
    if found:
        raise Failed("Nothing was pushed: a commit about to be pushed holds a box handed to a job "
                     f"({','.join(found)}). A box's file in .secrets is never committed; take it out of the "
                     "branch's history and land again.", "secrets=true")
    return ""


def numbers(c: Ctx) -> str:
    """One number, one task (`rouh/numbering.py`): no task number or object id on a second folder."""
    if c.tree or not (c.home / "rouh" / "numbering.py").is_file():
        return "not a history to number"
    rc, said = c.module(c.home, "-m", "rouh.numbering", "check", "--repo", c.repo, "--before", c.before,
                        "--after", c.after)
    if rc:
        raise Failed(_last(said) or "one number, one task: this landing would give a number to two folders",
                     "duplicate=true")
    return ""


def urgent(c: Ctx) -> str:
    """Only a repair asks to go out ahead of everything else (`rouh/urgent_release.py`)."""
    if c.tree or not (c.home / "rouh" / "urgent_release.py").is_file():
        return "not a history to read"
    rc, said = c.module(c.home, "-m", "rouh.urgent_release", "check", "--repo", c.repo, "--before", c.before, "--after", c.after)
    if rc:
        raise Failed(_last(said) or "a commit asks for an urgent release, and it could not be checked", "urgent=false")
    return ""


def types(c: Ctx) -> str:
    """The page's types: `tsc --noEmit` over the page (tools/typecheck/check.sh)."""
    if not c.has("tools/typecheck/check.sh"):
        return "no type checker in this code"
    changed = c.changed(*TYPED_PATHS)
    if not changed:
        return "the page's script is not changed"
    c.say(f"checking the page's types, since this changes {changed[0]}")
    copy = c.copy(*TYPED_PATHS)
    # The checker is the home's when it has one (the code that runs, in the core), so a proposed
    # change's own script is never what runs there; else the change's (a worker's copy of it).
    script = c.home / "tools/typecheck/check.sh"
    if not script.is_file() or c.tree:
        script = copy / "tools/typecheck/check.sh"
    # In the protected core's sandbox there is no network, and npm's own retries waited 70 seconds for one
    # that never comes: most of the time of every change's check (26 December 2026). It asks once there.
    env = {**os.environ, "npm_config_fetch_retries": "0"} if c.tree else None
    got = subprocess.run(["bash", str(script), str(copy)], capture_output=True, text=True, timeout=600, env=env)
    said = (got.stdout + got.stderr).replace(str(copy) + "/", "")
    if got.returncode == 0:
        return "the page's types check"
    if "error TS" not in said:
        why = ("npm is not installed here" if "npm is not installed" in said
               else "TypeScript could not be installed or run here: " + _last(said)[:160])
        if c.tree:
            # Inside the protected core's sandbox (no npm, no network): said plainly, never taken for a
            # pass. The same check ran in the worker (bin/rouh-land) and in the core
            # (rouh/codechanges.py) before the change reached the sandbox.
            return f"the page's types are not checked in this sandbox ({why}); bin/rouh-land and the core check them"
        raise Failed(f"Nothing was pushed: the page's types could not be checked: {why}", "types=false")
    errors = said.count("error TS")
    first = next((ln for ln in said.splitlines() if ln.strip()), "")
    raise Failed(f"Nothing was pushed: the page's type check (tools/typecheck/check.sh) did not pass, "
                 f"{errors} error{'s' if errors != 1 else ''}. The first: {first}", "types=false")


def _python(c: Ctx, *, need: str, paths: tuple, specs: tuple, module: str, doing: str, ok: str, bad: str,
            flag: str, first_line=_first_fail) -> str:
    if not c.has(need):
        return f"no {need} in this code"
    changed = c.changed(*paths)
    if not changed:
        return "nothing it checks is changed"
    if doing:
        c.say(f"{doing}, since this changes {changed[0]}")
    copy = c.copy(*specs)
    rc, said = c.module(copy, "-m", module)
    last = _last(said)
    if rc == 0:
        return f"{ok}: {last}"
    raise Failed(bad.format(last=last.rstrip("."), first=first_line(said)), flag)


def mail(c: Ctx) -> str:
    """The mail replay (`python -m rouh.mail_replay`): every kept case comes out as it must."""
    return _python(c, need="rouh/mail_replay.py", paths=MAIL_PATHS, specs=NO_PAGE, module="rouh.mail_replay",
                   doing="replaying the mail cases", ok="the mail replay",
                   bad="Nothing was pushed: the mail replay (python -m rouh.mail_replay) did not pass: {last}. "
                       "The first: {first}", flag="mail=false")


def llm(c: Ctx) -> str:
    """Every call to a model goes through the LLM service (`python -m rouh.llmguard`)."""
    return _python(c, need="rouh/llmguard.py", paths=PYTHON, specs=NO_PAGE, module="rouh.llmguard",
                   doing="checking every model call goes through the LLM service", ok="the LLM service",
                   bad="Nothing was pushed: a model is asked or named past the LLM service (python -m rouh.llmguard): "
                       "{last}. The first: {first}", flag="llm=false")


def host(c: Ctx) -> str:
    """No code tied to the old server's layout without saying why (`python -m rouh.hostguard`)."""
    return _python(c, need="rouh/hostguard.py", paths=("rouh", "one", "bin"),
                   specs=("rouh", "one", "bin", ":!rouh/static"), module="rouh.hostguard", doing="",
                   ok="the old server's layout",
                   bad="Nothing was pushed: code names the old server's layout without saying why "
                       "(python -m rouh.hostguard): {first}", flag="hosts=false")


def genes(c: Ctx) -> str:
    """The gene contract (`python -m rouh.genes`): the navigation is drawn from the manifests only."""
    return _python(c, need="rouh/genes/__main__.py", paths=GENE_PATHS,
                   specs=("rouh/__init__.py", "rouh/genes", "rouh/capabilities.py", "rouh/capabilities.lock.json",
                          "rouh/handholding.py", "rouh/handholding.json",
                          "rouh/templates/rouh", "rouh/static"),
                   module="rouh.genes", doing="checking the gene contract", ok="the gene contract",
                   bad="Nothing was pushed: the gene contract (python -m rouh.genes) does not hold: {last}. "
                       "The first: {first}", flag="genes=false")


def owners(c: Ctx) -> str:
    """Every file belongs to a gene (`rouh/genes/owners.py`, the map at the change's own commit)."""
    if c.tree:
        if not (Path(c.tree) / "rouh/genes/owners.py").is_file():
            return "no gene map in this code"
        rc, said = c.module(Path(c.tree), "-m", "rouh.genes.owners", "check")
    else:
        if not c.has("rouh/genes/owners.py") or not (c.home / "rouh/genes/owners.py").is_file():
            return "no gene map in this code"
        rc, said = c.module(c.home, "-m", "rouh.genes.owners", "changed", "--repo", c.repo, "--before", c.before,
                            "--after", c.after)
    first = next((ln for ln in said.splitlines() if ln.strip()), "")
    if rc == 0:
        return first
    raise Failed("Nothing was pushed: " + (first or "the gene ownership map could not be read"), "owners=false")


def read_bounds(c: Ctx) -> str:
    """No reading the change adds loads a whole collection (`python -m rouh.read_bounds`): the owner's word of
    20 December 2026, "you can't pull 11000 objects at once and all their related data. this should be a rule of
    hte SDLC". A diff check: only the lines a change adds are held to it."""
    if c.tree:
        return "not a history to compare"
    if not c.has("rouh/read_bounds.py") or not (c.home / "rouh/read_bounds.py").is_file():
        return "no read bounds check in this code"
    if not c.changed(*PYTHON):
        return "nothing it checks is changed"
    rc, said = c.module(c.home, "-m", "rouh.read_bounds", "changed", "--repo", c.repo, "--before", c.before,
                        "--after", c.after)
    if rc == 0:
        return "every reading bounded"
    raise Failed("Nothing was pushed: a reading loads a whole collection (python -m rouh.read_bounds): "
                 f"{_last(said).rstrip('.')}. The first: {_first_fail(said)}", "bounds=false")


def hover(c: Ctx) -> str:
    """Nothing the change adds opens an explanation because a mouse rests on something (`python -m
    rouh.hover_guard`): the owner, 26 December 2026, "it is hard NOT positioning your mouse somewhere where
    things won't popup". A diff check: only the lines a change adds are held to it."""
    if c.tree:
        return "not a history to compare"
    if not c.has("rouh/hover_guard.py") or not (c.home / "rouh/hover_guard.py").is_file():
        return "no hover check in this code"
    if not c.changed("rouh/static", "rouh/templates", "one/static"):
        return "nothing it checks is changed"
    rc, said = c.module(c.home, "-m", "rouh.hover_guard", "changed", "--repo", c.repo, "--before", c.before,
                        "--after", c.after)
    if rc == 0:
        return "nothing opens on a hover"
    raise Failed("Nothing was pushed: an explanation would open on a hover (python -m rouh.hover_guard): "
                 f"{_last(said).rstrip('.')}. The first: {_first_fail(said)}", "hover=false")


def chat_head(c: Ctx) -> str:
    """A chat's title header is a solid bar where the bars at the sides show and floating pills where they do not
    (`python -m rouh.chat_head_guard`): the owner, 30 December 2026. The page is read before and after the change,
    and what the change breaks is refused."""
    if c.tree:
        return "not a history to compare"
    if not c.has("rouh/chat_head_guard.py") or not (c.home / "rouh/chat_head_guard.py").is_file():
        return "no title header check in this code"
    if not c.changed("rouh/static"):
        return "nothing it checks is changed"
    rc, said = c.module(c.home, "-m", "rouh.chat_head_guard", "changed", "--repo", c.repo, "--before", c.before,
                        "--after", c.after)
    if rc == 0:
        return "the chat's title header has its three layouts"
    raise Failed("Nothing was pushed: the chat's title header would lose one of its three layouts (python -m "
                 f"rouh.chat_head_guard): {_last(said).rstrip('.')}. The first: {_first_fail(said)}", "head=false")


def design(c: Ctx) -> str:
    """The design standard (`rouh/design_standard.py`): a change to the screen lands with a design
    record that passes, or a commit line that says it shows nothing new."""
    if os.environ.get("ROUH_DESIGN_GUARD", "1") != "1":
        return "turned off here (ROUH_DESIGN_GUARD=0)"
    if c.tree:
        return "needs the change's history, so it is checked where the history is"
    if not (c.home / "rouh/design_standard.py").is_file():
        return "no design standard in this code"
    record = c.record
    if c.record_json:
        fd, record = tempfile.mkstemp(prefix="design-record-", suffix=".json")
        os.write(fd, c.record_json.encode())
        os.close(fd)
        c._tmp.append(record)
    args = ["-m", "rouh.design_standard", "check", "--repo", c.repo, "--before", c.before, "--after", c.after]
    rc, said = c.module(c.home, *args, "--record", record or os.devnull)
    if rc == 0:
        return _last(said)
    mended = ""
    # One budget for every try, inside the landing's own time limit (one/documents.py gives it 1900 s).
    deadline = time.monotonic() + REPAIR_WAIT
    for attempt in range(1, REPAIR_TRIES + 1):
        # Only the one mechanical fault (design_standard.STALE_ONLY): screen files changed after the
        # screen check, by a late edit or by main's own change brought in by the replay. The screens
        # are checked again, on exactly the code that lands, and the check is asked again; a fault
        # that check finds, and every other way a record fails, still blocks (Petar, 6 December 2026:
        # a fixable gate failure must never strand finished work; the gate itself is not weakened).
        if rc != STALE_ONLY or not c.repair or c.record_json:
            break
        ok, how = refresh_screens(c, attempt, deadline - time.monotonic())
        mended = how
        if not ok:
            raise Failed("Nothing was pushed: " + _last(said) + f" The landing checked the screens again itself "
                         f"and could not finish: {how.rstrip('.')}. {REPAIRABLE}", "design=false")
        rc, said = c.module(c.home, *args, "--record", record or os.devnull)
        if rc == 0:
            return f"{_last(said)} (the screens were checked again by the landing itself: {how})"
    raise Failed("Nothing was pushed: " + _last(said) + (f" (the landing checked the screens again itself: {mended})"
                                                         if mended else ""), "design=false")


#: How many times a stale screen record is mended and checked again before the landing gives up.
REPAIR_TRIES = 2
#: The exit of `design_standard check` when only screen files changed after the screen check.
STALE_ONLY = 3
#: Said, word for word, on a refusal a machine can mend and could not this time (a test world that
#: would not start): the one program reads it as technical and lands the work again by itself on a
#: back-off (one/runs.py, ``technical``), so it never becomes the person's question.
REPAIRABLE = "A machine can mend this: the work is landed again by itself."
#: The longest the screens are given to be checked again, test world and all.
REPAIR_WAIT = float(os.environ.get("ROUH_DESIGN_REPAIR_WAIT", "900"))


def refresh_screens(c: Ctx, attempt: int, budget: float = REPAIR_WAIT) -> tuple[bool, str]:
    """`tools/design/record.py refresh` in the change's own checkout: a test world stood up, the
    record's screens checked again on the code at `after`, the world taken down. (ok, what it said)."""
    if budget < 60:
        return False, "there was no time left to check the screens again"
    repo = Path(c.repo)
    head = c.git("rev-parse", "HEAD").stdout.strip()
    if head != c.after:
        return False, f"the checkout is at {head[:12] or 'nothing'}, not at the change {c.after[:12]}"
    tool = repo / "tools" / "design" / "record.py"
    if not tool.is_file():
        return False, "the change has no tools/design/record.py"
    c.say(f"the screen files changed after the screen check; checking the screens again on {c.after[:12]} "
          f"(try {attempt} of {REPAIR_TRIES})")
    proc = subprocess.Popen([c.py, str(tool), "refresh", "--since", c.before, "--wait", str(int(budget * 0.6))],
                            cwd=str(repo), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            stdin=subprocess.DEVNULL)
    try:
        stdout, stderr = proc.communicate(timeout=budget)
    except subprocess.TimeoutExpired:
        # Asked to stop first, so it takes its test world down with it (record.py, cmd_refresh).
        proc.terminate()
        try:
            proc.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
        return False, f"the screens were not checked again within {int(budget)} s"
    got = subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)
    out = (got.stdout + got.stderr).strip()
    for line in out.splitlines()[-12:]:
        c.say(line.strip()[:300])
    if got.returncode == 0:
        return True, _last(got.stdout) or "checked again"
    if got.returncode == 1:
        # The screens were checked and found a fault: a genuine design failure, the run's to fix.
        return True, _first_fail(out)
    return False, _last(out)[:300] or f"record.py refresh ended {got.returncode}"


#: The page's scripts and the list of what they may read behind the screen (`rouh/background_guard.py`).
BACKGROUND_PATHS = ("rouh/static", "rouh/templates", "rouh/sidebar_counts.py", "rouh/background_guard.py")


def background(c: Ctx) -> str:
    """No screen reads a page's whole list behind the person (`python -m rouh.background_guard`)."""
    return _python(c, need="rouh/background_guard.py", paths=BACKGROUND_PATHS,
                   specs=("rouh/__init__.py", "rouh/background_guard.py", "rouh/sidebar_counts.py",
                          "rouh/static", "rouh/templates"),
                   module="rouh.background_guard", doing="checking what the page reads behind the screen",
                   ok="the background readings",
                   bad="Nothing was pushed: the page reads a whole list behind the screen "
                       "(python -m rouh.background_guard): {last}. The first: {first}", flag="background=false")


def active_rows(c: Ctx) -> str:
    """A chat's jobs stand under it in Active, seen or not (`python -m rouh.active_runs`): the owner, 30 December
    2026, "Why did this sub-item layout disappeared?"."""
    return _python(c, need="rouh/active_runs.py",
                   paths=("rouh/active_runs.py", "rouh/activelist.py", "rouh/static/app/controlslots.js"),
                   specs=("rouh/__init__.py", "rouh/active_runs.py", "rouh/static/app/controlslots.js"),
                   module="rouh.active_runs", doing="checking how a chat's jobs stand in Active",
                   ok="a chat's jobs in Active",
                   bad="Nothing was pushed: a chat's jobs would no longer stand under it in Active "
                       "(python -m rouh.active_runs): {last}. The first: {first}", flag="active=false")


def own_links(c: Ctx) -> str:
    """A link into Rouh carries its task's number and icon (`python -m rouh.link_guard`): the owner, 30 December
    2026, "again, internal links are missing their tasks, their numbers, their icons". One that leaves Rouh
    carries the mark that says it opens in the browser."""
    return _python(c, need="rouh/link_guard.py", paths=("rouh/link_guard.py", "rouh/static"),
                   specs=("rouh/__init__.py", "rouh/link_guard.py", "rouh/static"),
                   module="rouh.link_guard", doing="checking that links into Rouh carry their task",
                   ok="links into Rouh",
                   bad="Nothing was pushed: a link would lose its task's number and icon, or the mark that it opens in the browser "
                       "(python -m rouh.link_guard): {last}. The first: {first}", flag="links=false")


def signals(c: Ctx) -> str:
    """How a gene says it was used (`python -m rouh.genes.signals`)."""
    return _python(c, need="rouh/genes/signals.py", paths=PYTHON + ("rouh/genes",), specs=NO_PAGE,
                   module="rouh.genes.signals", doing="checking how each gene says it was used",
                   ok="the use signals",
                   bad="Nothing was pushed: a gene does not say how it was used (python -m rouh.genes.signals): "
                       "{last}. The first: {first}", flag="signals=false")


#: What the hold-for-help coverage reads: the registry, the main page and the navigation's genes.
HELP_PATHS = ("rouh/hold_help.json", "rouh/hold_help.py", "rouh/handholding.json", "rouh/templates/rouh/index.html",
              "rouh/genes/manifests")


def help_entries(c: Ctx) -> str:
    """Every control of the main page and every navigation row has a hold-for-help entry (`python -m
    rouh.hold_help`, the owner's word of 15 December 2026: "a test that fails when an interactive element
    ships without a registry entry"), and every entry links to a place in the Guide that exists (16 December)."""
    return _python(c, need="rouh/hold_help.py", paths=HELP_PATHS,
                   specs=("rouh/__init__.py", "rouh/hold_help.py", "rouh/hold_help.json", "rouh/handholding.py",
                          "rouh/handholding.json",
                          "rouh/templates/rouh/index.html", "rouh/genes/manifests"),
                   module="rouh.hold_help", doing="checking every control has a hold-for-help entry",
                   ok="hold for help",
                   bad="Nothing was pushed: a control ships without a hold-for-help entry (python -m rouh.hold_help): "
                       "{last}. The first: {first}. Add its entry, and its Guide links, to rouh/hold_help.json.", flag="help=false")


#: What the Ideas page's own check reads: its words, the fingerprints of other assistants' lines, and the check.
IDEAS_PATHS = ("rouh/ideas.json", "rouh/ideas_lookalike.json", "rouh/ideas.py")


def ideas_words(c: Ctx) -> str:
    """The Ideas page's words are whole and our own (`python -m rouh.ideas`): the owner, 19 December 2026,
    "I wouldn't want to be called on for copy-pasting the text itself"."""
    return _python(c, need="rouh/ideas.py", paths=IDEAS_PATHS, specs=NO_PAGE, module="rouh.ideas",
                   doing="checking the Ideas page's words are our own", ok="the ideas",
                   bad="Nothing was pushed: rouh/ideas.json did not pass its check (python -m rouh.ideas): "
                       "{last}. The first: {first}", flag="ideas=false",
                   first_line=lambda said: next((ln for ln in said.splitlines() if ln.strip()), ""))


@dataclass(frozen=True)
class Check:
    key: str
    kind: str          # "diff": reads git only; "code": runs the change's own code
    name: str
    run: Callable[[Ctx], str]


#: Every check a change passes, in order. One list: land.sh, bin/rouh-land, rouh/codechanges.py,
#: rouh/code_evolution.py and rouh/selfcheck/own.py all run it from here.
CHECKS = (
    Check("secrets", "diff", "no box's secret committed", secrets),
    Check("numbers", "diff", "one number, one task", numbers),
    Check("urgent", "diff", "only a repair goes out ahead of the rest", urgent),
    Check("types", "code", "the page's types", types),
    Check("mail", "code", "the mail replay", mail),
    Check("llm", "code", "the LLM service", llm),
    Check("host", "code", "the old server's layout", host),
    Check("genes", "code", "the gene contract", genes),
    Check("owners", "diff", "every file belongs to a gene", owners),
    Check("bounds", "diff", "every reading is bounded", read_bounds),
    Check("hover", "diff", "nothing opens an explanation on a hover", hover),
    Check("head", "diff", "the chat's title header has its three layouts", chat_head),
    Check("design", "diff", "the design standard", design),
    Check("signals", "code", "how each gene says it was used", signals),
    Check("background", "code", "what the page reads behind the screen", background),
    Check("active", "code", "a chat's jobs stand under it in Active", active_rows),
    Check("links", "code", "a link into Rouh carries its task's number and icon", own_links),
    Check("help", "code", "every control has a hold-for-help entry", help_entries),
    Check("ideas", "code", "the Ideas page's words are our own", ideas_words),
)
KINDS = ("diff", "code")


def run(ctx: Ctx, kinds=KINDS, only=None, skip=()) -> dict:
    """Runs the checks of `kinds`, and answers at the first in order that fails. The answer as a dict.

    On a folder (`--tree`, inside the protected core's sandbox) every check only reads the same files
    in a process of its own, so they run side by side: one after another they were a minute, half of
    every check of a change, which each Rouh pays for each change it takes and the stack test a dozen
    times over (25 December 2026). On a history they run in order, as the design check may mend and
    ask again."""
    ran, notes = [], {}
    chosen = [chk for chk in CHECKS
              if chk.kind in kinds and (not only or chk.key in only) and chk.key not in skip]
    side = ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) if ctx.tree else None
    try:
        started = {chk.key: side.submit(chk.run, ctx) for chk in chosen} if side else {}
        for chk in chosen:
            try:
                note = started[chk.key].result() if side else chk.run(ctx)
            except Failed as f:
                ctx.say(f.why)
                return {"ok": False, "ran": ran, "notes": notes,
                        "failed": {"key": chk.key, "name": chk.name, "flag": f.flag, "why": f.why}}
            ran.append(chk.key)
            notes[chk.key] = note
            if note and not note.startswith(("no ", "nothing", "the page's script is not", "not a history")):
                ctx.say(note)
        return {"ok": True, "ran": ran, "notes": notes}
    finally:
        if side:
            side.shutdown(cancel_futures=True)
        ctx.clean()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The checks every change passes before it goes live.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--repo", default="")
    r.add_argument("--before", default="")
    r.add_argument("--after", default="HEAD")
    r.add_argument("--record", default="")
    r.add_argument("--record-json", default="")
    r.add_argument("--kinds", default="diff,code")
    r.add_argument("--only", default="")
    r.add_argument("--skip", default="")
    r.add_argument("--all", action="store_true", help="every check, whatever the change touches")
    r.add_argument("--tree", default="", help="check this folder as the change (no history: code checks)")
    r.add_argument("--home", default="", help="where the diff checks' modules come from")
    r.add_argument("--repair", action="store_true",
                   help="mend what a machine can (a stale screen record) in --repo, then check again")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for chk in CHECKS:
            print(f"{chk.key:8} {chk.kind:5} {chk.name}")
        return 0
    if not a.tree and not (a.repo and a.before):
        ap.error("run needs --repo and --before, or --tree")
    ctx = Ctx(repo=a.repo, before=a.before, after=a.after, record=a.record, record_json=a.record_json,
              every=a.all or bool(a.tree), tree=a.tree, home=Path(a.home).resolve() if a.home else HOME,
              repair=a.repair and os.environ.get("ROUH_DESIGN_REPAIR", "1") == "1")
    if a.repo and not a.tree:
        ctx.after = ctx.git("rev-parse", a.after).stdout.strip() or a.after
    got = run(ctx, kinds=tuple(k for k in a.kinds.split(",") if k),
              only=set(filter(None, a.only.split(","))) or None, skip=set(filter(None, a.skip.split(","))))
    print("BUILDCHECKS " + json.dumps(got, ensure_ascii=False))
    return 0 if got["ok"] else 1


def answer(text: str) -> dict | None:
    """The BUILDCHECKS line of a run's output, read back."""
    for line in reversed(text.splitlines()):
        if line.startswith("BUILDCHECKS "):
            try:
                return json.loads(line[len("BUILDCHECKS "):])
            except ValueError:
                return None
    return None


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["CHECKS", "Check", "Ctx", "Failed", "KINDS", "REPAIRABLE", "answer", "main", "refresh_screens", "run"]
