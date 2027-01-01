"""An object as its folder says it: which folders are objects, the sidecar in
each (`.object.json`), and the whole tree read back off the disk.

Nothing here asks the database for a row or writes one. The one thing asked of
it is a step's title, which is in its task's meta (`title_of`).

Part of `objecttree`, which says what makes a folder an object and why most ids
are a uuid; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import json
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import fileutil, objects, steps

#: The one file that makes a folder an object.
SIDECAR = ".object.json"

#: The files in a task's or a step's folder that say how it is organised
#: rather than what it holds: its name and where it is filed (`.object.json`).
#: A rename, a move or a renumber rewrites it and adds nothing to the work, so
#: neither it nor the folder's own date (which moves when it is replaced in
#: place, or a step folder is renamed) counts as the task being changed. Its
#: tags, steps and question are its row's (`rouh/taskmeta.py`), not a file's. Petar, 22 October 2026 (fr_ec1052293fb0): "Only content
#: inside that has been edited should nudge it up and update latest changes
#: date." Read by the task browser (`objectindex._facts`) and the rail
#: (`owning._artifact_at`), so the two lists agree.
ORGANISING = frozenset({SIDECAR})

#: A task folder: the number the person says out loud, then its name.
TASK_FOLDER = re.compile(r"^(\d+)\.(.+)$")

#: A step folder written the way the workspace has written them since task 17:
#: the task's number, the step's number, the name.
STEP_FOLDER = re.compile(r"^(\d+)-(\d+)\.(.+)$")

#: What a step folder is called, at its loosest: a number and then anything.
#: The early tasks numbered their steps `01-store-extraction` and
#: `02-price-analysis`, and task 01 holds task 02's files in
#: `02.parts-manuals`. All of those are steps; `results`, `context`,
#: `source`, `vendor` and `screenshots` are not, and the number in front is
#: the whole of the difference.
STEP_NAME = re.compile(r"^\d+[-.]")

#: Folders that are never an object and are never walked into looking for one.
#: A step's `source-code` is the step's, not a task of its own.
NOT_OBJECTS = {
    "source-code", "temp", "images", "node_modules", ".git", ".venv", "venv",
    "__pycache__", "assets", "data", "img", "fonts",
}


class Refused(ValueError):
    """The tree would not take it, and the message says why."""


@dataclass
class Node:
    """One object, as the folder says it is."""

    rel: str                      # where it is, relative to the workspace root
    type: str                     # project or task
    id: str
    title: str
    owner: str | None             # the owner's id, or None at the top
    number: int | None = None
    slug: str = ""
    created_at: float | None = None
    children: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# The sidecars
# ---------------------------------------------------------------------------


def submodules(root: str | Path) -> set[str]:
    """Every path in `.gitmodules`, which is what says "another repository".

    Read rather than guessed at, and read from the file rather than from the
    folder's contents. "An empty folder" was the first answer, because a
    submodule that has not been checked out is empty and that is the shape
    task 08 has on this server - and then the first thing that wrote a file
    into it made it stop being another repository, and the object vanished off
    the screen. The file says what the file says whatever is on disk.
    """
    path = Path(root) / ".gitmodules"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return {found.strip() for found in
            re.findall(r"^\s*path\s*=\s*(.+)$", text, re.M)}


def another_repo(folder: Path, root: str | Path) -> bool:
    """Whether that folder is a git repository of its own rather than ours.

    Task 08 is: a property project is its own repository, kept here
    as a submodule, and the workspace's own rule is that a task which is its
    own repository is never written into.
    """
    try:
        rel = str(folder.resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return False
    return rel in submodules(root) or (folder / ".git").exists()


def _git_root(root: Path) -> Path | None:
    """The git checkout the workspace is in, or None when it is not in one."""
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(root),
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    found = out.stdout.strip()
    return Path(found) if out.returncode == 0 and found else None


def sidecar_path(folder: Path, root: str | Path) -> Path:
    """Where a folder's sidecar is, which is inside it unless it cannot be.

    A folder that is another repository gets its sidecar **beside** it instead,
    named after it: `.object.08.property-project.json` in the project
    that owns it. Nothing is written into the other repository, which is the
    workspace's own rule, and the object still exists, has an id, has an owner
    and is on the screen with everything else.
    """
    if another_repo(folder, root):
        return folder.parent / f".object.{folder.name}.json"
    return folder / SIDECAR


def read_sidecar(folder: Path, root: str | Path) -> dict | None:
    """What a folder says it is, or None when it says nothing."""
    path = sidecar_path(folder, root)
    try:
        with open(path, encoding="utf-8") as fh:
            body = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise Refused(f"{path} is not readable as JSON: {exc}") from exc
    if not isinstance(body, dict) or body.get("type") not in objects.NESTS:
        raise Refused(f"{path} does not say whether it is a project or a task")
    return body


def write_sidecar(folder: Path, node: dict, root: str | Path) -> None:
    """Write one sidecar, in the four fields and that order, atomically."""
    body = {"id": node["id"], "type": node["type"], "title": node["title"],
            "owner": node["owner"]}
    path = sidecar_path(folder, root)
    fileutil.write_json_atomic(path, body, end="\n", spare=path.with_name(path.name + ".new"),
                               tidy=False, indent=2, ensure_ascii=False)


def _sidecar_id(root: Path, folder: str) -> str:
    """The id the folder itself says it has, or "" when it says nothing."""
    if not folder:
        return ""
    try:
        said = read_sidecar(root / folder, root)
    except (Refused, OSError):
        return ""
    return str((said or {}).get("id") or "")


def _title_on_disk(root: Path, folder: str) -> str:
    """The title the folder itself says it has, or "" when it says nothing."""
    if not folder:
        return ""
    try:
        said = read_sidecar(root / folder, root)
    except (Refused, OSError):
        return ""
    return str((said or {}).get("title") or "")


def new_id(name: str, type: str, *, inside_a_task: bool) -> str:
    """The id a folder gets the first time it is given a sidecar.

    A numbered task under a project keeps `task-NN`, which is what the rest of
    this machine already calls it. Everything else is a uuid, generated once
    and written down, so a rename is a rename rather than a new object.

    A step is always a uuid, and that is load-bearing rather than tidy. Step
    numbers repeat - the workspace has two `30-12` folders and two `30-20` -
    and task 01 holds task 02's files in a folder called
    `02.parts-manuals`, which read as a number would be `task-2`, with
    `03.parts-pdfs` beside it colliding head-on with
    `03.market-research`. A step has no number anybody says out loud, so it
    gets no name made out of one.

    **`artifacts.task_id` is what makes the name, and it is asked rather than
    copied.** There are not two rules here; there was, for one day, and it cost
    a task browser that would not draw at all. This function stripped the
    leading zero and answered `task-1`, and `artifacts.task_id` kept it and
    answered `task-01`, which is what every row in the live database has been
    called since cards were first filed under one. So importing the map onto a
    database that already knew these tasks tried to make a second row with the
    same number, and SQLite refused it: `UNIQUE constraint failed: task.number`,
    on every one of the eight single-digit tasks.
    """
    if type == "task" and not inside_a_task and TASK_FOLDER.match(name):
        from . import artifacts

        return artifacts.task_id(name)
    return str(uuid.uuid4())


def is_a_task(name: str, *, inside_a_task: bool) -> bool:
    """Whether a folder's name says it is a task, given where it sits.

    Under a project a task is `NN.name`, the number the person says out loud.
    Inside a task anything starting with a number is a step, which is a task
    nested in a task, and anything else - `results`, `context`, `source`,
    `vendor`, `texts`, `screenshots` - is a folder holding something and stays
    one.
    """
    return bool(STEP_NAME.match(name) if inside_a_task else TASK_FOLDER.match(name))


def title_of(folder: Path, name: str, *, listed: bool = True) -> str:
    """The title for a folder, from its task's list of steps or its own name.

    A step's display title is written in its task's list of steps, in the
    task's meta (`rouh/taskmeta.py`), and is the name the person gave it rather than the
    folder they happened to type.
    """
    from . import taskmeta

    written = (taskmeta.steps_of(folder.parent).get(name) or {}) if listed else {}
    written = written.get("title") if isinstance(written, dict) else None
    if isinstance(written, str) and written.strip():
        return written.strip()
    return steps._words(name) or name


def _skip(name: str) -> bool:
    return name.startswith(".") or name in NOT_OBJECTS


def ensure_sidecars(root: str | Path, *, titles: dict[str, str] | None = None,
                    listed: bool = True) -> int:
    """Give every folder that is an object a sidecar, and leave the rest alone.

    Walks down from the top-level project folders. A folder that already has a
    sidecar keeps its id, whatever else has changed about it: the id is the
    identity and is never made twice. How many were written is the answer.

    **Three ways a folder is an object, and no fourth.** It already has a
    sidecar; or `titles` names it, which is how a project is declared; or its
    name is a numbered task under a project or a numbered step inside a task.
    Everything else - `source-code`, `images`, `results`, a folder somebody
    made to hold something - is a folder, and stays one.

    `titles` is keyed by the path relative to the root and says what each
    project is called, because a project's title is not its folder name: `acme`
    is "ACME", not "Acme". A project added later is declared the same way, or by
    writing its `.object.json` by hand.

    `listed` False names a new step by its folder alone, without asking its task's
    meta: for a workspace being built before any database is behind it.
    """
    root = Path(root)
    titles = titles or {}
    written = 0

    def walk(folder: Path, owner: str | None, inside_a_task: bool) -> None:
        nonlocal written
        rel = str(folder.relative_to(root))
        have = read_sidecar(folder, root)
        if have is None:
            if rel in titles:
                type = "project"
            elif is_a_task(folder.name, inside_a_task=inside_a_task):
                type = "task"
            else:
                return      # a folder, and not an object
            have = {"id": new_id(folder.name, type, inside_a_task=inside_a_task),
                    "type": type,
                    "title": titles.get(rel) or title_of(folder, folder.name, listed=listed),
                    "owner": owner}
            write_sidecar(folder, have, root)
            written += 1
        elif have.get("owner") != owner:
            have["owner"] = owner
            write_sidecar(folder, have, root)
            written += 1
        if another_repo(folder, root):
            return          # its insides are its own repository's business
        for child in sorted(folder.iterdir()):
            if child.is_dir() and not child.is_symlink() and not _skip(child.name):
                walk(child, have["id"], have["type"] == "task")

    for top in sorted(root.iterdir()):
        if not top.is_dir() or _skip(top.name):
            continue
        # A top-level folder is part of the tree because it is named as one, or
        # because it already has a sidecar. The workspace root also holds
        # control files, `_context`, `bin` and the retired proxy, and none of
        # those is an object.
        if top.name in titles or (top / SIDECAR).is_file():
            walk(top, None, False)
    return written


# ---------------------------------------------------------------------------
# The tree, read back off the disk
# ---------------------------------------------------------------------------


def read_tree(root: str | Path, under: str = "") -> list[Node]:
    """Every object folder under the root, parents before children.

    The sidecars are the whole of what is read: a folder with one is an object,
    a folder without one is not, and the owner is the nearest folder above it
    that has one. Nothing here reads a folder's name to decide anything.

    `under` reads one folder and what is inside it, and nothing beside it: a
    workspace of 3,000 folders takes six seconds to read whole.
    """
    root = Path(root)
    out: list[Node] = []

    def walk(folder: Path, owner: str | None, inside_a_task: bool) -> None:
        here = owner
        deeper = inside_a_task
        side = read_sidecar(folder, root)
        if side is not None:
            name = folder.name
            # Only a task under a project has a number. A step's number is not
            # unique and is not what anybody calls it, and `task.number` is
            # unique in the schema, so leaving it empty is the truth rather
            # than a gap.
            number = None
            if side["type"] == "task" and not inside_a_task and TASK_FOLDER.match(name):
                number = int(TASK_FOLDER.match(name).group(1))
            out.append(Node(
                rel=str(folder.relative_to(root)), type=side["type"], id=side["id"],
                title=side.get("title") or name, owner=side.get("owner"),
                number=number, slug=name))
            here = side["id"]
            deeper = side["type"] == "task"
        if another_repo(folder, root):
            return
        for child in sorted(folder.iterdir()):
            if child.is_dir() and not child.is_symlink() and not _skip(child.name):
                walk(child, here, deeper)

    if under:
        if (root / under).is_dir():
            walk(root / under, None, False)
        return out
    for top in sorted(root.iterdir()):
        if top.is_dir() and not _skip(top.name):
            walk(top, None, False)
    return out
