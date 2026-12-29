"""tmux: the window every crewmate lives in, and the tmux world each has of its own.

`Tmux` is a thin wrapper around the command line, and `_run` starts every command the crew starts, tmux, git and
``claude doctor`` alike. `TmuxWorlds` is one of the parts `CrewManager` (`rouh/crew.py`) is made of: the shared session
the windows open in, finding a job's own window again by its name, and the private directory that keeps a crewmate that
runs tmux itself away from everybody else's. What was measured about tmux is written at the top of `rouh/crew.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import shlex
import shutil
import tempfile
from pathlib import Path
from typing import Any, Sequence

from .crew_model import CrewError, Crewmate, TmuxError

LOG = logging.getLogger("rouh.crew")

KEEPALIVE_WINDOW = "rouh-keepalive"


async def _run(
    argv: Sequence[str],
    *,
    cwd: str | os.PathLike[str] | None = None,
    stdin_data: bytes | None = None,
    timeout: float = 30.0,
) -> tuple[int, str, str]:
    """Run a command as an argument list. Never a shell, never an interpolated string.

    Output is captured to temporary files rather than pipes, and that is not a
    style choice.

    `tmux new-session` starts a long-lived server process that inherits whatever
    file descriptors it was handed. Given a pipe, the server holds the write end
    open for as long as it lives, which is for ever. Reading that pipe until
    end-of-file therefore never returns, so the command appears to hang even
    though the session was created within milliseconds. Measured inside the
    running app: 0.01s to run `tmux -V`, 12s and a timeout to run
    `tmux new-session`, and 0.02s for the identical call writing to a file.

    It only shows up in a long-lived process, which is why it survived every
    test from a shell and only appeared once the assistant tried to start a job.
    A file needs no end-of-file, so waiting on the process alone is enough.
    """
    with tempfile.TemporaryFile() as out_fh, tempfile.TemporaryFile() as err_fh:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd) if cwd is not None else None,
            stdin=asyncio.subprocess.PIPE if stdin_data is not None else asyncio.subprocess.DEVNULL,
            stdout=out_fh,
            stderr=err_fh,
        )
        try:
            if stdin_data is not None and proc.stdin is not None:
                proc.stdin.write(stdin_data)
                with contextlib.suppress(Exception):
                    await proc.stdin.drain()
                proc.stdin.close()
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
            raise CrewError(f"timed out after {timeout}s: {shlex.join(list(argv))}") from None
        out_fh.seek(0)
        err_fh.seek(0)
        return (
            proc.returncode or 0,
            out_fh.read().decode("utf-8", "replace"),
            err_fh.read().decode("utf-8", "replace"),
        )


# --------------------------------------------------------------------------------------
# tmux
# --------------------------------------------------------------------------------------


def _last_prompt_line(screen: str) -> str:
    """The text sitting on the input line, if there is one.

    Claude Code draws it after a caret. Anything else on screen is output and
    changes on its own, which would make a comparison meaningless.
    """
    for line in reversed((screen or "").splitlines()):
        stripped = line.strip()
        for caret in ("\u276f", ">"):
            if stripped.startswith(caret):
                return stripped[len(caret):].strip()
    return ""


class Tmux:
    """A thin async wrapper around the tmux command line.

    ``socket`` maps to ``tmux -L``. Leaving it unset uses the default server, which is
    what a human wants: they can just ``tmux attach -t rouh``. Tests set it so a
    broken test can never reach a real session.
    """

    def __init__(self, socket: str | None = None, binary: str = "tmux") -> None:
        self.socket = socket
        self.binary = binary

    def argv(self, *args: str) -> list[str]:
        base = [self.binary]
        if self.socket:
            base += ["-L", self.socket]
        return base + list(args)

    async def run(self, *args: str, check: bool = True, timeout: float = 15.0,
                  stdin_data: bytes | None = None) -> tuple[int, str, str]:
        argv = self.argv(*args)
        rc, out, err = await _run(argv, stdin_data=stdin_data, timeout=timeout)
        if check and rc != 0:
            raise TmuxError(argv, rc, err)
        return rc, out, err

    async def available(self) -> bool:
        try:
            rc, _, _ = await self.run("-V", check=False, timeout=10.0)
        except (FileNotFoundError, CrewError):
            return False
        return rc == 0

    async def has_session(self, session: str) -> bool:
        rc, _, _ = await self.run("has-session", "-t", f"={session}", check=False)
        return rc == 0

    async def list_windows(self, session: str | None = None) -> list[dict[str, Any]]:
        """Raw tmux truth. One dict per window, across every session unless narrowed."""
        fmt = "#{session_name}\t#{window_id}\t#{window_index}\t#{window_name}\t#{pane_id}\t#{pane_dead}\t#{pane_dead_status}\t#{pane_pid}\t#{pane_current_path}"
        args = ["list-windows", "-F", fmt]
        if session is None:
            args.append("-a")
        else:
            args += ["-t", f"={session}"]
        rc, out, err = await self.run(*args, check=False)
        if rc != 0:
            # No server running at all, or the session is gone. Both mean "no windows".
            lowered = err.lower()
            if "no server running" in lowered or "can't find session" in lowered or "no such file" in lowered:
                return []
            raise TmuxError(self.argv(*args), rc, err)
        windows: list[dict[str, Any]] = []
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 9:
                parts += [""] * (9 - len(parts))
            dead_status = parts[6].strip()
            windows.append(
                {
                    "session": parts[0],
                    "window_id": parts[1],
                    "window_index": parts[2],
                    "window_name": parts[3],
                    "pane_id": parts[4],
                    "dead": parts[5] == "1",
                    "exit_code": int(dead_status) if dead_status.lstrip("-").isdigit() else None,
                    "pane_pid": parts[7],
                    "path": parts[8],
                }
            )
        return windows

    async def new_session(self, session: str, *, cwd: str, window_name: str,
                          command: Sequence[str]) -> None:
        await self.run(
            "new-session", "-d", "-s", session, "-n", window_name, "-c", cwd, *command
        )

    async def new_window(self, session: str, *, name: str, cwd: str,
                         command: Sequence[str]) -> tuple[str, str]:
        _, out, _ = await self.run(
            "new-window", "-d", "-t", f"={session}:", "-n", name, "-c", cwd,
            "-P", "-F", "#{window_id}\t#{pane_id}", *command,
        )
        window_id, _, pane_id = out.strip().partition("\t")
        return window_id, pane_id

    async def set_window_option(self, target: str, option: str, value: str) -> bool:
        rc, _, _ = await self.run("set-option", "-w", "-t", target, option, value, check=False)
        return rc == 0

    async def capture(self, target: str, lines: int) -> str:
        rc, out, err = await self.run(
            "capture-pane", "-p", "-J", "-t", target, "-S", f"-{max(lines, 1)}", check=False
        )
        if rc != 0:
            raise TmuxError(self.argv("capture-pane", "-t", target), rc, err)
        return out

    async def paste(self, target: str, text: str, *, buffer_name: str) -> None:
        """Deliver text as a bracketed paste, so newlines do not submit early."""
        await self.run("load-buffer", "-b", buffer_name, "-", stdin_data=text.encode("utf-8"))
        await self.run("paste-buffer", "-p", "-d", "-b", buffer_name, "-t", target)

    # Enter, twice over, because which one works depends on a mode the program
    # on the other end chose and nothing announces it.
    #
    # Claude Code turns on the kitty keyboard protocol. In it Enter arrives as
    # ESC [ 13 u, and the plain carriage return that `send-keys Enter` produces
    # is ignored outright. The effect was silent and total: every message Rouh
    # sent a worker was typed into its prompt and left sitting there. "deploy
    # it" sat unsent for four hours, which is what made self-updating look
    # impossible.
    #
    # The plain one is tried FIRST and the escape sequence only if the line did
    # not clear. That order matters: a program not using the protocol treats
    # ESC [ 13 u as five characters and types them into the command, so leading
    # with it would corrupt whatever was about to run.
    KITTY_ENTER = ("1b", "5b", "31", "33", "75")   # ESC [ 1 3 u

    async def send_enter(self, target: str) -> bool:
        """Submit whatever is on the prompt. True if the line actually cleared."""
        pending = _last_prompt_line(await self.capture(target, 40))
        if not pending:
            await self.run("send-keys", "-t", target, "Enter", check=False)
            return True

        async def cleared() -> bool:
            await asyncio.sleep(0.5)
            now = _last_prompt_line(await self.capture(target, 40))
            # Gone, or at least no longer holding what we were waiting to send.
            return not now or now != pending

        await self.run("send-keys", "-t", target, "Enter", check=False)
        if await cleared():
            return True

        await self.run("send-keys", "-t", target, "-H", *self.KITTY_ENTER, check=False)
        return await cleared()

    async def kill_window(self, target: str) -> bool:
        rc, _, _ = await self.run("kill-window", "-t", target, check=False)
        return rc == 0


class TmuxWorlds:
    """The session the windows open in, and each crewmate's own private tmux directory."""

    async def _ensure_session(self) -> None:
        if await self.tmux.has_session(self.session):
            return
        # The keepalive window means the session survives every crewmate finishing.
        await self.tmux.new_session(
            self.session,
            cwd=str(self.workspace),
            window_name=KEEPALIVE_WINDOW,
            command=["sh", "-c", "while :; do sleep 3600; done"],
        )
        LOG.info("created tmux session %r", self.session)

    # -- a tmux world of each crewmate's own -------------------------------------

    def worker_tmux_dir(self, crew_id: str) -> Path:
        """The private ``TMUX_TMPDIR`` for one crewmate.

        Derived from the id alone, so the command a job was started with can be
        rebuilt later without consulting anything.
        """
        return self.tmux_dirs / crew_id

    def _own_tmux_env(self, mate: "Crewmate", *, unset: Sequence[str] = (),
                      home: str | None = None) -> list[str]:
        """The ``env`` prefix that puts a crewmate in a tmux world of its own.

        This is not belt and braces. tmux sets ``TMUX`` in every pane it opens,
        and a tmux client reads ``TMUX`` before it reads ``TMUX_TMPDIR``, so a
        crewmate that runs tmux without naming a socket reaches the very server
        Rouh keeps every job in - which is how one worker's tidy-up stopped
        three siblings and Rouh's own windows in the same second on
        17 September 2026. With ``TMUX`` taken out and ``TMUX_TMPDIR`` pointed
        somewhere private, the worst such a command can reach is a server this
        crewmate started itself.

        The directory has to exist. tmux falls back to ``/tmp`` when it cannot
        make ``$TMUX_TMPDIR/tmux-<uid>``, which would put the crewmate back on a
        shared socket, so `prepare_tmux_dir` runs before the window opens.
        """
        parts = ["env", "-u", "TMUX"]
        for name in unset:
            parts += ["-u", str(name)]
        parts.append(f"TMUX_TMPDIR={self.worker_tmux_dir(mate.id)}")
        if home:
            parts.append(f"HOME={home}")
        # Which job this is and which Rouh it belongs to, for `rouh-task`, which
        # changes a task's status or summary in that Rouh and says it was this job
        # (`rouh/taskrecord.py`). A world a check stands up is its own Rouh, not 8021.
        parts.append(f"ROUH_JOB={mate.id}")
        parts.append(f"ROUH_URL={self.rouh_url}")
        # And the commands themselves, from Rouh's own code: a job works in a
        # checkout of the workspace, which holds no code (21 October 2026).
        own_bin = str(Path(__file__).resolve().parent.parent / "bin")
        if os.path.isdir(own_bin):
            parts.append(f"PATH={own_bin}:{os.environ.get('PATH') or '/usr/local/bin:/usr/bin:/bin'}")
        return parts

    @property
    def rouh_url(self) -> str:
        """This Rouh's own address on this machine, worked out from where its hooks go."""
        from urllib.parse import urlsplit, urlunsplit

        parts = urlsplit(self.callback_url)
        return urlunsplit((parts.scheme, parts.netloc, "", "", ""))

    def prepare_tmux_dir(self, crew_id: str, owner: str | None = None) -> Path:
        """Make the crewmate's private tmux directory, owned by whoever runs it."""
        path = self.worker_tmux_dir(crew_id)
        try:
            path.mkdir(parents=True, exist_ok=True)
            path.chmod(0o700)
            self._hand_over(path, owner)
        except OSError as exc:
            # Not fatal: the job can still run. It is logged loudly because the
            # isolation above quietly stops working if this directory is missing.
            LOG.warning("could not make a private tmux directory at %s: %s", path, exc)
        return path

    async def close_tmux_dir(self, crew_id: str) -> None:
        """Stop any tmux server this crewmate started, then take its directory away.

        Each socket is named explicitly with ``-S``, so this can only ever reach
        a server whose socket file is inside this crewmate's own directory.
        """
        path = self.worker_tmux_dir(crew_id)
        if not path.is_dir():
            return
        for sock in sorted(path.glob("tmux-*/*")):
            if not sock.is_socket():
                continue
            with contextlib.suppress(Exception):
                await _run([self.tmux.binary, "-S", str(sock), "kill-server"], timeout=10.0)
                LOG.info("stopped the private tmux server %s of %s", sock, crew_id)
        shutil.rmtree(path, ignore_errors=True)

    async def _resolve_target(self, mate: Crewmate) -> str | None:
        """Find the live tmux target for a crewmate, matching on the window name.

        The name carries the crewmate id and is unique. The window id is not safe on
        its own, because tmux hands out ids from zero again after the server restarts.
        """
        for window in await self.tmux.list_windows(None):
            if window["session"] == mate.session and window["window_name"] == mate.window_name:
                return window["window_id"] or f"={mate.session}:{mate.window_name}"
        return None

    async def _require_target(self, mate: Crewmate) -> str:
        target = await self._resolve_target(mate)
        if target is None:
            self._set_status(mate, "lost", reason="tmux window is gone")
            raise CrewError(
                f"crewmate {mate.id} is no longer running: its tmux window "
                f"{mate.window_name!r} is gone. Marked lost."
            )
        return target
