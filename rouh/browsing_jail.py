"""Starting the browser as somebody who is not root, in a filesystem of its own
(`rouh/browsing.py`, "Run as root").
"""
from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import tempfile

from . import sandbox
from .browsing_words import CannotBrowse

log = logging.getLogger("rouh.browsing")

#: What in /etc a browser needs to draw text and trust a certificate.
_ETC = ("/etc/fonts", "/etc/ssl", "/etc/ca-certificates", "/etc/localtime",
        "/etc/passwd", "/etc/group", "/etc/nsswitch.conf")


class Jail:
    """How the browser is started: as whom, and inside what.

    Where Rouh is root, the browser is started through a small script written
    for it that hands the profile directory Playwright made to the browser's
    own user, drops to that user with `setpriv`, and runs the browser inside
    bubblewrap. Where Rouh is somebody else already - a laptop, a test world -
    only the bubblewrap part applies, when bubblewrap works here.
    """

    def __init__(self, cfg) -> None:
        self.user = (getattr(cfg, "browser_user", "") or "nobody").strip()
        self.builds = (getattr(cfg, "browser_builds", "") or "/var/lib/rouh-browser").strip()
        self._folder = ""

    def prepare(self, executable: str) -> tuple[str, dict]:
        """The file to launch and the environment to launch it with.

        Raises `CannotBrowse` rather than ever starting the browser as root.
        """
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
               "HOME": tempfile.gettempdir()}
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        ids = None
        if root:
            ids = self._ids()
            executable = self._reachable(executable, ids)
        box = self._box(ids)
        if not root and not box:
            return executable, env
        self._folder = tempfile.mkdtemp(prefix="rouh-browser-")
        script = os.path.join(self._folder, "launch")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(self._script(executable, ids, box))
        os.chmod(script, 0o700)
        return script, env

    def cleanup(self) -> None:
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = ""

    def _ids(self) -> tuple[int, int]:
        import pwd

        try:
            entry = pwd.getpwnam(self.user)
        except KeyError:
            raise CannotBrowse(
                f"the browser runs as the user {self.user!r}, which this machine does "
                "not have, and it is never started as root") from None
        if entry.pw_uid == 0:
            raise CannotBrowse("the browser's user is root, and it is never started as root")
        return entry.pw_uid, entry.pw_gid

    def _as(self, ids: tuple[int, int] | None, argv: list[str]) -> list[str]:
        if ids is None:
            return argv
        return ["setpriv", f"--reuid={ids[0]}", f"--regid={ids[1]}", "--clear-groups",
                "--no-new-privs", *argv]

    def _runs(self, ids, argv: list[str]) -> bool:
        try:
            done = subprocess.run(self._as(ids, argv), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=15, check=False)
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def _reachable(self, executable: str, ids: tuple[int, int]) -> str:
        """The browser, at a path its own user can run it from.

        Playwright keeps its builds in the home of whoever installed them,
        which on a server where Rouh is root is /root, and nobody else may
        walk into /root. The build is linked into a folder of its own instead:
        hard links, on the same disk, so it takes no room and no time; a copy
        only where the two are on different disks.
        """
        if self._runs(ids, ["test", "-x", executable]):
            return executable
        chrome_dir = os.path.dirname(executable)
        build = os.path.dirname(chrome_dir)
        linked = os.path.join(self.builds, os.path.basename(build))
        there = os.path.join(linked, os.path.basename(chrome_dir),
                             os.path.basename(executable))
        if not os.path.exists(there):
            os.makedirs(self.builds, mode=0o755, exist_ok=True)
            os.chmod(self.builds, 0o755)
            partial = linked + ".partial"
            shutil.rmtree(partial, ignore_errors=True)
            made = subprocess.run(["cp", "-al", build, partial], capture_output=True,
                                  timeout=300, check=False)
            if made.returncode != 0:
                shutil.rmtree(partial, ignore_errors=True)
                made = subprocess.run(["cp", "-a", build, partial], capture_output=True,
                                      timeout=600, check=False)
            if made.returncode != 0:
                raise CannotBrowse("the browser's build could not be put where its "
                                   "own user can run it")
            os.chmod(partial, 0o755)
            os.replace(partial, linked)
            log.info("linked the browser build into %s for %s", linked, self.user)
        if not self._runs(ids, ["test", "-x", there]):
            raise CannotBrowse(f"the user {self.user!r} cannot run the browser at {there}")
        return there

    def _box(self, ids) -> bool:
        """Whether bubblewrap runs here, as the browser's user."""
        if not sandbox.available():
            log.warning("bubblewrap is not installed, so the browser runs without a "
                        "filesystem of its own")
            return False
        works = self._runs(ids, ["bwrap", "--unshare-user", "--ro-bind", "/", "/",
                                 "--dev", "/dev", "--proc", "/proc", "true"])
        if not works:
            log.warning("bubblewrap will not start here, so the browser runs without a "
                        "filesystem of its own")
        return works

    def _script(self, executable: str, ids, box: bool) -> str:
        q = shlex.quote
        lines = [
            "#!/bin/sh",
            "# Written by rouh/browsing.py to start one browser, and removed with it.",
            "dir=",
            'for arg do case "$arg" in --user-data-dir=*) dir="${arg#--user-data-dir=}" ;; esac; done',
            '[ -n "$dir" ] || { echo "rouh: no profile directory was given" >&2; exit 64; }',
        ]
        if ids is not None:
            lines.append(f'chown -R {ids[0]}:{ids[1]} "$dir" || exit 65')
        argv = self._as(ids, [])
        if box:
            build = os.path.dirname(os.path.dirname(executable))
            argv += ["bwrap", "--unshare-user", "--unshare-pid", "--unshare-ipc",
                     "--unshare-uts", "--unshare-cgroup-try", "--die-with-parent",
                     "--new-session", "--clearenv",
                     "--ro-bind", "/usr", "/usr"]
            for top in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
                if os.path.islink(top):
                    argv += ["--symlink", os.readlink(top), top]
                elif os.path.isdir(top):
                    argv += ["--ro-bind", top, top]
            for path in _ETC:
                argv += ["--ro-bind-try", path, path]
            argv += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                     "--ro-bind", build, build,
                     "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                     "--setenv", "TMPDIR", "/tmp", "--chdir", "/"]
            tail = " ".join(q(a) for a in argv) + \
                ' --bind "$dir" "$dir" --setenv HOME "$dir" -- ' + q(executable) + ' "$@"'
        else:
            tail = " ".join(q(a) for a in argv) + (" " if argv else "") + \
                'env HOME="$dir" ' + q(executable) + ' "$@"'
        lines.append("exec " + tail)
        return "\n".join(lines) + "\n"
