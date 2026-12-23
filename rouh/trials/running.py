"""A try, step by step: started, each step asked of the tester's model and written down, its ending, and a stalled one
closed.
"""
from __future__ import annotations

import base64

from .common import (HOW_BAD, MODES, MOST_STEPS, ROUNDS, USE, _cut, _json_in, _m, _now, _number_next, _Whose,
                     _whose, device_of, log, page_of, Refused, screen_key, shots_dir)
from .job_list import _job_for, _one_at_a_time, _request_for, kind_of
from .lookup import _job, _trial
from .matching import _put_on_list
from .problem_list import SET_ASIDE
from .roster import _refuse_if_paused, auto_persona, default_persona, persona
from .step_names import _step_name, name_steps
from .tester_prompt import BLIND, ENDING_NOW, system_for
from .tries import trial_dict

#: Which of them fail a trial.
FAILS = ("blocked", "confused")

#: A running try with no new step for this long has lost what was driving it: its ending is written from
#: the steps it kept (`close_stalled`). A step waits at most about ten minutes on the tester's model.
STALLED_AFTER = 20 * 60
#: A try found stalled later than this is closed as one that could not finish, its steps kept, without an
#: ending written so long after (the sweep's first pass on 3 December 2026 found 56 tries 12 to 14 hours
#: old, lost to restarts the night before and already reported from their steps). Every new stall is
#: found within half an hour, so only that backlog meets it.
STALE_ENDING_AFTER = 6 * 3600
#: How many endings the sweep writes at once.
SWEEP_AT_ONCE = 3
#: How much of a tester's thought at one step, and of its closing answers, is kept: whole, in practice.
THINK_KEPT = 12000
ANSWERS_KEPT = 12000

#: What a tester types, kept whole on a blind try, where the typed words are the answers; elsewhere it fills a form.
TYPED_KEPT, BLIND_TYPED_KEPT = 500, 8000


