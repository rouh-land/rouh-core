"""The work tree the orb is drawn from (`tree_snapshot`), pushed to every tab as it changes (`TreeFeed`).

The program's runs (`OneFeed`) and Rouh's own work (`OwnWork`) poke the feed here when they change, and the
tree is built out of both, so those two import this module and this reaches them through `runtime`.

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import conflicts, runs
from .tree import build_tree, empty_tree

log = logging.getLogger("rouh")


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
    from .runtime import crew, OneFeed, OwnWork, Turns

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
