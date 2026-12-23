"""A tester as their page shows them, the Testers page, and a tester added, changed, removed or written by Rouh."""
from __future__ import annotations

import json
import re

from .common import WRITE_USE, _cut, _json_in, _m, _now, _whose, device_of, Refused
from .roster import (DEFAULT_PERSONA, DEFAULT_SETTING, PAUSE_SETTING, _header, _team_names, _tester, _tester_rows,
                     _tester_rows_light, default_persona, ensure_testers, paused_all, tester_brief)
from .tester_teams import _team, team_dict
from .tries import TRIES_PAGE, _Few, _Read, trial_dict

#: The sections a tester's profile has, in order, as headings in the second person: what Rouh writes
#: for a new one, and what the add form starts with.
SECTIONS = ("Home", "Your work", "Your family", "Money", "Education and languages", "Your devices and apps",
            "How good you are with technology", "How you read", "Your patience and temperament",
            "What annoys you", "What makes you trust or distrust software",
            "How you react to jargon, errors and long text", "Bad experiences with apps",
            "What you want from a personal assistant", "Habits and quirks")

THEM = {"her": ("she", "her"), "him": ("he", "his"), "them": ("they", "their")}


def _key_for(name: str) -> str:
    first = re.sub(r"[^a-z0-9]+", "", str(name or "").strip().split(" ")[0].lower()) if str(name or "").strip() else ""
    return first or "tester"


def _tester_counts(who) -> dict:
    """For each tester: how many tries they did, how many are going now, and how many problems they found."""
    M = _m()
    tries: dict = {}
    running: dict = {}
    # bounded: not by a slice: two short fields of every try, read for one tester's page and the tools' list of testers.
    for key, state in M.Trial.objects.filter(**_whose(who)).values_list("persona", "state"):
        tries[key] = tries.get(key, 0) + 1
        if state in ("queued", "running"):
            running[key] = running.get(key, 0) + 1
    found: dict = {}
    # bounded: not by a slice: two short fields of every sighting, for the same readings as above.
    for key, pid in M.TrialSighting.objects.filter(**_whose(who), source="persona").values_list("persona", "problem_id"):
        found.setdefault(key, set()).add(pid)
    return {"tries": tries, "running": running, "found": {k: len(v) for k, v in found.items()}}


def testers(who, *, archived: bool = False) -> list[dict]:
    """The testers for the Testers page: the default first, then oldest first, each with their counts."""
    default = default_persona(who)
    counts = _tester_counts(who)
    rows = sorted(_tester_rows(who, archived=archived), key=lambda r: (r.archived_at is not None, r.key != default,
                                                                       r.created_at))
    tn = _team_names(who)
    return [{**tester_brief(r, tn), "default": r.key == default, "tries": counts["tries"].get(r.key, 0),
             "running": counts["running"].get(r.key, 0), "problems": counts["found"].get(r.key, 0)} for r in rows]


def testers_page(who, *, archived: bool = False, personas: bool = False, pre: "_Read | None" = None) -> dict:
    """Everything the Testers page reads (`GET /api/trials/testers`), in five queries, not twenty: the same
    answer `testers`, `teams`, `default_persona` and `paused_all` give one by one.

    5 December 2026: the page took 12.3 s behind a busy chat turn, 2.1 s of it in 22 queries, because each of
    those four read the testers (and checked the seed testers were written) again, and the counts read every
    try there ever was into Python. Each query waits for Python's lock behind a busy turn, so the fewer the
    better: the person's two settings in one, every tester once (without their long profiles), the teams once,
    and the counts added up by the database."""
    from django.db.models import Count, Q

    from rouh.models import UserSetting

    M = _m()
    # With `pre` (`_Read`, the whole Trials page's reading) the testers, the teams and the tries are its own.
    rows = pre.testers if pre is not None else _tester_rows_light(who)
    live = [r for r in rows if r.archived_at is None]
    # bounded: the person's two settings of Trials.
    settings = {n: (v, at) for n, v, at in UserSetting.objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id or ""), name__in=[DEFAULT_SETTING, PAUSE_SETTING])
        .values_list("name", "value", "updated_at")}
    # As `default_persona`: the person's setting, or Vesela, or the first tester there is.
    got = (settings.get(DEFAULT_SETTING) or (None, None))[0]
    ids = [r.key for r in live]
    default = got if got in ids else DEFAULT_PERSONA if DEFAULT_PERSONA in ids else (ids[0] if ids else DEFAULT_PERSONA)
    # As `paused_all`.
    paused = False
    if PAUSE_SETTING in settings:
        try:
            paused = bool(json.loads(settings[PAUSE_SETTING][0] or "false"))
        except ValueError:
            paused = False
    # bounded: the person's teams, a handful.
    team_rows = pre.teams if pre is not None else list(M.TrialTeam.objects.filter(**_whose(who)).order_by("created_at", "id"))
    tn = {t.key: t.name for t in team_rows}
    # As `_tester_counts`, added up by the database.
    tries: dict = {}
    running: dict = {}
    if pre is not None:
        for t in pre.tries:
            tries[t.persona] = tries.get(t.persona, 0) + 1
            if t.state in ("queued", "running"):
                running[t.persona] = running.get(t.persona, 0) + 1
    else:
        for key, n, going in (M.Trial.objects.filter(**_whose(who)).order_by().values("persona")
                              .annotate(n=Count("id"), going=Count("id", filter=Q(state__in=("queued", "running"))))
                              .values_list("persona", "n", "going")):
            tries[key], running[key] = n, going
    from .reading import kept, stamp

    # How many different problems each tester found: a sum over every sighting (48 thousand live, 0.1 s), kept until
    # the data under it changes (`reading.kept`).
    found = kept(who, "found_per_tester", stamp(who), lambda: dict(
        M.TrialSighting.objects.filter(**_whose(who), source="persona").order_by().values("persona")
        .annotate(n=Count("problem_id", distinct=True)).values_list("persona", "n")))
    # As `testers`: the default first, then oldest first.
    shown = sorted(rows if archived else live, key=lambda r: (r.archived_at is not None, r.key != default, r.created_at))
    listed = [{**tester_brief(r, tn), "default": r.key == default, "tries": tries.get(r.key, 0),
               "running": running.get(r.key, 0), "problems": found.get(r.key, 0)} for r in shown]
    # As `teams`: each team with its live testers, oldest first.
    by: dict = {}
    for r in live:
        by.setdefault(r.team if r.team in tn else "", []).append(tester_brief(r, tn))
    out = {"testers": listed, "teams": [team_dict(who, t, members=by.get(t.key, [])) for t in team_rows],
           "default": default, "paused_all": paused}
    if personas:
        # As `personas`: every tester not removed, oldest first (`GET /api/trials` reads it with the rest).
        out["personas"] = [tester_brief(r, tn) for r in live]
    return out


