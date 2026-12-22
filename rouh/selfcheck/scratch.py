"""Rouh's checks, tests and test worlds inherit nothing live (`rouh/testing/scratchenv.py`).

Petar, 22 December 2026: a check had started a copy of Rouh with the live key file's path in its
environment, and it wrote its own address there. These two fail when a live setting reaches such a
process again, in either of the ways it can: handed down by whoever started it, or as the default the
code itself falls back to.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from rouh.testing import scratchenv

from . import check, expect

CODE = Path(__file__).resolve().parents[2]
SETTING = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|HOME")
NAMED = re.compile(rf"[\"'](?:{SETTING.pattern})[\"']")
#: A place that is live on one installation or another, and an address inside the stack (a name with no dot).
LIVE = re.compile(r"~|/(?:run|srv|keys|data|code|backups|guard|extra|workspace-origin|home|var/www|var/lib|etc/one"
                  r"|etc/rouh)(?:/|$)|https?://(?!localhost\b)[a-z_-]+(?::\d+)?(?:/|$)")
#: Every way in to a process that is not the live Rouh: its file, and how this check goes in by it.
ENTRANCES = {
    "rouh/selfcheck/__main__.py": "import rouh.selfcheck.__main__ as m; m._environment()",
    "rouh/conftest.py": "import rouh.conftest",
    "one/tests/dev_server.py": "import one.tests.dev_server",
    "one/tests/conftest.py": "import one.tests.conftest",
    "tests/e2e/conftest.py": "import tests.e2e.conftest",
}
DECOY = "live-decoy"
#: The checks take the throwaway database whoever starts them made, and refuse one that holds an account.
TAKES = {"rouh/selfcheck/__main__.py": set(scratchenv.DATABASE)}


def _code() -> list[Path]:
    found = [p for d in ("rouh", "one") for p in (CODE / d).rglob("*.py")]
    found += [p for p in (CODE / "bin").iterdir() if p.is_file() and b"python" in p.read_bytes()[:60]]
    mine = ("rouh/testing/", "rouh/selfcheck/", "one/tests/")
    return [p for p in found if not p.relative_to(CODE).as_posix().startswith(mine)]


def live_defaults(text: str) -> dict[str, set[str]]:
    """Each setting this source reads with a live place to fall back to, and the places."""
    tree = ast.parse(text)
    above = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    names = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
             and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
             for t in n.targets if isinstance(t, ast.Name)}

    def said_by(part):
        return part.value if isinstance(part, ast.Constant) else names.get(getattr(part, "id", ""))

    out: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        setting = said_by(node.args[0]) if isinstance(node, ast.Call) and node.args else None
        if not isinstance(setting, str) or not SETTING.fullmatch(setting):
            continue
        whole = node
        while isinstance(above.get(whole), (ast.BoolOp, ast.Call, ast.Attribute)):
            whole = above[whole]
        for part in ast.walk(whole):
            said = said_by(part)
            if isinstance(said, str) and LIVE.match(said):
                out.setdefault(setting, set()).add(said)
    return out


@check("own", "no check, test or test world falls back to a live place",
       "every setting the code reads with a live path or address as its default is given a throwaway value by "
       "rouh/testing/scratchenv.py, or is listed there as harmless with why")
def defaults_are_given() -> None:
    expect(live_defaults('P = "/run/one/x"\nN = "A_NEW"\na = os.environ.get(N) or P\nb = _env("ONE_NEW", "/srv/y")')
           == {"A_NEW": {"/run/one/x"}, "ONE_NEW": {"/srv/y"}}, "the reading of the code misses a live default")
    known = set(scratchenv.given("/x")) | set(scratchenv.HARMLESS)
    missing = []
    for path in _code():
        text = path.read_text(encoding="utf-8")
        if not NAMED.search(text):
            continue
        for name, places in live_defaults(text).items():
            if name not in known:
                missing.append(f"{name} ({', '.join(sorted(places))}, in {path.relative_to(CODE)})")
    expect(not missing, "a check or a test world would use the live place, because rouh/testing/scratchenv.py gives "
           "no throwaway value for: " + "; ".join(sorted(missing)))


@check("own", "no check, test or test world inherits a live setting",
       "each way in to Rouh's checks, tests and test worlds is started with every setting the code or the "
       "containers name, and one nobody has named yet, pointing at a decoy, and none of them reaches it")
def nothing_is_inherited() -> None:
    compose = CODE / "deploy" / "stack" / "compose.yml"
    said = "\n".join(p.read_text(encoding="utf-8") for p in (*_code(), *([compose] if compose.is_file() else [])))
    names = set(re.findall(r"\b(?:ROUH|ONE|JARVIS)_[A-Z0-9_]+\b|\b[A-Z][A-Z0-9_]*_(?:TOKEN|KEY|SECRET|PROXY|PASSWORD)\b",
                           said))
    names |= {"ROUH_A_SETTING_ADDED_LATER", "SSH_AUTH_SOCK", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "HOME", "https_proxy"}
    names = {n for n in names if n not in scratchenv.KEEP and not n.startswith(scratchenv.KEEP_PREFIXES)}
    expect(len(names) > 200, "the settings the code names were not found, so nothing was tried")
    for rel, way_in in ENTRANCES.items():
        source = (CODE / rel).read_text(encoding="utf-8") if (CODE / rel).is_file() else ""
        if not source:
            continue
        expect("scratchenv.enter(" in source, f"{rel} does not call scratchenv.enter")
        if any(importlib.util.find_spec(need) is None for need in ("pytest", "httpx") if f"import {need}" in source):
            continue            # the base has no test libraries: the call above is what can be seen of it
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items()
                   if k in ("PATH", "LANG", "LD_LIBRARY_PATH", "PYTHONPATH", "VIRTUAL_ENV")}
            env.update({n: f"/{DECOY}/{n}" for n in names}, ROUH_DB_HOST=f"{DECOY}-db", TMPDIR=tmp,
                       PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-c", f"{way_in}\nimport json, os; print('ENV ' + json.dumps(dict(os.environ)))"],
                               cwd=str(CODE), env=env, capture_output=True, text=True, timeout=120)
        lines = [line for line in r.stdout.splitlines() if line.startswith("ENV ")]
        expect(lines, f"{rel} could not be started among decoys: {(r.stderr or r.stdout).strip()[-300:]}")
        got = json.loads(lines[-1][4:])
        leaked = sorted(k for k, v in got.items() if DECOY in v and k not in TAKES.get(rel, ()))
        expect(not leaked, f"{rel} starts with live settings it inherited: {', '.join(leaked)}")
        expect(got.get("HOME", "").startswith(tmp), f"{rel} starts with a home that is not its own")
