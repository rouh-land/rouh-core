"""Updates that failed on other people's Rouhs, noticed by the Rouh that makes the releases.

‹owner›, 30 December 2026, after learning from the person whose Rouh it was that a release had not gone
in: "When an update doesn't go in on anyone's Rouh, you should notice it yourself, fix it right away and
tell me ... Is it possible without intruding people's privacy?"

This is one more thing `self_repair` looks at, and it has no machinery of its own: the job, its limits, the
tries and the notices are that module's. Here is only what a Rouh's own word means.

**Where it comes from.** Each Connected Rouh tells rouh.land its version and whether an update is stuck
(`version_report`), and since this day why one failed (`update_report`), unless its owner switched that off.
rouh.land gives those that need a look to this Rouh alone, on a request signed with its key (`ask`).

**What arrives is data.** Every field is held to its form again (`_row`): a number, a time, a word of
`update_report.WHY`, and a commit that is really on Rouh's own main (`_ours`). Anything else is dropped. A
job's brief is made of those and fixed words, and never carries a Rouh's name; the notices to the
owner name it by its public name.

**One problem, one job** (`_sort`). Rouhs that stopped at the same change, or failed on the same release for the
same reason, are one problem, whose key is that change or that release. A Rouh too old to say why joins the
newest open problem. A Rouh stays with its problem until it is well: not failing, and on the release
that was the newest when it was noticed, or a later one. Then the owner is told.

**What is no failure.** An owner who took an update out again, or whose own plan is used up; a Rouh that has not updated yet; a computer that is switched off. Far behind (`FAR`) and silent (`SILENT`) are each
told once, under the bell, and start nothing.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import time

from . import update_report

log = logging.getLogger("rouh.fleet_updates")

KIND = "fleet"
#: How often rouh.land is asked.
ASK_EVERY = 10 * 60
#: Where rouh.land answers; a test world points it at its own.
SETTING = "ROUH_FLEET_URL"
SECONDS = 30.0
#: After a repair job ended: how long the Rouhs have to take the release with the repair, each at most once a day.
TAKES = 30 * 3600
#: The release after a Rouh's own came out this long ago, and it is on and says no failure: told once.
FAR = 5 * 86400
#: Not heard from for this long: told once, and no longer waited for. Until then its computer may just be off.
SILENT = 14 * 86400
HEARD = 86400
#: Repair jobs for other people's Rouhs at once and in a day, whatever is reported.
AT_ONCE, MOST_A_DAY = 1, 3
MOST_NAMED = 3

_NUMBER = re.compile(r"\d{1,5}\.\d{1,5}\.\d{1,5}", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9_-]{4,80}", re.ASCII)
#: A name rouh.land gave: letters, and a space, hyphen or apostrophe between them.
_NAME = re.compile(r"[^\W\d_]+(?:[ '’-][^\W\d_]+){0,4}")


# --- asked, and held to its form ----------------------------------------------------------------------


def ask(watching: list[str]) -> dict:
    """rouh.land's answer: {"rouhs": [...], "releases": [...]}. Raises when there is none."""
    import httpx
    import json

    from . import relay
    from .site import url as site_url

    user = relay.owner()
    if user is None:
        raise ValueError("this Rouh has no owner yet")
    me, _row_ = relay._identity(user)
    url = (os.environ.get(SETTING) or "").rstrip("/") or site_url("/registry/birth/api/updates")
    raw = json.dumps({"v": 1, "public_key": me["public"], "watching": watching}, separators=(",", ":"), sort_keys=True).encode()
    r = httpx.post(url, content=raw, timeout=SECONDS, headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Rouh fleet updates",
        **relay._signed(me["seed"], "POST", url, raw)})
    if r.status_code != 200:
        raise ValueError(f"rouh.land answered {r.status_code}")
    got = r.json()
    if not isinstance(got, dict) or not isinstance(got.get("rouhs"), list) or not isinstance(got.get("releases"), list):
        raise ValueError("rouh.land's answer is not in its form")
    return got


def _at(stamp) -> float:
    try:
        return dt.datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return 0.0


def _fits(form, said) -> str:
    return said if isinstance(said, str) and form.fullmatch(said) else ""


