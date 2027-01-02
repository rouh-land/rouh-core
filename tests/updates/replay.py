#!/usr/bin/env python3
"""Every update that ever failed on somebody's Rouh, played again on a made-up one, to the version in this checkout.

‹owner›, 2 January 2027: "I can't be fixing updates every single day with one person. Soon I might have hundreds or
thousands of people." So a release goes out only when a Rouh as old as each of these, with lines of its own where the
release changes the very same lines, and no model to ask, ends on it by itself (Tests on main, main-tests.yml).

    python3 tests/updates/replay.py            every case; `--list` names them, a name or more plays only those, `--part 1/2` half

Each case is a real version of that day, without the release tools, as an installed Rouh has it, and its own changes as
commits on top: lines beside lines the release changed (`clash`), and a file, a page and a table of its own that touch
nothing (`beside`). Then, as on a real Rouh:

1. the protected core of this checkout (`guard/rouh_guard/updatestep.py`) brings the update step over the old code;
2. the old code runs it, started anew after every undo point, with a stand-in for the protected core that takes a change
   only when every Python and JSON file in it can be read and no mark of a clash is left;
   It reaches no network, npm's included, which alone once held every release back;
3. asked for: the newest version whole, each change that touches nothing kept, each that could not be fitted named and
   set aside, never lost in silence, and never more than two undo points.

It needs the whole history of main, git and Python, and nothing else: no database, no Docker, no internet.
What it does not cover, and what does: a database with rows in it, a machine switched off half way and a screen that does
not open are the stack test's (`updates.*`, `tests/stack/checks_updates.py`); a release that fails by itself is
`rouh/selfcheck/bad_release.py`.
"""
from __future__ import annotations

import ast
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
#: The name, the version that Rouh was on, and files in which its own line stands at one the newest version changed.
CASES = {
    "a library on one line, 17 November": ("3e60a88f", ["rouh/tools.py"]),
    "a change main never ran alone, 19 November": ("6e243d62", ["rouh/tools.py", "rouh/static/app.js"]),
    "the update step over much older code, 11 December": ("b73cc262", ["rouh/brain.py", "rouh/project/urls.py"]),
    "one change holds all, 10 December": ("6daba276", ["rouh/static/app.css"]),
    "a page that missed a part, 26 December": ("940c8295", ["rouh/static/index.html", "rouh/static/app/runs.js"]),
    "a file split into nine, 30 December": ("d42ad9de", ["rouh/objecttree.py"]),
    "an address of its own beside a new one, 31 December": ("ba5edd6d", ["rouh/project/urls.py"]),
    "a test of a list that changed again, 2 January": ("b0cc5ff4", ["rouh/static/app/helpers.js", "rouh/travel.py"]),
}
OWN_TABLE = "rouh/migrations/9000_my_own.py"
BESIDE = {"rouh/my_own_page.py": "MINE = 1\n", "rouh/static/my_own.js": "export const mine = 1;\n"}


