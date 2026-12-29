"""Background-task delegation for Rouh: hand a real job to Claude Code in tmux.

The voice assistant says "on it", calls :meth:`CrewManager.spawn`, and gets back a
``Crewmate``: one Claude Code session, running in its own tmux window, in its own git
worktree. The assistant does not watch it. Claude Code calls back over HTTP when the
job lands, and :meth:`CrewManager.handle_event` turns that call into a status change.

Everything is recorded in Rouh's database, so the server can restart and pick up
exactly where it was. tmux is the source of truth about who is still alive;
:meth:`CrewManager.reconcile` compares the two and never leaves a dead crewmate
sitting at ``running``.

The record is three tables - ``crewmates``, ``crew_events`` and
``crew_tree_events``, which are `rouh.models.Crewmate`, `CrewEvent` and
`CrewTreeEvent` - in PostgreSQL since 23 September 2026. Until then they were
SQLite tables this module made for itself, by default in a ``crew.sqlite3`` of
the workspace's own when nobody named a file; there is one database now and
every crew manager, on the server or in a check of somebody's own, writes to
whichever one Django is pointed at.

`CrewManager` is made of parts, a module each, all beside this one:

- `crew_model.py`       a crewmate, its statuses and the errors
- `crew_profiles.py`    the modes and the worker profiles
- `crew_tmux.py`        tmux, and each crewmate's own tmux directory
- `crew_spawning.py`    starting a job, and the command it runs
- `crew_settings.py`    its brief, its hooks and its MCP servers
- `crew_landing.py`     its checkout: made, read, landed, removed
- `crew_screen.py`      its screen and its log
- `crew_endings.py`     the launcher (`crew_launch.py`), and what a dead job died of
- `crew_states.py`      its hooks, and how its status moves
- `crew_tree.py`        the telemetry the work tree is drawn from
- `crew_rows.py`        every write of its rows
- `crew_forgetting.py`  archiving, stopping, tidying and forgetting it

What is left here is the manager itself: how it is made, its sweep, reading its rows, sending text to a
worker, and marking a new checkout trusted.


Verification notes (this matters, so it is written down)
--------------------------------------------------------

Everything below was checked on this machine on 2026-09-08 against Claude Code
**2.1.263** (native build, commit 37ae3f38d765) and **tmux 3.7c**. Nothing here is
recalled or guessed.

**The hooks JSON shape is verified.** Three independent sources agree:

1. The shipped ``claude`` binary carries the settings schema. Its own text names the
   five hook types (``command``, ``prompt``, ``agent``, ``http``, ``mcp_tool``) and,
   for the HTTP one, describes ``url`` as "URL to POST the hook input JSON to" and
   ``timeout`` as "Timeout in seconds for this specific request".
2. ``claude doctor`` validates settings files found in the current directory and
   names the file and the offending key. Feeding it a bad event name printed the
   full list of 33 valid hook events; feeding it a bad type printed the five valid
   types. The exact config this module writes passes it with no complaint. That
   check is available at runtime as :meth:`CrewManager.verify_hooks`, and the test
   suite runs it, so a future Claude Code release that changes the schema fails a
   test instead of silently never firing.
3. The user's own working ``~/.claude/settings.json`` uses the same shape for
   ``Stop`` and ``Notification`` and demonstrably fires.

The shape is::

    {"hooks": {"<EventName>": [{"matcher": "...", "hooks": [<entry>, ...]}]}}

``matcher`` is optional and is left out here. For ``Stop`` it is ignored; for
``Notification`` it would filter on the notification subtype (``permission_prompt``,
``idle_prompt``, ``agent_needs_input`` and eleven others), and we want all of them.

**The callback uses the ``http`` hook type, not curl.** Claude Code POSTs the hook
input JSON itself. No shell, no quoting, no dependency on curl being installed. The
crewmate id travels in the query string, which this module controls end to end, so
the POST body can stay exactly what Claude Code sends. Set ``hook_transport="command"``
to fall back to curl (also argv-only, no shell) for an older Claude Code.

This was watched working, not merely validated. A settings file of exactly this shape
was written into a directory, a throwaway HTTP server was put on a local port, and
Claude Code POSTed to it, with the query string intact::

    POST /internal/crew-event?crew=probe123&kind=session_end
    {"session_id": "...", "transcript_path": "...", "cwd": "...",
     "prompt_id": "...", "hook_event_name": "SessionEnd", "reason": "..."}

So the body carries ``hook_event_name``, ``session_id``, ``cwd``, ``prompt_id`` and
``transcript_path``, and the id and kind arrive from the URL. That is the merge
:meth:`CrewManager.handle_event` expects.

**The one thing that would make a crewmate hang for ever: workspace trust.** A
brand-new git worktree is a directory Claude Code has never seen. Interactive Claude
Code stops dead in a new directory and asks::

    Accessing workspace: /private/tmp/...
    Quick safety check: Is this a project you created or one you trust?
      > No, exit
        Yes, I trust this folder

Nobody is watching a crewmate, so that dialog is a deadlock: no work, no hooks, no
callback, for ever. This was reproduced by launching interactive Claude Code in a
fresh directory in tmux and reading the pane. Separately, Claude Code's own error
message says untrusted workspaces also get their hooks thrown away:

    Ignoring N hooks entries from .claude/ settings: this workspace has not been
    trusted. Run Claude Code interactively here once and accept the trust dialog, or
    set projects[<path>].hasTrustDialogAccepted: true in ~/.claude.json.

So this module writes that key for each new worktree before it launches anything
(``seed_trust=True``, on by default), and for the repository the worktree was made
from, which is where Claude Code 2.1.274 files it (``_claude_project_root``). That is the same thing Claude Code's own cloud
runner does. With it, the same directory went straight to the prompt. Turn it off and
crewmates hang on the dialog, which is why it is on.

(Note for anyone testing this: ``claude -p`` skips the trust dialog, so hooks fire in
an untrusted directory in print mode. That is not the case that matters here.
Crewmates run interactive Claude Code on a real terminal, which is the gated one.)

**Mode flags are verified.** ``claude --permission-mode`` accepts, per its own error
message, ``acceptEdits``, ``auto``, ``bypassPermissions``, ``manual``, ``dontAsk``,
``plan``. Inside the binary, ``manual`` is an alias: ``e === "manual" ? "default" : e``.
The in-product help describes the modes as:

* ``default`` (reached by ``manual``) - ask before every edit
* ``acceptEdits`` - edit freely, ask for commands
* ``plan`` - research and propose, never touch files
* ``auto`` - Claude decides what is safe
* ``bypassPermissions`` - skip everything

**The model and the effort are asked for, not assumed.** ``claude --model`` and
``claude --effort <level>`` are which model a crewmate is and how hard it thinks, and
since 27 September 2026 both are the organisation's default pair, asked for at every
start (`rouh/modeldefaults.py`, the ``defaults`` the manager is handed). Before 19
September 2026
nothing passed it and every worker took Claude Code's own default, which is why every
node in the work tree read ``effort high`` however the deployment was configured. Like
``--name`` it is only passed to a build whose ``--help`` mentions it: an older binary
handed a flag it does not know prints one line, exits 1, and the job looks like a
worker that failed with no output.

**Deny rules live in the settings file, not on the command line.** ``--disallowed-tools``
is documented as "comma or space-separated", and every useful rule contains a space
(``Bash(git push:*)``), so passing it there risks being split into nonsense. The
``permissions.deny`` array in the settings file cannot be split. It is passed on the
command line as well, purely as a second line of defence.

**Honesty about what a mode guarantees.** ``auto`` and ``self`` are each a
permission mode, a set of deny rules and an instruction block. A determined model
could reach a shell another way. The hard boundary is the one that does not depend on
the model behaving: the crewmate works in its own git worktree on its own branch, so
it cannot touch your checkout or the default branch by accident.


tmux facts this module depends on, all measured
-----------------------------------------------

* ``tmux new-window`` with several arguments executes them directly, with no shell.
  A window launched with the argument ``hi there; rm -rf /`` printed that text.
* Window ids (``@4``) are unique while the server lives, but restart at ``@0`` when
  the server dies. So the crewmate id goes in the **window name**, and the name is
  what reconciliation matches on. The id is only a fast path.
* By default a window vanishes when its command exits. ``remain-on-exit on`` keeps it
  with ``pane_dead=1`` and the exit code in ``pane_dead_status``, so the final screen
  can still be read. It is set right after the window is created; if that loses a
  race against an instant crash, the window is simply gone and reconciliation calls
  it ``lost``, which is the right answer anyway.
* ``send-keys -l`` submits on every newline. Multi-line input goes through
  ``load-buffer`` on stdin then ``paste-buffer -p``, which wraps it in bracketed-paste
  markers, so the text arrives as one paste and Enter is sent separately.
"""

