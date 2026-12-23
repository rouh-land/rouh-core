"""Teams of testers: naming one, who is on it, and changing it."""
from __future__ import annotations

import json
import re

from .common import _cut, _m, _now, _whose, NotFound, Refused
from .roster import _tester, _tester_rows, tester_brief


# --- teams ---------------------------------------------------------------------------------------
#
# Petar, 2 December 2026: "can we setup teams in the testing feature. I want to have separate people for separate
# jobs and it needs to be clear who is who ... Then I want to be able to say what I want to test by team X not person
# X." A team (`TrialTeam`) has a name and its testers; a tester is on one team at most (`TrialTester.team`), so every
# place that names a tester can say which team they are on. Asking a team to test something starts one try for each
# of its testers, all in one job.


def _team_key(name: str) -> str:
    words = re.sub(r"^\s*team\s+", "", str(name or ""), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")[:40] or "team"


def _team(who, ref):
    """A team by its key or its name, with or without the word team: "UX", "team ux", "Rouh Launch", "rouh-launch"."""
    want = str(ref or "").strip()
    if not want:
        raise NotFound("Say which team.")
    # bounded: the person's teams, a handful.
    rows = list(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    key = _team_key(want)
    for r in rows:
        if r.key == key or r.name.lower() == want.lower() or _team_key(r.name) == key:
            return r
    raise NotFound(f"There is no team called {want}: there are "
                   + (", ".join(r.name for r in rows) or "none yet") + ".")


def is_team_name(who, ref) -> bool:
    try:
        _team(who, ref)
        return True
    except NotFound:
        return False


def team_members(who, ref, *, paused_too: bool = True) -> list[dict]:
    """The testers on a team, oldest first, the removed ones left out."""
    t = _team(who, ref)
    tn = {t.key: t.name}
    rows = _tester_rows(who).filter(team=t.key).order_by("created_at", "id")
    return [tester_brief(r, tn) for r in rows if paused_too or r.paused_at is None]


def team_dict(who, t, *, members: list | None = None) -> dict:
    members = members if members is not None else team_members(who, t.key)
    return {"key": t.key, "name": t.name, "members": members, "count": len(members),
            "created_at": t.created_at, "updated_at": t.updated_at}


def team(who, ref) -> dict:
    """One team with its testers, by its key or its name: a team's own page."""
    return team_dict(who, _team(who, ref))


def teams(who) -> list[dict]:
    """Every team with its testers, in the order they were made, and the testers on no team."""
    # bounded: the person's teams, a handful.
    rows = list(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    tn = {t.key: t.name for t in rows}
    by: dict = {}
    for r in _tester_rows(who).order_by("created_at", "id"):
        by.setdefault(r.team if r.team in tn else "", []).append(tester_brief(r, tn))
    return [team_dict(who, t, members=by.get(t.key, [])) for t in rows]


def team_line(t: dict) -> str:
    return (f"Team {t['name']} ({t['key']}): " + (", ".join(m["first"] for m in t["members"]) or "nobody yet")
            + f". Page: /evolution/testing/team/{t['key']}")


def _testers_named(who, names) -> list:
    """The testers named, from a list or from words: ["Vesela", "Boris"], "Vesela, Boris", "Helia & Hades", or a list
    written out as text, which is how a tool's caller can hand it over."""
    if isinstance(names, str):
        try:
            got = json.loads(names)
            names = got if isinstance(got, list) else [names]
        except ValueError:
            names = [names]
    words = []
    for n in names or []:
        words += [w.strip(" \"'[]") for w in re.split(r"\s*(?:,|&|\+|\band\b)\s*", str(n or ""))]
    names = [w for w in words if w]
    out = []
    for n in names or []:
        r = _tester(who, n, archived=False)
        if r not in out:
            out.append(r)
    return out


def team_create(who, name: str, members=None) -> dict:
    """A new team, with the testers named on it (each moved off any team they were on)."""
    name = _cut(name, 60)
    name = re.sub(r"^\s*team\s+", "", name, flags=re.I).strip()
    if not name:
        raise Refused("A team needs a name, such as UX.")
    key = _team_key(name)
    if key in ("new", "none"):
        raise Refused(f"A team cannot be called {name}.")
    M = _m()
    if M.TrialTeam.objects.filter(**_whose(who), key=key).exists():
        raise Refused(f"There is a team called {name} already.")
    rows = _testers_named(who, members)
    now = _now()
    M.TrialTeam.objects.create(**_whose(who), key=key, name=name, created_at=now, updated_at=now)
    for r in rows:
        r.team, r.updated_at = key, now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, _team(who, key))


def team_rename(who, ref, name: str) -> dict:
    """A team called something else. Its key, and so its address, changes with it; its testers come along."""
    t = _team(who, ref)
    name = re.sub(r"^\s*team\s+", "", _cut(name, 60), flags=re.I).strip()
    if not name:
        raise Refused("Say the team's new name.")
    key = _team_key(name)
    M = _m()
    if key != t.key and M.TrialTeam.objects.filter(**_whose(who), key=key).exists():
        raise Refused(f"There is a team called {name} already.")
    from django.db import transaction

    with transaction.atomic():
        M.TrialTester.objects.filter(**_whose(who), team=t.key).update(team=key, updated_at=_now())
        t.key, t.name, t.updated_at = key, name, _now()
        t.save(update_fields=["key", "name", "updated_at"])
    return team_dict(who, t)


def team_add(who, ref, members) -> dict:
    """Testers put on a team. A tester is on one team, so one already on another moves."""
    t = _team(who, ref)
    rows = _testers_named(who, members)
    if not rows:
        raise Refused("Say which testers to put on the team.")
    now = _now()
    for r in rows:
        r.team, r.updated_at = t.key, now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, t)


def team_remove(who, ref, members) -> dict:
    """Testers taken off a team: they stay testers, on no team."""
    t = _team(who, ref)
    rows = _testers_named(who, members)
    if not rows:
        raise Refused("Say which testers to take off the team.")
    off = [r for r in rows if r.team == t.key]
    if not off:
        raise Refused(", ".join(r.name.split()[0] for r in rows) + f" {'is' if len(rows) == 1 else 'are'} not on team {t.name}.")
    now = _now()
    for r in off:
        r.team, r.updated_at = "", now
        r.save(update_fields=["team", "updated_at"])
    return team_dict(who, t)


def team_delete(who, ref) -> dict:
    """A team taken away. Its testers stay testers, on no team, and their old tries are untouched."""
    t = _team(who, ref)
    M = _m()
    names = [r.name.split()[0] for r in _tester_rows(who, archived=True).filter(team=t.key)]
    M.TrialTester.objects.filter(**_whose(who), team=t.key).update(team="", updated_at=_now())
    t.delete()
    return {"key": t.key, "name": t.name, "freed": names}


def set_team_paused(who, ref, on: bool) -> dict:
    """Every tester on a team paused or resumed at once, from the header's Who runs (Petar, 2 December 2026: the row
    of a tick for every tester was "too many now"). The others are untouched."""
    t = _team(who, ref)
    now = _now()
    q = _m().TrialTester.objects.filter(**_whose(who), team=t.key, archived_at__isnull=True)
    if on:
        q.filter(paused_at__isnull=True).update(paused_at=now, updated_at=now)
    else:
        q.update(paused_at=None, updated_at=now)
    return team_dict(who, t)


def team_keys(who, ref) -> list[str]:
    """The keys of a team's testers, the removed ones too, for narrowing a list to what the team did."""
    t = _team(who, ref)
    # bounded: one team's testers.
    return list(_m().TrialTester.objects.filter(**_whose(who), team=t.key).values_list("key", flat=True))
