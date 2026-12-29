"""The month's report to the Gene Pool: the owner's one answer to whether it may be sent
(`usage_choice`, `set_usage`), and the banded share of use of each gene this Rouh gave or installed,
which is all of it that leaves (`report`).
"""
from __future__ import annotations

import json
import logging

from .genepool_wire import _m, _now, call, membership, on

log = logging.getLogger("rouh.genepool")

SHARE_BANDS = ((0.01, "<1%"), (0.05, "1-5%"), (0.15, "5-15%"), (2.0, "15%+"))
DAYS_BANDS = ((3, "1-3"), (10, "4-10"), (20, "11-20"), (99, "21+"))
MINUTES_BANDS = ((0, "0"), (30, "1-30"), (120, "31-120"), (10 ** 9, "120+"))


def _band(value, bands) -> str:
    for most, name in bands:
        if value <= most:
            return name
    return bands[-1][1]


#: The owner's one answer to "tell the Pool how much you use these genes?", in `user_settings`.
USAGE = "gene_pool_usage"
#: What the page asks, once (185-07, item 11, Rouh's recommendation "ask once when joining").
USAGE_WORDS = {
    "head": "Tell the Gene Pool how much you use these genes?",
    # Shorter, with "it" named, and who can tell it is you said plainly (trials 1566-1568, 15 December 2026).
    "why": "Once a day your Rouh can send the Pool rough figures for each gene you got from it or gave to it: "
           "how much you use it (such as \"1-5% of what you do\") and whether you marked it Essential, Useful "
           "or Not for me. It helps the people who made a gene see which are worth improving. The figures carry "
           "your Rouh's name in the Pool, so someone who knows that name can tell they are yours; your own name, "
           "your words and your work are never sent.",
    "yes": "Yes, share how much I use them",
    "no": "No, don't share",
    "later": "Right now nothing is shared, until you answer. Asked once; you can change it here any time.",
}


def usage_choice(who) -> str:
    """"yes", "no", or "" when the owner was never asked. Never raises."""
    from .models import UserSetting

    try:
        value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=USAGE)
                 .values_list("value", flat=True).first())
        got = json.loads(value) if value else {}
    except Exception:  # noqa: BLE001 - not chosen
        log.exception("the gene pool's usage answer could not be read")
        return ""
    chose = got.get("chose") if isinstance(got, dict) else ""
    return chose if chose in ("yes", "no") else ""


def usage_shared(org: str, owner) -> bool:
    """Whether the daily usage report may leave: the owner's yes, else only on the Creator Rouh,
    where it went before this was asked (185-07, item 11, 15 December 2026)."""
    chose = usage_choice(owner)
    if chose:
        return chose == "yes"
    try:
        from . import lean

        return lean.preset(org) == "creator"
    except Exception:  # noqa: BLE001 - cannot be told: it waits
        return False


def set_usage(who, share: bool) -> dict:
    from .models import UserSetting

    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=USAGE,
                     value=json.dumps({"chose": "yes" if share else "no", "at": _now()}), updated_at=_now())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    # The line under it says what is now on; this only says the press was kept (trial 1568: said twice).
    return {"ok": True, "said": "Saved: sharing is on." if share else "Saved: nothing is shared."}


def report(org: str, owner) -> dict:
    """This month's relative use of every gene this Rouh gave or installed, banded, with its owner's
    mark and the model's score: all that leaves about use. One voice a Rouh: the owner's."""
    from . import geneuse

    mem = membership(org)
    if mem is None or mem.status != "member" or not on(org):
        return {"kept": 0}
    if not usage_shared(org, owner):
        return {"kept": 0, "waiting": "the owner has not said yes"}
    month = geneuse.month_of(owner)
    t = geneuse.totals(owner)
    # bounded: the genes one person marked, one row a gene
    marks = dict(_m().GeneMark.objects.filter(org_id=org, user_id=str(owner.user_id)).values_list("gene_key", "mark"))
    # bounded: one person's month, one row a gene
    evals = {e.gene_key: e for e in _m().GeneEval.objects.filter(org_id=org, user_id=str(owner.user_id), month=month)}
    rows = []
    # bounded: the gene log keeps one row a gene, a few hundred in all
    for n in _m().GeneLogGene.objects.filter(org_id=org, parent_id__isnull=True):
        node = n.pool_node if n.share == "selected" else (n.pool_origin or {}).get("node") if n.origin in ("pool", "fork") else ""
        if not node:
            continue
        u = t.get(n.key, {})
        ev = evals.get(n.key)
        rank = u.get("rank")
        rows.append({"node": node, "share_band": _band(u.get("share", 0.0), SHARE_BANDS) if u.get("uses") else "",
                     "days_band": _band(u.get("days", 0), DAYS_BANDS) if u.get("days") else "",
                     "rank_band": "" if not rank else "top 3" if rank <= 3 else "top 10" if rank <= 10 else "beyond",
                     "still_on": n.status == "kept", "mark": marks.get(n.key, ""),
                     "ai_score": ev.score if ev else None,
                     "minutes_band": _band(ev.minutes, MINUTES_BANDS) if ev and ev.minutes is not None else ""})
    if not rows:
        return {"kept": 0}
    got = call(mem, "POST", "api/usage", {"month": month, "rows": rows})
    _m().PoolMembership.objects.filter(id=mem.id).update(usage_month=month, updated_at=_now())
    return {"kept": got.get("kept", 0), "month": month}
