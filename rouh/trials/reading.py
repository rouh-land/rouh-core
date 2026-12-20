"""What the testing suite's pages read (`rouh/web/trials.py`, `rouh/static/trialspage.js`), every reading bounded.

Petar, 20 December 2026: "all pages there - no matter if we talk about dashboard, or list of problems or anything
else should load sub-1s. you can't pull 11000 objects at once and all their related data."

Before this, opening the Dashboard read 92 MB: every open problem (23 thousand, with up to 40 sightings each) and
every problem again (27 thousand), to draw a few counts, and the 591 journeys with every attempt of each, to draw a
few arrows. The Fix list read the same and drew 40 of them.

So here every list comes a page at a time (`PAGE` rows, never more than `MOST`), and everything a page draws from a
whole collection is added up by the database and sent as numbers: the problems by how bad and by page, the tabs'
counts, who found how many, the jobs' totals and the trends. Related data is read only for the rows on the screen.
"""
from __future__ import annotations

import time

from django.db import connection
from django.db.models import Count, Max, Q

from . import (HOW_BAD, KINDS, SET_ASIDE, _DECIDED, _Stand, _awaiting_q, _m, _ranked, _request_out,
               _request_summaries, _seen_again, _standing_q, _whose, problem_dicts, problem_query, settle_waves,
               standing)

#: Rows of a list one reading gives when the page does not say, and the most it may ask for.
PAGE = 40
MOST = 200
#: Pages of Rouh, in the Dashboard's phones and the Fix list's table, one reading gives.
PAGES = 12
PAGES_FIX = 30
#: Job cards one reading gives, of each kind.
JOBS = 12


# --- kept: every sum over a whole collection is worked out once and kept until the data under it changes ---------
#
# The sums below scan the whole of the person's problems or sightings, about 0.4 s together on 27 thousand problems
# and 48 thousand sightings. They are kept, per person, with a fingerprint of the tables they are made from: one
# query (about 30 ms) that changes whenever a row is added or taken out, whenever a problem is changed at all (the
# sum of its rows' versions, PostgreSQL's xmin, which every update renews), and whenever a try, a journey or a job
# changes what the pages count. A reading whose fingerprint matches takes the sums kept; any change is seen at once.

_STAMP = """SELECT
 (SELECT count(*)::text || ':' || coalesce(max(id), 0) FROM {sightings} WHERE org_id = %(o)s AND user_id = %(u)s),
 (SELECT count(*)::text || ':' || coalesce(sum(xmin::text::bigint), 0)
    FROM {problems} WHERE org_id = %(o)s AND user_id = %(u)s),
 (SELECT count(*)::text || ':' || coalesce(sum(hashtext(concat_ws('|', id, number, state, void_at, job_id, persona,
         managed, started_at, created_at))::bigint), 0) FROM {trials} WHERE org_id = %(o)s AND user_id = %(u)s),
 (SELECT count(*)::text || ':' || coalesce(sum(hashtext(concat_ws('|', id, number, name, page, request_id,
         updated_at))::bigint), 0) FROM {jobs} WHERE org_id = %(o)s AND user_id = %(u)s),
 (SELECT count(*)::text || ':' || coalesce(sum(hashtext(concat_ws('|', id, number, kind, source, title, prompt,
         updated_at))::bigint), 0) FROM {requests} WHERE org_id = %(o)s AND user_id = %(u)s)"""

#: {(org, user): {key: (stamp, value)}}, at most `KEEP` keys a person, the oldest dropped first.
_KEPT: dict = {}
KEEP = 64


def stamp(who) -> str:
    """The fingerprint of this person's testing tables (`_STAMP`)."""
    M, w = _m(), _whose(who)
    sql = _STAMP.format(sightings=M.TrialSighting._meta.db_table, problems=M.TrialProblem._meta.db_table,
                        trials=M.Trial._meta.db_table, jobs=M.TrialJob._meta.db_table,
                        requests=M.TrialRequest._meta.db_table)
    with connection.cursor() as cur:
        cur.execute(sql, {"o": w["org_id"], "u": w["user_id"]})
        return "/".join(str(x) for x in cur.fetchone())


