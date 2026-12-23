"""The one list of problems: where each stands, read, filtered and ordered, put on by hand, seen again, opened again, and
the owner's own confusions.

What a try found is put on it by `matching.py`; the owner's verdict and the discussion are `problem_talk.py`.
"""
from __future__ import annotations

import re

from .common import HOW_BAD, _cut, _m, _now, _number_next, _Whose, _whose, log, NotFound, Refused, screen_key
from .fix_waves import settle_waves
from .lookup import _job, _trial, shot_key
from .roster import _names, _tester, _tester_teams
from .tester_teams import team_keys

#: What the owner made of a problem, as the page says it. "" is not looked at yet.
#: Not a problem is no longer one of them (Petar, 23 November 2026): Won't fix with a reason is the one way to set
#: a problem aside, and migration 0276 turned every old one into it. A not_a_problem still met (an old row, an old
#: caller) reads as Won't fix, never as an error.
VERDICTS = {"": "Not looked at yet", "wont_fix": "Won't fix",
            "decided": "Decided how to fix it", "sent": "Sent as feedback"}
#: The verdicts that set a problem aside: it no longer fails a trial, and it is not on the open list.
SET_ASIDE = ("wont_fix", "not_a_problem")
#: The page's filter of where a problem stands.
STANDINGS = ("open", "decided", "fixed", "set_aside", "all")


def _verdict(p) -> str:
    """The verdict as it is shown: an old not_a_problem reads as wont_fix."""
    return "wont_fix" if p.verdict == "not_a_problem" else p.verdict


def _reason(p) -> str:
    """Why it won't be fixed; an old not_a_problem says so in its reason."""
    if p.verdict == "not_a_problem":
        return ("Not a problem: " + p.reason.strip()) if (p.reason or "").strip() else "Not a problem"
    return p.reason


def standing(p) -> str:
    """Where one problem stands, in one word the page filters by: fixed (its wave of fixes finished, or a passing
    trial got past it),
    set_aside (won't fix), decided (decided or sent as feedback) or open."""
    if p.status == "closed":
        return "fixed"
    if p.verdict in SET_ASIDE:
        return "set_aside"
    if p.verdict in ("decided", "sent"):
        return "decided"
    return "open"


class _Stand:
    """A problem as far as where it stands goes (`standing`): its status and verdict, and nothing else."""

    __slots__ = ("status", "verdict")

    def __init__(self, status, verdict):
        self.status, self.verdict = status, verdict


def local_numbers(who, t) -> dict:
    """Each problem of this try and its number within it, {problem id: n}: 1, 2, 3 ... by the step it was first met
    at (problems of no one step last), then the order it was found. A number once given is kept: a problem new to
    the try is numbered after its last (Petar, 22 November 2026). Existing tries were numbered by migration 0271."""
    from django.db import transaction

    M = _m()
    mine = M.TrialProblemNumber.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
    have = dict(mine.values_list("problem_id", "n"))
    first: dict = {}
    # bounded: the sightings of one try.
    for pid, step, at, sid in (M.TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
                               .values_list("problem_id", "step", "at", "id")):
        rank = (step if step else 10 ** 6, at, sid)
        if pid not in first or rank < first[pid]:
            first[pid] = rank
    if all(pid in have for pid in first):
        return have
    with transaction.atomic():
        # One at a time per try, so two readers never give two problems the same number.
        M.Trial.objects.select_for_update().filter(id=t.id).first()
        have = dict(mine.values_list("problem_id", "n"))
        n = max(have.values(), default=0)
        rows = []
        for pid in sorted(first, key=first.get):
            if pid not in have:
                n += 1
                have[pid] = n
                rows.append(M.TrialProblemNumber(org_id=t.org_id, user_id=t.user_id, trial_id=t.id, problem_id=pid, n=n))
        M.TrialProblemNumber.objects.bulk_create(rows)
    return have


