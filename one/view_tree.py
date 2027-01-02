"""The work tree the orb draws, worked out from the runs and what their hooks said.

:class:`WorkTree` keeps, for each run, the entries the tree is made of, in the
shape Rouh's own ``rouh.tree.build_tree`` reads, and builds the tree of now
from them. The runs and the kept entries belong to :class:`one.views.Views`.
"""
from __future__ import annotations

from typing import Any

from rouh import tree as jtree

from .listfile import epoch
from .view_events import ENDED

#: Tool calls and the like kept per run for the tree. The tree shows now, and a
#: finished call leaves it within seconds, so an old call is never drawn.
TREE_KEEP = 1500
#: How long an ended run stays in the tree, in seconds. As long as the orb's
#: grey trace of finished work, then gone.
TREE_AFTER_END = 30.0

#: List kinds that build the tree, and the hook each stands for.
TREE_KINDS = {
    "tool.opened": "pre_tool_use",
    "tool.closed": "post_tool_use",
    "subagent.opened": "subagent_start",
    "subagent.closed": "subagent_stop",
    "agent.stopped": "stop",
    "agent.notified": "notification",
    "agent.ended": "session_end",
}

#: How a run's state reads as a worker in Rouh's tree.
_WORKER_STATUS = {
    "queued": "running", "starting": "running", "working": "running", "asking": "waiting",
    "saving": "running", "idle": "done", "done": "done", "unfinished": "failed",
    "failed": "failed", "lost": "lost", "refused": "lost", "reaped": "done",
    "stopped": "killed",
}


def _t(at: str | None) -> float | None:
    return epoch(at) if at else None


def _as_hook(entry: dict[str, Any]) -> dict[str, Any]:
    """One list entry in the shape ``rouh.tree.build_tree`` reads: the hook's own."""
    b = entry.get("body") or {}
    kind = TREE_KINDS[entry["kind"]]
    payload: dict[str, Any] = {}
    if b.get("call"):
        payload["tool_use_id"] = b["call"]
    if b.get("tool"):
        payload["tool_name"] = b["tool"]
    if b.get("agent"):
        payload["agent_id"] = b["agent"]
    if b.get("agent_type"):
        payload["agent_type"] = b["agent_type"]
    if b.get("effort"):
        payload["effort"] = {"level": b["effort"]}
    if isinstance(b.get("input"), dict):
        payload["tool_input"] = b["input"]
    if kind == "post_tool_use":
        if b.get("ms") is not None:
            payload["duration_ms"] = b["ms"]
        response: dict[str, Any] = {}
        if b.get("ok") is False:
            response["is_error"] = True
        if b.get("status"):
            response["status"] = b["status"]
        if b.get("spawned"):
            response["agentId"] = b["spawned"]
        payload["tool_response"] = response
    return {"crew_id": entry["run"], "kind": kind, "at": epoch(entry["at"]), "payload": payload}


class WorkTree:
    """The part of :class:`one.views.Views` that keeps and draws the work tree."""

    def _keep_for_tree(self, entry: dict[str, Any]) -> None:
        events = self._tree.setdefault(entry["run"], [])
        events.append(_as_hook(entry))
        if len(events) > TREE_KEEP:
            del events[: len(events) - TREE_KEEP]

    def tree(self, now: float) -> dict[str, Any]:
        """The work tree, now: every run that is open or ended moments ago."""
        events: list[dict[str, Any]] = []
        for rid, run in self.runs.items():
            ended = _t(run.get("ended_at"))
            if run["state"] in ENDED and (ended is None or now - ended > TREE_AFTER_END):
                self._tree.pop(rid, None)
                continue
            if run["state"] == "refused":
                continue
            opened = _t(run.get("started_at") or run.get("requested_at")) or now
            events.append({"crew_id": rid, "kind": "worker", "at": opened, "payload": {
                "title": run["title"], "mode": "one",
                "status": _WORKER_STATUS.get(run["state"], "running"),
                "closed_at": ended,
            }})
            events.extend(self._tree.get(rid, ()))
        built = jtree.build_tree(events, now=now)
        for node in built.get("children", []):
            run = self.runs.get(node.get("id"))
            if not run:
                continue
            node["owner"] = "one"
            node["space"] = run.get("space")
            if run["state"] == "queued":
                node["queued"] = True
                node["queued_because"] = run.get("queued_because")
                node["queued_behind"] = run.get("queued_behind")
            if run.get("driver"):
                node["driver"] = run["driver"]
            if run.get("step") and not node.get("step"):
                node["step"] = run["step"]
        return built
