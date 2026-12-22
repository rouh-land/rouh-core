"""Which real workspace a test world copies, when it copies one.

A world that is about the person's own tree (`rouh_with_tree` in
tests/e2e/conftest.py, `rouh/testing/browser.py`) copies a real workspace into
itself and never touches the original. Until 21 October 2026 that was the
`workspace/` of the checkout the suite ran out of. The workspace is a
repository of its own now, and Rouh's code holds none of it, so the copy comes
from a setting:

- `ROUH_TEST_WORKSPACE`, a workspace to copy, said for the suite;
- else the installation's own, `ROUH_WORKSPACE` (or `ROUH_ASSISTANT_REPO`);
- else `workspace/` in this checkout, which a checkout from before the split
  still holds;
- else the one program's checkout of the workspace (`ONE_WORKSPACE`, or
  `/srv/spaces/workspace`), which is what a run on the server has beside it;
- else `~/workspace`, the clone a run in the containers' worker has in its home.
  Without it a landing's own check of the screens again (`record.py refresh`)
  could not stand the talking world up in the worker (9 December 2026).

Only a folder with `_migration-map.json` in it is a workspace. None at all is a
plain error that says what to set, never a world with nothing in it.
"""
from __future__ import annotations

import os
import shutil

from . import scratchenv

MAP = "_migration-map.json"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def candidates() -> list[str]:
    said = [scratchenv.outside(name)
            for name in ("ROUH_TEST_WORKSPACE", "ROUH_WORKSPACE", "ROUH_ASSISTANT_REPO",
                         "JARVIS_ASSISTANT_REPO")]
    return [p for p in (*said, os.path.join(REPO, "workspace"),
                        scratchenv.outside("ONE_WORKSPACE"), "/srv/spaces/workspace",
                        os.path.join(scratchenv.outside("HOME"), "workspace")) if p]


def source() -> str:
    for path in candidates():
        if os.path.isfile(os.path.join(path, MAP)):
            return path
    raise RuntimeError("there is no workspace to copy into this world: set ROUH_TEST_WORKSPACE "
                       "to a checkout of one (a folder with _migration-map.json in it)")


def copy(target) -> None:
    """The workspace copied to `target`, with nothing in it that leads back out.

    A task's `files` is a link to its folder in the live file store (`filestore.link_task_folder`), so until
    22 December 2026 a world that saved a file in a task's folder wrote it beside the person's real ones. A link
    to anywhere outside the workspace is left out, and the world's Rouh makes its own to its own store."""
    root = source()
    inside = os.path.realpath(root) + os.sep
    named = shutil.ignore_patterns(".git", "node_modules", "temp", "*.sqlite3*")

    def left_out(folder, names):
        paths = {name: os.path.join(folder, name) for name in names}
        return named(folder, names) | {name for name, path in paths.items() if os.path.islink(path) and not (
            os.path.realpath(path) + os.sep).startswith(inside)}

    shutil.copytree(root, target, symlinks=True, ignore=left_out)
