"""How likely ‹he› is to send this very draft as it stands: the second circle beside a draft of Mini Me's.

‹owner›, 26 December 2026: "we need to add a second circle with ring and number ... maybe show specically the confidence
for this answer". The first circle says how good past drafts were (`rouh/chief_score.py`); this one speaks of the draft
in the box.

**The drafter's own guess is not the number.** It says how sure it feels (`ChiefDraft.sure`), and on the first 178 drafts
that said nothing: the ones it was surer of were sent unchanged less often than the others. So the number is what happened: of
past drafts like this one, how many ‹he› sent exactly as written. "Like this one" is the same group (a message in a chat, a
message about finished work, "no answer needed"), more so when it is the same kind of message and when the
drafter felt about as sure (`of`). When its feeling comes to mean something, the number follows it by itself.

**It starts low and stays honest.** Every number carries a few made-up cases that mostly went wrong (`PRIOR`), and under
`ENOUGH` real ones it cannot leave red, however sure the drafter feels. So 95 needs more than fifty in a row of a kind that
‹he› sent unchanged.

**What counts.** Sent or loved as it was, or Correct, is a hit. Changed, another choice taken, ‹his› own words, feedback, or
taken back later is a miss. Never counted: a draft ‹he› did not answer, one ‹he› was faster than, one written again from
‹his› feedback, only a file, and one Mini Me sent by itself, unless ‹he› said afterwards that it was wrong: silence is
no yes. Nothing but Mini Me's own cases is read, never ‹his› past chats.
"""
from __future__ import annotations

import math

from . import chief_of_staff as chief

#: The newest cases read, and how far apart two feelings of the drafter may be and still say something of each other.
NEWEST, NEAR = 300, 15.0
#: How much a case of another kind of message counts beside one of the same.
OTHER_KIND = 0.4
#: The made-up cases every number starts from: how many, and how many of them were hits.
PRIOR, PRIOR_HITS = 4.0, 1.0
#: Under this many cases like it, by weight, a number stays under `LOW`, where the circle is red.
ENOUGH, LOW = 20.0, 50
GROUPS = ("chat", "work", chief.NOTHING)
_FIELDS = ("id", "kind", "moment", "sure", "state", "choice", "draft", "final_words", "undone_at", "score", "scored_by")


def group(row: dict) -> str:
    return chief.NOTHING if row["kind"] == chief.NOTHING else "work" if row["moment"] == "work" else "chat"


def outcome(row: dict) -> int | None:
    """1 when the draft was right as it stood, 0 when it was not, None when nothing is known."""
    if row["state"] == "auto":
        return 0 if row["undone_at"] or row["score"] == 0 else None
    if row["state"] != "acted":
        return None
    if row["choice"] == chief.CORRECT:
        return 1
    if row["choice"] in ("before", "file", ""):
        return None
    if row["kind"] == chief.NOTHING:
        # ‹His› own words after "no answer needed" are a miss only when they were about that same matter (`chief_score.keep`).
        return 0 if row["choice"] == "feedback" or row["score"] == 0 else None
    if row["choice"] in ("sent", "loved"):
        return int(not row["undone_at"] and row["final_words"].strip() == row["draft"].strip())
    return 0


def of(row: dict, past: list[tuple[dict, int]]) -> tuple[int, int]:
    """(the confidence, 0 to 99, how many cases of its group it rests on), from cases as `answered` gives them."""
    mine, weight, hits, n = group(row), PRIOR, PRIOR_HITS, 0
    for case, hit in past:
        if group(case) != mine:
            continue
        n += 1
        w = math.exp(-(((case["sure"] or 0) - (row["sure"] or 0)) / NEAR) ** 2) * (1.0 if case["kind"] == row["kind"] else OTHER_KIND)
        weight += w
        hits += w * hit
    sure = int(100 * hits / weight)
    return min(sure, 99 if weight - PRIOR >= ENOUGH else LOW - 1), n


def _cases(who):
    return chief._m().ChiefDraft.objects.filter(**chief._whose(who), again_of=0, ready_at__gt=0)


def answered(who) -> list[tuple[dict, int]]:
    """The newest cases with a known outcome, oldest first."""
    rows = _cases(who).filter(state__in=("acted", "auto")).order_by("-id").values(*_FIELDS)[:NEWEST]
    return [(r, hit) for r in rows if (hit := outcome(r)) is not None][::-1]


def now(who, row) -> dict:
    """{"confidence", "confidence_of"} for a draft just written, as its row keeps them."""
    said = {f: getattr(row, f) for f in _FIELDS}
    sure, n = of(said, answered(who))
    return {"confidence": sure, "confidence_of": n}


def page(who) -> dict:
    """What Settings says of it, counted over the same newest drafts: {"rests": [{"key", "n", "right"}], "drafts",
    "enough", "would": [[confidence, "same" | "changed" | "left"]]}.

    `would` is every draft that would have been at 50 or more when it was written, from only the cases before it, and that
    nothing else would have held back: the page counts them for whatever bar ‹he› moves to."""
    from django.db.models.fields.json import KeyTextTransform
    from django.db.models.functions import Right

    past = answered(who)
    rows = list(_cases(who).order_by("-id").annotate(end=Right(KeyTextTransform("report", "shown"), chief.END_CHARS))
                .values(*_FIELDS, "needs_yes", "reported", "end", "outside")[:NEWEST])[::-1]
    hits = {r["id"]: hit for r, hit in past}
    drafts = [r for r in rows if r["kind"] != chief.NOTHING and r["choice"] != "before" and r["state"] != "auto"]
    before: list[tuple[dict, int]] = []
    would = []
    for r in rows:
        if r["kind"] != chief.NOTHING and r["choice"] != "before" and r["state"] != "auto" and not chief.never_sent(
                r["kind"], r["draft"], r["needs_yes"], r["reported"], r["end"] or "", r["outside"]):
            sure = of(r, before)[0]
            if sure >= LOW:
                hit = hits.get(r["id"])
                would.append([sure, "left" if hit is None else "same" if hit else "changed"])
        if r["id"] in hits:
            before.append((r, hits[r["id"]]))
    return {"rests": [{"key": g, "n": sum(1 for r, _h in past if group(r) == g), "right": sum(h for r, h in past if group(r) == g)}
                      for g in GROUPS],
            "drafts": len(drafts), "enough": int(ENOUGH), "would": would}


__all__ = ["ENOUGH", "GROUPS", "LOW", "answered", "group", "now", "of", "outcome", "page"]
