"""The waves of fixes the owner chose from a review, read: each settled against its run, and the problems a finished
one closes.

Starting a wave is `fix_runs.py`.
"""
from __future__ import annotations

from .common import _cut, _m, _now, _whose, log


# --- a review's chosen fixes, run in waves ------------------------------------------------------
#
# Petar, 22 November 2026: the problems he ticks on a try's page are fixed together, as one batch, by the
# one run Fix the ones I chose starts; each batch is a wave, written down and listed on the try's page.
# A problem in a wave still running is not put in another; one a finished wave fixed goes in a new wave only
# when it is chosen again after that wave began; one in a wave that failed can be chosen again at once.

#: The run states that end a wave, and which of them mean its run finished its work.
WAVE_DONE = ("idle", "done", "saving")
WAVE_FAILED = ("failed", "killed", "lost", "reaped")
#: A wave whose run the register never knew is called failed after this long.
WAVE_LOST_AFTER = 6 * 3600


def _wave_dict(w) -> dict:
    return {"number": w.number, "problems": list(w.problems or []), "decisions": dict(w.decisions or {}),
            "state": w.state, "run_id": w.run_id, "said": w.said, "started_at": w.started_at, "ended_at": w.ended_at}


def _settle_wave(w) -> None:
    """A running wave whose run has ended is written down as done or failed, with what its run said."""
    if w.state != "running":
        return
    try:
        from rouh import runs

        row = runs.get(w.run_id) if w.run_id else None
        state = runs.status_of(row) if row is not None else ""
    except Exception:  # noqa: BLE001 - a wave's state is never worth the page
        log.exception("wave %s: its run could not be read", w.id)
        return
    if row is None:
        if _now() - w.started_at < WAVE_LOST_AFTER:
            return
        w.state, w.said = "failed", "Its run could not be found any more."
    elif state in WAVE_DONE:
        w.state = "done"
        w.said = _cut(getattr(row, "detail", "") or getattr(row, "summary", "") or "Its run finished.", 2000)
        w.ended_at = _now()
        w.save(update_fields=["state", "said", "ended_at"])
        _close_by_wave(w)
        return
    elif state in WAVE_FAILED:
        w.state = "failed"
        w.said = _cut(getattr(row, "detail", "") or f"Its run ended as {state}.", 2000)
    else:
        return
    w.ended_at = _now()
    w.save(update_fields=["state", "said", "ended_at"])


def _close_by_wave(w) -> int:
    """A wave that finished fixes its problems at once (Petar, 22 November 2026): each it was given, still open and
    not chosen again since the wave began, counts as fixed, with no re-test. A later try that meets one opens it again."""
    numbers = [n for n in (w.problems or []) if isinstance(n, int)]
    if not numbers:
        return 0
    t = _m().Trial.objects.filter(id=w.trial_id, org_id=w.org_id, user_id=w.user_id).values_list("number", flat=True).first()
    rows = _m().TrialProblem.objects.filter(org_id=w.org_id, user_id=w.user_id, number__in=numbers, status="open",
                                            verdict="decided", verdict_at__lte=w.started_at)
    return rows.update(status="closed", closed_at=w.ended_at or _now(), closed_by=None, closed_wave=w.id,
                       closed_note=f"Wave {w.number}" + (f" of test run {t}" if t else "") + " fixed this.")


def settle_waves(who) -> None:
    """Every wave of this person's still running settled against its run, so every count says what is fixed."""
    # bounded: the waves whose run is still going, one or two at a time.
    for w in _m().TrialWave.objects.filter(**_whose(who), state="running"):
        _settle_wave(w)


def waves(who, t) -> list[dict]:
    """A try's waves of fixes, oldest first, each settled against its run first."""
    # bounded: the waves of one try, a few.
    rows = list(_m().TrialWave.objects.filter(**_whose(who), trial_id=t.id).order_by("number"))
    for w in rows:
        _settle_wave(w)
    return [_wave_dict(w) for w in rows]


def _in_waves(who, t) -> tuple[set, dict]:
    """The problem numbers in a running wave, and for each in a finished one when that wave began."""
    running, finished = set(), {}
    # bounded: the waves of one try, a few.
    for w in _m().TrialWave.objects.filter(**_whose(who), trial_id=t.id).order_by("number"):
        _settle_wave(w)
        for n in w.problems or []:
            if w.state == "running":
                running.add(n)
            elif w.state == "done":
                finished[n] = w.started_at
    return running, finished