from __future__ import annotations

# Run as ``python -m rouh.crew``, this is a command of its own and nothing has
# set Django up yet: the crew's rows are Django's, so it is set up here, before
# anything below can reach for them. Imported by the server, or by anything
# else, this line is not reached, and it never is inside the server, where
# Django is already set up.
#
# The crew's coroutines read and write their rows inline, under a lock, the way
# they always did: the rows are tiny and the database is on this machine. The
# server allows that for the whole process, and so does this command, which
# runs the same coroutines.
if __name__ == "__main__":  # pragma: no cover - the hand check at the bottom
    import os as _os

    _os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    from rouh.project import setup as _setup_django

    _setup_django()

import asyncio
import contextlib
import json
import logging
import os
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .crew_endings import Endings
from .crew_forgetting import Forgetting
from .crew_landing import Checkouts
from .crew_model import STATUSES, TERMINAL_STATUSES, CrewError, Crewmate, TmuxError, UnknownCrewmate
from .crew_profiles import MODES, ModeSpec, WorkerProfile, describe_modes
from .crew_profiles import _running_as_root, mode_now  # noqa: F401 - read from here by other modules
from .crew_rows import RowWriter
from .crew_screen import ScreenReader
from .crew_screen import closing_line  # noqa: F401 - read from here by other modules
from .crew_settings import MACHINE_MCP_SERVERS, BriefAndSettings, _read_mcp_servers
from .crew_spawning import Spawning
from .crew_states import TELEMETRY_KINDS, TREE_KINDS, StateChanges, is_late_news, normalise_kind
from .crew_tmux import Tmux, TmuxWorlds
from .crew_tmux import _run  # noqa: F401 - read from here by other modules
from .crew_tree import WorkTreeEvents

