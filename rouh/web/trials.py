"""Trials' pages in Evolution, at /evolution/testing, and `rouh-trial`'s door (`rouh/trials/`).

    GET  /api/trials                          the Dashboard and the header (`reading.dashboard`): the counts, the open
                                              problems by how bad and the pages with the most, the trends, the week,
                                              the stuck tries, the first job cards of each kind, the testers
    GET  /api/trials/requests                 more job cards: ?kind=manual|automatic&offset=&limit=
    GET  /api/trials/requests/<n>             one job whole (its page, /evolution/testing/jobs/<n>): its prompt, whether
                                              it is manual or automatic, its summary, and each journey with its attempts
    GET  /api/trials/jobs/<n>                 one journey (a job until 22 November 2026): its goal, what it covers,
                                              its attempts newest first with who did them
    POST /api/trials/jobs/<n>                 {"name"?, "goal"?, "covers"?}: the job changed
    POST /api/trials/jobs/<n>/run             {"persona"?}: a new try of it, in a run of its own
    GET  /api/trials/<n>                      one try whole: its walk-through, step by step, its problems and ending
    GET  /api/trials/<n>/shot/<step>          one step's screenshot
    POST /api/trials/<n>/delete               the test run and everything of it, for good; a run still going is
                                              stopped first, its journey stays (`trials.delete_run`)
    POST /api/trials/<n>/again                the same try again, by a new tester, in a run of its own (a review)
    POST /api/trials/<n>/fix                  Fix the ones I chose: one run fixes what the owner ticked, a wave of fixes
    POST /api/trials/<n>/names                each step with no name yet named once, by a model call, and kept
    POST /api/trials/new                      {"goal", "page"?, "persona"?, "subject"?}: a try by hand (a review);
                                              with no page it begins at Rouh's first screen
    GET  /api/trials/problems                 a page of the list: ?status=open|decided|fixed|set_aside|awaiting|all
                                              &again=1|0&source=persona|owner&persona=vesela&team=ux&job=3&screen=/x
                                              &bad=blocked&offset=0&limit=40&pages_offset=0, open first, the worst
                                              first, with the table of where they are and every count
    GET  /api/trials/problems/<n>             one problem, with every sighting and its discussion
    POST /api/trials/problems/<n>/say         {"text"}: the owner writes in its thread, and Rouh answers there
    POST /api/trials/problems/<n>/verdict     {"verdict", "decision"?, "reason"? (why won't fix), "feedback"?}: won't fix,
                                              decided (fix it like this), sent as feedback, or "" to take it back
    GET  /api/trials/problems/<n>/report      the problem as a report to send as feedback
    GET  /api/trials/testers                  every tester (?archived=1 with the removed ones)
    GET  /api/trials/testers/<key>            one tester whole: their profile in sections, and their newest tries
                                              (?tries_from=30: the next of them)
    POST /api/trials/testers/new              a new tester from the form
    POST /api/trials/testers/draft            {"sentence"}: a whole tester written by Rouh, to change before saving
    POST /api/trials/testers/<key>            a tester changed
    POST /api/trials/testers/<key>/remove     a tester taken off the list (kept, so old tries say who did them)
    POST /api/trials/testers/<key>/default    the tester who tries every change
    POST /api/trials/testers/<key>/pause      {"on": true|false}: pause or resume one tester, at once
    POST /api/trials/pause                    {"on": true|false}: the switch that pauses every tester
    GET  /api/trials/teams                    every team with its testers, and every live tester
    POST /api/trials/teams/new                {"name", "members"?: [keys]}: a new team
    GET  /api/trials/teams/<key>              one team, with every live tester (to add from)
    POST /api/trials/teams/<key>              {"name"}: the team renamed (its key, and so its address, changes)
    POST /api/trials/teams/<key>/add          {"members": [keys]}: testers put on it (moved off any other team)
    POST /api/trials/teams/<key>/remove       {"members": [keys]}: testers taken off it, onto no team
    POST /api/trials/teams/<key>/delete       the team taken away; its testers stay, on no team
    POST /api/trials/teams/<key>/pause        {"on": true|false}: every tester on it paused or resumed at once

    POST /internal/trials                     the same from a run on this machine or in the worker
                                              (`bin/rouh-trial`)

Only the signed-in person's own, asked for by their organisation and account together.
"""
from __future__ import annotations

