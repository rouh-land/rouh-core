"""The run feeds: what is running, as the task list and the orb are told of it.

- what it all costs (`spend_now`);
- a deploy of the one program, waited for and told to every tab (`watch_one_deploy`,
  `deploy_onto_a_landed_change`);
- the background workers' hooks (`crew_event`), and the one list of runs every tab is sent (`task_list`);
- the work tree the orb is drawn from (`tree_snapshot`), pushed as it changes (`TreeFeed`), with what Rouh
  itself is doing on it (`OwnWork`);
- the one program's runs and its questions, over the connection kept open to it (`OneFeed`).

A job whose work will not go onto main is `rouh/runtime_conflicts.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what this needs of the process - its tabs, its crew, its memory - is imported from `runtime` inside
the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import (clock, conflicts, conversations, costs, events, one_deploy, one_heard, one_queue, one_version, owning,
               runs, self_update, start_check)
from .config import config
from .tree import build_tree, empty_tree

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


#: How far back "today" goes for the spend figures: midnight on the owner's clock
#: (`clock.now`, else the installation's `clock.DEFAULT`), not this machine's.
def _since_midnight() -> float:
    now = clock.now()
    return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def spend_now(session_id: str = "") -> dict:
    """Tokens and money: today, this chat, and all of it.

    Three because they answer three different questions, and a person asking
    "what is this costing me" means a different one on different days.
    """
    from .runtime import memory

    today = memory.spend(since=_since_midnight())
    out = {
        "today": today,
        "all_time": memory.spend(),
        "said": {
            "today": costs.money(today["cost"]),
            "cached": int(today["cached"] * 100),
        },
    }
    if session_id:
        out["chat"] = memory.spend(session_id=session_id)
        out["said"]["chat"] = costs.money(out["chat"]["cost"])
    return out


#: The deploys being waited on, so neither they nor the work they are waiting
#: on can be collected while they are still running.
_watching_a_deploy: set = set()


async def _announce_one_deploy(work: "asyncio.Task[dict]") -> None:
    """Wait for the deploy and tell every open tab what happened to it."""
    from .runtime import Hub, one

    try:
        done = await work
    except Exception:
        log.exception("deploying the one program failed")
        done = {"ok": False, "log": "",
                "error": "Deploying the one program failed. The server's log says why."}
    await Hub.broadcast({"type": "one_deploy", "ok": bool(done.get("ok")),
                         "error": done.get("error") or ""})
    # The commit the program reports now, asked of the program itself, so what
    # the chip says after a deploy is what is serving and not what was hoped
    # for. A deploy that failed sends it too: the two commits are then as far
    # apart as they were, which is exactly the point.
    with contextlib.suppress(Exception):
        if shown := await one_version.snapshot(one):
            await Hub.broadcast({"type": "one_version", **shown})


async def deploy_onto_a_landed_change(sha: str, files: list[str]) -> str:
    """Deploy onto a change a run of the one program has just put on main.

    The person's standing policy, and there is no approval step in it: work
    that passes its tests is committed, pushed to main and deployed from there
    without anybody being asked. So this is called by ``one_jobs.OneLander``
    the moment a run in the space "rouh" lands, and what it returns is the
    record of what was deployed, which goes on the card and is said out loud.

    **Both services, every time, whatever the change touched.** Two of them
    come out of this one repository, and this used to deploy the one program
    only when a file under ``one/`` had changed, on the reasoning that nothing
    else could have affected it. It is not true: the two share this repository,
    and a program left on an older commit of it is a program whose checkout
    disagrees with the Rouh talking to it. Every automatic deploy between
    6edd106 and 7596716 moved Rouh alone, and the one program sat four
    commits behind with nothing on any screen saying so. One script now moves
    both, in one go, onto the one commit (``update-all.sh``).

    ``files`` is still taken, because the lander has the list and a later
    reader will want it in the log, but nothing here decides anything by it.
    That decision was the bug.
    """
    from .runtime import deployer

    if not config.enable_self_update:
        # Rouh will not restart itself on this machine, which is what a test
        # and a laptop are. The one program still catches up, through its own
        # half, started and let go of: the tabs hear how it went through
        # `_announce_one_deploy`, as they do for the button under the chip.
        said = []
        try:
            work = deployer.start()
        except one_deploy.AlreadyDeploying:
            said.append("the one program was already being deployed")
        else:
            watching = asyncio.create_task(_announce_one_deploy(work))
            _watching_a_deploy.add(watching)
            watching.add_done_callback(_watching_a_deploy.discard)
            said.append("the one program is being deployed")
        said.append("Rouh was not restarted onto it, because self-update is off here")
        return "; ".join(said)
    try:
        one_deploy.start_deploy(config)
    except one_deploy.AlreadyDeploying as exc:
        # Two runs finishing seconds apart. The deploy already going fetches
        # main, so it carries this change too; a second one would only be two
        # git commands racing over the same checkout.
        return f"Rouh is already restarting, and takes this with it ({exc})"
    except Exception as exc:
        log.exception("neither service could be deployed onto %s", sha or "the change")
        return f"nothing could be deployed onto it: {exc}"
    # The card for it, on every open tab, the same one `deploy_myself` puts
    # there. `start_deploy` wrote the row; this is only what sends it, so a
    # screen being looked at while a run lands a change shows the deploy
    # rather than nothing at all.
    with contextlib.suppress(Exception):
        await self_update.push()
    return (f"the one program and Rouh are both being put on {sha or 'main'}; "
            "Rouh is restarting onto it")


def watch_one_deploy(work: "asyncio.Task[dict]") -> None:
    """Keep a deploy of the one program, and tell every tab how it went.

    Kept until it is done: the event loop holds nothing but a weak reference to
    a task, and a deploy collected half way through would leave the button
    saying "Deploying..." in every open tab for ever.
    """
    watching = asyncio.create_task(_announce_one_deploy(work))
    _watching_a_deploy.add(watching)
    watching.add_done_callback(_watching_a_deploy.discard)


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


#: The lists after a handshake being built now, by what they are, for `_built_once`.
_BUILDING: dict[tuple, asyncio.Future] = {}


async def _built_once(key: tuple, make):
    """`await make()`, shared by every tab that asks for the same list while it is being built.

    Only while it is being built: a list asked for after it came back is built again, so no tab
    is handed one older than what it would have read itself. Each tab makes its own message
    of what comes back (`after_ready`'s `said`) and changes nothing inside it."""
    fut = _BUILDING.get(key)
    if fut is None:
        fut = asyncio.ensure_future(make())
        _BUILDING[key] = fut

        def gone(done, key=key):
            if _BUILDING.get(key) is done:
                _BUILDING.pop(key, None)

        fut.add_done_callback(gone)
    return await asyncio.shield(fut)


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


async def remember_what_it_changed(run_id: str) -> None:
    """A run's diff, written down as the artifact it is.

    What a run did to the files is the first thing anybody wants of a finished
    run, and until step five it was a question asked of git every time somebody
    wondered. It is an artifact: kind `diff`, owned by the run and made by the
    run. Owned is the word that matters - it travels with the run, so attaching
    a run to a task puts its diff under that task without anything being
    copied, and detaching takes it back.

    Asked of whichever half actually ran it, once, when it ends. Never a
    reason a job fails: a diff that cannot be read is a diff that is not
    written down.
    """
    from .runtime import crew, one

    try:
        if runs.is_one_run(run_id):
            got = await one.ask("run", run=run_id, entries=0)
            row = (got or {}).get("run") or {}
            changes = {"files": row.get("files") or [], "in_main": row.get("landed")}
        elif crew is not None:
            changes = await crew.changes(run_id)
        else:
            return
        await asyncio.to_thread(owning.record_diff, run_id, changes)
    except Exception:
        log.debug("could not write down what run %s changed", run_id, exc_info=True)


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


def tree_snapshot() -> dict:
    """The work tree as it is this instant, built from the one register.

    Built every time rather than kept in memory, for the same reason the task
    list is read from the database: a tab that has just opened must not see a
    different world from one that has been open all day, and a restart must not
    lose the shape.
    """
    try:
        return _with_conflicts(_tree_from_the_register(time.time()))
    except Exception:
        log.exception("could not build the work tree")
        return empty_tree()


def _tree_from_the_register(now: float) -> dict:
    """The orb's tree, with its shape taken from `run.parent_run_id` and nothing else.

    A spike is a top-level run, a branch is a run with a parent, and a run that
    is waiting is the red NEEDS YOU node - all from the one register the task
    list and `check_tasks` are answered from, so the orb can no longer show a
    job neither of them has heard of.

    Two things are grafted onto that shape and neither of them is a run. The
    twigs are the tool calls inside each run, which come from that run's own
    hooks because a step is not a run and was never in the register, with
    the effort each run says it thinks at beside them. And Rouh's own work
    hangs straight off the core, because Rouh is the core and not a job it
    started.
    """
    from .runtime import crew, Turns

    hooks = [build_tree(crew.tree_events(now=now), now=now)] if crew is not None else []
    if OneFeed.tree:
        hooks.append(OneFeed.tree)
    twigs: dict[str, list] = {}
    efforts: dict[str, str] = {}
    for built in hooks:
        for run_id, calls in runs.twigs_of(built).items():
            twigs.setdefault(run_id, []).extend(calls)
        efforts.update(runs.efforts_of(built))

    out = runs.tree(now, twigs=twigs, efforts=efforts)
    own = build_tree([], now=now, own_events=OwnWork.events(), own_state=OwnWork.state)
    out["children"] = list(own.get("children") or []) + list(out.get("children") or [])
    if out["state"] != "waiting" and own.get("state") == "waiting":
        out["state"] = "waiting"
    elif out["state"] != "waiting" and OwnWork.state:
        out["state"] = OwnWork.state
    # Rouh's own line is the page's to draw, but which chat it is answering in,
    # and that chat's task, are the server's to know: the newest turn running.
    turns = list(Turns.running.values())
    if turns:
        said = runs.chat_words(turns[-1].chat)
        if said:
            out["self"] = said
    return out


def _with_conflicts(tree: dict) -> dict:
    """Put every job whose work will not go onto main on the orb, once each.

    A job stuck on a conflict is not running any more, so nothing else would put
    it on the orb, and the orb is the one place a person is told that something
    must not be left alone. A waiting node draws red and dashed with the words
    NEEDS YOU against it, which is what the whole of this is for.

    Once each is the other half of it. The register often still holds the run
    that raised the conflict, so the job is already a spike, and adding the
    conflict as a second one drew the same job twice: once under its title and
    once under its short id. On 22 September 2026 three jobs drew five NEEDS
    YOU between them that way, and answering a conflict took away one of each
    pair and left the other. So a conflict is folded onto its job's spike where
    there is one, keeping the job's own title as the label, and is a spike of
    its own only where the register has nothing to fold it onto.
    """
    from .runtime import ConflictFeed

    try:
        records = ConflictFeed.waiting()
    except Exception:
        log.exception("could not put the conflicts on the work tree")
        return tree
    if not records:
        return tree
    children = [dict(node) for node in (tree.get("children") or [])]
    spikes = {str(node.get("id")): node for node in children}
    extra: list[dict] = []
    for node in conflicts.tree_nodes(records):
        already = spikes.get(str(node.get("run") or ""))
        if already is None:
            # No run for it in the register: the job is gone, or aged out of
            # the tree's window, and a question nobody can see is a question
            # nobody answers. Its label is the register's title where there
            # still is a row, because "a6aa24af" is not the name of anything.
            row = runs.get(str(node.get("run") or ""))
            if row is not None and row.title:
                node["label"] = row.title[:60]
            extra.append(node)
            spikes[str(node["id"])] = node
            continue
        already.update(state="waiting", conflict=node["conflict"],
                       detail=node["detail"], asking=node["detail"],
                       what=node["what"])
    out = dict(tree)
    out["children"] = children + extra
    out["state"] = "waiting"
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


class OneFeed:
    """The one program's runs on the orb, and its questions put to the person out loud.

    One connection kept open to the program: its work tree, which is added to
    Rouh's own so the orb draws its runs like any other job, and every
    question a run is waiting on, which Rouh says out loud in the tab being
    looked at, once, when nobody is talking. The phone is told as well, by the
    program, so a question nobody hears here still finds the person.
    """

    tree: dict = {}
    announced: set[str] = set()
    waiting: dict[str, dict] = {}
    #: Every question the program has open, or None until it has said.
    questions: list[dict] | None = None
    tasks: list[asyncio.Task] = []
    #: The program's runs, for the task list, and what each last showed there.
    runs: dict[str, dict] = {}
    shown: dict[str, tuple] = {}
    #: Reports a finished run Rouh started (``one_jobs.OneLander``), when on.
    lander = None
    #: What the program last said it was, so a restart into different code is
    #: pushed to every open tab rather than waiting for somebody to reload.
    build: tuple | None = None
    #: Whether the program has been asked, once a start, for the space of every run
    #: it holds, so the runs kept before runs had a kind are given theirs.
    kinds_asked: bool = False

    @classmethod
    async def kinds_of_old_runs(cls) -> None:
        """Which half of Metabolism each run is on, for runs that never said.

        A run of the program in Rouh's checkout from before 14 October 2026 has
        nothing on its row to say whether it changed Rouh or did the person's
        work (`0152_run_kind`). The program still knows the space each one was
        started in, so it is asked for all of them once, and only the runs with
        no kind are written. Never a reason anything else fails.
        """
        from .runtime import _announce_tasks, one

        try:
            got = await one.ask("runs", limit=100000)
            done = await asyncio.to_thread(runs.kinds_from_program, (got or {}).get("runs") or [])
        except Exception:
            log.debug("could not ask the program which space its runs were in", exc_info=True)
            done = 0
        # And the runs kept as everyday work that were work on Rouh: its own tasks, the
        # Robot chat, a change to its code (Petar, 28 November 2026).
        try:
            moved = await asyncio.to_thread(runs.mutations_from_work)
        except Exception:
            log.exception("could not move Rouh's own runs to Mutations")
            moved = 0
        if moved:
            log.info("moved %d runs of work on Rouh to Mutations", moved)
        done += moved
        if done:
            log.info("gave %d older runs their half of Metabolism from the program's spaces", done)
            await _announce_tasks()

    @classmethod
    async def on_hello(cls, hello: dict) -> None:
        from .runtime import Hub, one

        build = (hello.get("version"), hello.get("commit"))
        if build == cls.build:
            return
        cls.build = build
        with contextlib.suppress(Exception):
            if shown := await one_version.snapshot(one):
                await Hub.broadcast({"type": "one_version", **shown})

    @classmethod
    def on_tree(cls, tree: dict) -> None:
        if tree != cls.tree:
            cls.tree = tree or {}
            cls.register_subagents(cls.tree)
            TreeFeed.poke()

    @classmethod
    def register_subagents(cls, tree: dict) -> None:
        """The sub-agents inside the program's runs, as runs of their own.

        The program sends its work tree already built, and a sub-agent inside
        one of its runs appears there and nowhere else - the runs feed knows
        nothing about it. So it is read off the tree once, here, and written
        into the register with its parent's id on it, which is what makes the
        orb draw it as a branch of that run rather than as a spike of its own.
        """
        def walk(node: dict, parent: str) -> None:
            for child in node.get("children") or ():
                if child.get("kind") != "subagent":
                    continue
                agent = str(child.get("id") or "")
                if not agent:
                    continue
                with contextlib.suppress(Exception):
                    runs.sub_run(parent, agent,
                                 title=str(child.get("label") or "sub-agent"),
                                 at=child.get("opened_at"))
                    if child.get("state") not in ("running", "waiting"):
                        runs.sub_done(agent, at=child.get("closed_at"),
                                      state="failed" if child.get("state") == "failed"
                                      else "done")
                walk(child, agent)

        for run_node in (tree or {}).get("children") or ():
            walk(run_node, str(run_node.get("id") or ""))

    @staticmethod
    def live_of(run: dict) -> dict:
        """What of a program's run is the program's to say on its row: whether a terminal has it
        open, whether its work landed, whether its last turn ended well, and why it ended
        (`runs.task_row`)."""
        return {"terminal": run.get("terminal"), "landed": run.get("landed"),
                "saved": run.get("saved"), "ended_why": start_check.ended_why(run),
                "succeeded_at": run.get("succeeded_at")}

    @classmethod
    async def on_runs(cls, run_list: list, full: bool = False) -> None:
        """Every run on connecting, then each one that changed, onto the task list.

        The name is `run_list` rather than `runs` because `runs` is the
        register this writes into (`rouh/runs.py`), which is the one place
        every kind of running work is kept since the object model was turned on.
        """
        from .runtime import _announce_tasks, Hub, RunSummaries

        if full:
            cls.runs = {r["id"]: r for r in run_list if r.get("id")}
            for run in cls.runs.values():
                one_queue.note_run(run)
                runs.one_run(run)
                # Queued already when Rouh came up: its chat was told by the Rouh before
                # (or the wait is old news), so only its start is still to be said.
                if run.get("state") == "queued" and run.get("queued_because"):
                    cls.queue.see(run, now=time.time() + one_queue.SETTLE * 10)
            await _announce_tasks()
            if not cls.kinds_asked:
                cls.kinds_asked = True
                cls.tasks.append(asyncio.create_task(cls.kinds_of_old_runs()))
            return
        for run in run_list:
            if not run.get("id"):
                continue
            if run["id"] not in cls.runs:
                # A run seen for the first time is one just started, from here or
                # from anywhere else the program is asked (`rouh/events.py`).
                events.started("run", str(run["id"]), actor=cls.starter(run), source="server",
                               owner=True, props={"agent": str(run.get("agent") or "")[:40],
                                                  "space": str(run.get("space") or "")[:80]})
                cls.turn_from[str(run["id"])] = time.time()
            cls.runs[run["id"]] = run
            RunSummaries.want(run["id"])
            one_queue.note_run(run)
            cls.tell_queue(cls.queue.see(run))
            if run.get("state") == "queued" and run.get("queued_because"):
                cls._spawn(cls._queue_later(str(run["id"])))
            # The register first, so the row the tab is told is read back out
            # of the one place the task list and check_tasks are answered from
            # and cannot say anything different from either of them.
            runs.one_run(run)
            row = runs.row_for(run["id"], live=cls.live_of(run))
            if row is None:
                continue
            row = owning.decorate([row], "run")[0]
            # A run changes with every tool call; its line on the list only
            # when what the line says changes. Whether its terminal is open,
            # and whether the person archived it, are on the line too, so both
            # are part of what "changed" means.
            key = (row["status"], row["title"], row["detail"], row["summary"], row["archived"], row["terminal"],
                   row.get("landed"), row.get("ended_why"))
            if cls.shown.get(run["id"]) == key:
                continue
            cls.shown[run["id"]] = key
            # "idle" is in here beside the three endings because a turn that
            # ended is when a run's diff is worth writing down, whether or not
            # the run itself is over. It used to be covered by "done", which is
            # what a run that had finished its turn was called.
            if row["status"] in ("done", "idle", "failed", "lost", "reaped"):
                asyncio.create_task(remember_what_it_changed(str(run["id"])))
            with contextlib.suppress(Exception):
                await Hub.broadcast({"type": "task", **row})

    #: When each run's current turn began, for how long the turn took.
    turn_from: dict[str, float] = {}
    #: Which queued runs' chats have been told so, and what (`rouh/one_queue.py`).
    queue = one_queue.Watch()

    @classmethod
    async def _queue_later(cls, run_id: str) -> None:
        """Tell a queued run's chat once it has waited `one_queue.SETTLE` seconds.

        By then the start that asked for it has written down which chat it came from
        (`runs.came_from`), which it does only after the program has answered.
        """
        await asyncio.sleep(one_queue.SETTLE + 0.5)
        cls.tell_queue(cls.queue.due(run_id))

    @classmethod
    def tell_queue(cls, notes: list[tuple[str, str]]) -> None:
        for run_id, text in notes:
            cls._spawn(cls._say_in_its_chat(run_id, text))

    @classmethod
    def _spawn(cls, work) -> None:
        """A small piece of the feed's work, kept so a stop cancels it, the finished ones let go."""
        cls.tasks = [t for t in cls.tasks if not t.done()]
        cls.tasks.append(asyncio.create_task(work))

    @classmethod
    async def _say_in_its_chat(cls, run_id: str, text: str) -> None:
        """One note about a queued run, in the chat that started it, as one of Rouh's messages.

        Kept like a finished job's notice (`Memory.add_notice`): drawn at once on every tab in
        that chat, read back with it afterwards, never sent to the model. A run no conversation
        started has nowhere to be told, and its row on the Runs list says it is queued.
        """
        from .runtime import Hub, memory

        try:
            chat = await asyncio.to_thread(runs.report_chat, run_id)
            if not chat:
                return
            row = await asyncio.to_thread(memory.add_notice, chat, text)
        except Exception:
            log.exception("could not tell run %s's chat about its place in the queue", run_id)
            return
        if row is None:
            return
        log.info("run %s: %s", run_id, text[:160])
        with contextlib.suppress(Exception):
            await Hub.broadcast({"type": "transcript_add", "role": "assistant", "text": text,
                                 "ts": time.time(), "chat": chat, "id": row, "notice": True})

    @classmethod
    def starter(cls, run: dict) -> str:
        """Who set a run going: Rouh, from its own device, or the person, from anywhere else."""
        one = getattr(cls.lander, "one", None)
        device = getattr(one, "device_id", None)
        return "rouh" if device and run.get("by") == device else "person"

    @classmethod
    def on_entry(cls, entry: dict) -> None:
        from .runtime import pulse

        if cls.lander is not None:
            cls.lander.on_entry(entry)
        # A run whose turn's work was saved, or that ended: the heartbeat hears it
        # (`heartbeat.Heartbeat.run_finished`), once per ending.
        from .one_jobs import turn_over

        if turn_over(entry):
            run = cls.runs.get(str(entry["run"])) or {}
            how = {"work.landed": "finished, its work saved", "work.nothing-new": "finished",
                   "work.not-landed": "finished, and its work could not be saved",
                   "agent.stopped": "stopped", "agent.pause-ended": "stopped waiting",
                   "run.ended": "ended"}.get(entry["kind"], "ended")
            pulse.run_finished(str(entry["run"]), str(run.get("title") or ""), how=how,
                               kind="run of the one program")
            # Each ending of a turn of it, with the time since the one before, so the
            # times add up to the run's working time (`rouh/events.py`).
            rid = str(entry["run"])
            began = cls.turn_from.pop(rid, None) or runs._epoch(run.get("started_at")
                                                                 or run.get("requested_at"))
            events.emit("run.finished", actor=cls.starter(run), source="server", object_type="run",
                        object_id=rid, owner=True,
                        duration_ms=(time.time() - began) * 1000 if began else None,
                        props={"outcome": str(entry.get("kind") or "")[:40]})

    @classmethod
    async def on_questions(cls, questions: list) -> None:
        from .runtime import desk, pulse

        # Every open question, for the decisions (`decision_sources.RunSource`).
        cls.questions = [dict(q) for q in questions if isinstance(q, dict)]
        desk.poke()
        if any(q.get("id") not in cls.announced for q in cls.questions):
            # A run of the program waits on the person: the heartbeat looks (`look_soon`).
            pulse.look_soon()
        cls.waiting = {q["id"]: q for q in questions if q.get("id") not in cls.announced}
        await cls.say_waiting()

    @classmethod
    async def say_waiting(cls) -> None:
        from .runtime import announce, conversation_busy

        for qid, q in list(cls.waiting.items()):
            if conversation_busy():
                return
            call = f" The call: {q['detail']}." if q.get("detail") else ""
            choices = q.get("choices") or {}
            if choices.get("yes") and choices.get("no"):
                # A choice rather than a permission: the words say what a yes does,
                # and a yes may spend the person's money.
                note = (f'[A run in the one program is waiting for the person: "{q.get("text")}"'
                        f"{' What stopped it: ' + q['detail'] + '.' if q.get('detail') else ''} "
                        f"Its question is {qid}. Ask the person in one short sentence: "
                        f'"{choices["yes"]}" or "{choices["no"]}"? When they answer, call '
                        f'one_answer with yes for "{choices["yes"]}" or no for "{choices["no"]}". '
                        "Only with their own answer; never answer it yourself.]")
            else:
                note = (f'[A run in the one program is waiting for the person: "{q.get("text")}"'
                        f"{call} Its question is {qid}. Ask the person in one short sentence "
                        "whether to allow it, and when they answer, call one_answer with their "
                        "answer. Do not answer it yourself.]")
            # In the thread that run was started from, like everything else a
            # run says: a question is the run needing something, and it belongs
            # beside the request that made it.
            if await announce(note, runs.reports_to(str(q.get("run") or ""))):
                cls.announced.add(qid)
                cls.waiting.pop(qid, None)

    @classmethod
    def start(cls, codex_key: str = "") -> None:
        from .runtime import one

        cls.tasks = [
            asyncio.create_task(one.watch(on_tree=cls.on_tree, on_questions=cls.on_questions,
                                          on_runs=cls.on_runs, on_entry=cls.on_entry,
                                          on_hello=cls.on_hello, codex_key=codex_key,
                                          heard=one_heard.heard())),
            asyncio.create_task(cls._again()),
        ]

    @classmethod
    async def _again(cls) -> None:
        """A question that could not be said because someone was talking is tried again."""
        while True:
            await asyncio.sleep(5.0)
            with contextlib.suppress(Exception):
                await cls.say_waiting()

    @classmethod
    async def stop(cls) -> None:
        for task in cls.tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        cls.tasks = []


class TreeFeed:
    """Pushes the tree to every open tab as soon as something in it changes.

    Everything the tree is built from pokes it when it changes: a worker's
    hook, a job being created, stopped or found dead, one of Rouh's own tool
    calls starting or ending, Rouh starting or stopping work. A poke wakes
    the loop, which gathers for a moment - tool calls fire in bursts of tens a
    second, and a burst should be one message, not one each - then builds the
    tree and sends it if it differs from the last one sent. A change reaches
    the page in about a tenth of a second.

    It used to be a beat, building the tree twice a second whether or not
    anything had changed, so a job stopped just after one beat waited for the
    next. A slow beat is kept for the changes no event announces: a finished
    node leaving the tree a moment after it closed, or a node closed because it
    has been open far too long. Nothing is sent while no tab is open.
    """

    #: How long to gather further changes after the first poke, in seconds.
    gather = 0.06
    #: The beat, for changes with no event behind them.
    interval = 1.0
    last: dict | None = None
    task: asyncio.Task | None = None
    _wake: asyncio.Event | None = None
    _home: asyncio.AbstractEventLoop | None = None

    @classmethod
    def poke(cls) -> None:
        """Something the tree is built from has changed. Safe from any thread."""
        wake, home = cls._wake, cls._home
        if wake is None or home is None or home.is_closed():
            return
        try:
            here = asyncio.get_running_loop()
        except RuntimeError:
            here = None
        if here is home:
            wake.set()
        else:
            with contextlib.suppress(RuntimeError):
                home.call_soon_threadsafe(wake.set)

    @classmethod
    def start(cls) -> None:
        if cls.task is None or cls.task.done():
            cls._home = asyncio.get_running_loop()
            cls._wake = asyncio.Event()
            cls.task = asyncio.create_task(cls._loop())

    @classmethod
    async def stop(cls) -> None:
        if cls.task is not None:
            cls.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls.task
            cls.task = None
        cls._wake = None
        cls._home = None

    @classmethod
    async def _loop(cls) -> None:
        wake = cls._wake
        while True:
            try:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(wake.wait(), timeout=cls.interval)
                if wake.is_set():
                    await asyncio.sleep(cls.gather)
                    wake.clear()
                await cls.push()
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - the feed must never kill the app
                log.exception("the work tree feed stumbled; continuing")

    @classmethod
    async def push(cls) -> None:
        """Send the tree to every open tab, if it differs from the last one sent."""
        from .runtime import Hub

        if not Hub.sockets:
            # Nobody is looking. Forget what was last sent so the next tab to
            # open is pushed a tree rather than waiting for the next change.
            cls.last = None
            return
        # On a thread: it reads the run register, and on the loop it held every
        # tab - and the answer being streamed to it - several times a second
        # while anything was running, Rouh's own turn included (23 October 2026).
        tree = await asyncio.to_thread(tree_snapshot)
        if tree == cls.last:
            return
        cls.last = tree
        await Hub.broadcast({"type": "tree", "tree": tree, "now": time.time()})


class OwnWork:
    """What Rouh itself is doing, as tree events.

    The work tree is built from Claude Code hooks, and those only exist inside a
    delegated worker. Rouh's own turn - thinking, searching the web, running
    code, putting something on screen - fires no hooks at all, so none of it
    reached the tree and asking for a search changed nothing on screen.

    Every `tool_start` and `tool_end` the turn already emits to the browser is
    recorded here on the way past, in the shape `tree.build_tree` reads. One
    interception point rather than a second reporting path.
    """

    _events: list[dict] = []
    state: str | None = None
    LIMIT = 400

    @classmethod
    def note(cls, message: dict) -> None:
        kind = message.get("type")
        if message.get("where") != "rouh":
            return
        if kind == "tool_start":
            payload = {"tool_use_id": message.get("id"), "tool_name": message.get("name")}
            # What the call is doing, in words, written where it started. Only
            # these words are kept for the orb, never the call's input.
            for key in ("what", "detail"):
                if message.get(key):
                    payload[key] = message[key]
            # A call made inside one of Rouh's own subagents says which one,
            # and the tree hangs it off that branch rather than off the core.
            if message.get("agent_id"):
                payload["agent_id"] = message["agent_id"]
            cls._events.append({"kind": "PreToolUse", "at": time.time(), "payload": payload})
        elif kind == "tool_update":
            # Anthropic's own tools start before their input has streamed in,
            # so a web search is first only "Searching the web" and learns its
            # query a moment later.
            cls._events.append({
                "kind": "ToolUpdate", "at": time.time(),
                "payload": {"tool_use_id": message.get("id"),
                            "tool_name": message.get("name"),
                            "what": message.get("what"),
                            "detail": message.get("detail")},
            })
        elif kind == "tool_end":
            payload = {"tool_use_id": message.get("id"),
                       "tool_name": message.get("name"),
                       "is_error": not message.get("ok", True)}
            if message.get("agent_id"):
                payload["agent_id"] = message["agent_id"]
            cls._events.append({"kind": "PostToolUse", "at": time.time(), "payload": payload})
        elif kind in ("permission_ask", "permission_done"):
            # A tool call stopped to ask the person something. On the orb that
            # is the same thing a worker asking is: the node goes red and
            # dashed and says NEEDS YOU, which is the one state on the orb
            # that must never be left alone. Drawn on the call's own node
            # rather than as a node of its own, because it is that call that
            # is waiting.
            if not message.get("call_id"):
                return
            cls._events.append({
                "kind": "ToolWaiting", "at": time.time(),
                "payload": {"tool_use_id": message.get("call_id"),
                            "waiting": kind == "permission_ask",
                            "what": message.get("question") or ""},
            })
        elif kind in ("subagent_start", "subagent_end"):
            # Rouh's own subagent (rouh/subagent.py), said in the shape the
            # tree already reads for a worker's sub-agents, so it draws as a
            # branch with its own tool calls on it.
            payload = {"agent_id": message.get("id")}
            if message.get("label"):
                payload["agent_type"] = message["label"]
            cls._events.append({
                "kind": "SubagentStart" if kind == "subagent_start" else "SubagentStop",
                "at": time.time(), "payload": payload,
            })
        else:
            return
        if len(cls._events) > cls.LIMIT:
            del cls._events[: len(cls._events) - cls.LIMIT]
        # The page should see it now, not on the next beat.
        TreeFeed.poke()

    @classmethod
    def events(cls, *, window: float = 300.0) -> list[dict]:
        cutoff = time.time() - window
        return [e for e in cls._events if e["at"] >= cutoff]
