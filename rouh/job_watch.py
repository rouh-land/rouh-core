"""Whether each of Rouh's own scheduled jobs really ran last night, and really worked.

Petar, 5 November 2026, after the move to containers: "I keep discovering more and more issues
since we moved to containers." From 1 to 5 November every nightly Synapse attempt (#47 to #51)
ended with nothing done, because its worker could not reach the database from the worker
container, and every nightly refactoring run (nights 17 to 21) was stopped a minute after it
started, because Codex was not signed in there. Each of them was still "scheduled", and the run
list said each one had ended; nothing said that none of them had worked. So this looks, every
morning, at what each job left behind, not at whether it is on Clockwork:

- **Clockwork's own row** for each of Rouh's server jobs (`reminders.SERVER`): it must have been
  started at its last due time, and what it said then (`last_said`) must not be that it could not
  start.
- **The job's own record**, where it keeps one: the Synapse attempt (`improvements.latest`), the
  refactoring night (`nightly_refactor.latest`), the feature run's night (its Clockwork line).
- **The backups**: a nightly copy of the database from the last day, and an off-site copy sent in
  the last eight days, where one is set up (`rouh/offsite.py`).
- **Rouh's shared rules** (task 140, step 140-17): the daily fetch of https://rouh.land/rules/defaults.json
  (`rouh/ruledefaults.py`) must have worked in the last two days. From 30 October to 11 November 2026 it
  answered 404 and nothing said so, and every Rouh born then started without the rules that send work to a job.
- **Releases**, on the Rouh that makes them: a change on rouh-core's main left more than a day without a
  release (`code_release.held_back`). From 16 to 21 December 2026 none went out and nothing said so.
- **The workspace's copy on GitHub**, where the owner named a repository for it: it must hold Rouh's newest
  save (`workspace_follow.copy_health`). From 9 to 24 December 2026 it could not be reached and nothing said so.

`check(who)` says it all, one entry a job, and `human` is it in a sentence or two. The core runs
it every half hour (`runtime._job_watch_loop`), keeps the newest answer in the data directory for
server_health, and in the morning on the owner's clock says the failures as one notice that goes on
to the phone (`alarm_due`): the morning after a job starts failing, and the same failures again only a
week on. A morning where everything ran says nothing.

    python manage.py job_watch          the same, in words, from a shell in the core
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import time
from typing import Any

log = logging.getLogger("rouh.job_watch")

#: How late a daily job may be started before it counts as not having run.
GRACE_S = 45 * 60
#: A nightly copy of the database older than this is not last night's.
NIGHTLY_HOURS = 30
#: An off-site copy older than this means a weekly one was missed.
OFFSITE_DAYS = 8
#: The morning hour, on the owner's clock, at which failures are said.
ALARM_HOUR = 7
#: What a Clockwork line says when its job did not start (`timekeeper._server_job_line`).
NOT_STARTED = ("could not", "not started", "tried now, could not", "tried now, not started")
#: Words in a job's own line that mean it ran and failed.
FAILED_WORDS = ("could not", "failed", "short because", "without saying what it did", "not started")


def _plain(text: str) -> str:
    """One line: a traceback's last line, never its frames."""
    text = str(text or "")
    if "Traceback" in text or "\n  File " in text:
        last = [ln.strip() for ln in text.splitlines() if ln.strip()]
        head = text.split(":", 1)[0] if ":" in text.splitlines()[0] else ""
        text = (head + ": " if head and head not in last[-1] else "") + (last[-1] if last else "")
    return " ".join(text.split())


def _entry(job: str, title: str, ok: bool | None, why: str = "", *, last_at: float | None = None,
           said: str = "") -> dict:
    why, said = _plain(why), _plain(said)
    return {"job": job, "title": title, "ok": ok, "why": why[:500], "said": said[:400],
            "last_at": _stamp(last_at) if last_at else ""}


