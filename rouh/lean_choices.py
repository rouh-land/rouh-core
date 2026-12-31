"""One item's value on this Rouh, and what a job or a record asks of it: does it run, is it kept.

A Rouh's own choice, else its preset's value (`choice`); `runs`, `keeps`, `require` and `peek_runs` are
what the rest of Rouh asks. The limit last confirmed for deleting is read here too (`applied_value`).

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import logging

from .lean_catalogue import BY_ID, ITEMS, MODE_SAID, Item
from .lean_presets import PRESETS, PRESET_SAID, preset
from .lean_shared import _MISS, _cached, _keep, _last, _lock, _m, _org

log = logging.getLogger("rouh.lean")


class Off(RuntimeError):
    """A job asked to start while its item is off, with the words to say."""


# --- one item's value --------------------------------------------------------------------------------

def _today(item: Item) -> tuple[str, int | None]:
    """What the item did before it had a setting: on, kept forever."""
    if item.copies:
        return ("keep", 3)
    return ("on", None) if item.kind == "job" else ("forever", None)


def preset_value(item_id: str, name: str | None) -> tuple[str, int | None]:
    item = BY_ID[item_id]
    if name is None:
        # While the kind of Rouh cannot be told (a first start, before its protected core answers),
        # a job is the Installed preset's, so nothing that spends money starts by itself; a record is
        # kept as it always was, so nothing is removed. Until 15 December 2026 every job read On then
        # (185-07, item 8). The Creator Rouh's preset is stored from its first answer on.
        if item.kind == "job":
            return PRESETS["installed"].get(item_id) or _today(item)
        return _today(item)
    return PRESETS.get(name, {}).get(item_id) or PRESETS["installed"].get(item_id) or _today(item)


def choice(item_id: str, org_id=None) -> dict:
    """The item's value here, and where it comes from: yours, the preset's, or today's (while the
    preset cannot be told)."""
    item = BY_ID[item_id]
    org = _org(org_id)
    key = ("choice", org, item_id)
    got = _cached(key)
    if got is not _MISS:
        return got
    name = preset(org)
    base_mode, base_days = preset_value(item_id, name)
    value = {"mode": base_mode, "days": base_days, "from": "preset" if name else "today", "by": ""}
    if name is not None:
        try:
            row = _m().LeanChoice.objects.filter(org_id=org, item=item_id).first()
        except Exception:  # noqa: BLE001 - the preset's value, and the log says why
            log.exception("lean: the choice %s of %s could not be read", item_id, org)
            row = None
        if row is not None and row.mode in item.modes:
            value = {"mode": row.mode, "days": row.days, "from": "yours", "by": row.by or ""}
    if item_id in _lab_jobs() and name not in _lab_roles():
        # The memory lab's jobs are the Creator Rouh's and contributors' (`rouh/memory_lab.py`), whatever was chosen.
        value = {"mode": "off", "days": None, "from": "creator", "by": ""}
    _keep(key, value)
    with _lock:
        _last[(org, item_id)] = value["mode"]
    return value


def _lab_jobs() -> tuple[str, ...]:
    from . import memory_lab

    return memory_lab.JOBS


def _lab_roles() -> tuple[str, ...]:
    from . import memory_lab

    return memory_lab.ROLES


def refresh(org_id=None) -> None:
    """Every item read again, so `peek` has it."""
    org = _org(org_id)
    for item in ITEMS:
        choice(item.id, org)


def peek_runs(item_id: str, org_id: str = "") -> bool:
    """`runs` from the last values read, without the database: the Installed preset's value until a
    value was read (185-07, item 8; until 15 December 2026, on). For the event loop's own thread,
    which may not ask the database."""
    def unread(i: str) -> str:
        return preset_value(i, None)[0] if i in BY_ID else "on"

    def got(i: str) -> str:
        with _lock:
            if org_id:
                return _last.get((org_id, i), unread(i))
            seen = [m for (o, it), m in _last.items() if it == i]
        return seen[0] if seen and len(set(seen)) == 1 else unread(i)
    m = got(item_id)
    if m in ("off", "list"):
        return False
    if m == "follow":
        return got("nightly_feature") != "off"
    return True


def mode(item_id: str, org_id=None) -> str:
    try:
        return choice(item_id, org_id)["mode"]
    except Exception:  # noqa: BLE001 - today's behaviour
        log.exception("lean: %s could not be read", item_id)
        return _today(BY_ID[item_id])[0] if item_id in BY_ID else "on"


def runs(item_id: str, org_id=None) -> bool:
    """Whether a job runs here. Off is off; "follow" is the nightly feature run's answer; "list" (the gene
    log) writes nothing but keeps the list of installed genes; every other mode runs, "lab" only when
    started by hand, which is the only way such a job starts."""
    got = mode(item_id, org_id)
    if got == "off" or got == "list":
        return False
    if got == "follow":
        return mode("nightly_feature", org_id) != "off"
    return True


def require(item_id: str, org_id=None) -> None:
    """Off, with the words to say, when the job is off here."""
    if not runs(item_id, org_id):
        if item_id in _lab_jobs() and choice(item_id, org_id)["from"] == "creator":
            from . import memory_lab

            raise Off(memory_lab.SAID)
        raise Off(f"{BY_ID[item_id].name} is off on this Rouh. Turn it on in Anatomy, Meta, "
                  "What Rouh keeps and runs.")


def setting(item_id: str, org_id=None) -> dict:
    """One job's value as another page draws its own switch for it (the Heartbeat page's On / Off):
    the same value and the same source as its row here, never a second value."""
    item = BY_ID[item_id]
    org = _org(org_id)
    try:
        got = choice(item_id, org)
        name = preset(org)
    except Exception:  # noqa: BLE001 - today's behaviour, and the log says why
        log.exception("lean: %s could not be read", item_id)
        got, name = {"mode": _today(item)[0], "days": None, "from": "today", "by": ""}, None
    base = preset_value(item_id, name)
    return {"item": item_id, "mode": got["mode"], "on": runs(item_id, org), "from": got["from"],
            "changed": got["from"] == "yours", "by": got["by"], "preset": name or "",
            "preset_said": PRESET_SAID.get(name or "", ""), "default_mode": base[0],
            "default_said": MODE_SAID.get(base[0], base[0]), "off_means": item.note,
            "anatomy": "/anatomy/meta/keeps"}


def keeps(item_id: str, org_id=None) -> bool:
    """Whether a record is written at all here."""
    return mode(item_id, org_id) != "off"


def skipped_line(item_id: str) -> str:
    """What a scheduled row says it did when its job is off."""
    if item_id in _lab_jobs():
        from . import memory_lab

        if not memory_lab.allowed():
            return memory_lab.SKIPPED
    return f"skipped: {BY_ID[item_id].name} is off in Anatomy, Meta, What Rouh keeps and runs"


def applied_value(item_id: str, org_id=None) -> dict:
    """The limit the sweep deletes beyond; forever (nothing deleted) when none was ever confirmed. For
    the nightly copies, forever means the copy part keeps its own number (ROUH_BACKUP_KEEP)."""
    org = _org(org_id)
    row = _m().LeanApplied.objects.filter(org_id=org, item=item_id).first()
    if row is None:
        return {"mode": "forever", "days": None, "done_before": 0.0, "by": "", "at": 0}
    return {"mode": row.mode, "days": row.days, "done_before": float(row.done_before or 0), "by": row.by,
            "at": row.updated_at}
