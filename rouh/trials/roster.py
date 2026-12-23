"""The testers of one person: the rows, the two every Rouh starts with, who tries every change, and who is paused.

Reading, adding and changing a whole tester is `tester_profiles.py`; the teams are `tester_teams.py`.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .common import _m, _now, _Whose, _whose, NotFound, Paused

#: Where the personas are: one Markdown file each, in the second person, with a short header.
PERSONAS = Path(__file__).resolve().parent / "personas"
#: Who tries a change unless another persona is asked for by name, and the setting that changes it.
DEFAULT_PERSONA = "vesela"
DEFAULT_SETTING = "trials_persona"
#: The switch that pauses every tester at once (Petar, 5 November 2026), a setting of the person's.
PAUSE_SETTING = "trials_paused"
#: What a run's report and test results say when a try was not started because its tester was paused.
SKIPPED = "skipped: tester paused"


# --- testers -------------------------------------------------------------------------------------
#
# Petar, 4 November 2026: "I need to be able to see and manage the people testing the software. I want
# to be able to add more people and remove them. I want to see their full profile and everything written
# on them." So a tester is a row (`TrialTester`), the person's own: Vesela and Boris are written from the
# two files in `personas/` the first time a person's Trials are read, and from then on they are rows
# like any other, edited, added and removed (archived, so an old try still says who did it).


def _header(text: str) -> tuple[dict, str]:
    """A persona file's header (name, short, device, age, job, city, them) and the rest of it."""
    head: dict = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    head[k.strip()] = v.strip()
            body = text[end + 4:].lstrip("\n")
    return head, body


def ensure_testers(who) -> None:
    """The two testers every Rouh starts with, written from their files once, the first time this person's
    testers are read. Never again: a person who removed them both keeps them removed."""
    M = _m()
    if M.TrialTester.objects.filter(**_whose(who)).exists():
        return
    now = _now()
    from django.db import IntegrityError

    for path in sorted(PERSONAS.glob("*.md")):
        head, body = _header(path.read_text(encoding="utf-8"))
        try:
            age = int(head.get("age") or 0) or None
        except ValueError:
            age = None
        try:
            M.TrialTester.objects.create(
                **_whose(who), key=path.stem, name=head.get("name") or path.stem.title(), age=age,
                job=head.get("job", ""), city=head.get("city", ""), short=head.get("short", ""),
                device=head.get("device", "phone"), them=head.get("them", "them"), profile=body.strip(),
                made_by="seed", created_at=now, updated_at=now)
        except IntegrityError:
            continue


def _tester_rows(who, *, archived: bool = False):
    ensure_testers(who)
    q = _m().TrialTester.objects.filter(**_whose(who))
    return q if archived else q.filter(archived_at__isnull=True)


def tester_brief(row, team_names: dict | None = None) -> dict:
    """A tester as a list shows them, and as the old persona dicts were: {id, name, first, short, ...}, with the team
    they are on. `team_names` is {team key: name}, read once for a whole list."""
    team = getattr(row, "team", "") or ""
    if team and team_names is None:
        team_names = _team_names(_Whose(row.org_id, row.user_id))
    return {"team": team if team and team in (team_names or {}) else "",
            "team_name": (team_names or {}).get(team, "") if team else "", "id": row.key, "key": row.key, "name": row.name, "first": row.name.split()[0] if row.name else row.key,
            "short": row.short, "device": row.device, "them": row.them, "age": row.age, "job": row.job,
            "city": row.city, "archived": row.archived_at is not None, "made_by": row.made_by,
            "paused": row.paused_at is not None, "paused_at": row.paused_at, "skipped": row.skipped or 0,
            "skipped_at": row.skipped_at}


def personas(who) -> list[dict]:
    """Every tester who has not been removed, oldest first."""
    tn = _team_names(who)
    return [tester_brief(r, tn) for r in _tester_rows(who).order_by("created_at", "id")]


def _tester(who, pid: str, *, archived: bool = True):
    pid = str(pid or "").strip().lower()
    rows = list(_tester_rows(who, archived=True).order_by("archived_at", "created_at"))
    for r in rows:
        if r.archived_at is not None and not archived:
            continue
        if r.key == pid or r.name.lower() == pid or (r.name.split() or [""])[0].lower() == pid:
            return r
    live = [r for r in rows if r.archived_at is None]
    raise NotFound(f"There is no tester called {pid or 'that'}: there are "
                   + (", ".join(r.name.split()[0] for r in live) or "none") + ".")


def persona(who, pid: str) -> dict:
    return tester_brief(_tester(who, pid, archived=False))


def persona_text(who, pid: str) -> str:
    return _tester(who, pid).profile.strip()


def default_persona(who) -> str:
    """The tester every trial uses unless another is asked for by name: the person's setting, or Vesela,
    or the first tester there is."""
    from rouh.models import UserSetting

    got = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=DEFAULT_SETTING)
           .values_list("value", flat=True).first())
    ids = [p["id"] for p in personas(who)]
    return got if got in ids else DEFAULT_PERSONA if DEFAULT_PERSONA in ids else (ids[0] if ids else DEFAULT_PERSONA)


def auto_persona(who) -> str:
    """The tester an automatic try uses when none is named (Petar, 22 November 2026: automatic testing is a
    switch, with a tick for each tester who runs when it is on): the one who tries every change while they
    are ticked, else the first ticked tester, else the one who tries every change, whose pause then says so."""
    default = default_persona(who)
    rows = list(_tester_rows(who).order_by("created_at", "id"))
    free = [r.key for r in rows if r.paused_at is None]
    return default if default in free else (free[0] if free else default)