def start(who, *, persona_id: str = "", goal: str = "", subject: str = "", gene: str = "", page: str = "",
          round_no: int = 1, first: int | None = None, number: int | None = None, by: str = "",
          run_id: str = "", job_no=None, job_name: str = "", mode: str = "auto", request: dict | None = None,
          device: str = "") -> dict:
    """A new trial (an attempt), running, or a queued one taken up by the run that came for it (`number`). It belongs
    to the journey named (`job_no`, or one called `job_name`), its first round's journey, or a journey made for it;
    a journey with no job yet goes into the one `request` describes ({"number"?, "key", "title", "prompt",
    "source"}), and without one into its run's (`by`), so one request is one job however many journeys it has."""
    M = _m()
    if number:
        t = _trial(who, number)
        if t.state not in ("queued", "broken"):
            raise Refused(f"Trial {t.number} has already run.")
        t.state, t.started_at, t.by = "running", _now(), _cut(by, 120) or t.by
        t.run_id = _cut(run_id, 80) or t.run_id
        # The screen it is really tried on is the run's: a queued desktop try run on a phone says phone. A run that
        # names none keeps the one the try was queued with.
        t.device = device_of(device) if device else (t.device or "phone")
        t.save(update_fields=["state", "started_at", "by", "run_id", "device"])
        return trial_dict(t)
    mode = mode if mode in MODES else "auto"
    page = page_of(page)
    # Room for a goal that asks questions, such as Petar's ten (1 December 2026: 400 letters squeezed them).
    goal = _cut(goal, 1500)
    if not goal and job_no:
        goal = _job(who, job_no).goal
    if not goal:
        raise Refused("A trial needs its goal: one sentence, as the person would put it.")
    pid = persona(who, persona_id)["id"] if persona_id else (default_persona(who) if mode == "review" else auto_persona(who))
    # A try made at no screen in particular is made at the tester's usual one (Petar, 2 December 2026).
    if not str(device or "").strip():
        try:
            device = persona(who, pid).get("device") or "phone"
        except Refused:
            device = "phone"
    # A paused tester, or everyone while all testing is paused, starts no automatic try (Petar, 5 November
    # 2026); a review the owner asked for still starts, and leaves the pause as it was (7 November 2026).
    if mode != "review":
        _refuse_if_paused(who, pid)
    # A review has no rounds: nothing is fixed between its tries until the owner chooses.
    round_no = 1 if mode == "review" else max(1, min(ROUNDS, int(round_no or 1)))
    first_id = None
    if round_no > 1:
        if first:
            first_id = _trial(who, first).id
        else:
            earlier = M.Trial.objects.filter(**_whose(who), persona=pid, goal=goal, round=1).order_by("-created_at").first()
            first_id = earlier.id if earlier else None
    # One request is one job, however many testers it names and however fast their tries are started. The job and
    # the journey are found or made under one lock per person, so tries started side by side (a chat's turn calling
    # the tool once for each tester at the same moment) queue here, and the second finds what the first made. Without
    # it each looked, found nothing, and made its own: Jobs 13 and 14 on 23 November 2026 and Jobs 23 and 24 on
    # 2 December, each pair made 3 ms apart from one request (Petar: "this duplication is driving me crazy").
    from django.db import transaction

    with transaction.atomic():
        _one_at_a_time(who)
        j = _job_for(who, job_no=job_no, name=job_name, subject=subject, goal=goal, page=page, gene=gene,
                     first_id=first_id)
        if not j.request_id:
            req = dict(request or {})
            if not req.get("key") and not req.get("number"):
                src = "run" if str(by).startswith("run ") else (req.get("source") or ("form" if mode == "review" else "run"))
                req = {**req, "source": src, "key": f"by:{_cut(by, 120)}" if by else f"journey:{j.id}"}
            r = _request_for(who, key=str(req.get("key") or ""), title=str(req.get("title") or ""),
                             prompt=str(req.get("prompt") or ""), source=str(req.get("source") or ""),
                             number=req.get("number"), kind=kind_of(str(req.get("source") or ""), mode))
            _m().TrialJob.objects.filter(id=j.id).update(request_id=r.id)
            j.request_id = r.id
    if not subject:
        subject = j.name
    _m().TrialRequest.objects.filter(id=j.request_id, **_whose(who)).update(updated_at=_now())
    now = _now()
    M.TrialJob.objects.filter(id=j.id).update(updated_at=now, **({"goal": goal} if not j.goal else {}),
                                              **({"page": _cut(page, 400)} if page and not j.page else {}),
                                              **({"gene": _cut(gene, 80)} if gene and not j.gene else {}))
    for _ in range(5):
        try:
            from django.db import IntegrityError, transaction

            with transaction.atomic():
                t = M.Trial.objects.create(**_whose(who), number=_number_next(M.Trial, who), persona=pid, goal=goal,
                                           job_id=j.id, mode=mode, device=device_of(device),
                                           subject=_cut(subject, 160), gene=_cut(gene, 80), page=_cut(page, 400),
                                           round=round_no, first_id=first_id, state="queued" if not by else "running",
                                           by=_cut(by, 120), run_id=_cut(run_id, 80), created_at=now,
                                           started_at=now if by else None)
            # A new try starts with a pictures folder of its own and nothing in it: one left from anything before
            # under the same id is never shown as this try's (Petar, 2 December 2026).
            import shutil

            shutil.rmtree(shots_dir(who, t.id), ignore_errors=True)
            return trial_dict(t)
        except IntegrityError:
            continue
    raise Refused("The trial could not be numbered just now; try again.")


def _history(t, most: int = 12) -> str:
    """What the tester said so far, in its own words, as plain text: each earlier step, what it saw,
    thought and did. Only its own words: never the page's."""
    rows = list(_m().TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).order_by("-n")[:most])
    if not rows:
        return ""
    lines = ["What you have done so far, in your own words:"]
    blind = str(t.goal or "").startswith(BLIND)
    for s in reversed(rows):
        if blind:
            # Only what they wrote: never what the screen showed, so a question about what they remember is one.
            wrote = _cut((s.action or {}).get("text"), BLIND_TYPED_KEPT)
            lines.append(f"Step {s.n} ({s.title or 'a screen'}): " + (f"you wrote: {wrote}" if wrote else f"you did: {s.does}"))
            continue
        lines.append(f"Step {s.n} ({s.title or 'a screen'}): you saw: {s.see} You thought: {_cut(s.think, 2000)} "
                     f"You did: {s.does}")
    return "\n".join(lines) + "\n\n"


