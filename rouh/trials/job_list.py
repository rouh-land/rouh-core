"""Jobs and their journeys: found, made, shown, summed up, changed and merged.

A job (`TrialRequest`) is one request of the person's, a journey (`TrialJob`) one goal a tester is asked to reach, and
an attempt (`Trial`) one tester going through it.
"""
from __future__ import annotations

from .common import DEVICE_NAMES, _cut, _m, _now, _number_next, _whose, device_of, NotFound, page_of, Refused
from .lookup import _job, _number, _request_row, request_title
from .problem_list import _Stand, standing
from .roster import _names, _tester, _tester_teams
from .tester_teams import team_keys
from .tries import TRIES_PAGE, _Few, _Read, trial_dict


# --- jobs ----------------------------------------------------------------------------------------
#
# Petar: "I want a list of jobs. Each job will have multiple tries and has to say who did it, but only
# when I click on the job." A job is what is being tested; a try is one tester's go at it.


def _job_problems(who, job_ids: list) -> dict:
    """For each job: the ids of the problems its tries found."""
    M = _m()
    # bounded: the tries of the journeys given; its one caller gives one journey.
    trial_job = dict(M.Trial.objects.filter(**_whose(who), job_id__in=job_ids, void_at__isnull=True)
                     .values_list("id", "job_id"))
    out: dict = {}
    # bounded: the sightings of those tries.
    for tid, pid in M.TrialSighting.objects.filter(**_whose(who), trial_id__in=list(trial_job)).values_list(
            "trial_id", "problem_id"):
        out.setdefault(trial_job[tid], set()).add(pid)
    return out


def job_dict(j, *, tries: list | None = None, latest=None, count: int = 0, problems: list | None = None,
             request=None, request_names: list | None = None) -> dict:
    """A journey (`TrialJob`): its goal, its attempts' count and newest result, and the job it belongs to."""
    probs = problems or []
    r = _request_row(j) if request is None else (request or None)
    out = {"number": j.number, "name": j.name, "goal": j.goal, "covers": j.covers, "page": j.page, "gene": j.gene,
           "request": {"number": r.number, "title": request_title(r, request_names)} if r is not None else None,
           "created_at": j.created_at, "updated_at": j.updated_at, "tries_count": count,
           "open": sum(1 for p in probs if standing(p) in ("open", "decided")),
           "found": len(probs), "latest": None, "last_at": None}
    if latest is not None:
        out["latest"] = {"number": latest.number, "state": latest.state, "round": latest.round,
                         "managed": latest.managed, "mode": latest.mode or "auto"}
        out["last_at"] = latest.created_at
    if tries is not None:
        out["tries"] = tries
    return out


def jobs(who, *, tester: str = "", result: str = "", team: str = "", pre: _Read | None = None) -> list[dict]:
    """Every job, the one tried most lately first, with its latest result, its tries and its open problems.
    Who tried each is not said here: only once a job is opened. Everything is read once (`_Read`), or taken from `pre`."""
    pre = pre or _Read(who)
    rows = pre.journeys
    trials = [t for t in pre.tries if t.job_id in pre.journey]
    by_job: dict = {}
    for t in trials:
        by_job.setdefault(t.job_id, []).append(t)
    # As `_job_problems`: for each job, the problems its counted tries found.
    pids: dict = {}
    for t in trials:
        if not t.void_at and t.id in pre.found:
            pids.setdefault(t.job_id, set()).update(pre.found[t.id])
    probs = pre.problems
    key = _tester(who, tester).key if tester else ""
    crew = set(team_keys(who, team)) if team else set()
    teams_of, names, reqs = pre.teams_of, pre.names, pre.requests
    # A job with no title of its own is named from its journeys: all of them are in `rows` already.
    journeys_of = pre.journey_names
    found_n = {tid: len(ids) for tid, ids in pre.found.items()}
    out = []
    for j in rows:
        mine = by_job.get(j.id, [])
        if key and not any(t.persona == key for t in mine):
            continue
        if team and not any(t.persona in crew for t in mine):
            continue
        # A try marked as not counted is listed, but is neither the journey's result nor one of its attempts' count.
        counted = [t for t in mine if not t.void_at]
        latest = counted[-1] if counted else None
        if result and (latest.state if latest else "none") != result:
            continue
        d = job_dict(j, latest=latest, count=len(counted), problems=[probs[i] for i in pids.get(j.id, ()) if i in probs],
                     request=reqs.get(j.request_id) or False, request_names=journeys_of.get(j.request_id, []))
        # Each attempt in a line: who, its result and how many problems it found (the dashboard's journeys).
        d["attempts"] = [{"number": t.number, "persona": t.persona, "persona_name": names.get(t.persona) or t.persona.title(),
                          "team_name": teams_of.get(t.persona, ""),
                          "state": t.state, "mode": t.mode or "auto", "created_at": t.created_at,
                          "device": device_of(t.device), "device_name": DEVICE_NAMES[device_of(t.device)],
                          "found_n": found_n.get(t.id, 0), "void": bool(t.void_at)} for t in reversed(mine)]
        out.append(d)
    out.sort(key=lambda d: -(d["last_at"] or d["updated_at"] or 0))
    return out


