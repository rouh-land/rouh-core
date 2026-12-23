"""A try as it is shown, alone or in a list, and everything a page of them stands on, read once."""
from __future__ import annotations

from pathlib import Path

from .common import (DEVICE_NAMES, HOW_BAD, MODE_NAMES, _m, _Whose, _whose, device_of, outside_url, screen_name,
                     shots_dir)
from .fix_waves import settle_waves, waves
from .lookup import _job, _request_row, _trial, request_title, shot_key
from .problem_list import SET_ASIDE, _note_counts, _reviewed_ids, _Stand, local_numbers, problem_brief, standing
from .roster import _names, _tester, _tester_rows_light, _tester_teams
from .tester_prompt import BLIND
from .tester_teams import team_keys

#: How many of a tester's or a journey's tries one reading gives; the page asks for the next ones when wanted.
TRIES_PAGE = 30


class _Read:
    """Everything one reading of the Trials page stands on, each read once (`GET /api/trials`, `shell`).

    20 December 2026: that reading took 42.7 s live, 17.5 s of it in 264 queries, because the jobs, the job list, the
    counts and the forty newest tries each read the tries, the journeys, the sightings and the problems again, and each
    of the forty tries read its own job, request, sightings, problems and first try one query at a time: a sightings
    query by try is a whole scan of the table, which has no index by try. Behind a busy chat turn every query waits for
    Python's lock, so the fewer the better: here the whole of it is about a dozen, whatever the counts. Only the two
    fields of a problem that say where it stands are read, never its long words."""

    #: What the jobs and the job list read of a try: never its ending, its screens or its words.
    TRY_FIELDS = ("id", "org_id", "user_id", "number", "persona", "state", "round", "managed", "mode", "job_id",
                  "created_at", "device", "void_at")

    def __init__(self, who):
        from django.db import connection

        settle_waves(who)
        M, w = _m(), _whose(who)
        # bounded: not by a slice: a few short fields of every try, read only for the tools' list of journeys, never by a page.
        self.tries = list(M.Trial.objects.filter(**w).order_by("created_at", "number").only(*self.TRY_FIELDS))
        # bounded: not by a slice: every journey, for the same list.
        self.journeys = list(M.TrialJob.objects.filter(**w).order_by("number"))
        # bounded: not by a slice: every job, for the same list.
        self.requests = {r.id: r for r in M.TrialRequest.objects.filter(**w)}
        sightings, problems = M.TrialSighting._meta.db_table, M.TrialProblem._meta.db_table
        with connection.cursor() as cur:
            # For each try, the different problems it found that are still on the list, with the ones that are not
            # plain open by where they stand: one row a try, added up by the database, rather than every sighting
            # (48 thousand live) and every problem (27 thousand) read into Python one row at a time.
            cur.execute(
                "SELECT s.trial_id, array_agg(DISTINCT s.problem_id), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status = 'closed'), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status <> 'closed' AND p.verdict = ANY(%s)), "
                "array_agg(DISTINCT s.problem_id) FILTER (WHERE p.status <> 'closed' AND p.verdict IN ('decided', 'sent')) "
                f"FROM {sightings} s JOIN {problems} p ON p.id = s.problem_id AND p.org_id = s.org_id "
                "AND p.user_id = s.user_id WHERE s.org_id = %s AND s.user_id = %s AND s.trial_id IS NOT NULL "
                "GROUP BY s.trial_id", [list(SET_ASIDE), w["org_id"], w["user_id"]])
            self.found, settled = {}, _Standings()
            for tid, ids, fixed, aside, decided in cur.fetchall():
                self.found[tid] = set(ids)
                for got, stand in ((fixed, _Standings.FIXED), (aside, _Standings.ASIDE), (decided, _Standings.DECIDED)):
                    for pid in got or ():
                        settled[pid] = stand
            # Every problem a try found is on the list (the join above), and one not settled is open.
            self.problems = settled
            # Where every problem stands, counted by the database.
            cur.execute(f"SELECT status, verdict, count(*) FROM {problems} WHERE org_id = %s AND user_id = %s "
                        "GROUP BY status, verdict", [w["org_id"], w["user_id"]])
            self.by = {k: 0 for k in ("open", "decided", "fixed", "set_aside")}
            for st, v, n in cur.fetchall():
                self.by[standing(_Stand(st, v))] += n
        # The testers (the removed ones too, so an old try still says who did it) and the teams, once, for the
        # tries' names and teams here and for `testers_page`.
        self.testers = _tester_rows_light(who)
        # bounded: the person's teams, a handful.
        self.teams = list(M.TrialTeam.objects.filter(**w).order_by("created_at", "id"))
        team_names = {t.key: t.name for t in self.teams}
        self.names, self.teams_of = {}, {}
        for r in self.testers:
            self.names[r.key] = (r.name.split() or [r.key])[0]
            if r.team and r.team in team_names:
                self.teams_of[r.key] = team_names[r.team]
        self.journey = {j.id: j for j in self.journeys}
        self.journey_names: dict = {}
        for j in self.journeys:
            if j.request_id:
                self.journey_names.setdefault(j.request_id, []).append(j.name)
        self.number_of = {t.id: t.number for t in self.tries}