def _numbers_of(who, ids) -> dict:
    """For each problem id, its numbers in the tries it was met in, the first try first: [{"trial", "n"}]."""
    M = _m()
    # bounded: the numbers of the problems given, one for each try that met them.
    rows = list(M.TrialProblemNumber.objects.filter(**_whose(who), problem_id__in=list(ids)).values_list("problem_id", "trial_id", "n"))
    tnum = dict(M.Trial.objects.filter(**_whose(who), id__in={r[1] for r in rows}).values_list("id", "number"))
    out: dict = {}
    for pid, tid, n in rows:
        if tid in tnum:
            out.setdefault(pid, []).append({"trial": tnum[tid], "n": n})
    for v in out.values():
        v.sort(key=lambda x: x["trial"])
    return out


def _note_counts(who, ids: list) -> dict:
    out: dict = {}
    if ids:
        # bounded: the notes in the discussions of the problems given.
        for pid in _m().TrialNote.objects.filter(**_whose(who), problem_id__in=ids, kind="said").values_list(
                "problem_id", flat=True):
            out[pid] = out.get(pid, 0) + 1
    return out


def _reviewed_ids(who, ids) -> set:
    """Of these problems, the ones a review the owner asked for found: those wait on the owner's choice."""
    if not ids:
        return set()
    # One query: the reviews are a subquery, never their ids read into Python and sent back (1,244 live).
    reviews = _m().Trial.objects.filter(**_whose(who), mode="review").values("id")
    # bounded: the sightings of the problems given.
    return set(_m().TrialSighting.objects.filter(**_whose(who), problem_id__in=list(ids), trial_id__in=reviews)
               .values_list("problem_id", flat=True))


def problem_brief(p, *, notes: dict | None = None, reviewed: set | None = None, waves: dict | None = None) -> dict:
    """A problem as every place that shows it shows it: where it stands, the owner's verdict, its discussion's size,
    and whether it waits on the owner's choice (found by a review they asked for, and not decided yet)."""
    if reviewed is None:
        reviewed = _reviewed_ids(_Whose(p.org_id, p.user_id), [p.id])
    return {"awaiting_choice": p.id in reviewed and p.status == "open" and not p.verdict,"number": p.number, "what": p.what, "how_bad": p.how_bad, "count": p.count, "status": p.status,
            "standing": standing(p), "verdict": _verdict(p), "verdict_name": VERDICTS.get(_verdict(p), p.verdict),
            "decision": p.decision, "reason": _reason(p), "expected": p.expected, "actual": p.actual, "fix": p.fix,
            "screen": p.screen, "screen_name": p.screen_name or p.screen or "", "source": p.source,
            "personas": p.personas or [], "notes": (notes or {}).get(p.id, 0), "feedback_id": p.feedback_id,
            "verdict_at": p.verdict_at, "fixed_by_wave": _wave_of(p, waves)}


