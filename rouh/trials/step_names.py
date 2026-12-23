"""A short name for each step of a try."""
from __future__ import annotations

import re

from .common import NAME_USE, _cut, _json_in, _m, _whose, screen_name
from .lookup import _trial

NAMES = """You name the steps of a usability test. A made-up person tried an app one screen at a time, and for each step you are given what they saw, what they thought and what they did. Give each step a short name, 2 to 6 plain words, for what the person was doing or trying at that step, the way a colleague would say it, such as "First screen", "Looking for the memory link", "Figuring out what the orb is", "Opening the Rules page". Names of neighbouring steps should differ where the steps differ. Answer with one JSON object and nothing else: {"names": {"1": "...", "2": "..."}}, one for every step you are given."""


def _step_name(value) -> str:
    name = re.sub(r"\s+", " ", str(value or "")).strip().strip("\"'.").strip()
    return _cut(name[:1].upper() + name[1:], 80) if name else ""


async def name_steps(who, number) -> dict:
    """Every step of a try that has no name yet is named, by one model call, and the names kept: so a try from
    before the tester named its steps reads step by step as well. Answers {"names": {n: name}}."""
    import asyncio

    from rouh import llm

    t = await asyncio.to_thread(_trial, who, number)

    def gather():
        # bounded: one try's own steps, 90 at most.
        return list(_m().TrialStep.objects.filter(trial_id=t.id, **_whose(who), name="").order_by("n"))

    steps = await asyncio.to_thread(gather)
    if not steps:
        return {"names": {}}
    lines = []
    for s in steps:
        lines.append(f"Step {s.n}, on the screen \"{screen_name(s.title, s.screen)}\":\n  Saw: {_cut(s.see, 400)}\n"
                     f"  Thought: {_cut(s.think, 500)}\n  Did: {_cut(s.does, 200)}")
    text = f"What they wanted: {t.goal}\n\n" + "\n\n".join(lines)
    answer = await llm.ask(NAME_USE, system=NAMES, messages=[{"role": "user", "content": text}], max_tokens=2000,
                           who=who, subject=f"trial {t.number}, naming its steps", timeout=120)
    got = _json_in(answer.text) or {}
    names = got.get("names") if isinstance(got.get("names"), dict) else {}
    out = {}

    def write():
        for s in steps:
            name = _step_name(names.get(str(s.n)) or names.get(s.n))
            if name:
                _m().TrialStep.objects.filter(id=s.id, name="").update(name=name)
                out[s.n] = name

    await asyncio.to_thread(write)
    return {"names": out}
