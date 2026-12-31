"""An object as the page reads it: its name, who owns it, and what is under it.

`describe` is one object as a line, `owner_of` the object above it, `under` everything below it with the
cost added up, and `decorate` puts the owner and the project over it on a whole list the page has.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from . import objects, runs
from .owning_store import store


def owner_of(kind: str, obj_id: str) -> dict | None:
    """Who owns this, as the page reads it, or None when it is an orphan."""
    st = store()
    if st is None or not obj_id:
        return None
    try:
        found = st.owner_of(kind, obj_id)
    except objects.Refused:
        return None
    return describe(*found) if found else None


def describe(kind: str, obj_id: str,
             owners: Mapping[tuple[str, str], tuple[str, str]] | None = None) -> dict | None:
    """One object as a line the page can draw: its type, its id and its name.

    `owners` is every `owns` link, child to owner, when the caller has read
    them already (`decorate`), so a subtask's parent is found without asking
    the database again."""
    st = store()
    if st is None:
        return None
    getter = {"project": st.get_project, "task": st.get_task, "chat": st.get_chat,
              "run": st.get_run, "artifact": st.get_artifact}.get(kind)
    row = getter(obj_id) if getter else None
    if row is None:
        return {"type": kind, "id": obj_id, "label": obj_id, "number": None}
    number = getattr(row, "number", None)
    label = getattr(row, "title", None) or obj_id
    out = {"type": kind, "id": obj_id, "label": str(label), "number": number}
    if kind == "task":
        # A subtask says which task it is in, so the head of its chat can name
        # both and go up a level (`rouh/subtasknotes.py`).
        from . import subtasknotes

        out["folder"] = row.folder or ""
        if owners is None:
            parent = subtasknotes.describe_parent(obj_id)
        else:
            up = owners.get(("task", obj_id))
            parent = (describe(*up) if up is not None and up[0] == "task" else None)
            if parent is not None:
                parent["step"] = ("" if parent.get("number") is not None
                                  else subtasknotes.step_of_folder(parent.get("folder")))
                parent.pop("parent", None)
        if parent is not None:
            out["parent"] = parent
            out["step"] = subtasknotes.step_number(row)
    return out


# ---------------------------------------------------------------------------
# What is under something
# ---------------------------------------------------------------------------


def under(kind: str, obj_id: str, depth: int = 0) -> dict:
    """What this object owns, walked down the ranking, with the cost added up.

    Nothing is copied and nothing is moved: this is one query per level of the
    same `owns` rows `attach` writes. So a run attached to a task appears here
    the instant it is attached, with its diff and its artifacts under it,
    because those were the run's own and the run is now the task's.
    """
    st = store()
    out: dict[str, Any] = {"type": kind, "id": obj_id, "children": [], "cost_usd": 0.0}
    if st is None or depth > 4:
        return out
    try:
        pairs = st.children_of(kind, obj_id)
    except objects.Refused:
        return out
    total = 0.0
    for child_kind, child_id in pairs:
        node = describe(child_kind, child_id) or {}
        if child_kind == "run":
            row = st.get_run(child_id)
            if row is not None:
                node.update({"state": runs.status_of(row), "policy": row.policy,
                             "workspace": row.workspace, "branch": row.branch,
                             "cost_usd": row.cost_usd})
                total += float(row.cost_usd or 0.0)
        elif child_kind == "artifact":
            row = st.get_artifact(child_id)
            if row is not None:
                node.update({"kind": row.kind, "path": row.path,
                             "version": row.head_version,
                             "body": _head_body(st, row)})
        inner = under(child_kind, child_id, depth + 1)
        node["children"] = inner["children"]
        total += float(inner.get("cost_usd") or 0.0)
        out["children"].append(node)
    out["cost_usd"] = round(total, 4)
    return out


def _head_body(st: objects.ObjectStore, row: objects.Artifact) -> str:
    """The newest version's body, trimmed to what a panel can hold."""
    for version in reversed(st.versions(row.id)):
        if version.body:
            return version.body[:4000]
    return ""


def decorate(rows: Iterable[dict], kind: str, key: str = "id") -> list[dict]:
    """Put each row's owner, and the project over it, on a list the page has.

    One query for the whole list rather than one per row: the task list is
    rebuilt every time anything changes, and three hundred runs asking the
    same table three hundred separate questions is how a list gets slow
    without anybody noticing which change did it.

    `owned_by` is the thing directly above it, which may be a task, a chat or a
    project. `project_id` is the project the whole chain ends in, which is what
    a list groups by: a run under a task under Acme is in Acme, and
    nobody filed it there. It is the same walk `conversations._project_over`
    makes for a chat, over the same links, and it is "" for an orphan and for
    anything whose chain reaches the top without passing a project.
    """
    st = store()
    owners: dict[tuple[str, str], tuple[str, str]] = {}
    if st is not None:
        for link in st.refs(objects.OWNS):
            owners[(link.dst_type, link.dst_id)] = (link.src_type, link.src_id)

    def project_over(child_kind: str, child_id: str) -> str:
        walk = owners.get((child_kind, child_id))
        seen = 0
        while walk is not None and seen < len(objects.KINDS):
            if walk[0] == "project":
                return walk[1]
            walk = owners.get(walk)
            seen += 1
        return ""

    out = []
    # Many chats share one owner, and describing it is a read or two; every task and project
    # it may be is read once for the list (`objects.read_once`): the list of chats asked for
    # 144 tasks one at a time on every connect (29 November 2026).
    described: dict[tuple[str, str], dict | None] = {}
    with objects.read_once():
        for row in rows:
            row = dict(row)
            ident = str(row.get(key) or "")
            found = owners.get((kind, ident))
            if found and found not in described:
                described[found] = describe(*found, owners=owners)
            row["owned_by"] = dict(described[found]) if found and described[found] else None
            row["project_id"] = project_over(kind, ident)
            out.append(row)
    return out
