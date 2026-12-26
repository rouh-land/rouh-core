"""The small shared words of a run: what goes wrong when one is asked something it cannot do,
and a stretch of time said in words.

Every part of :class:`one.runs.Runs` uses these (one/runs.py, one/run_launching.py,
one/run_landing.py, one/run_ending.py), and so does the rest of the program, which takes them
from one/runs.py. Nothing here knows about a run's state, so nothing here imports the others.
"""
from __future__ import annotations


class RunError(ValueError):
    """Something asked of a run that cannot be done, said in words a person can act on."""


def hours(seconds: float) -> str:
    """A run's lifetime in words: "6 hours", "90 minutes"."""
    if seconds >= 3600 and seconds % 3600 == 0:
        n = int(seconds // 3600)
        return f"{n} hour{'s' if n != 1 else ''}"
    n = max(1, round(seconds / 60))
    return f"{n} minute{'s' if n != 1 else ''}"
