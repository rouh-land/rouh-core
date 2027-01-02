"""How asuser.py answers, asks git, and tells what is inside a folder.

What every command of it is built on: the one line of JSON it prints, git run with a clean
environment, and whether a path is inside a folder. ``asuser.py`` loads this file by its path, and
so are its others (``asuser_*.py``): it runs as a script under ``python3 -I``, where there is no
package to import them from. Standard library only.
"""
from __future__ import annotations

import json
import os
import pwd  # noqa: F401 - this and shutil are read here by agent_environment.py
import shutil  # noqa: F401
import subprocess
import sys
from importlib import import_module

# By its whole name: under python3 -I asuser.py has loaded it, and there is no package to ask for it.
_agent_environment = import_module("one.agent_environment")


SAFE_PATH = _agent_environment.SAFE_PATH
PASSED_ON = _agent_environment.PASSED_ON
GUARD_BIN = _agent_environment.GUARD_BIN
OWN_BIN = _agent_environment.OWN_BIN


def _out(data: dict) -> int:
    sys.stdout.write(json.dumps(data) + "\n")
    sys.stdout.flush()
    return 0 if data.get("ok", True) else 1


def _home() -> str:
    return _agent_environment._home(sys.modules[__name__])


def _clean_env(extra: dict | None = None) -> dict:
    return _agent_environment._clean_env(extra, sys.modules[__name__])


def _git(*args: str, cwd: str | None = None, timeout: float = 120.0, **how) -> tuple[int, str, str]:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, env=_clean_env({"GIT_TERMINAL_PROMPT": "0"}), **how)
    return proc.returncode, proc.stdout, proc.stderr


def _git_in_time(*args: str, timeout: float = 120.0, **how) -> tuple[int, str, str]:
    """``_git``, where running out of time is an answer like any other failure: 124, and what was slow."""
    try:
        return _git(*args, timeout=timeout, **how)
    except subprocess.TimeoutExpired:
        return 124, "", f"fatal: git {args[0]} took longer than {timeout:.0f} seconds"


def _inside(path: str, root: str) -> bool:
    path = os.path.realpath(path)
    root = os.path.realpath(root)
    return path == root or path.startswith(root.rstrip("/") + "/")
