"""An urgent release brings a repair, and only that, to a Rouh ahead of the features that wait (`rouh/urgent_release.py`).

30 December 2026, after tests that failed held every release back for two days and the next one could not go in on a
Rouh with changes of its own. Made-up repositories and Rouhs, the real code on both sides, in the **own** group:

- `urgent_carries_only_the_repair`: from main with features on it, the release before with the repair alone; a feature, a
  database change and a rework that ask for it are refused, and so is a release that holds anything else;
- `urgent_reaches_every_rouh`: it goes in on a Rouh as released and on one with changes of its own, and the next
  ordinary release then brings the rest, with nothing lost, told twice or hurried twice;
- `urgent_reaches_a_stuck_rouh`: on a Rouh stopped at an older release the repair goes in by itself, once, and never
  when a change that waits touches the same file.
"""
from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path

from . import expect
from .moved_code import _git

GOOD, BAD = "    return value * 2\n", "    return value * 3\n"


def _body(name: str, line: str = "") -> str:
    return f'"""{name}."""\n\n\n' + "\n\n".join(
        f"def {name}_{i}(value):\n    first = value + {i}\n    second = first * 2\n{line if i == 5 and line else '    return second' + chr(10)}" for i in range(12))


class World:
    """A shared main: an old version, the release that is out, a feature, the repair, and one more feature."""

    def __init__(self, root: Path) -> None:
        self.root, self.main = root, root / "main"
        (self.main / "rouh").mkdir(parents=True)
        _git(self.main, "init", "-q", "-b", "main")
        self.put({"rouh/mend.py": _body("mend", BAD), "rouh/page.py": _body("page"), "rouh/list.py": _body("list"), "NOTES.md": "# Notes\n"})
        self.old = self.commit("the version before")
        self.put({"rouh/list.py": _body("list").replace("first = value + 2\n", "first = value + 200\n")})
        self.out = self.commit("the release that is out")
        self.put({"rouh/page.py": _body("page").replace("first = value + 3\n", "first = value + 300\n"), "rouh/feature.py": "NEW = 1\n",
                  "NOTES.md": "# Notes\n\nA feature.\n"})
        self.feature = self.commit("a feature that waits")
        self.put({"rouh/mend.py": _body("mend", GOOD), "NOTES.md": "# Notes\n\nA feature.\nAnd its repair.\n"})
        self.repair = self.commit("mend: twice, not three times", "Release-urgent: Numbers come out right again.\nGene: code-updates")
        self.put({"rouh/feature.py": "NEW = 2\n"})
        self.more = self.commit("the feature, further")

    def put(self, files: dict[str, str]) -> None:
        for f, text in files.items():
            (self.main / f).parent.mkdir(parents=True, exist_ok=True)
            (self.main / f).write_text(text)

    def commit(self, subject: str, ends: str = "") -> str:
        _git(self.main, "add", "-A")
        _git(self.main, "commit", "-q", "-m", subject, *(["-m", ends] if ends else []))
        return _git(self.main, "rev-parse", "HEAD")

    def urgent(self) -> str:
        """The urgent release, tied to main as GitHub does it."""
        from rouh import urgent_release as ur

        made = ur.build(self.main, self.out, ur.wanted(self.main, self.out, "main"))
        _git(self.main, "update-ref", "refs/heads/main", ur.link(self.main, "main", self.out, made))
        _git(self.main, "reset", "-q", "--hard", "main")
        return made

    def tree(self, commit: str, where: Path | None = None) -> str:
        return _git(where or self.main, "rev-parse", commit + "^{tree}")


