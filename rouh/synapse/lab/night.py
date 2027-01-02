"""A night that tries an idea where its worker cannot reach the database (Petar, 28 December 2026).

In the containers a worker is kept off the database network and holds no password and no key, on purpose, so
from 1 November to 28 December 2026 no night tried anything. A worker still cannot measure here, and nothing it
writes is ever run beside the database to be tried. The work is split instead:

1. **The core measures what runs now** (`BEFORE`): the 103 questions, and the current, time and as-of set.
2. **A worker thinks** (`IDEA`): one run in its own checkout, told the numbers and never the questions' words. It
   answers with **settings**: names and values of the numbers a question is searched and packed by
   (`numbers.NUMBERS`), checked here against a short list (`triable`). A setting is data, never code. An idea that
   needs code is first built behind a new number that starts off, and lands the way every change does, through the
   protected core's checks; only then is it switched on here, for the test's own questions alone.
3. **The core compares** (`TRYING`): each question asked both ways minutes apart, on the same frozen copy, then
   answered and judged on the owner's Claude plan. Where both ways hand over the very same text there is nothing
   to compare, so nothing is asked: the judge's own wobble cannot count for or against an idea.
4. **Code decides** (`verdict`), never the worker. Kept: the settings go onto Synapse Master and the frozen copy,
   with what they were on the attempt. Discarded: nothing changed.

**A restart loses at most a question.** Every answer is a line of `rows.jsonl` as soon as it is there, and
where the night has got to is `state.json`, in the night's own folder of the data directory. `beat` carries on
whatever a restart stopped. Until this, a night measured in a thread for close to an hour, 50 minutes of it
waiting for a paid batch, and every landing in that hour threw all of it away: five nights of seven in the week of
21 December.

**No paid call.** The questions' vectors are kept from the pass that measures what runs now and used again for the
comparison; answers and verdicts go to the plan; an idea that makes a question cost anything is refused.

**The owner's plan comes first.** Past the share of the Claude plan memory leaves to its owner (`plan_state.HOLD`) no
question is asked, so a night cannot measure. That is a limit doing its work, not a fault: the night waits when the
plan is new again within `ROOM_HOURS`, and else ends at once as held off, with the reason, and the next night tries
again (`_no_room`). On 31 December 2026 a night tried 18 times in two hours against a plan 65% used, and was then
called failed. That nothing is measured for too long is still a failure (`health.HELD_DAYS`).

**Every question is searched by meaning too, or it is not measured** (`vectors.needed`). On 2 January 2027 Voyage
refused the key for every question, each went on with words alone, and the night was taken for an 11 point fall in
recall and judged an idea by it. A key that is refused now has the whole night asked with the model on this machine,
of the same space (`vectors.stand_in`), which the attempt says (`_stand_in`) and the drift check compares only with
nights asked the same way. A night from before that was searched by words alone is no measurement (`by_words`).

The benchmark itself (`evalbench.py`, `evaluate.py`) is used as it is and not changed, so its fingerprint holds.
"""
from __future__ import annotations

import concurrent.futures
import contextlib
import hashlib
import json
import logging
import math
import os
import random
import statistics
import threading
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from .. import datasets, db, evalbench, evaluate, numbers
from . import improvements

log = logging.getLogger("rouh.synapse.nightly")

BEFORE, IDEA, TRYING, DONE = "before", "idea", "trying", "done"
#: How many beats a part that stopped is tried again on, and how many when the plan or the database would not answer.
STOPS_MOST, WAITS_MOST = 4, 18
#: Questions at once, as the benchmark asks them.
AT_ONCE = evalbench.PARALLEL
#: How many times a question is asked again when it failed (the plan is full, the database started again).
TRIES = 4
#: A pass that still has more failed questions than this is not a measurement.
FAILED_MOST = 3
#: Answers drawn for each way of a question whose text differs: first this many, and then, only when the result
#: is promising and not yet sure, this many in all.
DRAWS, DRAWS_MOST = 2, 4
#: Times the two ways are asked for their speed, turn about.
ROUNDS = 2
#: How long the worker has to propose something, in hours, and how many workers a night starts at most.
IDEA_HOURS, WORKERS_MOST = 4, 2
#: A night whose core has written nothing for this many minutes is not being worked on (`owns`).
QUIET_MINUTES = 90
#: Between two beats, in seconds.
BEAT = 180
#: How long after it began a night still waits for room on the owner's Claude plan, in hours.
ROOM_HOURS = 8

# --- what may be tried ---------------------------------------------------------------------------

#: The groups of numbers a question is searched, walked and packed by. Everything else (reading, links, dreaming,
#: models, the judge) would change what is stored, what is paid or the test itself.
GROUPS = ("Search", "Traversal")
#: Of those, the ones a night may not try: they pay for a model, need every item embedded or indexed again, or do
#: nothing to what a chat is handed.
NEVER = {"embed_model", "embed_documents_with", "embed_queries_with", "words_backend", "understand_for_models",
         "extra_recalls", "raw_open_max", "raw_open_tokens", "budget_background", "background_seconds", "pack_days",
         "context_first", "context_boost", "plain_when_named"}
SETTINGS_MOST = 4


def triable() -> dict[str, numbers.Number]:
    return {n.key: n for n in numbers.NUMBERS if n.group in GROUPS and n.key not in NEVER}


