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

from . import Written, expect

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


def reads_only_what_it_wrote() -> None:
    """`Written`: a word is found wherever a check could have left it, an older row is never read for it, and no
    check goes through every row by itself."""
    import re

    from django.db import transaction

    from rouh.synapse import db

    word, put = "quibblewick", "INSERT INTO app_state (key, value) VALUES (%s, %s)"
    keys = [f"check-written-{n}" for n in range(3)]
    try:
        db.run(put, (keys[0], f"an older {word}"))
        db.run(put, (keys[1], "nothing"))
        written = Written()
        expect(written.having(word) == [], "a word that stood in the database before a check is blamed on it")
        db.run("UPDATE app_state SET value = %s WHERE key = %s", (f"a {word.upper()} now", keys[1]))
        expect(written.having(word) == ["public.app_state.value"], "a word written into an older row is missed")
        db.run("DELETE FROM app_state WHERE key = %s", (keys[1],))
        with transaction.atomic(), transaction.atomic():
            db.run(put, (keys[2], f"a {word}"))
        expect(written.having(word) == written.having(word, "public.app_state") == ["public.app_state.value"], "a word in a new row is missed")
    finally:
        db.run("DELETE FROM app_state WHERE key = ANY(%s)", (keys,))
    wide = [f.name for f in sorted(Path(__file__).parent.glob("*.py")) if f.name not in ("__init__.py", Path(__file__).name)
            and re.search(r"::text\s+I?LIKE", f.read_text())]
    expect(not wide, f"a check reads the text of every row there is, which a large database never finishes: use Written in {wide}")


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
