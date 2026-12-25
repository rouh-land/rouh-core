"""Whether the parts of a stack test, run side by side, are together the whole of it.

    python3 tests/stack/whole.py --features CONTAINERS.md --arch amd64 --arch arm64 DIR

DIR holds each part's results.json, in stack-test-<arch>-<part>/ at any depth, as the workflow's
artifacts come down. On every architecture named, every part must have finished and passed, and every
row CONTAINERS.md says works (or is replaced) must be among the rows that passed. So splitting the
test can leave nothing out: a row no part checked, a part that never wrote its result and a check
that failed each end this with 1, and "Tests on main" signs nothing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import smoke


def missing(rows: list[dict], where: Path, arch: str) -> list[str]:
    """What is wrong with one architecture's parts, a line each."""
    wrong, passed = [], set()
    for part in smoke.PARTS:
        found = sorted(where.glob(f"**/stack-test-{arch}-{part}/**/results.json"))
        if len(found) != 1:
            wrong.append(f"{arch}: the part {part} left {len(found) or 'no'} result{'s' if len(found) > 1 else ''}")
            continue
        got = json.loads(found[0].read_text())
        if got["summary"].get("part") != part or not got["summary"].get("ok"):
            wrong.append(f"{arch}: the part {part} did not pass: "
                         + (", ".join(f["id"] for f in got["summary"].get("failed") or []) or "its result is not its own"))
        passed |= {r["id"] for r in got["results"] if r["result"] == "passed"}
    left = [r["id"] for r in rows if r["now"] in smoke.ENFORCED and r["id"] not in passed]
    if left:
        wrong.append(f"{arch}: {len(left)} rows CONTAINERS.md says work did not pass in any part: {', '.join(left)}")
    return wrong


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--arch", action="append", required=True)
    ap.add_argument("where")
    a = ap.parse_args()
    rows = smoke.read_features(Path(a.features))
    wrong = [w for arch in a.arch for w in missing(rows, Path(a.where), arch)]
    for w in wrong:
        print("FAIL  " + w)
    if not wrong:
        n = sum(1 for r in rows if r["now"] in smoke.ENFORCED)
        print(f"ok    every one of the {n} rows CONTAINERS.md says work passed on {' and '.join(a.arch)}, in {len(smoke.PARTS)} parts")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