def checked(changes, now: dict) -> dict:
    """The worker's settings as numbers Synapse knows, each in its range and different from now, or ValueError."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("settings is an object of setting names and values, at least one.")
    if len(changes) > SETTINGS_MOST:
        raise ValueError(f"One idea moves at most {SETTINGS_MOST} settings.")
    may, out = triable(), {}
    for key, value in changes.items():
        if key not in may:
            raise ValueError(f"{key} is not a setting a night may try. The ones it may: {', '.join(sorted(may))}.")
        if may[key].kind == "text" or not isinstance(value, (bool, int, float, str)):
            raise ValueError(f"{key} takes one plain value.")
        try:
            out[key] = numbers.clean(key, value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key}: {exc}") from None
        if isinstance(out[key], float) and not math.isfinite(out[key]):
            raise ValueError(f"{key} takes a finite number.")
    if all(now.get(k) == v for k, v in out.items()):
        raise ValueError("That is what runs now: nothing would change.")
    return out


# --- the night's own folder ------------------------------------------------------------------------

def folder(org: str, user: str, number) -> Path:
    from ...config import config

    whose = hashlib.sha256(f"{org}/{user}".encode()).hexdigest()[:12]
    return Path(config.data_dir) / "synapse" / "nights" / f"{whose}-{int(number)}"


def state(org: str, user: str, number) -> dict:
    try:
        return json.loads((folder(org, user, number) / "state.json").read_text())
    except (OSError, ValueError):
        return {}


_writing = threading.RLock()


def put(org: str, user: str, number, **fields) -> dict:
    with _writing:
        where = folder(org, user, number)
        where.mkdir(mode=0o700, parents=True, exist_ok=True)
        now = {**state(org, user, number), **fields, "at": time.time()}
        part = where / "state.json.part"
        part.write_text(json.dumps(now, default=str))
        os.replace(part, where / "state.json")
        return now


def by_words(row: dict) -> str:
    """Why this night measured nothing though it has figures, or "": most of its questions were searched by words
    alone. Since 2 January 2027 a night says its questions were all searched by meaning (`by_meaning`). Of one before
    that, the vectors it kept say it: one for each question, or only the dozen its warming up made (`_warm`)."""
    org, user, number = row["org_id"], row["user_id"], row["number"]
    where = folder(org, user, number)
    with contextlib.suppress(OSError):
        if state(org, user, number).get("by_meaning"):
            return ""
        asked = sum(1 for k in Rows(where, make=False).rows if k[:2] == ("pack", "before"))
        made = set()
        with contextlib.suppress(FileNotFoundError), open(where / "vectors.jsonl") as fh:
            made = {line.split('", [', 1)[0] for line in fh if line.strip()}
        if len(made) * 2 < asked:
            return (f"its questions were searched by words alone: a meaning vector was made for {len(made)} of {asked}, "
                    "so its figures are not comparable")
    return ""


class Rows:
    """What the night has measured so far, a line at a time, read back after a restart."""

    def __init__(self, where: Path, make: bool = True) -> None:
        """`make` False only reads what is there."""
        self.path = where / "rows.jsonl"
        if make:
            where.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.rows: dict[tuple, dict] = {}
        self._lock = threading.Lock()
        cut = False
        with contextlib.suppress(OSError):
            text = self.path.read_text()
            cut = bool(text) and not text.endswith("\n")
            for line in text.splitlines():
                with contextlib.suppress(ValueError, KeyError):      # a line a restart cut in half
                    r = json.loads(line)
                    self.rows[tuple(r["_key"])] = r
        if cut and make:
            with open(self.path, "a") as fh:
                fh.write("\n")

    def begin_again(self) -> None:
        """Nothing measured yet: what was asked with one model is never mixed with what is asked with another."""
        with self._lock:
            self.path.unlink(missing_ok=True)
            self.rows.clear()

    def get(self, *key) -> dict | None:
        return self.rows.get(tuple(str(k) for k in key))

    def add(self, key: tuple, row: dict) -> None:
        key = tuple(str(k) for k in key)
        with self._lock:
            with open(self.path, "a") as fh:
                fh.write(json.dumps({**row, "_key": key}, default=str) + "\n")
            self.rows[key] = row


# --- asking ------------------------------------------------------------------------------------------

def _all(todo: list, one, *, tries: int = TRIES) -> list[str]:
    """Do `one(x)` for each, `AT_ONCE` at a time, and again for those that failed. Returns why the rest failed."""
    left, why = list(todo), []
    for turn in range(tries):
        if not left:
            return []
        if turn:
            time.sleep(min(300, 20 * 3 ** (turn - 1)))

        def safely(x):
            from django.db import connection

            try:
                one(x)
                return None
            except Exception as exc:  # noqa: BLE001 - asked again, and said when it still fails
                return x, f"{type(exc).__name__}: {exc}"[:300]
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
            bad = [b for b in pool.map(safely, left) if b]
        left, why = [b[0] for b in bad], [b[1] for b in bad]
    return why


#: The label of a question asked and thrown away (`_warm`).
WARMING = "warming"


def _retrieve(ds: dict, q: dict, override: dict, label: str) -> dict:
    """One question searched and packed as a chat's `synapse_query` is, and what it handed over. One that is
    measured fails when its vector cannot be made; one asked only to warm the search up does not."""
    from .. import recall, vectors

    s = datasets.settings(ds, override)
    with contextlib.nullcontext() if label == WARMING else vectors.needed():
        row = evaluate.ask_one(ds, s, q, {"label": label, "override": override}, evalbench.MemTrace(ds["id"]),
                               judge_it=False)
    if row.get("error"):
        raise RuntimeError(row["error"])
    pack = (db.row("SELECT pack FROM synapse.query WHERE id = %s", (row["query"],)) or {}).get("pack") or {}
    gold = set(q.get("gold") or [])
    handed = {i["id"] for i in pack.get("items") or []}
    found = set(pack.get("gathered") or []) | handed
    row["found_recall"] = round(len(gold & found) / len(gold), 4) if gold and not q.get("forbidden") else None
    row["text_id"] = hashlib.sha256(recall.handed_text(pack).encode()).hexdigest()[:20]
    row["set"], _, row["grp"] = (q.get("grp") or "").partition("/")
    row.pop("text", None)                          # the question's own words stay in the database
    return row


#: What an answer keeps on its line: numbers and where it lost its value, never its words.
KEPT = ("answer_correctness", "citation_correctness", "abstained", "wholly_right", "lost_at")


def _answer(ds: dict, q: dict, row: dict) -> dict:
    got = evalbench._plan_answer(ds, datasets.settings(ds, evalbench.PINNED), q, row)
    return {k: got.get(k) for k in KEPT}


def _warm(ds: dict, qs: list[dict]) -> None:
    """A few questions asked and thrown away first, their vectors made by the free model on this machine: the first
    after a quiet hour waits 8 to 13 seconds for the search's indexes to come off the disk, and with 103 questions
    the sixth slowest is the "slowest 5%", so four of those moved the figure by themselves (28 December 2026)."""
    from .. import vectors

    with vectors.lab_choice(ds["id"], queries="voyage-4-nano"):
        for _ in range(2):
            _all(qs[:: max(1, len(qs) // 12)], lambda q: _retrieve(ds, q, dict(evalbench.PINNED), WARMING), tries=1)


def _questions(ds: dict) -> list[dict]:
    bench = evalbench.load()
    evalbench.install(ds, bench)
    return [q for q in evaluate.questions(ds) if (q.get("grp") or "").split("/", 1)[0] in evalbench.SETS]


# --- the measures ------------------------------------------------------------------------------------

def _mean(values) -> float | None:
    got = [float(v) for v in values if v is not None]
    return sum(got) / len(got) if got else None


def drawn(rows: Rows, q: dict, row: dict) -> dict:
    """A question's answers so far for the text it was handed, as their averages. Those drawn for the comparison
    win over the first pass's, which the idea was chosen from: a question that failed that once by chance would do
    better the next time whatever the idea did."""
    if q.get("forbidden"):
        return {"wholly": 0.0 if row.get("leaked") else 1.0, "answer": None, "citation": None, "n": 1, "lost_at": ""}
    got = [a for n in range(DRAWS_MOST) if (a := rows.get("again", q["id"], row["text_id"], n))]
    got = got or [a for a in [rows.get("answer", q["id"], row["text_id"], 0)] if a]
    lost = [a["lost_at"] for a in got if a.get("lost_at")]
    return {"wholly": _mean([1.0 if a.get("wholly_right") else 0.0 for a in got]),
            "answer": _mean([a.get("answer_correctness") for a in got]),
            "citation": _mean([a.get("citation_correctness") for a in got]), "n": len(got),
            "lost_at": lost[0] if len(lost) * 2 > len(got) else ""}


def measured(ds: dict, qs: list[dict], rows: Rows, way: str) -> dict:
    """One way's measures, in the shape every attempt's before and after has (`evalbench.measures`)."""
    s = datasets.settings(ds, evalbench.PINNED)
    out = []
    for q in qs:
        r = rows.get("pack", way, q["id"], 0)
        if not r:
            out.append({"question": q["id"], "error": "not measured", "set": (q.get("grp") or "").split("/")[0]})
            continue
        d = drawn(rows, q, r)
        out.append({**r, "answer_correctness": d["answer"], "citation_correctness": d["citation"],
                    "lost_at": d["lost_at"], "_wholly": d["wholly"]})
    summary = {}
    for part in ("combined", *evalbench.SETS):
        mine = [r for r in out if part == "combined" or r["set"] == part]
        got = evalbench._summary(mine, s)
        wholly = [r["_wholly"] for r in mine if r.get("_wholly") is not None]
        got["wholly_right"] = round(sum(wholly) / len(wholly), 4) if wholly else None
        got["right"] = round(sum(1.0 if r.get("answer_correctness") is None and not r.get("leaked") and r.get("forbidden")
                                 else float((r.get("answer_correctness") or 0) >= 0.999) for r in mine))
        found = _mean([r.get("found_recall") for r in mine])
        got["found"] = round(found, 4) if found is not None else None
        got["lost"] = {k: sum(1 for r in mine if r.get("lost_at") == k) for k in evalbench.LOST}
        summary[part] = got
    return evalbench.measures({"summary": summary, "benchmark": evalbench.NAME, "version": evalbench.load()["version"],
                               "fingerprint": evalbench.fingerprint(), "synapse_code": evalbench.synapse_code(),
                               "answered_on": "plan", "rows": out})


def _p(values: list[float], share: float) -> float | None:
    got = sorted(values)
    return got[min(len(got) - 1, int(round(share * (len(got) - 1))))] if got else None


def _paired(pairs: list[tuple]) -> tuple[float, float]:
    """(the average gain of b over a, its standard error), over the questions that have both."""
    gaps = [float(b) - float(a) for a, b in pairs if a is not None and b is not None]
    if len(gaps) < 2:
        return 0.0, 0.0
    return sum(gaps) / len(gaps), statistics.stdev(gaps) / math.sqrt(len(gaps))


def _slower_sure(qs: list[dict], rows: Rows) -> dict:
    """How often the idea is the slower one when the questions are drawn again by chance, 0 to 1, for the median and
    the slowest 5%. The slowest 5% of 206 lookups is ten of them, and on a busy machine it moved by a third between
    two ways that search alike (the first night this ran, 28 December 2026)."""
    took = []
    for q in qs:
        got = {way: [float(r["ms_pack"]) for n in range(ROUNDS) if (r := rows.get("pack", way, q["id"], n))
                     and r.get("ms_pack") is not None] for way in ("now", "idea")}
        if got["now"] and got["idea"]:
            took.append(got)
    if not took:
        return {"p50_ms": 0.5, "p95_ms": 0.5}
    chance, slower = random.Random(1), {"p50_ms": 0.0, "p95_ms": 0.0}
    for _ in range(DRAWN_AGAIN):
        some = chance.choices(took, k=len(took))
        now, idea = ([ms for g in some for ms in g[way]] for way in ("now", "idea"))
        for k, share in (("p50_ms", 0.5), ("p95_ms", 0.95)):
            a, b = _p(now, share), _p(idea, share)
            slower[k] += (1.0 if b > a else 0.5 if b == a else 0.0) / DRAWN_AGAIN
    return {k: round(v, 3) for k, v in slower.items()}


def compared(qs: list[dict], rows: Rows) -> dict:
    """The idea beside what runs now, question by question: the gain in each measure with how sure it is, and the
    speed of the two over the same minutes."""
    pairs = []
    for q in qs:
        a, b = rows.get("pack", "now", q["id"], 0), rows.get("pack", "idea", q["id"], 0)
        if a and b:
            pairs.append((q, a, b, drawn(rows, q, a), drawn(rows, q, b)))
    out: dict = {"questions": len(pairs), "changed": sum(1 for p in pairs if p[1]["text_id"] != p[2]["text_id"]),
                 "leaks": sum(len(p[2].get("leaked") or []) for p in pairs),
                 "cost": round(sum(float(p[2].get("cost") or 0) for p in pairs), 6), "gains": {}}
    for part in ("all", *evalbench.SETS):
        mine = [p for p in pairs if part == "all" or p[1]["set"] == part]
        out["gains"][part] = {
            "wholly_right": _paired([(p[3]["wholly"], p[4]["wholly"]) for p in mine]),
            "answer": _paired([(p[3]["answer"], p[4]["answer"]) for p in mine]),
            "citation": _paired([(p[3]["citation"], p[4]["citation"]) for p in mine]),
            "recall": _paired([(p[1].get("recall"), p[2].get("recall")) for p in mine]),
            "found": _paired([(p[1].get("found_recall"), p[2].get("found_recall")) for p in mine])}
    speed = {}
    for way in ("now", "idea"):
        took = [float(r["ms_pack"]) for q in qs for n in range(ROUNDS)
                if (r := rows.get("pack", way, q["id"], n)) and r.get("ms_pack") is not None]
        speed[way] = {"p50_ms": statistics.median(took) if took else None, "p95_ms": _p(took, 0.95)}
    out["speed"], out["slower_sure"] = speed, _slower_sure(qs, rows)
    out["tokens"] = [_mean([p[1].get("handed_tokens") for p in pairs]), _mean([p[2].get("handed_tokens") for p in pairs])]
    return out


#: A gain in answers worth keeping, as a share of the questions, and how many standard errors make it sure.
GAIN, SURE = 0.02, 1.64
#: A loss smaller than this is not one, however sure.
LOSS = 0.01
FASTER, SLOWER, SLOWER_MS, MORE_TOKENS = 0.10, 0.10, 100, 0.20
#: How sure a change in speed must be, as a share of the times the questions are drawn again, and how often they are.
SPEED_SURE, DRAWN_AGAIN = 0.95, 1000


def verdict(c: dict) -> dict:
    """{"keep", "why", "unsure"}: the rules of the night, in code, so the worker that had the idea never judges it."""
    all_, speed, stops = c["gains"]["all"], c["speed"], []
    if c["leaks"]:
        stops.append(f"it handed over {c['leaks']} item{'s' if c['leaks'] != 1 else ''} somebody may not read")
    if c["cost"] > 0:
        stops.append("it made questions cost money")
    names = {"wholly_right": "answers wholly right", "answer": "key facts in the answers", "citation": "citations that hold up"}
    for part in evalbench.SETS:
        for k, words in names.items():
            gain, err = c["gains"][part][k]
            if gain < -LOSS and -gain > SURE * err:
                stops.append(f"{words} fell {-100 * gain:.1f} points on the {improvements.SET_NAMES[part].lower()}")
    a, b = speed["now"], speed["idea"]
    slower = [(b[k] or 0) - (a[k] or 0) for k in ("p50_ms", "p95_ms")]
    for k, words, by in (("p50_ms", "the usual lookup", slower[0]), ("p95_ms", "the slowest lookups", slower[1])):
        if a[k] and by > SLOWER * a[k] and by > SLOWER_MS and c["slower_sure"][k] >= SPEED_SURE:
            stops.append(f"{words} got {by:.0f} ms slower")
    if c["tokens"][0] and c["tokens"][1] > c["tokens"][0] * (1 + MORE_TOKENS):
        stops.append(f"it hands over {100 * (c['tokens'][1] / c['tokens'][0] - 1):.0f}% more text")
    better, promising = [], False
    for k in ("wholly_right", "answer"):
        gain, err = all_[k]
        if gain >= GAIN and gain > SURE * err:
            better.append(f"{names[k]} rose {100 * gain:.1f} points")
        elif gain >= GAIN:
            promising = True
    if all(a[k] and b[k] <= a[k] * (1 - FASTER) for k in ("p50_ms", "p95_ms")) and -slower[0] > 50 \
            and c["slower_sure"]["p50_ms"] <= 1 - SPEED_SURE:
        # Faster counts only where the answers did not get worse, however unsure the loss is.
        if all(c["gains"]["all"][k][0] >= -LOSS / 2 for k in names):
            better.append(f"lookups got {-slower[0]:.0f} ms faster")
    if stops:
        return {"keep": False, "unsure": False, "why": "; ".join(stops)}
    if better:
        return {"keep": True, "unsure": False, "why": "; ".join(better)}
    if not c["changed"]:
        return {"keep": False, "unsure": False, "why": "it changed nothing any question was handed"}
    gain, err = all_["wholly_right"]
    return {"keep": False, "unsure": promising, "why": (
        f"answers wholly right moved {100 * gain:+.1f} points, "
        + ("which is not sure enough to be more than chance" if promising else "too little to keep it for"))}


# --- the core's two parts of a night ------------------------------------------------------------------

class Unmeasured(RuntimeError):
    """The pass did not measure, and the message says why."""


def _enough(why: list[str], what: str) -> None:
    if len(why) > FAILED_MOST:
        raise Unmeasured(f"{len(why)} questions could not be {what}: {why[0]}")


def before(org: str, user: str, number) -> dict:
    """What runs now, measured and written onto the attempt."""
    from .. import health, vectors

    where = folder(org, user, number)
    rows = Rows(where)
    ds = evalbench.frozen(org, user)
    qs = _questions(ds)
    override = dict(evalbench.PINNED)

    def pack(q):
        rows.add(("pack", "before", q["id"], 0), _retrieve(ds, q, override, "benchmark"))
        put(org, user, number)

    todo = [q for q in qs if not rows.get("pack", "before", q["id"], 0)]
    instead = state(org, user, number).get("stand_in") or ""
    if todo and not instead:
        try:
            instead, why = vectors.stand_in(ds)
        except Exception as exc:  # noqa: BLE001 - tried again on the next beats, and said when it stays so
            raise Unmeasured(f"no question can be searched by meaning now: {type(exc).__name__}: {exc}"[:400]) from exc
        if instead:
            log.warning("the nightly Synapse attempt %s asks its questions with %s: %s", number, instead, why)
            rows.begin_again()
            todo = qs
            put(org, user, number, stand_in=instead, stand_in_why=why)
    if todo:
        _warm(ds, qs)
        # Made anew here, as every night before made them, and used again when the idea is compared.
        with vectors.lab_choice(ds["id"], queries=instead or None), \
                vectors.kept(ds["id"], where / "vectors.jsonl", fresh=True):
            _enough(_all(todo, pack), "searched")
        put(org, user, number, by_meaning=True)
    _answers(org, user, number, ds, qs, rows)
    got = measured(ds, qs, rows, "before")
    got.update(_current(org, user, number, rows))
    if instead:
        got.update(_stand_in=instead, _stand_in_why=state(org, user, number).get("stand_in_why") or "")
    bad = health.measured_badly(got)
    if bad:
        raise Unmeasured(bad)
    only = (improvements.one(org, user, number) or {}).get("mode") == "baseline"
    improvements.update(org, user, number, {"before": got, "benchmark": got["_benchmark"], "spend_usd": 0, **({
        "outcome": "baseline", "chosen": "measure only", "conclusion": "Only measured, as it was asked to be."}
        if only else {})})
    put(org, user, number, phase=DONE if only else IDEA, idea_since=time.time())
    return got


def _answers(org: str, user: str, number, ds: dict, qs: list[dict], rows: Rows) -> None:
    """The first pass's texts answered and judged, once each."""
    todo = [(q, r, "answer", 0) for q in qs if not q.get("forbidden") and (r := rows.get("pack", "before", q["id"], 0))]
    _draw(org, user, number, ds, rows, todo)