# --- jobs: one request the person gave, holding its journeys ---------------------------------------
#
# Petar, 22 November 2026: "JOB -> JOURNEYS (tries) -> ATTEMPTS (runs)". A job (`TrialRequest`) is one request,
# with the person's own words; a journey (`TrialJob`) is one goal a tester is asked to reach; an attempt (`Trial`)
# is one tester going through a journey.


def _one_at_a_time(who) -> None:
    """Hold this person's trials lock until the transaction around the call ends: whoever finds or makes a job or a
    journey does it alone, so two tries of one request never both find nothing and make two. PostgreSQL's
    transaction-level advisory lock, keyed on the person; nothing is held on another database (none is run here)."""
    from django.db import connection

    if connection.vendor != "postgresql":
        return
    import zlib

    key = zlib.crc32(f"trials:{who.org_id}:{who.user_id}".encode("utf-8"))
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [7307, key - (1 << 31)])


def _request_for(who, *, key: str = "", title: str = "", prompt: str = "", source: str = "", number=None,
                 kind: str = ""):
    """The job a new journey goes into: the one named by number, one being started with the same key in the last
    twelve hours (the other journeys of the same request), or a new one."""
    M = _m()
    if number:
        try:
            n = int(str(number).strip().lstrip("#"))
        except (TypeError, ValueError):
            n = 0
        got = M.TrialRequest.objects.filter(**_whose(who), number=n).first()
        if got is not None:
            return got
    key = _cut(key, 400)
    if key:
        got = (M.TrialRequest.objects.filter(**_whose(who), key=key, created_at__gte=_now() - 12 * 3600)
               .order_by("-created_at").first())
        if got is not None:
            if title and not got.title:
                M.TrialRequest.objects.filter(id=got.id).update(title=_cut(title, 160))
            return got
    from django.db import IntegrityError, transaction

    now = _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialRequest.objects.create(**_whose(who), number=_number_next(M.TrialRequest, who),
                                                      title=_cut(title, 160), prompt=str(prompt or "").strip()[:8000],
                                                      source=_cut(source, 20), key=key,
                                                      kind=kind if kind in KINDS else kind_of(source),
                                                      created_at=now, updated_at=now)
        except IntegrityError:
            continue
    raise Refused("The job could not be numbered just now; try again.")