def problem_dict(p, *, sightings: bool = True, notes: bool = False, names: dict | None = None,
                 numbers: dict | None = None, pre: dict | None = None) -> dict:
    """One problem whole. `pre` is what `problem_dicts` read once for a whole list; without it, it is read here."""
    who = _Whose(p.org_id, p.user_id)
    nums = (numbers if numbers is not None else _numbers_of(who, [p.id])).get(p.id, [])
    brief = (problem_brief(p, notes=pre["notes"], reviewed=pre["reviewed"], waves=pre["waves"]) if pre
             else problem_brief(p, notes=_note_counts(who, [p.id])))
    tt = pre["teams_of"] if pre and "teams_of" in pre else _tester_teams(who)
    out = {**brief, "numbers": nums, "home": nums[0] if nums else None,
           "persona_teams": {k: tt[k] for k in (p.personas or []) if tt.get(k)},
           "gene": p.gene, "closed_at": p.closed_at,
           "closed_by": None, "closed_note": p.closed_note, "first_at": p.first_at, "last_at": p.last_at,
           "verdict_at": p.verdict_at}
    if p.closed_by:
        if pre:
            t = pre["trials"].get(p.closed_by)
            out["closed_by"] = t.number if t is not None else None
        else:
            out["closed_by"] = _m().Trial.objects.filter(id=p.closed_by, org_id=p.org_id, user_id=p.user_id).values_list(
                "number", flat=True).first()
    if sightings:
        names = names if names is not None else _names(who)
        teams_of = tt
        if pre:
            rows = pre["sightings"].get(p.id, [])
            trials, jobs_of = pre["trials"], pre["jobs"]
            shots = {(r.trial_id, r.step): (r.trial_id, r.step) in pre["shots"] for r in rows
                     if r.trial_id and r.step is not None}
        else:
            rows = list(_m().TrialSighting.objects.filter(problem_id=p.id, org_id=p.org_id, user_id=p.user_id)
                        .order_by("-at")[:40])
            trials = {t.id: t for t in _m().Trial.objects.filter(id__in={r.trial_id for r in rows if r.trial_id},
                                                                  org_id=p.org_id, user_id=p.user_id)}
            jobs_of = {j.id: j for j in _m().TrialJob.objects.filter(
                id__in={t.job_id for t in trials.values() if t.job_id}, org_id=p.org_id, user_id=p.user_id)}
            shots = {}
            for r in rows:
                if r.trial_id and r.step is not None:
                    shots[(r.trial_id, r.step)] = _m().TrialStep.objects.filter(
                        trial_id=r.trial_id, n=r.step, org_id=p.org_id, user_id=p.user_id).exclude(shot="").exists()
        out["sightings"] = []
        for r in rows:
            t = trials.get(r.trial_id)
            j = jobs_of.get(t.job_id) if t is not None and t.job_id else None
            out["sightings"].append({
                "quote": r.quote, "how_bad": r.how_bad, "source": r.source, "persona": r.persona,
                "persona_name": names.get(r.persona) or r.persona.title(), "trial": t.number if t else None,
                "team_name": teams_of.get(r.persona, "") if r.persona else "",
                "trial_key": shot_key(t) if t else None,
                "round": t.round if t else None, "mode": (t.mode or "auto") if t else "", "job": j.number if j else None,
                "job_name": j.name if j else "",
                "step": r.step, "shot": bool(shots.get((r.trial_id, r.step))), "chat": r.chat, "at": r.at})
        out["jobs"] = sorted({(s["job"], s["job_name"]) for s in out["sightings"] if s["job"]})
        out["jobs"] = [{"number": n, "name": name} for n, name in out["jobs"]]
    if notes:
        # bounded: one problem's own discussion.
        out["thread"] = [{"who": n.who, "kind": n.kind, "text": n.text, "at": n.at}
                         for n in _m().TrialNote.objects.filter(problem_id=p.id, org_id=p.org_id, user_id=p.user_id)
                         .order_by("at", "id")]
    return out


def _wave_of(p, waves: dict | None = None) -> dict | None:
    """The wave that fixed a problem, as the page says it on the green tick's hover: its try, its number, and when.
    `waves` is {id: (wave, its try's number)}, read once for a whole list."""
    if not p.closed_wave or p.status != "closed":
        return None
    if waves is not None:
        w, t = waves.get(p.closed_wave) or (None, None)
        if w is None:
            return None
        return {"trial": t, "number": w.number,
                "at": w.ended_at or p.closed_at or w.started_at}
    w = _m().TrialWave.objects.filter(id=p.closed_wave, org_id=p.org_id, user_id=p.user_id).first()
    if w is None:
        return None
    t = _m().Trial.objects.filter(id=w.trial_id, org_id=p.org_id, user_id=p.user_id).values_list("number", flat=True).first()
    return {"trial": t, "number": w.number, "at": w.ended_at or p.closed_at or w.started_at}


def _rank(p) -> tuple:
    order = {"open": 0, "decided": 1, "set_aside": 2, "fixed": 3}
    return (order.get(standing(p), 9), HOW_BAD.index(p.how_bad) if p.how_bad in HOW_BAD else 9, -p.count, -p.last_at)