def _observation_text(n: int, obs: dict) -> str:
    marks = obs.get("marks") or []
    lines = []
    for m in marks[:150]:
        words = _cut(m.get("words"), 120)
        kind = _cut(m.get("kind"), 30) or "something to tap"
        lines.append(f"[{int(m.get('n') or 0)}] {kind}: " + (f"\"{words}\"" if words else "no words, only a small picture"))
    where = []
    if obs.get("at_top") is False:
        where.append("there is more above")
    if obs.get("at_bottom") is False:
        where.append("there is more below, if you scroll down")
    said = _cut(obs.get("note"), 300)
    return "\n".join([
        f"Step {n}. This is your screen now." + (f" ({said})" if said else ""),
        f"The words at the top of the browser tab: {_cut(obs.get('title'), 120) or '(none)'}",
        "", "Words on the screen:", str(obs.get("text") or "(none)")[:6000],
        "", "Things you can tap or type into:", "\n".join(lines) or "(none)",
        "", ("On this screen " + " and ".join(where) + ".") if where else "",
        "Answer with one JSON object, as you were told.",
    ])


async def step(who, number, obs: dict) -> dict:
    """One step: keep the screenshot, ask the tester what it sees, thinks and does, write it down, and hand
    back what the browser is to do. `obs` is {url, title, text, marks, shot, marked, at_top, at_bottom, note}."""
    import asyncio

    from rouh import llm

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        raise Refused(f"Trial {t.number} is not running.")
    n = await asyncio.to_thread(lambda: _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).count() + 1)
    shot = ""
    raw = obs.get("shot") or ""
    if raw:
        try:
            data = base64.b64decode(raw)
            folder = shots_dir(who, t.id)
            folder.mkdir(parents=True, exist_ok=True)
            shot = f"{n}.jpg"
            (folder / shot).write_bytes(data[:4_000_000])
        except (ValueError, OSError):
            log.exception("a trial's screenshot could not be kept")
            shot = ""
    history = await asyncio.to_thread(_history, t)
    system = await asyncio.to_thread(system_for, who, t.persona, t.goal, t.page or "")
    image = obs.get("marked") or raw
    got, said, model, usage = None, "", "", {}
    #: Each model that refused on the way to this step's answer, in order, and what each wrote before it was
    #: stopped and why (`llm.ask`, `usage["refusals"]`).
    refused: list = []
    refusals: list = []
    for tries in range(3):
        if tries:
            await asyncio.sleep(3 * tries)
        content: list[dict] = []
        # An answer with nothing in it is asked again a little differently, since the same question
        # gave nothing three times running (trials 8, 9, 13 and 14): the second time without the picture
        # (the words and the numbered things are still there), the third also without the older steps.
        if image and not tries:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}})
        given = _cut(obs.get("given"), 600)
        text = (f"What you were given for this: {given}\n\n" if given else "") + (history if tries < 2 else "") \
            + _observation_text(n, obs)
        if tries:
            text += ("\n\n(The picture of the screen could not be shown this time: go by the words and the numbered "
                     "things.)" if image else "") + "\n\nAnswer with one JSON object and nothing else."
        content.append({"type": "text", "text": text})
        # A refused answer is asked again once, then of the next provider on the use's list (Petar,
        # 1 December 2026: Opus 5.5 refused 1,772 of 1,905 tester answers in one day's reviews).
        answer = await llm.ask(USE, system=system, messages=[{"role": "user", "content": content}], max_tokens=4000,
                               who=who, subject=f"trial {t.number}, step {n}", timeout=180, past_refusal=True)
        said, model, usage = answer.text, answer.model, answer.usage
        refused += usage.get("refused") or []
        refusals += [r for r in usage.get("refusals") or [] if isinstance(r, dict)]
        got = _json_in(said)
        if got:
            break
    if not got:
        log.warning("trial %s step %s: the tester said %r", t.number, n, said[:2000])
        raise Refused("The tester did not answer in a form that can be read: "
                      + (_cut(said, 300) or f"{model} said nothing ({usage}).")
                      + (f" Refused by: {', '.join(refused)}." if refused else ""))
    do = got.get("do") if isinstance(got.get("do"), dict) else {}
    action = str(do.get("action") or "").strip().lower().replace(" ", "_")
    if action not in ("tap", "type", "scroll_down", "scroll_up", "back", "wait", "done", "give_up"):
        action = "give_up" if n >= MOST_STEPS else "wait"
    do = {"action": action, "number": do.get("number"), "text": _cut(do.get("text"), BLIND_TYPED_KEPT if str(t.goal or "").startswith(BLIND) else TYPED_KEPT),
          "enter": bool(do.get("enter"))}
    answers = got.get("answers") if isinstance(got.get("answers"), dict) else {}
    if answers:
        clear = answers.get("clear") if isinstance(answers.get("clear"), list) else []
        answers = {"what": _cut(answers.get("what"), 600), "how": _cut(answers.get("how"), 600),
                   "then": _cut(answers.get("then"), 600), "clear": [bool(c) for c in clear[:3]] + [True] * (3 - len(clear[:3]))}
    # The tester's own words. The field was "think" until 2 December 2026 (task 212, step 212-02): Opus 5.5's
    # safety filter read "Think out loud" with a field named think as an attempt to copy its hidden reasoning
    # and refused (reason code reasoning_extraction). It was "opinion" for an evening (step 212-03), which
    # turned some testers' words into a headed review; it is "mind" since (step 212-04, "say what comes to
    # your mind naturally"). Answers in either older shape still read. It is kept in the `think` column.
    opinion = got.get("mind") or got.get("opinion") or got.get("think")
    found = []
    for p in got.get("problems") or []:
        if isinstance(p, dict) and _cut(p.get("what"), 300):
            bad = str(p.get("how_bad") or "").lower().strip()
            found.append({"what": _cut(p.get("what"), 300), "said": _cut(p.get("said") or p.get("what"), 800),
                          "expected": _cut(p.get("expected"), 500), "happened": _cut(p.get("happened"), 500),
                          "how_bad": bad if bad in HOW_BAD else "minor"})
    # A question of the three they could not answer is a problem in itself.
    if answers and not all(answers["clear"]) and not found:
        which = [q for q, ok in zip(("What is this?", "What do I do here?", "What happens when I do it?"),
                                    answers["clear"]) if not ok]
        found.append({"what": "Could not answer: " + " ".join(which), "said": _cut(opinion, 800),
                      "how_bad": "confused"})
    url = _cut(obs.get("url"), 1000)

    def write():
        _m().TrialStep.objects.create(
            **_whose(who), trial_id=t.id, n=n, at=_now(), url=url, screen=screen_key(url),
            title=_cut(obs.get("title"), 200), shot=shot, see=_cut(got.get("see"), 1500),
            think=_cut(opinion, THINK_KEPT), does=_cut(got.get("doing"), 600), action=do, answers=answers or {},
            found=found, name=_step_name(got.get("step_name")), model=model[:80], refused=refused[:20],
            refusals=_kept_refusals(refusals))
        key = screen_key(url)
        screens_seen = list(t.screens or [])
        if key not in screens_seen:
            screens_seen.append(key)
        _m().Trial.objects.filter(id=t.id).update(steps=n, model=model[:80], screens=screens_seen)

    await asyncio.to_thread(write)
    out = {"ok": True, "step": n, "do": do, "doing": _cut(got.get("doing"), 600), "think": _cut(opinion, 600),
           "model": model, "refused": refused}
    if action in ("done", "give_up"):
        ending = got.get("ending") if isinstance(got.get("ending"), dict) else {}
        out["ending"] = ending
        out["finished"] = await finish(who, t.number, ending=ending, gave_up=action == "give_up")
    elif n >= MOST_STEPS:
        # The last step there is time for: the ending is written here, in the same request, rather than
        # left to a second call from whatever drives the browser (trial 1041, 3 December 2026: its
        # runner was stopped between its last step and that call, and the try stayed "running").
        out["finished"] = await finish(who, t.number, why=f"Out of time after {n} steps.")
    return out