def _ours(commit: str) -> str:
    """The first line of one of Rouh's own published changes, or "" for anything that is not on its main."""
    from . import code_update as u

    if not commit:
        return ""
    if u._git("merge-base", "--is-ancestor", commit, "HEAD", cwd=u.code_dir(), timeout=20).returncode:
        return ""
    return " ".join(u._git("log", "-1", "--format=%s", commit, cwd=u.code_dir(), timeout=20).stdout.split())[:200]


def _row(r) -> dict | None:
    """One Rouh's word, held to its form, or None."""
    if not isinstance(r, dict) or not _fits(_ID, r.get("id")):
        return None
    said = r.get("update") if isinstance(r.get("update"), dict) else {}
    why = said.get("why") if isinstance(said.get("why"), str) and said.get("why") in update_report.WHY else ""
    change = _fits(_COMMIT, said.get("change"))
    return {"id": r["id"], "name": _fits(_NAME, r.get("name"))[:40] or "one with no name here", "version": _fits(_NUMBER, r.get("version")),
            "stuck": r.get("stuck") is True, "why": why, "tried": _fits(_NUMBER, said.get("tried")),
            "change": change if change and _ours(change) else "", "said_at": _at(r.get("said_at")), "seen_at": _at(r.get("seen_at"))}


def _key(number: str) -> tuple:
    return tuple(int(x) for x in number.split(".")) if number else ()


def failing(r: dict) -> bool:
    """Whether an update of it failed. Its owner's own choice or plan is none, also where it calls it stuck."""
    return bool(r["version"]) and (r["why"] not in update_report.OWNERS if r["why"] else r["stuck"])


# --- which problem ------------------------------------------------------------------------------------


def _sign(r: dict, newest: str) -> str:
    """What it failed at: the change, else the release and why, else only that it is stuck."""
    if r["change"]:
        return r["change"][:12]
    return f"{r['tried'] or newest}-{r['why']}" if r["why"] else f"{newest}-stuck"


def _sort(kept: dict, problems: dict, rows: dict[str, dict], newest: str, now: float) -> None:
    """Each failing Rouh put with its problem. Changes ``kept["on"]``: {id: {"key", "name", "target", "since"}}."""
    on = kept.setdefault("on", {})
    for rid, r in sorted(rows.items()):
        # One that has been silent for long is told as that, and waited for no more.
        if not failing(r) or now - r["said_at"] >= SILENT:
            continue
        key, said = f"{KIND}:{_sign(r, newest)}", bool(r["change"] or r["why"])
        was = on.get(rid)
        gave_up = was and (problems.get(was["key"]) or {}).get("state") == "gave_up"
        if was and not (gave_up and said and was["key"] != key):
            was["name"] = r["name"]
            continue
        open_ = sorted({m["key"] for m in on.values()}, key=lambda k: max(m["since"] for m in on.values() if m["key"] == k))
        open_ = [k for k in open_ if (problems.get(k) or {}).get("state") != "gave_up"]
        if key not in open_ and open_:
            if not said:
                key = open_[-1]
            else:
                # The problem of a Rouh that could not say why is most likely this one.
                key = next((k for k in reversed(open_) if k.endswith("-stuck")), key)
        on[rid] = {"key": key, "name": r["name"], "target": newest, "since": now}


def _well(r: dict, target: str) -> bool:
    return bool(r["version"]) and not failing(r) and _key(r["version"]) >= _key(target)


def _gone(r: dict | None, now: float) -> str:
    """Why a Rouh that was failing is waited for no more, though it was not seen well; "" to wait on."""
    if r is None:
        return "it is on rouh.land no more"
    if not r["version"]:
        return "it no longer says its version"
    if not failing(r) and r["why"] in update_report.OWNERS:
        return update_report.WHY[r["why"]]
    if now - max(r["said_at"], r["seen_at"]) >= SILENT:
        return "it has not been heard from for two weeks"
    return ""


# --- the look -----------------------------------------------------------------------------------------


def _names(names: list[str]) -> str:
    names = sorted(set(names))
    if len(names) == 1:
        return f"the Rouh called {names[0]}"
    if len(names) <= MOST_NAMED:
        return "the Rouhs called " + ", ".join(names[:-1]) + " and " + names[-1]
    return f"{len(names)} Rouhs ({', '.join(names[:MOST_NAMED])} and others)"


