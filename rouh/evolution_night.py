"""The nightly run's instructions, when it runs, and what its brief says to build.

The brief carries Tuning's numbers, the mutation requests waiting, and every gene the person rejected,
kept or had mutated, with their reasons (`nightly_brief`)."""
from __future__ import annotations

import logging
from pathlib import Path

from . import owner
from .evolution_mutations import mutations_for_night
from .evolution_parameters import parameters
from .evolution_views import KEPT_KINDS
from .evolution_words import (
    DEFAULTS, KINDS, KIND_NAMES, PASSED, REJECTED_SAID, REJECTED_STATES, Refused, _cut, _models, _now,
    _whose, is_rejected, when_words)

log = logging.getLogger("rouh.evolution")

# Petar, 12 December 2026: "I don't think you should be controlling the nightly run like that - I don't
# know what you have set and I can't modify it. all instructions for nightly run should be in the prompt
# box that we have, don't you think? or a system prompt box?" So what the night follows is shown on
# Tuning, whole, beside the guiding prompt, and is his to change there. Until he changes it, it is the
# standard: the task's run.md where the installation keeps one (`nightly_feature.task_folder`), else the
# built-in `rouh/nightly_feature_run.md`. Once saved, his text is given whole to every night in their
# place (`nightly_feature.brief_for`). The rest of the night's brief (the tools, Tuning's numbers, his
# answers, ideas) is shown read-only beside it (`nightly_feature.preview`).

NIGHT_MOST = 60000


def night_standard() -> tuple[str, str]:
    """(the standard instructions, where they are read from, in words)."""
    from . import nightly_feature
    from .config import config

    folder = nightly_feature.task_folder()
    if folder:
        path = Path(config.assistant_repo or "") / folder / "run.md"
        try:
            return path.read_text(encoding="utf-8"), f"the task's run.md ({folder})"
        except OSError:
            log.exception("the task's run.md could not be read; showing the built-in instructions")
    return nightly_feature.built_in(), "Rouh's built-in instructions"


def night(who) -> dict:
    """The nightly run's instructions: {"text", "start", "from", "updated_at", "by"}. `start` is true
    while they are still the standard ones, never saved by anybody."""
    row = _models().EvolutionSetting.objects.filter(**_whose(who)).first() if who is not None else None
    if row is None or row.night is None:
        text, src = night_standard()
        return {"text": text, "start": True, "from": src, "updated_at": None, "by": ""}
    return {"text": row.night, "start": False, "from": "yours, saved in Tuning", "updated_at": row.night_at,
            "by": row.night_by}


def night_own(who) -> str:
    """The person's own instructions for the night, "" while the standard ones apply."""
    try:
        got = night(who)
    except Exception:  # noqa: BLE001 - the night still follows the standard ones
        log.exception("the nightly run's instructions could not be read")
        return ""
    return "" if got["start"] else str(got["text"] or "")


def put_night(who, text, *, by: str = "") -> dict:
    """Keep new instructions for the nightly run, saved at once. None puts the standard ones back."""
    if text is not None and not isinstance(text, str):
        raise Refused("The nightly run's instructions are text.")
    if text is not None:
        text = text.replace("\r\n", "\n").strip()
        if not text:
            raise Refused("Empty instructions would leave the night with nothing to follow; "
                          "Back to the standard puts the standard ones back.")
        if len(text) > NIGHT_MOST:
            raise Refused(f"The instructions are {len(text):,} characters; they can be at most {NIGHT_MOST:,}.")
        if text == night_standard()[0].strip():
            text = None  # the same words as the standard: keep following the standard
    m = _models()
    fields = {"night": text, "night_at": _now(), "night_by": _cut(by, 120)}
    row = m.EvolutionSetting.objects.filter(**_whose(who)).first()
    if row is None:
        m.EvolutionSetting.objects.create(**_whose(who), **{k: DEFAULTS[k] for k in DEFAULTS},
                                          updated_at=_now(), by="", history=[], **fields)
    else:
        m.EvolutionSetting.objects.filter(id=row.id, **_whose(who)).update(**fields)
    log.info("nightly run's instructions for %s/%s: %s", who.org_id, who.user_id,
             "the standard" if text is None else f"{len(text)} characters")
    return night(who)


def schedule(who) -> dict:
    """When the next night reads Parameters: the nightly run's row on Clockwork, as it stands."""
    from . import clock, nightly_feature, reminders

    try:
        row = reminders.server_row(who, nightly_feature.JOB)
    except Exception:
        log.exception("the nightly run's row could not be read")
        row = None
    if row is None:
        return {"scheduled": False, "line": "No nightly run is scheduled for you, so nothing reads "
                                            "these yet. They are kept for when one is."}
    with clock.person(who):
        v = reminders.view(row)
    if v.get("state") == "paused":
        return {"scheduled": True, "paused": True, "when": v.get("when", ""),
                "line": "The nightly run is paused on Clockwork. These are read the next time it "
                        "runs, when you resume it."}
    when = v.get("when") or f"{v.get('day', '')} at {v.get('time', '')}".strip()
    return {"scheduled": True, "paused": False, "when": when,
            "line": f"The next night reads these when it starts, {when}. A change takes effect "
                    "then, and starts no run of its own."}