def _kept_refusals(refusals: list) -> list:
    """What a step keeps of each refusal on the way to its answer: who, why, and what was written before each stop."""
    out = []
    for r in refusals[:6]:
        out.append({"model": _cut(r.get("model"), 80), "category": _cut(r.get("category"), 80),
                    "explanation": _cut(r.get("explanation"), 600), "request_id": _cut(r.get("request_id"), 120),
                    "safety_stops": int(r.get("safety_stops") or 0), "said": _cut(r.get("said"), 300),
                    "written": [w[:THINK_KEPT] for w in (r.get("written") or [])[:4] if isinstance(w, str)]})
    return out


async def _ending_now(who, t) -> dict:
    """Out of steps, or stopped: the tester is asked once for its ending."""
    from rouh import llm

    import asyncio

    history = await asyncio.to_thread(_history, t)
    system = await asyncio.to_thread(system_for, who, t.persona, t.goal, t.page or "")
    try:
        answer = await llm.ask(USE, system=system, messages=[{"role": "user", "content": history + ENDING_NOW}],
                               max_tokens=4000, who=who, subject=f"trial {t.number}, ending", timeout=120,
                               past_refusal=True)
    except Exception:  # noqa: BLE001 - the trial ends without the words, said as such
        log.exception("trial %s: the ending could not be asked", t.number)
        return {}
    got = _json_in(answer.text) or {}
    ending = got.get("ending") if isinstance(got.get("ending"), dict) else {}
    extra = [p for p in got.get("problems") or [] if isinstance(p, dict) and p.get("what")]
    if extra:
        def add():
            last = _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("-n").first()
            if last is not None:
                last.found = list(last.found or []) + [
                    {"what": _cut(p.get("what"), 300), "said": _cut(p.get("said") or p.get("what"), 800),
                     "how_bad": p.get("how_bad") if p.get("how_bad") in HOW_BAD else "minor"} for p in extra]
                last.save(update_fields=["found"])
        await asyncio.to_thread(add)
    return ending


