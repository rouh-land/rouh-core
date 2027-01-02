"""A change counts once its screen opened, and a Rouh whose screen does not open gets back (core 1.3).

Part of the protected core (guard/README.md; Petar, 26 December 2026: "Even if the screen is completely
broken, there should always be a way to get into a Rouh and fix it, without touching the machine."). On that
day an update stopped partway left a Rouh whose server answered every health check while its screen was drawn
and answered nothing. The doctor looks at the server; this looks at the screen.

1. **The look.** Once the code that runs is an undo point this has not looked at, and the server answers, a
   real browser opens the screen and presses something (``opencheck.py``). It comes in as the owner, on a
   sign-in of fifteen minutes that this Rouh's own core makes when asked and ends after; the guard holds no way
   in of its own. Opened: the point is marked, and that is what "the last version that worked" means. Three
   looks that fail in a row: it does not open. A look that could not be made says nothing about Rouh.
2. **Back by itself**, only to a point whose screen opened, only from a change, once per change, and only when
   the data fits (``datafit.py``). What it did is said once, as the doctor says what it did.
3. **When going back is not safe**, or there is nothing to go back to, a newer signed release is looked for
   every ten minutes, whatever Rouh's own update's hours are, and taken by itself (``unstuck.py``: a copy of the
   database first). A release that was tried and did not open is not tried again by itself.
4. **When no update goes in any more** (core 1.4.3, 2 January 2027). A Rouh takes releases, and gets itself unstuck, with
   its own code; when that is what broke, nothing of it says so. Rouh says here how it takes releases (``riding``). One
   that takes them by itself, and that in ``OVERDUE`` looks at the newest release, six hours apart while it is on, took none of the
   newer ones there were, gets the newest by Unstuck, each release once. The owner who presses, or goes their own
   way, is left alone.
5. **The recovery page** (``guard/rescue``) reads all of it here, and asks for the same two things on the owner's
   press: ``go_back`` and ``update_now``.

Only releases signed by a key this image carries are ever named or taken (``releases.py``). It asks
rouh.land one thing, which release is the newest; nothing comes in from there.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import VERSION, datafit, releases
from .checks import CHECK_USER
from .doctor import healthy

log = logging.getLogger("rouh-guard")

EVERY = float(os.environ.get("ROUH_GUARD_OPEN_EVERY") or "10")
#: Files of the version that runs are put right this often in an hour at most, this many seconds apart: a disk
#: that goes on losing them does not have Rouh start again for ever.
WHOLE_MOST, WHOLE_APART = 5, 180
#: Looks that fail in a row before the screen is said not to open, and the seconds between them.
LOOKS, AGAIN = 3, float(os.environ.get("ROUH_GUARD_OPEN_AGAIN") or "20")
#: How often a newer release is looked for while the screen does not open; and otherwise, for the recovery page.
NEWER_BROKEN, NEWER = float(os.environ.get("ROUH_GUARD_NEWER_BROKEN") or "600"), 6 * 3600.0
#: Looks at the newest release in a row that find the same older one here: two days of being on.
OVERDUE = 8
PYTHON = "/opt/venv/bin/python"
#: What stands where a change was given no title: never shown to a person.
NO_TITLE = re.compile(r"(a run['’]s change|a change|rouh-core['’]s main moved on|wip)\b[^a-z]*$", re.I)


def _now() -> float:
    return round(time.time(), 1)


class Opened:
    def __init__(self, changes, doctor=None, unstuck=None, *, look=None, newest=None, fit=None):
        self.changes, self.doctor, self.unstuck = changes, doctor, unstuck
        self.file = Path(changes.state) / "opened.json"
        self._look, self._releases = look or self._browser, newest or releases.newest
        self._fit = fit or datafit.fits
        self._taken = datafit.taken if fit is None else (lambda: [])
        #: {"points": {n: {"opened", "failed", "why", "screens"}}, "numbers": {commit: number}, "tried": [commit],
        #:  "newest": {...}, "newest_at", "went_back": {"to", "from", "at", "by", "release"}, "failed": words}
        self.data: dict = {"points": {}, "numbers": {}, "tried": [], "newest": None, "newest_at": 0, "went_back": None, "failed": ""}
        try:
            self.data.update(json.loads(self.file.read_text()))
        except (OSError, ValueError):
            pass
        self.data.setdefault("newest_ok", self.data["newest_at"] if self.data["newest"] else 0)
        self.wanted = ""            # the id of a look that waits for its sign-in
        self.got: asyncio.Future | None = None
        self.ended: list[str] = []  # sign-ins to end
        self.busy: dict | None = None
        self.fails: dict[int, int] = {}
        self.next_look = 0.0
        self.unknown = 0
        self.fit_known: dict = {}
        self.fit_taken: dict = {}   # the migrations the database had taken when each was worked out
        self.labels: dict = {}      # what a version is called, by its commit and the releases known then
        self.titles: dict = {}      # what one version has and another has not
        self.fit_at = -60.0
        self.fit_lock = asyncio.Lock()
        self.task: asyncio.Task | None = None

    # --- what is kept ----------------------------------------------------------------------------

    def _save(self) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False))
        os.chmod(tmp, 0o600)
        tmp.replace(self.file)

    def mark(self, n) -> dict:
        return self.data["points"].setdefault(str(n), {})

    def current(self) -> dict | None:
        return self.changes.point(self.changes.data.get("current"))

    def last_opened(self, not_n=None) -> dict | None:
        """The newest point whose screen opened, other than this one: by when it last opened."""
        best = None
        for p in self.changes.data["points"]:
            m = self.data["points"].get(str(p["n"])) or {}
            if p["n"] != not_n and m.get("opened") and not m.get("failed") and (best is None or m["opened"] > best[0]):
                best = (m["opened"], p)
        return best[1] if best else None

    def target(self) -> dict | None:
        """What going back goes to: the last point whose screen opened, or, on a Rouh this never looked at
        before its change, the point that ran before."""
        cur = self.current()
        if cur is None:
            return None
        got = self.last_opened(cur["n"])
        if got:
            return got
        before = self.changes.point(cur.get("before"))
        return before if before and not (self.data["points"].get(str(before["n"])) or {}).get("failed") else None

    # --- names a person reads ----------------------------------------------------------------------

    def label(self, p: dict | None) -> str:
        if p is None:
            return ""
        # Worked out again whenever a release came out: a version that runs here before it is released has the
        # number of the release before until then, and that name used to stay on it for good.
        key = (p["commit"], (self.data.get("newest") or {}).get("commit"), len(self.data["numbers"] or {}))
        if key not in self.labels:
            m = self.mark(p["n"])
            number = (self.data["numbers"] or {}).get(self._release_of(p["commit"]), "")
            if number:
                m["label"] = f"Rouh {number}"
            elif not m.get("label"):
                return "Rouh of " + time.strftime("%-d %B", time.gmtime(p["at"]))
            self.labels[key] = m["label"]
        return self.labels[key]

    def _release_of(self, commit: str) -> str:
        """The released commit this code is on: what its last update, or its install, says."""
        from .changes import _git

        r = _git("log", "-n2000", "--format=%(trailers:key=Rouh-release,valueonly,separator=)%(trailers:key=Rouh-master-change,valueonly,separator=)",
                 commit, cwd=self.changes.code)
        for line in r.stdout.splitlines():
            if len(line.strip()) >= 40:
                return line.strip()[-40:]
        try:
            return str(json.loads((Path(self.changes.code) / ".git" / "rouh-installed.json").read_text()).get("commit") or "")
        except (OSError, ValueError):
            # The Creator Rouh, and any whole copy of the history, is on the newest release its code contains.
            for c in list(self.data["numbers"])[:30]:
                if _git("merge-base", "--is-ancestor", c, commit, cwd=self.changes.code).returncode == 0:
                    return c
            return ""

    def back_label(self, p: dict, cur: dict) -> str:
        """The version going back goes to, told apart from the one it leaves when both are of one release."""
        a, b = self.label(p), self.label(cur)
        if a != b:
            return a
        out, more = self._changed(p, cur), self._changed(cur, p)
        if out:
            return f"{a} without {self._named(out, 1)}"
        return f"{a} with {self._named(more, 1)}" if more else f"{a} as it was before the last change"

    def _changed(self, old: dict, new: dict) -> list[str]:
        """What `new` has and `old` has not: the changes' own titles, the newest first."""
        from .changes import _git

        key = (old["commit"], new["commit"])
        if key not in self.titles:
            r = _git("log", "-n200", "--no-merges", "--format=%s", f"{old['commit']}..{new['commit']}", cwd=self.changes.code)
            got = [re.sub(r"^Master change: ", "", ln.strip()) for ln in r.stdout.splitlines() if ln.strip()]
            # A release's own note in the changelog changes nothing. A change without a title is only counted.
            self.titles[key] = ["" if NO_TITLE.match(t) else t for t in got if not t.startswith("Changelog:")]
        return self.titles[key]

    @staticmethod
    def _named(titles: list[str], most: int, room: int = 60) -> str:
        """“One title”, “another” and 3 more changes; without any title, how many changes."""
        named = [t for t in titles if t][:most]
        rest = len(titles) - len(named)
        if not named:
            return "the last change" if rest == 1 else f"the last {rest} changes"
        said = ", ".join(f"“{t if len(t) <= room else t[:room - 1].rsplit(' ', 1)[0].rstrip(' ,;:-') + '…'}”" for t in named)
        return said + (f" and {rest} more change{'' if rest == 1 else 's'}" if rest else "")

    # --- the recovery page's account ------------------------------------------------------------------

    def _newer(self) -> dict | None:
        new, cur = self.data.get("newest"), self.current()
        if not new or cur is None or new["commit"] == self._release_of(cur["commit"]):
            return None
        here = (self.data["numbers"] or {}).get(self._release_of(cur["commit"]), "")
        try:
            return new if not here or releases.number_key(new["number"]) > releases.number_key(here) else None
        except ValueError:
            return None

    async def account(self) -> dict:
        """What the recovery page shows. Never waits for the internet or the data check: both go on beside it."""
        cur = self.current()
        if cur is None:
            return {"ok": True, "core": VERSION, "trail": [], "current": {}, "broken": False}
        m = self.mark(cur["n"])
        self._refresh()
        back = self.target()
        trail = []
        went = self.data.get("went_back") or {}
        shown = self.changes.point(went["from"]) if went.get("to") == cur["n"] else back
        if shown:
            sm = self.data["points"].get(str(shown["n"])) or {}
            trail.append({"label": self.label(shown), "said": "Installed {at}, did not open" if sm.get("failed") else "Opened {at}" if sm.get("opened") else "Ran before, from {at}",
                          "at": shown["at"] if sm.get("failed") else sm.get("opened") or shown["at"],
                          "mark": "bad" if sm.get("failed") else "good" if sm.get("opened") else "plain"})
        # Two versions of one release are told apart by what the newer of them has more.
        same = shown if shown and self.label(shown) == self.label(cur) else None
        if same and any(more := self._changed(cur, same)):
            trail[-1]["new"] = f"It also has {self._named(more, 2, 90)}"
        trail.append({"label": f"{self.label(cur)}, running now",
                      "said": "Installed {at}, did not open" if m.get("failed") else "Opened {at}" if m.get("opened") else "Installed {at}, not tried yet",
                      "at": m.get("opened") if m.get("opened") and not m.get("failed") else cur["at"],
                      "mark": "bad" if m.get("failed") else "good" if m.get("opened") else "plain"})
        if same and any(more := self._changed(same, cur)):
            trail[-1]["new"] = f"New in it: {self._named(more, 2, 90)}"
        newer = await asyncio.to_thread(self._newer)
        out = {"ok": True, "core": VERSION, "trail": trail, "broken": bool(m.get("failed")), "why": m.get("why") or "",
               "current": {"label": self.label(cur), "opened": None if m.get("again") else m.get("opened"), "update": str(cur.get("why") or "").startswith(("Rouh’s update", "Rouh's update", "Master change")),
                           "went_back": ("auto" if went.get("by") == "itself" else "owner") if went.get("to") == cur["n"] else ""},
               "newer": f"Rouh {newer['number']}" if newer else "",
               # The newest there is, and whether that is known: rouh.land answered within the last six hours.
               "newest": f"Rouh {self.data['newest']['number']}" if self.data.get("newest") and not newer
               and time.time() - float(self.data.get("newest_ok") or 0) < NEWER else "",
               "newest_unknown": float(self.data.get("newest_at") or 0) - float(self.data.get("newest_ok") or 0) > NEWER / 2, "going": self.going(), "failed": self.data.get("failed") or ""}
        if back:
            fit = self.fit_known.get((cur["n"], back["n"])) or {}
            after = [p["at"] for p in self.changes.data["points"] if p["n"] > back["n"]] if back["n"] < cur["n"] else []
            out["back"] = {"ok": fit.get("ok", True), "label": self.back_label(back, cur), "until": after[0] if after else None, "warn": fit.get("warn") or "", "detail": fit.get("detail") or "",
                           "why": f"Going back is not safe now. {fit.get('why', '')}".strip() if fit.get("ok") is False else ""}
        return out

    def brief(self) -> dict:
        """For the Rouh's own pages: whether the screen of the code that runs opened."""
        cur = self.current()
        m = (self.data["points"].get(str(cur["n"])) or {}) if cur else {}
        went = self.data.get("went_back") or {}
        return {"point": cur["n"] if cur else None, "went_back": went.get("at") if cur and went.get("to") == cur["n"] else None,
                "left": went.get("release") or "", "opened": m.get("opened"), "failed": m.get("failed"), "why": m.get("why") or "",
                "looking": bool(cur) and (bool(m.get("again")) or not m.get("opened") and not m.get("failed"))}

    def going(self) -> dict | None:
        if self.busy:
            return self.busy
        if self.unstuck is not None and self.unstuck.going():
            doc = self.unstuck.last()
            return {"title": "Rouh is being updated", "since": doc.get("started_at") or _now(), "takes": "five to thirty minutes",
                    "step": {"copying the database": "Making a copy of your data first."}.get(doc.get("step"), "Fetching the newest version and trying it out.")}
        if getattr(self.changes, "busy", ""):
            return {"title": "A change is being tried out", "since": self._busy_since(), "step": "Rouh starts again on it only if it passes.",
                    "takes": "one to twenty minutes"}
        self._busy_at = None
        return None

    _busy_at: float | None = None

    def _busy_since(self) -> float:
        self._busy_at = self._busy_at or _now()
        return self._busy_at

    def _refresh(self) -> None:
        """Beside the answer: whether the data fits the version before, and which release is the newest."""
        if self.task is not None and not self.task.done():
            return
        cur, back = self.current(), self.target()
        # Asked again now and then: a change's migration runs only as Rouh starts on it, after the change is in place.
        fit = bool(cur and back) and time.monotonic() - self.fit_at > 15
        ask = time.time() - float(self.data.get("newest_at") or 0) > 120
        if fit or ask:
            async def both() -> None:
                if fit:
                    await self.fits(cur, back)
                if ask:
                    await self.ask_newest()
            self.task = asyncio.create_task(both())

    async def fits(self, cur: dict, back: dict) -> dict:
        async with self.fit_lock:       # one at a time: each makes the older version's own empty database
            return await self._fits(cur, back)

    async def _fits(self, cur: dict, back: dict) -> dict:
        key = (cur["n"], back["n"])
        self.fit_at = time.monotonic()
        try:
            taken = await asyncio.to_thread(self._taken)
        except Exception as exc:  # noqa: BLE001 - not known is not safe, and is asked again
            log.warning("which data changes are in could not be told: %s", exc)
            self.fit_known.pop(key, None)
            return {"ok": False, "unknown": True, "why": f"Whether your data fits the older version could not be checked ({str(exc)[:200]})."}
        if key not in self.fit_known or self.fit_taken.get(key) != taken:
            self.fit_known.pop(key, None)
            try:
                self.fit_known[key] = await asyncio.to_thread(self._fit, self.changes.code, cur["commit"], back["commit"])
            except Exception as exc:  # noqa: BLE001 - not known is not safe, and is asked again
                log.warning("whether the data fits undo point %s could not be told: %s", back["n"], exc)
                return {"ok": False, "unknown": True, "why": f"Whether your data fits the older version could not be checked ({str(exc)[:200]})."}
            self.fit_taken[key] = taken
        return self.fit_known[key]

    async def ask_newest(self) -> None:
        self.data["newest_at"] = time.time()
        try:
            got = await asyncio.to_thread(self._releases)
        except Exception as exc:  # noqa: BLE001 - no internet, or a release nobody signed: none is taken
            log.info("the newest release could not be read: %s", exc)
            self._save()
            return
        self.data["numbers"] = got.pop("numbers", {}) or self.data["numbers"]
        self.data["newest"], self.data["newest_ok"] = got, time.time()
        self._save()

    # --- the sign-in of a look ------------------------------------------------------------------------

    def ask(self) -> dict:
        """The core asks every few seconds: is a sign-in wanted, or one to be ended?"""
        out = {"ok": True, "wanted": self.wanted}
        if self.ended:
            out["ended"] = self.ended.pop(0)
        return out

    def session(self, wanted: str, session: str, none: str) -> dict:
        if not self.wanted or wanted != self.wanted or self.got is None or self.got.done():
            return {"ok": False, "refused": "no look waits for this"}
        self.got.set_result((session, none))
        self.wanted = ""
        return {"ok": True}

    async def _browser(self, before: list) -> dict:
        """One look; {"opened": True, False or None, "why", "screens"}."""
        self.got = asyncio.get_running_loop().create_future()
        self.wanted = secrets.token_hex(8)
        try:
            session, none = await asyncio.wait_for(self.got, 60)
        except asyncio.TimeoutError:
            return {"opened": None, "why": "the core gave no sign-in to look with"}
        finally:
            self.wanted, self.got = "", None
        if not session:
            return {"opened": None, "why": none}
        home = tempfile.mkdtemp(prefix="guard-open-")
        try:
            if os.getuid() == 0:
                os.chown(home, CHECK_USER, CHECK_USER)
            pre = ["setpriv", f"--reuid={CHECK_USER}", f"--regid={CHECK_USER}", "--clear-groups", "--"] if os.getuid() == 0 else []
            at = (self.doctor.url if self.doctor else "http://core:8021/healthz").rsplit("/healthz", 1)[0]
            proc = await asyncio.create_subprocess_exec(
                *pre, PYTHON, "-I", str(Path(__file__).with_name("opencheck.py")), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, start_new_session=True, env={"PATH": "/opt/venv/bin:/usr/bin:/bin", "HOME": home, "TMPDIR": home, "LANG": "C.UTF-8"})
            try:
                out, _ = await asyncio.wait_for(proc.communicate(json.dumps({"at": at, "session": session, "before": before}).encode() + b"\n"), 400)
            except asyncio.TimeoutError:
                await asyncio.to_thread(subprocess.run, [*pre, "pkill", "-KILL", "-g", str(proc.pid)], capture_output=True)
                return {"opened": None, "why": "the look took too long"}
            for line in out.decode(errors="replace").splitlines():
                if line.startswith("ROUH-OPENED "):
                    return json.loads(line[len("ROUH-OPENED "):])
            return {"opened": None, "why": "the look ended without an answer"}
        finally:
            self.ended.append(session)
            await asyncio.to_thread(shutil.rmtree, home, True)

    # --- the look, and what follows from it --------------------------------------------------------------

    def look_again(self) -> dict:
        """Somebody's browser says the screen did not open: the next look is now."""
        cur = self.current()
        if cur is not None and not self.busy:
            # The looks already made keep counting: a page opened again and again must not put the answer off.
            self.next_look = 0.0
            self.mark(cur["n"])["again"] = True
        return {"ok": True}

    async def once(self) -> None:
        cur = self.current()
        if cur is None or self.busy or self.changes.busy or (self.unstuck is not None and self.unstuck.going()):
            return
        m = self.mark(cur["n"])
        if m.get("failed") and not m.get("again"):
            # Files that go missing again after they were put right once are put right again.
            if time.monotonic() >= self.next_look:
                self.next_look = time.monotonic() + AGAIN
                if await self._whole(cur, m):
                    return
            await self.mend(cur, m)
            return
        if m.get("opened") and not m.get("again"):
            if time.time() - float(self.data.get("newest_at") or 0) > NEWER:
                await self.ask_newest()
                await self.overdue(cur)
            return
        if time.monotonic() < self.next_look or self.changes.started("core", cur["n"]) is None and cur.get("kind") != "first":
            return
        if not await asyncio.to_thread(healthy, self.doctor.url if self.doctor else "http://core:8021/healthz"):
            return
        good = self.last_opened(cur["n"])
        before = (self.data["points"].get(str((good or {}).get("n"))) or {}).get("screens") or []
        got = await self._look(before)
        if self.current() is not cur and (self.current() or {}).get("n") != cur["n"]:
            return
        if got.get("opened") is None:
            # Nothing was learned: again, less and less often, and never a reason to go back.
            self.unknown += 1
            self.next_look = time.monotonic() + min(AGAIN * 2 ** min(self.unknown, 6), 1800)
            log.info("the screen could not be looked at: %s", got.get("why"))
            return
        self.unknown = 0
        if got["opened"]:
            m.update(opened=_now(), screens=got.get("screens") or [])
            for k in ("failed", "why", "again"):
                m.pop(k, None)
            self.fails.pop(cur["n"], None)
            self.data["failed"] = ""
            self.changes._event("opened", f"Undo point {cur['n']}: its screen opened, and a press on it was answered.", point=cur["n"])
            self.changes._save()
            self._save()
            if time.time() - float(self.data.get("newest_at") or 0) > 600:
                await self.ask_newest()
            return
        self.fails[cur["n"]] = self.fails.get(cur["n"], 0) + 1
        log.info("the screen did not open (%s of %s): %s", self.fails[cur["n"]], LOOKS, got.get("why"))
        if await self._whole(cur, m):
            return
        if self.fails[cur["n"]] < LOOKS:
            self.next_look = time.monotonic() + AGAIN
            return
        m.pop("again", None)
        m.update(failed=_now(), why=str(got.get("why") or "")[:900])
        self.changes._event("not-opened", f"Undo point {cur['n']}: its screen does not open. {m['why']}", point=cur["n"])
        self.changes._save()
        self._save()

    def riding(self, mode: str) -> dict:
        """Rouh says how it takes releases: "ride" is by itself. Kept, for when it can say nothing any more."""
        if self.data.get("mode") != mode:
            self.data["mode"] = mode
            self._save()
        return {"ok": True}

    async def overdue(self, cur: dict) -> None:
        """One more look at a newer release that Rouh has not taken, and Unstuck after `OVERDUE` of them."""
        new = await asyncio.to_thread(self._newer)
        if self.data.get("mode") != "ride" or new is None or self.unstuck is None:
            if self.data.pop("late", None):
                self._save()
            return
        here = await asyncio.to_thread(self._release_of, cur["commit"])
        late = self.data.get("late") or {}
        late = {"here": here, "looks": int(late.get("looks") or 0) + 1 if late.get("here") == here else 1}
        self.data["late"] = late
        # A release whose screen did not open here is not brought again.
        if late["looks"] >= OVERDUE and new["commit"] not in [*self.data["tried"], (self.data.get("went_back") or {}).get("release")]:
            got = await self.unstuck.start(by="the protected core, because no update went in for two days")
            if got.get("ok"):
                late["looks"] = 0
                self.data["tried"] = [*self.data["tried"], new["commit"]][-50:]
                self.changes._event("overdue", f"Rouh took no newer release for two days of being on, so the protected core brings {new['number']}.", point=cur["n"])
                self.changes._save()
        self._save()

    async def _whole(self, cur: dict, m: dict) -> bool:
        """Files of this very version that are missing or changed, put right; whether that is being done."""
        lately = [t for t in m.get("whole_at") or [] if _now() - t < 3600]
        if len(lately) < WHOLE_MOST and not await asyncio.to_thread(self.changes.clean):
            if lately and _now() - lately[-1] < WHOLE_APART:
                # Just put right, or being so: a missing file is no reason to go back a version.
                self.next_look = time.monotonic() + AGAIN
                return True
            # Files of this very version are missing or changed. The start puts them right (``Changes.verify``,
            # which keeps what was there on a branch of its own), and then it is looked at again.
            m.update(whole_at=[*lately, _now()], again=True)
            m.pop("failed", None)
            self.fails.pop(cur["n"], None)
            self.next_look = time.monotonic() + AGAIN
            self.changes.data["restart"]["core"] = int(self.changes.data["restart"].get("core", 0)) + 1
            self.changes._event("files", f"Undo point {cur['n']}: some of its files were missing or changed, so Rouh starts again on whole ones.", point=cur["n"])
            self.changes._save()
            self._save()
            return True
        return False

    async def mend(self, cur: dict, m: dict) -> None:
        """The screen does not open: back to what did, or on to a newer release."""
        good = self.last_opened(cur["n"])
        went = self.data.get("went_back") or {}
        # Once: where the version it went back to does not open either, it is not the version, and going
        # further back by itself would only cost more of it.
        again = went.get("by") == "itself" and went.get("to") == cur["n"]
        if good and cur.get("kind") == "change" and not m.get("mended") and not again:
            fit = await self.fits(cur, good)
            if fit.get("ok") and not fit.get("warn"):
                m["mended"] = _now()
                self._save()
                said = (f"The screen did not open after “{str(cur.get('why') or 'the last change')[:120]}”, so Rouh went back by itself to "
                        f"{self.back_label(good, cur)}, which opens. Nothing of yours was lost. The change is kept, and Changes can put it back.")
                await self._back(good, "itself", said)
                return
        if time.time() - float(self.data.get("newest_at") or 0) > NEWER_BROKEN:
            await self.ask_newest()
        new = await asyncio.to_thread(self._newer)
        if new and new["commit"] not in self.data["tried"] and self.unstuck is not None:
            self.data["tried"] = [*self.data["tried"], new["commit"]][-50:]
            self._save()
            log.info("the screen does not open and there is no safe way back; taking %s", new["number"])
            await self.unstuck.start(by="the protected core, because the screen does not open")
        elif new is None and good and not m.get("mended") and cur.get("kind") == "change" and m.get("waits") != "said":
            m["waits"] = "said"
            fit = await self.fits(cur, good)
            self.changes.data["notice"] = {"id": int(time.time()), "title": "Rouh’s screen does not open", "point": cur["n"],
                                           "said": "The screen does not open since the last change, and Rouh did not go back by itself: "
                                                   f"{fit.get('why') or fit.get('warn')} The recovery page, /recover on Rouh’s address, has what can be done."}
            self.changes._save()
            self._save()

    def unsafe(self, cur: dict, fit: dict) -> None:
        """The doctor's case, a server that does not answer, where the version before could not use the data:
        nothing goes back, and a newer release is looked for as when the screen does not open."""
        m = self.mark(cur["n"])
        m.update(failed=_now(), why=f"Rouh does not answer since this change, and going back is not safe. {fit.get('why', '')}"[:900])
        m.pop("again", None)
        self.changes._event("not-opened", f"Undo point {cur['n']}: {m['why']}", point=cur["n"])
        self.changes._save()
        self._save()

    async def _back(self, to: dict, by: str, said: str) -> dict:
        cur = self.current()
        self.busy = {"title": f"Rouh is going back to {self.back_label(to, cur)}", "step": "Starting on it.", "since": _now(), "takes": "one to five minutes"}
        try:
            fit = await self.fits(cur, to)
            if not fit.get("ok"):
                return {"ok": False, "refused": f"Going back is not safe now. {fit.get('why', '')}"}
            if fit.get("defaults"):
                self.busy["step"] = "Making your data fit the older version."
                await asyncio.to_thread(datafit.make_fit, fit["defaults"])
            got = await self.changes.undo(to["n"], by="the owner" if by != "itself" else "the protected core", kind="doctor" if by == "itself" else "undo", said=said)
            if got.get("ok"):
                self.data["went_back"] = {"to": to["n"], "from": cur["n"], "at": _now(), "by": by,
                                          "release": await asyncio.to_thread(self._release_of, cur["commit"])}
                # Looked at again on the code it is on now: a version that opened once can meet data that changed.
                self.mark(to["n"])["again"] = True
                self.fails.pop(to["n"], None)
                self._save()
            return got
        finally:
            self.busy = None

    # --- the owner's two presses -----------------------------------------------------------------------

    async def go_back(self, by: str) -> dict:
        cur, to = self.current(), self.target()
        if self.going():
            return {"ok": False, "refused": "Something is being done already."}
        if cur is None or to is None:
            return {"ok": False, "refused": "There is no earlier version to go back to."}
        self.data["failed"] = ""
        self.busy = {"title": f"Rouh is going back to {self.back_label(to, cur)}", "step": "Checking that your data fits the older version.",
                     "since": _now(), "takes": "one to five minutes"}

        async def do() -> None:
            got = {"ok": False, "refused": "It stumbled."}
            try:
                got = await self._back(to, by, f"Put back to {self.back_label(to, cur)} by {by}. Nothing of yours was lost.")
            except Exception as exc:  # noqa: BLE001 - said on the page
                log.exception("going back broke")
                got = {"ok": False, "refused": "Going back did not work. Nothing was changed."}
            finally:
                self.busy = None
                if not got.get("ok"):
                    self.data["failed"] = str(got.get("refused") or got.get("error") or "Going back did not work.")[:500]
                    self._save()
        self.pressed = asyncio.create_task(do())
        return {"ok": True, "started": True}

    async def update_now(self, by: str) -> dict:
        if self.unstuck is None:
            return {"ok": False, "refused": "This protected core cannot bring a release in."}
        if self.going():
            return {"ok": False, "refused": "Something is being done already."}
        await self.ask_newest()
        new = await asyncio.to_thread(self._newer)
        if not new:
            return {"ok": False, "refused": "There is no newer version than the one Rouh is on, or rouh.land did not answer."}
        self.data["failed"] = ""
        self.data["tried"] = [*self.data["tried"], new["commit"]][-50:]
        self._save()
        got = await self.unstuck.start(by=by)
        if got.get("ok"):
            self.follow = asyncio.create_task(self._follow())
        return got

    async def _follow(self) -> None:
        """How an update the owner pressed ended, when it ended badly."""
        await asyncio.gather(self.unstuck.task, return_exceptions=True)
        doc = self.unstuck.last()
        if not doc.get("ok"):
            self.data["failed"] = f"The update was not made. {str(doc.get('said') or '')[:400]}"
            self._save()

    async def watch(self) -> None:
        while True:
            try:
                await self.once()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - one bad look never stops the next
                log.exception("the look at the screen stumbled; it looks again")
            await asyncio.sleep(EVERY)
