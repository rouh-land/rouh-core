"""What a run did to the files, kept as an artifact the run owns."""
from __future__ import annotations

import logging
from typing import Any, Mapping

from . import objects
from .owning_store import store

log = logging.getLogger("rouh.owning")


#: The one artifact every run has as soon as it has changed anything: what it
#: did to the files. Owned by the run and made by the run, so it travels with
#: it - which is the whole of "attaching a run to a task moves its diff".
DIFF_TITLE = "What it changed"


# ---------------------------------------------------------------------------
# A run's diff, as the artifact it is
# ---------------------------------------------------------------------------


def record_diff(run_id: str, changes: Mapping[str, Any]) -> str | None:
    """Write what a run did to the files, as an artifact the run owns and made.

    One artifact per run, versioned: a run that is asked twice gets a second
    version rather than a second card, so "its diff" is one thing wherever it
    ends up. Owned by the run, so it walks with the run into whatever the run
    is attached to, and `made` by the run as well, which is the reference that
    survives the run being deleted.

    Returns the artifact's id, or None when there was nothing to say.
    """
    st = store()
    if st is None or not run_id or st.get_run(run_id) is None:
        return None
    body = _diff_body(changes)
    if not body:
        return None
    try:
        mine = [aid for kind, aid in st.children_of("run", run_id, "artifact")
                if (row := st.get_artifact(aid)) is not None and row.kind == "diff"]
        if mine:
            artifact_id = mine[0]
        else:
            artifact_id = st.create_artifact("diff", DIFF_TITLE).id
            st.attach("run", run_id, "artifact", artifact_id)
            st.add_ref("made", "run", run_id, "artifact", artifact_id)
        latest = st.versions(artifact_id)
        if latest and (latest[-1].body or "") == body:
            return artifact_id
        st.add_version(artifact_id, body=body, made_by_run=run_id)
        return artifact_id
    except objects.Refused:
        log.exception("the store would not take the diff of run %s", run_id)
        return None


def _diff_body(changes: Mapping[str, Any]) -> str:
    """What a run changed, in the words `what_task_changed` already answers in."""
    lines: list[str] = []
    for commit in list(changes.get("commits") or [])[:20]:
        lines.append(f"commit {commit}")
    for stat in list(changes.get("diffstat") or [])[:20]:
        lines.append(str(stat).strip())
    for path in list(changes.get("files") or [])[:20]:
        lines.append(str(path))
    for left in list(changes.get("uncommitted") or [])[:10]:
        lines.append(f"uncommitted {str(left).strip()}")
    if changes.get("in_main"):
        lines.append("landed on main")
    return "\n".join(line for line in lines if line)[:8000]