def git(cwd: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=Rouh", "-c", "user.email=rouh@localhost", *args],
                       cwd=cwd, capture_output=True, text=True, errors="replace")
    if check and r.returncode:
        raise RuntimeError(f"git {args[0]}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def own_line(code: Path, main: Path, old: str, new: str, file: str) -> str:
    """One own change in a line the newest version changed too, as the words it is known by; "" when the file has gone or no line of it changed."""
    path = code / file
    if not path.is_file():
        return ""
    words = "my own, in " + file
    mark = {"py": "  # {}", "js": " // {}", "css": " /* {} */", "html": "<!-- {} -->"}[file.rsplit(".", 1)[1]].format(words)
    lines = path.read_text().split("\n")
    # Lists of imports are merged name by name, so a comment in one says nothing.
    listed = {n for node in ast.walk(ast.parse("\n".join(lines))) if isinstance(node, (ast.Import, ast.ImportFrom))
              for n in range(node.lineno - 1, node.end_lineno)} if file.endswith(".py") else set()
    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? \+", git(main, "diff", "-U0", "--no-renames", old, new, "--", file), re.M):
        at, many = int(m[1]) - 1, int(m[2] or 1)
        # A line that ends a statement, so that the own words are only ever a comment of it.
        for i in range(at, at + many):
            if i not in listed and re.search(r"[)\]},;>]$", lines[i]) and not lines[i].rstrip().endswith(("\\", '"""')) and '"""' not in lines[i]:
                lines[i] += mark
                path.write_text("\n".join(lines))
                return words
        if not many:        # The newest version adds something here: an addition of its own at the very place.
            lines.insert(at + 1, re.match(r"\s*", lines[at])[0] + mark.strip())
            path.write_text("\n".join(lines))
            return words
    return ""


def rouh(root: Path, main: Path, name: str, new: str) -> tuple[Path, dict]:
    """The made-up Rouh of a case, and its own changes {subject: [(file, line)]}."""
    sys.path.insert(0, str(ROOT))
    from rouh.code_update import LEFT_OUT

    ref, files = CASES[name]
    old = git(main, "rev-parse", ref + "^{commit}")
    code = root / "code"
    git(root, "clone", "-q", "--shared", "--no-checkout", str(main), str(code))
    git(code, "read-tree", "-u", "--reset", old)
    git(code, "rm", "-rqf", "--ignore-unmatch", "--", *LEFT_OUT)
    first = git(code, "commit-tree", git(code, "write-tree"), "-m", "Rouh, as installed")
    git(code, "checkout", "-q", "-f", "-B", "main", first)
    (code / ".git/rouh-installed.json").write_text(json.dumps({"commit": old}))
    own: dict = {}
    for f in files:
        line = own_line(code, main, old, new, f)
        if line:
            own[f"my own line in {f}"] = [(f, line)]
            git(code, "commit", "-qam", f"my own line in {f}")
    for f, text in BESIDE.items():
        (code / f).write_text(text)
    last = sorted(p.stem for p in (code / "rouh/migrations").glob("0*.py"))[-1]
    (code / OWN_TABLE).write_text("from django.db import migrations\n\n\nclass Migration(migrations.Migration):\n"
                                  f"    dependencies = [('rouh', '{last}')]\n    operations = []\n")
    git(code, "add", "-A")
    git(code, "commit", "-qm", "my own page and its table")
    own["my own page and its table"] = [*BESIDE.items(), (OWN_TABLE, "class Migration")]
    return code, own


def core_step(code: Path, state: Path, main: Path, new: str) -> str:
    """The real protected core's own way: the release's update step over the Rouh's, as one commit."""
    sys.path.insert(0, str(ROOT / "guard"))
    from rouh_guard import updatestep

    class Changes:
        busy, data = "", {"current": 1}

        def __init__(self) -> None:
            self.code, self.state = code, state

        def head(self):
            return git(code, "rev-parse", "HEAD")

        def point(self, _n):
            return {"n": 1, "commit": self.head()}

        def clean(self):
            return not git(code, "status", "--porcelain")

    step = updatestep.UpdateStep(Changes())
    step._release = lambda: new
    updatestep.sources = lambda: [str(main)]
    got = step.look()
    if got["what"] == "ready":
        git(code, "reset", "-q", "--hard", got["commit"])
    return f"{got['what']}: {got.get('said') or ', '.join(got.get('files') or [])}"


#: Run by the Rouh's own code, once for each start of it. What the protected core would do is stood in for here.
WALK = r'''
import contextlib, json, os, subprocess, sys
from pathlib import Path
code, folder, new = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
from rouh import code_evolution as ev, code_update as u, guardface


def git(*a):
    return subprocess.run(["git", "-c", "safe.directory=*", *a], cwd=code, capture_output=True, text=True, errors="replace").stdout


def ask(op, **more):
    if op == "status":
        return {"ok": True, "features": {"master_changes": 1, "exact_copies": 1}}
    if op != "propose":
        return {"ok": True, "points": []}
    for f in git("diff", "--name-only", "--diff-filter=AM", "--no-renames", "HEAD", more["commit"]).split("\n"):
        if not f.endswith((".py", ".json", ".js", ".html", ".css")):
            continue
        text = git("show", more["commit"] + ":" + f)
        try:
            compile(text, f, "exec") if f.endswith(".py") else json.loads(text) if f.endswith(".json") else None
        except ValueError as exc:
            raise guardface.Refused(f"{f} cannot be read: {exc}")
        except SyntaxError as exc:
            raise guardface.Refused(f"{f} does not compile: {exc}")
        if "\n<<<<<<< " in text or "\n>>>>>>> " in text:
            raise guardface.Refused(f"{f} holds the marks of a clash")
    git("reset", "-q", "--hard", more["commit"])
    return {"ok": True, "point": {"n": 1, "commit": more["commit"]}}


guardface.ask = ask
ev.model_pick = lambda *a, **k: None
u._backup = lambda *a, **k: {}
u.on_its_own = lambda: False
ev.fit = lambda *a, **k: (_ for _ in ()).throw(u.Refused("no model in this replay"))
was = git("rev-parse", "HEAD")
ev.advance({"commit": new, "released_at": "", "notes": []}, "the replay", folder / "work")
doc = ev.ledger()
wait = [r for r in doc["changes"] if r["status"] not in ("copied", "adapted")]
print("REPLAY " + json.dumps({"through": doc["through"], "moved": git("rev-parse", "HEAD") != was, "waiting": len(wait), "changes": len(doc["changes"]),
      "why": next((f"{r['purpose']}: {r.get('reason')}" for r in wait if r["status"] == "waiting"), "")[:500], "aside": [c["purpose"] for c in getattr(ev, "aside", list)()]}))
'''


def play(name: str, new: str, main: Path) -> str:
    """"" when that Rouh ends on the newest version, else what went wrong."""
    began = time.time()
    with tempfile.TemporaryDirectory(prefix="rouh-replay-") as tmp:
        root = Path(tmp)
        folder = root / "update"
        folder.mkdir()
        # The protected core's tool that adds a release's libraries: here it adds none, and never this machine's own.
        (root / "bin").mkdir()
        (root / "bin/rouh-code-install").write_text("")
        code, own = rouh(root, main, name, new)
        if len(own) < 2:
            return "none of its own lines stands where the newest version changed anything, so this case proves nothing: give it another file"
        step = core_step(code, folder, main, new)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PYTHONPATH": str(code), "PYTHONDONTWRITEBYTECODE": "1", "npm_config_offline": "true", "LANG": "C.UTF-8",
               "ROUH_GUARD_BIN": str(root / "bin"),
               "ROUH_APP_DIR": str(code), "ROUH_CODE_UPDATE_DIR": str(folder), "ROUH_CODE_MASTER": str(main)}
        points, got = 0, {}
        for _ in range(6):
            r = subprocess.run([sys.executable, "-c", WALK, str(code), str(folder), new], cwd=tmp, env=env, capture_output=True, text=True, timeout=2400)
            line = next((x for x in r.stdout.splitlines() if x.startswith("REPLAY ")), "")
            if not line:
                return f"the updater itself broke ({step}; it ended with {r.returncode}): {(r.stderr or r.stdout)[-900:]}"
            got = json.loads(line[7:])
            points += got["moved"]
            if got["through"] == new and not got["moved"]:
                break
        if got["through"] != new:
            return f"it stopped with {got['waiting']} of {got['changes']} changes waiting. {got['why']}"
        if points > 2:
            return f"it took {points} undo points and restarts"
        for what, parts in own.items():
            # A release may have moved the code its line stands in to another file, or added to that very line.
            there = [bool(git(code, "grep", "-lF", "-e", line.strip(), "HEAD", "--", "rouh", check=False)) for _f, line in parts]
            if not all(there) and what not in got["aside"]:
                return f"“{what}” is not in its code and nobody is told"
            if what == "my own page and its table" and not all(there):
                return "an own change that touches nothing of the release was set aside"
        theirs, here = git(main, "rev-parse", new + ":rouh/tools.py"), git(code, "rev-parse", "HEAD:rouh/tools.py")
        if theirs != here and not any("rouh/tools.py" in w for w in own):
            return "a file nobody changed is not the newest version's"
        print(f"ok    {name}: {got['changes']} changes in {points} undo point{'' if points == 1 else 's'}, "
              f"{len(got['aside'])} of {len(own)} own changes set aside, {time.time() - began:.0f} s", flush=True)
        return ""