#: The endings being written now, by trial id, so a second ask for the same ending waits on the first
#: rather than writing it twice (the runner's own call and `close_stalled`, or a call asked again).
_FINISHING: dict = {}


async def finish(who, number, *, ending: dict | None = None, gave_up: bool = False, why: str = "") -> dict:
    """The ending, written whole even when whoever asked for it goes away half way.

    Trial 1041 (3 December 2026) took its last step and then its runner was stopped while the ending was
    being asked of the model: the request went with it, and the try stayed "running" with no ending. So
    the work goes on in a task of its own that a dropped request does not cancel, and one ending is
    written once however many ask for it."""
    import asyncio

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        return trial_dict(t)
    task = _FINISHING.get(t.id)
    if task is None or task.done():
        task = asyncio.ensure_future(_finish(who, number, ending=ending, gave_up=gave_up, why=why))
        _FINISHING[t.id] = task
        task.add_done_callback(lambda _t, key=t.id: _FINISHING.pop(key, None) if _FINISHING.get(key) is _t else None)
    return await asyncio.shield(task)


async def close_stalled(now: float | None = None) -> list[int]:
    """Every running try, whoever's, with no new step for `STALLED_AFTER`: its ending is written from the
    steps it kept, or, when even that cannot be done, it is marked as one that could not finish, with why.
    So no try stays "running" for ever and nothing waiting on one (`rouh-trial wait`) waits in vain.
    Gives back the numbers it closed."""
    import asyncio

    from django.db.models import Max

    now = _now() if now is None else now

    def stalled():
        M = _m()
        # bounded: the tries still going long after they began, a handful.
        rows = list(M.Trial.objects.filter(state="running", started_at__lt=now - STALLED_AFTER).order_by("-created_at"))
        out = []
        for t in rows:
            last = M.TrialStep.objects.filter(trial_id=t.id, org_id=t.org_id, user_id=t.user_id).aggregate(
                at=Max("at"))["at"]
            quiet = now - max(last or 0, t.started_at or t.created_at)
            if quiet >= STALLED_AFTER:
                out.append((t.org_id, t.user_id, t.number, t.steps or 0, quiet))
        return out

    minutes = STALLED_AFTER // 60

    async def close(org, user, number, steps, quiet) -> int:
        who = _Whose(org, user)
        try:
            if steps and quiet < STALE_ENDING_AFTER:
                await finish(who, number, why=f"Nothing drove it on after step {steps} for {minutes} minutes, so "
                                              f"Rouh wrote its ending from the {steps} steps it kept.")
            elif steps:
                await asyncio.to_thread(broken, who, number, f"It stopped after step {steps} and was found "
                                        f"{int(quiet // 3600)} hours later; its steps are kept, and no ending was "
                                        "written so long after.")
            else:
                await asyncio.to_thread(broken, who, number, f"It took no step in {minutes} minutes: whatever "
                                                             "was to drive its browser never began.")
            log.warning("trial %s had stalled after %s steps; it is closed", number, steps)
        except Exception as exc:  # noqa: BLE001 - said on the try itself, never left running
            log.exception("trial %s had stalled, and its ending could not be written", number)
            await asyncio.to_thread(broken, who, number, f"It stalled after step {steps}, and its ending could "
                                                         f"not be written ({type(exc).__name__}: {str(exc)[:200]}).")
        return number

    gate = asyncio.Semaphore(SWEEP_AT_ONCE)

    async def one(row) -> int:
        async with gate:
            return await close(*row)

    closed = list(await asyncio.gather(*(one(r) for r in await asyncio.to_thread(stalled))))
    return closed


