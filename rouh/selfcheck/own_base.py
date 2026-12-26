"""Rouh's own checks of what it runs on: this code runs on this base.

Each proves one thing a person would notice if it broke after a base update: the code no longer
imports (a library moved), Django or the migrations disagree with the code, a model call slipped
past the LLM service, the database cannot be made, or the server does not come up. `CODE`, the
folder this code is in, is here too, for the other checks that read the code itself.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import importlib
import os
import pkgutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import expect

CODE = Path(__file__).resolve().parent.parent.parent

#: Never imported by the import check: the test worlds' stand-ins (not in a release), the
#: migrations (Django loads them itself), this package, and modules that are scripts.
SKIP = ("rouh.testing", "rouh.migrations", "rouh.selfcheck", "one.tests")


def _modules(package: str) -> list[str]:
    root = CODE / package
    out = [package]
    for info in pkgutil.walk_packages([str(root)], prefix=package + "."):
        name = info.name
        if name.startswith(SKIP) or name.endswith(".__main__") or ".migrations" in name:
            continue
        out.append(name)
    return sorted(out)


def imports() -> None:
    broken = []
    for package in ("rouh", "one"):
        if not (CODE / package).is_dir():
            continue
        for name in _modules(package):
            try:
                importlib.import_module(name)
            except SystemExit:
                continue
            except Exception as e:  # noqa: BLE001 - every one is a finding
                broken.append(f"{name} ({type(e).__name__}: {str(e)[:160]})")
    expect(not broken, f"{len(broken)} modules do not import: " + "; ".join(broken[:8]))


def django_check() -> None:
    from django.core.management import call_command

    call_command("check", verbosity=0)


def migrations_agree() -> None:
    from django.core.management import call_command

    try:
        call_command("makemigrations", "--check", "--dry-run", verbosity=0)
    except SystemExit as e:
        expect(not e.code, "a model has changes no migration makes (makemigrations --check)")


def build_checks() -> None:
    got = subprocess.run([sys.executable, "-m", "rouh.buildchecks", "run", "--tree", str(CODE), "--kinds", "code"],
                         cwd=str(CODE), capture_output=True, text=True, timeout=900)
    from rouh import buildchecks

    answer = buildchecks.answer(got.stdout)
    expect(answer is not None, "rouh/buildchecks.py said nothing readable: " + (got.stderr or got.stdout)[-400:])
    failed = answer.get("failed") or {}
    expect(answer.get("ok"), f"{failed.get('name', 'a check')}: {failed.get('why', '')}"[:600])
    for key, note in (answer.get("notes") or {}).items():
        if note:
            print(f"  {key}: {note}")


def migrate() -> None:
    from django.core.management import call_command

    call_command("migrate", "--noinput", verbosity=0)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def server_starts() -> None:
    port = _free_port()
    env = dict(os.environ, ROUH_HOST="127.0.0.1", ROUH_PORT=str(port), PYTHONDONTWRITEBYTECODE="1")
    log = Path(os.environ.get("ROUH_DATA_DIR", "/tmp")) / "server.log"
    with open(log, "wb") as out:
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "rouh.server:app", "--host", "127.0.0.1",
                                 "--port", str(port)], cwd=str(CODE), env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        body, end = b"", time.monotonic() + 180
        while time.monotonic() < end:
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as r:
                    body = r.read()
                if b'"ok":true' in body.replace(b" ", b""):
                    return
            except OSError:
                pass
            time.sleep(1)
        tail = log.read_text(errors="replace")[-600:].strip().replace("\n", " | ")
        expect(False, f"the server did not answer ok in 3 minutes ({'it stopped' if proc.poll() is not None else 'still not up'}): {tail}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()


def one_program() -> None:
    if not (CODE / "one").is_dir():
        return
    r = subprocess.run([sys.executable, "-c", "import one.program, one.asuser, one.cli"], cwd=str(CODE),
                       capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", DJANGO_SETTINGS_MODULE=""))
    expect(r.returncode == 0, (r.stderr or r.stdout).strip()[-400:])
