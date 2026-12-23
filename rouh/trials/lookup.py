"""One try, journey or job by its number, and a job's title."""
from __future__ import annotations

from .common import _m, _whose, NotFound


def shot_key(t) -> str:
    """What makes a try's screenshot addresses its own: its row's id, which no other try ever has, even one given
    the same number after it was taken out."""
    return str(t.id)


def _trial(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no trial {number}.") from None
    t = _m().Trial.objects.filter(**_whose(who), number=n).first()
    if t is None:
        raise NotFound(f"There is no trial {n}.")
    return t


def _job(who, number):
    try:
        n = int(str(number).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"There is no job {number}.") from None
    j = _m().TrialJob.objects.filter(**_whose(who), number=n).first()
    if j is None:
        raise NotFound(f"There is no job {n}.")
    return j


def _request_row(j):
    if not getattr(j, "request_id", None):
        return None
    return _m().TrialRequest.objects.filter(id=j.request_id, org_id=j.org_id, user_id=j.user_id).first()


def _titled(names: list) -> str:
    names = [n for n in names if n]
    if not names:
        return "A test"
    if len(names) == 1:
        return names[0]
    heads = {n.split(":", 1)[0].strip() for n in names if ":" in n}
    if len(heads) == 1 and all(":" in n for n in names):
        return f"{heads.pop()}: {len(names)} journeys"
    return f"{names[0]}, and {len(names) - 1} more"


def request_title(r, names: list | None = None) -> str:
    """A job's title: its own, or one made from its journeys' names."""
    if r.title:
        return r.title
    if names is None:
        # bounded: the journeys of one job.
        names = list(_m().TrialJob.objects.filter(request_id=r.id, org_id=r.org_id, user_id=r.user_id)
                     .order_by("number").values_list("name", flat=True))
    return _titled(names)


def _number(said) -> int:
    try:
        return int(str(said).strip().lstrip("#").split()[-1])
    except (TypeError, ValueError, IndexError):
        raise NotFound(f"{said} is not a number.") from None


def _job_no(job_id) -> int | None:
    return _m().TrialJob.objects.filter(id=job_id).values_list("number", flat=True).first() if job_id else None
