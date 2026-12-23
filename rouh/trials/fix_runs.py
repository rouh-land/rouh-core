"""Fix the ones I chose: the problems the owner chose from a review, and the one run that fixes them, a wave."""
from __future__ import annotations

from .common import _cut, _m, _now, _whose, log, Refused
from .fix_waves import _in_waves
from .lookup import _trial
from .problem_list import _rank, problem_dict
from .tries import one


def chosen(who, number) -> list[dict]:
    """The problems a try found that the owner chose to have fixed, and how: "Fix it like this", not yet fixed,
    and not in a wave already: none in a running wave, and one a finished wave fixed only if chosen again since."""
    t = _trial(who, number)
    # bounded: the sightings of one try, at most a few for each of its 90 steps.
    ids = set(_m().TrialSighting.objects.filter(**_whose(who), trial_id=t.id).values_list("problem_id", flat=True))
    rows = _m().TrialProblem.objects.filter(**_whose(who), id__in=ids, verdict="decided", status="open")
    running, finished = _in_waves(who, t)
    rows = [p for p in rows if p.number not in running
            and not (p.number in finished and (p.verdict_at or 0) <= finished[p.number])]
    return [problem_dict(p) for p in sorted(rows, key=_rank)]


def fix_brief(t: dict, picked: list[dict]) -> str:
    lines = [f"‹Owner› went through review {t['number']} of {t['job_name'] or t['subject'] or 'a page of Rouh'} "
             f"(/evolution/testing/{t['number']}) and chose these problems to fix, each the way they said. Fix these "
             "and nothing else from the review: every other problem it found is left as it is, because ‹owner› did "
             "not choose it.", ""]
    for p in picked:
        lines.append(f"- Problem {p['number']} on {p['screen_name'] or 'somewhere in Rouh'}"
                     + (f" ({p['screen']})" if p.get("screen") else "") + f": {p['what']}")
        lines.append(f"  Fix it like this: {p['decision']}")
        if p.get("expected"):
            lines.append(f"  What should have happened: {p['expected']}")
        if p.get("actual"):
            lines.append(f"  What happened: {p['actual']}")
    lines += ["", "Prove each fix in the browser, then run the automatic trial as the stage below says."]
    return "\n".join(lines)


async def fix_chosen(who, number) -> dict:
    """Start one run that fixes the problems the owner chose from a review, their way. Only when they press
    Fix the ones I chose, or say so in their own words."""
    import asyncio

    from rouh import nightly_feature, owner

    t = await asyncio.to_thread(one, who, number)
    picked = await asyncio.to_thread(chosen, who, number)
    if not picked:
        raise Refused("Nothing is chosen to fix yet: tick a problem, or press Use this fix or Say how to fix it on one.")
    wave = await asyncio.to_thread(_new_wave, who, number, picked)
    try:
        if nightly_feature.hooks.start is None:
            raise RuntimeError("Rouh's runs are not ready")
        agent = await asyncio.to_thread(nightly_feature.engine, who)
        got = await nightly_feature.hooks.start(
            brief=owner.say(fix_brief(t, picked), who),
            title=f"Fix what you chose from review {t['number']}: {len(picked)} problem{'' if len(picked) == 1 else 's'}",
            preset="improve_myself", agent=agent, use=nightly_feature.USE, org_id=str(who.org_id),
            one_fields={"browser_port": nightly_feature._free_port()})
    except Exception as exc:  # noqa: BLE001 - said plainly
        log.exception("review %s: its chosen fixes could not be started", t["number"])
        why = str(exc).strip().rstrip('.') or type(exc).__name__
        await asyncio.to_thread(_wave_ended, wave, "failed", f"Its run could not be started ({why}).")
        raise Refused(f"The fixes could not be started ({why}).") from None
    n = len(picked)
    run_id = str(got.get("id") or "")
    await asyncio.to_thread(_wave_run, wave, run_id)
    return {"run_id": run_id, "count": n, "wave": wave.number,
            "said": f"Wave {wave.number} started: Rouh is fixing the {n} problem{'' if n == 1 else 's'} you chose, your "
                    "way, in one go. Nothing else from this try is touched."}


def _new_wave(who, number, picked: list[dict]):
    from django.db import IntegrityError, transaction
    from django.db.models import Max

    t = _trial(who, number)
    M = _m()
    for _ in range(5):
        n = (M.TrialWave.objects.filter(**_whose(who), trial_id=t.id).aggregate(m=Max("number"))["m"] or 0) + 1
        try:
            with transaction.atomic():
                return M.TrialWave.objects.create(
                    **_whose(who), trial_id=t.id, number=n, problems=[p["number"] for p in picked],
                    decisions={str(p["number"]): p.get("decision") or "" for p in picked}, state="running",
                    started_at=_now())
        except IntegrityError:
            continue
    raise Refused("The wave could not be written down; press it again.")


def _wave_run(wave, run_id: str) -> None:
    wave.run_id = run_id[:120]
    wave.save(update_fields=["run_id"])


def _wave_ended(wave, state: str, said: str) -> None:
    wave.state, wave.said, wave.ended_at = state, _cut(said, 2000), _now()
    wave.save(update_fields=["state", "said", "ended_at"])
