#!/usr/bin/env python3
"""A Rouh whose own updater stands still is brought to the newest release by its protected core (guard/rouh_guard/opened.py).

The real watch over a made-up repository; the browser's look, rouh.land's answer and Unstuck are stood in for (Unstuck itself is the
stack test's `updates.stuck`). Needs git and Python alone: `python3 tests/updates/broken_updater.py`.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "guard"))


def play(mode: str, *, takes: bool = False, asleep: bool = False, went_back: bool = False) -> list[str]:
    """What Unstuck was started for, in twenty looks at the newest release."""
    from rouh_guard import opened, releases

    with tempfile.TemporaryDirectory() as tmp:
        code = Path(tmp) / "code"

        def git(*a: str) -> str:
            return subprocess.run(["git", "-c", "user.name=R", "-c", "user.email=r@localhost", *a], cwd=code, check=True, capture_output=True, text=True).stdout.strip()

        code.mkdir()
        git("init", "-q")
        old, new = "a" * 40, "b" * 40
        points: list[dict] = []

        def live(release: str) -> None:
            git("commit", "-q", "--allow-empty", "-m", f"a release\n\nRouh-release: {release}")
            points.append({"n": len(points) + 1, "commit": git("rev-parse", "HEAD"), "kind": "change", "at": 1.0, "before": None})
            changes.data["current"] = len(points)
            watch.mark(len(points))["opened"] = 1.0

        changes = types.SimpleNamespace(state=tmp, code=code, data={"points": points, "current": None, "restart": {}}, busy="",
                                        point=lambda n: next((p for p in points if p["n"] == n), None), _event=lambda *a, **k: None, _save=lambda: None)
        started: list[str] = []

        async def start(by: str) -> dict:
            started.append(by)
            return {"ok": True}

        watch = opened.Opened(changes, None, types.SimpleNamespace(start=start, going=lambda: False),
                              newest=lambda: {"commit": new, "number": "1.1.0", "numbers": {old: "1.0.0", new: "1.1.0"}}, fit=lambda *a: {"ok": True})
        assert releases.number_key("1.1.0") > releases.number_key("1.0.0")
        live(old)
        if mode:
            watch.riding(mode)
        if went_back:
            watch.data["went_back"] = {"to": 1, "from": 2, "at": 1.0, "by": "itself", "release": new}

        async def looks() -> None:
            for n in range(20):
                if takes and n == 5:
                    live(new)
                watch.data["newest_at"] = 0
                for _ in range(1 if not asleep else 50):        # Between two looks six hours apart nothing is counted.
                    await watch.once()

        asyncio.run(looks())
        return started


def main() -> int:
    wrong = []
    for what, got, want in (("one that takes releases by itself and took none", play("ride"), 1),
                            ("one that took it", play("ride", takes=True), 0),
                            ("one whose owner presses for each", play("press"), 0),
                            ("one that goes its own way", play("own"), 0),
                            ("one that never said how it takes releases", play(""), 0),
                            ("one whose screen did not open on that release", play("ride", went_back=True), 0),
                            ("looks between two answers of rouh.land", play("ride", asleep=True), 1)):
        print("ok   " if len(got) == want else "FAIL ", what)
        if len(got) != want:
            wrong.append(f"{what}: Unstuck was started {len(got)} times, not {want}")
    for w in wrong:
        print(f"::error title=A Rouh whose updater broke::{w}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
