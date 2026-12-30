"""The urgent track: a release that carries only a repair, ahead of the features that wait.

‹owner›, 30 December 2026, after failing tests had held every release back for two days, and the next one then
could not go in on another person's Rouh: "I wonder if we should have two tracks of updates: normal for all
features and hard track for stuck situations that skip the normal features to resolve an issue and then
normal features would be unstuck ... and continued."

An ordinary release is main as it was at one commit, with everything on it. An urgent one is **the last
release and the repair, and nothing else**. The road:

1. **The repair lands on main first**, as any change does, its commit ending with ``Release-urgent: <what it
   mends, in one line>``. So main always has it, and no later release can lose it. `why_not` says what may
   not ask for this: it is for repairs, and a feature is refused as it lands (`rouh/buildchecks.py`, ``urgent``).
2. **GitHub copies it onto the last release** (`build`, by deploy/container/urgent_release.py in the workflow
   urgent-release.yml) on a branch ``urgent/<commit>`` and runs Tests on main on exactly that, whole. What waits
   is skipped; no test is.
3. **The copy is tied to main** once those pass: a merge that changes no file of main (`link`), so every Rouh
   sees the urgent release as a part of main, and the next ordinary release goes on from it.
4. **The Rouh that makes the releases** finds that merge, makes the copy again itself and holds it to be the same
   (`refused`), asks GitHub whether the tests passed, and signs and publishes it (`code_release.urgent`). It
   waits for no trial run of its own: that wait is for features.

What a Rouh does with it is `code_update` and `code_evolution.repair_alone`.

Plain git and the standard library, so that a workflow runs it from a checkout. Everything takes the
repository's folder first. The same release and the same repairs always give the same commit.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

#: On a repair's commit on main: that it is to go out alone, and what it mends.
ASKED = "Release-urgent"
#: On its copy in an urgent release: the commit of main it is a copy of.
COPY_OF = "Urgent-repair-of"
#: On the merge that ties an urgent release to main: that release's commit.
LINK = "Urgent-release"
#: What tells every Rouh that a release mends something (`code_release.repair`).
MENDS = "Release-repair"
BRANCH = "urgent/"

#: A repair is small. More than this is a rework, and goes with everything else.
MOST_FILES, MOST_LINES = 40, 2000
#: How far back a release's own copies are looked for.
BACK = 60

_DATABASE = re.compile(r"(^|/)migrations/[^/]+\.py$")
_LIBRARIES = ("uv.lock", "pyproject.toml", "one/requirements.txt")
_SETTINGS = ("rouh/config.py", "one/config.py", "rouh/settings.py", "deploy/installation.env.example", "deploy/stack/")
#: A new one of these is a new ability or a new screen.
_FEATURE = re.compile(r"^rouh/genes/manifests/[^/]+\.json$|^(rouh|one)/(static|templates)/.+\.(js|css|html)$")
#: Release tooling, which no code release brings to a Rouh.
_TOOLING = ("guard/", "mac/", ".github/", "deploy/container/", "tests/")
#: Words for people who work on Rouh: a repair is never held up by them.
_PROSE = re.compile(r"^(docs/.+|designs/.+|[^/]+)\.md$")
_ID = re.compile(r"[0-9a-f]{40}")


class Clash(ValueError):
    """A repair that does not fit onto the last release by itself."""


def _git(repo: Path | str, *args: str, given: bytes | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(repo), input=given, capture_output=True, timeout=600,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def _out(repo: Path | str, *args: str, given: bytes | None = None, env: dict | None = None) -> str:
    r = _git(repo, *args, given=given, env=env)
    if r.returncode:
        raise ValueError(f"git {args[0]} failed: {(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}")
    return r.stdout.decode(errors="replace").strip()


def contains(repo: Path | str, newer: str, older: str) -> bool:
    return bool(newer and older) and _git(repo, "merge-base", "--is-ancestor", older, newer).returncode == 0


def said(repo: Path | str, commit: str, key: str) -> str:
    """The value of one trailer of a commit, or ""."""
    lines = _out(repo, "show", "-s", f"--format=%(trailers:key={key},valueonly)", commit).splitlines()
    return " ".join(next((x for x in lines if x.strip()), "").split())[:300]


# --- what may ask for it --------------------------------------------------------------------------


def why_not(repo: Path | str, commit: str) -> str:
    """Why this commit of main may not go out as an urgent release, or "" when it may."""
    text = said(repo, commit, ASKED)
    if len(text) < 12:
        return f"its line {ASKED}: must be among the last lines of its message, and say what it mends"
    if len(_out(repo, "show", "-s", "--format=%P", commit).split()) != 1:
        return "it is a merge, and an urgent release carries single repairs"
    files, lines = [], 0
    for row in _out(repo, "diff", "--numstat", "--no-renames", commit + "^", commit).splitlines():
        added, gone, path = row.split("\t", 2)
        files.append(path)
        lines += sum(int(x) for x in (added, gone) if x.isdigit())
    new = _out(repo, "diff", "--name-only", "--no-renames", "--diff-filter=A", commit + "^", commit).splitlines()
    if not any(not f.startswith(_TOOLING) and not _PROSE.match(f) for f in files):
        return "it changes nothing that runs in a Rouh"
    if found := next((f for f in files if _DATABASE.search(f)), ""):
        return f"it changes the database ({found}), which must follow every change before it"
    if found := next((f for f in files if f in _LIBRARIES), ""):
        return f"it changes the libraries ({found})"
    if found := next((f for f in files if f.startswith(_SETTINGS)), ""):
        return f"it changes an installation's settings ({found})"
    if found := next((f for f in new if _FEATURE.match(f)), ""):
        return f"it adds something new ({found}), and this track is for repairs, never features"
    if len(files) > MOST_FILES or lines > MOST_LINES:
        return f"it is too large for a repair ({len(files)} files, {lines} lines; {MOST_FILES} and {MOST_LINES} at most)"
    return ""


def copied(repo: Path | str, release: str) -> set[str]:
    """The commits of main that `release` has as copies, so they are neither sent nor told again."""
    if not release:
        return set()
    got = _out(repo, "log", f"-n{BACK}", f"--grep=^{COPY_OF}: ", f"--format=%(trailers:key={COPY_OF},valueonly)", release)
    return set(_ID.findall(got))


def wanted(repo: Path | str, release: str, main: str) -> list[str]:
    """The repairs on main, oldest first, that ask to go out alone and that `release` does not have."""
    have = copied(repo, release)
    taken_back = set(re.findall(r"This reverts commit ([0-9a-f]{40})", _out(repo, "log", "--format=%b", f"{release}..{main}")))
    asked = _out(repo, "rev-list", "--first-parent", "--no-merges", "--reverse", f"--grep=^{ASKED}: ", f"{release}..{main}").split()
    return [c for c in asked if c not in have and c not in taken_back and said(repo, c, ASKED)]


# --- the release ----------------------------------------------------------------------------------


def _file(repo: Path | str, tree: str, path: str) -> tuple[str, str]:
    """(mode, blob) of a file, ("", "") when it is not there."""
    got = _out(repo, "ls-tree", tree, "--", path).split("\t", 1)[0].split()
    return (got[0], got[2]) if len(got) == 3 else ("", "")


def _tree_with(repo: Path | str, tree: str, files: dict[str, tuple[str, str]]) -> str:
    rows = "".join(f"{mode or '0'} {blob or '0' * 40}\t{f}\0" for f, (mode, blob) in files.items())
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _out(repo, "read-tree", tree, env=env)
        _out(repo, "update-index", "-z", "--index-info", given=rows.encode(), env=env)
        return _out(repo, "write-tree", env=env)


def _laid(repo: Path | str, onto: str, commit: str) -> str:
    """The tree of `onto` with what `commit` changed laid over it. Raises Clash."""
    r = _git(repo, "merge-tree", "--write-tree", "--name-only", "--no-messages", "-X", "no-renames", f"--merge-base={commit}^", onto, commit)
    lines = r.stdout.decode(errors="replace").splitlines()
    if r.returncode not in (0, 1) or not lines:
        raise ValueError("git could not lay the repair over the release: " + r.stderr.decode(errors="replace").strip()[-300:])
    tree, clashes = lines[0].strip(), sorted({f for f in lines[1:] if f.strip()}) if r.returncode else []
    fitted: dict[str, tuple[str, str]] = {}
    stuck = []
    for f in clashes:
        here, base, theirs = _file(repo, onto, f), _file(repo, commit + "^", f), _file(repo, commit, f)
        if _PROSE.match(f):
            fitted[f] = here            # the release's own words; main has the new ones
            continue
        from .code_evolution import _merge

        got = _merge(Path(repo), here[1], base[1], theirs[1], f) if here[1] and base[1] and theirs[1] else None
        if got is None:
            stuck.append(f)
        else:
            fitted[f] = (here[0], _out(repo, "hash-object", "-w", "--stdin", given=got))
    if stuck:
        raise Clash(", ".join(stuck[:6]) + (" and more" if len(stuck) > 6 else ""))
    return _tree_with(repo, tree, fitted) if fitted else tree


def _commit(repo: Path | str, tree: str, parents: list[str], message: str, at: str) -> str:
    who = {f"GIT_{x}_{k}": v for x in ("AUTHOR", "COMMITTER")
           for k, v in (("NAME", "Rouh releases"), ("EMAIL", "releases@rouh.land"), ("DATE", f"{at} +0000"))}
    return _out(repo, "commit-tree", tree, *[a for p in parents for a in ("-p", p)], given=message.encode(), env=who)


def build(repo: Path | str, release: str, repairs: list[str]) -> str:
    """The urgent release: `release` with a copy of each of `repairs` on it, in order. Raises Clash."""
    tip = release
    for c in repairs:
        tree = _laid(repo, tip, c)
        if tree == _out(repo, "rev-parse", tip + "^{tree}"):
            continue                    # the release does this already
        body = _out(repo, "show", "-s", "--format=%B", c)
        body = re.sub(rf"^({ASKED}|{MENDS}|{COPY_OF}):.*\n?", "", body, flags=re.M).strip()
        ends = re.search(r"\n\n(?:[A-Za-z][\w-]*: .*(?:\n|$))+\Z", body)
        at = _out(repo, "show", "-s", "--format=%ct", c)
        tip = _commit(repo, tree, [tip], f"{body}{chr(10) if ends else chr(10) * 2}{MENDS}: {said(repo, c, ASKED)}\n{COPY_OF}: {c}\n", at)
    return tip


def link(repo: Path | str, main: str, release: str, urgent: str) -> str:
    """The merge that makes an urgent release a part of main. It changes no file: main has each repair already."""
    names = [_out(repo, "show", "-s", "--format=%s", c) for c in reversed(copies(repo, release, urgent))]
    message = (f"Urgent release {urgent[:12]} tied to main\n\nIt is the release before it with only this on it, which main already has:\n\n"
               + "\n".join(f"- {n}" for n in names) + "\n\nNo file of main changes. The next ordinary release goes on from here.\n\n"
               f"{LINK}: {urgent}\nGene: code-updates\n")
    at = max(int(_out(repo, "show", "-s", "--format=%ct", c)) for c in (main, urgent))
    return _commit(repo, _out(repo, "rev-parse", main + "^{tree}"), [main, urgent], message, str(at))


def copies(repo: Path | str, release: str, urgent: str) -> list[str]:
    """The copies of repairs that `urgent` ends with after `release`, newest first: [] for an ordinary release."""
    out = []
    for row in _out(repo, "log", "--first-parent", f"-n{BACK}", f"--format=%H %(trailers:key={COPY_OF},valueonly,separator=%x20)", f"{release}..{urgent}").splitlines():
        commit, _, of = row.partition(" ")
        if not _ID.fullmatch(of.strip()):
            break
        out.append(commit)
    return out


def tied(repo: Path | str, release: str, main: str) -> str:
    """The newest urgent release tied to main that `release` does not have yet, or ""."""
    got = _out(repo, "log", "--first-parent", "--merges", f"--grep=^{LINK}: ", f"--format=%(trailers:key={LINK},valueonly)", f"{release}..{main}")
    return next((c for c in _ID.findall(got) if not contains(repo, release, c)), "")


def refused(repo: Path | str, release: str, main: str, urgent: str) -> str:
    """Why `urgent` is not what an urgent release must be, or "": made again here from the release and main's own
    repairs, it has to come out the same, file for file."""
    if not contains(repo, main, urgent):
        return "it is not a part of main"
    mine = copies(repo, release, urgent)
    if not mine or _out(repo, "rev-parse", mine[-1] + "^") != _out(repo, "rev-parse", release):
        return "it does not start from the release that is out now"
    repairs = [said(repo, c, COPY_OF) for c in reversed(mine)]
    for c in repairs:
        if not contains(repo, main, c):
            return f"the repair {c[:12]} is not on main"
        if why := why_not(repo, c):
            return f"the repair {c[:12]} may not go out alone: {why}"
    try:
        again = build(repo, release, repairs)
    except Clash as exc:
        return f"its repairs do not fit onto the release here ({exc})"
    if [_out(repo, "rev-parse", c + "^{tree}") for c in copies(repo, release, again)] != [_out(repo, "rev-parse", c + "^{tree}") for c in mine]:
        return "it holds something other than its repairs"
    return ""


def check(repo: Path | str, before: str, after: str) -> str:
    """Why a change about to land may not ask for the urgent track, or "" (`rouh/buildchecks.py`)."""
    for c in _out(repo, "rev-list", "--no-merges", f"--grep=^{ASKED}:", f"{before}..{after}").split():
        if why := why_not(repo, c):
            return (f"The commit {c[:12]} asks to go out as an urgent release ({ASKED}:), and it may not: {why}. Take that line off, and it "
                    f"goes out with the next ordinary release; {MENDS}: <what it mends> lets every Rouh take that one without waiting a day.")
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Whether the commits about to land may ask for an urgent release.")
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    a = ap.parse_args(argv)
    why = check(a.repo, a.before, a.after)
    if why:
        print(why)
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
