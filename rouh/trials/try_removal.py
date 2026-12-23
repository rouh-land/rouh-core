"""A try taken out for good, or kept and marked as not counted."""
from __future__ import annotations

from .common import HOW_BAD, _cut, _m, _now, _retire_numbers, _whose, log, Refused, shots_dir
from .lookup import _job_no, _trial
from .tries import trial_dict


def delete_try(who, number, *, stopped: bool = False) -> dict:
    """A try taken out for good, as if it never happened, only on the owner's own words (Petar, 2 December 2026:
    Helia's two tries of rouh.land that opened Rouh's Guide instead; the same day, Delete on a test run's page and
    on each run in its journey's list: "make sure when I press delete nothing is left"). Its steps, screenshots,
    sightings, waves of fixes, share links and notices go with it; a problem only it found goes too, and one also
    seen elsewhere keeps its other sightings, counted again from them. A problem it closed by getting past it is
    open again, as it was before it. Its journey and job stay, with no try of it left if it was the last one (Petar
    did not ask for journeys to go): their counts are read from the tries there are, so they are right at once.
    A try still going is taken out only once its run has been stopped (`delete_run`, which says `stopped`).
    Its number is never given out again (`_retire_numbers`)."""
    import shutil

    M = _m()
    t = _trial(who, number)
    if t.state in ("queued", "running") and not stopped:
        raise Refused(f"Test run {t.number} is still going: it can be taken out once it has ended.")
    W = _whose(who)
    # bounded: the sightings of one try.
    sights = list(M.TrialSighting.objects.filter(**W, trial_id=t.id))
    pids = {x.problem_id for x in sights}
    gone, kept = [], []
    from django.db import transaction

    # Every number this takes out stays taken: the try's, and each problem that goes with it.
    numbers = {"Trial": t.number}

    with transaction.atomic():
        # bounded: the waves of one try, a few.
        waves = list(M.TrialWave.objects.filter(**W, trial_id=t.id).values_list("id", flat=True))
        M.TrialSighting.objects.filter(**W, trial_id=t.id).delete()
        M.TrialProblemNumber.objects.filter(**W, trial_id=t.id).delete()
        M.TrialWave.objects.filter(**W, trial_id=t.id).delete()
        M.TrialStep.objects.filter(**W, trial_id=t.id).delete()
        for p in M.TrialProblem.objects.filter(**W, id__in=pids):
            # bounded: the sightings of one problem.
            rest = list(M.TrialSighting.objects.filter(**W, problem_id=p.id).order_by("at"))
            if not rest:
                M.TrialNote.objects.filter(**W, problem_id=p.id).delete()
                M.TrialProblemNumber.objects.filter(**W, problem_id=p.id).delete()
                gone.append(p.number)
                numbers["TrialProblem"] = max(numbers.get("TrialProblem", 0), p.number)
                p.delete()
                continue
            p.count = len(rest)
            p.personas = sorted({x.persona for x in rest if x.persona})
            p.how_bad = min((x.how_bad for x in rest), key=lambda h: HOW_BAD.index(h) if h in HOW_BAD else 9)
            p.first_at, p.last_at = rest[0].at, rest[-1].at
            p.save(update_fields=["count", "personas", "how_bad", "first_at", "last_at"])
            kept.append(p.number)
        # What it closed is open again, as before it: a problem it got past, and one a wave of its own fixed.
        M.TrialProblem.objects.filter(**W, status="closed", closed_by=t.id).update(
            status="open", closed_at=None, closed_by=None, closed_wave=None, closed_note="")
        if waves:
            M.TrialProblem.objects.filter(**W, status="closed", closed_wave__in=waves).update(
                status="open", closed_at=None, closed_by=None, closed_wave=None, closed_note="")
        # A later try that named it as the first of its rounds names nothing now.
        M.Trial.objects.filter(**W, first_id=t.id).update(first_id=None)
        tid = t.id
        _retire_numbers(who, **numbers)
        t.delete()
    shutil.rmtree(shots_dir(who, tid), ignore_errors=True)
    # Its share links name it by number, so they go with it rather than open whatever is given that number next.
    try:
        from rouh import trialshare

        trialshare.forget(who, t.number)
    except Exception:  # noqa: BLE001 - the try is gone either way; a link left over opens "not there any more"
        log.exception("the share links of test run %s could not be taken out", t.number)
    # A notice that pointed at it (Shipped anyway) goes too, rather than open a page that is not there.
    try:
        from rouh import notices

        notices._model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), kind="trials",
                                        link__endswith=f"/evolution/testing/{t.number}").delete()
    except Exception:  # noqa: BLE001 - the try is gone either way
        log.exception("the notices of test run %s could not be taken out", t.number)
    said = (f"Test run {number} is deleted, with {len(gone)} problem{'s' if len(gone) != 1 else ''} only it found"
            + (f"; {len(kept)} also seen in other runs {'keeps its' if len(kept) == 1 else 'keep their'} other sightings"
               if kept else "") + ".")
    return {"number": int(number), "problems_gone": gone, "problems_kept": kept, "journey": _job_no(t.job_id),
            "said": said}


def void_try(who, number, *, why: str, by: str = "") -> dict:
    """Mark a try as not counted, without deleting anything (Petar, 8 December 2026: "Give a clear way to mark stray
    tries as void or not counting without deleting them, so a job doesn't need to delete to clean up"). It stays in
    its journey's list and keeps its steps, pictures and findings, and is left out of the journey's result, its
    count of attempts and its problems. A try still going may be marked too: nothing is stopped. Any run may do it;
    `count_again` undoes it."""
    why = _cut(why, 400)
    if not why:
        raise Refused("Say why it does not count, such as: it went into the wrong journey.")
    t = _trial(who, number)
    t.void_at, t.void_why, t.void_by = _now(), why, _cut(by, 120)
    t.save(update_fields=["void_at", "void_why", "void_by"])
    return trial_dict(t)


def count_again(who, number) -> dict:
    """A try marked as not counted counts again."""
    t = _trial(who, number)
    t.void_at, t.void_why, t.void_by = None, "", ""
    t.save(update_fields=["void_at", "void_why", "void_by"])
    return trial_dict(t)


async def delete_run(who, number, *, by: str = "") -> dict:
    """Delete on a test run (its page, or its row in its journey's list): a run still going is stopped first, and
    then everything of it is taken out (`delete_try`). Only the run that was started for it alone (Run again, a
    review asked for by hand: `run_alone`) is stopped; a build's own run that is testing itself goes on without
    the try, and so does the run asking (`by`, "run <id>").

    On 8 December 2026 a job running round 0 of task 207's testers deleted five of its own tries, which it had
    started itself; each try named the job's run as its own, so the delete stopped the job in the middle of its
    work, with nothing committed. Since then only `run_alone` is stopped."""
    import asyncio

    from rouh import nightly_feature

    t = await asyncio.to_thread(_trial, who, number)
    going = t.state in ("queued", "running")
    asker = str(by or "").split()[-1] if str(by or "").startswith(("run ", "job ")) else ""
    if (going and t.run_id and t.run_alone and t.run_id != asker
            and nightly_feature.hooks.stop is not None):
        try:
            await nightly_feature.hooks.stop(t.run_id, f"Test run {t.number} was deleted")
        except Exception:  # noqa: BLE001 - the run's further steps find no try and end; the try still goes
            log.exception("the run of test run %s could not be stopped", t.number)
    return await asyncio.to_thread(delete_try, who, number, stopped=going)
