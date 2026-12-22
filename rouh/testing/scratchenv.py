"""The environment Rouh's checks, tests and throwaway worlds start from: only what they need.

Petar, 22 December 2026, after a check had written its own address over the live key file and left
every chat without its tools for 80 minutes: "why did it happen in the first place?" Because each of
those places copied the whole environment it was started from and then replaced, by name, the live
settings somebody had thought of. A setting added later was live until it had done damage, and it had
happened four times (2 November, 3, 7 and 22 December).

So this is the other way round, in one place. A program started here gets:

- **`KEEP`**: how this machine runs programs (its PATH, language, scratch folder), and the settings that
  exist only for tests. Nothing else is inherited, whatever it is called and whenever it was added.
- **`given`**: a throwaway value for each setting whose built-in default is a live place. Leaving such
  a setting out is not enough: the code then falls back to ``/run/one/...`` or the key proxy itself.
- A home of its own, so no sign-in, git identity or agent's settings of the real one are read or written.
- No way out to the network: every proxy setting names an address that answers nothing, and in the
  containers a proxy is the only way out. ``E2E_NETWORK=1`` keeps the machine's own, as do ``E2E_CLAUDE``
  and ``ROUH_TEST_REAL_CODEX``, which name a real agent to run.

Every entrance (`rouh/selfcheck/__main__.py`, `rouh/conftest.py`, `one/tests/dev_server.py`,
`one/tests/conftest.py`, `tests/e2e/conftest.py`) calls `enter` before it imports anything of Rouh's, so
all it starts inherits this and never the live one. `rouh/selfcheck/scratch.py` holds both halves: it
starts each entrance among decoys, and it reads the code for a live default that has no value here.

Standard library only: it is imported before anything else is.
"""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

#: Set in an environment made here, to its folder: what is started from it is already apart.
MARK = "ROUH_SCRATCH"

#: An address that refuses at once.
NOWHERE = "http://127.0.0.1:1"

#: Inherited as they are. None of them names anything of the live Rouh.
KEEP = frozenset((
    # How this machine runs programs.
    "PATH", "LANG", "LANGUAGE", "TZ", "TERM", "COLORTERM", "USER", "LOGNAME", "SHELL", "TMPDIR",
    "PYTHONPATH", "VIRTUAL_ENV", "LD_LIBRARY_PATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE",
    "OPENBLAS_NUM_THREADS", "SSL_CERT_FILE", "SSL_CERT_DIR", "DISPLAY",
    # The tools the checks use: PostgreSQL's programs, the extra libraries, TypeScript, a browser.
    "ROUH_PG_BIN", "ROUH_EXTRA", "ROUH_TYPECHECK_CACHE", "ONE_PLAYWRIGHT_MCP", "ONE_PLAYWRIGHT_CHROMIUM",
    # Which run started this, and only the id: the one program finds a run's left-over processes by it
    # (`one/runprocs.py`). It opens nothing without the key file and the socket, which are not here.
    "ONE_RUN",
    MARK,
))
#: And whatever starts with one of these: languages, and the names only tests use.
KEEP_PREFIXES = ("LC_", "E2E_", "ROUH_TEST_", "ROUH_VISUAL_", "ROUH_CHECK_", "ONE_TEST_", "FAKE_",
                 "PYTEST_", "PLAYWRIGHT_")

#: The throwaway database a check is pointed at by whoever starts it (`database`).
DATABASE = ("ROUH_DB_HOST", "ROUH_DB_PORT", "ROUH_DB_NAME", "ROUH_DB_USER", "ROUH_DB_PASSWORD")

PROXIES = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy")