def kept(who, key, st: str, make):
    """`make()`, or what it gave last time for `key` if the fingerprint `st` is the same."""
    w = _whose(who)
    mine = _KEPT.setdefault((w["org_id"], w["user_id"]), {})
    got = mine.get(key)
    if got is not None and got[0] == st:
        return got[1]
    value = make()
    mine.pop(key, None)
    mine[key] = (st, value)
    while len(mine) > KEEP:
        mine.pop(next(iter(mine)))
    return value


def _int(value, default: int, most: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(n, most))


def _bad_counts():
    return {f"n_{b}": Count("id", filter=Q(how_bad=b)) for b in HOW_BAD}


def by_standing(who) -> dict:
    """How many problems stand where (`standing`), counted by the database."""
    M, w = _m(), _whose(who)
    by = {k: 0 for k in ("open", "decided", "fixed", "set_aside")}
    for st, v, n in (M.TrialProblem.objects.filter(**w).order_by().values_list("status", "verdict")
                     .annotate(n=Count("id"))):
        by[standing(_Stand(st, v))] += n
    return by


def counts(who) -> dict:
    """The suite's numbers: tries, journeys, problems by where they stand, and the two the tabs add (seen again
    after a decision, and waiting on the owner's choice), each counted by the database."""
    M, w = _m(), _whose(who)
    by = by_standing(who)
    again = (M.TrialProblem.objects.filter(**w).filter(_standing_q("decided")).annotate(_again=_seen_again())
             .filter(_again=True).count()) if by["decided"] else 0
    return {"trials": M.Trial.objects.filter(**w).count(), "jobs": M.TrialJob.objects.filter(**w).count(),
            "open": by["open"] + by["decided"], "closed": by["fixed"], "by": by, "again": again,
            "awaiting": M.TrialProblem.objects.filter(**w).filter(_awaiting_q(who)).count()}


def found_by(who) -> dict:
    """Who found how many, adding up to the total (the pages' "Vesela found 12, Boris found 9 ..."): for each tester
    the problems they found, how many more than one tester found, how many the owner found, and all of them."""
    M, w = _m(), _whose(who)
    table = M.TrialProblem._meta.db_table
    per: dict = {}
    with connection.cursor() as cur:
        cur.execute(f"SELECT k, count(*) FROM {table} p, jsonb_array_elements_text(p.personas) k "
                    "WHERE p.org_id = %s AND p.user_id = %s AND p.source <> 'owner' "
                    "AND jsonb_typeof(p.personas) = 'array' GROUP BY k", [w["org_id"], w["user_id"]])
        for k, n in cur.fetchall():
            per[k] = n
        cur.execute(f"SELECT count(*) FILTER (WHERE source = 'owner'), "
                    "count(*) FILTER (WHERE source <> 'owner' AND jsonb_typeof(personas) = 'array' "
                    "AND jsonb_array_length(personas) > 1), count(*) "
                    f"FROM {table} WHERE org_id = %s AND user_id = %s", [w["org_id"], w["user_id"]])
        mine, several, every = cur.fetchone()
    return {"per": per, "several": several, "mine": mine, "all": every}


def pages_of(q, *, offset: int = 0, limit: int = PAGES) -> dict:
    """The pages of Rouh these problems are on, the most first, each with its count by how bad: `limit` of them from
    `offset`, and how many pages there are in all."""
    rows = (q.order_by().values("screen").annotate(name=Max("screen_name"), all=Count("id"), **_bad_counts())
            .order_by("-all", "screen")[offset:offset + limit])
    out = [{"screen": r["screen"] or "", "name": r["name"] or r["screen"] or "",
            "n": {b: r[f"n_{b}"] for b in HOW_BAD if r[f"n_{b}"]}, "all": r["all"]} for r in rows]
    return {"rows": out, "total": q.order_by().values("screen").distinct().count(), "offset": offset}