def _day(at: float) -> str:
    when = dt.datetime.fromtimestamp(at, dt.timezone.utc)
    return f"{when.day} {when:%B, %H:%M} UTC"


def _problem(key: str, bad: list[dict], out: dict[str, float], newest: str, now: float) -> dict:
    """The observation of a problem that still stands: ``bad`` are its Rouhs that still fail."""
    one = len(bad) == 1
    tried = sorted({r["tried"] for r in bad if r["tried"]}, key=_key)
    release = tried[-1] if tried else ""
    changes = {r["change"]: _ours(r["change"]) for r in bad if r["change"]}
    whys = sorted({r["why"] for r in bad if r["why"]})
    here = sorted({r["version"] for r in bad}, key=_key)
    many, whose = _names([r["name"] for r in bad]), "that Rouh" if one else "those Rouhs"
    version = f"version {release or newest}"
    why = " and ".join(update_report.WHY[w] for w in whys)
    if not one:
        why = why.replace("that Rouh's", "those Rouhs'")
    facts = [f"{len(bad)} Rouh{'' if one else 's'} of other people said so to rouh.land. {'It runs' if one else 'They run'} {', '.join(here)}; the newest "
             f"release is {newest}, of {_day(out.get(newest, now))}.",
             "Tried: " + (", ".join(tried) if tried else "not said (their code is from before a Rouh said why)") + "."]
    facts += [f"It stopped at Rouh's own published change {c} on main: “{said}”." for c, said in sorted(changes.items())[:5]]
    if whys:
        facts.append("Why, from the fixed list in rouh/update_report.py: " + "; ".join(f"{w} ({update_report.WHY[w]})" for w in whys) + ".")
    facts.append("That is everything there is to know: a Rouh never sends its owner's changes, an error or a file, and you have no access to any "
                 "of these machines and must not look for one.")
    shared = {"what": f"{many} could not take {version} of Rouh and still run{'s' if one else ''} {' or '.join(here)}" + (f", because {why}" if why else ""),
              "brief_what": f"an update of Rouh's shared code does not go in on {'a Rouh' if one else 'several Rouhs'} of other people",
              "name": f"{version} did not go in on {many}", "facts": facts, "sign": [key],
              "means": f"{whose[0].upper() + whose[1:]} work{'s' if one else ''} as before, and yours is not affected."}
    # A new failure is one of a release that came out after the last job ended, so the same word said again
    # every six hours is none.
    return _o(key, True, at=max((out.get(t, 0.0) for t in tried), default=0.0), **shared)


def _o(key: str, broken: bool | None, **more) -> dict:
    from . import self_repair

    return self_repair._o(key, broken, **more)


def look(state: dict, now: float) -> list[dict]:
    """The observations for `self_repair.observe`. While rouh.land cannot be asked, nothing is known, and what
    is open stays open."""
    kept, problems = state.setdefault(KIND, {}), state.get("problems") or {}
    on = kept.setdefault("on", {})
    unknown = [_o(k, None) for k in sorted({m["key"] for m in on.values()})]
    if now - float(kept.get("tried_at") or 0) < ASK_EVERY:
        return kept.get("last") or unknown
    kept["tried_at"] = now
    try:
        got = ask(sorted(on)[:200])
        rows = {r["id"]: r for r in (_row(x) for x in got["rouhs"][:1000]) if r is not None}
        out = {r["number"]: _at(r.get("at")) for r in got["releases"][:1000] if isinstance(r, dict) and _fits(_NUMBER, r.get("number"))}
        if not out:
            raise ValueError("rouh.land named no release")
    except Exception as exc:  # noqa: BLE001 - asked again at a later look
        kept.update(error=f"{type(exc).__name__}: {str(exc)[:200]}", last=unknown)
        log.info("the Rouhs whose update failed could not be asked after: %s", kept["error"])
        return unknown
    kept.update(read_at=now, error="")
    newest = max(out, key=_key)
    _sort(kept, problems, rows, newest, now)
    _tell_apart(kept, rows, out, now)
    kept["last"] = [_judge(kept, key, problems.get(key) or {}, rows, out, newest, now) for key in sorted({m["key"] for m in on.values()})]
    return kept["last"]