def urgent_carries_only_the_repair() -> None:
    from rouh import urgent_release as ur

    with tempfile.TemporaryDirectory(prefix="rouh-check-urgent-") as tmp:
        w = World(Path(tmp))
        main = w.main
        asked = ur.wanted(main, w.out, "main")
        expect(asked == [w.repair], f"the repair on main is not the one that asks to go out: {asked}")
        expect(not ur.check(main, w.out, "main"), "a repair may not ask for the urgent track: " + ur.check(main, w.out, "main"))
        made = ur.build(main, w.out, asked)
        expect(_git(main, "rev-parse", made + "^") == w.out, "the urgent release does not start from the release that is out")
        changed = _git(main, "diff", "--name-only", w.out, made).split()
        expect(changed == ["rouh/mend.py"], f"the urgent release brings more than the repair: {changed}")
        expect(_git(main, "show", made + ":rouh/mend.py") == _git(main, "show", "main:rouh/mend.py"), "the repair is not whole in the urgent release")
        expect(ur.build(main, w.out, asked) == made, "made again, the urgent release is another commit")
        before = w.tree("main")
        expect(w.urgent() == made and w.tree("main") == before, "tying the urgent release to main changed a file of main")
        expect(ur.tied(main, w.out, "main") == made and not ur.tied(main, made, "main"), "the urgent release is not found on main, or found again once it is out")
        expect(not ur.refused(main, w.out, "main", made), "the urgent release is refused: " + ur.refused(main, w.out, "main", made))
        expect(ur.wanted(main, made, "main") == [], "a repair that is out is asked for again")

        # Something slipped in beside the repair.
        _git(main, "checkout", "-q", "--detach", made)
        w.put({"rouh/extra.py": "X = 1\n"})
        _git(main, "add", "-A")
        _git(main, "commit", "-q", "--amend", "--no-edit")
        slipped = _git(main, "rev-parse", "HEAD")
        _git(main, "checkout", "-q", "-B", "main", ur.link(main, "main", w.out, slipped))
        expect("something other" in ur.refused(main, w.out, "main", slipped), "an urgent release that holds more than its repairs is let through")

        ask = "Release-urgent: Something that is broken."
        tip = _git(main, "rev-parse", "main")
        for what, files, ends in (
                ("a feature", {"rouh/genes/manifests/new-thing.json": "{}\n"}, ask),
                ("a new screen", {"rouh/static/newthing.js": "let x;\n"}, ask),
                ("a database change", {"rouh/migrations/0999_new.py": "X = 1\n"}, ask),
                ("a library", {"uv.lock": "x\n"}, ask),
                ("a rework", {"rouh/rework.py": "x = 1\n" * 2500}, ask),
                ("nothing that runs", {"NOTES.md": "x\n"}, ask),
                ("a repair that does not say what it mends", {"rouh/a.py": "x = 1\n"}, "Release-urgent: x")):
            _git(main, "reset", "-q", "--hard", tip)
            w.put(files)
            w.commit(what, ends)
            expect(ur.check(main, tip, "main"), f"{what} may ask for the urgent track")


class Rouh:
    """A made-up Rouh on a commit of main, its own changes on top, and a protected core that takes what is proposed."""

    def __init__(self, w: World, name: str, commit: str, own: dict[str, tuple[str, str]] | None = None) -> None:
        self.w, self.code, self.folder, self.taken = w, w.root / name / "code", w.root / name / "update", []
        self.folder.mkdir(parents=True)
        _git(w.root, "clone", "-q", str(w.main), str(self.code))
        _git(self.code, "checkout", "-q", "-B", "main", commit)
        # A Rouh's code is a history of its own, as a first start leaves it.
        root = _git(self.code, "commit-tree", commit + "^{tree}", "-m", "Rouh, as installed")
        _git(self.code, "reset", "-q", "--hard", root)
        (self.code / ".git/rouh-installed.json").write_text('{"commit": "%s"}' % commit)
        for f, (was, now) in (own or {}).items():
            text = (self.code / f).read_text()
            expect(was in text, "the check's own file is not what it should be")
            (self.code / f).write_text(text.replace(was, now, 1))
        if own:
            _git(self.code, "commit", "-qam", "my own lines")

    def ask(self, op: str, **more) -> dict:
        if op == "propose":
            _git(self.code, "reset", "-q", "--hard", more["commit"])
            self.taken.append(more["why"])
            return {"ok": True, "point": {"n": len(self.taken), "commit": more["commit"]}}
        return {"features": {"master_changes": 1, "exact_copies": 1}} if op == "status" else {"points": []}

    def update(self, commit: str) -> dict:
        """The walk to a release, started again after each undo point as the real one is; the ledger after it."""
        from rouh import code_update as u

        def no_model(*_a, **_k):
            raise u.Refused("no model in this check")

        with self.running(fit=no_model) as ev:
            for _ in range(5):
                was = len(self.taken)
                ev.advance({"commit": commit, "released_at": "", "notes": []}, "the check", self.folder / "work")
                if len(self.taken) == was:
                    return ev.ledger()
            raise AssertionError("the update went round in a circle")

    @contextlib.contextmanager
    def running(self, **stand_ins):
        """The real update step over this Rouh, with what it asks of a model stood in for (`fit`, `adapt`)."""
        from rouh import code_evolution as ev
        from rouh import code_update as u
        from rouh import guardface

        kept = {k: os.environ.get(k) for k in ("ROUH_APP_DIR", "ROUH_CODE_UPDATE_DIR", "ROUH_CODE_MASTER")}
        put = {(guardface, "ask"): self.ask, (ev, "_newer"): lambda *_: None, (ev, "model_pick"): lambda *_a, **_k: None,
               # Never the answer of the Rouh whose database this runs on a copy of.
               (u, "_backup"): lambda *_a: {}, (u, "on_its_own"): lambda: False, **{(ev, k): v for k, v in stand_ins.items()}}
        real = {(o, k): getattr(o, k) for o, k in put}
        start, end = list(ev._START), list(ev._END)
        os.environ.update(ROUH_APP_DIR=str(self.code), ROUH_CODE_UPDATE_DIR=str(self.folder), ROUH_CODE_MASTER=str(self.w.main))
        for (o, k), v in put.items():
            setattr(o, k, v)
        try:
            yield ev
        finally:
            for (o, k), v in real.items():
                setattr(o, k, v)
            ev._START[:], ev._END[:] = start, end
            for k, v in kept.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def has(self, f: str, words: str) -> bool:
        path = self.code / f
        return path.is_file() and words in path.read_text()


