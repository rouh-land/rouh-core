"""What was shared with somebody by a link moves into their own Rouh, once this Rouh knows which one is theirs.

‹owner›, 2 January 2027, of a trip: "I shared a trip with Maria, she did receive the mail and was able to open it in the browser.
However, the native app when I opened the trip internal app functionality, this shared trip is not there for her. So it don't
join her profile inside, she can only access it through my link… which is not ideal".

The phone app is the person's own Rouh, and a share opened from a link is kept in this one, under a guest's record that their
Rouh never hears of. What is shared goes straight into their Rouh only when this Rouh knows whose a connection is
(`watch_link.rouh_for`), and a share made before that stayed a link for ever. So every few minutes each trip and each watch
list that is still a link is looked at again, and given to the Rouh of the very person it is shared with (`travel_link.move`,
`watch_link.move`). Nothing is shared anew: it is the same share, with the same rights, and nobody else's.

It is quiet: nobody is told, here or there. A Rouh from before this does not know the message and refuses it, one that is off
does not answer, and the share stays the link it was until a later look.
"""
from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger("rouh.shared_home")

#: Between two looks, how long a Rouh that is off or that refused is left alone, and the most shares one look reads.
EVERY, AGAIN, MOST = 180, 1200, 500


def waiting() -> list[tuple]:
    """(the share, whose it is, the Rouh of the person it is for) for each that is a link and could be in their own Rouh."""
    from . import travel_share, watch_link, watchlist
    from .models import LinkPeer, PageGuest

    orgs = {p.org_id for p in LinkPeer.objects.filter(state="connected")[:200] if watch_link.usable(p)}
    out, known = [], {}
    if not orgs:
        return out
    for prefix in (travel_share.PREFIX, watchlist.PREFIX):
        for g in PageGuest.objects.filter(org_id__in=orgs, via="", rel__startswith=prefix).order_by("-created_at")[:MOST]:
            key = (g.org_id, g.user_id, g.email)
            if key not in known:
                known[key] = watch_link.rouh_for(travel_share.Own(g.org_id, g.user_id), g.email)
            if known[key] is not None:
                out.append((g, travel_share.Own(g.org_id, g.user_id), known[key]))
    return out


class Mover:
    """The loop."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._not_before: dict[str, float] = {}

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _run(self) -> None:
        await asyncio.sleep(45)
        while True:
            try:
                await self.look()
            except Exception:
                log.exception("what is shared by a link could not be looked at")
            await asyncio.sleep(EVERY)

    async def look(self) -> int:
        """One look: how many went into their person's own Rouh."""
        from . import travel_link, travel_share, watch_link

        moved, now = 0, time.time()
        self._not_before = {k: v for k, v in self._not_before.items() if v > now}
        for g, who, peer in await asyncio.to_thread(waiting):
            if g.token in self._not_before:
                continue
            try:
                done = await (travel_link if travel_share.is_trip(g.rel) else watch_link).move(who, g.token, peer)
            except Exception:
                log.exception("something shared by a link could not go into %s", peer.label)
                done = False
            if done:
                moved += 1
                log.info("%s is in the Rouh of whom it is shared with now (%s)", g.rel, peer.label)
            else:
                self._not_before[g.token] = now + AGAIN
        return moved


__all__ = ["Mover", "waiting"]