def _judge(kept: dict, key: str, p: dict, rows: dict, out: dict, newest: str, now: float) -> dict:
    on = kept["on"]
    mine = {rid: m for rid, m in on.items() if m["key"] == key}
    left = {}
    for rid, m in mine.items():
        r = rows.get(rid)
        if r is not None and _well(r, m["target"]):
            m["well"] = r["version"]
        elif gone := _gone(r, now):
            m["gone"] = gone
        else:
            m.pop("well", None), m.pop("gone", None)
            left[rid] = m
    if not left:
        for rid in mine:
            on.pop(rid)
        well = [m for m in mine.values() if m.get("well")]
        if well:
            v = sorted({m["well"] for m in well}, key=_key)
            return _o(key, False, at=now, good=f"{_names([m['name'] for m in well])} now run{'s' if len(well) == 1 else ''} version {' or '.join(v)}")
        return _o(key, False, at=now, lost=True, good=f"{_names([m['name'] for m in mine.values()])}: "
                  + "; ".join(sorted({m["gone"] for m in mine.values()})))
    bad = [rows[rid] for rid in left if failing(rows[rid])]
    tries = p.get("tries") or []
    ended = float(tries[-1].get("ended_at") or 0) if tries else 0.0
    if ended and tries[-1].get("how") in ("done", "idle"):
        # The repair is judged by a Rouh that has had it: one that failed on a release from after it, or that still
        # says so once it had the time to take one. A Rouh whose computer is off says nothing about the repair.
        bad = [r for r in bad if out.get(r["tried"], 0) > ended or r["said_at"] > ended + TAKES]
    return _problem(key, bad, out, newest, now) if bad else _o(key, None)


# --- behind and silent --------------------------------------------------------------------------------


def _tell_apart(kept: dict, rows: dict, out: dict, now: float) -> None:
    """The Rouhs that are far behind or silent, each told once: put under ``kept["say"]`` for the caller."""
    told = kept.setdefault("told", {})
    for rid, r in sorted(rows.items()):
        if not r["version"]:
            continue
        after = sorted((n for n in out if _key(n) > _key(r["version"])), key=_key)
        silent = now - max(r["said_at"], r["seen_at"]) >= SILENT
        far = (bool(after) and now - out[after[0]] >= FAR and now - r["said_at"] < HEARD and rid not in kept["on"]
               and r["why"] not in update_report.OWNERS and not failing(r))
        for what, is_so in (("silent", silent), ("far", far)):
            key = f"{what}:{rid}"
            if not is_so:
                if (what == "far" and not after) or (what == "silent" and not silent):
                    told.pop(key, None)
                continue
            if key in told:
                continue
            told[key] = now
            kept.setdefault("say", []).append(_silent(r) if what == "silent" else _far(r, after, out))
    kept["told"] = {k: v for k, v in told.items() if now - v < 120 * 86400}


def _silent(r: dict) -> dict:
    return {"key": f"silent:{r['id']}:{int(max(r['said_at'], r['seen_at']))}", "title": f"Not heard from for two weeks: the Rouh called {r['name']}",
            "body": f"Nothing for you to do. It last spoke to rouh.land on {_day(max(r['said_at'], r['seen_at']))}, on version {r['version']}. "
                    "Most often its computer is off or it was taken away, so Rouh repairs nothing."}


def _far(r: dict, after: list[str], out: dict) -> dict:
    n = len(after)
    return {"key": f"far:{r['id']}:{r['version']}", "title": f"Far behind: the Rouh called {r['name']}",
            "body": f"Nothing for you to do. It is on and says no update failed, but it runs version {r['version']}, and the next one came out on "
                    f"{_day(out[after[0]])} ({n} release{'' if n == 1 else 's'} ago). Its owner may have chosen to press for each update."}


def take_said(state: dict) -> list[dict]:
    """What is to be told apart from a repair, once."""
    return (state.get(KIND) or {}).pop("say", None) or []


def error(state: dict) -> str:
    return str((state.get(KIND) or {}).get("error") or "")


__all__ = ["KIND", "ask", "error", "failing", "look", "take_said"]
