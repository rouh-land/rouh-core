"""What every part of Trials stands on: whose a row is, the clock, words cut to length, a screen's name and key, the
devices, how bad a problem can be, the numbers that are never given twice, and what is raised when something cannot be
done.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("rouh.trials")

#: The model uses on the Models page (`rouh/modeldefaults.py`).
USE = "trial_tester"
MATCH_USE = "trial_matcher"
#: Writing a whole tester from a sentence, and Rouh's side of a problem's discussion.
WRITE_USE = "trial_writer"
TALK_USE = "trial_discuss"
#: A short name for each step of a try from before steps had one, written once and kept (`name_steps`).
NAME_USE = "trial_step_names"

#: How bad a problem is, worst first, as the page says it.
HOW_BAD = ("blocked", "confused", "annoyed", "minor")
HOW_BAD_NAMES = {"blocked": "Stopped the tester", "confused": "Confused the tester", "annoyed": "Annoyed the tester",
                 "minor": "Small"}

#: A try's two modes (Petar, 4 November 2026). auto: a test while a feature is built; its builder fixes
#: what tripped the tester, within what was already approved, and tries again, at most two rounds, then it
#: ships, with nobody asked. review: one the owner asked for in their own words ("Have Vesela test this");
#: a report of the walk-through, results and suggestions to read and discuss, and nothing is fixed or
#: shipped from it until the owner chooses what and how. Naming a tester alone never makes a review: the
#: request to have someone test it does.
MODES = ("auto", "review")
MODE_NAMES = {"auto": "Automatic test while building", "review": "Review you asked for"}
#: A trial's states.
STATES = ("queued", "running", "passed", "failed", "broken")
#: The most steps one trial takes before the tester is asked to stop, and the most rounds there are.
#: 30 until 3 December 2026, 60 that morning, 90 since that afternoon (Petar: "60 might be too little.
#: 90 steps is better"). At the last one the server writes the ending itself (`step`).
MOST_STEPS = 90
ROUNDS = 3

#: The three screens a try is made on: a phone's and a tablet's (by touch) and a desktop's (by mouse), and their
#: names (a tablet since Petar, 2 December 2026). Each tester has one as their usual screen (`TrialTester.device`),
#: which a try uses unless the one who starts it picks another.
DEVICES = ("phone", "tablet", "desk")
DEVICE_NAMES = {"phone": "Phone", "tablet": "Tablet", "desk": "Desktop"}
#: The size of each, in CSS pixels, as `rouh-trial run` opens it.
DEVICE_SIZES = {"phone": (390, 844), "tablet": (820, 1180), "desk": (1440, 900)}


def device_of(value) -> str:
    """phone, tablet or desk, from what a person, a tool or a run said ("desktop", "desk", "ipad", "mobile")."""
    v = str(value or "").strip().lower()
    if v in ("desk", "desktop", "computer", "laptop", "wide"):
        return "desk"
    if v in ("tablet", "ipad"):
        return "tablet"
    return "phone"


#: A test world's own hosts: an address on one of them is a page of Rouh, read by its path alone.
LOCAL_HOSTS = ("127.0.0.1", "localhost", "0.0.0.0", "::1")


def outside_url(page) -> str:
    """The whole address when a try begins on a site that is not Rouh (https://rouh.land), else "". Petar,
    2 December 2026: Helia's two tries of https://rouh.land opened Rouh's own Guide, because the address was cut
    to its path, "/", and her run was told to begin at Rouh's first screen in a test world."""
    p = str(page or "").strip()
    m = re.match(r"^(https?)://([^/?#\s]+)", p, flags=re.I)
    if not m:
        return ""
    host = m.group(2).rsplit("@", 1)[-1]
    host = host.strip("[]") if host.startswith("[") else host.split(":")[0]
    return "" if host.lower() in LOCAL_HOSTS else p


def page_of(page) -> str:
    """Where a try begins, as it is kept: an outside site's whole address, or a page of Rouh by its path."""
    p = str(page or "").strip()
    if not p:
        return ""
    if outside_url(p):
        return outside_url(p)
    if not p.startswith("/"):
        p = "/" + re.sub(r"^[a-z]+://[^/]+/?", "", p, flags=re.I)
    return p


class Refused(ValueError):
    """What the person or a run asked cannot be done, in a sentence to say."""


class NotFound(Refused):
    pass


class Paused(Refused):
    """The tester (or everyone) is paused, so no try was started. Not a failure: a build that meets it
    skips its trial, says `SKIPPED` in its report, and carries on."""

    def __init__(self, message: str, *, tester: str = "", everyone: bool = False):
        super().__init__(message)
        self.tester, self.everyone = tester, everyone


class _Whose:
    """Who a row belongs to, for the functions that are handed a row rather than a person."""

    def __init__(self, org_id, user_id):
        self.org_id, self.user_id = str(org_id), str(user_id)


def _whose(who) -> dict:
    return {"org_id": str(who.org_id), "user_id": str(who.user_id)}


def _m():
    from rouh import models

    return models


def _now() -> float:
    return time.time()


def _cut(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def screen_name(title: str, key: str = "") -> str:
    """A screen as a person would name it: the browser tab's words without Rouh's own name after them."""
    name = re.sub(r"\s+[-–|]\s*Rouh\s*$", "", _cut(title, 200)).strip()
    return name if name and name != "Rouh" else ("Rouh's first screen" if key in ("", "/") else name or key)


def screen_key(url: str) -> str:
    """Which screen an address is, the same for every one of its kind: the path, with every number
    in it taken out (`/evolution/testing/12` is `/evolution/testing/#`), and no query. A page of a site that is
    not Rouh keeps its site in front (`rouh.land/`, `rouh.land/synapse`): Petar, 2 December 2026, Helia's try of
    https://rouh.land said "(/)" at every step, and its problems were filed with those of Rouh's own first screen."""
    raw = str(url or "").strip()
    host = ""
    if outside_url(raw):
        host = re.match(r"^[a-z]+://([^/?#\s]+)", raw, flags=re.I).group(1).rsplit("@", 1)[-1].lower()
        host = re.sub(r"^www\.", "", host)
    path = re.sub(r"^[a-z]+://[^/?#]+", "", raw, flags=re.I).split("?", 1)[0].split("#", 1)[0]
    path = re.sub(r"(?<=/)(?:[A-Z]{2,5}-)?\d+(?=/|$)", "#", path or "/")
    path = path.rstrip("/") or "/"
    return host + path if host else path


def shots_dir(who, trial_id: int) -> Path:
    from rouh.config import config

    return Path(config.data_dir) / "trials" / re.sub(r"[^\w.-]", "_", str(who.org_id)) / str(int(trial_id))


def _json_in(text: str) -> dict | None:
    """The first whole JSON object in a model's words, fenced or not, with words around it or not."""
    text = str(text or "")
    decoder = json.JSONDecoder()
    best = None
    i = text.find("{")
    while i >= 0:
        try:
            got, _ = decoder.raw_decode(text, i)
        except ValueError:
            got = None
        if isinstance(got, dict):
            if "do" in got or "ending" in got or "matches" in got:
                return got
            best = best or got
        i = text.find("{", i + 1)
    return best


#: The kinds of row numbered from a counter: a try, a journey, a job and a problem.
COUNTED = ("Trial", "TrialJob", "TrialRequest", "TrialProblem")


def _number_next(model, who) -> int:
    """The next number of a try, a journey, a job or a problem, taken from its counter (`TrialCounter`), which only
    ever goes up. A number is never given out twice, even after its row was taken out (Petar, 2 December 2026: a
    new try of Helia's got 479 again, the number of a deleted try, and showed that try's pictures; "make sure you
    never reuse an old number/old run for new one"). A counter used for the first time starts from the highest
    number there is; after that the rows left never lower it."""
    from django.db import IntegrityError, transaction
    from django.db.models import Max

    M = _m()
    kind = model.__name__
    for _ in range(3):
        try:
            with transaction.atomic():
                row = M.TrialCounter.objects.select_for_update().filter(**_whose(who), kind=kind).first()
                if row is None:
                    top = int(model.objects.filter(**_whose(who)).aggregate(n=Max("number"))["n"] or 0)
                    row = M.TrialCounter.objects.create(**_whose(who), kind=kind, last=top)
                # A row numbered by hand (a merge, a self-check) never lets the counter fall behind it.
                top = int(model.objects.filter(**_whose(who), number__gt=row.last).aggregate(n=Max("number"))["n"] or 0)
                row.last = max(row.last, top) + 1
                row.save(update_fields=["last"])
                return row.last
        except IntegrityError:
            continue  # two first uses at once: the other made the counter, so take from it
    raise RuntimeError(f"no number could be taken for a {kind}")


def _retire_numbers(who, **highest) -> None:
    """The numbers of rows taken out, {kind: number}: their counters are made to be past them, so they are never
    given out again, even by a counter that had never been used before they went."""
    from django.db.models import Max

    M = _m()
    models_of = {"Trial": M.Trial, "TrialJob": M.TrialJob, "TrialRequest": M.TrialRequest, "TrialProblem": M.TrialProblem}
    for kind, n in highest.items():
        if not n or kind not in models_of:
            continue
        row = M.TrialCounter.objects.select_for_update().filter(**_whose(who), kind=kind).first()
        if row is None:
            top = int(models_of[kind].objects.filter(**_whose(who)).aggregate(n=Max("number"))["n"] or 0)
            M.TrialCounter.objects.create(**_whose(who), kind=kind, last=max(top, int(n)))
        elif row.last < int(n):
            row.last = int(n)
            row.save(update_fields=["last"])