#: The settings whose built-in default is a live place, each with where it points here, under the folder.
#: `run-one` stands for the folder Rouh and its worker share and is never made: a Rouh that finds none
#: keeps its files in its own data folder and writes no key.
PLACES = {
    "MEETING_LIBRARY_ENV_FILE": "no-meeting-library.env",
    "ONE_ASUSER_HOME": "home",
    "ONE_DATA": "one-data",
    "ONE_DEVICE_FILE": "home/.config/one/device.json",
    "ONE_FOLDERS_DIR": "folders",
    "ONE_RUNS_DIR": "one-runs",
    "ONE_SCRATCH_DIR": "one-runs/scratch",
    "ONE_SOCKET": "run-one/one.sock",
    "ONE_SPACES_DIR": "spaces",
    "ONE_TELEGRAM": "no-telegram.json",
    "ONE_WORKSPACE": "spaces/workspace",
    "ONE_WORKSPACE_ORIGIN": "workspace-origin.git",
    "ROUH_APP_DIR": "app",
    "ROUH_ASSISTANT_HOME": "home",
    "ROUH_ASSISTANT_JOBS": "assistant-jobs",
    "ROUH_BREVO_FILE": "no-brevo.json",
    "ROUH_BROWSER_BUILDS": "browser-builds",
    "ROUH_CANARY_DIR": "canary",
    "ROUH_CREW_HOME": "crew-home",
    "ROUH_CREW_WORKSPACE": "crew",
    "ROUH_DATA_DIR": "data",
    "ROUH_DB_PASSWORD_FILE": "no-password-file.json",
    "ROUH_DEPLOY_LOCK": "land/deploy.lock",
    "ROUH_GUARD_SIGNAL": "guard-signal",
    "ROUH_HOSTED_IMPORT_DIR": "hosted-import",
    "ROUH_KEYS_DIR": "keys",
    "ROUH_LANDINGS_DIR": "run-one/landings",
    "ROUH_LAND_DIR": "land",
    "ROUH_ONE_APP_DIR": "one-app",
    "ROUH_ONE_BROWSER": "run-one/browser.json",
    "ROUH_ONE_RUNS": "one-runs",
    "ROUH_ONE_SOCKET": "run-one/one.sock",
    "ROUH_ONE_TOKEN": "no-one-token.json",
    "ROUH_PROPOSALS_DIR": "run-one/proposals",
    "ROUH_TELEGRAM_FILE": "no-telegram.json",
    "ROUH_WORKER_KEY_FILE": "run-one/rouh-worker.json",
    "ROUH_WORKSPACE_SPACE": "spaces/workspace",
}
#: The same for an address. An empty one is "there is none", where the code asks it so.
ADDRESSES = {
    "ONE_ROUH_URL": "",
    "ROUH_GUARD_SOCKET": "",
    "ROUH_KEYPROXY_URL": NOWHERE + "/no-keyproxy",
    "ROUH_TELEGRAM_API_BASE": NOWHERE + "/no-telegram",
}
#: Live defaults that need no value here, each with why. `rouh/selfcheck/scratch.py` reads this list.
HARMLESS = {
    "HOME": "given to every program here, as a folder of its own",
    "HTTPS_PROXY": "given to every program here, as an address that answers nothing",
    "HTTP_PROXY": "given to every program here, as an address that answers nothing",
    "ROUH_EXTRA": "the extra libraries, which a check loads and never writes",
    "ROUH_BACKUP_DIR": "only an export reads the default; a value of any kind turns the nightly copy on",
    "ROUH_SIGNAL_API": "the address on the Keys page is an example of one, never a default",
    "ROUH_WORKSPACE_ORIGIN": "asked only after ONE_WORKSPACE_ORIGIN, which has a value here; one of its own "
                             "makes Rouh clone from it",
}

#: The environment this process was started with, once `enter` has replaced it.
_outside: dict[str, str] | None = None


def outside(name: str) -> str:
    """A setting as this process was started with it: for the harness itself to read, such as which
    workspace to copy into a world. Never to hand on to what it starts."""
    return str((os.environ if _outside is None else _outside).get(name) or "").strip()


def _kept(base) -> dict[str, str]:
    return {k: v for k, v in base.items() if k in KEEP or k.startswith(KEEP_PREFIXES)}


def _home(folder: Path, base) -> dict[str, str]:
    """A home of its own, and where the real one keeps the tools that are only run, never written."""
    real = Path(base.get("HOME") or "/nonexistent")
    if base.get("E2E_CLAUDE"):
        # The real Claude Code, which is signed in there.
        return {"HOME": str(real)}
    home = folder / "home"
    home.mkdir(parents=True, exist_ok=True)
    config = home / ".gitconfig"
    if not config.exists():
        config.write_text("[user]\n\tname = A check of Rouh\n\temail = check@example.invalid\n"
                          "[init]\n\tdefaultBranch = main\n")
    out = {"HOME": str(home)}
    for name, where in (("PLAYWRIGHT_BROWSERS_PATH", "ms-playwright"), ("ROUH_TYPECHECK_CACHE", "rouh-typecheck")):
        tool = real / ".cache" / where
        if not base.get(name) and tool.is_dir():
            out[name] = str(tool)
    return out


def _network(base) -> dict[str, str]:
    if any(base.get(name) for name in ("E2E_NETWORK", "E2E_CLAUDE", "ROUH_TEST_REAL_CODEX")):
        return {k: base[k] for k in (*PROXIES, "NO_PROXY", "no_proxy") if base.get(k)}
    here = "localhost,.localhost,127.0.0.1,::1"
    return {**{name: NOWHERE for name in PROXIES}, "NO_PROXY": here, "no_proxy": here}


def given(folder: Path | str) -> dict[str, str]:
    """A throwaway value for every setting whose built-in default is live."""
    return {**{name: str(Path(folder) / where) for name, where in PLACES.items()}, **ADDRESSES}


def settings(folder: Path | str, base=None, database: bool = False) -> dict[str, str]:
    """The whole environment for a program started in `folder`, from `base` (this process's own)."""
    base = os.environ if base is None else base
    folder = Path(folder)
    env = {**_kept(base), **given(folder), **_home(folder, base), **_network(base), MARK: str(folder)}
    if database:
        env.update({k: base[k] for k in DATABASE if k in base})
    return env


def enter(folder: Path | str | None = None, database: bool = False) -> Path:
    """Replace this process's environment with a throwaway one, so whatever it starts inherits that.
    Asked again, or in a process started from one, it changes nothing: what has been put there since was
    put there on purpose. Without a folder it makes one, gone when the process ends."""
    global _outside
    if os.environ.get(MARK):
        return Path(os.environ[MARK])
    mine = folder is None
    folder = Path(tempfile.mkdtemp(prefix="rouh-scratch-") if mine else folder)
    env = settings(folder, database=database)
    _outside = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    if mine:
        pid = os.getpid()
        atexit.register(lambda: os.getpid() == pid and shutil.rmtree(folder, ignore_errors=True))
    return folder