def main(argv: list[str]) -> int:
    if "--list" in argv:
        print("\n".join(CASES))
        return 0
    if argv[:1] == ["--part"]:
        part, parts = (int(x) for x in argv[1].split("/"))
        wanted = list(CASES)[part - 1::parts]
    else:
        wanted = [n for n in CASES if not argv or any(a in n for a in argv)]
    new = git(ROOT, "rev-parse", "HEAD")
    bad = []
    with tempfile.TemporaryDirectory(prefix="rouh-replay-main-") as tmp:
        shared = Path(tmp) / "main"
        git(Path(tmp), "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(shared))
        git(shared, "fetch", "-q", str(ROOT), "+refs/tags/*:refs/tags/*")
        git(shared, "update-ref", "refs/heads/main", new)
        git(shared, "symbolic-ref", "HEAD", "refs/heads/main")
        with concurrent.futures.ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            jobs = {pool.submit(play, n, new, shared): n for n in wanted}
            for job in concurrent.futures.as_completed(jobs):
                try:
                    why = job.result()
                except Exception as exc:  # noqa: BLE001 - said as this case's own failure, and the others go on
                    why = f"{type(exc).__name__}: {exc}"
                if why:
                    bad.append(jobs[job])
                    print(f"FAIL  {jobs[job]}: {why}", flush=True)
                    if os.environ.get("GITHUB_ACTIONS"):
                        print(f"::error title=An update that failed before fails again::{jobs[job]}: {why}"[:900].replace("\n", "%0A"))
    print(f"{len(wanted) - len(bad)} of {len(wanted)} passed")
    return 1 if bad or not wanted else 0


if __name__ == "__main__":
    shutil.which("git") or sys.exit("git is needed")
    sys.exit(main(sys.argv[1:]))
