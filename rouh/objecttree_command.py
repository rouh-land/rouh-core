"""The command: what `rouh objecttree` and `python -m rouh.objecttree` do with
the words they are given.

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import objects
from .config import config
from .objecttree_content import drifted, reindex
from .objecttree_disk import Refused, ensure_sidecars
from .objecttree_making import create
from .objecttree_map import MAP_FILE, build_map, import_map
from .objecttree_moving import move
from .objecttree_tidy import verify


def default_root() -> str:
    """The workspace to work on when none is named.

    The one Rouh itself reads (`config._workspace_root`, the installation's
    `ROUH_WORKSPACE`), so this command and the running server never disagree
    about which workspace they are talking about. Where nothing is configured,
    the workspace this is run inside: the nearest folder up from here with the
    map in it, or a `workspace/` with the map in it right here, which is how a
    checkout from before the workspace had a repository of its own holds it.
    `bin/rouh` sets the first from the second for a run in a workspace.
    """
    if config.assistant_repo:
        return config.assistant_repo
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / MAP_FILE).is_file():
            return str(folder)
    if (here / "workspace" / MAP_FILE).is_file():
        return str(here / "workspace")
    return ""


def main(argv: list[str] | None = None, *, out=None, err=None) -> int:
    """The command, writing to `out` and `err` (standard output and error unless
    told), which is how Rouh runs it for a job that asked over `/internal/objecttree`
    (`rouh/web/objecttreeapi.py`) and hands back what it said."""
    out = out or sys.stdout
    err = err or sys.stderr

    def say(*words, file=None) -> None:
        print(*words, file=file or out)

    class Parser(argparse.ArgumentParser):
        """Its usage and its complaints to `out` and `err` as well, not to the server's log."""

        def _print_message(self, message, file=None):
            if message:
                (err if file is sys.stderr else out).write(message)

    ap = Parser(
        prog="rouh objecttree",
        description="The workspace as a tree of objects: sidecars, the map, "
                    "the rows, and the index of what the files say.")
    ap.add_argument("--root", default="", help="the workspace, if not the usual one")
    # `--db` named a SQLite file until 23 September 2026. There is one
    # database now, Django's, and the environment says which (`rouh/config.py`),
    # so the flag is still taken and means nothing.
    ap.add_argument("--db", default="", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="what", required=True)

    sides = sub.add_parser("sidecars", help="give every object folder a .object.json")
    sides.add_argument("--titles", default="",
                       help="JSON naming the top-level and project folders")

    mapped = sub.add_parser("map", help="write _migration-map.json from the tree")
    mapped.add_argument("--repo", default="", help="the git checkout, for the dates")

    made = sub.add_parser("create", help="make a project, a task or a step")
    made.add_argument("title")
    made.add_argument("--type", default="task", choices=sorted(objects.NESTS))
    made.add_argument("--owner", default="", help="the id of whatever holds it")

    moved = sub.add_parser("move", help="put an object under a different owner")
    moved.add_argument("id")
    moved.add_argument("--to", default="", help="the new owner's id, or nothing for the top")

    sub.add_parser("import", help="make the database say what the map says")
    sub.add_parser("verify", help="check the tree and the rows against each other")
    sub.add_parser("reindex", help="rebuild the content index from the files")
    sub.add_parser("drift", help="which files have changed since they were indexed")
    sub.add_parser("tree", help="print the hierarchy as the database holds it")

    found = sub.add_parser("search", help="search the content index")
    found.add_argument("words", nargs="+")

    args = ap.parse_args(argv)
    root = args.root or default_root()
    if not os.path.isdir(root):
        say(f"no workspace at {root}", file=err)
        return 2

    if args.what == "sidecars":
        titles = json.loads(args.titles) if args.titles else {}
        say(f"{ensure_sidecars(root, titles=titles)} sidecar(s) written under {root}")
        return 0

    if args.what == "map":
        body = build_map(root, args.repo or None)
        path = Path(root) / MAP_FILE
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(body, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        say(f"{len(body['objects'])} object(s) written to {path}")
        return 0

    store = objects.ObjectStore()

    if args.what == "create":
        try:
            made = create(root, store, type=args.type, title=args.title,
                          owner=args.owner)
        except Refused as exc:
            say(exc, file=err)
            return 1
        say(f"{made['type']} {made['id']} at {made['rel']}")
        return 0

    if args.what == "move":
        try:
            done = move(root, store, args.id, args.to)
        except Refused as exc:
            say(exc, file=err)
            return 1
        if not done["moved"]:
            say(f"{args.id} is already there")
            return 0
        say(f"{done['was']} -> {done['rel']} ({done['how']}),"
              f" {done['objects']} row(s) followed it")
        return 0

    if args.what == "import":
        counts = import_map(root, store)
        say(f"{counts['objects']} object(s) in the map: "
              f"{counts['projects']} project(s) and {counts['tasks']} task(s) made, "
              f"{counts['updated']} row(s) already there and brought up to date, "
              f"{counts['links']} owner link(s)")
        return 0

    if args.what == "verify":
        report = verify(root, store)
        counts = report["counts"]
        say(f"{counts['folders']} object folder(s) on disk, {counts['rows']} row(s): "
              f"{counts['projects']} project(s), {counts['tasks']} task(s), "
              f"{counts['owns_links']} owner link(s)")
        say("at the top, owned by nothing: " + ", ".join(counts["at_the_top"]))
        for what, who in report["problems"].items():
            if who:
                say(f"\n{what.replace('_', ' ')}: {len(who)}")
                for one in who[:40]:
                    say(f"  {one}")
        say("\nthe tree and the rows agree" if report["ok"]
              else "\nthey do not agree")
        return 0 if report["ok"] else 1

    if args.what == "reindex":
        counts = reindex(root, store)
        say(f"{counts['files']} file(s) indexed under {counts['objects']} object(s)")
        return 0

    if args.what == "drift":
        out = drifted(root, store)
        for one in out:
            say(one)
        say(f"{len(out)} file(s) have moved on from the index" if out
              else "every indexed file still hashes to what the index holds")
        return 0

    if args.what == "tree":
        rows = {row["id"]: row for row in store.objects()}
        under: dict[str | None, list[str]] = {}
        for src_type, src_id, dst_type, dst_id in store.owns_edges():
            if dst_type in objects.NESTS:
                under.setdefault(src_id, []).append(dst_id)
        tops = [i for i in rows if not any(i in kids for kids in under.values())]

        def show(ident: str, depth: int) -> None:
            row = rows.get(ident)
            if row is None:
                return
            number = f"{row['number']} " if row["number"] is not None else ""
            say(f"{'  ' * depth}{number}{row['title']} ({row['type']})")
            for kid in sorted(under.get(ident, []),
                              key=lambda k: (rows.get(k, {}).get("number") or 0,
                                             rows.get(k, {}).get("slug") or "")):
                show(kid, depth + 1)

        for top in sorted(tops, key=lambda i: rows[i]["title"]):
            show(top, 0)
        return 0

    if args.what == "search":
        hits = store.search_content(" ".join(args.words))
        rows = {row["id"]: row for row in store.objects()}
        for hit in hits:
            owner = rows.get(hit["object_id"], {}).get("title") or hit["object_id"]
            say(f"{hit['path']}  [{owner}]\n    {hit['hit'].strip()}")
        say(f"{len(hits)} file(s) match")
        return 0

    return 2