def _answers_both(org: str, user: str, number, ds: dict, qs: list[dict], rows: Rows, draws: int) -> None:
    """Both ways' texts answered and judged `draws` times each where they differ. Where they do not, there is
    nothing to compare, and one answer is enough for the figures, the first pass's when it was the same text."""
    todo = []
    for q in qs:
        now, idea = (rows.get("pack", way, q["id"], 0) for way in ("now", "idea"))
        if q.get("forbidden") or not now or not idea:
            continue
        if now["text_id"] == idea["text_id"]:
            todo.append((q, now, "answer", 0))
        else:
            todo += [(q, r, "again", n) for n in range(draws) for r in (now, idea)]
    _draw(org, user, number, ds, rows, todo)


def _draw(org: str, user: str, number, ds: dict, rows: Rows, todo: list[tuple]) -> None:
    def one(x):
        q, r, kind, n = x
        rows.add((kind, q["id"], r["text_id"], n), _answer(ds, q, r))
        put(org, user, number)

    _enough(_all([x for x in todo if not rows.get(x[2], x[0]["id"], x[1]["text_id"], x[3])], one),
            "answered on the Claude plan")


def _current(org: str, user: str, number, rows: Rows) -> dict:
    """The current, time and as-of set on live Master, answered on the plan like the rest. Until 28 December 2026
    its 14 questions went through a paid batch that kept the night waiting for 50 of its 56 minutes."""
    from .. import master

    ds = master.of(org, user)
    if not ds or not evalbench.current_available():
        return {}
    bench = json.loads(evalbench._current_manifest().read_text())
    try:
        ids = evalbench._install_current(ds, bench)
    except ValueError as exc:
        # Master let go of an item a question is about: said, and the night goes on without the set.
        return {"_current_off": str(exc)[:300]}
    by_id = {q["id"]: q for q in evaluate.questions(ds)}
    pairs = [(e, by_id[ids[str(e["id"])]]) for e in bench["sets"]["current"] if ids.get(str(e["id"])) in by_id]

    def one(pair):
        e, q = pair
        row = _retrieve(ds, q, dict(evalbench.PINNED), "benchmark current")
        pack = (db.row("SELECT pack FROM synapse.query WHERE id = %s", (row["query"],)) or {}).get("pack") or {}
        row["stale_shown"] = evalbench.stale_shown(pack, set(evaluate._resolve(ds, e.get("stale") or [])))
        row.update(_answer(ds, q, row))
        rows.add(("current", e["id"]), row)
        put(org, user, number)

    why = _all([p for p in pairs if not rows.get("current", p[0]["id"])], one)
    got = [r for p in pairs if (r := rows.get("current", p[0]["id"]))]
    if len(why) > FAILED_MOST or not got:
        return {"_current_off": (why or ["no question of it could be asked"])[0]}
    summary = evalbench._summary(got, datasets.settings(ds, evalbench.PINNED))
    summary["stale_shown"] = sum(1 for r in got if r.get("stale_shown"))
    summary["errors"] = len(why)
    return {f"current.{k}": v for k, v in summary.items() if k != "errors" or v}


