"""A deploy of the one program, waited for and told to every tab (`watch_one_deploy`), and the deploy that
follows a change a run has put on main (`deploy_onto_a_landed_change`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from . import one_deploy, one_version, self_update
from .config import config

log = logging.getLogger("rouh")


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
