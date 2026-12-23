"""A problem's discussion and the owner's verdict on it."""
from __future__ import annotations

import base64

from .common import HOW_BAD_NAMES, MOST_STEPS, TALK_USE, _cut, _m, _now, _whose, log, Refused, screen_name
from .lookup import _trial
from .problem_list import VERDICTS, _problem, problem, problem_dict
from .tries import shot_path


# --- a problem's discussion and the owner's verdict ----------------------------------------------
#
# Petar: "for each try, I want to see the different problems and discuss them." He writes, Rouh answers
# in the thread on the Smart tier with the problem, its screenshot and the try in front of it, and from
# there he sets it aside (won't fix, with why), decides how it is fixed (which the builder of the
# next round reads, `rouh-trial problems --status decided`), or sends it as feedback to Gene therapy.


def set_verdict(who, number, verdict: str, *, decision: str = "", feedback_id: str = "", reason: str = "") -> dict:
    """The owner's verdict on a problem, said in its thread as one line. "" takes a verdict back. Won't fix keeps
    why (`reason`, Petar, 22 November 2026), for reading later why problems were declined."""
    p = _problem(who, number)
    verdict = str(verdict or "").strip().lower().replace(" ", "_").replace("'", "")
    if verdict in ("not", "not_a_problem"):
        # No longer a choice (23 November 2026): an old caller's Not a problem is Won't fix, saying so.
        verdict, reason = "wont_fix", ("Not a problem: " + str(reason).strip()) if str(reason or "").strip() else "Not a problem"
    verdict = {"won't_fix": "wont_fix", "wontfix": "wont_fix", "undo": "", "open": "",
               "feedback": "sent"}.get(verdict, verdict)
    if verdict not in VERDICTS:
        raise Refused("A verdict is wont_fix (with why), decided (with how to fix it), sent, or nothing.")
    decision = str(decision or "").strip()[:3000]
    if verdict == "decided" and not decision:
        raise Refused("Say how it should be fixed: \"Fix it like this: ...\".")
    now = _now()
    if verdict == "decided" and p.status == "closed":
        # A fixed problem ticked again is chosen for a new wave: it is open until that wave has finished.
        p.status, p.closed_at, p.closed_by, p.closed_wave = "open", None, None, None
        p.closed_note = "Chosen again for a new wave."
        p.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
    p.verdict, p.verdict_at = verdict, now if verdict else None
    p.decision = decision if verdict == "decided" else (p.decision if verdict == "sent" else "")
    reason = str(reason or "").strip()[:3000]
    p.reason = reason if verdict == "wont_fix" else ""
    if feedback_id:
        p.feedback_id = _cut(feedback_id, 80)
    p.verdict_was = ""
    p.save(update_fields=["verdict", "verdict_at", "decision", "reason", "feedback_id", "verdict_was"])
    line = {"": "Taken back: it is open again.",
            "wont_fix": "Marked as won't fix" + (f": {reason}" if reason else "."), "decided": f"Decided: {decision}",
            "sent": "Sent as feedback, to Rouh's list of changes to itself (Gene therapy)."}[verdict]
    _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="owner", kind="verdict", text=line, at=now)
    return problem(who, number)


TALK = """You are Rouh, a personal assistant, talking with ‹owner›, the person you belong to, about one usability problem a made-up test person ran into while trying a page of Rouh on their phone. You are shown the problem, every time it was seen with the tester's own words, the try it came from step by step, the discussion so far, and the screenshot of the moment.

Answer ‹owner›'s last message in the thread. Be short and plain: two to five sentences, no headings, no jargon, no code. Say what you think is really going on for the tester and why, and when it helps, suggest one concrete way to fix it on the screen. If ‹owner› seems to be deciding, say in one line what you would mark it as: Won't fix (and why), or Fix it like this: <how>. Never pretend you changed anything: you only talk here."""