def trying(org: str, user: str, number) -> dict:
    """The idea beside what runs now: asked both ways turn about, answered where the texts differ, and decided."""
    from .. import heldout, vectors

    where = folder(org, user, number)
    st = state(org, user, number)
    idea = st["idea"]
    rows = Rows(where)
    ds = evalbench.frozen(org, user)
    heldout.plan_model(org)
    qs = _questions(ds)
    ways = {"now": dict(evalbench.PINNED), "idea": {**idea["settings"], **evalbench.PINNED}}

    def both(x):
        q, n, order = x
        for way in order:
            if not rows.get("pack", way, q["id"], n):
                rows.add(("pack", way, q["id"], n), _retrieve(ds, q, ways[way], "nightly idea"))
        put(org, user, number)

    with vectors.lab_choice(ds["id"], queries=st.get("stand_in") or None), \
            vectors.kept(ds["id"], where / "vectors.jsonl"):
        # Which goes first is turned about, question by question and round by round, so neither gets the warm seat.
        todo = [(q, n, ("now", "idea") if (k + n) % 2 else ("idea", "now")) for n in range(ROUNDS)
                for k, q in enumerate(qs) if not (rows.get("pack", "now", q["id"], n) and rows.get("pack", "idea", q["id"], n))]
        if todo:
            _warm(ds, qs)
            _enough(_all(todo, both), "searched both ways")
    early = compared(qs, rows)
    if not early["cost"] and not early["leaks"]:
        # A paid or leaking idea is refused by now: no answer is worth asking for.
        _answers_both(org, user, number, ds, qs, rows, DRAWS)
        if verdict(compared(qs, rows))["unsure"]:
            _answers_both(org, user, number, ds, qs, rows, DRAWS_MOST)
    c = compared(qs, rows)
    v = verdict(c)
    return _finish(org, user, number, ds, qs, rows, idea, c, v)


