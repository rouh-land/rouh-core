"""What a try found, put on the list of problems: a new problem, or one already there seen again, as the model judges."""
from __future__ import annotations

from .common import MATCH_USE, _cut, _json_in, _m, _now, _number_next, _whose, log, screen_name
from .problem_list import _worse

MATCH = """You keep a list of usability problems people had with an app. You are given the open problems already on the list, each with its number, its screen and what it is, and new problems just found, each with its index, its screen and what it is.

For each new problem, say whether it is the same problem as one already on the list: the same screen (or the same thing on every screen) and the same issue, even in other words. If two new problems are the same issue as each other, say so too. A different issue on the same screen is not the same problem.

For each new problem that is not the same as one on the list, also suggest how to fix it: one or two plain sentences saying what to change on the screen so the person would not trip, such as: Put the word Save on the button, and say what it saves. Leave "fix" empty for one that is the same as another.

Answer with JSON alone: {"matches": [{"new": 0, "same_as": 12 or null, "same_as_new": an earlier new index or null, "fix": "how to fix it, or an empty string"}]}"""


async def _matches(who, new: list[dict], open_rows: list) -> list[dict]:
    """For each new problem: the open problem it is the same as, or an earlier new one, by the Smart model;
    or by the same screen and the same words when it cannot be asked."""
    from rouh import llm

    plain = [{"new": i, "same_as": next((p.number for p in open_rows if p.screen == f["screen"]
                                         and p.what.lower() == f["what"].lower()), None),
              "same_as_new": next((j for j in range(i) if new[j]["screen"] == f["screen"]
                                   and new[j]["what"].lower() == f["what"].lower()), None), "fix": ""}
             for i, f in enumerate(new)]
    if not new:
        return []
    listed = "\n".join(f"Problem {p.number} on {p.screen_name or p.screen}: {p.what}" for p in open_rows[:80]) or "(none)"
    fresh = "\n".join(f"New {i} on {f['screen_name'] or f['screen']}: {f['what']} (said: {f['said'][:200]})"
                      for i, f in enumerate(new))
    try:
        answer = await llm.ask(MATCH_USE, system=MATCH, max_tokens=1200, who=who, read_only=True, timeout=120,
                               messages=f"Open problems on the list:\n{listed}\n\nNew problems:\n{fresh}")
    except Exception:  # noqa: BLE001 - matched by their words instead, never lost
        log.exception("trial problems could not be matched by the model")
        return plain
    got = (_json_in(answer.text) or {}).get("matches")
    if not isinstance(got, list):
        return plain
    numbers = {p.number for p in open_rows}
    out = []
    for i in range(len(new)):
        m = next((g for g in got if isinstance(g, dict) and g.get("new") == i), {}) or {}
        same = m.get("same_as") if m.get("same_as") in numbers else None
        twin = m.get("same_as_new") if isinstance(m.get("same_as_new"), int) and 0 <= m.get("same_as_new") < i else None
        out.append({"new": i, "same_as": same, "same_as_new": twin, "fix": _cut(m.get("fix"), 800)})
    return out


async def _put_on_list(who, t) -> list[dict]:
    """Every problem the trial's steps named, on the list: a new problem, or a sighting of one already there."""
    import asyncio

    M = _m()

    def gather():
        # bounded: one try's own steps, 90 at most.
        steps = list(M.TrialStep.objects.filter(trial_id=t.id, **_whose(who)).order_by("n"))
        new = []
        for s in steps:
            for f in s.found or []:
                new.append({**f, "step": s.n, "screen": s.screen, "screen_name": screen_name(s.title, s.screen)})
        keys = {f["screen"] for f in new}
        # Every problem not fixed, set aside ones too: one seen again is counted, never written twice. One a wave of
        # fixes fixed is in too: met again, it is opened again rather than written down a second time.
        from django.db.models import Q

        # bounded: the problems not fixed on the screens one try went through.
        open_rows = list(M.TrialProblem.objects.filter(**_whose(who), screen__in=keys).filter(
            Q(status="open") | Q(status="closed", closed_wave__isnull=False)))
        return new, open_rows

    new, open_rows = await asyncio.to_thread(gather)
    matches = await _matches(who, new, open_rows)

    def write():
        by_number = {p.number: p for p in open_rows}
        made: dict[int, object] = {}
        out = []
        for m in matches:
            f = new[m["new"]]
            now = _now()
            row = by_number.get(m["same_as"]) if m["same_as"] else made.get(m["same_as_new"]) if m["same_as_new"] is not None else None
            if row is None:
                for _ in range(5):
                    from django.db import IntegrityError, transaction

                    try:
                        with transaction.atomic():
                            row = M.TrialProblem.objects.create(
                                **_whose(who), number=_number_next(M.TrialProblem, who), screen=f["screen"],
                                screen_name=_cut(f["screen_name"], 200), what=f["what"], how_bad=f["how_bad"],
                                source="persona", personas=[t.persona], gene=t.gene, count=1, first_at=now, last_at=now,
                                expected=_cut(f.get("expected"), 600), actual=_cut(f.get("happened"), 600),
                                fix=_cut(m.get("fix"), 800))
                        break
                    except IntegrityError:
                        continue
            else:
                if row.status == "closed":
                    row.status, row.closed_at, row.closed_by, row.closed_wave = "open", None, None, None
                    row.closed_note = _cut(f"Opened again: trial {t.number} met it again.", 400)
                    row.save(update_fields=["status", "closed_at", "closed_by", "closed_wave", "closed_note"])
                row.count += 1
                row.last_at = now
                row.how_bad = _worse(row.how_bad, f["how_bad"])
                if t.persona not in (row.personas or []):
                    row.personas = list(row.personas or []) + [t.persona]
                # What was expected and what happened, kept from the first sighting that said them.
                row.expected = row.expected or _cut(f.get("expected"), 600)
                row.actual = row.actual or _cut(f.get("happened"), 600)
                row.save(update_fields=["count", "last_at", "how_bad", "personas", "expected", "actual"])
            made[m["new"]] = row
            M.TrialSighting.objects.create(**_whose(who), problem_id=row.id, trial_id=t.id, step=f["step"],
                                           quote=f["said"], how_bad=f["how_bad"], source="persona", persona=t.persona,
                                           at=now)
            out.append({"problem_id": row.id, "number": row.number, "how_bad": f["how_bad"], "verdict": row.verdict})
        return out

    return await asyncio.to_thread(write)
