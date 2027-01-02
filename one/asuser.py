"""Everything the program does as the user a run works as, in one small command.

The program runs as its own Linux user, ``one``, and never as root. A run in
the person's workspace works as the ``assistant`` user, who owns that copy of
the workspace and its GitHub key. Rouh's jobs on the server and its changes
to itself work as the ``rouh`` user, who may use sudo (D41). The one place
they meet is this file: the server's sudo rule lets ``one`` run exactly this
command as those two users, and nothing else.

    sudo -n -u assistant /usr/bin/python3 -I /srv/one/app/one/asuser.py <what> ...

What it can be asked to do:

    worktree-add     make a run's own checkout, on its own branch
    worktree-remove  take a finished run's checkout away
    write            write a file inside a run's checkout, from stdin
    drop             write a file dropped on a run's terminal into its own
                     folder, from stdin, under a name nothing else has
    seed-trust       tell the run's agent the checkout is trusted, so it
                     starts straight away and loads the run's hooks
    land             put a run's commits on main and push them, or push its
                     own branch for a pull request. On main it is land.sh that
                     does the replaying and the pushing: see the note on land()
    clone            make a space: one clone of a repository
    inspect          what a path on this server is: a folder, a bare repository
    link             make a space of a folder already on this server
    agent            start the run's agent, Claude Code or Codex, in its
                     checkout, with a clean
                     environment
    shell            start a login shell in a folder, for a person's run
    transcript       read the transcript the run's agent writes, and with
                     --follow go on reading it as it grows (the Read tab)

It prints one line of JSON for everything but ``agent`` and ``shell``, which
become the program they start, and ``transcript``, which prints the
transcript's own lines.

What each of these does is in a file of its own beside this one, loaded by
its path: ``asuser_checkout.py`` (status), ``asuser_worktrees.py``,
``asuser_landing.py``, ``asuser_spaces.py`` (clone, inspect, link, follow,
land-kept), ``asuser_files.py`` (write, drop, rmtree, sweep-scratch),
``asuser_secrets.py`` and ``asuser_transcript.py``, all on ``asuser_git.py``.
Here are the commands' arguments, and the start of an agent or a shell
(``agent_environment.py``, ``agent_trust.py``, ``agent_mcp.py``).

It uses only the standard library and runs on the server's system Python,
which is 3.10, so it does not depend on the program's own environment.
"""
from __future__ import annotations

import argparse
import contextlib  # noqa: F401 - this, pwd and shutil are read here by agent_environment.py
import os
import pwd  # noqa: F401
import shutil  # noqa: F401
import sys


# The sudo command also runs directly under python3 -I, without a package path.
if __package__:
    from . import agent_trust as _agent_trust
    from . import agent_mcp as _agent_mcp
    from . import agent_environment as _agent_environment