def _finish(org, user, number, ds, qs, rows, idea, c, v) -> dict:
    row = improvements.one(org, user, number) or {}
    first, now, after = row.get("before") or {}, measured(ds, qs, rows, "now"), measured(ds, qs, rows, "idea")
    now.update({k: x for k, x in first.items() if k.startswith(("current.", "_stand_in"))})
    # The speed of what runs now stays the first pass's, which every night before is measured by; the idea's is
    # that and the difference found side by side.
    for k in ("p50_ms", "p95_ms"):
        a, b = c["speed"]["now"][k], c["speed"]["idea"][k]
        if first.get(k) is not None and a is not None and b is not None:
            now[k], after[k] = first[k], round(max(0.0, first[k] + b - a), 1)
        for part in evalbench.SETS:
            now.pop(f"{part}.{k}", None)
            after.pop(f"{part}.{k}", None)
    after["_paired"] = c
    changes = {"summary": ", ".join(f"{k} from {idea['was'].get(k)} to {x}" for k, x in idea["settings"].items()),
               "settings": {k: {"from": idea["was"].get(k), "to": x} for k, x in idea["settings"].items()}}
    # Written before anything is switched on, so a restart in between never leaves a setting nobody can explain.
    improvements.update(org, user, number, {"before": now, "after": after, "changes": changes, "mode": "full",
                                            "spend_usd": c["cost"], "benchmark": after["_benchmark"]})
    if v["keep"]:
        apply(org, user, idea["settings"])
    said = _report(idea, now, after, c, v)
    put(org, user, number, phase=DONE, verdict=v)
    return improvements.update(org, user, number, {
        "outcome": "kept" if v["keep"] else "discarded", "report": said,
        "conclusion": ("Kept: " if v["keep"] else "Not kept: ") + v["why"] + "."})


