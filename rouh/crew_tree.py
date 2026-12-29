"""What the work tree is built from: every telemetry hook a worker sends, kept raw and read back.

`WorkTreeEvents` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. A hook is stored trimmed
(`_trim_for_tree`), a sub-agent's opening and closing is also written into the run register, old hooks are thrown away,
and `tree_events` puts the hooks and the jobs together for `rouh/tree.py`, which draws them.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Mapping

from . import clock
from .crew_model import TERMINAL_STATUSES, Crewmate
from .crew_rows import _scrub

LOG = logging.getLogger("rouh.crew")


#: How much of one hook payload is kept. A PostToolUse for a Read of a large
#: file carries the whole file in `tool_response`, and storing that for every
#: tool call would put megabytes a minute on disk for data nothing reads. The
#: fields the tree is built from are tiny and are always kept.
_TREE_PAYLOAD_LIMIT = 4000
_TREE_KEEP_KEYS = (
    "hook_event_name", "tool_name", "tool_use_id", "agent_id", "agent_type",
    "duration_ms", "effort", "permission_mode", "cwd", "session_id", "reason",
)
#: In a trimmed payload, each text in the tool's input is cut to this many
#: characters, and the whole input to about this many.
_TREE_INPUT_TEXT = 300
_TREE_INPUT_BUDGET = 1500


def _small_input(tool_input: Mapping[str, Any]) -> dict[str, Any]:
    """A tool's input with every text cut short, for a payload too big to keep.

    The orb says what a step was from its input - the file a Write wrote, the
    task a helper was given - and a big payload used to lose the input whole,
    so a Write of a long file, or a helper with a long prompt, said nothing.
    """
    out: dict[str, Any] = {}
    used = 0
    for key, value in tool_input.items():
        if isinstance(value, str):
            value = value[:_TREE_INPUT_TEXT]
        elif not (value is None or isinstance(value, (bool, int, float))):
            continue
        used += len(str(key)) + len(str(value))
        if used > _TREE_INPUT_BUDGET:
            break
        out[key] = value
    return out


def _trim_for_tree(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Keep the whole payload when it is small, and its skeleton when it is not."""
    data = dict(payload)
    if len(json.dumps(data, default=str)) <= _TREE_PAYLOAD_LIMIT:
        return data
    kept = {key: data[key] for key in _TREE_KEEP_KEYS if key in data}
    tool_input = data.get("tool_input")
    if isinstance(tool_input, Mapping):
        kept["tool_input"] = _small_input(tool_input)
    response = data.get("tool_response")
    if isinstance(response, Mapping):
        kept["tool_response"] = {
            key: response[key]
            for key in ("status", "is_error", "isError", "interrupted", "agentId",
                        "agentType", "totalDurationMs")
            if key in response
        }
    kept["_trimmed"] = True
    return kept