def profile_sections(row) -> list[dict]:
    """A profile cut at its headings, each heading said of the tester rather than to them, for the page."""
    _, body = _header(row.profile or "")
    she, her = THEM.get(row.them, THEM["them"])
    first = (row.name.split() or [row.key])[0]
    out, title, lines = [], "", []

    def heading(h: str) -> str:
        h = re.sub(r"^You are\b.*$", "Who " + she + " is", h.strip())
        h = re.sub(r"^Your\b", first + "'s", h)
        h = re.sub(r"\byou are\b", f"{she} is" if she != "they" else "they are", h)
        h = re.sub(r"\byou react\b", f"{she} reacts" if she != "they" else "they react", h)
        h = re.sub(r"\byou read\b", f"{she} reads" if she != "they" else "they read", h)
        h = re.sub(r"\bannoys you\b", f"annoys {her if her != 'his' else 'him'}" if she != "they" else "annoys them", h)
        h = re.sub(r"\byou want\b", f"{she} wants" if she != "they" else "they want", h)
        h = re.sub(r"\bmakes you\b", f"makes {'him' if she == 'he' else 'her' if she == 'she' else 'them'}", h)
        h = re.sub(r"\byour\b", her, h)
        h = re.sub(r"\byou\b", she, h)
        return h[:1].upper() + h[1:]

    def flush():
        text = "\n".join(lines).strip()
        if title or text:
            out.append({"title": heading(title) if title else "Who " + she + " is", "text": text})

    for line in body.splitlines():
        m = re.match(r"^#{1,3}\s+(.*)$", line)
        if m:
            flush()
            title, lines = m.group(1), []
        else:
            lines.append(line)
    flush()
    return [s for s in out if s["text"]]


def tester_tries(who, pid: str, *, offset: int = 0, limit: int = TRIES_PAGE) -> list[dict]:
    """A tester's tries, newest first, `limit` of them from `offset`, read together (`_Few`)."""
    key = _tester(who, pid).key
    offset, limit = max(0, int(offset or 0)), max(1, min(int(limit or TRIES_PAGE), 100))
    rows = list(_m().Trial.objects.filter(**_whose(who), persona=key).defer("screens")
                .order_by("-created_at", "-number")[offset:offset + limit])
    few = _Few(who, rows)
    return [trial_dict(t, pre=few) for t in rows]


def tester_read(who, pid: str) -> dict:
    """One tester whole: everything written about them, in sections, with their newest tries (`tester_tries`; the
    rest a page at a time: Hades's 748 tries, the newest 100 of them read one by one, took 1.3 s)."""
    r = _tester(who, pid)
    counts = _tester_counts(who)
    tries = tester_tries(who, r.key)
    return {**tester_brief(r), "default": r.key == default_persona(who), "profile": r.profile,
            "running": counts["running"].get(r.key, 0), "paused_all": paused_all(who) is not None,
            "sections": profile_sections(r), "tries": tries, "tries_count": counts["tries"].get(r.key, 0),
            "problems": counts["found"].get(r.key, 0), "created_at": r.created_at, "updated_at": r.updated_at,
            "text": r.profile, "teams": [{"key": k, "name": n} for k, n in _team_names(who).items()]}


def persona_read(who, pid: str) -> dict:
    return tester_read(who, pid)