import asyncio
import logging

from django.http import FileResponse, HttpRequest
from django.views.decorators.csrf import csrf_exempt

from .common import answer, body_of, from_this_machine, only, refuse, who

log = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "no-store"}


async def _me(request):
    return await asyncio.to_thread(who, request)


def _owner_name(me) -> str:
    try:
        from rouh import owner

        o = owner.resolve(me)
        return (o.name if o else "") or "You"
    except Exception:  # noqa: BLE001 - a name on the page is never worth the page
        return "You"


def _everything(me, g=None) -> dict:
    from rouh import trials
    from rouh.trials import reading

    # Every number the Dashboard and the header draw, added up by the database, and short lists only (Petar,
    # 20 December 2026: "you can't pull 11000 objects at once and all their related data"). Before, this sent every
    # journey with every attempt (591 and 2,026, 1 MB) and the page then read every problem twice (92 MB) for counts.
    tp = trials.testers_page(me, personas=True)
    return {"ok": True, **reading.dashboard(me),
            "personas": tp["personas"],
            "testers": tp["testers"], "paused_all": tp["paused_all"],
            # The teams, each with its testers (Petar, 2 December 2026): the Start dialog ticks a whole team at once.
            "teams": [{"key": t["key"], "name": t["name"], "members": [m["key"] for m in t["members"]]}
                      for t in tp["teams"]],
            "default": tp["default"], "owner": _owner_name(me),
            "rounds": trials.ROUNDS, "verdicts": trials.VERDICTS}


@only("GET")
async def listing(request: HttpRequest):
    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await asyncio.to_thread(_everything, me, dict(request.GET.items()))
    except trials_refused() as exc:
        return refuse(str(exc), 400)
    return answer(got, headers=NO_STORE)


@only("GET")
async def trial(request: HttpRequest, number: int):
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await asyncio.to_thread(trials.one, me, number)
    except trials.NotFound as exc:
        return refuse(str(exc), 404)
    return answer({"ok": True, "trial": got, "owner": _owner_name(me), "rounds": trials.ROUNDS,
                   "personas": await asyncio.to_thread(trials.personas, me), "names": trials.HOW_BAD_NAMES},
                  headers=NO_STORE)


@only("POST")
async def delete(request: HttpRequest, number: int):
    """Delete on a test run's page or its row in its journey's list: the run, and everything of it, for good."""
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await trials.delete_run(me, number)
    except trials.NotFound as exc:
        return refuse(str(exc), 404)
    except trials.Refused as exc:
        return refuse(str(exc), 409)
    return answer({"ok": True, **got}, headers=NO_STORE)


@only("GET")
async def shot(request: HttpRequest, number: int, step: int):
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    # The page asks with the try's own key (?k=), never only its number: a number can come back to a new try,
    # and a browser that kept the old one's pictures under the bare address showed them on the new one (Petar,
    # 2 December 2026, Helia's 479). A key that is not this try's is refused, and only a keyed address is kept.
    key = str(request.GET.get("k") or "").strip()
    try:
        path = await asyncio.to_thread(trials.shot_path, me, number, step, key=key or None)
    except trials.NotFound as exc:
        return refuse(str(exc), 404)
    if path is None:
        return refuse("That step has no picture.", 404)
    out = FileResponse(open(path, "rb"), content_type="image/jpeg")
    out["Cache-Control"] = "private, max-age=86400, immutable" if key else "no-cache"
    return out


@only("POST")
async def again(request: HttpRequest, number: int):
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    b = body_of(request)
    try:
        got = await trials.run_by_hand(me, again=number, persona_id=str(b.get("persona") or ""),
                                       device=str(b.get("device") or ""))
    except trials.Refused as exc:
        return refuse(str(exc), 404 if isinstance(exc, trials.NotFound) else 400)
    return answer({"ok": True, "trial": got, "said": got.get("said", "")}, headers=NO_STORE)


