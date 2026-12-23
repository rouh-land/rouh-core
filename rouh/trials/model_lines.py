"""Tries, journeys and problems as the lines a model reads, and the index it reads first."""
from __future__ import annotations

import time

from .common import DEVICE_NAMES, HOW_BAD_NAMES, ROUNDS, _m, _whose, device_of, NotFound
from .lookup import _job
from .roster import _names, _tester, _tester_teams
from .tester_teams import team_keys


def where_it_went(t: dict) -> str:
    """One line saying which journey, and which job, a try went into, so a wrong number shows at once."""
    if not t.get("job"):
        return f"Try {t['number']} is in no journey."
    r = t.get("request") or {}
    return (f"Try {t['number']} went into journey {t['job']}: \"{t.get('job_name') or ''}\""
            + (f", in job {r['number']}: \"{r.get('title') or ''}\"" if r else "") + ".")


def job_line(j: dict) -> str:
    latest = j.get("latest") or {}
    state = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
             "broken": "could not finish"}.get(latest.get("state"), "not tried yet")
    r = j.get("request") or {}
    return (f"Journey {j['number']}: {j['name']}" + (f" (job {r['number']}: {r['title']})" if r else "")
            + f" - latest attempt {state}; {j['tries_count']} attempts; {j['open']} problems "
            f"open. Goal: {j['goal'] or '-'}  Page: /evolution/testing/"
            + (f"job/{r['number']}" if r else f"journey/{j['number']}"))


# --- the short index the model reads first ------------------------------------------------------
#
# Petar, 2 December 2026: one `trials` call that only had to find Helia's runs answered with every journey and
# its whole goal, 123,317 tokens of one call's 175,261. So a list is an index, one short line a run or a journey,
# and the whole of one is opened by its number (read, job). Nothing is cut: every line is there, page by page,
# and every detail is in the whole view.

STATE_WORDS = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
               "broken": "could not finish"}


def tries_index(who, *, persona_id: str = "", job: int | None = None, request: int | None = None,
                state: str = "", device: str = "", since: float | None = None, team: str = "") -> list[dict]:
    """Every try that matches, newest first, as the few fields of its line in the index: never cut, read in a
    handful of queries whatever their number."""
    M = _m()
    q = M.Trial.objects.filter(**_whose(who))
    if persona_id:
        q = q.filter(persona=_tester(who, persona_id).key)
    if team:
        q = q.filter(persona__in=team_keys(who, team))
    if job:
        q = q.filter(job_id=_job(who, job).id)
    if request:
        r = M.TrialRequest.objects.filter(**_whose(who), number=int(request)).first()
        if r is None:
            raise NotFound(f"There is no job {request}.")
        # bounded: the journeys of one job.
        q = q.filter(job_id__in=list(M.TrialJob.objects.filter(**_whose(who), request_id=r.id).values_list("id", flat=True)))
    if state:
        q = q.filter(state=state)
    if device:
        q = q.filter(device=device_of(device))
    if since:
        q = q.filter(created_at__gte=since)
    rows = list(q.order_by("-created_at", "-number").values(
        "number", "persona", "state", "device", "mode", "created_at", "job_id"))
    jobs_by = {j["id"]: j for j in M.TrialJob.objects.filter(**_whose(who), id__in={r["job_id"] for r in rows if r["job_id"]})
               .values("id", "number", "name", "request_id")}
    reqs = dict(M.TrialRequest.objects.filter(**_whose(who), id__in={j["request_id"] for j in jobs_by.values()
                                                                     if j["request_id"]}).values_list("id", "number"))
    names, teams_of = _names(who), _tester_teams(who)
    out = []
    for r in rows:
        j = jobs_by.get(r["job_id"]) or {}
        out.append({"number": r["number"], "persona": r["persona"], "team_name": teams_of.get(r["persona"], ""),
                    "persona_name": names.get(r["persona"]) or r["persona"].title(), "state": r["state"],
                    "device_name": DEVICE_NAMES[device_of(r["device"])], "mode": r["mode"] or "auto",
                    "created_at": r["created_at"], "job": j.get("number"), "job_name": j.get("name") or "",
                    "request": reqs.get(j.get("request_id"))})
    return out


def try_index_line(t: dict) -> str:
    """One try in the index: number, date, tester, journey, job, screen, result."""
    when = time.strftime("%Y-%m-%d", time.localtime(t["created_at"]))
    return (f"Try {t['number']} | {when} | {t['persona_name']}" + (f" ({t['team_name']})" if t.get("team_name") else "") + " | "
            + (f"journey {t['job']}" if t.get("job") else "no journey")
            + (f" | job {t['request']}" if t.get("request") else "")
            + f" | {t['device_name'].lower()} | {STATE_WORDS.get(t['state'], t['state'])}"
            + (" | review" if t.get("mode") == "review" else ""))