@contextlib.contextmanager
def _creator(w: World):
    """rouh/code_release.py over the made-up main."""
    from rouh import code_release

    kept = os.environ.get("ROUH_APP_DIR")
    os.environ["ROUH_APP_DIR"] = str(w.main)
    try:
        yield code_release
    finally:
        os.environ.pop("ROUH_APP_DIR", None) if kept is None else os.environ.__setitem__("ROUH_APP_DIR", kept)


def urgent_reaches_every_rouh() -> None:
    with tempfile.TemporaryDirectory(prefix="rouh-check-urgent-") as tmp:
        w = World(Path(tmp))
        plain = Rouh(w, "plain", w.out)
        fresh = Rouh(w, "fresh", w.more)
        own = Rouh(w, "own", w.out, {"rouh/mend.py": ("first = value + 9\n", "first = value + 9000\n"),
                                     "rouh/page.py": ("first = value + 9\n", "first = value + 9000\n")})
        urgent = w.urgent()
        w.put({"rouh/after.py": "LATER = 1\n"})
        after = w.commit("a feature after it")
        with _creator(w) as cr:
            _git(w.main, "update-ref", cr.UPSTREAM, "main")
            landed = float(_git(w.main, "show", "-s", "--format=%ct", w.repair))
            expect(cr.repair_first(w.out, w.feature, landed + 600), "an ordinary release goes out while a repair is tested, which then starts over")
            expect(not cr.repair_first(w.out, w.more, landed + 600), "a release that holds the repair waits for it")
            expect(not cr.repair_first(w.out, w.feature, landed + 3 * 3600), "a repair that never goes out holds every release back")
            expect(not cr.repair_first(urgent, after, landed + 600), "a release waits for a repair that is out already")
            expect(cr.repair(w.out, urgent) == "Numbers come out right again.", "the urgent release does not say that it is a repair")
            expect(cr.notes(w.out, urgent) == ["Mend: twice, not three times"], f"its notes: {cr.notes(w.out, urgent)}")
            expect(not cr.repair(urgent, after), "the next ordinary release is hurried for a repair that is out already")
            told = cr.notes(urgent, after)
            expect(len(told) == 3 and not any(n.startswith("Mend") for n in told), f"the next release's notes tell the repair again, or miss a feature: {told}")
        for r, name in ((plain, "a Rouh as released"), (own, "a Rouh with changes of its own")):
            doc = r.update(urgent)
            expect(doc["through"] == urgent and len(r.taken) == 1, f"the urgent release did not go in on {name}: {[x.get('reason') for x in doc['changes']]}")
            expect(r.has("rouh/mend.py", GOOD) and not r.has("rouh/feature.py", "NEW"), f"on {name} the repair is missing, or a feature came with it")
            doc = r.update(after)
            expect(doc["through"] == after and r.has("rouh/feature.py", "NEW = 2") and r.has("rouh/after.py", "LATER") and r.has("rouh/mend.py", GOOD),
                   f"after the urgent release the next ordinary one did not go in whole on {name}: {[x.get('reason') for x in doc['changes']]}")
        fresh.update(urgent)
        expect(not fresh.taken, "a Rouh installed from newer code than the release took an urgent release that is behind it")
        expect(fresh.update(after)["through"] == after and w.tree("HEAD", fresh.code) == w.tree(after),
               "a Rouh installed from newer code does not go on to the next ordinary release after an urgent one")
        expect(w.tree("HEAD", plain.code) == w.tree(after), "a Rouh that took the urgent release and then the next one is not the release, file for file")
        expect(all(own.has(f, "value + 9000") for f in ("rouh/mend.py", "rouh/page.py")), "the Rouh's own lines were lost")