def _talk_context(who, p) -> tuple[str, str | None]:
    """The problem, its sightings, the try it was first seen in, and the thread, as text; and one screenshot."""
    d = problem_dict(p, notes=True)
    lines = [f"Problem {d['number']}: {d['what']}", f"How bad: {HOW_BAD_NAMES.get(d['how_bad'], d['how_bad'])}",
             f"On the screen: {d['screen_name'] or 'somewhere in Rouh'}", f"Where it stands: {VERDICTS.get(d['verdict'])}"
             + (" (fixed: " + (f"wave {d['fixed_by_wave']['number']} fixed it" if d.get("fixed_by_wave")
                                   else "a later try got past it") + ")" if d["status"] == "closed" else "")]
    for k, label in (("expected", "What should have happened"), ("actual", "What happened"), ("fix", "Suggested fix"),
                     ("decision", "Decided fix"), ("reason", "Why it won't be fixed")):
        if d.get(k):
            lines.append(f"{label}: {d[k]}")
    lines.append("")
    lines.append("Every time it was seen:")
    for s in d.get("sightings") or []:
        lines.append(f"- {s['persona_name'] if s['source'] == 'persona' else '‹owner›'}"
                     + (f", try {s['trial']} step {s['step']} ({s['job_name']})" if s.get("trial") else "")
                     + f": \"{s['quote']}\"")
    shot = None
    first = next((s for s in reversed(d.get("sightings") or []) if s.get("trial")), None)
    if first:
        t = _trial(who, first["trial"])
        lines += ["", f"The try: {d['sightings'][0]['persona_name']} wanted to: {t.goal}"]
        for s in _m().TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("n")[:MOST_STEPS]:
            lines.append(f"Step {s.n} ({screen_name(s.title, s.screen)}): saw: {s.see} | thought: {s.think} | did: {s.does}")
        if t.ending:
            lines.append(f"Ending: managed it: {t.managed or '-'}. {t.ending}")
        if first.get("shot"):
            path = shot_path(who, first["trial"], first["step"])
            if path is not None:
                shot = base64.b64encode(path.read_bytes()).decode("ascii")
    lines += ["", "The discussion so far:"]
    for n in d.get("thread") or []:
        reader = n["who"].startswith("guest:") and n["who"][len("guest:"):]
        # A note from somebody the testing run is shared with (`rouh/trialshare.py`), in their own words.
        lines.append(f"{'‹owner›' if n['who'] == 'owner' else ('A person it is shared with, ' + reader) if reader else 'Rouh'}: "
                     f"{n['text']}")
    return "\n".join(lines), shot


async def say(who, number, text: str) -> dict:
    """The owner writes in a problem's thread, and Rouh answers there. The owner's words are kept even when
    Rouh cannot answer just now, and the answer says why."""
    import asyncio

    from rouh import llm, owner

    text = str(text or "").strip()[:4000]
    if not text:
        raise Refused("Write something first.")
    p = await asyncio.to_thread(_problem, who, number)
    await asyncio.to_thread(lambda: _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="owner",
                                                                  kind="said", text=text, at=_now()))
    context, shot = await asyncio.to_thread(_talk_context, who, p)
    content: list[dict] = []
    if shot:
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": shot}})
    content.append({"type": "text", "text": await asyncio.to_thread(owner.say, context + "\n\nAnswer ‹owner›'s last message.", who)})
    system = await asyncio.to_thread(owner.say, TALK, who)
    error = "it said nothing"
    try:
        got = await llm.ask(TALK_USE, system=system, messages=[{"role": "user", "content": content}],
                            max_tokens=900, who=who, read_only=True, timeout=180, subject=f"problem {p.number}")
        reply, model = got.text.strip(), got.model
    except Exception as exc:  # noqa: BLE001 - the owner's words are kept, and the thread says Rouh could not answer
        log.exception("trials: problem %s could not be answered", p.number)
        reply, model = "", ""
        error = str(exc).strip() or type(exc).__name__
    if reply:
        await asyncio.to_thread(lambda: _m().TrialNote.objects.create(**_whose(who), problem_id=p.id, who="rouh",
                                                                      kind="said", text=reply[:6000], model=model[:80],
                                                                      at=_now()))
    out = await asyncio.to_thread(problem, who, number)
    if not reply:
        out["unanswered"] = f"Rouh could not answer just now ({error[:200]}). Your words are kept."
    return out


def feedback_text(who, number) -> str:
    """One problem as a report for Gene therapy: what, where, steps, expected, actual, how to fix, in plain words."""
    d = problem(who, number)
    s = next((x for x in d.get("sightings") or [] if x.get("trial")), None)
    lines = [f"Trials, problem {d['number']}: {d['what']}", "",
             f"Where: {d['screen_name'] or 'somewhere in Rouh'}" + (f" ({d['screen']})" if d["screen"] else ""),
             f"How bad: {HOW_BAD_NAMES.get(d['how_bad'], d['how_bad'])}, seen {d['count']} "
             f"time{'' if d['count'] == 1 else 's'}"]
    if s:
        lines.append(f"Found by {s['persona_name']} in try {s['trial']}, step {s['step']} ({s['job_name']}): "
                     f"/evolution/testing/{s['trial']}")
    for k, label in (("expected", "What should have happened"), ("actual", "What happened"),
                     ("decision", "Fix it like this"), ("fix", "Suggested fix")):
        if d.get(k):
            lines += ["", f"{label}: {d[k]}"]
    quotes = [x for x in d.get("sightings") or [] if x.get("quote")][:3]
    if quotes:
        lines += ["", "In their words:"] + [f"- \"{x['quote']}\" ({x['persona_name'] if x['source'] == 'persona' else 'me'})"
                                            for x in quotes]
    lines += ["", f"The problem's page: /evolution/testing/problem/{d['number']}"]
    return "\n".join(lines)