@only("POST")
async def new(request: HttpRequest):
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    b = body_of(request)
    try:
        # The page's start form says only what needs testing (Petar, 22 November 2026): with no address it
        # begins at Rouh's first screen, and the run begins on a page the words name (`by_hand_brief`).
        # One press of Start is one job, whatever the number of testers ticked (Petar, 22 November 2026): the
        # first tester's try makes it, with the person's words as its prompt, and the page sends its number with
        # the others' (`request`).
        goal = str(b.get("goal") or "")
        got = await trials.run_by_hand(me, persona_id=str(b.get("persona") or ""), goal=goal,
                                       page=str(b.get("page") or "").strip() or "/", subject=str(b.get("subject") or ""),
                                       request={"number": b.get("request") or None, "source": "form",
                                                "key": f"form:{b.get('started') or ''}" if b.get("started") else "",
                                                "title": str(b.get("subject") or ""), "prompt": goal},
                                       # The screen picked on the form; none is the tester's usual one.
                                       device=str(b.get("device") or ""))
    except trials.Refused as exc:
        return refuse(str(exc), 400)
    return answer({"ok": True, "trial": got, "said": got.get("said", "")}, headers=NO_STORE)


#: How many journeys the Fix list's Journey filter offers, the most lately tried first.
JOURNEY_MENU = 150


@only("GET")
async def problems(request: HttpRequest):
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    from rouh.trials import reading

    g = dict(request.GET.items())

    def read():
        # A page of the problems the filters ask for, and every count added up by the database (`reading`): the
        # list read every problem whole, 23 thousand open ones in 42 MB, to show 40 (20 December 2026).
        tp = trials.testers_page(me, archived=True)
        M, w = trials._m(), trials._whose(me)
        # The Journey filter offers the journeys tried most lately, and the one chosen (a job page's link may name
        # an older one): never every journey there ever was.
        journeys = list(M.TrialJob.objects.filter(**w).order_by("-updated_at").values_list("number", "name")[:JOURNEY_MENU])
        chosen = str(g.get("job") or "")
        if chosen.isdigit() and all(n != int(chosen) for n, _ in journeys):
            journeys += list(M.TrialJob.objects.filter(**w, number=int(chosen)).values_list("number", "name")[:1])
        return {"ok": True, **reading.problems_page(me, g), "testers": tp["testers"],
                "teams": [{"key": t["key"], "name": t["name"]} for t in tp["teams"]],
                # Each journey's number and name only, for the Journey filter.
                "jobs": [{"number": n, "name": name} for n, name in journeys],
                "owner": _owner_name(me), "names": trials.HOW_BAD_NAMES, "verdicts": trials.VERDICTS}
    try:
        got = await asyncio.to_thread(read)
    except trials.Refused as exc:
        return refuse(str(exc), 400)
    return answer(got, headers=NO_STORE)


def trials_refused():
    from rouh import trials

    return trials.Refused


async def _do(request, fn, *, status_for_missing: int = 404):
    """Sign-in, then `fn(me, body)` in a thread, and its answer or its refusal said plainly."""
    from rouh import trials

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    b = body_of(request) if request.method == "POST" else dict(request.GET.items())
    try:
        got = await fn(me, b)
    except trials.Refused as exc:
        return refuse(str(exc), status_for_missing if isinstance(exc, trials.NotFound) else 400)
    return answer({"ok": True, **got}, headers=NO_STORE)


def _sync(fn):
    """A blocking function, run in a thread when `_do` awaits it."""
    async def run(me, b):
        return await asyncio.to_thread(fn, me, b)
    return run


@only("GET", "POST")
async def one_job(request: HttpRequest, number: int):
    from rouh import trials

    if request.method == "POST":
        return await _do(request, _sync(lambda me, b: {"job": trials.edit_job(
            me, number, name=b.get("name"), goal=b.get("goal"), covers=b.get("covers"))}))
    return await _do(request, _sync(lambda me, b: {"job": trials.job(me, number), "personas": trials.personas(me),
                                                   "default": trials.default_persona(me)}))


