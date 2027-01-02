"""One change never holds a release back, and a release is fitted as it ends, not change by change.

2 January 2027: a release of 32 changes waited on a Rouh behind one of them. A model had fitted that change to the Rouh's
own lines and written a test of it as it was then; the test ran on the finished release, where a later change had put the
same list in another order. No answer could pass it. Made-up repositories and a made-up Rouh, the real update step, and a
stand-in for the protected core that really runs the test, in the **own** group:

- `a_release_is_fitted_as_it_ends`: a release whose later change reworks what an earlier, clashing one brought goes in
  the first time, in one undo point, with the Rouh's own line in it;
- `a_change_that_breaks_it_holds_nothing`: an own change that clashes with no line and still breaks the release is set aside
  the same way, and a release that fails whatever is left out takes nothing of the Rouh's own with it;
- `one_change_holds_nothing`: when no model can fit the clash, the release goes in all the same, at once, with only the own
  change that clashes set aside and named; it comes back by itself, and the next release keeps it.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from . import expect
from .moved_code import _git
from .urgent_track import Rouh, World

MINE, RELEASED, BEFORE = "first = value + 7\n", "first = value + 2000\n", "first = value + 2\n"


class _Travel(World):
    """A release of three changes: a packing list, beside a line this Rouh changed; its groups in another order; a table."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.before = self.more
        text = (self.main / "rouh/page.py").read_text()
        self.put({"rouh/page.py": text.replace(BEFORE, RELEASED), "rouh/trip.py": "GROUPS = ['clothes', 'bathroom', 'cold weather']\n"})
        self.first = self.commit("Trips: a packing list")
        self.put({"rouh/trip.py": "GROUPS = ['cold weather', 'clothes', 'bathroom']\n"})
        self.second = self.commit("Trips: what the weather asks for first")
        self.put({"rouh/other.py": "OTHER = 1\n"})
        self.end = self.commit("something else")


class _Held(Rouh):
    """A Rouh whose protected core runs the test that came with a change, on the code that would go live."""

    def ask(self, op: str, **more) -> dict:
        proof = (more.get("update") or {}).get("proof") if op == "propose" else ""
        if proof and "ROUH-PROOF unapplied" not in proof[:400]:
            at = self.folder / "proof"
            _git(self.w.root, "clone", "-q", str(self.code), str(at))
            _git(at, "fetch", "-q", str(self.code), more["commit"])
            _git(at, "checkout", "-q", more["commit"])
            r = subprocess.run([sys.executable, "-B", "-c", proof], cwd=str(at), capture_output=True, text=True, timeout=60)
            subprocess.run(["rm", "-rf", str(at)], check=True)
            if r.returncode:
                return {"ok": False, "refused": "the proof failed: " + (r.stdout + r.stderr)[-600:]}
        return super().ask(op, **more)


def _model(asked: list[dict]):
    """Keeps both lines, and tests what the code in front of it does, as a model does."""
    def adapt(view: dict, folder: Path, feedback: str = "") -> dict:
        asked.append({"open": list(view["to_adapt"]), "feedback": feedback})
        page = folder / "rouh/page.py"
        text = page.read_text()
        for line in (BEFORE, RELEASED, MINE):
            if line in text:
                page.write_text(text.replace(line, "first = value + 2007\n", 1))
                break
        trip = folder / "rouh/trip.py"
        said = trip.read_text() if trip.is_file() else ""
        return {"reason": "both lines kept", "model": "a stand-in",
                "proof": f"assert open('rouh/trip.py').read() == {said!r}, 'the groups are in another order'\n"
                         "assert 'value + 2007' in open('rouh/page.py').read()\n"}
    return adapt


def _walk(rouh: Rouh, ev, commit: str) -> dict:
    for _ in range(4):
        was = len(rouh.taken)
        ev.advance({"commit": commit, "released_at": "", "notes": []}, "the check", rouh.folder / "work")
        if len(rouh.taken) == was:
            break
    return ev.ledger()


def _why(doc: dict) -> str:
    return "; ".join(f"{r['purpose']}: {r.get('reason')}" for r in doc["changes"] if r["status"] not in ("copied", "adapted"))[:900]


def a_release_is_fitted_as_it_ends() -> None:
    with tempfile.TemporaryDirectory(prefix="rouh-check-release-") as tmp:
        w = _Travel(Path(tmp))
        rouh = _Held(w, "own", w.before, {"rouh/page.py": (BEFORE, MINE)})
        asked: list[dict] = []
        with rouh.running(adapt=_model(asked)) as ev:
            doc = _walk(rouh, ev, w.end)
        expect(doc["through"] == w.end, "a release whose later change reworks what an earlier one brought does not go in: " + _why(doc))
        expect(len(rouh.taken) == 1 and len(asked) == 1, f"it took {len(rouh.taken)} undo points and {len(asked)} questions, not one of each")
        expect(asked[0]["open"] == ["rouh/page.py"], f"the model was given more than the clash to write: {asked[0]['open']}")
        expect(rouh.has("rouh/page.py", "value + 2007") and rouh.has("rouh/trip.py", "['cold weather', 'clothes'") and rouh.has("rouh/other.py", "OTHER"),
               "the release or this Rouh's own line is not whole in what went in")