def problems_page(who, g) -> dict:
    """One reading of the Fix list (`GET /api/trials/problems`): a page of the problems the filters ask for, worst
    first, whole (`problem_dicts`), how many there are, the table of where they are (a page of it), the tabs' counts
    and who found what. `g` is the address's query: status, source, persona, team, job, screen, bad, again, offset,
    limit, pages_offset."""
    settle_waves(who)
    status = str(g.get("status") or "")
    status = "" if status == "all" else status
    again = {"1": True, "0": False}.get(str(g.get("again") or ""))
    who_q = dict(status=status, source=str(g.get("source") or ""), persona_id=str(g.get("persona") or ""),
                 job=g.get("job") or None, team=str(g.get("team") or ""), again=again)
    # The table is of every page these filters leave; the list, of the one page and how bad pressed in it.
    base = problem_query(who, **who_q)
    screen = g.get("screen")
    bad = str(g.get("bad") or "")
    q = problem_query(who, **who_q, screen=None if screen is None else str(screen), bad=bad)
    offset = _int(g.get("offset"), 0, 10 ** 9)
    limit = _int(g.get("limit"), PAGE, MOST) or PAGE
    pages_offset = _int(g.get("pages_offset"), 0, 10 ** 6)
    st = stamp(who)
    ask = tuple(sorted((k, str(v)) for k, v in who_q.items())) + (("screen", str(screen)), ("bad", bad))
    rows = list(_ranked(q)[offset:offset + limit])
    total = (kept(who, ("total",) + ask, st, q.count) if (offset or len(rows) == limit) else offset + len(rows))
    worst = None
    if offset and rows:
        top = _ranked(q).first()
        worst = problem_dicts(who, [top])[0] if top is not None else None
    got = problem_dicts(who, rows)
    return {"problems": got, "total": total, "offset": offset, "limit": limit,
            "worst": got[0] if not offset and got else worst,
            "pages": kept(who, ("pages", pages_offset) + ask[:-2], st,
                          lambda: pages_of(base, offset=pages_offset, limit=PAGES_FIX)),
            "counts": kept(who, "counts", st, lambda: counts(who)), "found": kept(who, "found", st, lambda: found_by(who))}


# --- the Dashboard ---------------------------------------------------------------------------------


def _found_n(who, tries: list[int]) -> dict:
    """For each of these tries, how many different problems it found that are still on the list."""
    if not tries:
        return {}
    M, w = _m(), _whose(who)
    out: dict = {}
    for tid, n in (M.TrialSighting.objects.filter(**w, trial_id__in=tries,
                                                  problem_id__in=M.TrialProblem.objects.filter(**w).values("id"))
                   .order_by().values_list("trial_id").annotate(n=Count("problem_id", distinct=True))):
        out[tid] = n
    return out


def trends(who, journeys: list) -> dict:
    """For each of these journeys (rows), its newest test run that ended against the one before it: better, worse,
    the same, or only one so far. {journey id: {...}}; two runs of each read, never all of them."""
    M, w = _m(), _whose(who)
    if not journeys:
        return {}
    table = M.Trial._meta.db_table
    two: dict = {}
    with connection.cursor() as cur:
        cur.execute(f"SELECT job_id, id, number FROM (SELECT job_id, id, number, row_number() OVER "
                    "(PARTITION BY job_id ORDER BY created_at DESC, number DESC) AS r FROM " + table +
                    " WHERE org_id = %s AND user_id = %s AND job_id = ANY(%s) AND state IN ('passed', 'failed') "
                    "AND void_at IS NULL) x WHERE r <= 2 ORDER BY job_id, r DESC",
                    [w["org_id"], w["user_id"], [j.id for j in journeys]])
        for jid, tid, n in cur.fetchall():
            two.setdefault(jid, []).append((tid, n))
    found = _found_n(who, [tid for v in two.values() for tid, _ in v])
    out = {}
    for j in journeys:
        got = two.get(j.id, [])
        base = {"job": {"number": j.number, "name": j.name, "page": j.page}}
        if len(got) < 2:
            out[j.id] = {**base, "dir": "one", "last": found.get(got[0][0], 0) if got else None}
            continue
        (pt, pn), (lt, ln) = got
        a, b = found.get(pt, 0), found.get(lt, 0)
        out[j.id] = {**base, "dir": "worse" if b > a else "better" if b < a else "same", "prev": a, "last": b,
                     "prevTry": pn, "lastTry": ln}
    return out


