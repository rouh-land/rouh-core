"""Rejected genes' code, taken out in one run: the queue, the run, its brief, and what a card says of it.

The rejection itself is in `rouh/evolution_rejected.py`."""
from __future__ import annotations

import logging
import re

from . import owner
from .evolution_events import _logged, _poke, _tell, record
from .evolution_services import services_of
from .evolution_words import REJECTED_SAID, _models, _now, _whose, when_words

log = logging.getLogger("rouh.evolution")

# Petar, 15 December 2026, after five rejections in one go started five runs of 30 to 50 minutes,
# all editing the same files at once: "So how would we set it up so that one code run can
# reject/remove multiple things? That way we would have status in the active". So a rejection only
# queues its gene (state "removing", `removal_run` "queued@<when>"), and one run takes out every
# gene queued: it starts once no rejection has come for REMOVAL_SETTLE seconds (or the first has
# waited REMOVAL_WAIT_MOST), and never while an earlier removal run is still going, so rejections
# that come while one works go into the next batch, not into a run beside it.

#: What a queued gene's `removal_run` starts with, followed by when it was queued.
REMOVAL_QUEUED = "queued@"
#: Seconds after the last rejection before the batch starts, so a burst lands together.
REMOVAL_SETTLE = 150
#: The longest the first gene of a batch waits for more to come.
REMOVAL_WAIT_MOST = 10 * 60
#: How often a waiting batch looks again while a removal run is still going.
REMOVAL_RECHECK = 60
_removal_lock: dict = {}
_removal_waiters: dict = {}


def _queued_at(g) -> float | None:
    run = str(g.removal_run or "")
    if not run.startswith(REMOVAL_QUEUED):
        return None
    try:
        return float(run[len(REMOVAL_QUEUED):])
    except ValueError:
        return 0.0


def queued_removals(who) -> list:
    """The genes rejected and waiting for the next removal run, oldest first."""
    rows = _models().MutationsGene.objects.filter(**_whose(who), state="removing",
                                                  removal_run__startswith=REMOVAL_QUEUED).order_by("id")
    return sorted(rows, key=lambda g: (_queued_at(g) or 0.0, g.id))


def removal_going(who) -> str:
    """The run taking rejected genes' code out right now, or ""."""
    from . import nightly_feature

    runs = (_models().MutationsGene.objects.filter(**_whose(who), state="removing")
            .exclude(removal_run="").exclude(removal_run__startswith=REMOVAL_QUEUED)
            .values_list("removal_run", flat=True))
    for run in dict.fromkeys(runs):
        state = nightly_feature.run_state(run)
        if state and state not in nightly_feature.ENDED:
            return run
    return ""


def schedule_removals(who) -> None:
    """Make sure something waits to start the next removal run while genes are queued. Called by
    a rejection, and by Mutations' beat so a queue left by a restart is picked up."""
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    key = _whose(who)
    key = (key["org_id"], key["user_id"])
    waiting = _removal_waiters.get(key)
    if waiting is not None and not waiting.done():
        return
    _removal_waiters[key] = loop.create_task(_wait_and_start(who))


async def _wait_and_start(who) -> None:
    import asyncio

    while True:
        try:
            wait = await start_removals(who)
        except Exception:  # noqa: BLE001 - looked at again on the next round
            log.exception("the removal batch could not be started")
            wait = REMOVAL_RECHECK
        if wait is None:
            return
        await asyncio.sleep(max(5.0, min(float(wait), REMOVAL_RECHECK)))