def apply(org: str, user: str, settings: dict) -> None:
    """The settings onto Synapse Master, which every chat reads, and onto the frozen copy, so the next night
    measures what runs. `None` puts one back to its starting value."""
    from .. import master

    for ds in (master.of(org, user), evalbench.frozen(org, user)):
        _, problems = datasets.tune(ds, settings)
        if problems:
            raise RuntimeError("; ".join(problems))


def _report(idea: dict, before_: dict, after: dict, c: dict, v: dict) -> str:
    fmt = improvements.fmt
    chosen = idea["chosen"].strip().rstrip(".")
    parts = [f"Last night's idea for Rouh's memory: {chosen}.",
             f"{c['changed']} of {c['questions']} test questions were handed something different."]
    if c["changed"]:
        parts.append(f"Questions answered wholly right went from {fmt('wholly_right', before_.get('wholly_right'))} to "
                     f"{fmt('wholly_right', after.get('wholly_right'))}, key facts in the answers from "
                     f"{fmt('answer', before_.get('answer'))} to {fmt('answer', after.get('answer'))}, and the usual "
                     f"lookup from {fmt('p50_ms', c['speed']['now']['p50_ms'])} to "
                     f"{fmt('p50_ms', c['speed']['idea']['p50_ms'])}.")
    parts.append(f"It was kept, because {v['why']}, and is live now; say if you want it undone." if v["keep"]
                 else f"It was not kept: {v['why']}. Nothing changed.")
    return " ".join(parts)


# --- one worker at a time, and carrying on -----------------------------------------------------------

_threads: dict[str, threading.Thread] = {}


def _no_room() -> str:
    """Why the owner's Claude plan has no room for the night now, or ""."""
    from ... import plan_state
    from .. import ai

    ai.run(plan_state.look(plan_state.CLAUDE), 60)
    return plan_state.room(plan_state.CLAUDE)


def _hold(org: str, user: str, number, why: str) -> None:
    """The night with no room on the plan: left as it is for the next beat while there can still be room in time,
    else ended as held off. Neither is a try of the night's (`WAITS_MOST`)."""
    from ... import clock, plan_state

    until = float(state(org, user, number).get("began") or 0) + ROOM_HOURS * 3600
    again = plan_state.room_again(plan_state.CLAUDE)
    if time.time() < until and again < until:
        log.info("the nightly Synapse attempt %s waits: %s", number, why)
        put(org, user, number)
        return
    zone = clock.zone_of(SimpleNamespace(user_id=user))
    when = datetime.fromtimestamp(again, zone).strftime("%-d %B at %H:%M") if again else ""
    log.info("the nightly Synapse attempt %s is held off: %s", number, why)
    improvements.hold(org, user, number, why, when)
    put(org, user, number, phase=DONE)