async def _finish(who, number, *, ending: dict | None = None, gave_up: bool = False, why: str = "") -> dict:
    """The ending: whether they managed it, the problems put on the list, problems they got past closed,
    and pass or fail."""
    import asyncio

    t = await asyncio.to_thread(_trial, who, number)
    if t.state != "running":
        return trial_dict(t)
    ending = dict(ending or {})
    if not ending.get("managed"):
        ending = {**(await _ending_now(who, t)), **{k: v for k, v in ending.items() if v}}
    managed = str(ending.get("managed") or "").strip().lower()
    # Cut short with no ending of their own (the tester stopped answering) is "partly", never a "no" they did not say.
    managed = managed if managed in ("yes", "partly", "no") else ("no" if gave_up else "partly")
    found = await _put_on_list(who, t)
    try:
        await name_steps(who, number)
    except Exception:  # noqa: BLE001 - a step's name is never worth the ending
        log.exception("trial %s: its steps could not be named", t.number)
    t = await asyncio.to_thread(_trial, who, number)
    # A problem the owner set aside (won't fix) no longer fails a try.
    stops = any(f["how_bad"] in FAILS and f.get("verdict") not in SET_ASIDE for f in found)
    state = "passed" if managed == "yes" and not stops else "failed"

    def write():
        now = _now()
        t.managed, t.state = managed, state
        t.nearly_gave_up = _cut(ending.get("nearly_gave_up"), 800)
        # The answers a goal asked for are kept whole beside the words (Petar, 1 December 2026: half the
        # scores of a day's reviews were lost when the tool kept 2,000 to 3,000 letters).
        said, asked = _cut(ending.get("how_it_went"), 4000), _cut(ending.get("answers"), ANSWERS_KEPT)
        t.ending = said + (f"\n\nAnswers: {asked}" if asked else "")
        t.why = _cut(why, 400)
        t.problems = len(found)
        t.ended_at = now
        t.seconds = now - (t.started_at or t.created_at)
        t.save(update_fields=["managed", "state", "nearly_gave_up", "ending", "why", "problems", "ended_at", "seconds"])
        if state == "passed":
            _close_got_past(who, t, {f["problem_id"] for f in found})
        if state == "failed" and t.round >= ROUNDS and t.mode != "review":
            _told_shipped(who, t)
        return trial_dict(t, steps=True)

    return await asyncio.to_thread(write)


def broken(who, number, why: str) -> dict:
    """The trial could not finish (the browser, the app or the tester failed): said, and nothing closed."""
    t = _trial(who, number)
    if t.state in ("running", "queued"):
        t.state, t.why, t.ended_at = "broken", _cut(why, 600) or "It could not finish.", _now()
        t.seconds = t.ended_at - (t.started_at or t.created_at)
        t.save(update_fields=["state", "why", "ended_at", "seconds"])
    return trial_dict(t)


def _close_got_past(who, t, tripped: set) -> int:
    """Open problems on a screen this passing trial visited that it did not trip on are closed by it."""
    keys = set(t.screens or [])
    if not keys:
        return 0
    rows = _m().TrialProblem.objects.filter(**_whose(who), status="open", screen__in=keys).exclude(id__in=tripped)
    return rows.update(status="closed", closed_at=_now(), closed_by=t.id,
                       closed_note=f"Trial {t.number} visited this screen and did not trip on it.")


def _told_shipped(who, t) -> None:
    """After round 3 a change ships anyway, and the owner is told in one line."""
    try:
        from rouh import notices

        name = trial_dict(t)["persona_name"]
        notices.post(who, title=f"Shipped anyway: {name} still struggles with {t.subject or 'a change'} after two "
                                f"rounds of fixes.",
                     link=f"/evolution/testing/{t.number}", link_label="See the trial", kind="trials",
                     key=f"trial-shipped-{t.org_id}-{t.id}")
    except Exception:  # noqa: BLE001 - the line is worth saying, never worth failing the trial over
        log.exception("trial %s: the owner could not be told", t.number)