class _Few:
    """What `trial_dict` reads beside a try, for a short list of tries (a tester's, a journey's, the newest), each
    read once for all of them: the same attributes as `_Read`, for these tries only. Without it each try in a list
    read its own journey, job, sightings, problems and first try (a tester's 100 tries: 941 queries, 1.3 s)."""

    def __init__(self, who, tries: list):
        M, w = _m(), _whose(who)
        ids = [t.id for t in tries]
        self.testers = _tester_rows_light(who)
        # bounded: the person's teams, a handful.
        team_names = {t.key: t.name for t in M.TrialTeam.objects.filter(**w)}
        self.names, self.teams_of = {}, {}
        for r in self.testers:
            self.names[r.key] = (r.name.split() or [r.key])[0]
            if r.team and r.team in team_names:
                self.teams_of[r.key] = team_names[r.team]
        self.journey = {j.id: j for j in M.TrialJob.objects.filter(**w, id__in={t.job_id for t in tries if t.job_id})}
        rids = {j.request_id for j in self.journey.values() if j.request_id}
        self.requests = {r.id: r for r in M.TrialRequest.objects.filter(**w, id__in=rids)} if rids else {}
        self.journey_names: dict = {}
        if rids:
            # bounded: the journeys of the jobs on screen.
            for rid, name in (M.TrialJob.objects.filter(**w, request_id__in=rids).order_by("number")
                              .values_list("request_id", "name")):
                self.journey_names.setdefault(rid, []).append(name)
        # bounded: the sightings of the tries on screen.
        seen = list(M.TrialSighting.objects.filter(**w, trial_id__in=ids).values_list("trial_id", "problem_id")
                    .distinct()) if ids else []
        self.problems = {pid: _Stand(st, v) for pid, st, v in M.TrialProblem.objects.filter(
            **w, id__in={pid for _, pid in seen}).values_list("id", "status", "verdict")} if seen else {}
        self.found: dict = {}
        for tid, pid in seen:
            if pid in self.problems:
                self.found.setdefault(tid, set()).add(pid)
        firsts = {t.first_id for t in tries if t.first_id}
        self.number_of = dict(M.Trial.objects.filter(**w, id__in=firsts).values_list("id", "number")) if firsts else {}


class _Standings(dict):
    """{problem id: where it stands} for the problems a try found: the ones read, and open for every other one."""

    OPEN, FIXED, ASIDE, DECIDED = _Stand("open", ""), _Stand("closed", ""), _Stand("open", "wont_fix"), _Stand("open", "decided")

    def __missing__(self, key):
        return self.OPEN

    def __contains__(self, key):
        return True