class WorkTreeEvents:
    """The telemetry hooks: stored, pruned, and read back for the work tree."""

    def record_tree_event(self, crew_id: str, kind: str, payload: Mapping[str, Any],
                          *, at: float | None = None) -> None:
        """Store one telemetry hook, raw, with the time it arrived.

        Raw and undigested on purpose. The tree is rebuilt from these rows on
        every read, so a mistake in how it is read is a mistake that can be
        corrected and replayed. Nothing is derived here.
        """
        from .models import CrewTreeEvent

        moment = time.time() if at is None else float(at)
        blob = json.dumps(_trim_for_tree(_scrub(payload)))
        with self._db_lock:
            CrewTreeEvent.objects.create(crew_id=crew_id, kind=kind, at=moment, payload=blob)
        self._maybe_prune_tree_events(moment)
        self._register_subagent(crew_id, kind, payload, moment)
        self._tree_changed()

    def _register_subagent(self, crew_id: str, kind: str, payload: Mapping[str, Any],
                           at: float) -> None:
        """A sub-agent opening or closing, written down as a run of its own.

        A sub-agent is the third kind of running work and it used to be written
        down nowhere: it was a node the tree derived from this stream of events
        and nothing else, so it was on the orb and on no list. Now it is a row
        in `run` with its parent's id on it, which is what makes the orb draw
        it as a branch off its parent rather than as a spike of its own.

        The id is the one `rouh/tree.py` has always drawn it under - the
        first twelve characters of Claude Code's own ``agent_id`` - so the
        twigs of a sub-agent's own tool calls still find it.
        """
        try:
            from . import runs
            from .tree import AGENT_TOOLS

            if kind == "pre_tool_use":
                # Starting a sub-agent is itself a tool call, and the call says
                # which agent made it while the sub-agent's own announcement
                # does not. So the caller is remembered here, oldest first, and
                # the next announcement claims it: that is the only way a
                # sub-agent inside a sub-agent hangs off the right branch.
                if str(payload.get("tool_name") or "") in AGENT_TOOLS:
                    waiting = self._pending_agents.setdefault(crew_id, [])
                    waiting.append(str(payload.get("agent_id") or "")[:12])
                    del waiting[:-20]
                return
            if kind not in ("subagent_start", "subagent_stop"):
                return
            agent_id = str(payload.get("agent_id") or "")[:12]
            if not agent_id:
                return
            if kind == "subagent_stop":
                # Closes only what `sub_run` wrote down. Claude Code sends a
                # stop with no start after every turn, for the next prompt it
                # suggests, and that one closes nothing (`runs.sub_done`).
                runs.sub_done(agent_id, at=at)
                return
            waiting = self._pending_agents.get(crew_id) or []
            parent = (waiting.pop(0) if waiting else "") or crew_id
            runs.sub_run(parent, agent_id,
                         title=str(payload.get("agent_type") or "sub-agent"), at=at,
                         fallback_parent=crew_id)
        except Exception:
            LOG.exception("could not write a sub-agent of %s to the run register", crew_id)

    def _maybe_prune_tree_events(self, now: float, *, keep: float = 6 * 3600.0) -> None:
        """Throw away telemetry nobody can still be looking at.

        A busy worker fires a few events a second, so this table would otherwise
        grow without limit. Six hours is far longer than the minute the tree
        remembers, and short enough that the file stays small.
        """
        if now - self._tree_pruned_at < 60.0:
            return
        from .models import CrewTreeEvent

        self._tree_pruned_at = now
        with self._db_lock:
            CrewTreeEvent.objects.filter(at__lt=now - keep).delete()

    def tree_events(self, *, window: float = 900.0, limit: int = 4000,
                    now: float | None = None) -> list[dict[str, Any]]:
        """Everything the work tree is built from, ready for ``tree.build_tree``.

        Two sources, deliberately. The stored hooks say what is happening inside
        each worker. The ``crewmates`` rows say whether the worker itself is
        still alive, and they are what makes the tree honest after a restart or
        after the reconciliation sweep has marked something lost: the row is
        authoritative and survives any pruning of the events.

        Hook events for a worker that is not in the row set are dropped, or a
        worker that finished an hour ago would come back as a node with no name
        and nothing to close it.
        """
        moment = time.time() if now is None else now
        events: list[dict[str, Any]] = []
        wanted: set[str] = set()
        # Asked of the database rather than filtered in Python, because this
        # runs twice a second for as long as a tab is open and the crewmates
        # table only ever grows. The timestamps are ISO strings always written
        # in UTC by the same function, so comparing them as text is comparing
        # them as times.
        from django.db.models import Q

        from .models import Crewmate as Row
        from .models import CrewTreeEvent

        cutoff = clock.utc_iso(moment - window, timespec="seconds")
        with self._db_lock:
            # bounded: only jobs still open or heard from inside the window, a quarter of an hour
            rows = list(Row.objects.filter(
                ~Q(status__in=sorted(TERMINAL_STATUSES))
                | Q(finished_at__gte=cutoff) | Q(updated_at__gte=cutoff)
            ).order_by("created_at").values())
        for mate in (Crewmate.from_row(row) for row in rows):
            # `finished_at` is when the first Stop arrived, and a worker that
            # launches a sub-agent asynchronously goes on working after that.
            # The later of the two is when it was last heard from, which is
            # what the tree should start forgetting it from.
            finished = clock.epoch(mate.finished_at, zulu=False)
            if finished is not None:
                finished = max(finished, clock.epoch(mate.updated_at, zulu=False) or finished)
            if not mate.alive and (finished is None or moment - finished > window):
                continue
            wanted.add(mate.id)
            events.append({
                "kind": "worker",
                "at": clock.epoch(mate.created_at, zulu=False) or moment,
                "crew_id": mate.id,
                "payload": {
                    "title": mate.title,
                    "mode": mate.mode,
                    "status": mate.status,
                    "closed_at": finished,
                },
            })
        if not wanted:
            return events

        with self._db_lock:
            rows = list(CrewTreeEvent.objects.filter(at__gte=moment - window)
                        .order_by("-seq").values("crew_id", "kind", "at", "payload")
                        [:int(limit)])
        for row in rows:
            if row["crew_id"] not in wanted:
                continue
            try:
                payload = json.loads(row["payload"] or "{}")
            except json.JSONDecodeError:
                payload = {}
            events.append({
                "kind": row["kind"],
                "at": float(row["at"]),
                "crew_id": row["crew_id"],
                "payload": payload,
            })
        return events
