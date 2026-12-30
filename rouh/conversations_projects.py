"""The projects a conversation is filed under: every one of them, a new one, and a new name for one.

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import uuid

from . import objects
from .conversations_rows import MAX_PROJECT_NAME, store

#: How deep the walk under a project goes before it stops. Deeper than anything
#: the hierarchy allows - project, project, task, task, chat, run, artifact -
#: so it is a guard against a ring somebody wrote by hand, not a limit on the
#: shape of anybody's work.
DEEP = 8


def projects() -> list[dict]:
    """Every project, by name, and where it is in the workspace where it is there.

    Two kinds of row come back, and `folder` is the whole of what tells them
    apart. One of the person's own projects, made in the rail to hold chats, is
    a row and nothing else: its folder is "". A project of the workspace - Work,
    Personal, Acme, Research - is a folder in the tree, and its folder says
    where. They were indistinguishable here until stage four, which is how ten
    workspace projects came to be listed in the rail beside the person's own
    with nothing to say which was which and a rename button on every one of
    them.

    Each row also carries `owner` - the project it is inside, or "" for one at
    the top, which is what the projects dashboard draws the nesting from - and
    `has`, what is under it all the way down as counts by kind. `has` is what
    a row says under a project's name at rest; what a delete would take is
    asked for on its own when the cross is pressed, so the sentence somebody
    agrees to is the walk that is about to happen (`owning.plan`).
    """
    st = store()
    rows = st.list_projects(limit=500)
    rows.sort(key=lambda p: (p.title.lower(), p.id))
    under: dict[tuple[str, str], list[tuple[str, str]]] = {}
    inside: dict[str, str] = {}
    # One read of the link table for the whole answer rather than a query per
    # project: the projects dashboard draws the tree and what is in every one
    # of them at once, and a walk per row is how a list gets slow without
    # anybody noticing which change did it.
    for link in st.refs(objects.OWNS):
        under.setdefault((link.src_type, link.src_id), []).append(
            (link.dst_type, link.dst_id))
        if link.dst_type == "project" and link.src_type == "project":
            inside[link.dst_id] = link.src_id

    def has(kind: str, obj_id: str, depth: int = 0) -> dict[str, int]:
        """What is inside this, all the way down, by kind.

        Everything, with nothing left out. It is what the row says under a
        project's name at rest. What a delete would take is a walk of its own,
        made when the cross is pressed and with General left out of it, and it
        is `owning.plan` that answers it.
        """
        out: dict[str, int] = {}
        if depth > DEEP:
            return out
        for child_kind, child_id in under.get((kind, obj_id), ()):
            out[child_kind] = out.get(child_kind, 0) + 1
            for k, n in has(child_kind, child_id, depth + 1).items():
                out[k] = out.get(k, 0) + n
        return out

    return [{"id": p.id, "name": p.title, "folder": p.folder,
             "owner": inside.get(p.id, ""), "has": has("project", p.id),
             # The person's own mark. A pinned project is drawn under All
             # projects on all three of the sidebar's lists, whichever kind
             # of project it is.
             "pinned": bool(p.pinned),
             "created_at": p.created_at} for p in rows]


def project(project_id: str) -> dict | None:
    row = store().get_project(project_id)
    return ({"id": row.id, "name": row.title, "folder": row.folder,
             "created_at": row.created_at} if row else None)


def new_project(name: str, *, project_id: str | None = None,
                owner_id: str | None = None) -> dict:
    """A project of the person's own, and the project it is inside, if any.

    A project may own a project, which is half of the nesting the hierarchy is
    made of, so a new one can be made inside another from the start rather than
    made loose and moved afterwards. The owner has to be a project that is
    there: a task may never own a project, and `objects.attach` refuses that
    pair whatever is asked of it here.

    One made at the top is a column, beside Work and Personal, and a column is
    a folder of the workspace, so it is given its folder at once
    (`objecttree.columns_are_folders`). That is the rule Rouh broke until 29
    September 2026, when a sidebar project at the top was a column in the task
    browser that nothing could be filed into.
    """
    from . import objecttree

    name = " ".join((name or "").split())[:MAX_PROJECT_NAME] or "New project"
    st = store()
    row = st.create_project(
        name, id=project_id or "folder-" + uuid.uuid4().hex[:12])
    holder = st.get_project(owner_id) if owner_id else None
    if holder is not None:
        st.attach("project", owner_id, "project", row.id)
    else:
        root = conversations._root()
        if root and objecttree.columns_are_folders(root, st):
            row = st.get_project(row.id) or row
    return {"id": row.id, "name": row.title, "created_at": row.created_at}


def rename_project(project_id: str, name: str) -> dict | None:
    """Give a project another name, down the one rename in the program.

    `owning.rename` is that one. For a project of the person's own it is the
    row and nothing else; for one that is a folder of the workspace it also
    writes the new title into the folder's `.object.json`, so the row and the
    folder never disagree about what the thing is called. The folder keeps its
    own name either way: that name is the address of every page under it, and
    moving it is `objecttree.move`, which is what the task browser's filing
    calls.

    This wrote the row alone until 22 September 2026, so renaming Work from
    the rail left its sidecar saying the old title and the next read of the
    tree took it back.
    """
    from . import owning

    name = " ".join((name or "").split())[:MAX_PROJECT_NAME]
    if not name or store().get_project(project_id) is None:
        return None
    if not owning.rename("project", project_id, name).get("ok"):
        return None
    return project(project_id)


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `conversations` and its modules load in either order.
# `_root` is read off `conversations` each time, so whoever puts another there is heard here.
from . import conversations  # noqa: E402
