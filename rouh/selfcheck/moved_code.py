"""A release that splits a file still brings in a Rouh that changed that file, with its own lines where the code went.

30 December 2026: a release cut a file of 2,500 lines into nine, and a Rouh with a change of its own in it could
not take that release or any after it. To git every line of the old file was gone; the model asked to fit it had read
the file in parts, so it may only make small exact edits, and the files the code went to were closed to it. Nothing
failed here that day, so these do, in the **own** group, which every change passes before it goes live. A made-up Rouh,
with changes of its own all through a large file, meets a release that splits that file:

- `split_takes_its_own_lines`: the update brings the release in with no model, each own line where its code now is,
  what it needs imported there, and the code runs; the same change by change (`sort_files`);
- `split_leaves_nothing_out_in_silence`: an own change whose code the release rewrote is handed to a model with the
  place it belongs, open to small edits, and an answer that drops it without a word is refused;
- `long_line_keeps_both_additions`: an own line beside the release's, in a file that has one very long line, needs
  no model, while a minified library is still never merged so;
- `left_out_comes_back`: a change that Unstuck left out whole is laid back where its code now is;
- `record_keeps_what_went_live`: looking at the update's record the moment a release goes live never writes an older
  copy of it back.
"""
from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from . import expect

PARTS = ("alpha", "beta", "gamma")
EACH = 60


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **{f"GIT_{who}_{what}": said for who in ("AUTHOR", "COMMITTER")
                            for what, said in (("NAME", "A Rouh"), ("EMAIL", "rouh@example.test"))}}
    r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=str(cwd), env=env, capture_output=True, text=True, timeout=120)
    expect(r.returncode == 0, f"git {args[0]} failed while making the check's repositories: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def _part(part: str) -> str:
    return "\n".join(f"def {part}_{i}(value):\n    first_{part}_{i} = value + {i}\n    second_{part}_{i} = first_{part}_{i} * 2\n"
                     f"    return second_{part}_{i}\n\n" for i in range(EACH))


def _worlds(root: Path) -> dict:
    """A shared main with a large file and the commit that splits it, and a Rouh on the one before."""
    head = '"""The tree."""\nimport os\n\n\n'
    main = root / "main"
    (main / "app").mkdir(parents=True)
    _git(main, "init", "-q", "-b", "main")
    (main / "app/__init__.py").write_text("")
    (main / "app/tree.py").write_text(head + "\n".join(map(_part, PARTS)))
    (main / "app/uses.py").write_text("from . import tree\n\n\ndef total():\n    return tree.alpha_1(1) + tree.gamma_1(1)\n")
    _git(main, "add", "-A")
    _git(main, "commit", "-q", "-m", "the release before")
    base = _git(main, "rev-parse", "HEAD")
    for part in PARTS:
        (main / f"app/tree_{part}.py").write_text(f'"""{part} of the tree."""\n\n\n' + _part(part))
    (main / "app/tree.py").write_text('"""The tree, under its old name."""\n' + "".join(
        f"from .tree_{part} import (  # noqa: F401\n" + "".join(f"    {part}_{i},\n" for i in range(EACH)) + ")\n" for part in PARTS))
    _git(main, "add", "-A")
    _git(main, "commit", "-q", "-m", "refactor: the tree in three files")
    split = _git(main, "rev-parse", "HEAD")
    folder = root / "update"
    folder.mkdir()
    _git(root, "clone", "-q", "--bare", str(main), str(folder / "master.git"))
    code = root / "code"
    _git(root, "clone", "-q", str(main), str(code))
    _git(code, "checkout", "-q", "-B", "main", base)
    return {"base": base, "split": split, "folder": folder, "code": code}


def _own_change(code: Path) -> str:
    """The Rouh's own: a line in each part, one that needs an import the split file no longer has, and a function."""
    path = code / "app/tree.py"
    text = path.read_text()
    text = text.replace("import os\n", "import os\nimport json\n", 1)
    for part in PARTS:
        text = text.replace(f"    second_{part}_30 = first_{part}_30 * 2\n",
                            f"    second_{part}_30 = first_{part}_30 * 2\n    second_{part}_30 += len(json.dumps(['own {part}']))\n", 1)
    # One word for another is a change of the owner's as much as a new line is.
    text = text.replace("    return second_gamma_50\n", "    return first_gamma_50\n", 1)
    text = text.replace("def beta_41(value):\n", "def beta_own(value):\n    return os.path.join('own', str(beta_40(value)))\n\n\ndef beta_41(value):\n", 1)
    path.write_text(text)
    (code / "app/own_page.py").write_text("from .tree import beta_own\n\n\ndef page():\n    return beta_own(1)\n")
    _git(code, "add", "-A")
    _git(code, "commit", "-q", "-m", "my own lines in the tree")
    return _git(code, "rev-parse", "HEAD")


@contextlib.contextmanager
def _update(world: dict):
    """The real update step, over the made-up Rouh."""
    from rouh import code_evolution as ev

    kept = {k: os.environ.get(k) for k in ("ROUH_APP_DIR", "ROUH_CODE_UPDATE_DIR")}
    start, end = list(ev._START), list(ev._END)
    os.environ.update(ROUH_APP_DIR=str(world["code"]), ROUH_CODE_UPDATE_DIR=str(world["folder"]))
    ev._START[:], ev._END[:] = [], []
    try:
        yield ev
    finally:
        ev._START[:], ev._END[:] = start, end
        for k, v in kept.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def _work(world: dict, root: Path, name: str) -> Path:
    work = root / name
    _git(root, "clone", "-q", "--no-hardlinks", str(world["code"]), str(work))
    _git(work, "fetch", "-q", str(world["folder"] / "master.git"), world["split"])
    return work


def _runs(folder: Path, how: str) -> None:
    """The code as it came out does what this Rouh's own change made it do."""
    program = ("from app import own_page, tree, uses\n"
               "assert own_page.page() == 'own/82', own_page.page()\n"
               "assert [tree.alpha_30(0), tree.beta_30(0), tree.gamma_30(0)] == [73, 72, 73]\n"
               "assert tree.gamma_50(0) == 50, 'one word changed for another was lost'\n"
               "assert uses.total() == 8\n")
    r = subprocess.run([sys.executable, "-B", "-c", program], cwd=str(folder), capture_output=True, text=True, timeout=60)
    expect(r.returncode == 0, f"{how}, the code does not do what this Rouh's own change made it do: {r.stderr.strip()[-400:]}")
    for part in PARTS:
        there = [f.name for f in sorted((folder / "app").glob("tree*.py")) if f"own {part}" in f.read_text()]
        expect(there == [f"tree_{part}.py"], f"{how}, the own line of {part} is in {there or 'no file'}, not once where the release put its code")


def split_takes_its_own_lines() -> None:
    with tempfile.TemporaryDirectory(prefix="rouh-check-moved-") as tmp:
        root = Path(tmp)
        world = _worlds(root)
        _own_change(world["code"])
        with _update(world) as ev:
            work = _work(world, root, "whole")
            tree, clashes = ev.whole_merge(work, world["base"], world["split"])
            expect(tree and not clashes, f"a release that splits a file this Rouh changed does not go in: it stops at {clashes}")
            _git(work, "read-tree", "-u", "--reset", tree)
            _runs(work, "taken whole")
            work = _work(world, root, "one")
            row = {"master": world["split"], "parent": world["base"], "purpose": "the tree in three files",
                   "files": _git(world["folder"] / "master.git", "diff", "--name-only", "--no-renames", world["base"], world["split"]).split()}
            sort = ev.sort_files(row, work)
            expect(not sort["clash"] and not sort["whole"], f"taken change by change, the split still clashes in {sort['clash'] + sort['whole']}")
            ev.copy_exact(row, work, sort["exact"])
            for f, data in {**sort["merged"], **sort["carried"]}.items():
                (work / f).write_bytes(data)
            _runs(work, "taken change by change")


def split_leaves_nothing_out_in_silence() -> None:
    with tempfile.TemporaryDirectory(prefix="rouh-check-moved-") as tmp:
        root = Path(tmp)
        world = _worlds(root)
        path = world["code"] / "app/tree.py"
        body = path.read_text()
        # A function the release does not have in any file: what this Rouh made of it has no place of its own.
        gone = "def beta_9(value):\n    first_beta_9 = value + 9\n    second_beta_9 = first_beta_9 * 2\n    return second_beta_9\n"
        expect(gone in body, "the check's own file is not what it should be")
        path.write_text(body.replace(gone, gone.replace("    return", "    second_beta_9 += int('90210')\n    return")))
        _git(world["code"], "commit", "-qam", "my own line in beta_9")
        master = root / "main"
        beta = master / "app/tree_beta.py"
        beta.write_text(beta.read_text().replace(gone, "def beta_9(value):\n    return sum((value, 9, value, 9))\n"))
        _git(master, "commit", "-q", "-a", "--amend", "--no-edit")
        world["split"] = _git(master, "rev-parse", "HEAD")
        _git(world["folder"] / "master.git", "fetch", "-q", str(master), "+main:main")
        with _update(world) as ev:
            work = _work(world, root, "work")
            tree, clashes = ev.whole_merge(work, world["base"], world["split"])
            expect(not tree and clashes == ["app/tree.py"], f"an own change with no place of its own was let through in silence ({clashes})")
            row = {"master": world["split"], "parent": world["base"], "purpose": "the tree in three files",
                   "files": _git(world["folder"] / "master.git", "diff", "--name-only", "--no-renames", world["base"], world["split"]).split()}
            row.update(database=False, security=False)
            asked: list[dict] = []

            def helper(view: dict, folder: Path, feedback: str = "") -> dict:
                """Drops the change at first, as a model may; told so, it lays it with one small edit."""
                asked.append({"left": ev._left_to_carry(view, folder)["own_changes_left"], "open": view["to_adapt"], "feedback": feedback})
                if feedback:
                    there = folder / "app/tree_beta.py"
                    there.write_text(there.read_text().replace(
                        "    return sum((value, 9, value, 9))\n", "    second_beta_9 = sum((value, 9, value, 9))\n"
                        "    second_beta_9 += int('90210')\n    return second_beta_9\n"))
                return {"reason": "laid", "proof": "", "model": "a stand-in"}

            real = {k: getattr(ev, k) for k in ("adapt", "model_pick", "core_features")}
            ev.adapt, ev.model_pick, ev.core_features = helper, lambda *a, **k: None, lambda: {"exact_copies": 1}
            try:
                done = ev.prepare(row, work, _git(work, "rev-parse", "HEAD"))
            finally:
                for k, v in real.items():
                    setattr(ev, k, v)
            expect(asked and "app/tree_beta.py" in asked[0]["open"], "the file the code went to is closed to the model asked to put an own change there")
            left = asked[0]["left"]
            expect(len(left) == 1 and "90210" in left[0]["this_rouh_has"] and left[0]["the_code_around_it_is_now"][0]["file"] == "app/tree_beta.py",
                   "the model is not told which own change is left and where its code is now")
            expect(len(asked) == 2 and "left out" in asked[1]["feedback"],
                   "an answer that drops an own change without saying so is taken, or is not told at once what was wrong")
            expect("90210" in _git(work, "show", done["commit"] + ":app/tree_beta.py"), "the own change is not in the code that came out")


def long_line_keeps_both_additions() -> None:
    """31 December 2026: rouh/project/urls.py has one line of 2,800 characters, so the update read it as a library.
    A Rouh whose own page address stood where a release added one of its own was stuck there."""
    def page(*names: str) -> str:
        return ("from app import pages\n\nSECTIONS = '" + "section|" * 350 + "'\n\nurls = [\n"
                + "".join(f'    ("api/{n}", pages.{n}),\n' for n in names) + "]\n")

    def packed(name: str) -> str:
        return "".join(f"/*{n}*/" + "x();" * 700 + "\n" for n in ("a", name, "b") if n)

    old, tail = [f"page_{i}" for i in range(12)], [f"last_{i}" for i in range(12)]
    with tempfile.TemporaryDirectory(prefix="rouh-check-long-") as tmp:
        root = Path(tmp)
        main, code, folder = root / "main", root / "code", root / "update"
        (main / "app").mkdir(parents=True)
        folder.mkdir()
        _git(main, "init", "-q", "-b", "main")

        def write(at: Path, own: list[str], lib: str, said: str) -> str:
            (at / "app/urls.py").write_text(page(*old, *own, *tail))
            (at / "app/lib.min.js").write_text(packed(lib))
            _git(at, "add", "-A")
            _git(at, "commit", "-q", "-m", said)
            return _git(at, "rev-parse", "HEAD")

        base = write(main, [], "", "the release before")
        _git(root, "clone", "-q", str(main), str(code))
        added = write(main, ["pool_genes", "pool_family"], "", "two addresses more")
        library = write(main, ["pool_genes", "pool_family"], "theirs", "a new version of the library")
        _git(root, "clone", "-q", "--bare", str(main), str(folder / "master.git"))
        world = {"code": code, "folder": folder, "split": library}
        write(code, ["garden"], "", "my own page")
        with _update(world) as ev:
            work = _work(world, root, "whole")
            tree, clashes = ev.whole_merge(work, base, added)
            expect(tree and not clashes, f"an own page address beside the release's stops the update at {clashes}")
            expect(_git(work, "show", f"{tree}:app/urls.py") == page(*old, "pool_genes", "pool_family", "garden", *tail).strip(),
                   "the release's addresses and this Rouh's own are not all there once")
            row = {"master": added, "parent": base, "purpose": "two addresses more", "files": ["app/urls.py"], "opaque": ["app/urls.py"]}
            sort = ev.sort_files(row, work)
            expect("app/urls.py" in sort["merged"] and not sort["clash"] and not sort["whole"],
                   f"taken change by change, an own page address beside the release's is no plain merge: {sort['clash'] or sort['whole']}")
            write(code, ["garden"], "mine", "my own line in the library")
            work = _work(world, root, "library")
            tree, clashes = ev.whole_merge(work, base, library)
            expect(clashes == ["app/lib.min.js"], f"two versions of a minified library were merged into one: {clashes or 'no clash'}")


def left_out_comes_back() -> None:
    from rouh import guardface

    with tempfile.TemporaryDirectory(prefix="rouh-check-moved-") as tmp:
        root = Path(tmp)
        world = _worlds(root)
        code, before = world["code"], _own_change(world["code"])
        # As bin/rouh-catch-up leaves it: the release's files, the old code in the history, and what was left out named.
        _git(code, "fetch", "-q", str(world["folder"] / "master.git"), world["split"])
        tree = _git(code, "rev-parse", world["split"] + "^{tree}")
        caught = _git(code, "commit-tree", tree, "-p", before, "-p", world["split"], "-m", "Rouh, the release",
                      "-m", "Its own changes left out whole, because their lines did not fit beside the release's (they are in its "
                      "history, before this commit):\n- my own lines in the tree", "-m", "Rouh-release: " + world["split"])
        _git(code, "reset", "-q", "--hard", caught)
        asked: list[dict] = []

        def ask(op: str, **more) -> dict:
            if op == "status":
                return {"unstuck": {"ok": True, "going": False, "before": 3, "commit": caught}}
            if op == "points":
                return {"points": [{"n": 4, "commit": caught}, {"n": 3, "commit": before}]}
            asked.append(more)
            return {"ok": True}

        real = guardface.ask
        with _update(world) as ev:
            ev.save({"through": world["split"], "changes": []})
            newer, guardface.ask, ev._newer = ev._newer, ask, lambda *_: None
            try:
                said = ev.put_back_own()
                again = ev.put_back_own()
            finally:
                guardface.ask, ev._newer = real, newer
        expect(said and len(asked) == 1, "what an update left out of this Rouh's own code is not put back")
        expect(not again, "what was put back is put back again at every look")
        _git(code, "read-tree", "-u", "--reset", asked[0]["commit"])
        _runs(code, "put back after an update left it out")


def record_keeps_what_went_live() -> None:
    """31 December 2026: the update's run asks how it stands every few seconds, and each asking reads the record of
    what was taken and saves it. One that read it just before a release was written down as live, and saved it just
    after, put "waiting" back: the release was fitted a second time, by a model, and lost its undo point."""
    with tempfile.TemporaryDirectory(prefix="rouh-check-record-") as tmp:
        root = Path(tmp)
        world = _worlds(root)
        start = _own_change(world["code"])
        with _update(world) as ev:
            ev.save({"installed": world["base"], "through": world["base"], "last_running": "", "changes": [
                {"master": world["split"], "status": "waiting", "local": None, "reason": "not tried"}]})
            pending = {"unit": [world["split"]], "master_change": world["split"], "commit": start, "release": world["split"], "by": "the check",
                       "rows": {world["split"]: {"status": "adapted", "reason": "fitted"}}, "continuation": {"commit": world["split"]}}
            live = threading.Thread(target=ev.finish, args=(pending, {"n": 7}), daemon=True)
            save, looking = ev.save, threading.current_thread()

            def slow(doc: dict) -> None:
                """The one who looks is held just before it saves, and the release goes live meanwhile."""
                if threading.current_thread() is looking and live.ident is None:
                    live.start()
                    live.join(2)
                save(doc)

            ev.save = slow
            try:
                ev.reconcile_ledger()
            finally:
                ev.save = save
            expect(live.ident is not None, "the check never got to the moment it is about")
            live.join(30)
            row = ev.ledger()["changes"][0]
        expect(not live.is_alive() and row["status"] == "adapted" and row.get("point") == 7,
               f"a release that went live is written down as {row['status']!r} again by a look at the record")
