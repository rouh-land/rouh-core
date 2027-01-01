"""What it all costs: the tokens and the money, today, in one chat and altogether (`spend_now`).

`rouh/runtime_feeds.py` gives the names here to `runtime`, and what this needs of the process is imported
from `runtime` inside the function that uses it, as it says.
"""
from __future__ import annotations

from . import clock, costs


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