#: Where a problem stands, as `standing` says it, for the database to filter and order by.
_DECIDED = ("decided", "sent")


def _standing_q(status: str):
    from django.db.models import Q

    if status == "fixed":
        return Q(status="closed")
    if status == "set_aside":
        return ~Q(status="closed") & Q(verdict__in=SET_ASIDE)
    if status == "decided":
        return ~Q(status="closed") & Q(verdict__in=_DECIDED)
    return ~Q(status="closed") & ~Q(verdict__in=SET_ASIDE + _DECIDED)


def _seen_again():
    """Decided or sent, and hit again by a later try's sighting: the fix did not hold (the page's `seenAgain`)."""
    from django.db.models import Exists, OuterRef

    later = _m().TrialSighting.objects.filter(org_id=OuterRef("org_id"), user_id=OuterRef("user_id"),
                                              problem_id=OuterRef("id"), at__gt=OuterRef("verdict_at"))
    return Exists(later)


def _awaiting_q(who):
    """Found by a review the owner asked for, and not decided yet: waiting on their choice (`problem_brief`)."""
    from django.db.models import Exists, OuterRef, Q

    reviews = _m().Trial.objects.filter(**_whose(who), mode="review").values("id")
    seen = _m().TrialSighting.objects.filter(org_id=OuterRef("org_id"), user_id=OuterRef("user_id"),
                                             problem_id=OuterRef("id"), trial_id__in=reviews)
    return Q(status="open") & Q(verdict="") & Exists(seen)


def problem_query(who, *, status: str = "", source: str = "", persona_id: str = "", screen: str | None = None,
                  since: float | None = None, job: int | None = None, trial: int | None = None, team: str = "",
                  bad: str = "", again: bool | None = None):
    """The problems a list asks for, as a query the database answers: never every problem read into Python to be
    filtered there (23 thousand open, live, 20 December 2026). `status` is where they stand (open, decided, fixed,
    set_aside, awaiting, all; closed is fixed); `again` keeps only the decided ones seen again after (True) or the
    others (False); `screen` None is every screen, "" the ones on no screen."""
    from django.db.models import Q

    status = "fixed" if status == "closed" else status
    M = _m()
    q = M.TrialProblem.objects.filter(**_whose(who))
    if source in ("persona", "owner"):
        q = q.filter(source=source)
    if screen is not None:
        q = q.filter(screen=screen)
    if bad in HOW_BAD:
        q = q.filter(how_bad=bad)
    if job or trial:
        tries = (M.Trial.objects.filter(**_whose(who), job_id=_job(who, job).id).values("id")
                 if job else [_trial(who, trial).id])
        q = q.filter(id__in=M.TrialSighting.objects.filter(**_whose(who), trial_id__in=tries).values("problem_id"))
    if status in ("open", "decided", "fixed", "set_aside"):
        q = q.filter(_standing_q(status))
    elif status == "awaiting":
        q = q.filter(_awaiting_q(who))
    if again is not None:
        q = q.filter(_standing_q("decided")).annotate(_again=_seen_again()).filter(_again=bool(again))
    if persona_id:
        q = q.filter(personas__contains=[_tester(who, persona_id).key])
    if team:
        crew = team_keys(who, team)
        any_of = Q(pk__in=[])
        for k in crew:
            any_of |= Q(personas__contains=[k])
        q = q.filter(any_of)
    if since:
        q = q.filter(last_at__gte=since)
    return q


def _ranked(q):
    """Open first, then decided, set aside and fixed; within each the worst, then the most seen, then the newest
    (`_rank`), ordered by the database."""
    from django.db.models import Case, IntegerField, Value, When

    stand = Case(When(status="closed", then=Value(3)), When(verdict__in=SET_ASIDE, then=Value(2)),
                 When(verdict__in=_DECIDED, then=Value(1)), default=Value(0), output_field=IntegerField())
    bad = Case(*[When(how_bad=b, then=Value(i)) for i, b in enumerate(HOW_BAD)], default=Value(9),
               output_field=IntegerField())
    return q.annotate(_stand=stand, _bad=bad).order_by("_stand", "_bad", "-count", "-last_at", "-number")


