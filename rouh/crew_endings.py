"""How a worker is started behind the launcher, and what a job that never reported died of.

`Endings` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. Every worker's window runs `crew_launch.py`
first, which waits for Rouh's go-ahead and writes down how the worker ended; `death_of` reads that back, with the end of
the job's log and its last screen, into the reason kept on its row. The boxes a job was handed are shredded here as it
ends.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Sequence

from . import clock
from .crew_model import Crewmate
from .crew_screen import SAID_MOST, _read_end, _without_tmux, last_words

LOG = logging.getLogger("rouh.crew")

#: What every worker's window runs first, in front of the worker itself: it
#: waits until the window is kept and logged, and writes down how the worker
#: ended (`crew_launch.py`).
LAUNCHER = Path(__file__).resolve().with_name("crew_launch.py")

#: A job that dies this soon after it was started, having never begun work,
#: died at launch rather than while working.
LAUNCH_SECONDS = 60.0


class Endings:
    """The launcher in front of a worker, and the reason a dead one died."""

    @staticmethod
    def _launch_files(workdir: str | os.PathLike[str]) -> tuple[Path, Path]:
        """The two files between Rouh and `crew_launch.py`: the go-ahead it
        waits for, and the record of how the worker ended that it writes."""
        folder = Path(workdir) / ".rouh"
        return folder / "ready", folder / "exit.json"

    def _behind_the_launcher(self, mate: Crewmate, command: Sequence[str]) -> list[str]:
        """The worker's command, started by `crew_launch.py` rather than by tmux.

        So the worker waits until its window is kept and logged, and how it
        ended is written down even when it lived for a millisecond. Run by path
        and isolated, with this process's own Python, because the window is in
        the job's checkout and nothing there is Rouh's to import.
        """
        if not LAUNCHER.is_file():
            LOG.warning("%s is missing, so %s starts without it", LAUNCHER, mate.id)
            return list(command)
        ready, record = self._launch_files(mate.workdir)
        return [sys.executable, "-I", str(LAUNCHER), "--ready", str(ready),
                "--record", str(record), "--", *command]

    def _let_go(self, mate: Crewmate) -> None:
        ready, _ = self._launch_files(mate.workdir)
        try:
            ready.parent.mkdir(parents=True, exist_ok=True)
            ready.write_text(clock.utc_iso(timespec="seconds") + "\n", encoding="utf-8")
        except OSError as exc:
            # The launcher starts the worker anyway after a few seconds; only
            # its first words might miss the log.
            LOG.warning("could not tell %s's launcher to start it: %s", mate.id, exc)

    def death_of(self, mate: Crewmate, *, exit_code: int | None = None,
                 screen: str = "", because: str = "") -> dict[str, Any]:
        """What is known about how a job that never reported ended.

        Read when the job is found dead, and kept on its row as ``death``, so a
        death has a reason for as long as the job is on the list, whatever
        happens to its folder afterwards:

        ``at_launch``  it never started working: no hook ever arrived, and it
                       died within a minute of being started
        ``exit_code``  from tmux, or from the launcher's record
        ``said``       why, in words: what Claude Code's own SessionEnd hook
                       said when it sent one (`because`), otherwise the last
                       thing it printed that reads as a reason - the end of
                       its log first, then its window's last screen
        ``line``       all of that as the one short line its card shows, or ""
                       when nothing at all is known

        Never raises: a death with no reason is still a death.
        """
        _, record_path = self._launch_files(mate.workdir)
        record: dict[str, Any] = {}
        with contextlib.suppress(OSError, ValueError, TypeError):
            got = json.loads(record_path.read_text(encoding="utf-8"))
            record = got if isinstance(got, dict) else {}
        code = exit_code if exit_code is not None else record.get("exit_code")
        code = code if isinstance(code, int) else None

        started = record.get("started") or clock.epoch(mate.created_at, zulu=False)
        ended = record.get("ended") or time.time()
        lived = (float(ended) - float(started)) if started else None
        at_launch = mate.status == "starting" and (lived is None or lived < LAUNCH_SECONDS)

        # Only the very end of the log: a job that dies part way through has
        # a screen full of its own work above that, and an error it was merely
        # reading is not what it died of.
        said = because
        for path in ([] if said else self._log_paths(mate)):
            with contextlib.suppress(OSError):
                said = last_words(_read_end(path, 4096))
            if said:
                break
        said = (said or last_words("\n".join(_without_tmux(screen)))
                or str(record.get("said") or "")[:SAID_MOST])

        head = "Died at launch" if at_launch else "Died while working"
        if said:
            line = f"{head}: {said}"
        elif code is not None:
            line = f"{head}, with exit code {code}"
        else:
            line = ""
        return {"at_launch": at_launch, "exit_code": code, "said": said, "line": line,
                "lived": round(lived, 1) if lived is not None else None}

    def _shred_boxes(self, mate: Crewmate) -> None:
        """Scrub a job's log of what its boxes held, shred them, and say so. Never raises."""
        from . import boxes

        try:
            folder = mate.workdir or ""
            if folder and os.path.isdir(os.path.join(folder, boxes.SECRETS_DIR)):
                n = boxes.shred_folder(folder, [str(p) for p in self._log_paths(mate)])
                LOG.info("crewmate %s: %d box file(s) shredded", mate.id, n)
            boxes.ended(mate.id)
        except Exception:  # noqa: BLE001 - tried again as Rouh starts
            LOG.exception("crewmate %s: its boxes could not be shredded", mate.id)