def _work(org: str, user: str, number) -> None:
    """The night's next part, in this thread, with one process at a time on it whoever starts it."""
    from django.db import connection

    lock = f"synapse.night:{org}:{user}:{number}"
    try:
        if not db.value("SELECT pg_try_advisory_lock(hashtext(%s))", (lock,)):
            return
        row = improvements.one(org, user, number)
        if row is None or row["outcome"] != "running":
            return
        phase = state(org, user, number).get("phase")
        if phase in (BEFORE, TRYING) and (full := _no_room()):
            _hold(org, user, number, full)
        elif phase == BEFORE:
            before(org, user, number)
        elif phase == TRYING:
            trying(org, user, number)
    except Exception as exc:  # noqa: BLE001 - carried on by the next beat, and given up after a few
        waits = isinstance(exc, Unmeasured)
        if waits and (full := _no_room()):
            # The plan filled up on the way: what was answered is kept.
            with contextlib.suppress(Exception):
                _hold(org, user, number, full)
            return
        log.log(logging.WARNING if waits else logging.ERROR, "the nightly Synapse attempt %s stopped part way: %s",
                number, exc, exc_info=not waits)
        kind = "waits" if waits else "stops"
        times = int(state(org, user, number).get(kind) or 0) + 1
        put(org, user, number, **{kind: times})
        if times >= (WAITS_MOST if waits else STOPS_MOST):
            with contextlib.suppress(Exception):
                connection.close()
                improvements.fail(org, user, number, f"The test could not be taken in {times} tries: "
                                                     f"{'' if waits else type(exc).__name__ + ': '}{str(exc)[:300]}")
                put(org, user, number, phase=DONE)
    finally:
        with contextlib.suppress(Exception):
            db.run("SELECT pg_advisory_unlock(hashtext(%s))", (lock,))
        connection.close()


def carry_on(org: str, user: str, number, *, wait: bool = False) -> None:
    """Do the night's next part, if it is the core's: here with `wait`, else in a thread of its own."""
    if state(org, user, number).get("phase") not in (BEFORE, TRYING):
        return
    if wait:
        _work(org, user, number)
        return
    key = f"{org}/{user}/{number}"
    if key in _threads and _threads[key].is_alive():
        return
    _threads[key] = threading.Thread(target=_work, args=(org, user, number), name=f"synapse-night-{number}", daemon=True)
    _threads[key].start()


def owns(row: dict) -> bool:
    """Whether this night is being looked after here, so nothing else calls it failed (`improvements.settle`)."""
    st = state(row["org_id"], row["user_id"], row["number"])
    if st.get("phase") == IDEA:
        return time.time() - float(st.get("idea_since") or 0) < (IDEA_HOURS + 1) * 3600
    return st.get("phase") in (BEFORE, TRYING) and time.time() - float(st.get("at") or 0) < QUIET_MINUTES * 60


def begin(org: str, user: str, attempt: dict, *, wait: bool = False) -> dict:
    put(org, user, attempt["number"], phase=BEFORE, began=time.time())
    carry_on(org, user, attempt["number"], wait=wait)
    return improvements.one(org, user, attempt["number"]) or attempt


async def beat(who, start_worker, run_state) -> None:
    """Every few minutes (`runtime_sweeps._synapse_night_loop`): what a restart stopped is carried on, and a night
    that has its numbers and no worker gets one. `start_worker(attempt)` starts it and gives its run's id."""
    import asyncio

    org, user = str(who.org_id), str(who.user_id)
    for row in await asyncio.to_thread(improvements.running, org, user):
        number = row["number"]
        st = await asyncio.to_thread(state, org, user, number)
        if st.get("phase") in (BEFORE, TRYING):
            await asyncio.to_thread(carry_on, org, user, number)
        elif st.get("phase") == IDEA:
            ended = bool(row.get("run_id")) and await asyncio.to_thread(run_state, row["run_id"]) not in (
                "", "running", "starting", "waiting", "queued", "saving")
            late = time.time() - float(st.get("idea_since") or 0) > IDEA_HOURS * 3600
            if row.get("run_id") and not ended and not late:
                continue
            workers = int(st.get("workers") or 0)
            if late or workers >= WORKERS_MOST:
                why = st.get("worker_error") or ""
                await asyncio.to_thread(improvements.fail, org, user, number, (
                    "What runs now was measured, but " + (f"no worker could be started: {why}" if why and not workers
                                                          else "its worker proposed no idea")
                    + (f" in {IDEA_HOURS} hours." if late else ", and nor did a second one.")))
                await asyncio.to_thread(put, org, user, number, phase=DONE)
                continue
            await asyncio.to_thread(put, org, user, number, workers=workers + 1)
            try:
                run_id = await start_worker(row)
            except Exception as exc:  # noqa: BLE001 - tried again on the next beat, and written down when it is late
                log.warning("the nightly Synapse worker could not be started: %s", exc)
                await asyncio.to_thread(put, org, user, number, workers=workers, worker_error=str(exc)[:300])
                continue
            await asyncio.to_thread(improvements.update, org, user, number, {"run_id": run_id})


# --- what the night's worker is told and may say -------------------------------------------------------

def of_run(run_id: str) -> dict | None:
    if not run_id:
        return None
    return db.row("SELECT * FROM synapse.attempt WHERE run_id = %s AND source <> 'backfilled' ORDER BY id DESC LIMIT 1",
                  (str(run_id),))


def starting() -> int:
    """The number of a night whose worker is being started and whose run is not written on it yet, or 0. A run's
    first call can come before `beat` has its id back."""
    for row in db.rows("SELECT * FROM synapse.attempt WHERE outcome = 'running' AND run_id = ''"):
        st = state(row["org_id"], row["user_id"], row["number"])
        if st.get("phase") == IDEA and st.get("workers"):
            return int(row["number"])
    return 0