def problems(who, *, status: str = "", source: str = "", persona_id: str = "", screen: str = "",
             since: float | None = None, job: int | None = None, trial: int | None = None, team: str = "",
             limit: int | None = None, offset: int = 0) -> list[dict]:
    """The list: open first, then decided, set aside and fixed; within each the worst and the most seen first.
    `status` is where they stand (open, decided, fixed, set_aside, all; closed is fixed). With `limit`, only that
    many from `offset`; the page always asks for a page of them (`problems_page`)."""
    settle_waves(who)
    q = _ranked(problem_query(who, status=status, source=source, persona_id=persona_id, screen=screen or None,
                              since=since, job=job, trial=trial, team=team))
    offset = max(0, int(offset or 0))
    rows = list(q[offset:offset + int(limit)] if limit else q[offset:] if offset else q)
    return problem_dicts(who, rows)


def problem_dicts(who, rows: list) -> list[dict]:
    """`problem_dict` for many problems at once, the same dicts, read in a handful of queries for the whole list
    rather than about ten for each problem: the Testing page's list of 900 problems took 3,500 queries, 2 s on an
    idle server and 30 s and more beside a chat turn, since every query hands Python's lock away (1 December 2026)."""
    if not rows:
        return []
    M, W = _m(), _whose(who)
    ids = [p.id for p in rows]
    names = _names(who)
    teams_of = _tester_teams(who)
    numbers = _numbers_of(who, ids)
    notes = _note_counts(who, ids)
    reviewed = _reviewed_ids(who, ids)
    sights: dict = {}
    # bounded: the sightings of the problems given, a page of the list.
    for r in M.TrialSighting.objects.filter(**W, problem_id__in=ids).order_by("-at"):
        got = sights.setdefault(r.problem_id, [])
        if len(got) < 40:
            got.append(r)
    trial_ids = {r.trial_id for v in sights.values() for r in v if r.trial_id} | {p.closed_by for p in rows if p.closed_by}
    wave_ids = {p.closed_wave for p in rows if p.closed_wave and p.status == "closed"}
    waves = {w.id: w for w in M.TrialWave.objects.filter(**W, id__in=wave_ids)} if wave_ids else {}
    trial_ids |= {w.trial_id for w in waves.values()}
    trials_by = {t.id: t for t in M.Trial.objects.filter(**W, id__in=trial_ids).only(
        "id", "number", "round", "mode", "job_id")} if trial_ids else {}
    job_ids = {t.job_id for t in trials_by.values() if t.job_id}
    jobs_of = {j.id: j for j in M.TrialJob.objects.filter(**W, id__in=job_ids).only("id", "number", "name")} if job_ids else {}
    shot_trials = {r.trial_id for v in sights.values() for r in v if r.trial_id and r.step is not None}
    # bounded: the steps of the tries that met the problems given.
    shots = set(M.TrialStep.objects.filter(**W, trial_id__in=shot_trials).exclude(shot="").values_list(
        "trial_id", "n")) if shot_trials else set()
    waves = {i: (w, trials_by[w.trial_id].number if w.trial_id in trials_by else None) for i, w in waves.items()}
    pre = {"notes": notes, "reviewed": reviewed, "sightings": sights, "trials": trials_by, "jobs": jobs_of,
           "shots": shots, "waves": waves, "teams_of": teams_of}
    return [problem_dict(p, names=names, numbers=numbers, pre=pre) for p in rows]


