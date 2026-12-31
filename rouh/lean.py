"""What this Rouh keeps and runs: the one place a job asks whether it runs and a record whether it
is kept, and for how long (task 185, Lean Rouh).

Petar, 15 November 2026: "I think those options should have the defaults you have assigned. and I
think those should be available to change through your own instance settings. so we provide
default behavior. anyone can go in anatomy and change them to something else. days should include
a keep forever behavior."

**The items.** `ITEMS` is every job and step only the Creator Rouh or a developer needs, and every
record Rouh used to keep forever (step 185-01), each with its modes. A job is off, on, or one of
its own modes (only in the Synapse lab by hand, follows the nightly feature run, ...). A record is
off, kept for a number of days, or kept forever; the nightly database copies are counted in copies,
and the old versions of memory items, contacts, workspace pages, cards and files are kept for a number
of days or as the newest number of versions, never off, since Undo reads them.

**Where a value comes from.** A Rouh's own choice (`LeanChoice`, written on Anatomy, Meta, What
Rouh keeps and runs) wins, then its preset (`PRESETS`, chosen on the same page), then the item's
code default (the Installed preset's). Only a Rouh's own choices are rows, so when an update
changes a default it reaches every Rouh that has not changed that item itself. A Rouh with no
preset row is Installed, or Creator on the Rouh that makes Rouh's releases (`_detected`); while
that cannot be told it behaves as today, everything on and kept, and writes nothing.

**Asking.** A job asks `runs(item)` where it starts and does nothing when it is False; a record
asks `keeps(item)` before it writes. `mode(item)` is the raw mode for the rare caller that needs
it. None of them raises: a setting that cannot be read is today's behaviour (on, kept).

**Deleting is never silent.** Lowering a limit or switching a record off removes old rows, which
cannot be undone. So the daily sweep (`sweep`) deletes only beyond `LeanApplied`, the limit last
confirmed: a raise is applied at once, a lowering only once the owner pressed to confirm on the
page what would go (`preview`), or when nothing would go at all (a fresh install). An update that
lowers a default therefore waits on the page too. Floors: at least one database copy, and the
newest versions of every memory item, contact, workspace page, card and file are always kept,
whatever the limit, with a card's and a file's first version, so Undo always has what it needs.

**Outside the database.** Two records are not rows Rouh deletes itself. The nightly copies are
made and removed by the protected core's copy part (`guard/bin/rouh-backup`), which keeps the
number confirmed here (`LeanApplied` for `nightly_copies`) and reads nothing else of Rouh's; the
core only reads the copies, to say what a lower number would remove. The run logs are the one
program's files: Rouh asks it over its socket (`run_logs`, `one/runs.py` `trim_logs`) to count them,
and to remove them once the limit is confirmed. When the program does not answer, what would go
cannot be counted, so nothing is confirmed and nothing is removed.

**Where the code is.** Every name the rest of Rouh uses is reached here, as `lean.<name>`, and each
subject has a module of its own: the items (`lean_catalogue`), the presets (`lean_presets`), one item's
value and what a job asks of it (`lean_choices`), the rows a limit removes and their SQL
(`lean_queries`), what would go, counted and said (`lean_counts`), changing and confirming
(`lean_settings`), the sweep, the only part that deletes (`lean_sweep`), what the page draws
(`lean_page`), and what they share (`lean_shared`).
"""
from __future__ import annotations

from .lean_catalogue import BY_ID, HEARTBEAT_OFF, ITEMS  # noqa: F401
from .lean_choices import (  # noqa: F401
    Off, choice, keeps, peek_runs, refresh, require, runs, setting, skipped_line)
from .lean_counts import copies_here, offsite_numbers  # noqa: F401
from .lean_page import page  # noqa: F401
from .lean_presets import PRESETS, preset, surely_not_creator  # noqa: F401
from .lean_queries import _removes  # noqa: F401
from .lean_settings import (  # noqa: F401
    OFFSITE_ITEMS, Refused, _apply, _write_choice, back_to_default, confirm_waiting, set_choice,
    set_preset, settle)
from .lean_sweep import orgs, record_swept, sweep, sweep_item  # noqa: F401
