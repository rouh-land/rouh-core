"""A change that went live though its tester never managed it is told once, and only once it is live.

Until 25 December 2026 "Shipped anyway" was said the moment the third try failed. The builder was still at work
then, minutes or hours from landing, and the owner was told of a change there was nothing to see of. So a third
failed try is only written down as before, and `tell` looks every few minutes: when the run it was a try of is
over, its change went live after the try, and the newest commit of it is in the code that runs, the owner is told
in words that need nothing else read first. A run that ends without landing ships nothing, and nothing is said.
"""
from __future__ import annotations

import logging
import re

from .common import HOW_BAD, ROUNDS, _cut, _m, _now
from .tries import trial_dict

log = logging.getLogger("rouh.trials")

#: How long after its last try a change may still go live and be told. A run rarely lasts a day.
TOLD_WITHIN = 7 * 86400
#: What a run is while it may still change and land its work.
AT_WORK = ("running", "waiting")
_RUN = re.compile(r"^(?:run|job) (\S+)$")


def key_of(t) -> str:
    return f"trial-shipped-{t.org_id}-{t.id}"


def _waiting(now: float) -> list:
    """The failed third tries not told yet, newest first, the last one of each run's journey."""
    M = _m()
    # bounded: the third tries that failed in the last week, a few a day.
    rows = list(M.Trial.objects.filter(state="failed", round__gte=ROUNDS, void_at=None, ended_at__gte=now - TOLD_WITHIN)
                .exclude(mode="review").order_by("-ended_at"))
    told = set(M.Notice.objects.filter(key__in=[key_of(t) for t in rows]).values_list("key", flat=True)) if rows else set()
    out, seen = [], set()
    for t in rows:
        one = (t.org_id, t.user_id, t.by, t.job_id)
        if one in seen:
            continue
        seen.add(one)
        if key_of(t) not in told:
            out.append(t)
    return out


def _live(t) -> bool:
    """Whether the change this was a try of is live: its run over, landed after the try, and in the code that runs."""
    from rouh import everychange

    M = _m()
    got = _RUN.match(str(t.by or ""))
    if not got:
        return False
    if t.job_id and M.Trial.objects.filter(org_id=t.org_id, user_id=t.user_id, job_id=t.job_id, by=t.by, state="passed",
                                           void_at=None, created_at__gt=t.created_at).exists():
        return False        # tried once more and managed
    if M.Run.objects.filter(id=got.group(1), state__in=AT_WORK).exists():
        return False
    # When it went live is when Rouh, started again on it, wrote it down (`everychange.fill`): a commit's own
    # time is when it was made, which may be before the try.
    change = M.RouhChange.objects.filter(org_id=t.org_id, run_id=got.group(1), state="landed",
                                         updated_at__gte=t.ended_at).first()
    return bool(change and change.commits and change.commits[-1].get("sha") in everychange._live_shas())


def _stuck(t) -> str:
    """The worst thing that got in the tester's way, as its problem is named, ending as a sentence; "" for none kept."""
    M = _m()
    ids = M.TrialSighting.objects.filter(org_id=t.org_id, user_id=t.user_id, trial_id=t.id).values("problem_id")
    # bounded: what one try found.
    found = list(M.TrialProblem.objects.filter(org_id=t.org_id, user_id=t.user_id, id__in=ids).values_list("how_bad", "what"))
    found.sort(key=lambda f: HOW_BAD.index(f[0]) if f[0] in HOW_BAD else len(HOW_BAD))
    return _cut(found[0][1], 160).rstrip(" .") + "." if found else ""


def words(t) -> dict:
    """What the owner is told: what happened, whether it touches what they use, and what they have to do."""
    name = trial_dict(t)["persona_name"]
    stuck = _stuck(t)
    what = _cut(t.subject or "a change", 90)
    return {
        "title": f"Live, but it may be confusing: {what}",
        "body": f"Nothing for you to do. This change to Rouh is live and you can use it. {name}, a made-up person who tries changes first, "
                f"still got stuck on the last of three tries{': ' + stuck if stuck else '.'}",
        "details": f"**What {name} was asked to do**\n\n{_cut(t.goal, 600)}"
                   + (f"\n\n**How it went, in {name}'s words**\n\n{_cut(t.ending.split(chr(10) + chr(10) + 'Answers: ')[0], 1500)}"
                      if t.ending else "")}


def tell(now: float | None = None) -> list[tuple]:
    """Every change that is live now though its last try failed, told once. Whose, and the numbers of the tries."""
    from rouh import notice_weight, notices

    from .common import _Whose

    now = _now() if now is None else now
    out = []
    for t in _waiting(now):
        try:
            if not _live(t):
                continue
            who = _Whose(t.org_id, t.user_id)
            if notices.post(who, **words(t), link=f"/evolution/testing/{t.number}", link_label="See the trial",
                            kind="trials", key=key_of(t), weight=notice_weight.ACTIVITY):
                out.append((who, t.number))
        except Exception:  # noqa: BLE001 - tried again on the next look
            log.exception("trial %s: the owner could not be told its change is live", t.number)
    return out


__all__ = ["key_of", "tell", "words"]