async def start_removals(who, *, now: float | None = None) -> float | None:
    """Start the one run that takes every queued gene's code out, when it is due. Returns how many
    seconds to look again in, or None when nothing is left waiting."""
    import asyncio

    from . import nightly_feature

    key = _whose(who)
    lock = _removal_lock.setdefault((key["org_id"], key["user_id"]), asyncio.Lock())
    async with lock:
        genes = await asyncio.to_thread(queued_removals, who)
        if not genes:
            return None
        now = _now() if now is None else now
        times = [_queued_at(g) or 0.0 for g in genes]
        due = min(max(times) + REMOVAL_SETTLE, min(times) + REMOVAL_WAIT_MOST)
        if now < due:
            return due - now
        if await asyncio.to_thread(removal_going, who):
            return REMOVAL_RECHECK
        if nightly_feature.hooks.start is None:
            return REMOVAL_RECHECK
        try:
            parts = []
            for g in genes:
                parts.append((g, await asyncio.to_thread(services_of, who, g), _rejected_why(g)))
            agent = await asyncio.to_thread(nightly_feature.engine, who)
            title = removal_title(genes)
            got = await nightly_feature.hooks.start(
                brief=owner.say(batch_removal_brief(parts), who), title=title, preset="improve_myself",
                agent=agent, use=nightly_feature.USE, org_id=str(who.org_id),
                one_fields={"browser_port": nightly_feature._free_port(),
                            **({"signups": True} if any(s for _, s, _ in parts) else {})})
            run = str(got.get("id") or "")
            if not run:
                raise RuntimeError("the run was not given a number")
        except Exception as exc:  # noqa: BLE001 - they stay rejected and off; said, not hidden
            log.exception("the run taking rejected genes out could not start")
            why_not = str(exc).strip().rstrip(".") or type(exc).__name__

            def back() -> None:
                m = _models()
                for g in genes:
                    m.MutationsGene.objects.filter(id=g.id).update(state="rejected", removal_run="",
                                                                   updated_at=_now())
                    record(g, "verdict", by="rouh",
                           detail=f"Rejected and switched off, but the run that takes its code out could "
                                  f"not be started ({why_not}). Its code is still in; reject it again to try once more.")
            await asyncio.to_thread(back)
            names = ", ".join(g.name for g in genes)
            await asyncio.to_thread(_tell, who, title="Rejected genes' code is still in",
                                    body=f"The run that takes out {names} could not be started: {why_not}. They "
                                         "are rejected and off; reject them again to try once more.",
                                    link="/evolution/mutations", key=f"removal-failed-{int(now)}")
            _poke(who)
            return None

        def started() -> None:
            m = _models()
            names = ", ".join(g.name for g in genes)
            for g in genes:
                m.MutationsGene.objects.filter(id=g.id).update(removal_run=run, updated_at=_now())
                record(g, "removal_started", by="rouh",
                       detail=(f"Run {run} is taking its code out, with {len(genes) - 1} other rejected "
                               f"gene{'s' if len(genes) > 2 else ''} ({names}), then deploying."
                               if len(genes) > 1 else f"Run {run} is taking its code out, then deploying."),
                       data={"run": run, "genes": [x.id for x in genes]})
                if g.source == "night" and g.night_id and services_of(who, g):
                    # The night's own tools (its logins, its mail) answer the run that cancels for it.
                    m.NightlyFeatureNight.objects.filter(id=g.night_id).update(undo_run_id=run)
                _logged(who, m.MutationsGene.objects.get(id=g.id))
        await asyncio.to_thread(started)
        _poke(who)
        left = await asyncio.to_thread(queued_removals, who)
        return REMOVAL_RECHECK if left else None


#: What a removal run usually takes, as a rejected gene's card says it.
REMOVAL_TAKES = "That usually takes under an hour; after it, the Rouh you use no longer has it."


def removal_words(g, who) -> str:
    """Where taking a rejected gene's code out stands, for its card: waiting for the batch, with
    about when it starts, or in the run, with when it started and how many it takes out with it."""
    if g.state != "removing":
        return ""
    clock = lambda at: when_words(at, who).split(", ")[-1]  # noqa: E731
    at = _queued_at(g)
    if at is not None:
        if removal_going(who):
            return ("Its code is taken out of Rouh in the next update, together with any other feature you "
                    "reject until then. That update starts once the one taking out the features rejected before "
                    f"it ends. {REMOVAL_TAKES}")
        return ("Its code is taken out of Rouh in one update, together with any other feature you reject before "
                f"then, starting at about {clock(at + REMOVAL_SETTLE)}. {REMOVAL_TAKES}")
    ev = (_models().MutationsGeneEvent.objects.filter(org_id=g.org_id, user_id=g.user_id, gene_id=g.id,
                                                       kind="removal_started").order_by("-at").first())
    if ev is None:
        return f"Its code is being taken out of Rouh now. {REMOVAL_TAKES}"
    others = max(0, len((ev.data or {}).get("genes") or []) - 1)
    also = f", together with {others} other rejected feature{'s' if others != 1 else ''}" if others else ""
    return f"Its code is being taken out of Rouh now{also}, in an update started at {clock(ev.at)}. {REMOVAL_TAKES}"


def _rejected_why(g) -> str:
    verdict = str(g.verdict or "")
    return verdict[len(REJECTED_SAID):] if verdict.startswith(REJECTED_SAID) else ""


#: The most of a run's title the list of running work shows whole.
REMOVAL_TITLE_MOST = 190


def removal_title(genes: list) -> str:
    """The batch run's title, naming every gene it takes out, so its one line in the list of
    running work says what it is."""
    if len(genes) == 1:
        return f"Take out the gene {genes[0].name}"[:REMOVAL_TITLE_MOST]
    head = f"Take out {len(genes)} rejected genes: "
    names = [g.name.rstrip(" .") for g in genes]
    title = head + "; ".join(names)
    if len(title) <= REMOVAL_TITLE_MOST:
        return title
    kept: list[str] = []
    for i, n in enumerate(names):
        more = f"; and {len(names) - i} more"
        if len(head + "; ".join(kept + [n]) + more) > REMOVAL_TITLE_MOST:
            return head + "; ".join(kept) + f"; and {len(names) - i} more"
        kept.append(n)
    return title[:REMOVAL_TITLE_MOST]