def same_failure(jobs: list[dict]) -> dict[str, str]:
    """The failures that are another job's, seen a second time: {the entry's job: the job that failed}. An entry
    says whose part it is (`part_of`), and counts as that one's only while that one failed too, so a failure
    nothing else says stays its own."""
    broken = {j.get("job") for j in jobs if j.get("ok") is False}
    return {str(j["job"]): str(j["part_of"]) for j in jobs
            if j.get("ok") is False and j.get("part_of") in broken and j.get("part_of") != j.get("job")}


def _stamp(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _previous_due(row, now: float) -> float | None:
    """When a repeating row was last due, from its next time: a day (or a week) before it."""
    nxt = getattr(row, "next_at", None)
    if not nxt:
        return None
    step = {"daily": 86400, "weekdays": 86400, "weekly": 7 * 86400}.get(str(row.repeat or ""), 0)
    if not step:
        return None
    due = float(nxt) - step
    while due > now:
        due -= step
    return due


def _clockwork(row, now: float) -> dict:
    """One server job's Clockwork row: did it start at its last time, and what did it say."""
    title = str(row.title or row.job or "a job")
    said = str(row.last_said or "")
    if str(row.state or "on") != "on":
        return _entry(row.job, title, None, "paused on Clockwork (Schedule)", last_at=row.last_at, said=said)
    due = _previous_due(row, now)
    if due is not None and due > float(row.created_at or 0) + 60:
        if not row.last_at or float(row.last_at) < due - GRACE_S:
            return _entry(row.job, title, False,
                          f"it was due {_stamp(due)} and did not start"
                          + (f"; the last time it started was {_stamp(float(row.last_at))}" if row.last_at else ""),
                          last_at=row.last_at, said=said)
    if said.lower().startswith(NOT_STARTED):
        return _entry(row.job, title, False, said, last_at=row.last_at, said=said)
    if not row.last_at:
        return _entry(row.job, title, None, "it has not had its first night yet", said=said)
    return _entry(row.job, title, True, "", last_at=row.last_at, said=said)


def _synapse(who, entry: dict) -> dict:
    from .synapse.lab import improvements, nightly

    # A night whose worker has ended is closed first, with its reason, as the morning brief and the next
    # night do (`improvements.settle`): until then it reads as still running, and so as fine.
    improvements.settle(str(who.org_id), str(who.user_id), run_state=nightly.run_state)
    got = improvements.latest(str(who.org_id), str(who.user_id))
    if not got:
        return entry
    if got.get("outcome") == "failed":
        why = str(got.get("conclusion") or got.get("report") or "no reason was written on it")
        return {**entry, "ok": False, "why": f"attempt {got.get('number')} failed: {why}"[:500]}
    if got.get("outcome") in ("", None, "running"):
        return entry
    if got.get("outcome") == "held":
        # Held off to leave the owner's plan to them: the night did as it should. Nights with nothing measured for
        # too long are the measurement's own failure (`synapse/health.bench`).
        return {**entry, "why": f"attempt {got.get('number')}: {got.get('conclusion')}"[:500]}
    return {**entry, "why": f"attempt {got.get('number')}: {got.get('outcome')}"}


def _refactor(who, entry: dict) -> dict:
    from . import nightly_refactor

    nightly_refactor.settle(who)
    row = nightly_refactor.latest(who)
    if row is None:
        return entry
    line = nightly_refactor.line_of(row)
    ended = str(row.state or "") == "ended" or (
        bool(row.run_id) and nightly_refactor.run_state(row.run_id) in nightly_refactor.ENDED)
    if not row.outcome and ended:
        # How its run ended, with the run's own reason (`nightly_refactor.settle`, `run_ended`).
        return {**entry, "ok": False, "why": line}
    if row.outcome == "failed":
        return {**entry, "ok": False, "why": line}
    return {**entry, "why": line} if entry["ok"] else entry


def _said_failed(entry: dict) -> dict:
    """A job whose own Clockwork line says it ran and failed."""
    if entry["ok"] and any(w in entry["said"].lower() for w in FAILED_WORDS):
        return {**entry, "ok": False, "why": entry["said"]}
    return entry


def _base_patch(who, entry: dict) -> dict:
    """The nightly base patch check: a level that passed and is merged but not yet published is
    said as that, never as a failure (Petar, 28 November 2026: 1.0.12, 1.0.22 and 1.0.23 were said
    to have failed while each one waited for his yes; since that day nothing waits for it, and a
    level publishes by itself); a level that failed is a failure."""
    from . import base_patches

    rec = base_patches.record()
    waiting = rec.get("waiting")
    got = _said_failed(entry)
    if not waiting:
        return got
    pending = rec.get("pending") or {}
    line = base_patches.waiting_line(waiting, pending.get("level", "") if pending.get("queued") else "")
    if got["ok"] is False:
        return {**got, "why": f"{got['why']}; {line}"[:500]}
    return {**entry, "ok": None, "why": line}


def _dream(who, entry: dict) -> dict:
    """Synapse's nightly dream: the night itself finished, not only Clockwork's start (`synapse/health.py`)."""
    from .synapse import health

    return health.dream_record(who, entry)


#: The memory lab's jobs on Clockwork: checked only where its nights run (`memory_lab.nights`). On any other Rouh a
#: row or an attempt left from before the lab was gated is nothing its owner should hear of (Petar, 22 December 2026).
LAB_JOBS = ("synapse_nightly", "synapse_heldout")

#: The job's own record, read after its Clockwork row, where it keeps one.
OWN_RECORD = {"synapse_nightly": _synapse, "nightly_refactor": _refactor, "base_patch": _base_patch,
              "synapse_dream": _dream}


def _backups(now: float) -> list[dict]:
    from . import offsite

    out = []
    n = offsite.nightly()
    if n.get("on"):
        fresh = bool(offsite.newest_nightly(NIGHTLY_HOURS))
        out.append(_entry("backup.nightly", "Nightly copy of the database", fresh,
                          "" if fresh else n.get("human", "no nightly copy from the last day"), said=n.get("human", "")))
    if offsite.set_up():
        last = offsite.status()
        good = (last.get("last_good") or {}).get("ts") or 0
        ok = bool(good) and now - float(good) < OFFSITE_DAYS * 86400
        why = "" if ok else (offsite.describe().get("human") or "no off-site copy in the last eight days")
        out.append(_entry("backup.offsite", "Weekly off-site copy", ok, why,
                          last_at=float(good) if good else None, said=offsite.describe().get("human", "")))
    return out


#: How long the shared rules may go unfetched before it is said as a failure: two daily fetches missed.
RULES_DAYS = 2


def _rule_defaults(now: float) -> dict:
    """Whether this Rouh fetched the shared rules from rouh.land lately (`ruledefaults.fetch`), as a job of
    its own. Not fetched since it started is said, not alarmed about: the first fetch comes soon after."""
    from . import ruledefaults
    from .config import config

    title = "Rouh's shared rules from rouh.land"
    try:
        from . import code_update

        if code_update.on_its_own():
            return _entry("rules.defaults", title, None, "this Rouh is Independent: it fetches nothing from rouh.land")
    except Exception:  # noqa: BLE001 - checked as for a Connected Rouh
        log.exception("whether this Rouh is Independent could not be told")
    url = getattr(config, "rule_defaults_url", "") or ""
    if not url:
        return _entry("rules.defaults", title, None, "no address is set (ROUH_RULE_DEFAULTS_URL is empty)")
    said = ruledefaults.fetched_said()
    if not said:
        return _entry("rules.defaults", title, None, "not fetched yet since Rouh started")
    ok_at = float(said.get("ok_at") or 0)
    if said.get("ok"):
        return _entry("rules.defaults", title, True, last_at=ok_at,
                      said=f"revision {said.get('revision')}, {said.get('rules')} rules")
    if ok_at and now - ok_at < RULES_DAYS * 86400:
        return _entry("rules.defaults", title, True, last_at=ok_at,
                      said=f"the last try failed ({said.get('error')}); the one before worked")
    since = f"since {_stamp(ok_at)}" if ok_at else "ever"
    return _entry("rules.defaults", title, False,
                  f"{url} has not given them {since}: {said.get('error') or 'no answer'}. A Rouh keeps the rules "
                  "it has; new ones and changes reach nobody until it answers again",
                  last_at=ok_at or None, said=str(said.get("error") or ""))


def _workspace_copy(now: float) -> dict | None:
    from . import workspace_follow

    got = workspace_follow.copy_health(now)
    if got is None:
        return None
    ok, said = got
    return _entry("workspace.copy", "The workspace's copy in your own repository", ok, "" if ok else said, said=said)


def _releases(now: float) -> dict | None:
    """On the Rouh that makes the releases every other Rouh takes (`code_update.makes_releases`): whether a
    change on rouh-core's main has waited more than a day with no release (`code_release.held_back`). From 16 to
    21 December 2026 no release went out, every look said only "master's check result could not be read", and
    nothing told anyone for five days; Maria's Rouh said it had the newest release, 1.15, while a hundred changes
    waited. None on every other Rouh."""
    from . import code_release, code_update

    if not code_update.makes_releases():
        return None
    title = "Releases for every other Rouh"
    rel = code_release._state().get("released") or {}
    held = code_release.held_back(now)
    if not held:
        return _entry("releases", title, True, last_at=float(rel.get("at") or 0) or None,
                      said="the newest changes on main are released, or have waited less than a day")
    n = held["waiting"]
    said = held["said"].removeprefix("No new release: ").rstrip(".")
    why = (f"{n} change{'s' if n != 1 else ''} on main {'have' if n != 1 else 'has'} waited since "
           f"{_stamp(held['since'])} with no release, so no other Rouh gets {'them' if n != 1 else 'it'}"
           + (f". The last look said: {said}" if said else ""))
    return _entry("releases", title, False, why, last_at=float(rel.get("at") or 0) or None, said=held["said"])


def _where(path: str, env: str) -> str:
    """Where a secret comes from: Settings, Keys, its file, the settings file's environment, or nowhere."""
    from . import service_keys

    if service_keys.stored(env):
        return "Anatomy (Settings), Connections, Keys"
    if path and os.path.exists(path):
        return f"the file {path}"
    if (os.environ.get(env) or "").strip():
        return f"the settings file ({env})"
    return ""


def secrets() -> list[dict]:
    """Whether the secrets the scheduled jobs need reach this Rouh, and from where: the bot that says
    the morning's alarm, the mail key and the encryption key. Never a value. One that is not set is said
    (ok None) and never alarmed about: an installation may simply not have set it up."""
    from . import mailer, telegram
    from .config import config

    out = []
    tg = telegram.Telegram(config.telegram_file, api_base=config.telegram_api_base).configured()
    src = _where(config.telegram_file, "ROUH_TELEGRAM_BOT_TOKEN")
    # A key only in its file is in no copy of this Rouh, so a restore would lose it (`telegram_bot.carry_over`).
    lone = tg and src.startswith("the file ")
    out.append(_entry("secret.telegram", "Rouh's Telegram bot", (not lone) if tg else None,
                      f"its key is only in {src}, which no backup carries: paste it in Anatomy (Settings), Connections, "
                      "Telegram, and a restore brings it back" if lone else f"from {src}" if tg else "no bot is set, so nothing reaches the phone: the owner sets it in Anatomy (Settings), "
                      "Connections, Telegram (/anatomy/connections/telegram), with nothing to restart"))
    mail = mailer.ready(config)
    src = _where(config.brevo_file, "ROUH_BREVO_API_KEY")
    out.append(_entry("secret.mail", "Rouh's own mail (Brevo)", True if mail else None,
                      f"from {src}" if mail else "no sender address or no Brevo key, so Rouh's own letters are not sent: "
                      "the owner sets both in Anatomy (Settings), Connections, Keys"))
    key = bool(os.environ.get("ROUH_ENCRYPTION_KEY") or getattr(config, "encryption_key", ""))
    out.append(_entry("secret.encryption", "The key credentials are sealed with", True if key else None,
                      "from the environment" if key else "ROUH_ENCRYPTION_KEY is not set: a key beside the data is used"))
    return out


def check(who, now: float | None = None) -> dict:
    """Every scheduled job of this person's Rouh: whether it ran at its last time and worked."""
    from . import memory_lab, reminders

    now = now or time.time()
    jobs: list[dict] = []
    rows = reminders._model().objects.filter(user_id=who.user_id, org_id=who.org_id,
                                             kind=reminders.SERVER).order_by("id")
    nights = memory_lab.nights(str(who.org_id))
    for row in rows:
        if str(row.job or "") in LAB_JOBS and not nights:
            continue
        try:
            entry = _clockwork(row, now)
            own = OWN_RECORD.get(str(row.job or ""))
            if entry["ok"] is False and own is not None and not entry["why"].startswith("it was due"):
                # Started at its time: the job's own record says how it went, not the words of its line.
                entry = {**entry, "ok": True, "why": ""}
            if entry["ok"] and own is None:
                entry = _said_failed(entry)
            if own is not None and entry["ok"] is not False:
                entry = own(who, entry)
            elif own is not None and entry["ok"] is False:
                extra = own(who, {**entry, "ok": True, "why": ""})
                if extra.get("why"):
                    entry = {**entry, "why": f"{entry['why']}; {extra['why']}"[:500]}
        except Exception as exc:  # noqa: BLE001 - one job that cannot be read is said, not hidden
            log.exception("a scheduled job could not be checked")
            entry = _entry(str(row.job or ""), str(row.title or ""), False,
                           f"it could not be checked: {type(exc).__name__}: {exc}")
        jobs.append(entry)
    try:
        # Memory's own health (Petar, 20 December 2026): ingestion, failed items, the queue, the nightly
        # measurement and its drift, from what each left behind (`synapse/health.py`).
        from .synapse import health

        jobs += health.checks(who, now)
    except Exception as exc:  # noqa: BLE001
        log.exception("memory's health could not be checked")
        jobs.append(_entry("memory", "Memory's health", False, f"it could not be checked: {type(exc).__name__}: {exc}"))
    try:
        jobs += _backups(now)
    except Exception as exc:  # noqa: BLE001
        jobs.append(_entry("backup", "Backups", False, f"they could not be checked: {type(exc).__name__}: {exc}"))
    try:
        jobs.append(_rule_defaults(now))
    except Exception as exc:  # noqa: BLE001
        jobs.append(_entry("rules.defaults", "Rouh's shared rules from rouh.land", False,
                           f"it could not be checked: {type(exc).__name__}: {exc}"))
    try:
        got = _workspace_copy(now)
        if got:
            jobs.append(got)
    except Exception as exc:  # noqa: BLE001
        jobs.append(_entry("workspace.copy", "The workspace's copy in your own repository", False,
                           f"it could not be checked: {type(exc).__name__}: {exc}"))
    try:
        got = _releases(now)
        if got:
            jobs.append(got)
    except Exception as exc:  # noqa: BLE001
        jobs.append(_entry("releases", "Releases for every other Rouh", False,
                           f"they could not be checked: {type(exc).__name__}: {exc}"))
    try:
        jobs += secrets()
    except Exception as exc:  # noqa: BLE001
        jobs.append(_entry("secret", "Secrets", False, f"they could not be checked: {type(exc).__name__}: {exc}"))
    failed = [j for j in jobs if j["ok"] is False]
    if failed:
        human = (f"{len(failed)} of Rouh's {len(jobs)} scheduled jobs and the things they need did not work last time: "
                 + "; ".join(f"{j['title']} ({j['why']})" for j in failed))
    else:
        human = f"All of Rouh's scheduled jobs ran and worked last time, and what they need is there ({len(jobs)} checked)."
    return {"at": _stamp(now), "ts": now, "jobs": jobs, "failed": len(failed), "human": human}


# --- kept, and said once a morning ----------------------------------------------------------------

def _path() -> str:
    from .config import config

    return os.path.join(config.data_dir, "job-watch.json")


def kept() -> dict:
    try:
        with open(_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(result: dict, **extra: Any) -> None:
    path = _path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({**kept(), **result, **extra}, fh)
    os.replace(tmp, path)


#: The same failures are said again only this many days after they were last said.
SAME_AGAIN_DAYS = 7


def failing(result: dict) -> list[str]:
    return sorted(j["job"] for j in result.get("jobs") or [] if j.get("ok") is False)


def alarm_due(result: dict, local: dt.datetime, last: dict) -> bool:
    """At most once a day, from the morning hour on the owner's clock, and only when something failed:
    at once when a job fails that was not failing when it was last said, and the same failures again
    only a week on, so a job that stays broken is not a notice every morning."""
    now_failing = failing(result)
    if not now_failing or local.hour < ALARM_HOUR or last.get("alarmed_on") == local.date().isoformat():
        return False
    if set(now_failing) - set(last.get("alarmed_jobs") or []):
        return True
    try:
        said = dt.date.fromisoformat(str(last.get("alarmed_on")))
    except ValueError:
        return True
    return (local.date() - said).days >= SAME_AGAIN_DAYS


def alarm_title(result: dict) -> str:
    n = len(failing(result))
    return f"{n} of Rouh's night jobs did not work" if n != 1 else "One of Rouh's night jobs did not work"


def _plain_why(job: dict) -> str:
    """Why a job did not work, for the notice a person reads: in plain words, never an exception's name, an
    errno or a local address (task 232, R3: "ConnectError, Errno 111, a 127.0.0.1 URL. This is a log line, not
    a message for a person"). server_health and Clockwork keep the whole reason for whoever mends it."""
    from . import plain_failure

    why = str(job.get("why") or "")
    if not plain_failure.looks_raw(why):
        return why
    if job.get("job") == "rules.defaults":
        found = plain_failure.reason(why, "rouh.land") or "rouh.land did not give them"
        return (f"{found}, so this Rouh could not fetch them. It keeps the rules it has; new ones reach it once "
                "rouh.land answers again. Nothing to do unless it lasts a few days")
    found = plain_failure.reason(why, "a service it needs")
    return (found[0].upper() + found[1:] if found else "It stopped with a technical error") + \
        ". The details are on Clockwork (Schedule)"


def nothing_asked(who, result: dict, recovered: list[str]) -> bool:
    """Whether every job that failed says itself there is nothing to do (a rule fetch from rouh.land that
    mends itself): then the morning's notice waits under the bell rather than dropping in over the page
    (`rouh/first_settled.py`, quiet_no_action, problem 21247: "its own last line says there's nothing to do.
    Yet it takes the top of my screen")."""
    from . import first_settled

    bad = [j for j in result.get("jobs") or [] if j.get("ok") is False]
    if recovered or not bad or not first_settled.on(who, "quiet_no_action"):
        return False
    return all(first_settled.nothing_asked("", _plain_why(j)) for j in bad)


def alarm_text(result: dict, recovered: list[str] | None = None) -> str:
    """The failures first, each with why, then what failed in the night and came right by itself, then the
    jobs that did work, by name, so the notice alone says how the whole night went."""
    bad = [f"{j['title']}: {_plain_why(j)}" for j in result["jobs"] if j["ok"] is False]
    good = [j["title"] for j in result["jobs"] if j["ok"] is True and not str(j.get("job", "")).startswith("secret.")
            and not str(j.get("job", "")).startswith("memory.")]
    text = (f"Rouh's scheduled jobs: {len(bad)} did not work last time.\n"
            + "\n".join(f"- Did not work: {line}" for line in bad))
    if recovered:
        text += "\n- Failed in the night and came right by itself: " + ", ".join(recovered) + "."
    if good:
        text += "\n- Worked: " + ", ".join(good) + "."
    return text


def _without_repaired(result: dict) -> dict:
    """The check for the morning's notice: a job whose repair is under way by itself is left out, whatever
    its last run said, because the owner is told when that begins and how it ends (`rouh/self_repair.py`)."""
    from . import self_repair

    jobs = result.get("jobs") or []
    same = same_failure(jobs)
    return {**result, "jobs": [j for j in jobs if not self_repair.owned(str(j.get("job") or ""))
                               and not (j.get("job") in same and self_repair.owned(same[j["job"]]))]}


async def tick(who) -> dict:
    """The check, kept, and the morning's alarm when one is due."""
    import asyncio

    from . import clock, notices

    from .synapse import health

    result = await asyncio.to_thread(check, who)
    last = await asyncio.to_thread(kept)
    whole, result = result, await asyncio.to_thread(_without_repaired, result)
    with clock.person(who):
        local = clock.now()
    # A memory night that failed and came right before the morning is still said (task 85, item 1).
    recovered = [] if local.hour < ALARM_HOUR else health.unsaid(local.date(), set(failing(result)))
    titles = {j["job"]: j["title"] for j in result.get("jobs") or []}
    # A job this Rouh no longer checks did not come right: it is gone.
    recovered = [j for j in recovered if j in titles]
    said: list[str] = []
    if alarm_due(result, local, last) or (recovered and last.get("alarmed_on") != local.date().isoformat()):
        await notices.phone(alarm_text(result, [titles.get(j, j) for j in recovered]), kind="alarm",
                            key=f"job-watch:{local.date().isoformat()}",
                            who=who, title=alarm_title(result) if failing(result) else "Memory failed in the night",
                            link="/clockwork", at_once=False, quiet=nothing_asked(who, result, recovered))
        said = failing(result) + recovered
        await asyncio.to_thread(keep, whole, alarmed_on=local.date().isoformat(), alarmed_jobs=failing(result))
    else:
        await asyncio.to_thread(keep, whole)
        try:
            recent = (local.date() - dt.date.fromisoformat(str(last.get("alarmed_on")))).days < SAME_AGAIN_DAYS
        except ValueError:
            recent = False
        # Still failing and said on the phone this week: said, and said again only a week on.
        said = [j for j in failing(result) if recent and j in (last.get("alarmed_jobs") or [])]
    # One under repair is said by its repair (`rouh/self_repair.py`).
    said += [j for j in failing(whole) if j not in failing(result)]
    try:
        await asyncio.to_thread(health.note, whole, local.date(), said_jobs=said)
    except Exception:  # noqa: BLE001 - the ledger never stops the check
        log.exception("memory's ledger of days could not be written")
    return whole


def describe() -> dict:
    """What server_health says: the newest check, as kept, and memory's 60-day gate."""
    got = kept()
    if not got:
        return {"human": "Rouh has not checked its scheduled jobs yet since it started.", "failed": None, "jobs": []}
    try:
        from .synapse import health

        gate = health.gate()
    except Exception:  # noqa: BLE001
        gate = {}
    return {"at": got.get("at"), "failed": got.get("failed"), "jobs": got.get("jobs") or [],
            "human": got.get("human", ""), "memory_gate": gate}


def failed_why(job: str) -> str:
    """Why this scheduled job did not work last time, as the newest check found, or "" when it did (or
    nothing has checked yet). Clockwork's card says it after its last line (`reminders.view`)."""
    if not job:
        return ""
    try:
        for j in kept().get("jobs") or []:
            if j.get("job") == job and j.get("ok") is False:
                return str(j.get("why") or "")
    except Exception:  # noqa: BLE001 - a card is drawn whatever the check's file holds
        return ""
    return ""

