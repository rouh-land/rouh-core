"""Routing and failover (spec, "Routing and failover"): an ordered list of vendors per job.

A vendor is skipped when it is not built, its keys are not set, its last health check failed, its
last three lab calls all failed, or it is over its monthly cap. `order` says the list as it will be
tried, and why each skipped vendor was skipped, for the Phone page.
"""
from __future__ import annotations

import time

from . import record
from .adapters import ADAPTERS, NAMES

LAB_FAILS = 3


def month_cost(org_id: str, vendor: str) -> float:
    from django.db.models import Sum

    from rouh.models import PhoneCall

    t = time.gmtime()
    start = time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))
    got = PhoneCall.objects.filter(org_id=str(org_id), vendor=vendor, started_at__gte=start) \
        .aggregate(n=Sum("cost_usd"))["n"]
    return float(got or 0.0)


def lab_failing(org_id: str, vendor: str) -> bool:
    from rouh.models import PhoneCall

    last = list(PhoneCall.objects.filter(org_id=str(org_id), vendor=vendor, lab=True)
                .order_by("-started_at").values_list("outcome", flat=True)[:LAB_FAILS])
    return len(last) == LAB_FAILS and all(o in ("failed", "fallback", "missed") for o in last)


def why_skipped(org_id: str, vendor: str, setup=None) -> str:
    setup = setup or record.setup(org_id)
    cls = ADAPTERS.get(vendor)
    if cls is None:
        return "not built yet"
    if not cls().configured():
        return "its keys are not set"
    h = (setup.health or {}).get(vendor) or {}
    if h and not h.get("ok"):
        return "its last health check failed"
    if lab_failing(org_id, vendor):
        return f"its last {LAB_FAILS} lab calls failed"
    cap = float((setup.caps or {}).get(vendor, record.DEFAULT_CAP) or 0)
    if cap and month_cost(org_id, vendor) >= cap:
        return f"over its ${cap:.0f} cap this month"
    return ""


def order(org_id: str, job: str) -> list[dict]:
    setup = record.setup(org_id)
    names = (setup.routing or record.DEFAULT_ROUTING).get(job) or []
    return [{"vendor": v, "name": NAMES.get(v, v), "skipped": why_skipped(org_id, v, setup)} for v in names]


def pick(org_id: str, job: str) -> str:
    """The first vendor on the job's list that can be used now, or ""."""
    for v in order(org_id, job):
        if not v["skipped"]:
            return v["vendor"]
    return ""
