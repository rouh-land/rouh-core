"""The workspace as a tree of objects, and the words in its files.

The person's workspace used to be a flat list: `tasks/NN.name`, every task
beside every other, with a category written down for each in
`_categories.json`. On 21 September 2026 it became a tree, and this module is
the join between that tree on disk and the rows in `objects.py`.

    workspace/
      work/                     a project, owned by nothing: a group
        acme/                   a project, owned by Work
          06.hiring-devs/       a task, owned by Acme
            06-03.round-three/  a task, owned by task 6
      private/
        personal/
          38.home-garden/
            38-01.soil-and-planting/

Three rules and no fourth: a project may own projects and tasks, a task may own
tasks, and a task may never own a project. There is no group object anywhere.
Work and Personal are ordinary top-level projects, and a project at the top with
no owner is a group, because that is what being at the top means.

## What makes a folder an object

**A folder with `.object.json` in it is an object, and nothing else is.** The
sidecar holds four things - a stable id, the type, the title and the owner's id
- and that is the whole of it. Which means the tree is self-describing: a walk
that finds sidecars finds the objects, at any depth, without knowing anything
about what folders are called, and a folder that is not an object (`source-code`,
`images`, `temp`) is skipped by the same rule that finds the ones that are.

The names still matter once, when a sidecar is first written for a folder that
has never had one (`ensure_sidecars`): under a project, `NN.name` is a task;
inside a task, `NN-MM.name` is a step, which is a task nested in a task; a
project is named rather than guessed at; and anything else is a folder and
stays one. After that the file is the answer and the name is only a name,
which is what lets a folder be renamed without the object becoming a different
object.

## Why most ids are a uuid and some are not

The sidecar's id is generated once and then never derived from anything again,
which is what makes it stable when a folder is renamed or moved. For a project
and for a step that is a uuid, because neither has ever had a name the rest of
Rouh calls it by.

**A numbered task keeps the id it already has.** `tasks/30.jarvis` has been
`task-30` everywhere in this machine since step four - `artifacts.task_id`
mints it, cards are filed under it, a conversation is owned by it - and minting
a uuid beside it would give the same task two identities to join on, which is
the one thing `objects.py` exists to be rid of. So a task folder named `NN.name`
is `task-NN`, written into the sidecar once like any other id.

A step's number is not unique - the workspace has two `30-12` folders and two
`30-20` folders - so a step is a uuid rather than `task-30-12`, and its `number`
column is left empty. `number` is the one the person says out loud, and they
never say a step's.

## The files own the words

Every AGENTS.md, every note and every built `index.html` stays a file on disk,
in git. None of that text goes into the database as the truth, because Claude
Code writes it with Read, Edit, Grep and Glob, and a bespoke API for editing a
paragraph would be used worse - and because the whole point of bringing the
workspace in with its 380 commits was to keep `git log --follow` and `git blame`
working on every line.

What the database gets is a **derived index**: for each object, the full text of
its own files and a sha256 of each. `reindex` rebuilds it from disk. It is
throwaway by design - lose it and it comes back - and it buys two things that
are hard without it: one search over everything, and a way to see that a file
has changed under a row.

## Where each part is

This module is what everybody imports and what the command starts; each subject
is a module of its own behind it, and each imports only those above it.

- `objecttree_disk` - the sidecars, which folders are objects, the tree read back.
- `objecttree_map` - `_migration-map.json`, and taking the tree into the rows.
- `objecttree_numbers` - the next free number, and a folder's name from a title.
- `objecttree_content` - the derived index of the words in the files.
- `objecttree_making` - `create`, and what every write to the tree goes through.
- `objecttree_moving` - `move`: the link, then the folder with `git mv`.
- `objecttree_erasing` - `erase`: the folders and the map's lines.
- `objecttree_tidy` - `tidy`, the repairs, and `verify`.
- `objecttree_command` - the command itself.
"""
from __future__ import annotations

# Django first, before anything below that reads the database. This module is
# also a command a person runs (`python -m rouh.objecttree`), and then nothing
# else has set Django up by the time `objects` is imported; inside the server,
# where it already is, this does nothing.
from .project import setup as _setup_django

_setup_django()

from .objecttree_command import main
from .objecttree_content import ensure_indexed, refresh, reindex  # noqa: F401
from .objecttree_disk import (NOT_OBJECTS, ORGANISING, SIDECAR, STEP_NAME, Refused,  # noqa: F401
                              another_repo, ensure_sidecars, is_a_task, read_sidecar, read_tree,
                              sidecar_path, title_of, write_sidecar)
from .objecttree_erasing import _forget_in_map, erase  # noqa: F401
from .objecttree_making import WRITTEN, _written, create, tree_now  # noqa: F401
from .objecttree_map import MAP_FILE, build_map, ensure_imported, has_map, import_map  # noqa: F401
from .objecttree_moving import move  # noqa: F401
from .objecttree_numbers import slug_of  # noqa: F401
from .objecttree_tidy import columns_are_folders, tidy, verify  # noqa: F401


if __name__ == "__main__":
    raise SystemExit(main())
