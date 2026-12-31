"""Which jobs of a chat stand under it in Active, each a line of its own, and the check that keeps it so.

    python -m rouh.active_runs        # the rule here and the page's own, held to the same cases

The owner, 25 December 2026: "It would be nice if I see both runs in the active bar", with the old ones left out:
"if the completed run is older or the conversation has moved past it". The first rule took a finished job off as
soon as its result had been in front of them, so one look at a chat with six jobs took away all six at once. The
owner, 30 December 2026: "Each of those was a separate item in the sos chat in active items. I could see them
expanded and click each separately. What happened?" So having seen a result never takes a job away by itself:

- a job that is working, waiting its turn or asking stands there always;
- one that finished or failed stands there for `KEPT_DAYS` days, seen or not; a failure not seen, however old;
- one found outdated leaves, once seen: a later job or the person's own words took its place, which is decided by
  reading the chat (`outdated_runs.py`, 31 December 2026), because the times below cannot tell;
- one that ran by itself, was seen, and was followed by a newer job of the same chat is what the conversation has
  moved past, and leaves. Jobs that ran side by side are separate things and do not replace each other;
- one started again is the new job's.

`runsCurrent` in app/controlslots.js is the same rule for the screen and `current` here for Rouh's own reading of the
list (`activelist.py`). The check runs both on `CASES` and looks that the page still draws the rows. Standard library
only, and node for the page's half. One line per fault, a last line, exit 1 on any.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

KEPT_DAYS = 3
PAGE = "rouh/static/app/controlslots.js"


def current(runs: list[dict], now: float) -> list[dict]:
    """The current ones of a chat's jobs, in the order given. Each is {how, read, again, outdated, start, stop}, the
    times in seconds and `stop` 0 for one that has not stopped."""
    def stays(r: dict) -> bool:
        if r["how"] in ("going", "asking"):
            return True
        if r["again"] or (r["outdated"] and r["read"]):
            return False
        if now - r["stop"] > KEPT_DAYS * 86400 and (r["read"] or r["how"] == "finished"):
            return False
        if not r["read"]:
            return True
        others = [o for o in runs if o is not r]
        beside = any(o["start"] < r["stop"] and (not o["stop"] or o["stop"] > r["start"]) for o in others)
        return beside or not any(o["start"] >= r["stop"] for o in others)

    return [r for r in runs if stays(r)]


def by_hand(word: str, how: str, again: bool, stands: bool) -> bool:
    """Whether a job stands, once the person's own word on it is heard (`Run.by_hand`, `active_hand.py`): what they
    took out stays out, what they put back stays, and one that stopped after they took it out is back only when it
    did not simply finish. `handStands` in the page is the same."""
    if word == "out":
        return False
    if word == "asked":
        return stands and how != "finished"
    return stands or (word == "back" and not again)


def seconds(iso) -> float:
    """A time as a job's row says it, 0 for none."""
    try:
        return datetime.fromisoformat(str(iso or "")).timestamp()
    except ValueError:
        return 0.0


def _job(name: str, how: str, start: float, stop: float = 0, *, read: bool = True, again: bool = False,
         outdated: bool = False) -> dict:
    """A job of a case, its times in hours before now."""
    return {"id": name, "how": how, "read": read, "again": again, "outdated": outdated, "start": -start * 3600,
            "stop": -stop * 3600 if how in ("finished", "stopped") else 0}


#: What it must come to: the words, the jobs, and the ones that stand.
CASES = (
    ("six jobs started together, all seen in one look, stay six rows",
     [_job("a", "stopped", 7, 6.9), _job("b", "finished", 7, 5.5), _job("c", "finished", 7, 6.3),
      _job("d", "finished", 7, 4.5), _job("e", "stopped", 7, 6.9), _job("f", "finished", 6.95, 4.9)], "abcdef"),
    ("a follow-up does not take away jobs that ran side by side",
     [_job("a", "finished", 7, 5), _job("b", "finished", 7, 6), _job("c", "going", 1)], "abc"),
    ("working and finished stand together",
     [_job("a", "finished", 3, 1), _job("b", "going", 2), _job("c", "asking", 2)], "abc"),
    ("a seen job that ran by itself gives way to the next one",
     [_job("a", "finished", 9, 8), _job("b", "finished", 7, 6), _job("c", "finished", 5, 4)], "c"),
    ("one not seen yet stays though a newer job followed",
     [_job("a", "finished", 9, 8, read=False), _job("b", "going", 1)], "ab"),
    ("three days after it stopped a job leaves, seen or not",
     [_job("a", "finished", 80, 73), _job("b", "finished", 80, 74, read=False), _job("c", "stopped", 80, 73),
      _job("d", "finished", 80, 71)], "d"),
    ("a failure not seen never leaves for its age",
     [_job("a", "stopped", 900, 899, read=False), _job("b", "going", 1)], "ab"),
    ("one started again is the new job's",
     [_job("a", "stopped", 3, 2, read=False, again=True), _job("b", "going", 1)], "b"),
    ("side by side, the ones found outdated leave and the others stay",
     [_job("a", "finished", 9, 7, outdated=True), _job("b", "stopped", 9, 8, outdated=True), _job("c", "finished", 9, 6)],
     "c"),
    ("found outdated never takes away what works, asks or was not seen",
     [_job("a", "going", 9, outdated=True), _job("b", "asking", 9, outdated=True),
      _job("c", "finished", 9, 6, read=False, outdated=True), _job("d", "stopped", 9, 6, read=False, outdated=True)], "abcd"),
)