def merge_duplicates(who, *, dry: bool = False, models=None) -> dict:
    """Put back together what tries started side by side made twice, before `_one_at_a_time` held them apart:
    jobs of one request (the same key, the later made within twelve hours of the first, as `_request_for` would
    have found it) become the first of them, and journeys in one job with the same name and goal become the first of
    those. Every attempt, and so every finding and verdict, moves with its journey; only the emptied duplicates go.
    Says what it merged: {"jobs": [[kept, [merged, ...]], ...], "journeys": [...]}, by their numbers. Migration
    0295 runs it once for every person with `models` its own (`Trial`, `TrialJob` and `TrialRequest`)."""
    from django.db import transaction

    M = models or _m()
    out: dict = {"jobs": [], "journeys": []}
    with transaction.atomic():
        _one_at_a_time(who)
        firsts: dict = {}
        # bounded: not by a slice: every job of the person's, read only by the merge, which migration 0295 runs once.
        for r in M.TrialRequest.objects.filter(**_whose(who)).exclude(key="").order_by("created_at", "number"):
            first = firsts.get(r.key)
            if first is None or r.created_at - first.created_at > 12 * 3600:
                firsts[r.key] = r
                continue
            got = next((g for g in out["jobs"] if g[0] == first.number), None)
            if got is None:
                out["jobs"].append([first.number, [r.number]])
            else:
                got[1].append(r.number)
            if not dry:
                M.TrialJob.objects.filter(**_whose(who), request_id=r.id).update(request_id=first.id)
                fill = {k: getattr(r, k) for k in ("title", "prompt") if getattr(r, k) and not getattr(first, k)}
                M.TrialRequest.objects.filter(id=first.id).update(updated_at=max(first.updated_at, r.updated_at), **fill)
                for k, v in fill.items():
                    setattr(first, k, v)
                r.delete()
        # Journeys: with the jobs above already together (or, on a dry look, as they would be).
        into = {}
        for kept, gone in out["jobs"]:
            for n in gone:
                into[n] = kept
        # bounded: as above, only the merge's reading.
        numbers = dict(M.TrialRequest.objects.filter(**_whose(who)).values_list("id", "number"))
        held: dict = {}
        # bounded: as above, only the merge's reading.
        for j in M.TrialJob.objects.filter(**_whose(who)).exclude(request_id=None).order_by("number"):
            job_no = numbers.get(j.request_id)
            job_no = into.get(job_no, job_no)
            k = (job_no, (j.name or "").strip().lower(), (j.goal or "").strip())
            first = held.get(k)
            if first is None:
                held[k] = j
                continue
            got = next((g for g in out["journeys"] if g[0] == first.number), None)
            if got is None:
                out["journeys"].append([first.number, [j.number]])
            else:
                got[1].append(j.number)
            if not dry:
                M.Trial.objects.filter(**_whose(who), job_id=j.id).update(job_id=first.id)
                fill = {f: getattr(j, f) for f in ("page", "gene", "covers") if getattr(j, f) and not getattr(first, f)}
                M.TrialJob.objects.filter(id=first.id).update(updated_at=max(first.updated_at, j.updated_at), **fill)
                j.delete()
    return out


#: Who started a job (Petar, 22 November 2026): manual is testing the person started (the start form, or asked for in
#: a chat), automatic is testing Rouh started by itself (the switch for automatic testing, a build's own tests).
KINDS = ("manual", "automatic")


def kind_of(source: str = "", mode: str = "") -> str:
    """A new job's kind: manual when the person asked for it (a review, the form, a chat), else automatic."""
    return "manual" if mode == "review" or source in ("chat", "form") else "automatic"