def requests_page(who, *, kind: str = "", offset: int = 0, limit: int = JOBS) -> dict:
    """The job cards, the one tried most lately first, `limit` of them from `offset` (of one kind, or of both), each
    with its summary (`_request_summaries`, for these jobs only), and how many there are of each kind."""
    M, w = _m(), _whose(who)
    # The newest try of each job's journeys, by the database: a job with no journey is not listed.
    jt, tt = M.TrialJob._meta.db_table, M.Trial._meta.db_table
    rt = M.TrialRequest._meta.db_table
    kinds = tuple(KINDS)
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT r.id, r.kind, r.source, COALESCE(max(t.created_at) FILTER (WHERE t.void_at IS NULL), "
            "r.updated_at, r.created_at, 0) AS last "
            f"FROM {rt} r JOIN {jt} j ON j.request_id = r.id AND j.org_id = r.org_id AND j.user_id = r.user_id "
            f"LEFT JOIN {tt} t ON t.job_id = j.id AND t.org_id = r.org_id AND t.user_id = r.user_id "
            "WHERE r.org_id = %s AND r.user_id = %s GROUP BY r.id ORDER BY last DESC, r.id DESC",
            [w["org_id"], w["user_id"]])
        order = cur.fetchall()
    from . import kind_of

    def kind_is(k, src):
        return k if k in kinds else kind_of(src)

    n = {"manual": 0, "automatic": 0}
    for _, k, src, _ in order:
        n["manual" if kind_is(k, src) == "manual" else "automatic"] += 1
    if kind in ("manual", "automatic"):
        ids = [i for i, k, src, _ in order if ("manual" if kind_is(k, src) == "manual" else "automatic") == kind]
    else:
        ids = [i for i, _, _, _ in order]
    page = ids[offset:offset + limit]
    rows = {r.id: r for r in M.TrialRequest.objects.filter(**w, id__in=page)}
    sums = _request_summaries(who, [rows[i] for i in page if i in rows])
    return {"requests": [_request_out(rows[i], sums[i]) for i in page if i in rows], "n": n,
            "total": len(ids), "offset": offset}


def requests_both(who) -> dict:
    """The Dashboard's job cards: the first `JOBS` of each kind, and how many there are of each."""
    manual = requests_page(who, kind="manual")
    auto = requests_page(who, kind="automatic")
    return {"requests": manual["requests"] + auto["requests"], "n": manual["n"]}


def jobs_totals(who) -> dict:
    """The jobs' line over the cards: of the problems each job's counted tries found (a problem two jobs found is
    counted in each, as each card counts it), how many are resolved, still open, and chosen to fix."""
    M, w = _m(), _whose(who)
    st, jt, tt, pt = (M.TrialSighting._meta.db_table, M.TrialJob._meta.db_table, M.Trial._meta.db_table,
                      M.TrialProblem._meta.db_table)
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*), count(*) FILTER (WHERE x.status = 'closed' OR x.verdict = ANY(%s)), "
            "count(*) FILTER (WHERE x.status <> 'closed' AND x.verdict = ANY(%s)) FROM ("
            f"SELECT DISTINCT j.request_id, p.id, p.status, p.verdict FROM {st} s "
            f"JOIN {tt} t ON t.id = s.trial_id AND t.org_id = s.org_id AND t.user_id = s.user_id AND t.void_at IS NULL "
            f"JOIN {jt} j ON j.id = t.job_id AND j.request_id IS NOT NULL "
            f"JOIN {pt} p ON p.id = s.problem_id AND p.org_id = s.org_id AND p.user_id = s.user_id "
            "WHERE s.org_id = %s AND s.user_id = %s) x",
            [list(SET_ASIDE), list(_DECIDED), w["org_id"], w["user_id"]])
        found, resolved, decided = cur.fetchone()
    return {"found": found, "resolved": resolved, "open": found - resolved, "decided": decided}