@only("GET")
async def requests_list(request: HttpRequest):
    """More job cards: ?kind=manual|automatic&offset=12 (`reading.requests_page`)."""
    from rouh.trials import reading

    def go(me, b):
        return reading.requests_page(me, kind=str(b.get("kind") or ""), offset=reading._int(b.get("offset"), 0, 10 ** 6),
                                     limit=reading._int(b.get("limit"), 24, 60) or 24)
    return await _do(request, _sync(go))


@only("GET")
async def one_request(request: HttpRequest, number: int):
    """One job whole: its words, its summary and its journeys, each with its attempts (Petar, 22 November 2026)."""
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"request": trials.job_whole(me, number)}))


@only("POST")
async def run_job(request: HttpRequest, number: int):
    from rouh import trials

    async def go(me, b):
        got = await trials.run_by_hand(me, persona_id=str(b.get("persona") or ""), job_no=number)
        return {"trial": got, "said": got.get("said", "")}
    return await _do(request, go)


@only("POST")
async def fix(request: HttpRequest, number: int):
    """A review's Fix the ones I chose: one run that fixes the problems the owner decided, their way."""
    from rouh import trials

    async def go(me, b):
        return await trials.fix_chosen(me, number)
    return await _do(request, go)


@only("POST")
async def names(request: HttpRequest, number: int):
    """Each step of a try with no name yet named once (a try from before the tester named its steps)."""
    from rouh import trials

    async def go(me, b):
        return await trials.name_steps(me, number)
    return await _do(request, go)


@only("GET")
async def one_problem(request: HttpRequest, number: int):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"problem": trials.problem(me, number), "owner": _owner_name(me),
                                                   "names": trials.HOW_BAD_NAMES, "verdicts": trials.VERDICTS}))


@only("POST")
async def problem_say(request: HttpRequest, number: int):
    from rouh import trials

    async def go(me, b):
        return {"problem": await trials.say(me, number, str(b.get("text") or ""))}
    return await _do(request, go)


@only("POST")
async def problem_verdict(request: HttpRequest, number: int):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"problem": trials.set_verdict(
        me, number, str(b.get("verdict") or ""), decision=str(b.get("decision") or ""),
        feedback_id=str(b.get("feedback") or ""), reason=str(b.get("reason") or ""))}))


@only("GET")
async def problem_report(request: HttpRequest, number: int):
    from rouh import trials

    def go(me, b):
        p = trials.problem(me, number)
        s = next((x for x in p.get("sightings") or [] if x.get("trial") and x.get("shot")), None)
        return {"body": trials.feedback_text(me, number),
                "shots": [f"/api/trials/{s['trial']}/shot/{s['step']}?k={s['trial_key']}"] if s else []}
    return await _do(request, _sync(go))


@only("GET")
async def testers(request: HttpRequest):
    from rouh import trials

    # One pass over the testers, their teams and counts (`trials.testers_page`): 5 queries, not 20.
    return await _do(request, _sync(lambda me, b: {**trials.testers_page(me, archived=bool(b.get("archived"))),
                                                   "sections": list(trials.SECTIONS)}))


@only("GET", "POST")
async def one_tester(request: HttpRequest, key: str):
    from rouh import trials

    if request.method == "POST":
        return await _do(request, _sync(lambda me, b: {"tester": trials.edit_tester(me, key, b)}))
    if request.GET.get("tries_from"):
        # The next of a tester's tries, a page at a time (`trials.tester_tries`).
        return await _do(request, _sync(lambda me, b: {"tries": trials.tester_tries(
            me, key, offset=int(b.get("tries_from") or 0))}))
    return await _do(request, _sync(lambda me, b: {"tester": trials.tester_read(me, key),
                                                   "sections": list(trials.SECTIONS)}))


@only("POST")
async def new_tester(request: HttpRequest):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"tester": trials.add_tester(
        me, b, made_by="rouh" if b.get("written_by_rouh") else "owner")}))