def _clean_tester(fields: dict) -> dict:
    name = _cut(fields.get("name"), 80)
    if not name:
        raise Refused("A tester needs a name.")
    try:
        age = int(str(fields.get("age") or "").strip() or 0) or None
    except ValueError:
        raise Refused("Their age is a number, such as 41.") from None
    if age is not None and not 12 <= age <= 100:
        raise Refused("Their age is between 12 and 100.")
    them = str(fields.get("them") or "them").strip().lower()
    device = str(fields.get("device") or "phone").strip().lower()
    profile = str(fields.get("profile") or "").strip()[:30000]
    if len(profile) < 80:
        raise Refused("Write more about them: a tester is only as real as what is written about them.")
    return {"name": name, "age": age, "job": _cut(fields.get("job"), 160), "city": _cut(fields.get("city"), 80),
            "short": _cut(fields.get("short"), 200), "them": them if them in THEM else "them",
            "device": device_of(device), "profile": profile}


def add_tester(who, fields: dict, *, made_by: str = "owner") -> dict:
    """A new tester, from the add form or a tool. Their key is their first name, made unique."""
    clean = _clean_tester(fields)
    M = _m()
    # bounded: the person's testers, a short list kept by hand.
    taken = set(M.TrialTester.objects.filter(**_whose(who)).values_list("key", flat=True))
    ensure_testers(who)
    # bounded: the person's testers, a short list kept by hand.
    taken |= set(M.TrialTester.objects.filter(**_whose(who)).values_list("key", flat=True))
    base = _key_for(clean["name"])
    key, n = base, 2
    # Words the pages' addresses use after /testers are never a tester's key.
    taken |= {"new", "draft", "edit"}
    while key in taken:
        key, n = f"{base}{n}", n + 1
    now = _now()
    M.TrialTester.objects.create(**_whose(who), key=key, made_by=made_by if made_by in ("owner", "rouh") else "owner",
                                 created_at=now, updated_at=now, **clean)
    return tester_read(who, key)


def edit_tester(who, pid: str, fields: dict) -> dict:
    r = _tester(who, pid, archived=False)
    clean = _clean_tester({**tester_brief(r), "profile": r.profile, **{k: v for k, v in fields.items() if v is not None}})
    for k, v in clean.items():
        setattr(r, k, v)
    r.updated_at = _now()
    r.save()
    return tester_read(who, r.key)


def remove_tester(who, pid: str) -> dict:
    """A tester taken off the list: archived, so their old tries still say who did them. Never the one who
    tries every change: another is made that first."""
    r = _tester(who, pid, archived=False)
    if r.key == default_persona(who):
        raise Refused(f"{r.name.split()[0]} tests every change. Make someone else the one who does first.")
    r.archived_at = _now()
    r.save(update_fields=["archived_at"])
    return tester_brief(r)


def set_tester_team(who, pid: str, ref: str) -> dict:
    """One tester's team, from their page: a team's key, or "" for none."""
    r = _tester(who, pid, archived=False)
    r.team = _team(who, ref).key if str(ref or "").strip() else ""
    r.updated_at = _now()
    r.save(update_fields=["team", "updated_at"])
    return tester_read(who, r.key)


DRAFT = """You write the profile of a made-up person who will test an app called Rouh, a personal assistant on the phone and computer. The person is played by a model, so the profile is written TO them, in the second person ("You are ...", "You live ..."), and it must be detailed and concrete enough that they behave like a real, particular person: their patience, how they read, which words they know and which they do not, what annoys them.

Write it in plain English. Make the person ordinary and believable, never a software developer unless asked. Keep any real person's name, address or company out of it: everyone in it is made up.

Answer with one JSON object and nothing else:
{"name": "first and last name", "age": a number, "job": "their job and where, in a few words", "city": "the city", "short": "one line on who they are, such as: 41, head of HR in Plovdiv, does almost everything on her iPhone", "them": "her, him or them", "device": "phone, tablet or desk: the screen they use most", "profile": "the whole profile in Markdown"}

The profile starts with a heading "# You are <name>" and a paragraph of who they are, then has exactly these sections, each a "## " heading with several sentences or a short list under it, in this order:
""" + "\n".join("- " + s for s in SECTIONS)


async def draft_tester(who, sentence: str) -> dict:
    """A whole tester written by Rouh from one sentence, for the person to read and change before it is kept."""
    from rouh import llm

    sentence = _cut(sentence, 600)
    if len(sentence) < 8:
        raise Refused("Describe them in a sentence first, such as: a retired teacher in Varna who is wary of apps.")
    got = await llm.ask(WRITE_USE, system=DRAFT, messages=f"Write the profile of this person: {sentence}",
                        max_tokens=6000, who=who, read_only=True, timeout=240, subject="a new tester")
    data = _json_in(got.text) or {}
    if not data.get("profile") or not data.get("name"):
        raise Refused("Rouh's answer could not be turned into a profile this time. Press the button again in a "
                      "minute, or fill in the boxes below yourself. Nothing was saved.")
    out = {k: data.get(k) for k in ("name", "age", "job", "city", "short", "them", "device", "profile")}
    out["profile"] = str(out.get("profile") or "").strip()
    return out