def one_change_holds_nothing() -> None:
    from rouh import code_update as u

    with tempfile.TemporaryDirectory(prefix="rouh-check-release-") as tmp:
        w = _Travel(Path(tmp))
        rouh = _Held(w, "own", w.before, {"rouh/page.py": ("first = value + 9\n", "first = value + 9000\n")})
        page = rouh.code / "rouh/page.py"
        page.write_text(page.read_text().replace(BEFORE, MINE))
        (rouh.code / "rouh/mine.py").write_text("from .page import page_2\n\nMINE = page_2(0)\n")
        (rouh.code / "rouh/migrations").mkdir()
        (rouh.code / "rouh/migrations/9000_mine.py").write_text("TABLE = 'mine'\n")
        _git(rouh.code, "add", "-A")
        _git(rouh.code, "commit", "-q", "-m", "my own page")
        (rouh.code / "rouh/alone.py").write_text("ALONE = 1\n")
        _git(rouh.code, "add", "-A")
        _git(rouh.code, "commit", "-q", "-m", "something of my own beside it")

        def never(view: dict, folder: Path, feedback: str = "") -> dict:
            return {"reason": "no", "model": "a stand-in", "proof": "raise SystemExit('it does not fit')\n"}

        with rouh.running(adapt=never) as ev:
            doc = _walk(rouh, ev, w.end)
            if doc["through"] != w.end:
                doc = _walk(rouh, ev, w.end)            # The next look, half an hour later.
            expect(doc["through"] == w.end, "one change that does not fit holds the whole release back: " + _why(doc))
            left = [c["purpose"] for c in ev.aside()]
            expect(left == ["my own page"], f"what is set aside is {left}, not the one own change that clashes")
            expect((u.state().get("last") or {}).get("aside") == left, "what was set aside is not told")
        expect(rouh.has("rouh/page.py", RELEASED) and rouh.has("rouh/page.py", "value + 9000") and rouh.has("rouh/alone.py", "ALONE"),
               "another change of this Rouh's own was lost, or the release's line is not there")
        expect(not (rouh.code / "rouh/mine.py").exists(), "half of the change that was set aside is in the code")
        expect(rouh.has("rouh/migrations/9000_mine.py", "TABLE"), "the table of a change that is set aside lost what made it: its rows would go")
        taken, asked = len(rouh.taken), []
        with rouh.running(adapt=_model(asked)) as ev:
            said, again = ev.give_back(), ev.give_back()
            expect(said and not again and len(rouh.taken) == taken + 1, f"what was set aside did not come back by itself, once: {ev.ledger().get('set_aside')}")
            expect(rouh.has("rouh/page.py", "value + 2007") and rouh.has("rouh/mine.py", "MINE"), "what came back is not the whole change")
            w.put({"rouh/later.py": "LATER = 1\n"})
            later = w.commit("the next release")
            doc = _walk(rouh, ev, later)
        expect(doc["through"] == later and rouh.has("rouh/mine.py", "MINE") and rouh.has("rouh/page.py", "value + 2007"),
               "the next release lost the change that had come back: " + _why(doc))


def a_change_that_breaks_it_holds_nothing() -> None:
    class Strict(_Held):
        """A protected core whose checks fail while a file of the Rouh's own is there, or always."""
        broken = False

        def ask(self, op: str, **more) -> dict:
            if op == "propose":
                files = _git(self.code, "ls-tree", "-r", "--name-only", more["commit"]).split()
                if self.broken or "rouh/old_ways.py" in files:
                    return {"ok": False, "refused": "a check failed"}
            return super().ask(op, **more)

    for broken in (False, True):
        with tempfile.TemporaryDirectory(prefix="rouh-check-release-") as tmp:
            w = _Travel(Path(tmp))
            rouh = Strict(w, "own", w.before, {"rouh/page.py": ("first = value + 9\n", "first = value + 9000\n")})
            rouh.broken = broken
            (rouh.code / "rouh/old_ways.py").write_text("from .page import page_2\n")
            _git(rouh.code, "add", "-A")
            _git(rouh.code, "commit", "-q", "-m", "my own old ways")
            before = _git(rouh.code, "rev-parse", "HEAD")
            with rouh.running(adapt=_model([])) as ev:
                doc = _walk(rouh, ev, w.end)
                doc = _walk(rouh, ev, w.end)
                left = [c["purpose"] for c in ev.aside()]
            if broken:
                expect(not left and _git(rouh.code, "rev-parse", "HEAD") == before, f"a release that fails by itself took {left} out of this Rouh")
            else:
                expect(doc["through"] == w.end and "my own old ways" in left,
                       f"an own change that breaks the release without touching its lines holds it back (set aside: {left}): " + _why(doc))