def urgent_reaches_a_stuck_rouh() -> None:
    clash = ("first = value + 2\n", "first = value + 7\n")          # the very line the release that is out changed
    with tempfile.TemporaryDirectory(prefix="rouh-check-urgent-") as tmp:
        w = World(Path(tmp))
        stuck = Rouh(w, "stuck", w.old, {"rouh/list.py": clash})
        doc = stuck.update(w.out)
        expect(not stuck.taken and doc["through"] == w.old, "the made-up Rouh is not stuck, so this proves nothing")
        urgent = w.urgent()
        doc = stuck.update(urgent)
        expect(len(stuck.taken) == 1 and stuck.has("rouh/mend.py", GOOD) and stuck.has("rouh/list.py", clash[1]),
               f"the repair did not go in by itself, once, on a stuck Rouh: {stuck.taken} {[x.get('reason') for x in doc['changes']]}")
        expect(doc["through"] == w.old, "a stuck Rouh says that it has a release it does not have")
        # The next look takes the release itself, without the one own line that does not fit (one_release.py), and the
        # repair is not proposed by itself again.
        doc = stuck.update(urgent)
        expect(doc["through"] == urgent and len(stuck.taken) == 2 and "mend" not in stuck.taken[1].split(";")[0],
               f"after the repair the release it was stopped at did not go in, or the repair was taken a second time: {stuck.taken}")
        doc = stuck.update(_git(w.main, "rev-parse", "main"))
        expect(w.tree("HEAD", stuck.code) == w.tree("main"), f"unstuck, it is not the newest release: {[(x['status'], x.get('reason')) for x in doc['changes']]}")
    with tempfile.TemporaryDirectory(prefix="rouh-check-urgent-") as tmp:
        w = World(Path(tmp))
        # On a Rouh whose owner chose their own path nothing is set aside: the repair still goes in, and only once.
        alone = Rouh(w, "alone", w.old, {"rouh/list.py": clash})
        (alone.folder / "settings.json").write_text('{"mode": "own"}')
        alone.update(w.out)
        urgent = w.urgent()
        alone.update(urgent)
        alone.update(urgent)
        expect(len(alone.taken) == 1 and alone.has("rouh/list.py", clash[1]), f"the repair was taken a second time: {alone.taken}")
    with tempfile.TemporaryDirectory(prefix="rouh-check-urgent-") as tmp:
        w = World(Path(tmp))
        # The release it is stopped at changed the mended file too: the repair may count on that, so it waits.
        other = Rouh(w, "other", w.old, {"rouh/list.py": clash})
        real = w.commit
        _git(w.main, "checkout", "-q", "-B", "main", w.out)
        w.put({"rouh/mend.py": _body("mend", BAD).replace("first = value + 11\n", "first = value + 1100\n")})
        w.out = real("the mended file, changed before")
        w.put({"rouh/mend.py": _body("mend", GOOD).replace("first = value + 11\n", "first = value + 1100\n")})
        w.repair = real("mend: twice, not three times", "Release-urgent: Numbers come out right again.")
        doc = other.update(w.urgent())
        expect(not other.taken and other.has("rouh/mend.py", BAD), "a repair went around a waiting change of the very file it mends")