def set_default_persona(who, pid: str) -> str:
    from rouh.models import UserSetting

    p = persona(who, pid)
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=DEFAULT_SETTING,
                     value=p["id"], updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    return p["id"]


def _tester_rows_light(who) -> list:
    """Every tester of this person, the removed ones too, oldest first, without their long profiles; the two every
    Rouh starts with are written first if there are none at all."""
    M = _m()
    fields = [f.name for f in M.TrialTester._meta.concrete_fields if f.name != "profile"]
    # bounded: the person's testers, a short list kept by hand.
    rows = list(M.TrialTester.objects.filter(**_whose(who)).only(*fields).order_by("created_at", "id"))
    if not rows:
        ensure_testers(who)
        # bounded: the person's testers, the two just written.
        rows = list(M.TrialTester.objects.filter(**_whose(who)).only(*fields).order_by("created_at", "id"))
    return rows


# --- pausing ------------------------------------------------------------------------------------
#
# Petar, 5 November 2026: "Can you please pause vesela and Boris testing. ideally give me a pause button I
# can toggle on/off". A paused tester, or every tester while the switch that pauses everyone is on, starts
# no automatic try: not the ones a build or a nightly run starts. A try already going may finish. Petar,
# 7 November 2026: "the pause is for automatically running her on all various developments. That should be
# separate from times I ask you specifically". So a review the owner asked for (`mode="review"`) still
# starts while the tester is paused, and the pause stays exactly as it was: nothing resumes anybody.
# Pausing changes nothing else: they stay on the list and stay the
# one who tries every change, so resuming puts everything back exactly as it was. A build that meets a
# pause skips its trial quietly (`Paused`, `SKIPPED`): it is never a failure, and never worked round.


def paused_all(who) -> float | None:
    """When every tester was paused at once, or None while that switch is off."""
    from rouh.models import UserSetting

    got = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=PAUSE_SETTING)
           .values_list("value", "updated_at").first())
    if not got:
        return None
    try:
        on = bool(json.loads(got[0] or "false"))
    except ValueError:
        on = False
    return got[1] if on else None


def pause_state(who) -> dict:
    """The switch for everyone, and who is paused on their own."""
    since = paused_all(who)
    return {"all": since is not None, "all_since": since,
            "testers": {r.key: r.paused_at for r in _tester_rows(who) if r.paused_at is not None}}


def set_paused(who, pid: str = "", on: bool = True) -> dict:
    """Pause or resume one tester (`pid`), or with no tester, the switch that pauses everyone. At once, and
    nothing else about them changes."""
    if not str(pid or "").strip():
        from rouh.models import UserSetting

        UserSetting.objects.bulk_create(
            [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=PAUSE_SETTING,
                         value=json.dumps(bool(on)), updated_at=time.time())],
            update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
        return {"everyone": True, "paused": bool(on), **pause_state(who)}
    r = _tester(who, pid, archived=False)
    if on and r.paused_at is None:
        r.paused_at = _now()
    elif not on:
        r.paused_at = None
    r.updated_at = _now()
    r.save(update_fields=["paused_at", "updated_at"])
    return {"everyone": False, **tester_brief(r), "paused_all": paused_all(who) is not None}


def is_paused(who, pid: str) -> tuple[bool, bool]:
    """(paused, because everyone is) for the tester with this key."""
    if paused_all(who) is not None:
        return True, True
    r = _m().TrialTester.objects.filter(**_whose(who), key=pid).only("paused_at").first()
    return (r is not None and r.paused_at is not None), False


def _refuse_if_paused(who, pid: str) -> None:
    """Raise `Paused` when this tester may not start a try now, and count the skip on them."""
    paused, everyone = is_paused(who, pid)
    if not paused:
        return
    M = _m()
    from django.db.models import F

    now = _now()
    M.TrialTester.objects.filter(**_whose(who), key=pid).update(skipped=F("skipped") + 1, skipped_at=now)
    row = M.TrialTester.objects.filter(**_whose(who), key=pid).first()
    first = (row.name.split() or [pid])[0] if row else pid
    if everyone:
        said = (f"All testing is paused, so {first} did not start a test run. Nothing failed: the trial was skipped. "
                "Turn automatic testing on at the top of Evolution, Testing.")
    else:
        said = (f"{first} is paused, so no test run was started. Nothing failed: the trial was skipped. "
                f"Tick {first} beside Automatic testing at the top of Evolution, Testing.")
    raise Paused(said, tester=pid, everyone=everyone)


def _team_names(who) -> dict:
    """{team key: its name} for every team of this person, in the order they were made."""
    # bounded: the person's teams, a handful.
    return dict(_m().TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id").values_list("key", "name"))


def _tester_teams(who) -> dict:
    """{tester key: team name} for every tester on a team, the removed ones too, so an old try says the team."""
    tn = _team_names(who)
    # bounded: the person's testers, a short list kept by hand.
    return {k: tn[t] for k, t in _m().TrialTester.objects.filter(**_whose(who)).exclude(team="").values_list("key", "team")
            if t in tn}


def is_tester_name(who, ref) -> bool:
    try:
        _tester(who, ref, archived=False)
        return True
    except NotFound:
        return False


def _names(who) -> dict:
    """Every tester's key and first name, the removed ones too, so an old try still says who did it."""
    return {r.key: (r.name.split() or [r.key])[0] for r in _tester_rows(who, archived=True)}