def trial_dict(t, *, steps: bool = False, names: dict | None = None, teams_of: dict | None = None,
               pre: _Read | None = None) -> dict:
    """One try. With `pre` (`_Read`) everything beside the try's own row is taken from it, with no query."""
    who = _Whose(t.org_id, t.user_id)
    if pre is not None:
        names, teams_of = pre.names, pre.teams_of
    names = names if names is not None else _names(who)
    out = {"number": t.number, "persona": t.persona, "persona_name": names.get(t.persona) or t.persona.title(),
           "team_name": (teams_of if teams_of is not None else _tester_teams(who)).get(t.persona, ""),
           "goal": t.goal, "subject": t.subject or t.page or "", "gene": t.gene, "page": t.page,
           "round": t.round, "first": None, "state": t.state, "passed": t.state == "passed",
           "managed": t.managed, "nearly_gave_up": t.nearly_gave_up, "ending": t.ending, "steps": t.steps,
           "seconds": round(t.seconds or 0), "problems": t.problems, "why": t.why, "by": t.by, "run_id": t.run_id,
           "model": t.model, "created_at": t.created_at, "started_at": t.started_at, "ended_at": t.ended_at,
           "job": None, "job_name": "", "mode": t.mode or "auto",
           "mode_name": MODE_NAMES.get(t.mode or "auto", t.mode),
           "device": device_of(getattr(t, "device", "")), "device_name": DEVICE_NAMES[device_of(getattr(t, "device", ""))],
           "outside": bool(outside_url(t.page)), "key": shot_key(t),
           # Not counted (Petar, 8 December 2026): kept, but left out of its journey's counts and result.
           "void": ({"at": t.void_at, "why": t.void_why, "by": t.void_by}
                    if getattr(t, "void_at", None) else None)}
    if t.job_id:
        if pre is not None:
            j = pre.journey.get(t.job_id)
        else:
            j = _m().TrialJob.objects.filter(id=t.job_id, org_id=t.org_id, user_id=t.user_id).first()
        if j is not None:
            out["job"], out["job_name"] = j.number, j.name
            if pre is not None:
                r = pre.requests.get(j.request_id) if j.request_id else None
                title = request_title(r, pre.journey_names.get(r.id, [])) if r is not None else ""
            else:
                r = _request_row(j)
                title = request_title(r) if r is not None else ""
            out["request"] = {"number": r.number, "title": title} if r is not None else None
    # How many of the problems it found are still not fixed, so a try says it without opening it.
    if pre is not None:
        rows = [pre.problems[i] for i in pre.found.get(t.id, ()) if i in pre.problems]
    else:
        # bounded: the sightings of one try.
        ids = set(_m().TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id)
                  .values_list("problem_id", flat=True))
        rows = list(_m().TrialProblem.objects.filter(id__in=ids, org_id=t.org_id, user_id=t.user_id)) if ids else []
    out["open"] = sum(1 for p in rows if standing(p) in ("open", "decided"))
    # How many different problems it found, the same unit as "open": `problems` is what the try wrote
    # down, where one problem can be counted twice (the Trials pages, 7 November 2026).
    out["found_n"] = len(rows)
    # One count of problems wherever a try is read, the page's: the different problems it found. What the tester
    # said, with one problem told twice, is kept as "problems_said" (Petar, 2 December 2026: Helia's 479 said 106
    # problems on its page and 139 to Rouh).
    out["problems_said"] = t.problems
    if rows or t.state not in ("queued", "running"):
        out["problems"] = len(rows)
    if t.first_id and pre is not None:
        out["first"] = pre.number_of.get(t.first_id)
    elif t.first_id:
        out["first"] = _m().Trial.objects.filter(id=t.first_id, org_id=t.org_id, user_id=t.user_id).values_list(
            "number", flat=True).first()
    if steps:
        walk = _m().TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("n")
        out["walk"] = [{"n": s.n, "at": s.at, "url": s.url, "screen": s.screen, "title": screen_name(s.title, s.screen),
                        "name": s.name,
                        # Said only for a blind try: elsewhere it can be a password typed at a sign-in.
                        **({"typed": (s.action or {}).get("text") or ""} if str(t.goal or "").startswith(BLIND) else {}),
                        "shot": bool(s.shot), "see": s.see, "think": s.think, "does": s.does,
                        "model": s.model, "refused": s.refused or [], "refusals": s.refusals or [],
                        "answers": s.answers or None, "found": s.found or []} for s in walk]
        # bounded: the sightings of one try.
        seen = list(_m().TrialSighting.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("at"))
        probs = {p.id: p for p in rows}
        notes = _note_counts(who, list(probs))
        # Which of them wait on the owner's choice, read once for the whole try: asked for each problem, the longest
        # try's page made 367 queries of it and took 2.4 s (20 December 2026).
        reviewed = _reviewed_ids(who, list(probs))
        local = local_numbers(who, t)
        out["found"] = [{**problem_brief(probs[s.problem_id], notes=notes, reviewed=reviewed), "local": local.get(s.problem_id),
                         "step": s.step, "quote": s.quote,
                         "how_bad": s.how_bad, "worst": probs[s.problem_id].how_bad}
                        for s in seen if s.problem_id in probs]
        out["found"].sort(key=lambda f: (HOW_BAD.index(f["how_bad"]) if f["how_bad"] in HOW_BAD else 9, f["step"] or 0))
        closed = _m().TrialProblem.objects.filter(closed_by=t.id, org_id=t.org_id, user_id=t.user_id)
        out["closed"] = [{"number": p.number, "what": p.what} for p in closed]
        # The waves of fixes from this try, newest last, and for each problem the newest wave it is in.
        out["waves"] = waves(who, t)
        latest: dict = {}
        for w in out["waves"]:
            for n in w["problems"]:
                latest[n] = w
        for f in out["found"]:
            w = latest.get(f["number"])
            f["wave"] = ({"number": w["number"], "state": w["state"], "started_at": w["started_at"],
                          "ended_at": w["ended_at"]} if w else None)
    return out


