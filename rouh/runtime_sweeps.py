"""Rouh's own beats: the jobs Clockwork starts at their time, and the loops that run for as long as the process does.

Three kinds of thing, all started by `runtime.startup` or handed by `runtime` to the timekeeper:

- the server's jobs, each at its time on Clockwork: the nightly Synapse run, its dream and its held-out
  test, the nightly refactoring and feature runs, the base patch check and the clean-up (`_synapse_nightly`,
  `_nightly_feature`, `_base_patch` ...), and what puts each on the owner's Clockwork (`_own_work_ready`);
- the loops, each its own beat for ever: Mutations, the gene log, what Rouh keeps, feedback, the model
  standard, the watches over the jobs, the disk and the relay, and the copy off the machine;
- the sweeps that a stop ends by name (`ChatWindowSweep`, `ChatLandingSweep`, `GeneTherapySweep`).

None of them holds a page up: whatever fails is logged and tried again on the next beat.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what this needs of the process - its tenancy, its timekeeper - is imported from `runtime` inside
the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import modeloutcomes, notices, reminders, telegram
from .config import config

log = logging.getLogger("rouh")


async def _synapse_nightly(who, trying: bool) -> str:
    """The nightly Synapse run, at its time on the Reminders page (`rouh/synapse/nightly.py`).

    Its attempt row first, then one worker of the kind improve_myself starts, which lands through land.sh;
    the line it answers is what the Reminders page says it did."""
    from .runtime import crew, Hub, one
    from . import lean
    from .synapse import nightly

    if not await asyncio.to_thread(lean.runs, "synapse_nightly", str(who.org_id)):
        return lean.skipped_line("synapse_nightly")
    got = await nightly.start(who, mode="full", cfg=config, crew=crew, one=one, emit=Hub.broadcast,
                              run_state=nightly.run_state)
    return nightly.said_line(got)


async def _synapse_night_loop() -> None:
    """Every few minutes, a Synapse night a restart stopped is carried on, and one that has its figures gets its
    worker (`rouh/synapse/lab/night.py`, `beat`). A landing restarts Rouh several times a night."""
    from .runtime import crew, Hub, one, tenancy
    from .synapse import db
    from .synapse.lab import night, nightly

    def going() -> list:
        if not db.ready():
            return []
        rows = db.rows("SELECT DISTINCT org_id, user_id FROM synapse.attempt WHERE outcome = 'running'")
        found = [tenancy.identity_of(r["user_id"]) for r in rows]
        return [w for w in found if w is not None]

    await asyncio.sleep(30)     # soon after a start: landings can follow each other faster than a beat
    while True:
        try:
            for who in await asyncio.to_thread(going):
                async def worker(row, who=who):
                    return await nightly.start_worker(who, row, cfg=config, crew=crew, one=one, emit=Hub.broadcast)

                await night.beat(who, worker, nightly.run_state)
        except Exception:
            log.exception("a Synapse night could not be looked after; tried again in a few minutes")
        await asyncio.sleep(night.BEAT)


async def _synapse_dream(who, trying: bool) -> str:
    """The nightly dream on Synapse Master, at 01:00 on Clockwork (`rouh/synapse/dreaming.py`): one
    night queued on the backfill lane; the line it answers is what the Reminders page says it did."""
    from . import lean
    from .synapse import dreaming

    if not await asyncio.to_thread(lean.runs, "dreaming", str(who.org_id)):
        return lean.skipped_line("dreaming")
    return await asyncio.to_thread(dreaming.start_scheduled, who)


async def _synapse_heldout(who, trying: bool) -> str:
    """The weekly held-out test of Synapse on the live Master (`rouh/synapse/heldout.py`, task 85): the sealed
    set written by this job alone, then answered and judged on the owner's Claude plan."""
    from .synapse import heldout

    return await asyncio.to_thread(heldout.start_scheduled, who)