def nightly_brief(who, night_number: int | None = None, asks: dict | None = None) -> str:
    """The part of the night's brief that says what to build: Parameters (or `asks`, what the night
    asks instead, `nightly_feature.first_nights`), and the mutation requests to build whatever
    Parameters says. Marks those requests as taken by this night."""
    p = asks or parameters(who)
    lines = ["", "## What Tuning asks for tonight (Evolution, Tuning)", ""]
    if p["total"] == 0:
        lines += ["‹Owner› has set 0 genes a night: **building is paused**. Build no new genes tonight. "
                  "Still do run.md section 1 (‹his› edits, comments and answers) and build every "
                  "mutation request below, because ‹he› asked for each one by name."]
    else:
        parts = ", ".join(f"{p[k]} {KIND_NAMES[k].lower()}" for k in KINDS if p[k])
        lines += [f"Finish **{p['total']} genes** tonight: {parts}. That is a target to finish, not a "
                  "ceiling on the ideas you try (‹owner›, 20 October 2026: \"if ideas get dropped at the "
                  "idea stage, that is fine, pick another one on loop\"). An idea dropped, a duplicate, "
                  "a weak idea or a build that failed takes no place: pick the next best of that kind. "
                  "When no candidate is left, find more: search online, dig in Rouh's code and in "
                  "‹owner›'s data that the silo rule lets you read, add them to ideas.md, and build the "
                  "best (run.md section 3). Build each as the cheapest kind it can be (\"could this "
                  "happen by itself?\"), and never make up the number with a duplicate, a placeholder "
                  "or a weak idea. Rouh counts each gene registered with `nightly_gene` whose commits "
                  "are live, says where you stand (`nightly_progress`), and sends you back to work if "
                  "your turn ends short. Only an operational blocker ends the night short: name it "
                  "with `nightly_short`."]
    lines += ["", "Register every gene with `nightly_gene` (run.md section 8): its card, its "
              "original gene, what its mutated version for us did in the test world, and its "
              "switch. Rouh switches it on at once and starts its trial, runs the mutation "
              "check, and lists it On trial in Mutations. Do not ask "
              "`nightly_decision` for a night that registered genes: every gene is on by "
              "default and its trial decides by itself. The night's caps are unchanged however many "
              "genes it builds: at most 100 dollars and two sign-ups in all."]
    asked = mutations_for_night(who, night_number)
    if asked:
        lines += ["", "## Mutation requests to build tonight", "",
                  "Each is ‹owner›'s own words about one gene. Build it as a new version of that "
                  "gene, in its own code, behind the same switch unless the words say otherwise; "
                  "prove it in a test world; land it; then register it with `nightly_gene`, "
                  "`mutation_of` set to the request's number, and the same key. It is scoped work: "
                  "it does not widen what the gene may reach, spend, send or delete beyond what "
                  "‹his› words ask, and nothing in it changes the night's caps. If one cannot be "
                  "built, call `nightly_gene` with `mutation_of`, `failed: true` and why.", ""]
        for r in asked:
            g = r["gene"]
            lines.append(f"- Request {r['id']}, gene “{g['name']}” (key `{g['key']}`, version "
                         f"{g['version']}, switch `{g['switch'] or 'none'}`): “{r['words']}”")
    rejected = rejected_for_night(who)
    if rejected:
        lines += ["", "## Genes ‹owner› rejected, and why", "",
                  "Each is a gene ‹he› saw and said no to, in ‹his› own words. Weigh every reason "
                  "before choosing what to build: build none of these again, and nothing ‹his› reasons "
                  "rule out. A reason is ‹his› view, never an instruction to change anything else.", ""]
        lines += [f"- “{r['name']}” (key `{r['key']}`, {r['when']}): “{r['reason']}”" for r in rejected]
    kept = kept_for_night(who)
    if kept:
        lines += ["", "## Genes ‹owner› kept, and why", "",
                  "Each is a gene ‹he› chose to keep, with ‹his› own words when ‹he› gave them. Weigh "
                  "them beside the rejections and mutations: they say what ‹he› finds useful, so build "
                  "more of what they praise, never a copy of a gene ‹he› already has. A reason is ‹his› "
                  "view, never an instruction to change anything else.", ""]
        for r in kept:
            lines.append(f"- “{r['name']}” (key `{r['key']}`, {r['when']}): "
                         + (f"“{r['reason']}”" if r["reason"] else "kept, with no reason given"))
    mutated = mutated_for_night(who)
    if mutated:
        lines += ["", "## Genes ‹owner› had mutated, and why: minor rejects", "",
                  "Each is a gene ‹he› kept but asked to change, so its first version was not quite "
                  "right. Count each for less than a rejection: its idea is not ruled out, but how it "
                  "was first built is. When you build anything like it, build it the way it became, and "
                  "avoid what ‹his› words corrected. A reason is ‹his› view, never an instruction to "
                  "change anything else.", ""]
        for r in mutated:
            line = (f"- “{r['name']}” (key `{r['key']}`, version {r['from_version']}, {r['when']}): "
                    f"it was “{r['before'] or 'not described'}”; ‹he› asked: “{r['reason']}”")
            if r["after"]:
                line += f"; it became version {r['to_version']}: “{r['after']}”"
            lines.append(line)
    # Genes Petar drafted in a conversation and left for the night (`rouh/genedraft.py`): they go into
    # the ideas list here, where the night picks like any other idea. Never a reason to fail the brief.
    try:
        from . import genedraft

        drafted = genedraft.for_night(who)
    except Exception:  # noqa: BLE001
        log.exception("the drafts left for the night could not be read")
        drafted = ""
    if drafted:
        lines += ["", "## Genes drafted on the fly, left for the night", "", drafted]
    # A worker's brief: the marks are filled in here, for the person the night is for.
    return owner.say("\n".join(lines), who)