def _problem(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no problem {number}.") from None
    p = _m().TrialProblem.objects.filter(**_whose(who), number=n).first()
    if p is None:
        raise NotFound(f"There is no problem {n}.")
    return p


def problem(who, number) -> dict:
    return problem_dict(_problem(who, number), notes=True)


def _new_problem(who, *, what: str, screen: str, screen_name: str, how_bad: str, source: str, personas: list,
                 gene: str = "", now: float | None = None, expected: str = "", actual: str = "", fix: str = ""):
    from django.db import IntegrityError, transaction

    M = _m()
    now = now or _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialProblem.objects.create(
                    **_whose(who), number=_number_next(M.TrialProblem, who), screen=screen, screen_name=screen_name,
                    what=what, how_bad=how_bad, source=source, personas=personas, gene=gene, count=1,
                    first_at=now, last_at=now, expected=_cut(expected, 600), actual=_cut(actual, 600),
                    fix=_cut(fix, 800))
        except IntegrityError:
            continue
    raise Refused("The problem could not be numbered just now; try again.")


def _source_of(who, source: str, persona_id: str) -> tuple[str, str]:
    """"owner" (the owner's own words) or "persona" with the tester's key."""
    source = str(source or "").strip().lower()
    if source in ("", "owner", "petar", "me", "you", "person") and not persona_id:
        return "owner", ""
    return "persona", _tester(who, persona_id or source).key


def record(who, *, what: str, quote: str = "", screen: str = "", screen_name: str = "", how_bad: str = "confused",
           source: str = "owner", persona_id: str = "", gene: str = "", chat: str = "") -> dict:
    """A problem put on the list by hand: one of the owner's confusions, or one a tester hit outside a trial.
    An open problem with the same words on the same screen is seen again instead of written twice."""
    what = _cut(what, 300)
    if not what:
        raise Refused("Say what the problem is, in one short line.")
    bad = str(how_bad or "confused").lower().strip()
    bad = bad if bad in HOW_BAD else "confused"
    src, pid = _source_of(who, source, persona_id)
    key = screen_key(screen) if screen else ""
    name = _cut(screen_name, 200) or (screen_name_of_key(key) if key else "")
    row = (_m().TrialProblem.objects.filter(**_whose(who), status="open", screen=key, what__iexact=what).first())
    if row is not None:
        return sighting(who, row.number, quote=quote or what, how_bad=bad, source=src, persona_id=pid, chat=chat)
    now = _now()
    row = _new_problem(who, what=what, screen=key, screen_name=name, how_bad=bad, source=src,
                       personas=[pid] if pid else [], gene=_cut(gene, 80), now=now)
    _m().TrialSighting.objects.create(**_whose(who), problem_id=row.id, quote=_cut(quote or what, 1200), how_bad=bad,
                                      source=src, persona=pid, chat=_cut(chat, 120), at=now)
    return problem_dict(row)


def screen_name_of_key(key: str) -> str:
    """A name for a screen known only by its address: the last words of it."""
    parts = [p for p in key.split("/") if p and p != "#"]
    return " ".join(parts[-2:]).replace("-", " ").capitalize() if parts else "Rouh's first screen"


def sighting(who, number, *, quote: str, how_bad: str = "", source: str = "owner", persona_id: str = "",
             trial: int | None = None, step: int | None = None, chat: str = "") -> dict:
    """One more time a problem on the list was seen: its count goes up and the words are kept with it."""
    p = _problem(who, number)
    quote = _cut(quote, 1200)
    if not quote:
        raise Refused("Say what was said or seen, in the words it was said in.")
    bad = str(how_bad or p.how_bad).lower().strip()
    bad = bad if bad in HOW_BAD else p.how_bad
    src, pid = _source_of(who, source, persona_id)
    trial_id = _trial(who, trial).id if trial else None
    now = _now()
    p.count += 1
    p.last_at = now
    p.how_bad = _worse(p.how_bad, bad)
    if pid and pid not in (p.personas or []):
        p.personas = list(p.personas or []) + [pid]
    p.save(update_fields=["count", "last_at", "how_bad", "personas"])
    _m().TrialSighting.objects.create(**_whose(who), problem_id=p.id, trial_id=trial_id,
                                      step=int(step) if step is not None and trial_id else None, quote=quote,
                                      how_bad=bad, source=src, persona=pid, chat=_cut(chat, 120), at=now)
    return problem_dict(p)


def reopen(who, number, *, note: str = "") -> dict:
    """A closed problem back on the open list, when it turns out not to be fixed. Closing is never by hand:
    only a passing trial that visits its screen closes one."""
    p = _problem(who, number)
    if p.status != "open":
        p.status, p.closed_at, p.closed_by, p.closed_wave = "open", None, None, None
        p.closed_note = _cut(f"Opened again: {note}" if note else "Opened again.", 400)
        p.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
    return problem_dict(p)


def screens(who) -> list[dict]:
    """Every screen a problem is on, for the page's filter."""
    seen: dict[str, str] = {}
    # bounded: not by a slice: two short fields of every problem; no page and no tool reads it today.
    for key, name in _m().TrialProblem.objects.filter(**_whose(who)).values_list("screen", "screen_name"):
        if key not in seen or (name and not seen[key]):
            seen[key] = name or key
    # The owner's words in a chat have no screen: they are found by who said them, not by where.
    return [{"key": k, "name": v or "Somewhere in Rouh"} for k, v in sorted(seen.items(), key=lambda kv: kv[1]) if k]


def _worse(a: str, b: str) -> str:
    return min(a, b, key=lambda x: HOW_BAD.index(x) if x in HOW_BAD else 9)


#: What saying something in Rouh is confusing looks like, in English or Bulgarian.
_CONFUSED = re.compile(
    r"\b(?:(?:this|that|it)(?:'s| is| was)? (?:so |very |really |too )?(?:confusing|unclear|hard to (?:read|follow|understand))"
    r"|(?:i )?(?:still )?(?:don'?t|do not|didn'?t|did not|can'?t|cannot) (?:understand|follow|get) (?:this|that|it|what)"
    r"|makes no sense|what does (?:this|that) (?:mean|button do)|i(?:'m| am) (?:lost|confused))\b"
    r"|не разбирам|объркващо|неясно", re.I)


def owner_said(who, text: str, *, chat: str = "", screen: str = "", screen_name: str = "") -> list[int]:
    """Put the owner's own confusion on the list: a term they ask the meaning of (`plain_words.asked_terms`,
    the same reading that keeps the terms they asked about), or saying something in Rouh is confusing.
    The numbers of the problems written to, or none. Never raises."""
    try:
        from rouh import plain_words

        text = str(text or "").strip()
        if who is None or not text or len(text) > 1500:
            return []
        found: list[tuple[str, str]] = []
        for term in plain_words.asked_terms(text):
            found.append((f"What “{term}” means", "confused"))
        if not found and _CONFUSED.search(text):
            # Said of the screen in front of them, or of an answer: the words are kept as the sighting,
            # and the title says what happened, so it reads on its own.
            found.append(((f"Found {screen_name} confusing" if screen_name else "Found an answer in a chat confusing"),
                          "confused"))
        if not found:
            return []
        M = _m()
        out = []
        now = _now()
        for what, bad in found:
            row = (M.TrialProblem.objects.filter(**_whose(who), source="owner", status="open", screen=screen or "")
                   .filter(what__iexact=what).first())
            if row is None:
                row = M.TrialProblem.objects.create(
                    **_whose(who), number=_number_next(M.TrialProblem, who), screen=screen or "",
                    screen_name=_cut(screen_name, 200) or ("A word Rouh used" if what.startswith("What “") else "A chat with Rouh"),
                    what=what, how_bad=bad, source="owner", personas=[], count=1, first_at=now, last_at=now)
            else:
                row.count += 1
                row.last_at = now
                row.save(update_fields=["count", "last_at"])
            M.TrialSighting.objects.create(**_whose(who), problem_id=row.id, quote=_cut(text, 1200), how_bad=bad,
                                           source="owner", chat=_cut(chat, 120), at=now)
            out.append(row.number)
        return out
    except Exception:  # noqa: BLE001 - noting a confusion is never worth a turn
        log.exception("the owner's confusion could not be put on the list")
        return []