__all__ = [
    "CrewManager",
    "Crewmate",
    "CrewError",
    "UnknownCrewmate",
    "TmuxError",
    "MODES",
    "ModeSpec",
    "WorkerProfile",
    "STATUSES",
    "TERMINAL_STATUSES",
    "DEFAULT_CALLBACK_URL",
    "TELEMETRY_KINDS",
    "TREE_KINDS",
    "normalise_kind",
    "is_late_news",
]

LOG = logging.getLogger("rouh.crew")

DEFAULT_CALLBACK_URL = "http://127.0.0.1:8021/internal/crew-event"
DEFAULT_SESSION = "rouh"
DEFAULT_WORKSPACE = Path(os.environ.get("ROUH_CREW_HOME", "~/.rouh/crew")).expanduser()


def _claude_project_root(folder: Path) -> Path | None:
    """The folder Claude Code files ``folder``'s trust under, or None outside git.

    Claude Code keys its per-project config, which holds the answer to the
    trust dialog and the MCP servers approved with it, on the repository a
    folder belongs to rather than on the folder: the git root above it, and
    for a git worktree the repository the worktree was made from. So a
    crewmate's worktree at ``crew/worktrees/<id>`` is filed under the checkout
    it came from, ``/var/www/rouh/app`` on the server.

    This reads the worktree's ``.git`` file the way the binary does, and
    checks the same things it checks, so a folder it would not follow to a
    repository is answered with its own git root, as the binary answers it.
    Read out of Claude Code 2.1.274 on 24 September 2026.
    """
    root = None
    for here in (folder, *folder.parents):
        if (here / ".git").exists() or (here / ".git").is_symlink():
            root = here
            break
    if root is None or (root / ".git").is_symlink():
        return None
    try:
        line = (root / ".git").read_text(encoding="utf-8").strip()
    except OSError:
        # A directory: an ordinary checkout, filed under its own root.
        return root
    if not line.startswith("gitdir:"):
        return root
    try:
        gitdir = Path(os.path.normpath(root / line[len("gitdir:"):].strip()))
        common = Path(os.path.normpath(
            gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()))
        back = Path(os.path.normpath(
            gitdir / (gitdir / "gitdir").read_text(encoding="utf-8").strip()))
    except OSError:
        return root
    if gitdir.parent != common / "worktrees":
        return root
    if os.path.realpath(back) != os.path.realpath(root / ".git"):
        return root
    return common.parent if common.name == ".git" else common