def journey_index_line(j: dict) -> str:
    """One journey in the index: number, name, job, attempts, latest result and date, open problems. Its goal and
    its attempts one by one are in the whole view (job)."""
    latest = j.get("latest") or {}
    when = time.strftime("%Y-%m-%d", time.localtime(j["last_at"])) if j.get("last_at") else "never"
    r = j.get("request") or {}
    return (f"Journey {j['number']}: {j['name']}" + (f" | job {r['number']}" if r else "")
            + f" | {j['tries_count']} attempts | latest {STATE_WORDS.get(latest.get('state'), 'not tried yet')}, {when}"
            + f" | {j['open']} open problems")


def page_of_index(lines: list[str], *, offset: int = 0, most: int = 100) -> tuple[list[str], str]:
    """A page of an index, and the sentence that says which lines it is and how to reach the rest: a long index
    is read page by page, never cut without saying so."""
    offset = max(0, int(offset or 0))
    most = max(1, int(most or 100))
    page = lines[offset:offset + most]
    return page, page_said(len(lines), offset=offset, most=most, shown=len(page))


def page_said(total: int, *, offset: int = 0, most: int = 100, shown: int = 0) -> str:
    """The sentence that says which lines a page of an index is, for a page the database cut (`page_of_index`)."""
    offset, most = max(0, int(offset or 0)), max(1, int(most or 100))
    if total <= most and not offset:
        return ""
    said = f"lines {offset + 1}-{offset + shown} of {total}" if shown else f"nothing from line {offset + 1}: there are {total}"
    nxt = f"; the next page is offset {offset + most}" if offset + most < total else "; this is the last page"
    return f"This page shows {said}{nxt}, or narrow it with the filters."


def line_for_model(t: dict) -> str:
    state = {"passed": "passed", "failed": "did not pass", "running": "running now", "queued": "waiting to start",
             "broken": "could not finish"}.get(t["state"], t["state"])
    when = time.strftime("%Y-%m-%d", time.localtime(t["created_at"]))
    return (f"Trial {t['number']} ({when}): {t['persona_name']}" + (f" of team {t['team_name']}" if t.get("team_name") else "") + f" tried {t['job_name'] or t['subject'] or 'a page'}"
            f"{' (journey ' + str(t['job']) + (', job ' + str(t['request']['number']) if t.get('request') else '') + ')' if t.get('job') else ''}"
            f", round {t['round']} of "
            f"{ROUNDS}, on a {(t.get('device_name') or 'Phone').lower()}, {state}; managed it: {t['managed'] or '-'}; {t['steps']} steps; {t['problems']} problems. "
            f"Goal: {t['goal']}" + (f"  Began at: {t['page']}" if t.get("outside") else "") + f"  Page: /evolution/testing/{t['number']}"
            + (f"  NOT COUNTED: {(t['void'] or {}).get('why') or 'marked so'}" if t.get("void") else ""))


def problem_line(p: dict) -> str:
    tt = p.get("persona_teams") or {}
    who = p["source"] == "owner" and "the owner" or ", ".join(
        x.title() + (f" ({tt[x]})" if tt.get(x) else "") for x in p["personas"]) or "a tester"
    quote = (p.get("sightings") or [{}])[0].get("quote", "")
    stand = {"open": "open", "decided": "decided", "fixed": "fixed", "set_aside": "set aside"}[p.get("standing") or "open"]
    if p.get("awaiting_choice"):
        stand += ", waiting on the owner's choice from a review: leave it alone"
    home = p.get("home")
    return (f"Problem {p['number']}" + (f" (try {home['trial']} #{home['n']})" if home else "") + f" [{stand}{': ' + p['verdict_name'].lower() if p.get('verdict') else ''}] on "
            f"{p['screen_name'] or 'somewhere in Rouh'}: {p['what']} "
            f"({HOW_BAD_NAMES.get(p['how_bad'], p['how_bad']).lower()}, seen {p['count']} time"
            f"{'' if p['count'] == 1 else 's'}, by {who})" + (f" - \"{quote}\"" if quote else "")
            + (f" Fix it like this: {p['decision']}" if p.get("decision") else "")
            + (f" Won't fix, because: {p['reason']}" if p.get("reason") else "")
            + (f" Suggested fix: {p['fix']}" if p.get("fix") and not p.get("decision") else ""))
