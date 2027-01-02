"""A release that fails on a Rouh by itself holds back only what came after the fault, and the makers hear of it.

2 January 2027, ‹owner›: "we need to resolve this for all kinds of situations and future scenarios". A release can fail where
nothing of the Rouh's own is to blame: a check its data does not pass, or a database change its rows do not allow. Made-up
repositories and a made-up Rouh, the real update step, in the **own** group:

- `the_newest_that_passes`: a change at fault in the newest release, as a check that fails and as a database change that
  does: the release before it goes in, with this Rouh's own lines; the one at fault is told to the makers and is not
  tried again at once; and the next release, repaired, goes in from there;
- `many_releases_behind`: a Rouh two hundred changes behind, with own lines beside them, is on the newest in one undo point.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from . import expect
from .moved_code import _git
from .urgent_track import Rouh, World, _body

OWN = {"rouh/page.py": ("first = value + 9\n", "first = value + 9000\n")}
FAULTS = {"a check": ("rouh/at_fault.py", "a check failed: the newest data does not pass it", "checks"),
          "a database change": ("rouh/migrations/0002_at_fault.py", "The migration's rehearsal did not pass on the copy of the database", "database")}


class _Out(World):
    """Three releases after the one this Rouh is on; the change at fault is in the last of them, in the middle."""

    def __init__(self, root: Path, fault: str) -> None:
        super().__init__(root)
        self.fault, self.out = fault, []
        for name in ("one", "two"):
            self.put({f"rouh/{name}.py": f"{name.upper()} = 1\n"})
            self.release(self.commit(f"release {name}"))
        self.put({fault: "AT_FAULT = 1\n"})
        self.at = self.commit("the change at fault")
        self.put({"rouh/after.py": "AFTER = 1\n"})
        self.release(self.commit("what came after it"))

    def release(self, commit: str) -> None:
        self.out.insert(0, {"commit": commit, "number": f"9.0.{len(self.out) + 1}", "released_at": "", "notes": []})

    @property
    def newest(self) -> dict:
        return {**self.out[0], "recent": self.out}


class _Strict(Rouh):
    """A Rouh whose protected core refuses whatever holds the change at fault."""

    def __init__(self, *args, said: str) -> None:
        super().__init__(*args)
        self.said, self.asked = said, 0

    def ask(self, op: str, **more) -> dict:
        if op == "propose":
            self.asked += 1
            if self.w.fault in _git(self.code, "ls-tree", "-r", "--name-only", more["commit"]).split():
                return {"ok": False, "refused": self.said}
        return super().ask(op, **more)


def _why(doc: dict) -> str:
    return "; ".join(f"{r['purpose']}: {r.get('reason')}" for r in doc["changes"] if r["status"] not in ("copied", "adapted"))[:900]


def the_newest_that_passes() -> None:
    from rouh import code_update as u
    from rouh import update_report

    for what, (fault, said, word) in FAULTS.items():
        with tempfile.TemporaryDirectory(prefix="rouh-check-release-") as tmp:
            w = _Out(Path(tmp), fault)
            rouh = _Strict(w, "own", w.more, OWN, said=said)

            def no_model(*_a, **_k):
                raise u.Refused("no model in this check")

            with rouh.running(fit=no_model) as ev:
                def look() -> dict:
                    for _ in range(4):
                        was = len(rouh.taken)
                        ev.advance(w.newest, "the check", rouh.folder / "work")
                        if len(rouh.taken) == was:
                            break
                    return ev.ledger()

                look()
                doc = look()                # The next look, half an hour later.
                good, bad = w.out[1]["commit"], w.out[0]
                expect(doc["through"] == good, f"{what} at fault in the newest release holds back what was released before it: " + _why(doc))
                expect(len(rouh.taken) == 1 and rouh.has("rouh/two.py", "TWO") and rouh.has("rouh/page.py", "value + 9000"),
                       "the release before is not whole in this Rouh, or its own line is gone")
                expect(not (rouh.code / "rouh/after.py").exists(), "something from after the fault came in without it: a mix that never ran")
                last, facts = u.state().get("last") or {}, update_report.facts()
                expect(last.get("ok") and bad["number"] in str(last.get("said")), f"this Rouh is not told which version it runs, and why: {last.get('said')}")
                expect(facts == {"tried": bad["number"], "change": facts["change"], "why": word} and facts["change"],
                       f"the makers are not told that the newest release does not go in here: {facts} {doc.get('back')}")
                was = rouh.asked
                look()
                expect(rouh.asked == was, "the release that failed is tried again at once")
                _git(w.main, "rm", "-q", fault)
                w.release(w.commit("the fault repaired"))
                doc = look()
                expect(doc["through"] == w.out[0]["commit"] and rouh.has("rouh/after.py", "AFTER") and rouh.has("rouh/page.py", "value + 9000"),
                       "the repaired release does not go in on a Rouh that had taken an earlier one: " + _why(doc))
                expect(update_report.facts()["why"] == "", "a Rouh on the newest release still says that an update failed")


def many_releases_behind() -> None:
    with tempfile.TemporaryDirectory(prefix="rouh-check-release-") as tmp:
        w = World(Path(tmp))
        rouh = Rouh(w, "own", w.old, OWN)
        lines = _body("page").splitlines(keepends=True)
        for n in range(200):
            lines.append(f"LATER_{n} = {n}\n")
            w.put({"rouh/page.py": "".join(lines), f"rouh/part_{n % 20}.py": f"PART = {n}\n"})
            commit = w.commit(f"change {n}")
        doc = rouh.update(commit)
        expect(doc["through"] == commit, "a Rouh far behind does not reach the newest release: " + _why(doc))
        expect(len(rouh.taken) == 1, f"two hundred changes took {len(rouh.taken)} undo points and restarts, not one")
        expect(rouh.has("rouh/page.py", "value + 9000") and rouh.has("rouh/page.py", "LATER_199"), "its own line, or the newest one, is not there")