def _request_summaries(who, rows: list, *, attempts: bool = False, pre: _Read | None = None) -> dict:
    """For each job (`TrialRequest.id`): its journeys, attempts, how many journeys a tester finished, and its problems
    by where they stand - found, fixed (by a wave, or a later try that got past it), set aside (Won't fix
    problem), resolved (the two together, everything settled), decided (chosen to fix, not fixed yet) and open (not
    settled: still to decide, or decided and waiting for its fix). With `attempts`, each journey's attempts too."""
    M = _m()
    out = {r.id: {"journeys": [], "attempts_n": 0, "void_n": 0, "finished": 0, "found": 0, "fixed": 0, "set_aside": 0,
                  "resolved": 0, "decided": 0, "open": 0, "last_at": None} for r in rows}
    if not rows:
        return out
    if pre is not None:
        # The whole page's reading, read once (`_Read`): the same rows, filtered here rather than asked for again.
        journeys = [j for j in pre.journeys if j.request_id in out]
        jids = {j.id for j in journeys}
        tries = [t for t in pre.tries if t.job_id in jids]
        # Each try's problems are sets already, every one of them still on the list.
        per_try = {t.id: pre.found[t.id] for t in tries if t.id in pre.found}
        probs = pre.problems
    else:
        # bounded: the journeys of the jobs on screen.
        journeys = list(M.TrialJob.objects.filter(**_whose(who), request_id__in=list(out)).order_by("number"))
        # Only what a summary says of a try: never its screens, ending or words (the Dashboard's job cards spent
        # 190 ms turning screens nobody showed into Python, 20 December 2026).
        # bounded: the tries of the journeys of the jobs on screen.
        tries = list(M.Trial.objects.filter(**_whose(who), job_id__in=[j.id for j in journeys])
                     .only(*_Read.TRY_FIELDS, "managed", "started_at", "void_why", "void_by")
                     .order_by("created_at", "number"))
        # bounded: the sightings of the tries of the jobs on screen.
        seen = list(M.TrialSighting.objects.filter(**_whose(who), trial_id__in=[t.id for t in tries])
                    .values_list("trial_id", "problem_id").distinct())
        # Only where each stands is read (`standing`), never a problem's long words, and as plain values: thousands
        # of model objects for two fields each took 200 ms (20 December 2026).
        probs = {pid: _Stand(st, v) for pid, st, v in M.TrialProblem.objects.filter(
            **_whose(who), id__in={pid for _, pid in seen}).values_list("id", "status", "verdict")}
    by_j: dict = {}
    for t in tries:
        by_j.setdefault(t.job_id, []).append(t)
    t_job = {t.id: t.job_id for t in tries}
    j_req = {j.id: j.request_id for j in journeys}
    per_req: dict = {}
    per_j: dict = {}
    void = {t.id for t in tries if t.void_at}
    if pre is None:
        per_try = {}
        for tid, pid in seen:
            if pid in probs:
                per_try.setdefault(tid, set()).add(pid)
    for tid, pids in per_try.items():
        if tid in void:
            # A try that does not count keeps its own findings, but they are not its journey's or its job's.
            continue
        per_j.setdefault(t_job[tid], set()).update(pids)
        per_req.setdefault(j_req[t_job[tid]], set()).update(pids)
    names = (pre.names if pre is not None else _names(who)) if attempts else {}
    teams_of = (pre.teams_of if pre is not None else _tester_teams(who)) if attempts else {}

    def tally(d: dict, ids) -> dict:
        for pid in ids:
            st = standing(probs[pid])
            d["found"] += 1
            if st == "fixed":
                d["fixed"] += 1
            elif st == "set_aside":
                d["set_aside"] += 1
            else:
                d["open"] += 1
                if st == "decided":
                    d["decided"] += 1
        d["resolved"] = d["fixed"] + d["set_aside"]
        return d

    for rid, ids in per_req.items():
        tally(out[rid], ids)
    for j in journeys:
        listed = by_j.get(j.id, [])
        mine = [t for t in listed if not t.void_at]
        s = out[j.request_id]
        s["attempts_n"] += len(mine)
        s["void_n"] += len(listed) - len(mine)
        # A journey is finished when any of its testers said they managed it, all the way.
        done = any(t.managed == "yes" for t in mine)
        s["finished"] += 1 if done else 0
        last = mine[-1].created_at if mine else None
        if last and (s["last_at"] or 0) < last:
            s["last_at"] = last
        jd = {"number": j.number, "name": j.name, "goal": j.goal, "covers": j.covers, "page": j.page, "attempts_n": len(mine),
              "finished": done, "last_at": last}
        if attempts:
            jd.update(tally({"found": 0, "fixed": 0, "set_aside": 0, "resolved": 0, "decided": 0, "open": 0},
                            per_j.get(j.id, ())))
            jd["attempts"] = [{"number": t.number, "persona": t.persona,
                               "persona_name": names.get(t.persona) or t.persona.title(), "state": t.state,
                               "team_name": teams_of.get(t.persona, ""), "managed": t.managed, "mode": t.mode or "auto", "created_at": t.created_at,
                               "device": device_of(t.device), "device_name": DEVICE_NAMES[device_of(t.device)],
                               "started_at": t.started_at, "found_n": len(per_try.get(t.id, ())),
                               # Kept and not counted (Petar, 8 December 2026): shown, and left out of every count.
                               "void": ({"why": t.void_why, "by": t.void_by, "at": t.void_at} if t.void_at else None),
                               # Its own problems where they stand now, for the small ring on its row.
                               "tally": tally({"found": 0, "fixed": 0, "set_aside": 0, "resolved": 0, "decided": 0,
                                               "open": 0}, per_try.get(t.id, ()))}
                              for t in reversed(listed)]
        s["journeys"].append(jd)
    return out