def dashboard(who) -> dict:
    """What the Dashboard and every page's header draw (`GET /api/trials`), each a number or a short list: the
    counts, the open problems by how bad and the pages with the most of them, the week's test runs, the stuck ones,
    the trends of the journeys tried lately, the first job cards of each kind and the jobs' totals."""
    settle_waves(who)
    M, w = _m(), _whose(who)
    now = time.time()
    st = stamp(who)
    # The week's test runs, a line each (when, and who), for the bars by day in the person's own time.
    week = list(M.Trial.objects.filter(**w, created_at__gte=now - 8 * 86400).order_by("created_at")  # bounded: one week, two columns
                .values_list("created_at", "persona"))
    # Stuck: still going an hour after it began (the page's `stuck`).
    stuck = [{"number": n, "persona": p, "state": s, "created_at": c, "started_at": st_}
             for n, p, s, c, st_ in M.Trial.objects.filter(**w, state__in=("queued", "running"))
             .filter(Q(started_at__lt=now - 3600) | Q(started_at__isnull=True, created_at__lt=now - 3600))
             .order_by("-created_at").values_list("number", "persona", "state", "created_at", "started_at")[:50]]
    return {**kept(who, "dashboard", st, lambda: _dashboard_sums(who)), "week": week, "stuck": stuck,
            "counts": kept(who, "counts", st, lambda: counts(who)), "found": kept(who, "found", st, lambda: found_by(who))}


def _dashboard_sums(who) -> dict:
    """The Dashboard's parts that sum a whole collection (`dashboard`), kept until the data changes (`kept`)."""
    M, w = _m(), _whose(who)
    open_q = M.TrialProblem.objects.filter(**w).filter(_standing_q("open"))
    sev = {b: n for b, n in open_q.order_by().values_list("how_bad").annotate(n=Count("id")) if n}
    pages = pages_of(open_q, limit=PAGES)
    # The 40 newest tries say which journeys were tried lately; each of them is compared with its own run before.
    newest = list(M.Trial.objects.filter(**w).order_by("-created_at", "-number").values_list("job_id", flat=True)[:40])
    lately = list(dict.fromkeys(j for j in newest if j))
    shown = [p["screen"] for p in pages["rows"] if p["screen"]]
    on_pages = list(M.TrialJob.objects.filter(**w, page__in=shown)) if shown else []  # bounded: the 12 pages shown
    journeys = {j.id: j for j in M.TrialJob.objects.filter(**w, id__in=lately)}
    journeys.update({j.id: j for j in on_pages})
    # When each was last tried, by the database.
    last_at = dict(M.Trial.objects.filter(**w, job_id__in=list(journeys), void_at__isnull=True).order_by()
                   .values_list("job_id").annotate(at=Max("created_at"))) if journeys else {}
    tr = trends(who, list(journeys.values()))
    by_page: dict = {}
    for j in sorted(on_pages, key=lambda j: -(last_at.get(j.id) or 0)):
        by_page.setdefault(j.page, []).append(j)
    for p in pages["rows"]:
        js = by_page.get(p["screen"], [])
        p["journeys"] = [{**tr[j.id]["job"], "trend": {k: v for k, v in tr[j.id].items() if k != "job"}}
                         for j in js[:2]]
        p["journeys_n"] = len(js)
        p["last_at"] = max((last_at.get(j.id) or 0 for j in js), default=0) or None
    jobs = requests_both(who)
    return {"open_by_bad": sev, "pages": pages, "trends": [tr[j] for j in lately if j in tr],
            "requests": jobs["requests"], "requests_n": jobs["n"], "jobs_totals": jobs_totals(who)}