def batch_removal_brief(parts: list) -> str:
    """One run's brief for every queued gene: [(gene, its services, the person's reason)]. One gene
    alone is the brief a single rejection always had."""
    if len(parts) == 1:
        g, services, why = parts[0]
        return removal_brief(g, services, why)
    lines = [f"‹Owner› rejected {len(parts)} genes in Mutations (or from a chat), and rejecting takes each "
             "of them out of Rouh's code. Take them all out in this one run, one after another. Every "
             "switch named below is already off.", ""]
    cancel: list[str] = []
    for i, (g, services, why) in enumerate(parts, 1):
        commits = ", ".join(g.commits or []) or (
            f"the commits night {g.night}'s ledger lists for it" if g.night else "the commits whose `Gene:` line names it")
        lines.append(f"{i}. “{g.name}” (key {g.key}, version {g.version}, gene {g.id} in Mutations"
                     + (f", built by night {g.night}" if g.night else "") + ")"
                     + (f". ‹His› reason: “{why.rstrip('.')}”" if why else "")
                     + (f". Switch `{g.switch}`" if g.switch else ". No switch")
                     + f". Its commits: {commits}.")
        cancel += [f"   - {r['service']} (for {g.name})" + (f", signed up as {r['address']}" if r.get("address") else "")
                   + (f": {r['cancel']}" if r.get("cancel") else "")
                   for r in services or [] if not re.search(r"cancel", r.get("status", ""), re.I)]
    n = 1
    steps = [
        "Keep a to-do list with one item per gene, \"Take out <its name>\", and mark each done as soon as it is "
        "out, so the one line this run has in the list of running work shows how far it is.",
        "For each gene in turn, revert exactly its own commits with git revert, and nothing else; where two "
        "touched the same files, take the newer out first and reconcile by hand. If one cannot be taken out "
        "cleanly without breaking another part of Rouh, put back only its changes, leave it in, and carry on "
        "with the rest.",
        "Prove in one test world that Rouh still starts and that every gene you took out is gone. Commit, one "
        "commit per gene, each ending with the line `Gene-removed: <its key>`, so Mutations marks each gene "
        "out as it lands. Land them all with one ./land.sh, which deploys them, and read its last sentence.",
    ]
    if cancel:
        steps.append("Cancel every outside service these genes brought in, as the nightly feature run's "
                     "services.md says under each one's How to cancel, and mark each cancelled there with the "
                     "date. A step that needs a login or ‹owner› (a code, a card check) is handed over with "
                     "LIVE BROWSER NEEDED. They are:\n" + "\n".join(cancel))
    steps.append("Write a line in task 94's ledger.md, under today's date, saying what was reverted"
                 + (" and cancelled" if cancel else "") + " and what land.sh said, and rebuild the task's pages "
                 "as its run.md says.")
    steps.append("End your report with one line per gene: out and live, or not taken out and why.")
    lines += ["", "What to do:"]
    for step in steps:
        lines.append(f"Step {n}. {step}")
        n += 1
    lines.append("Do nothing else: no sign-ups, no payments, nothing sent.")
    return "\n".join(lines)


def removal_brief(g, services: list | None = None, why: str = "") -> str:
    commits = ", ".join(g.commits or []) or "the commits its night's ledger lists for it"
    cancel = [f"   - {r['service']}" + (f", signed up as {r['address']}" if r.get("address") else "")
              + (f": {r['cancel']}" if r.get("cancel") else "")
              for r in services or [] if not re.search(r"cancel", r.get("status", ""), re.I)]
    return "\n".join([
        f"‹Owner› rejected, in Mutations, the gene “{g.name}” (key {g.key}, version "
        f"{g.version}), and rejecting takes it out of Rouh's code"
        + (f". ‹His› reason: “{why.rstrip('.')}”" if why else "") + ". Its switch"
        + (f" `{g.switch}` is already off." if g.switch else " was never registered."),
        "",
        f"1. Revert exactly this gene's commits ({commits}) with git revert, and nothing else"
        + (f" that night {g.night} built" if g.night else "") + ". Prove Rouh still starts and the "
        "gene is gone in a test world, commit, and land it with ./land.sh, which deploys it. Read "
        "its last sentence.",
        *(["2. Cancel every outside service this gene brought in, as the nightly feature run's "
            "services.md says under each one's How to cancel, and mark each cancelled there with "
            "the date. A step that needs a login or ‹owner› (a code, a card check) is handed over "
            "with LIVE BROWSER NEEDED. They are:", *cancel] if cancel else []),
        f"{3 if cancel else 2}. Write a line in task 94's ledger.md, under today's date, saying what "
        "was reverted" + (" and cancelled" if cancel else "") + " and what land.sh said, and rebuild "
        "the task's pages as its run.md says.",
        "Do nothing else: no sign-ups, no payments, nothing sent.",
    ])