#: What draws the rows: without one of these the rule holds and nobody sees it.
DRAWN = (
    (r"function chatCurrent\([^)]*\) \{(?:(?!\n\}).)*runsCurrent\(", "a chat's jobs are no longer chosen by runsCurrent"),
    (r"out\.lines = current\.map\(runLineNow\)", "a chat's jobs no longer become lines of their own"),
    (r"if \(now\.items\.length === 1 && now\.items\[0\]\.now\.lines\.length\) li\.appendChild\(runRows\(",
     "the menu's Active list no longer draws a chat's jobs under its row, open"),
    (r"if \(runs\.length\) subs\.appendChild\(runRows\(", "a group's list, and the one beside the Active bar on a "
     "computer, no longer hold a chat's jobs"),
    (r"a\.href = '/run/' \+ encodeURIComponent\(n\.run\)", "a job's row no longer opens that job"),
)


#: Every word, state and rule the person's own word can meet, to ask both halves.
HANDS = [[word, how, again, stands] for word in ("", "out", "back", "asked")
         for how in ("going", "asking", "finished", "stopped") for again in (False, True) for stands in (False, True)]


def page_rule(text: str) -> str:
    """`runsCurrent` and its days as the page has them, "" when they are gone."""
    days = re.search(r"^var KEPT_DAYS = [^;]+;", text, re.M)
    rule = re.search(r"^function runsCurrent\(.*?^\}", text, re.M | re.S)
    hand = re.search(r"^function handStands\(.*?^\}", text, re.M | re.S)
    return f"{days.group(0)}\n{rule.group(0)}\n{hand.group(0)}" if days and rule and hand else ""


def faults(root: Path) -> list[str]:
    out = []
    for name, jobs, want in CASES:
        got = "".join(r["id"] for r in current(jobs, 0))
        if got != want:
            out.append(f"rouh/active_runs.py: {name}: {got or 'none'} stand, not {want}")
    page = root / PAGE
    text = page.read_text(encoding="utf-8") if page.is_file() else ""
    out += [f"{PAGE}: {said}" for pattern, said in DRAWN if not re.search(pattern, text, re.S)]
    rule = page_rule(text)
    if not rule:
        return out + [f"{PAGE}: the rule runsCurrent or handStands is gone"]
    node = shutil.which("node")
    if not node:
        print("node is not here, so the page's half of the rule was read and not run")
        return out
    ms = [[{**r, "start": r["start"] * 1000, "stop": r["stop"] * 1000} for r in jobs] for _, jobs, _ in CASES]
    ran = subprocess.run([node, "-e", f"{rule}\nconsole.log(JSON.stringify({json.dumps(ms)}.map(function (c) {{ "
                          "return runsCurrent(c, 0).map(function (r) { return r.id; }).join(''); })));\n"
                          f"console.log(JSON.stringify({json.dumps(HANDS)}.map(function (h) {{ "
                          "return handStands(h[0], h[1], h[2], h[3]); })))"],
                         capture_output=True, text=True, timeout=60)
    if ran.returncode:
        return out + [f"{PAGE}: runsCurrent does not run: {(ran.stderr.strip().splitlines() or ['no word why'])[-1]}"]
    stand, hands = map(json.loads, ran.stdout.splitlines())
    out += [f"{PAGE}: handStands says {got} for {case}, not as here" for case, got in zip(HANDS, hands)
            if got != by_hand(*case)]
    for (name, _, want), got in zip(CASES, stand):
        if got != want:
            out.append(f"{PAGE}: {name}: {got or 'none'} stand, not {want}")
    return out


def main() -> int:
    found = faults(Path(__file__).resolve().parent.parent)
    for line in found:
        print(line)
    print(f"{len(found)} faults in how a chat's jobs stand in Active" if found
          else f"a chat's jobs stand in Active as they must: {len(CASES)} cases")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