def _request_out(r, s: dict) -> dict:
    return {"number": r.number, "title": request_title(r, [j["name"] for j in s["journeys"]]), "prompt": r.prompt,
            "source": r.source, "kind": r.kind if r.kind in KINDS else kind_of(r.source),
            "created_at": r.created_at, "updated_at": r.updated_at,
            "journeys": [j["number"] for j in s["journeys"]],
            "summary": {k: v for k, v in s.items() if k != "journeys"} | {"journeys_n": len(s["journeys"])}}


def requests(who, *, kind: str = "", pre: _Read | None = None) -> list[dict]:
    """Every job, the one tried most lately first: its title, the person's words, whether the person started it
    (manual) or Rouh did (automatic), its journeys' numbers and its summary (`_request_summaries`)."""
    M = _m()
    if pre is not None:
        rows = [r for r in pre.requests.values() if kind not in KINDS or r.kind == kind]
    else:
        q = M.TrialRequest.objects.filter(**_whose(who))
        if kind in KINDS:
            q = q.filter(kind=kind)
        rows = list(q)
    sums = _request_summaries(who, rows, pre=pre)
    out = [_request_out(r, sums[r.id]) for r in rows]
    out = [d for d in out if d["journeys"]]
    out.sort(key=lambda d: -(d["summary"]["last_at"] or d["updated_at"] or d["created_at"] or 0))
    return out


def job_whole(who, number) -> dict:
    """One job whole, for its page: its summary, and each journey with its attempts, newest first, with who did each."""
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no job {number}.") from None
    r = _m().TrialRequest.objects.filter(**_whose(who), number=n).first()
    if r is None:
        raise NotFound(f"There is no job {n}.")
    s = _request_summaries(who, [r], attempts=True)[r.id]
    out = _request_out(r, s)
    out["journeys"] = s["journeys"]
    return out


def job(who, number) -> dict:
    """One job whole: its goal and what it covers, and its tries, newest first, each with who did it."""
    j = _job(who, number)
    M = _m()
    q = M.Trial.objects.filter(**_whose(who), job_id=j.id)
    # Its newest tries, read together (`_Few`): a journey of 92 tries read one by one took 1.1 s (20 December 2026).
    trials = list(q.defer("screens").order_by("-created_at", "-number")[:TRIES_PAGE])
    latest = q.filter(void_at__isnull=True).order_by("-created_at", "-number").first()
    pids = _job_problems(who, [j.id]).get(j.id, set())
    probs = list(M.TrialProblem.objects.filter(**_whose(who), id__in=pids).only("id", "status", "verdict"))
    few = _Few(who, trials)
    out = job_dict(j, tries=[trial_dict(t, pre=few) for t in trials], latest=latest,
                   count=q.filter(void_at__isnull=True).count(), problems=probs)
    out["tries_all"] = q.count()
    return out


