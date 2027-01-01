"""The list of jobs every tab is sent, and the background workers whose hooks change it.

- a hook from a worker, and what it changes (`crew_event`), and the jobs a live check started, forgotten
  (`wipe_test_jobs`);
- the one list of runs (`task_list`): every run there is, a job stuck on a conflict, and Rouh restarting
  onto its own new code, newest started first (`started_key`);
- the numbered work, for the page's second list (`workspace_tasks`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from . import clock, conversations, owning, runs, self_update
from .runtime_feeds_one import OneFeed

# Named separately from the manager because the callback endpoint has to know
# whether an incoming hook is telemetry before it decides how much work to do,
# and that is true even on a machine where delegation could not be loaded.
try:
    from .crew import TELEMETRY_KINDS, is_late_news, normalise_kind as crew_kind
except Exception:  # pragma: no cover - only reachable if crew.py itself is broken
    TELEMETRY_KINDS: frozenset[str] = frozenset()

    def crew_kind(raw: str) -> str:
        return (raw or "").strip().lower()

log = logging.getLogger("rouh")


async def crew_event(query: dict, body) -> dict:
    """One hook from Claude Code in a worker's worktree, and what it changes.

    Two kinds of call arrive on this one endpoint and they cost very different
    amounts. Three hooks say what became of the job: it stopped, it wants a
    person, its session ended. Those are rare, and each one is worth reading the
    worker's screen for and telling every open tab about.

    The other four say what the worker is doing right now, and a busy worker
    fires several a second. They are stored and nothing else happens: no screen
    is read, no task list is rebuilt, no broadcast is sent. The work tree picks
    them up on its own half-second beat.

    The web layer has already checked the caller is this machine
    (`rouh/web/views.py`, `crew_event`).
    """
    from .runtime import crew, Hub

    if crew is None:
        return {"ok": False, "reason": "delegation is off"}
    # The crewmate id and the kind travel in the query string, which the crew
    # manager builds itself. Without this merge both had to be recovered from
    # the body, which works but means a directory lookup per tool call.
    payload = {**dict(query), **(body if isinstance(body, dict) else {})}

    kind = crew_kind(payload.get("kind") or payload.get("hook_event_name") or "")
    if kind in TELEMETRY_KINDS:
        await crew.handle_event(payload)
        return {"ok": True, "telemetry": True}

    was = _status_before(payload)
    result = await crew.handle_event(payload)
    if result is None:
        return {"ok": True, "matched": False}

    row = result.as_dict() if hasattr(result, "as_dict") else dict(result)

    # Late news about a job that has ended, which changes nothing about it:
    # Claude Code's "waiting for your input" a minute after a job finishes, its
    # SessionEnd a second after one is stopped. handle_event leaves the job
    # alone, and so does every open page: nothing is sent.
    if was and row.get("status") == was and is_late_news(kind, was, payload):
        log.info("crew %s: late %s about an ended job, nothing sent", row.get("id"), kind)
        return {"ok": True, "late": True}

    detail = row.get("detail", "") or ""

    # What a finished job did is in its own closing message, which Claude Code
    # hands the Stop hook. That goes under its title, not the last line on its
    # screen, which for a finished job is Claude Code's mode line.
    if kind == "stop" and row.get("status") == "done":
        from .crew import closing_line

        said = closing_line(payload.get("last_assistant_message") or "")
        if said:
            detail = said
            with contextlib.suppress(Exception):
                crew.set_meta(row["id"], closing=said)

    # A worker that stops is almost always asking something, and the question is
    # only on its terminal. Read it here rather than making someone ask twice.
    if row.get("status") in ("waiting", "done"):
        try:
            seen = await crew.describe(row["id"], lines=60)
            if seen.get("asking"):
                choices = ", ".join(
                    f"{o['number']} {o['label']}" for o in (seen.get("options") or [])[:4]
                )
                detail = seen.get("question") or "waiting for an answer"
                if choices:
                    detail = f"{detail}  [{choices}]"
                row["asking"] = True
                row["question"] = seen.get("question")
                row["options"] = seen.get("options")
            else:
                detail = detail or (seen.get("last_line") or "")[:160]
        except Exception as exc:
            log.warning("could not read %s's screen: %s", row.get("id"), exc)

    log.info("crew %s -> %s%s", row.get("id"), row.get("status"),
             f" ({detail[:120]})" if detail else "")
    await Hub.broadcast({
        "type": "task",
        "id": row.get("id"),
        "status": row.get("status"),
        "title": row.get("title"),
        "detail": detail[:300],
        "asking": bool(row.get("asking")),
        "options": row.get("options") or [],
    })
    await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
    return {"ok": True}


def _status_before(payload: dict) -> str | None:
    """The status of the job a hook is about, before the hook is applied.

    Found the way handle_event finds it: by the id in the query string, or else
    by the folder Claude Code says it is working in. None when there is no such
    job, and when the lookup fails, so a hook is then handled as it always was.
    """
    from .runtime import crew

    try:
        crew_id = str(payload.get("crew") or payload.get("crew_id") or payload.get("id") or "").strip()
        mate = crew.get(crew_id) if crew_id else None
        if mate is None and payload.get("cwd"):
            mate = crew.find_by_workdir(str(payload["cwd"]))
    except Exception:
        return None
    return mate.status if mate is not None else None


async def wipe_test_jobs() -> dict:
    """Forget every finished job a live check started ("... - safe to delete").

    The checks call this when they finish, so a run leaves the task list as it
    found it. The web layer has checked the caller is this machine.
    """
    from .runtime import crew, Hub

    if crew is None:
        return {"ok": False, "reason": "delegation is off"}
    out = await crew.forget_test_jobs()
    gone = [row["id"] for row in out["removed"]]
    log.info("wiped %d test job(s), left %d", len(gone), len(out["skipped"]))
    if gone:
        # A task list only ever adds to what a tab shows, so the tabs are told
        # by name which jobs to drop. The crew has already pushed the tree.
        await Hub.broadcast({"type": "tasks_forgotten", "ids": gone})
        await Hub.broadcast({"type": "tasks", "tasks": await task_list()})
    return {"ok": True, **out}


def started_key(row: dict) -> tuple[float, str]:
    """When a job started, which is the only thing the task list is ordered by.

    The list used to move under the person's eyes: it was ordered by when each
    job last did something, so a job that printed a line jumped over one that
    was quiet, and the row they were about to click was somewhere else by the
    time they clicked. Now a row keeps the place it had when it appeared. Only
    a newer job arriving above it, or a job leaving the list, moves it.

    The id is here so two jobs started in the same instant do not swap places
    between one build of the list and the next.

    The two halves write times differently - a background job
    "2026-09-16T11:00:00+00:00", a run of the one program
    "2026-09-16T11:00:00.412Z" - so the strings are turned into seconds rather
    than compared as text. A job with no start time at all sorts last.
    """
    when = clock.moment(row.get("created_at"))
    return (when.timestamp() if when else float("-inf"), str(row.get("id") or ""))


async def task_list() -> list[dict]:
    """Every run this machine knows about, newest started first.

    One register, one query. A background worker, a run of the one program and
    anything else that runs are the same kind of thing, so this is the same
    list `check_tasks` reads and the same list the orb is drawn from, and the
    three cannot disagree (`rouh/runs.py`). Read from the database rather
    than remembered from events, because events only exist while a tab is open
    and a job started yesterday has to still be on the list.

    The crewmates are reconciled against tmux first, because a worker whose
    window has gone is only found by looking, and what that finds is written
    straight into the register.

    Each row carries its owner as well since step five: a run is an orphan
    until somebody attaches it to a task, a chat or a project, and the list is
    where that is read and changed.
    """
    from .runtime import crew

    if crew is not None:
        with contextlib.suppress(Exception):
            await crew.reconcile()
    live = {rid: OneFeed.live_of(r) for rid, r in list(OneFeed.runs.items())}

    # On a thread: every run and its owner, which held the loop - and every tab
    # with it - for 100 to 300 ms on each connect (23 October 2026).
    def listed() -> list[dict]:
        out = runs.rows(live=live)
        _how_the_dead_restart(out)
        return _the_rest_of_the_list(owning.decorate(out, "run"))

    return await asyncio.to_thread(listed)


def _how_the_dead_restart(rows: list[dict]) -> None:
    """Each of Rouh's own jobs that died, with whether its card can restart it.

    `restartable` puts the Restart button on its card, and `restarted_as` is
    the job that replaced it, once it has been restarted. Neither is in the
    register, which knows a run and not the crew's row behind it, so both are
    read off the crew in one query.
    """
    from .runtime import crew

    if crew is None or not any(r.get("status") == "lost" for r in rows):
        return
    try:
        again = crew.restarts()
    except Exception:
        log.exception("could not read which dead jobs were restarted")
        return
    for row in rows:
        rid = str(row.get("id"))
        if row.get("status") != "lost" or rid not in again:
            continue
        row["restarted_as"] = again[rid]
        row["restartable"] = not again[rid]


def _the_rest_of_the_list(out: list[dict]) -> list[dict]:
    """What goes on the task list that is not a run, and the order it all reads in.

    Two things belong on the list and are not running work: a job whose work
    will not go onto main, which has stopped and can only be moved by a person,
    and Rouh restarting onto its own new code. Both are drawn the same way
    whether the runs came from the register or from the two halves it replaced.
    """
    from .runtime import ConflictFeed

    # A job waiting on a conflict, red with its question on it. Folded into the
    # row the job already has where there is one, so a run of the program does
    # not appear twice; added as a row of its own where the job is gone, because
    # a question nobody can see is a question nobody answers.
    by_id = {str(row.get("id")): row for row in out}
    for row in ConflictFeed.rows():
        rid = str(row.get("id"))
        if (already := by_id.get(rid)) is not None:
            # Not the title. The register holds the job's own, "Feedback
            # system", and the record holds whatever `land.sh` could work out,
            # which is often only the run's short id. Folding the record over
            # the row renamed three jobs to their own ids on the task list.
            already.update({k: v for k, v in row.items() if k not in ("id", "title")})
            ConflictFeed.own_rows.discard(rid)
        else:
            out.append(row)
            ConflictFeed.own_rows.add(rid)
    # Rouh restarting onto its own new code. It is not a worker and not a run
    # of the one program, so nothing else on this list would ever carry it, and
    # a card that is on no list is a card no snapshot can correct: see
    # self_update.py for the "Updating Rouh - WORKING" that never went away.
    if (deploy := self_update.row()) is not None:
        out.append(deploy)
    out.sort(key=started_key, reverse=True)
    return out


def workspace_tasks() -> list[dict]:
    """The numbered work, for the page's second list (D45).

    Answered from the task rows, which are the truth about a task's number, its
    slug, its title and its state. The workspace on disk is read on the way
    past and reconciled into them, so a folder somebody made by hand a minute
    ago is on the list and a task nobody has written out yet has its folder
    written (`conversations.reconcile`).

    A loose chat is not here and never will be: this is numbered work, and a
    conversation that nobody has promoted has no number to be listed under.
    """
    try:
        return conversations.tasks()
    except Exception:
        log.exception("could not list the workspace's tasks")
        return []