def read(row: dict) -> str:
    """The night as its worker needs it: the figures, where each question lost its value by number and kind, the
    settings and earlier attempts. Never a question's words, an answer's, or an item of the memory."""
    org, user, number = row["org_id"], row["user_id"], row["number"]
    st = state(org, user, number)
    if row["outcome"] != "running":
        return "This night is over.\n" + improvements.as_text(row)
    if st.get("phase") == TRYING:
        got = Rows(folder(org, user, number)).rows
        return (f"Rouh is comparing your idea now: {sum(1 for k in got if k[0] == 'pack' and k[1] == 'idea')} searches and "
                f"{sum(1 for k in got if k[0] == 'again')} answers so far. Call synapse_night_wait.")
    ds = evalbench.frozen(org, user)
    now = datasets.settings(ds)
    lines = [f"Attempt {number}. What runs now, on 103 questions:"]
    lines += [f"- {m['label']}: {m['before_text']}" for m in improvements.compare(row.get("before") or {}, {})]
    rows, lost = Rows(folder(org, user, number)), []
    for q in _questions(ds):
        r = rows.get("pack", "before", q["id"], 0)
        d = drawn(rows, q, r) if r else {}
        if r and d.get("lost_at"):
            lost.append(f"- question {q['id']} ({r['set']}/{r['grp']}): {d['lost_at']}; found {r.get('found_recall')}, "
                        f"handed {r.get('recall')}, {int(r.get('handed_tokens') or 0)} tokens, {r.get('ms_pack')} ms")
    lines += ["", "Where questions lost their value:", *lost, "", "Settings you may try (name: now; starting value; range):"]
    for key, n in sorted(triable().items()):
        rng = f"; {n.lo} to {n.hi}" if n.lo is not None else (f"; one of {', '.join(map(str, n.choices))}" if n.choices else "")
        lines.append(f"- {key}: {now[key]}; {n.value}{rng}. {n.label}." + (f" {n.moves}." if n.moves else ""))
    lines += ["", "Earlier attempts, newest first:"]
    for r in improvements.listing(org, user):
        if r.get("chosen") and r["chosen"] not in ("measure only", improvements.HELD) and r["number"] != number:
            lines.append("- " + improvements.summary_line(r) + (f" {r['conclusion'][:300]}" if r.get("conclusion") else "")
                         + (f" It counts as not tried: {no}." if (no := by_words(r)) else ""))
    return "\n".join(lines)


def propose(row: dict, args: dict) -> str:
    """The worker's idea, checked, written down and handed to the core to compare."""
    org, user, number = row["org_id"], row["user_id"], row["number"]
    with _writing:
        phase = state(org, user, number).get("phase")
        if row["outcome"] != "running" or phase != IDEA:
            raise ValueError("One idea a night, and this night has had it." if phase in (TRYING, DONE)
                             else "Rouh is still measuring what runs now.")
        words = {k: " ".join(str(args.get(k) or "").split())[:n] for k, n in
                 (("chosen", 300), ("why_chosen", 2000), ("hypothesis", 1000), ("earlier", 2000))}
        for k in ("chosen", "why_chosen", "hypothesis"):
            if not words[k]:
                raise ValueError(f"{k} is missing.")
        ideas = [" ".join(str(i).split())[:300] for i in args.get("ideas") or [] if str(i).strip()][:12]
        if len(ideas) < 3:
            raise ValueError("ideas names at least three you considered.")
        now = datasets.settings(evalbench.frozen(org, user))
        settings = checked(args.get("settings"), {k: now[k] for k in triable()})
        improvements.update(org, user, number, {**words, "ideas": ideas})
        put(org, user, number, phase=TRYING, stops=0, waits=0,
            idea={"chosen": words["chosen"], "settings": settings, "was": {k: now[k] for k in settings}})
    carry_on(org, user, number)
    return ("Taken. Rouh is asking the 103 questions both ways and decides by its own rules; that takes 10 to 60 minutes. "
            "Call synapse_night_wait until it says how it ended.")


#: How long one wait holds the worker's call before it answers that the night goes on, in seconds.
WAIT = 240


async def act(job: str, action: str, args: dict) -> dict:
    """One tool call from a run, answered {"ok", "text"}, only for the run of a night. Never raises."""
    import asyncio

    from ... import owner

    row = await asyncio.to_thread(of_run, str(job or ""))
    if row is None and job and (soon := await asyncio.to_thread(starting)):
        if action == "whoami":
            return {"ok": True, "night": soon, "text": f"Night {soon}, whose run is just starting."}
        until = time.time() + 60
        while row is None and time.time() < until and await asyncio.to_thread(starting):
            await asyncio.sleep(1)
            row = await asyncio.to_thread(of_run, str(job))
        row = row or await asyncio.to_thread(of_run, str(job))
    if row is None:
        return {"ok": False, "night": 0, "text": "This is not a run of the nightly memory test, so its tools do nothing for it."}
    if action == "whoami":
        return {"ok": True, "night": row["number"], "text": f"Night {row['number']}."}
    try:
        if action == "read":
            text = await asyncio.to_thread(read, row)
        elif action == "try":
            text = await asyncio.to_thread(propose, row, args if isinstance(args, dict) else {})
        elif action == "wait":
            until = time.time() + WAIT
            while row["outcome"] == "running" and time.time() < until:
                if (await asyncio.to_thread(state, row["org_id"], row["user_id"], row["number"])).get("phase") == IDEA:
                    return {"ok": False, "text": "No idea has been proposed yet: call synapse_night_try first."}
                await asyncio.sleep(10)
                row = await asyncio.to_thread(of_run, str(job))
            text = await asyncio.to_thread(read, row)
        else:
            return {"ok": False, "text": f"There is no action {action!r}."}
        return {"ok": True, "text": await asyncio.to_thread(owner.say, text, row["user_id"])}
    except ValueError as exc:
        return {"ok": False, "text": str(exc)}
    except Exception as exc:  # noqa: BLE001 - said to the run, never raised into Rouh
        log.exception("a tool of the nightly Synapse run %s failed", job)
        return {"ok": False, "text": f"That did not work: {type(exc).__name__}."}