async def _nightly_refactor(who, trying: bool) -> str:
    """The nightly code refactoring run, at its time on Clockwork (`rouh/nightly_refactor.py`): the
    night's row, then its run, or a wait while the feature run's night is still going or landing."""
    from . import lean, nightly_refactor

    if not await asyncio.to_thread(lean.runs, "nightly_refactor", str(who.org_id)):
        return lean.skipped_line("nightly_refactor")
    return await nightly_refactor.start(who, trying=trying)


async def _nightly_feature(who, trying: bool) -> str:
    """The nightly Rouh feature run, at its time on the Reminders page (`rouh/nightly_feature.py`):
    the night's row, then its run (Claude Code on Opus 5.5 unless the Models page picks
    otherwise); the line it answers is what the Reminders page says."""
    from . import lean, nightly_feature

    if not await asyncio.to_thread(lean.runs, "nightly_feature", str(who.org_id)):
        return lean.skipped_line("nightly_feature")
    return await nightly_feature.start(who, trying=trying)


#: How often Mutations is kept true by itself (`evolution.tick`), in seconds.
EVOLUTION_EVERY = 15 * 60


async def _evolution_loop() -> None:
    """The install owner's Mutations kept true by itself (`rouh/evolution.py`): the nights
    brought in, the shelf released into the morning's deck, trial weeks judged by use, and
    mutation requests and removals settled, every quarter of an hour, while Mutations upkeep runs
    here (`rouh/lean.py`)."""
    from .runtime import tenancy
    from . import evolution, lean

    await asyncio.sleep(30)
    while True:
        owner = None
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None and await asyncio.to_thread(lean.runs, "mutations", str(owner.org_id)):
                await asyncio.to_thread(evolution.tick, owner)
                # Rejected genes queued for the one removal run, picked up again after a restart.
                evolution.schedule_removals(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("Mutations' beat failed")
        try:
            # Ideas handed from the Incubator to Gene therapy, moved on as their requests are.
            from . import incubator

            await asyncio.to_thread(incubator.follow_everyone)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the Incubator's beat failed")
        try:
            # Any idea still without a score is scored (`rouh/incubator_score.py`).
            from . import incubator_score

            if owner is not None:
                await incubator_score.sweep(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the Incubator's scores could not be swept")
        try:
            # And any idea still without its summary is summed up, those to decide first (`rouh/incubator_gist.py`).
            from . import incubator_gist

            if owner is not None:
                await incubator_gist.sweep(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the Incubator's summaries could not be swept")
        await asyncio.sleep(EVOLUTION_EVERY)


#: How often a night of the nightly feature run is looked at (`nightly_feature.watch`), in seconds.
NIGHTLY_WATCH_EVERY = 5 * 60


async def _nightly_watch_loop() -> None:
    """The nightly feature run's night held to its target (Petar, 20 October 2026: "make sure I get
    the right number of genes"): a run whose turn ended short of what Parameters asked is sent back
    to work, and a finished night is ended with what it built, every five minutes."""
    from .runtime import tenancy
    from . import nightly_feature

    await asyncio.sleep(45)
    while True:
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None:
                await nightly_feature.watch(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the nightly feature run's watch failed")
        await asyncio.sleep(NIGHTLY_WATCH_EVERY)


#: How often each gene's use is counted, the Gene Pool kept in sync and the birth looked after
#: (`rouh/geneuse.py`, `rouh/genepool.py`, `rouh/birth.py`). The gene log itself is no longer read
#: on a beat: a change is written into it when it lands (`genelog.landed`), and the catch-up below
#: fills what no landing wrote (task 185, step 185-02).
GENE_LOG_EVERY = 15 * 60


async def _gene_log_loop() -> None:
    """Each gene's use counted a day at a time, and, from the 25th of a month, the model's evaluation
    of the genes used that month; and, once this Rouh has joined the Gene Pool, the genes chosen for it
    kept in sync. Each part stops with its switch (`gene_usage`, `gene_pool`)."""
    from .runtime import tenancy
    from . import birth, genepool, geneuse

    await asyncio.sleep(60)
    while True:
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None:
                org = str(owner.org_id)
                if await asyncio.to_thread(geneuse.on, org):
                    await asyncio.to_thread(geneuse.rollup, org)
                    if time.localtime().tm_mday >= 25:
                        await geneuse.evaluate(owner)
                # The Gene Pool: nothing at all until this Rouh has joined it (`genepool.tick`).
                await asyncio.to_thread(genepool.tick, owner)
                # Its birth: rouh.land asked after its keys, a waiting new key, its second name
                # once due; nothing at all for a Rouh not born (`birth.tick`).
                await birth.tick(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the gene use and Pool beat failed")
        await asyncio.sleep(GENE_LOG_EVERY)


async def _gene_log_catch_up_loop() -> None:
    """The gene log's catch-up (task 185, step 185-02): soon after every start of Rouh - which is
    also what every deploy by land.sh, every change through the protected core and every Rouh update
    ends in - every landed commit the log has not written is written, and then once a day the same,
    which answers from one `git rev-parse` when nothing moved. Off with the switch `gene_log`."""
    from .runtime import tenancy
    from . import genelog

    await asyncio.sleep(60)
    whole = True
    while True:
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None:
                # Every change, in Mutations (`rouh/everychange.py`), whatever the gene log's switch says.
                from . import everychange

                done = await asyncio.to_thread(everychange.catch_up, str(owner.org_id))
                if not done.get("nothing"):
                    log.info("every change catch-up: %s", done)
                got = await genelog.catch_up(owner, whole=whole)
                if not got.get("nothing") and not got.get("off"):
                    log.info("gene log catch-up: %s", got)
                whole = False
        except Exception:  # noqa: BLE001 - tried again on the next look
            log.exception("the gene log's catch-up failed")
        await asyncio.sleep(genelog.CATCH_UP_EVERY)


#: How often what Rouh keeps and runs is read again for the event loop's own readers, in seconds.
LEAN_EVERY = 60


async def _lean_loop() -> None:
    """What this Rouh keeps and runs (`rouh/lean.py`, task 185): its preset set up at the start (Creator
    on the Rouh that makes releases, with Petar's picks; Installed on every other), every value read
    again each minute for the readers that may not ask the database, and once a day the sweep, which
    removes old records only beyond the limits already confirmed."""
    from . import lean

    await asyncio.sleep(20)
    while True:
        try:
            for org in await asyncio.to_thread(lean.orgs):
                await asyncio.to_thread(lean.refresh, org)
                got = await asyncio.to_thread(lean.sweep, org)
                if got.get("swept") or (got.get("settled") or {}).get("moved"):
                    log.info("what Rouh keeps, swept for %s: %s", org, got)
        except Exception:  # noqa: BLE001 - tried again on the next look
            log.exception("what Rouh keeps could not be looked after")
        await asyncio.sleep(LEAN_EVERY)


async def _gene_log_landed(commits: list[str]) -> None:
    """The gene log's trigger: a change of Rouh's code went live through the protected core."""
    from .runtime import tenancy
    from . import genelog

    owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
    if owner is not None:
        from . import everychange

        await asyncio.to_thread(everychange.catch_up, str(owner.org_id))
        await genelog.landed(owner, commits)


#: How often feedback not yet taken by rouh.land is tried again (`rouh/feedback.py`); each one
#: waits its own time too, longer after every try.
FEEDBACK_EVERY = 60


async def _feedback_loop() -> None:
    """Feedback kept here and not yet sent: sent, on the beat, so nothing is lost when rouh.land
    cannot be reached (Petar, 23 November 2026)."""
    from . import feedback

    await asyncio.sleep(30)
    while True:
        try:
            got = await asyncio.to_thread(feedback.send_due)
            if got.get("sent"):
                log.info("feedback sent: %s", got)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the feedback beat failed")
        await asyncio.sleep(FEEDBACK_EVERY)


#: How often the model standard and the outcome counts are looked at (`rouh/modeloutcomes.py`);
#: each is done only once a day.
MODEL_STANDARD_EVERY = 60 * 60


async def _model_standard_loop() -> None:
    """The model standard fetched from rouh.land once a day, every call to a model that
    nothing found wanting counted a success, and once a day each organisation's counts
    sent, or kept as a dry run (`modeloutcomes.tick`). A failure is in the log, and the
    last good standard is kept."""
    await asyncio.sleep(90)
    while True:
        try:
            await asyncio.to_thread(modeloutcomes.tick, config)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the model standard's beat failed")
        await asyncio.sleep(MODEL_STANDARD_EVERY)


async def _rule_defaults_loop() -> None:
    """The defaults every Rouh starts with fetched from rouh.land soon after a start and then once a day
    (`rouh/ruledefaults.py`); each Master takes in a new revision on its next turn or Rules page. A failure is
    in the log, and the last good defaults are kept. An Independent Rouh fetches nothing (`code_update.on_its_own`):
    it keeps the rules it has (15 December 2026, task 185, step 185-07)."""
    from . import code_update, ruledefaults

    await asyncio.sleep(5)
    while True:
        try:
            if await asyncio.to_thread(code_update.on_its_own):
                pass
            elif await asyncio.to_thread(ruledefaults.due):
                await asyncio.to_thread(ruledefaults.fetch, config)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the rule defaults' beat failed")
        await asyncio.sleep(MODEL_STANDARD_EVERY)


#: How often the core checks that each scheduled job really ran and worked (`rouh/job_watch.py`).
JOB_WATCH_EVERY = 30 * 60


async def _job_watch_loop() -> None:
    """Every scheduled job's last run checked against what it left behind, kept for server_health,
    and said once a morning when one did not work (`rouh/job_watch.py`)."""
    from .runtime import tenancy
    from . import job_watch

    await asyncio.sleep(180)
    while True:
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None:
                got = await job_watch.tick(owner)
                if got.get("failed"):
                    log.warning("scheduled jobs that did not work: %s", got["human"][:600])
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the check of the scheduled jobs failed")
        await asyncio.sleep(JOB_WATCH_EVERY)


async def _self_repair_loop() -> None:
    """Failing tests on main, held releases, failed workflows and jobs looked at every few minutes, and
    one repair job started for each, by itself (`rouh/self_repair.py`). Only on the Rouh that makes Rouh's
    releases."""
    from .runtime import tenancy
    from . import self_repair

    await asyncio.sleep(240)
    while True:
        try:
            if await asyncio.to_thread(self_repair.on):
                owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
                if owner is not None:
                    await self_repair.tick(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look at what Rouh must repair failed")
        await asyncio.sleep(self_repair.EVERY)


async def _disk_watch_loop() -> None:
    """The disk read every few minutes, and the owner told well before it is full (`rouh/disk_watch.py`)."""
    from .runtime import tenancy
    from . import disk_watch

    await asyncio.sleep(60)
    while True:
        try:
            owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
            if owner is not None:
                await disk_watch.tick(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look at the disk failed")
        await asyncio.sleep(disk_watch.EVERY_S)


async def _relay_watch_loop() -> None:
    """The rouh.is relay opened from outside every minute, and its operator told on the phone when it
    breaks, heals or works again (`rouh/relay_watch.py`). Only on the Rouh that operates the relay."""
    from .runtime import tenancy
    from . import relay, relay_watch

    await asyncio.sleep(45)
    while True:
        try:
            if relay.enabled() and await asyncio.to_thread(relay_watch.on):
                owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
                if owner is not None:
                    await relay_watch.tick(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the relay watch failed")
        await asyncio.sleep(relay_watch.EVERY)


async def _launch_room_loop() -> None:
    """rouh.land's launch room looked at every minute, its owner told what cannot wait, and its hourly review started
    when there is something to review (`rouh/launch_room.py`). Only on the Rouh that makes Rouh's releases."""
    from .runtime import tenancy
    from . import base_patches, launch_room

    await asyncio.sleep(75)
    while True:
        try:
            if await asyncio.to_thread(base_patches.makes_releases):
                owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
                if owner is not None:
                    await launch_room.tick(owner)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look at the launch room failed")
        await asyncio.sleep(launch_room.EVERY)


#: How often the core looks for tries whose runner went away before their ending (`trials.close_stalled`).
TRIALS_STALLED_EVERY = 5 * 60


async def _trials_stalled_loop() -> None:
    """Every try that stopped moving is given its ending from its kept steps, or said to have broken, so
    none stays "running" for ever (trial 1041, 3 December 2026)."""
    from . import trials

    await asyncio.sleep(120)
    while True:
        try:
            closed = await trials.close_stalled()
            if closed:
                log.info("trials closed after they stalled: %s", ", ".join(str(n) for n in closed))
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look for stalled trials failed")
        try:
            # A change that went live though its last try failed, told now that it is live (`trials/shipped.py`).
            for who, number in await asyncio.to_thread(trials.tell_shipped):
                log.info("trial %s: its change is live, and its owner is told", number)
                await notices.tell(who)
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look for tried changes that went live failed")
        await asyncio.sleep(TRIALS_STALLED_EVERY)


async def _contributions_loop() -> None:
    """rouh-core's pull requests looked at every half hour on the Creator Rouh, each reviewed for
    the owner, let onto Decisions once a week together and a security fix at once
    (`rouh/contributions.py`, task 98, gap G11). Not the Creator Rouh, nothing is asked of GitHub."""
    from .runtime import tenancy
    from . import contributions

    await asyncio.sleep(240)
    while True:
        try:
            if await asyncio.to_thread(contributions.here):
                owner = await asyncio.to_thread(telegram.phone_owner, tenancy)
                if owner is not None:
                    got = await contributions.tick(owner)
                    if got.get("reviewed") or got.get("released") or got.get("digest"):
                        log.info("pull requests: %s", {k: v for k, v in got.items() if v})
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the look at rouh-core's pull requests failed")
        await asyncio.sleep(contributions.EVERY)


#: How often the core looks again whether the scrub of private reasoning still has work, after it
#: stopped on an error (`rouh/reasoning_scrub.py`).
REASONING_SCRUB_EVERY = 60 * 60


async def _reasoning_scrub_loop() -> None:
    """The private reasoning already kept in the model request log scrubbed by the core itself,
    on a thread of its own, `reasoning_scrub.START_AFTER` seconds after the core is up, so
    start-up and the health page are never held (an earlier try in a migration held Rouh down for
    14 minutes). It carries on from where it last got to, and once done is never started again."""
    from . import reasoning_scrub

    await asyncio.sleep(reasoning_scrub.START_AFTER)
    while True:
        try:
            if await asyncio.to_thread(reasoning_scrub.done):
                log.info("the reasoning scrub is done; nothing more to do")
                return
            got = await asyncio.to_thread(reasoning_scrub.start)
            if got == "started":
                log.info("the reasoning scrub started (or carried on) in the core")
        except Exception:  # noqa: BLE001 - tried again on the next beat
            log.exception("the reasoning scrub could not be started")
        await asyncio.sleep(REASONING_SCRUB_EVERY)


#: How often the core looks whether a copy off the machine is due (`rouh/offsite.py`).
OFFSITE_EVERY = 60 * 60


async def _offsite_loop() -> None:
    """The encrypted copy of this Rouh off its machine (`rouh/offsite.py`), made from each new nightly
    copy of its database (daily since 10 December 2026), when a bucket is set up.
    Not set up, nothing is sent and nothing is said but once."""
    from . import offsite

    await asyncio.sleep(120)
    if not offsite.set_up():
        log.info("no off-site copy is set up (Anatomy, Connections, Keys)")
    while True:
        try:
            # A copy cut short by a restart (a landing starts the core again) is carried on first (task 225).
            got = await asyncio.to_thread(offsite.carry_on)
            if got:
                log.info("the off-site copy cut short was carried on and sent: %s, %.1f MB", got["key"], got["bytes"] / 1e6)
            if await asyncio.to_thread(offsite.due):
                got = await asyncio.to_thread(offsite.run)
                log.info("the off-site copy was sent: %s, %.1f MB", got["key"], got["bytes"] / 1e6)
        except Exception:  # noqa: BLE001 - tried again later; the reason is kept (offsite.status)
            log.exception("the off-site copy failed")
        await asyncio.sleep(OFFSITE_EVERY)


async def _nightly_feature_ready() -> None:
    """The install owner's nightly feature run on their Reminders page, once its task exists (or the
    reminder that first scheduled it is taken over). Once at start-up; quiet when there is nothing to do."""
    from .runtime import tenancy, timekeeper
    from . import nightly_feature

    def ready() -> bool:
        owner = telegram.phone_owner(tenancy)
        return owner is not None and nightly_feature.ensure(owner) is not None

    try:
        if await asyncio.to_thread(ready):
            timekeeper.clock.poke()
    except Exception:
        log.exception("the nightly feature run could not be scheduled; Rouh carries on without it")


_REFACTOR_RESUMED: list = []


async def _nightly_refactor_ready() -> None:
    """The install owner's nightly refactoring run on Clockwork, at 03:00 the first time, and any
    night that was waiting when Rouh last stopped (a landing's deploy restarts it) waited for again.
    Once at start-up; quiet when there is nothing to do."""
    from .runtime import tenancy, timekeeper
    from . import nightly_refactor

    def ready():
        owner = telegram.phone_owner(tenancy)
        if owner is None:
            return None, False
        had = reminders.server_row(owner, nightly_refactor.JOB) is not None
        return owner, nightly_refactor.ensure(owner) is not None and not had

    try:
        owner, made = await asyncio.to_thread(ready)
        if made:
            timekeeper.clock.poke()
        if owner is not None and not _REFACTOR_RESUMED:
            # In the event loop's thread: each wait is a task of this loop. Once a process: this
            # is asked again every ten minutes (`_own_work_ready`), and a wait resumed twice is two.
            _REFACTOR_RESUMED.append(True)
            nightly_refactor.resume(owner, await asyncio.to_thread(nightly_refactor.waiting, owner))
    except Exception:
        log.exception("the nightly refactoring run could not be scheduled; Rouh carries on without it")


async def _base_patch(who, trying: bool) -> str:
    """The nightly base patch check, at its time on Clockwork (`rouh/base_patches.py`): patch-level
    fixes to what every Rouh runs on, found here and built, checked and published by base.yml."""
    from . import base_patches

    return await base_patches.night(who, trying=trying)


async def _base_patch_ready() -> None:
    """The nightly base patch check on the owner's Clockwork, on the Rouh that makes Rouh's releases
    only. Once at start-up; quiet when it is there already, or when this Rouh makes no releases."""
    from .runtime import tenancy, timekeeper
    from . import base_patches

    def ready() -> bool:
        owner = telegram.phone_owner(tenancy)
        if owner is None:
            return False
        had = reminders.server_row(owner, base_patches.JOB) is not None
        return base_patches.ensure(owner) is not None and not had

    try:
        if await asyncio.to_thread(ready):
            timekeeper.clock.poke()
    except Exception:
        log.exception("the nightly base patch check could not be scheduled; Rouh carries on without it")


async def _disk_cleanup(who, trying: bool) -> str:
    """The nightly clean-up, at its time on Clockwork (`rouh/disk_cleanup.py`): old copies and leftovers
    of finished work removed by their limits, and what went written into What Rouh did."""
    from . import disk_cleanup

    return await disk_cleanup.nightly(who, trying)


async def _disk_cleanup_ready() -> None:
    """The nightly clean-up on the install owner's Clockwork. Once at start-up; quiet when it is there."""
    from .runtime import tenancy, timekeeper
    from . import disk_cleanup

    def ready() -> bool:
        owner = telegram.phone_owner(tenancy)
        if owner is None:
            return False
        had = reminders.server_row(owner, disk_cleanup.JOB) is not None
        return disk_cleanup.ensure(owner) is not None and not had

    try:
        if await asyncio.to_thread(ready):
            timekeeper.clock.poke()
    except Exception:
        log.exception("the nightly clean-up could not be scheduled; Rouh carries on without it")


async def _synapse_nightly_ready() -> None:
    """Every person with a Synapse Master has the nightly row on their Reminders page, and the attempts
    table holds what task 85 already tried (`improvements.backfill`). Once at start-up; quiet when done."""
    from .runtime import tenancy, timekeeper

    def ready() -> int:
        from .synapse import db as synapse_db, improvements, nightly

        if not synapse_db.ready() or not improvements.ready():
            return 0
        made = 0
        for row in synapse_db.rows("SELECT org_id, user_id FROM synapse.dataset WHERE master"):
            who = tenancy.identity_of(row["user_id"])
            if who is None or str(who.org_id) != str(row["org_id"]):
                continue
            from . import memory_lab
            if memory_lab.creator(str(row["org_id"])):
                improvements.backfill(row["org_id"], row["user_id"])
            if nightly.ensure(who) is not None:
                made += 1
            # The nightly dream at 01:00, paused until the evaluation gate turns it on (D86).
            from .synapse import dreaming
            if dreaming.ensure(who) is not None:
                made += 1
            # The weekly held-out test, the Creator Rouh's alone (task 85, item 2).
            from .synapse import heldout
            if heldout.ensure(who) is not None:
                made += 1
        return made

    try:
        if await asyncio.to_thread(ready):
            timekeeper.clock.poke()
    except Exception:
        log.exception("the nightly Synapse run could not be scheduled; Rouh carries on without it")


_OWN_WORK = asyncio.Event()


def own_work_now() -> None:
    """Schedule Rouh's own work now: its owner has just been made (`web/firstrun.py`)."""
    _OWN_WORK.set()


async def _own_work_ready(every: float = 600.0) -> None:
    """Every seeder of Rouh's own scheduled work, now and then every `every` seconds, or as soon
    as an owner is made."""
    while True:
        # The nightly Synapse run on each Master owner's Reminders page, and the attempts it builds on.
        await _synapse_nightly_ready()
        # The nightly Rouh feature run on the owner's Reminders page (`rouh/nightly_feature.py`).
        await _nightly_feature_ready()
        # The nightly refactoring run at 03:00, after it (`rouh/nightly_refactor.py`).
        await _nightly_refactor_ready()
        await _base_patch_ready()
        # The nightly clean-up at 06:00 (`rouh/disk_cleanup.py`).
        await _disk_cleanup_ready()
        try:
            await asyncio.wait_for(_OWN_WORK.wait(), every)
        except asyncio.TimeoutError:
            pass
        _OWN_WORK.clear()


class ChatWindowSweep:
    """Every ten minutes, the chats gone quiet have their windows moved and their summaries brought up to
    date (`rouh/chat_window.py`, task 182): only a chat quiet longer than the prompt cache keeps it, and
    never in front of a reply."""

    task: asyncio.Task | None = None

    @classmethod
    def start(cls) -> None:
        from .runtime import files
        from . import chat_window

        if cls.task is None or cls.task.done():
            cls.task = asyncio.create_task(chat_window.sweeping(files))

    @classmethod
    async def stop(cls) -> None:
        if cls.task is not None:
            cls.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls.task
            cls.task = None


class ChatLandingSweep:
    """Every two minutes, the work of the chats on Claude Code that did not reach the live workspace is landed
    again, and the chat told when it is live (`rouh/chat_landings.py`)."""

    task: asyncio.Task | None = None

    @classmethod
    def start(cls) -> None:
        from .runtime import _say_in_chat, brain
        from . import chat_landings

        if cls.task is None or cls.task.done():
            cls.task = asyncio.create_task(chat_landings.sweeping(brain, _say_in_chat))

    @classmethod
    async def stop(cls) -> None:
        if cls.task is not None:
            cls.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls.task
            cls.task = None


class GeneTherapySweep:
    """The converter's beat, as something that can be stopped.

    A bare `create_task` would be a task nobody holds: it can be collected
    mid-sweep, and there would be no way to end it when this process is asked
    to go. One class attribute is the whole of what it needs to be neither of
    those things.
    """

    task: asyncio.Task | None = None

    @classmethod
    def start(cls) -> None:
        from .runtime import converter

        if cls.task is None or cls.task.done():
            cls.task = asyncio.create_task(converter.sweeping())

    @classmethod
    async def stop(cls) -> None:
        if cls.task is not None:
            cls.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls.task
            cls.task = None