else:
    import importlib.util

    _trust_spec = importlib.util.spec_from_file_location(
        "one.agent_trust", os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_trust.py"))
    _agent_trust = importlib.util.module_from_spec(_trust_spec)
    _trust_spec.loader.exec_module(_agent_trust)
    _mcp_spec = importlib.util.spec_from_file_location(
        "one.agent_mcp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_mcp.py"))
    _agent_mcp = importlib.util.module_from_spec(_mcp_spec)
    _mcp_spec.loader.exec_module(_agent_mcp)
    _environment_spec = importlib.util.spec_from_file_location(
        "one.agent_environment", os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_environment.py"))
    _agent_environment = importlib.util.module_from_spec(_environment_spec)
    sys.modules["one.agent_environment"] = _agent_environment
    _environment_spec.loader.exec_module(_agent_environment)
    # The commands' own files, each after the ones it reads from. sys.modules knows each by its
    # whole name, so the next one and the imports below find it there without the package.
    for _name in ("sealed", "asuser_git", "asuser_checkout", "asuser_worktrees", "asuser_landing",
                  "asuser_spaces", "asuser_files", "asuser_transcript", "asuser_secrets"):
        _spec = importlib.util.spec_from_file_location(
            f"one.{_name}", os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{_name}.py"))
        sys.modules[_spec.name] = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(sys.modules[_spec.name])

from one.asuser_checkout import status
from one.asuser_files import drop, rmtree, sweep_scratch, write
from one.asuser_git import (  # noqa: F401 - read here by agent_*.py
    GUARD_BIN, OWN_BIN, PASSED_ON, SAFE_PATH, _clean_env, _home, _inside, _out)
from one.asuser_landing import land
from one.asuser_secrets import secrets_put, secrets_read, secrets_shred
from one.asuser_spaces import clone, follow, inspect, land_kept, link
from one.asuser_transcript import transcript
from one.asuser_worktrees import worktree_add, worktree_remove


MACHINE_MCP_SERVERS = _agent_mcp.MACHINE_MCP_SERVERS


def _mcp_servers(path: str) -> dict:
    return _agent_mcp._mcp_servers(path)


def _machine_mcp_servers() -> dict:
    return _agent_mcp._machine_mcp_servers(sys.modules[__name__])


def _pinned_browser(servers: dict) -> dict:
    return _agent_mcp._pinned_browser(servers)


def _check_playwright(servers: dict, env: dict, *, cwd: str) -> None:
    _agent_mcp.check_playwright(servers, env, cwd=cwd)


CODEX_PASSES_ON = _agent_mcp.CODEX_PASSES_ON


def _write_merged_mcp(cwd: str) -> str:
    return _agent_mcp._write_merged_mcp(cwd, sys.modules[__name__])


def seed_trust(args) -> int:
    """Answer the agent's first-run questions for this checkout before it starts."""
    if args.engine == "codex":
        return _seed_codex_trust(args)
    return _seed_claude_trust(args)


def _toml_str(text: str) -> str:
    return _agent_trust._toml_str(text)


def _codex_home() -> str:
    return _agent_trust._codex_home(sys.modules[__name__])


def _seed_codex_trust(args) -> int:
    return _agent_trust._seed_codex_trust(args, sys.modules[__name__])


def _claude_project_root(folder: str) -> str | None:
    return _agent_trust._claude_project_root(folder)


def _seed_claude_trust(args) -> int:
    return _agent_trust._seed_claude_trust(args, sys.modules[__name__])


# -- starting things -------------------------------------------------------------


def agent(args) -> int:
    return _agent_environment.agent(args, sys.modules[__name__])


API_KEY_VAR = _agent_environment.API_KEY_VAR

BROWSER_CONFIG_VAR = _agent_mcp.BROWSER_CONFIG_VAR


def _browser_config(cwd: str, port: int) -> str:
    return _agent_mcp._browser_config(cwd, port)


def _take_api_key(path: str, cwd: str) -> tuple[str, str]:
    return _agent_environment._take_api_key(path, cwd, sys.modules[__name__])


def _run_tmp(cwd: str) -> str:
    return _agent_environment._run_tmp(cwd, sys.modules[__name__])


def shell(args) -> int:
    return _agent_environment.shell(args, sys.modules[__name__])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="what", required=True)

    p = sub.add_parser("worktree-add")
    p.add_argument("--repo", required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--branch", required=True)
    p.add_argument("--base", default="origin/main")
    p.add_argument("--runs", required=True)
    p.add_argument("--fetch", action="store_true")
    p.set_defaults(fn=worktree_add)

    p = sub.add_parser("worktree-remove")
    p.add_argument("--repo", required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--branch", default="")
    p.add_argument("--runs", required=True)
    p.set_defaults(fn=worktree_remove)

    p = sub.add_parser("write")
    p.add_argument("--path", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--mode", default="600")
    p.set_defaults(fn=write)

    p = sub.add_parser("drop")
    p.add_argument("--path", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--mode", default="600")
    p.set_defaults(fn=drop)

    p = sub.add_parser("seed-trust")
    p.add_argument("--path", required=True)
    p.add_argument("--bypass", action="store_true")
    p.add_argument("--engine", default="claude")
    p.set_defaults(fn=seed_trust)

    p = sub.add_parser("follow")
    p.add_argument("--repo", required=True)
    p.add_argument("--target", default="main")
    p.set_defaults(fn=follow)

    p = sub.add_parser("land-kept")
    p.add_argument("--repo", required=True)
    p.add_argument("--branch", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--target", default="main")
    p.add_argument("--land-dir", default="")
    p.add_argument("--claude", default="")
    p.set_defaults(fn=land_kept)

    p = sub.add_parser("land")
    p.add_argument("--leave-uncommitted", action="store_true")
    p.add_argument("--push-branch", default="")
    p.add_argument("--path", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--target", default="main")
    p.add_argument("--leftover-message", default="Work left uncommitted when the run stopped")
    p.add_argument("--no-push", action="store_true")
    # Passed straight through to land.sh: which run this is, what it is called,
    # what its branch was made from, and where the lock and the records live.
    p.add_argument("--run", default="")
    p.add_argument("--repo", default="")
    p.add_argument("--title", default="")
    p.add_argument("--base", default="")
    p.add_argument("--land-dir", default="")
    p.add_argument("--claude", default="")
    # Straight to Rouh's merge pass on a collision: no run is left to hand it back to.
    p.add_argument("--merge", action="store_true")
    p.set_defaults(fn=land)

    p = sub.add_parser("status")
    p.add_argument("--path", required=True)
    p.add_argument("--target", default="main")
    p.add_argument("--also", default="")
    p.add_argument("--landed-head", default="")
    p.add_argument("--repo", default="")
    p.set_defaults(fn=status)

    p = sub.add_parser("clone")
    p.add_argument("--url", required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--root", required=True)
    p.set_defaults(fn=clone)

    p = sub.add_parser("inspect")
    p.add_argument("--path", required=True)
    p.set_defaults(fn=inspect)

    p = sub.add_parser("link")
    p.add_argument("--path", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--create", action="store_true")
    p.set_defaults(fn=link)

    p = sub.add_parser("rmtree")
    p.add_argument("--path", required=True)
    p.add_argument("--runs", required=True)
    p.set_defaults(fn=rmtree)

    p = sub.add_parser("sweep-scratch")
    p.add_argument("--root", required=True)
    p.add_argument("--older-than", type=float, required=True)
    p.set_defaults(fn=sweep_scratch)

    p = sub.add_parser("agent")
    p.add_argument("--cwd", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--term", default="xterm-256color")
    p.add_argument("--binary", default="claude")
    p.add_argument("--engine", default="claude")
    #: Only a Codex run needs this: its hooks read it out of the environment.
    p.add_argument("--hook-key", default="")
    #: Only a run of Codex billed to the OpenAI API key: the file its key is
    #: in, read and deleted before the run starts. Never the key itself.
    p.add_argument("--api-key-file", default="")
    #: Only a run Rouh fills the vault's card into (the nightly feature run,
    #: `rouh/nightly_feature.py`): the port its browser opens DevTools on.
    p.add_argument("--browser-port", type=int, default=0)
    #: The machine's hardware Rouh gave this run as it started (`one/hardware.py`): "gpu", or
    #: nothing, which locks the run out of the graphics card's device files.
    p.add_argument("--hardware", default="")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(fn=agent)

    p = sub.add_parser("shell")
    p.add_argument("--cwd", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--term", default="xterm-256color")
    p.add_argument("--hardware", default="")
    p.set_defaults(fn=shell)

    p = sub.add_parser("transcript")
    p.add_argument("--path", required=True)
    p.add_argument("--from", dest="start", type=int, default=0)
    p.add_argument("--follow", action="store_true")
    #: A run handed boxes: its ``.secrets`` folder, whose contents are redacted from every line.
    p.add_argument("--secrets", default="")
    p.set_defaults(fn=transcript)

    p = sub.add_parser("secrets-put")
    p.add_argument("--cwd", required=True)
    p.add_argument("--runs", required=True)
    p.set_defaults(fn=secrets_put)

    p = sub.add_parser("secrets-read")
    p.add_argument("--cwd", required=True)
    p.add_argument("--runs", required=True)
    p.set_defaults(fn=secrets_read)

    p = sub.add_parser("secrets-shred")
    p.add_argument("--cwd", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--scrub", action="append", default=[])
    p.set_defaults(fn=secrets_shred)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