def listing(who, *, persona_id: str = "", since: float | None = None, limit: int = 200, job: int | None = None,
            team: str = "", pre: _Read | None = None) -> list[dict]:
    if pre is not None and not (persona_id or team or since or job):
        # The newest tries whole but for the screens each one went through, which a try in a list never shows.
        return [trial_dict(t, pre=pre) for t in
                _m().Trial.objects.filter(**_whose(who)).defer("screens").order_by("-created_at", "-number")[:limit]]
    settle_waves(who)
    q = _m().Trial.objects.filter(**_whose(who))
    if persona_id:
        q = q.filter(persona=_tester(who, persona_id).key)
    if team:
        q = q.filter(persona__in=team_keys(who, team))
    if since:
        q = q.filter(created_at__gte=since)
    if job:
        q = q.filter(job_id=_job(who, job).id)
    rows = list(q.defer("screens").order_by("-created_at", "-number")[:limit])
    few = _Few(who, rows)
    return [trial_dict(t, pre=few) for t in rows]


def one(who, number) -> dict:
    settle_waves(who)
    return trial_dict(_trial(who, number), steps=True)


def shot_path(who, number, step: int, *, key: str | None = None) -> Path | None:
    """One step's screenshot. With `key`, only when it is that try's own key (`trial_dict`'s "key")."""
    t = _trial(who, number)
    if key is not None and str(key) != shot_key(t):
        return None
    s = _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who), n=int(step)).first()
    if s is None or not s.shot:
        return None
    path = shots_dir(who, t.id) / s.shot
    return path if path.is_file() else None


def counts(who, *, pre: _Read | None = None) -> dict:
    if pre is not None:
        by = dict(pre.by)
        return {"trials": len(pre.tries), "jobs": len(pre.journeys), "open": by["open"] + by["decided"],
                "closed": by["fixed"], **{"by": by}}
    settle_waves(who)
    # Only the two fields where a problem stands is read from (`standing`): the whole rows cost the page's list
    # a second reading of every problem.
    # bounded: not by a slice: two short fields of every problem; no page reads it (theirs is `reading.counts`).
    rows = list(_m().TrialProblem.objects.filter(**_whose(who)).only("id", "status", "verdict"))
    by = {k: 0 for k in ("open", "decided", "fixed", "set_aside")}
    for p in rows:
        by[standing(p)] += 1
    return {"trials": _m().Trial.objects.filter(**_whose(who)).count(), "jobs": _m().TrialJob.objects.filter(
        **_whose(who)).count(), "open": by["open"] + by["decided"], "closed": by["fixed"], **{"by": by}}
