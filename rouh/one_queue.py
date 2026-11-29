"""A run of the one program that waits its turn: said in its chat, and drawn on the orb.

Petar, 29 November 2026, task 122: his run "Head not following Petar" was asked for at
11:40 and was still starting at 12:06, queued behind two runs working in the same task
folder, and nothing said so. "1. tell me with a message if it is queued and queued behind
what (name and number of run) 2. on the orb screen list the queued ones."

The program decides when a run waits (`one/scheduler.py`) and says why on the run
(`queued_because`), and, when it waits for runs working on the same files, which runs
(`queued_behind`, `[{"id", "title"}]`). This module is Rouh's half:

* `held_words` - what the answer to a start says when the run is queued, so the model
  that started it says so at once (`starting.start`).
* `Watch` - one note in the chat the run was started from when it has been queued for
  `SETTLE` seconds (a wait shorter than that is not news), again only when what it waits
  behind changes, and one more when it starts, saying how long it waited. Never on the
  phone: a queue is not urgent, and the notice it would be is one more thing to dismiss.
* `behind_of` - what each queued run waits behind, for the orb's tree (`runs._node`).
"""
from __future__ import annotations

import time
from typing import Any, Iterable, Mapping

#: How long a run must have been queued before its chat is told. A run held back for
#: the second it takes the processor to drop is not worth a message.
SETTLE = 5.0

#: What each queued run waits behind, by its id, as the program last said.
_BEHIND: dict[str, list[dict]] = {}


def _clean(behind: Any) -> list[dict]:
    out: list[dict] = []
    for item in behind or ():
        if isinstance(item, Mapping) and str(item.get("id") or "").strip():
            out.append({"id": str(item["id"]).strip()[:40],
                        "title": " ".join(str(item.get("title") or "").split())[:120]})
    return out


def note_run(run: Mapping[str, Any]) -> None:
    """Keep what one run of the program waits behind, or forget it once it no longer waits."""
    rid = str(run.get("id") or "")
    if not rid:
        return
    behind = _clean(run.get("queued_behind")) if run.get("state") == "queued" else []
    if behind:
        _BEHIND[rid] = behind
    else:
        _BEHIND.pop(rid, None)


def behind_of(run_id: str) -> list[dict]:
    return list(_BEHIND.get(str(run_id), ()))


def behind_words(behind: Iterable[Mapping[str, Any]]) -> str:
    """"b47dc5c2, Robot vision: more resolution" for each run, joined; "" for none."""
    parts = []
    for b in behind:
        title = str(b.get("title") or "").strip()
        parts.append(f"{b['id']}, {title}" if title else str(b["id"]))
    if len(parts) <= 1:
        return "".join(parts)
    return "; ".join(parts[:-1]) + " and " + parts[-1]


def _minutes(seconds: float) -> str:
    seconds = max(0.0, seconds)
    if seconds < 60:
        return f"{int(seconds)} s"
    minutes = int(round(seconds / 60))
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d} min"


def why_line(why: str, behind: list[dict]) -> str:
    """What it waits for, in one clause: behind the runs by number and name, or the reason."""
    if behind:
        return "behind " + behind_words(behind)
    why = " ".join(str(why or "").split()).rstrip(".")
    return why or "for its turn"


def held_words(title: str, run_id: str, why: str, behind: list[dict]) -> str:
    """What a start answers with about a run that waits its turn."""
    ends = "it starts by itself when " + ("that one finishes" if len(behind) == 1
                                         else "they finish" if behind else "there is room")
    if behind:
        return (f"Queued, not started: run {run_id}, \"{title}\", waits its turn {why_line(why, behind)}, "
                f"which {'is' if len(behind) == 1 else 'are'} working on the same files; {ends}. "
                "Say so in one sentence, naming the run it waits behind by its number and name. "
                "A note in this chat says it too, and another says when it starts.")
    return (f"Queued, not started: run {run_id}, \"{title}\", waits its turn: {why_line(why, behind)}. "
            "Say so in one sentence. A note in this chat says it too, and another says when it starts.")


def queued_note(title: str, run_id: str, why: str, behind: list[dict]) -> str:
    """The note in the chat a run was started from, once it has waited `SETTLE` seconds."""
    named = f"\"{title}\" (run {run_id})" if title else f"Run {run_id}"
    if behind:
        ends = "that one finishes" if len(behind) == 1 else "they finish"
        return (f"Queued: {named} is waiting its turn {why_line(why, behind)}, working on the "
                f"same files. It starts by itself when {ends}, and I will say so here.")
    return (f"Queued: {named} is waiting its turn: {why_line(why, behind)}. "
            "It starts by itself, and I will say so here.")


def started_note(title: str, run_id: str, waited: float) -> str:
    named = f"\"{title}\" (run {run_id})" if title else f"Run {run_id}"
    return f"Started: {named} is working now, after {_minutes(waited)} in the queue."


def _epoch(value: Any) -> float | None:
    from .runs import _epoch as epoch

    return epoch(value)


class Watch:
    """Which runs' chats have been told they are queued, and what about.

    `see` is handed every run the program sends and answers with the notes due now, as
    `(run_id, text)`; `due` is asked again by a timer for a run that has not waited
    `SETTLE` seconds yet. Which chat a note goes to is the caller's (`runs.report_chat`).
    """

    def __init__(self) -> None:
        #: What each run's chat was last told it waits behind (a key), by run id.
        self.told: dict[str, str] = {}
        #: When each run was first seen queued, by run id, for `SETTLE` and the wait.
        self.since: dict[str, float] = {}
        #: The program's last word on each queued run.
        self.runs: dict[str, dict] = {}

    @staticmethod
    def _key(run: Mapping[str, Any]) -> str:
        behind = _clean(run.get("queued_behind"))
        if behind:
            return "behind:" + ",".join(sorted(b["id"] for b in behind))
        return "why:" + str(run.get("queued_because") or "")

    def see(self, run: Mapping[str, Any], now: float | None = None) -> list[tuple[str, str]]:
        now = time.time() if now is None else now
        rid = str(run.get("id") or "")
        if not rid:
            return []
        if run.get("state") == "queued":
            if not run.get("queued_because"):
                return []     # the moment before the scheduler has looked at it
            self.runs[rid] = dict(run)
            self.since.setdefault(rid, _epoch(run.get("requested_at")) or now)
            return self.due(rid, now)
        self.runs.pop(rid, None)
        since = self.since.pop(rid, None)
        if rid in self.told:
            del self.told[rid]
            if run.get("state") in ("starting", "working", "asking", "saving", "idle"):
                began = _epoch(run.get("started_at")) or now
                return [(rid, started_note(str(run.get("title") or ""), rid,
                                           began - (since or began)))]
        return []

    def due(self, rid: str, now: float | None = None) -> list[tuple[str, str]]:
        """The queued note for one run, if it has waited long enough and not been told this."""
        now = time.time() if now is None else now
        run = self.runs.get(rid)
        if run is None or now - self.since.get(rid, now) < SETTLE:
            return []
        key = self._key(run)
        if self.told.get(rid) == key:
            return []
        self.told[rid] = key
        return [(rid, queued_note(str(run.get("title") or ""), rid,
                                  str(run.get("queued_because") or ""),
                                  _clean(run.get("queued_behind"))))]

    def waiting(self) -> list[str]:
        return list(self.runs)