def _prepare_trust_document(config: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Prepare the in-memory projects and onboarding fields before settings are seeded."""
    projects = config.setdefault("projects", {})
    changed = False

    # The trust dialog is not the only blocking first-run prompt, and the
    # others are worse because they appear only on a machine where nobody
    # has ever run Claude Code interactively - which is exactly what a
    # server is. Two were found by watching a worker sit for ever:
    #
    #   "Choose the text style that looks best with your terminal"
    #   "Do you want to use this API key?"
    #
    # Neither prints an error. The window stays open, the job never
    # starts, and the only symptom is a task that is running and doing
    # nothing. Answer them in the config before launching anything.
    if not config.get("hasCompletedOnboarding"):
        config["hasCompletedOnboarding"] = True
        changed = True
    return projects, changed


def _update_trust_theme(config: dict[str, Any]) -> bool:
    """Set the in-memory theme after the dangerous-mode settings have been seeded."""
    changed = False
    if not config.get("theme"):
        config["theme"] = "dark"
        changed = True
    return changed


def _update_trust_access(config: dict[str, Any], projects: dict[str, Any],
                         paths: set[str], offered: Sequence[str], key: str,
                         uses_key: bool) -> bool:
    """Merge key approval and project trust into the in-memory document."""
    changed = False
    if key and uses_key:
        # Claude Code records the decision against the last 20 characters
        # of the key, never the whole thing.
        tail = key[-20:]
        responses = config.setdefault("customApiKeyResponses", {})
        approved = responses.setdefault("approved", [])
        responses.setdefault("rejected", [])
        if tail not in approved:
            approved.append(tail)
            changed = True
    for path in paths:
        entry = projects.get(path)
        base = entry if isinstance(entry, dict) else {}
        # A path already trusted used to be skipped outright here, and
        # that quietly cost every job its browser. The servers are
        # approved further down this loop, so a checkout that was
        # trusted before it had an .mcp.json - or before this seeded
        # one - never got them, and no later run could fix it because
        # the path stayed trusted. Measured on this server on 21
        # September 2026: of 251 project paths in one user's
        # ~/.claude.json, 22 had a server approved, and the rouh
        # user's 59 had none at all. So the entry is brought up to
        # date every time, and only written back if something changed.
        already = (base.get("hasTrustDialogAccepted") is True)
        projects[path] = {
            "allowedTools": [],
            "mcpContextUris": [],
            "mcpServers": {},
            "enabledMcpjsonServers": [],
            "disabledMcpjsonServers": [],
            "hasClaudeMdExternalIncludesApproved": False,
            "hasClaudeMdExternalIncludesWarningShown": False,
            **base,
            "hasTrustDialogAccepted": True,
        }
        if offered:
            # A server committed to the repository is the repository
            # asking for it, so it is allowed rather than refused, and
            # taken off any refused list a older seeding left behind.
            before = (sorted(base.get("enabledMcpjsonServers") or []),
                      sorted(base.get("disabledMcpjsonServers") or []))
            projects[path]["enabledMcpjsonServers"] = sorted(
                set(projects[path].get("enabledMcpjsonServers") or []) | set(offered)
            )
            projects[path]["disabledMcpjsonServers"] = sorted(
                set(projects[path].get("disabledMcpjsonServers") or []) - set(offered)
            )
            after = (projects[path]["enabledMcpjsonServers"],
                     projects[path]["disabledMcpjsonServers"])
            if before != after:
                already = False
        if not already:
            changed = True
    return changed


# --------------------------------------------------------------------------------------
# The manager
# --------------------------------------------------------------------------------------


class CrewManager(Spawning, BriefAndSettings, Checkouts, TmuxWorlds, ScreenReader, Endings, StateChanges,
                  WorkTreeEvents, RowWriter, Forgetting):
    """Spawn Claude Code crewmates in tmux, and know what became of them.

    Every public method is a coroutine, because the caller is FastAPI. Subprocess work
    (tmux, git, claude) runs through ``asyncio.create_subprocess_exec`` and never
    blocks the event loop. Database work is done inline under a lock: the rows are
    tiny, the database is on this machine, and the writes take a fraction of a
    millisecond.

    Nothing here polls a terminal. Claude Code POSTs to ``callback_url`` when it stops
    or wants a human, and the web layer passes that straight to :meth:`handle_event`.
    :meth:`start_reconciler` adds a slow sweep as a backstop, for the cases a callback
    cannot cover: the process was killed, the machine rebooted, tmux was restarted.
    """

    def __init__(
        self,
        *,
        workspace: str | os.PathLike[str] | None = None,
        db_path: str | os.PathLike[str] | None = None,
        session: str = DEFAULT_SESSION,
        socket: str | None = None,
        callback_url: str | None = None,
        launcher: Sequence[str] | Callable[..., Sequence[str]] | None = None,
        hook_transport: str = "http",
        hook_timeout: int = 10,
        default_env: Mapping[str, str] | None = None,
        effort: str | None = None,
        defaults: Callable[[], Any] | None = None,
        instructions: Callable[[str, str], str] | None = None,
        run_as: str | None = None,
        run_home: str | None = None,
        seed_trust: bool = True,
        claude_config_path: str | os.PathLike[str] | None = None,
        tmux_binary: str = "tmux",
        git_binary: str = "git",
        land_dir: str | None = None,
        land_script: str | None = None,
        configure_logging: bool = True,
    ) -> None:
        if hook_transport not in ("http", "command"):
            raise ValueError("hook_transport must be 'http' or 'command'")

        self.workspace = Path(workspace).expanduser() if workspace else DEFAULT_WORKSPACE
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.worktrees_dir = self.workspace / "worktrees"
        self.scratch_dir = self.workspace / "scratch"
        self.worktrees_dir.mkdir(exist_ok=True)
        self.scratch_dir.mkdir(exist_ok=True)
        #: One directory per crewmate, holding the tmux server that crewmate
        #: starts if it ever runs tmux itself. See `worker_tmux_dir`.
        self.tmux_dirs = self.workspace / "tmux"
        self.tmux_dirs.mkdir(exist_ok=True)

        self.session = session
        self.callback_url = (
            callback_url
            or os.environ.get("ROUH_CREW_CALLBACK")
            or DEFAULT_CALLBACK_URL
        )
        self.hook_transport = hook_transport
        self.hook_timeout = hook_timeout
        self.default_env = dict(default_env or {})
        #: How hard every crewmate thinks, passed as `claude --effort`, when
        #: nothing hands the manager `defaults`. Blank leaves the flag off and
        #: Claude Code picks, which is what happened before 19 September 2026.
        self.effort = (effort or "").strip() or None
        #: Which model a crewmate is and how hard it thinks, asked for at every
        #: start: the organisation's default pair, something with `model` and
        #: `effort` (`rouh/modeldefaults.py`). None names no model and thinks
        #: at `effort`.
        self.defaults = defaults
        #: The agent instructions a worker starts with, asked for at every start
        #: with the job's id and the task in play (`rouh/agent_instructions.py`).
        #: None gives none, which is what every worker had before 15 October 2026.
        self.instructions = instructions
        self.run_as = (run_as or "").strip() or None
        self.run_home = (run_home or "").strip() or None
        self._flags_cache: set[str] | None = None
        self.seed_trust = seed_trust
        #: Whether the caller named the config file, rather than it being the
        #: worker user's own, in `run_home`.
        self._claude_config_given = bool(claude_config_path)
        self.claude_config_path = (
            Path(claude_config_path).expanduser()
            if claude_config_path
            # Trust and the answered first-run questions have to be written
            # where the process that reads them will look, which is the worker
            # user's home, not this one's.
            else (Path(self.run_home) / ".claude.json") if self.run_home
            else Path("~/.claude.json").expanduser()
        )
        self.git_binary = git_binary
        #: Where ``land.sh`` keeps its lock and its conflict records, and which
        #: copy of the script to run. Both blank on a real server, where the
        #: defaults are right: the directory two users share and the copy beside
        #: this package. A test points them somewhere of its own.
        self.land_dir = (land_dir or "").strip()
        self.land_script = (land_script or "").strip()
        self.tmux = Tmux(socket=socket, binary=tmux_binary)
        self._launcher = launcher or ("claude",)

        if configure_logging:
            _ensure_stdout_logging()

        # The rows are Django's, in whichever database it is pointed at, and
        # the schema is its migrations'. `db_path` named a SQLite file until
        # 23 September 2026; it is still accepted, so a caller written before
        # then needs no change, and it is not used.
        del db_path
        self._db_lock = threading.Lock()

        self._reconciler: asyncio.Task[None] | None = None
        self._listeners: list[Callable[[Crewmate, str, Mapping[str, Any]], Any]] = []
        #: Called with no arguments whenever something the work tree is built
        #: from changes: a crewmate row written, or a telemetry hook stored.
        self._tree_listeners: list[Callable[[], Any]] = []
        self._tree_pruned_at = 0.0
        self.profiles: dict[str, WorkerProfile] = {}
        #: What each new worktree was made from, kept from the moment it is made
        #: until the row is written. ``land.sh`` needs it to tell a job that
        #: committed nothing from a job whose commits are already on main, and
        #: those two used to be reported as the same thing.
        self._base_shas: dict[str, str] = {}
        #: Per worker, the agent that made each `Agent` tool call not yet
        #: claimed by a sub-agent announcing itself, oldest first. Blank means
        #: the worker itself made it. See `_register_subagent`.
        self._pending_agents: dict[str, list[str]] = {}

        LOG.info(
            "crew manager ready: workspace=%s session=%s callback=%s transport=%s",
            self.workspace, self.session, self.callback_url, self.hook_transport,
        )

    # -- lifecycle ---------------------------------------------------------------

    async def start(self, interval: float = 30.0) -> list["Crewmate"]:
        """Come up: reconcile once against tmux, then run the backstop sweep.

        Call this from the web layer's startup. The first reconcile is what makes a
        restart safe: crewmates recorded as running whose windows died while this
        process was down are marked lost immediately, rather than at the first sweep.
        """
        corrected = await self.reconcile()
        if corrected:
            LOG.info("startup found %d crewmate(s) that had died while we were away",
                     len(corrected))
        # A box handed to a job that ended while Rouh was away is still in its folder.
        for mate in self._select_all():
            if not mate.alive and (mate.meta or {}).get("boxes"):
                await asyncio.to_thread(self._shred_boxes, mate)
        await self.start_reconciler(interval)
        return corrected

    async def stop(self) -> None:
        """Shut down cleanly. The crewmates keep running in tmux; only we go away."""
        await self.aclose()

    async def start_reconciler(self, interval: float = 30.0) -> None:
        """Start the backstop sweep. Not the primary mechanism, just the safety net."""
        if self._reconciler and not self._reconciler.done():
            return
        self._reconciler = asyncio.create_task(self._reconcile_loop(interval))
        LOG.info("reconciliation sweep every %.0fs", interval)

    async def aclose(self) -> None:
        if self._reconciler:
            self._reconciler.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reconciler
            self._reconciler = None
        # Nothing to close: the database connection is Django's, one per
        # thread, and outlives any one crew manager.

    async def _reconcile_loop(self, interval: float) -> None:
        while True:
            try:
                await asyncio.sleep(interval)
                changed = await self.reconcile()
                if changed:
                    LOG.info("sweep corrected %d crewmate(s)", len(changed))
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - a sweep must never kill the app
                LOG.exception("reconciliation sweep failed; continuing")

    def on_change(self, callback: Callable[[Crewmate, str, Mapping[str, Any]], Any]) -> None:
        """Register something to call when a crewmate changes status.

        The voice layer uses this to say "that landed" without asking. Called as
        ``callback(crewmate, kind, payload)``; a coroutine is scheduled, a plain
        function is called inline. Failures are logged, never raised.
        """
        self._listeners.append(callback)

    def on_tree_change(self, callback: Callable[[], Any]) -> None:
        """Register something to call, with no arguments, when the work tree changes.

        Every write the tree is built from calls it: a crewmate created, its status
        or anything else about it updated, a telemetry hook stored. The web layer
        uses it to push the tree to the page at once, so a job started, stopped,
        finished or found dead shows on the orb in the time it takes to send a
        message. Called inline, so it must be cheap; failures are logged, never
        raised.
        """
        self._tree_listeners.append(callback)

    def _tree_changed(self) -> None:
        for listener in list(self._tree_listeners):
            try:
                listener()
            except Exception:  # pragma: no cover - a listener must not break a write
                LOG.exception("work tree listener failed")

    # -- worker profiles ---------------------------------------------------------

    def add_profile(self, profile: WorkerProfile) -> None:
        """Make a named profile available to ``spawn(profile=...)``."""
        self.profiles[profile.name] = profile
        if profile.worktrees_dir is not None:
            Path(profile.worktrees_dir).mkdir(parents=True, exist_ok=True)

    # -- trust ---------------------------------------------------------------------

    def _seed_workspace_trust(self, workdir: Path, prof: WorkerProfile | None = None,
                              *, bypass: bool = True) -> None:
        """Mark the new worktree trusted, or the hooks are read and thrown away.

        Claude Code refuses to load hooks from a workspace nobody has trusted, and says
        so on stderr where nothing will see it. Its own message names this exact fix,
        and its cloud runner does the same thing. Both the given path and its resolved
        path are seeded, because /tmp is a symlink on macOS.

        A profile with its own home has its own config file, and that file must end
        up belonging to the profile's user, or Claude Code cannot write to it.
        """
        paths = {str(workdir), str(workdir.resolve())}
        # The worktree alone is not enough. Claude Code files trust under the
        # repository a worktree was made from (`_claude_project_root`), and
        # when the checkout's .claude/settings.json pre-approves a tool it
        # asks again, on the same screen, unless that repository is trusted:
        #
        #   This folder pre-approves 1 tool permission in .claude/settings.json:
        #     mcp__playwright
        #   > No, continue without these permissions
        #     Yes, I trust this folder
        #
        # This repository has pre-approved mcp__playwright since 20 September
        # 2026, so a worker in a worktree of it stopped there, and on 24
        # September two had sat on it for an hour. Trusting the repository is
        # what pressing Yes on that screen writes.
        if (repository := _claude_project_root(workdir)) is not None:
            paths |= {str(repository), str(repository.resolve())}
        # A job nobody watches cannot answer "use this MCP server?", which a
        # checkout's own .mcp.json raises before anything else, and the only
        # answer safe to give unseen is no: an .mcp.json can start any program.
        # The first research job sat at exactly that question.
        #
        # Both sources are approved: what the checkout committed, and what this
        # machine gives every run. The machine's own are handed over with
        # --mcp-config and need no approval, but a repository that later commits
        # the same name to its own .mcp.json would raise the question again, and
        # the answer is already known. `if prof` used to guard this, which left
        # the ordinary worker - the one with no profile at all - with no browser.
        offered = sorted(set(self._project_mcp_servers(workdir))
                         | set(_read_mcp_servers(MACHINE_MCP_SERVERS)))
        config_path = (Path(prof.run_home) / ".claude.json"
                       if prof and prof.run_home else self.claude_config_path)
        # Whoever the worker runs as, profile or not. It was the profile's user
        # alone, so the ordinary worker's own config file was rewritten as root
        # on every start and left root's (found on 24 September 2026, with
        # /var/www/rouh/home/.claude.json owned by root). Only when that file is
        # in the worker's own home: with none named it is this process's.
        owner = (prof.run_as if prof
                 else (self.run_as if self.run_home and not self._claude_config_given
                       else None))
        uses_key = not (prof and "ANTHROPIC_API_KEY" in prof.unset_env)
        try:
            config: dict[str, Any] = {}
            if config_path.exists():
                config = json.loads(config_path.read_text(encoding="utf-8"))
            projects, changed = _prepare_trust_document(config)
            # Bypass Permissions mode has its own one-time acceptance screen,
            # separate from the trust dialog and from onboarding. It is the
            # fourth first-run gate, and like the others it waits for ever.
            # It does NOT live in this file: `bypassPermissionsModeAccepted`
            # here is a legacy key the binary migrates away, and the value it
            # actually reads is `skipDangerousModePermissionPrompt` in the
            # user's settings.json. Writing the old key looks like it works and
            # changes nothing, which is how an hour goes missing.
            # Only for a job that will actually run with the checks off. A
            # profile's user is never given the acceptance ahead of time for a
            # mode it is not being started in.
            if prof is None or bypass:
                self._seed_dangerous_mode(config_path, owner)
            if _update_trust_theme(config):
                changed = True
            key = (self.default_env or {}).get("ANTHROPIC_API_KEY") or os.environ.get(
                "ANTHROPIC_API_KEY", ""
            )
            if _update_trust_access(config, projects, paths, offered, key, uses_key):
                changed = True
            if not changed:
                return
            config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = config_path.with_suffix(".rouh-tmp")
            tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
            os.replace(tmp, config_path)
            if owner:
                with contextlib.suppress(Exception):
                    shutil.chown(config_path, user=owner, group=owner)
            LOG.info("seeded workspace trust for %s", ", ".join(sorted(paths)))
        except Exception:
            LOG.exception(
                "could not seed workspace trust in %s. Claude Code will ignore the hooks "
                "in this worktree and the crewmate will never call back. Fix by running "
                "claude once in %s and accepting the trust dialog.",
                config_path, workdir,
            )

    # -- reading state -----------------------------------------------------------

    async def status(self, id: str | None = None) -> Crewmate | list[Crewmate]:
        """One crewmate or all of them, reconciled against what tmux really reports.

        A crewmate whose window has gone is marked ``lost`` here rather than being left
        at ``running`` for ever.
        """
        await self.reconcile()
        if id is None:
            return self._select_all()
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        return mate

    def get(self, id: str) -> Crewmate | None:
        """Read one crewmate straight from the database, with no tmux round trip."""
        from .models import Crewmate as Row

        with self._db_lock:
            row = Row.objects.filter(id=str(id)).values().first()
        return Crewmate.from_row(row) if row else None

    def find_by_workdir(self, workdir: str | os.PathLike[str]) -> Crewmate | None:
        """Find a crewmate by the directory it works in.

        Used to recover the crewmate from a hook payload when the query string carrying
        the id did not survive the web layer. Paths are compared resolved, because macOS
        reports /private/tmp where the caller said /tmp.
        """
        from .models import Crewmate as Row

        wanted = str(workdir)
        with self._db_lock:
            row = Row.objects.filter(workdir=wanted).values().first()
        if row:
            return Crewmate.from_row(row)

        try:
            resolved = Path(wanted).resolve()
        except (OSError, ValueError):
            return None
        for mate in self._select_all():
            try:
                if Path(mate.workdir).resolve() == resolved:
                    return mate
            except (OSError, ValueError):
                continue
        return None

    def restarts(self) -> dict[str, str]:
        """Every job that died, by id, with the id it was started again as, or "".

        One query for the whole task list, which asks on every rebuild.
        """
        from .models import Crewmate as Row

        with self._db_lock:
            rows = list(Row.objects.filter(status="lost").values("id", "meta"))
        out: dict[str, str] = {}
        for row in rows:
            try:
                meta = json.loads(row["meta"] or "{}")
            except ValueError:
                meta = {}
            out[str(row["id"])] = str((meta or {}).get("restarted_as") or "")
        return out

    def _select_all(self) -> list[Crewmate]:
        from .models import Crewmate as Row

        with self._db_lock:
            rows = list(Row.objects.order_by("-created_at").values())
        return [Crewmate.from_row(row) for row in rows]

    async def list_windows(self, all_sessions: bool = True) -> list[dict[str, Any]]:
        """Raw tmux truth, used for reconciliation and useful on its own when debugging."""
        return await self.tmux.list_windows(None if all_sessions else self.session)

    def events(self, id: str, limit: int = 50) -> list[dict[str, Any]]:
        """The event log for one crewmate, newest last."""
        from .models import CrewEvent

        with self._db_lock:
            rows = list(CrewEvent.objects.filter(crew_id=str(id)).order_by("-seq")
                        .values()[:int(limit)])
        out = []
        for row in reversed(rows):
            item = dict(row)
            item["payload"] = json.loads(item["payload"] or "{}")
            out.append(item)
        return out

    # -- acting on a crewmate ----------------------------------------------------

    async def send(self, id: str, text: str) -> Crewmate:
        """Type more input into a live crewmate and press Enter.

        The text goes through a tmux paste buffer over stdin, so it never reaches a
        shell and a multi-line message arrives as one paste instead of submitting on
        every newline.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        target = await self._require_target(mate)

        await self.tmux.paste(target, text, buffer_name=f"rouh-{mate.id}")
        submitted = await self.tmux.send_enter(target)
        if not submitted:
            LOG.warning(
                "%s: the text was typed but the prompt did not clear; it may be unsent",
                mate.id,
            )

        if mate.status in ("done", "waiting", "starting"):
            self._set_status(mate, "running", clear_finished=True)
        self._log_event(mate.id, "sent", mate.status,
                        {"chars": len(text), "submitted": submitted})
        LOG.info("sent %d chars to %s (submitted=%s)", len(text), mate.id, submitted)
        return mate

    async def answer(self, id: str, choice: str) -> Crewmate:
        """Answer a question the crewmate is showing.

        A number picks that option. Anything else is typed in as text. Both end
        with Enter, which is what the prompt is waiting for.
        """
        return await self.send(id, str(choice).strip())


# --------------------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------------------


def _ensure_stdout_logging(level: int = logging.INFO) -> None:
    """Send this module's log to stdout, once, without touching the root logger."""
    if any(getattr(h, "_rouh_crew", False) for h in LOG.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s rouh.crew %(message)s",
                          datefmt="%H:%M:%S")
    )
    handler._rouh_crew = True  # type: ignore[attr-defined]
    LOG.addHandler(handler)
    LOG.setLevel(level)
    LOG.propagate = False


if __name__ == "__main__":  # pragma: no cover - a hand check, not part of the suite
    async def _main() -> None:
        manager = CrewManager()
        mates = await manager.status()
        assert isinstance(mates, list)
        print(f"{len(mates)} crewmate(s) on record")
        for mate in mates:
            print(f"  {mate.id}  {mate.status:<8} {mate.mode:<11} {mate.title}")
        print()
        print(describe_modes())
        await manager.aclose()

    asyncio.run(_main())