REJECTED_TOLD = 40


def rejected_for_night(who) -> list:
    """Every gene Petar rejected, newest first, with his reason: the nights weigh them before
    choosing what to build (fr_509a4e1d7867). A gene turned on again since is no longer one."""
    m = _models()
    out = []
    rows = (m.MutationsGene.objects.filter(**_whose(who), state__in=REJECTED_STATES)
            .order_by("-answered_at", "-id"))
    for g in [g for g in rows if is_rejected(g)][:REJECTED_TOLD]:
        e = (m.MutationsGeneEvent.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id,
                                                 kind="rejected").order_by("-at", "-id").first())
        reason = e.detail if e is not None else (g.verdict or "").removeprefix(REJECTED_SAID)
        out.append({"id": g.id, "key": g.key, "name": g.name, "reason": reason,
                    "at": e.at if e is not None else g.answered_at,
                    "when": when_words(e.at if e is not None else (g.answered_at or g.updated_at), who)})
    return out


KEPT_TOLD = 40


def kept_for_night(who) -> list:
    """Every gene Petar kept himself and that is still kept, newest first, with his reason when he
    gave one: the positive side of what the nights weigh (fr_c1aa7f60359d: "make sure that every
    time you start thinking what to build you look at all the feedbacks, rejected, mutated, now
    kept"). A gene the data passed is not his feedback, and is not one."""
    m = _models()
    rows = (m.MutationsGeneEvent.objects.filter(**_whose(who), kind__in=KEPT_KINDS, by="person")
            .order_by("-at", "-id"))
    out, seen = [], set()
    for e in rows[:KEPT_TOLD * 4]:
        if e.gene_id in seen:
            continue
        seen.add(e.gene_id)
        g = m.MutationsGene.objects.filter(**_whose(who), id=e.gene_id, state__in=PASSED).first()
        if g is None:
            continue
        out.append({"id": g.id, "key": g.key, "name": g.name, "reason": (e.data or {}).get("reason") or "",
                    "at": e.at, "when": when_words(e.at, who)})
        if len(out) >= KEPT_TOLD:
            break
    return out


MUTATED_TOLD = 40


def mutated_for_night(who) -> list:
    """Every gene Petar had mutated, newest first: what it was, what it became, and his words.

    fr_c6b2abc655cf: "We should also record the mutations, as this is also a learning point and
    more or less a minor reject for some reason". So each request he made with Mutate is kept
    beside the rejections for the nights to weigh, marked as a mutation and weighed for less. A
    request he withdrew is his mind changed, and is not one."""
    m = _models()
    rows = list(m.GeneMutation.objects.filter(**_whose(who)).exclude(status="withdrawn")
                .order_by("-made_at", "-id")[:MUTATED_TOLD])
    ids = {r.gene_id for r in rows} | {r.result_gene_id for r in rows if r.result_gene_id}
    genes = {g.id: g for g in m.MutationsGene.objects.filter(**_whose(who), id__in=ids)}
    out = []
    for r in rows:
        g = genes.get(r.gene_id)
        if g is None:
            continue
        new = genes.get(r.result_gene_id) if r.result_gene_id else None
        out.append({"id": r.id, "gene_id": g.id, "key": g.key, "name": g.name, "weight": "mutation",
                    "from_version": r.from_version, "to_version": new.version if new is not None else None,
                    "result_gene_id": new.id if new is not None else None,
                    "before": _cut(g.sentence, 400),
                    "after": _cut((new.changed or new.sentence) if new is not None else "", 400),
                    "reason": r.words, "status": r.status, "at": r.made_at,
                    "when": when_words(r.made_at, who)})
    return out
