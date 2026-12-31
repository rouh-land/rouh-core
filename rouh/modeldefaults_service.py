"""The model choices kept in step outside this database: the standard fetched from rouh.land on a press, and
the two files other programs read.

`fetch_now` is the page's Fetch now. `publish_merge_pick` writes the merge pass's model where `land.sh`
reads it, and `publish_mode` the mode where the one program does. One part of `modeldefaults.py`.
"""
from __future__ import annotations

import logging
import time

from . import modelstandard as standard
from .config import config as _config
from .modeldefaults_now import Now, use_pair

#: One log for the model choices, whichever of their files a line is written from.
log = logging.getLogger("rouh.modeldefaults")


def fetch_now(cfg=None) -> bool | None:
    """Fetch now on the Models page: the standard fetched from rouh.land this moment, not at
    the next daily beat, so every box on Auto follows it at once. True when it says something
    this Rouh did not have, False when it is the same, None when it could not be fetched (the
    last good one is kept, and why is in the log).

    The standard is the install's, not an organisation's. It is the person's own press, so an
    Independent Rouh, which asks rouh.land for nothing by itself, may do it too."""
    def says() -> dict:
        return {k: v for k, v in standard.current().items() if k not in ("source", "published")}

    before = says()
    if not standard.fetch(cfg or _config).get("ok"):
        return None
    if says() == before:
        return False
    publish_merge_pick(None, cfg)
    return True


def publish_merge_pick(org_id: str | None = None, cfg=None) -> bool:
    """Write the merge pass's model and level where `land.sh` reads them. Never raises.

    `land.sh` runs in a job's own checkout as whichever user lands the work, and
    cannot read this database, so the model for "Merging a clash" is written into
    the landing directory when Rouh starts, whenever anything here changes, and
    whenever a new standard is fetched.
    """
    try:
        from . import merge_pass, owner

        got = use_pair("merge_pass", org_id, cfg)
        # What the merge pass's prompt calls the owner: it runs where the
        # database cannot be read (`rouh/merge_pass.py`).
        try:
            words = owner.words(owner.resolve())
        except Exception:                           # noqa: BLE001 - "the owner" then
            log.exception("the owner could not be read for the merge pass")
            words = None
        publish_mode(org_id, cfg)
        return merge_pass.write_merge_pick(got.model, got.effort, cfg=cfg or _config, words=words)
    except Exception:
        log.exception("the merge pass's model could not be written for land.sh")
        return False


#: The file in the landing directory that says the mode, for the one program, which cannot
#: read this database: a run of Codex whose ChatGPT subscription runs out in Saver is never
#: offered the API key (`one/billing.py`, `saver`).
MODE_FILE = "model-mode.json"


def publish_mode(org_id: str | None = None, cfg=None) -> bool:
    """Write the mode where the one program reads it. Never raises."""
    import json as _json
    import os as _os

    try:
        from .conflicts import land_dir, write_bytes

        base = land_dir(cfg or _config)
        if not base.is_dir():
            return False
        place = base / MODE_FILE
        ok = write_bytes(place, _json.dumps({"mode": Now(org_id, cfg).mode, "at": time.time()}) + "\n")
        if ok:
            try:
                _os.chmod(place, 0o664)
            except OSError:
                pass
        return bool(ok)
    except Exception:
        log.exception("the mode could not be written for the one program")
        return False
