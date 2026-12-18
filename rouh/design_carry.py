"""The design record travels with the work it is about.

A run keeps its design record (`tools/design/record.py`) in `.design/record.json` in its own
checkout, never committed. The landing checks it (`rouh/buildchecks.py`, `design`), so work that
reaches the landing from anywhere but that checkout - a redo, a re-land of the branch its work was
kept on (`land/pre/<run>/<n>`), a fresh worktree - used to be refused for a record it did have.
Run bd48db66, 18 December 2026: its clash was settled in a fresh worktree and the landing refused it
until its `.design` folder was copied over by hand.

So every landing keeps a copy of the record beside the repository's own git folder, which every
worktree of it shares (`<git common dir>/rouh-design/`), once for each of the run's commits, under a
key a replay, a rebase or a cherry-pick does not change: the commit's author, its date and its
message. A landing of a checkout with no record of its own puts the newest one kept for any of its
commits back where the check reads it. A record that is there is never overwritten.

    python3 -m rouh.design_carry --repo <checkout> --range <from>..<to>

Standard library only: land.sh and bin/rouh-land run it in any checkout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

#: Where the copies are kept, inside the repository's own git folder.
FOLDER = "rouh-design"
#: The most commits of one landing looked at.
MOST = 200


def _git(repo: str, *args: str) -> str:
    got = subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, *args],
                         capture_output=True, text=True, timeout=60)
    return got.stdout if got.returncode == 0 else ""


def keys(repo: str, span: str) -> list[str]:
    """One key for each commit in ``span``, newest first: author, date and message, hashed."""
    out = _git(repo, "log", f"-{MOST}", "--no-merges", "--format=%an%x00%ae%x00%ad%x00%B%x1e", span)
    return [hashlib.sha1(part.strip().encode("utf-8", "replace")).hexdigest()
            for part in out.split("\x1e") if part.strip()]


def store(repo: str) -> Path | None:
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    return Path(common) / FOLDER if common else None


def carry(repo: str, span: str) -> str:
    """Keep the checkout's record for its commits, or put a kept one back. What was done, in words."""
    record = Path(repo) / ".design" / "record.json"
    where = store(repo)
    found = keys(repo, span)
    if where is None or not found:
        return "nothing to carry: no commits in that range"
    if record.is_file():
        try:
            json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "the checkout's design record could not be read, so it was not kept"
        try:
            where.mkdir(parents=True, exist_ok=True)
            for key in found:
                shutil.copyfile(record, where / f"{key}.json")
        except OSError as exc:
            return f"the design record could not be kept: {exc}"
        return f"kept the design record for {len(found)} commit(s)"
    for key in found:
        kept = where / f"{key}.json"
        if kept.is_file():
            try:
                record.parent.mkdir(parents=True, exist_ok=True)
                gitignore = record.parent / ".gitignore"
                if not gitignore.exists():
                    gitignore.write_text("*\n", encoding="utf-8")
                shutil.copyfile(kept, record)
            except OSError as exc:
                return f"a kept design record could not be put back: {exc}"
            return "put back the design record kept with this work"
    return "no design record here, and none kept for these commits"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m rouh.design_carry")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--range", dest="span", required=True)
    a = ap.parse_args(argv)
    try:
        print(carry(a.repo, a.span))
    except Exception as exc:  # noqa: BLE001 - bookkeeping: never the reason a landing fails
        print(f"the design record was not carried: {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