def edit_job(who, number, *, name=None, goal=None, covers=None, page=None) -> dict:
    j = _job(who, number)
    if page is not None:
        # Where its tries begin: a page of Rouh by its path, or a public site's whole address (https://rouh.land).
        j.page = _cut(page_of(page), 400)
    if name is not None:
        if not _cut(name, 160):
            raise Refused("A journey needs a name, such as: Sign up and sign in for the first time.")
        j.name = _cut(name, 160)
    if goal is not None:
        j.goal = _cut(goal, 400)
    if covers is not None:
        j.covers = str(covers or "").strip()[:2000]
    j.updated_at = _now()
    j.save()
    return job(who, number)


def journey_number(who, *, journey=None, said=None) -> int | None:
    """The journey a new try goes into, by number. `journey` is a journey's own number (`rouh-trial run --journey`),
    taken as it is. `said` is a number that may be a journey's or a job's (`--job-number`, and the tools that
    called a journey a job), and is taken only when it can mean one journey and nothing else.

    Petar, 8 December 2026, task 207 step 207-09: `rouh-trial jobs` shows "Journey 315: ... (job 99: ...)", and a
    job passed 99, which is also an older journey's number; five tries went into that unrelated journey without a
    word. So a number that is a journey's in one reading and a different job's in the other is refused, naming both
    and what to say instead; a job's number alone is taken only when the job has one journey."""
    if journey not in (None, "", 0, "0"):
        return _job(who, journey).number
    if said in (None, "", 0, "0"):
        return None
    n = _number(said)
    M = _m()
    j = M.TrialJob.objects.filter(**_whose(who), number=n).first()
    r = M.TrialRequest.objects.filter(**_whose(who), number=n).first()
    if j is not None and (r is None or j.request_id == r.id):
        return j.number
    if r is not None:
        # bounded: the journeys of one job.
        names = list(M.TrialJob.objects.filter(**_whose(who), request_id=r.id).order_by("number")
                     .values_list("number", "name"))
        title = request_title(r, [x[1] for x in names])
        if j is None and len(names) == 1:
            return names[0][0]
        theirs = "; ".join(f"journey {a}: {b}" for a, b in names[:6]) or "no journey yet"
        if j is not None:
            raise Refused(f"{n} is two different things: journey {n} is \"{j.name}\", and job {n} is \"{title}\" "
                          f"({theirs}). Say which with --journey <the journey's number>; nothing was started.")
        raise Refused(f"Job {n} (\"{title}\") has {len(names)} journeys ({theirs}). Say which with "
                      f"--journey <its number>; nothing was started.")
    raise NotFound(f"There is no journey or job {n}.")


def _job_for(who, *, job_no=None, name: str = "", subject: str = "", goal: str = "", page: str = "", gene: str = "",
             first_id: int | None = None):
    """The job a new try belongs to: the one named, its first try's, one already called the same, or a new one."""
    M = _m()
    if job_no:
        return _job(who, job_no)
    if first_id:
        jid = M.Trial.objects.filter(id=first_id, **_whose(who)).values_list("job_id", flat=True).first()
        if jid:
            got = M.TrialJob.objects.filter(id=jid, **_whose(who)).first()
            if got is not None:
                return got
    title = _cut(name or subject or "", 160)
    if title:
        got = M.TrialJob.objects.filter(**_whose(who), name__iexact=title).first()
        if got is not None:
            return got
    if goal:
        got = M.TrialJob.objects.filter(**_whose(who), goal=goal).order_by("-updated_at").first()
        if got is not None:
            return got
    title = title or _cut(goal, 120) or (page or "A page of Rouh")
    from django.db import IntegrityError, transaction

    now = _now()
    for _ in range(5):
        try:
            with transaction.atomic():
                return M.TrialJob.objects.create(**_whose(who), number=_number_next(M.TrialJob, who),
                                                  name=title[:1].upper() + title[1:], goal=_cut(goal, 400),
                                                  page=_cut(page, 400), gene=_cut(gene, 80), created_at=now,
                                                  updated_at=now)
        except IntegrityError:
            continue
    raise Refused("The job could not be numbered just now; try again.")