@only("POST")
async def draft_tester(request: HttpRequest):
    from rouh import trials

    async def go(me, b):
        return {"draft": await trials.draft_tester(me, str(b.get("sentence") or ""))}
    return await _do(request, go)


@only("POST")
async def remove_tester(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"tester": trials.remove_tester(me, key)}))


@only("POST")
async def tester_team(request: HttpRequest, key: str):
    """Put one tester on a team, or on none (`team` ""), from their page."""
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"tester": trials.set_tester_team(me, key, str(b.get("team") or ""))}))


@only("POST")
async def default_tester(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"default": trials.set_default_persona(me, key)}))


def _on(b) -> bool:
    v = b.get("on", True)
    return v if isinstance(v, bool) else str(v).strip().lower() not in ("0", "false", "off", "no", "")


@only("POST")
async def pause_tester(request: HttpRequest, key: str):
    """Pause or resume one tester, at once, with no question first (Petar, 5 November 2026)."""
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"tester": trials.set_paused(me, key, _on(b))}))


@only("POST")
async def pause_all(request: HttpRequest):
    """The switch that pauses every tester at once, or lets them go again."""
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"pause": trials.set_paused(me, "", _on(b))}))


# --- teams (Petar, 2 December 2026: "team management in an easy manner") -----------------------


def _teams_page(me) -> dict:
    from rouh import trials

    return {"teams": trials.teams(me), "testers": trials.testers(me), "paused_all": trials.paused_all(me) is not None}


@only("GET")
async def teams(request: HttpRequest):
    return await _do(request, _sync(lambda me, b: _teams_page(me)))


@only("POST")
async def team_new(request: HttpRequest):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"team": trials.team_create(me, str(b.get("name") or ""), b.get("members") or [])}))


@only("GET", "POST")
async def one_team(request: HttpRequest, key: str):
    from rouh import trials

    if request.method == "POST":
        return await _do(request, _sync(lambda me, b: {"team": trials.team_rename(me, key, str(b.get("name") or ""))}))
    return await _do(request, _sync(lambda me, b: {"team": trials.team(me, key), **_teams_page(me)}))


@only("POST")
async def team_add(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"team": trials.team_add(me, key, b.get("members") or [])}))


@only("POST")
async def team_remove(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"team": trials.team_remove(me, key, b.get("members") or [])}))


@only("POST")
async def team_delete(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"gone": trials.team_delete(me, key)}))


@only("POST")
async def team_pause(request: HttpRequest, key: str):
    from rouh import trials

    return await _do(request, _sync(lambda me, b: {"team": trials.set_team_paused(me, key, _on(b))}))


# --- rouh-trial, from a run ---------------------------------------------------------------------


def _owner():
    from rouh.tenancy import Tenancy

    return Tenancy().only_person()


@csrf_exempt
@only("GET", "POST")
async def internal(request: HttpRequest):
    """`bin/rouh-trial`: start a trial, send each step and hand back what to do, finish it, or say it broke;
    and list, read, problems, problem, record, sighting, reopen, personas, persona, default and queue, as Rouh's `trials` tool does."""
    from rouh import trials

    if not from_this_machine(request):
        return answer({"ok": False, "error": "Only this machine may use this address."}, status=403)
    me = await asyncio.to_thread(_owner)
    if me is None:
        return answer({"ok": False, "error": "This Rouh has no one person to keep trials for."}, status=400)
    b = body_of(request) if request.method == "POST" else dict(request.GET.items())
    action = str(b.get("action") or "list")
    by = " ".join(str(b.get("by") or "").split())[:120] or "a job on this machine"
    try:
        return await _internal(me, b, action, by)
    except trials.Paused as exc:
        # Not a failure: a paused tester starts nothing, and the run that asked skips its trial and carries on.
        return answer({"ok": True, "skipped": True, "result": trials.SKIPPED, "said": str(exc),
                       "tester": exc.tester, "everyone": exc.everyone})
    except trials.Refused as exc:
        return answer({"ok": False, "error": str(exc)}, status=404 if isinstance(exc, trials.NotFound) else 400)
    except Exception as exc:  # noqa: BLE001 - the run is told what went wrong, in a sentence
        log.exception("trials: %s failed", action)
        return answer({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}, status=500)


async def _internal(me, b, action: str, by: str):
    from rouh import trials

    if action in ("start", "queue"):
        # --journey is a journey's own number; --job-number (sent as job_no) is taken only when it can mean one
        # journey and nothing else (`trials.journey_number`, Petar, 8 December 2026).
        b = {**b, "job_no": await asyncio.to_thread(lambda: trials.journey_number(
            me, journey=b.get("journey") or None, said=b.get("job_no") or None))}
    if action == "start":
        got = await asyncio.to_thread(lambda: trials.start(
            me, persona_id=str(b.get("persona") or ""), goal=str(b.get("goal") or ""),
            subject=str(b.get("subject") or ""), gene=str(b.get("gene") or ""), page=str(b.get("page") or ""),
            round_no=int(b.get("round") or 1), first=b.get("first") or None, number=b.get("trial") or None,
            by=by, run_id=str(b.get("run") or ""), job_no=b.get("job_no") or None,
            job_name=str(b.get("job") or ""), mode="review" if b.get("mode") == "review" else "auto",
            device=str(b.get("device") or "")))
        return answer({"ok": True, "trial": got, "most_steps": trials.MOST_STEPS,
                       "persona": trials.persona(me, got["persona"]), "went": trials.where_it_went(got)})
    if action == "step":
        got = await trials.step(me, b.get("trial"), b.get("observation") or {})
        return answer(got)
    if action == "finish":
        got = await trials.finish(me, b.get("trial"), ending=b.get("ending") or None,
                                  gave_up=bool(b.get("gave_up")), why=str(b.get("why") or ""))
        return answer({"ok": True, "trial": got})
    if action == "broken":
        got = await asyncio.to_thread(trials.broken, me, b.get("trial"), str(b.get("why") or ""))
        return answer({"ok": True, "trial": got})
    if action == "list":
        got = await asyncio.to_thread(trials.listing, me, persona_id=str(b.get("persona") or ""))
        return answer({"ok": True, "trials": got, "lines": [trials.line_for_model(t) for t in got]})
    if action == "read":
        return answer({"ok": True, "trial": await asyncio.to_thread(trials.one, me, b.get("trial"))})
    if action == "problems":
        # The worst 200 and how many there are: never every problem whole (23 thousand open, live).
        def read():
            kw = dict(status=str(b.get("status") or ""), source=str(b.get("source") or ""),
                      persona_id=str(b.get("persona") or ""),
                      screen=trials.screen_key(b["screen"]) if b.get("screen") else "", job=b.get("job") or None)
            got = trials.problems(me, **kw, limit=200, offset=int(b.get("offset") or 0))
            total = trials.problem_query(me, **{**kw, "screen": kw["screen"] or None}).count()
            return got, total
        got, total = await asyncio.to_thread(read)
        lines = [trials.problem_line(p) for p in got]
        if total > len(got):
            lines.append(f"{total} problems in all; the worst {len(got)} are shown.")
        return answer({"ok": True, "problems": got, "total": total, "lines": lines})
    if action == "problem":
        return answer({"ok": True, "problem": await asyncio.to_thread(trials.problem, me, b.get("problem"))})
    if action == "record":
        got = await asyncio.to_thread(lambda: trials.record(
            me, what=str(b.get("what") or ""), quote=str(b.get("quote") or ""), screen=str(b.get("screen") or ""),
            screen_name=str(b.get("screen_name") or ""), how_bad=str(b.get("how_bad") or ""),
            source=str(b.get("source") or "owner"), persona_id=str(b.get("persona") or ""),
            gene=str(b.get("gene") or "")))
        return answer({"ok": True, "problem": got, "line": trials.problem_line(got)})
    if action == "sighting":
        got = await asyncio.to_thread(lambda: trials.sighting(
            me, b.get("problem"), quote=str(b.get("quote") or ""), how_bad=str(b.get("how_bad") or ""),
            source=str(b.get("source") or "owner"), persona_id=str(b.get("persona") or ""),
            trial=b.get("trial") or None, step=b.get("step")))
        return answer({"ok": True, "problem": got, "line": trials.problem_line(got)})
    if action == "reopen":
        got = await asyncio.to_thread(trials.reopen, me, b.get("problem"), note=str(b.get("note") or ""))
        return answer({"ok": True, "problem": got, "line": trials.problem_line(got)})
    if action == "personas":
        return answer({"ok": True, "personas": await asyncio.to_thread(trials.testers, me),
                       "default": await asyncio.to_thread(trials.default_persona, me),
                       "paused_all": (await asyncio.to_thread(trials.paused_all, me)) is not None})
    if action == "persona":
        return answer({"ok": True, "persona": await asyncio.to_thread(trials.tester_read, me,
                                                                      str(b.get("persona") or ""))})
    if action == "jobs":
        got = await asyncio.to_thread(trials.jobs, me, tester=str(b.get("persona") or ""))
        return answer({"ok": True, "jobs": got, "lines": [trials.job_line(j) for j in got]})
    if action == "job":
        return answer({"ok": True, "job": await asyncio.to_thread(trials.job, me, b.get("job"))})
    if action in ("tester_add", "tester_edit"):
        fields = {k: b.get(k) for k in ("name", "age", "job", "city", "short", "them", "device", "profile")
                  if b.get(k) not in (None, "")}
        got = await asyncio.to_thread(
            (lambda: trials.add_tester(me, fields, made_by="rouh")) if action == "tester_add"
            else (lambda: trials.edit_tester(me, str(b.get("persona") or ""), fields)))
        return answer({"ok": True, "tester": got})
    if action == "job_edit":
        got = await asyncio.to_thread(lambda: trials.edit_job(
            me, b.get("job"), name=b.get("name") or None, goal=b.get("goal") or None,
            covers=b.get("covers") if b.get("covers") is not None else None, page=b.get("page") or None))
        return answer({"ok": True, "job": got})
    if action == "delete":
        # Only on the owner's own words: a try, its steps and the problems only it found, for good.
        got = await trials.delete_run(me, b.get("trial"), by=by)
        return answer({"ok": True, **got})
    if action == "void":
        # Not counted, nothing deleted: any run may do it, and `count` undoes it.
        got = await asyncio.to_thread(lambda: trials.void_try(me, b.get("trial"), why=str(b.get("why") or ""), by=by))
        return answer({"ok": True, "trial": got, "said": f"Try {got['number']} is kept and not counted: {got['void']['why']}"})
    if action == "count":
        got = await asyncio.to_thread(trials.count_again, me, b.get("trial"))
        return answer({"ok": True, "trial": got, "said": f"Try {got['number']} counts again."})
    if action == "tester_remove":
        got = await asyncio.to_thread(trials.remove_tester, me, str(b.get("persona") or ""))
        return answer({"ok": True, "tester": got})
    if action == "default":
        got = await asyncio.to_thread(trials.set_default_persona, me, str(b.get("persona") or ""))
        return answer({"ok": True, "default": got})
    if action == "queue":
        # The reviews one run queues are one job, one tester or several (Petar, 2 December 2026), as its own tries
        # are (`start`, keyed by the run): without a request each queued tester made a job of their own.
        run = by.startswith(("run ", "job "))
        got = await trials.run_by_hand(me, persona_id=str(b.get("persona") or ""), goal=str(b.get("goal") or ""),
                                       page=str(b.get("page") or ""), subject=str(b.get("job") or b.get("subject") or ""),
                                       gene=str(b.get("gene") or ""), job_no=b.get("job_no") or None,
                                       request={"source": "run", "key": f"by:{by}"} if run else None,
                                       device=str(b.get("device") or ""))
        return answer({"ok": True, "trial": got, "said": got.get("said", ""), "went": trials.where_it_went(got)})
    return answer({"ok": False, "error": "action is start, step, finish, broken, list, read, problems, problem, "
                                         "record, sighting, reopen, personas, persona, default, queue, jobs, job, delete, "
                                         "void, count, "
                                         "job_edit, tester_add, tester_edit or tester_remove."}, status=400)
