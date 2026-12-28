"""A night of dreaming's stages: judge, learn, guard and apply, over what `dream_gathering.py` gathered.

`Night` is one night while it runs. It alone holds the night's live state (its groups, what is judged, found,
dropped and spent, and why it stopped) and has one method for each stage, in the order `run` calls them. Beside
it are the judge, one call at a time or all in one batch, and what a night writes on its own row. Which night
runs, whether one may, and carrying on after a restart are `dreaming.py`'s, which starts a `Night` and hands it
what draws it on the orb; it has every name of this module that others use.
"""
from __future__ import annotations

import concurrent.futures
import logging
import threading
import time

from . import datasets, db, learning, search
from .db import Json
from .dream_changes import (_counts, _dedupe, _insert, _save, _settled_before, apply_change, guard_check,
                            health)
from .dream_gathering import _plan_groups, _since, groups_of, scope_of
from .dream_rules import (INSTRUCTIONS, LEVEL, SCHEMA, _checked, _group_text, _now, auto, duplicate_pairs,
                          exact_duplicate, sensitivity_groups)
from .dream_views import _n, diary, summary_text
from .trace import Trace

#: Dreaming's one log, whichever of its modules writes to it.
log = logging.getLogger("rouh.synapse.dreaming")


# --- a night's row, and the changes it has written -------------------------------------------------------

def _progress(dream_id: str, **fields) -> None:
    """Merge into a night's progress (who holds it and how far it got), never replacing what is there."""
    db.run("UPDATE synapse.dream SET progress = progress || %s::jsonb WHERE id = %s", (Json(fields), dream_id))


def _key(c: dict) -> tuple:
    """One change, as the same change a night already wrote down would be (so a resumed apply never writes
    it twice)."""
    p = c.get("payload") or {}
    return (c["kind"], str(c.get("old_item") or ""), c.get("old_claim"), str(c.get("new_item") or ""),
            c.get("new_claim"), str(p.get("link") or ""), str(p.get("thread") or ""))


def _written(dream_id: str) -> set:
    return {_key(r) for r in db.rows("SELECT kind, old_item, old_claim, new_item, new_claim, payload FROM "
                                     "synapse.dream_change WHERE dream_id = %s", (dream_id,))}


# --- the judge, one group at a time ----------------------------------------------------------------------

class _Shared:
    """The night's trace as each judge thread sees it: one call written at a time, and the spend counted, so
    the cap holds while calls run side by side. Its ids make the logged prompt findable by a deletion (D60)."""

    def __init__(self, trace, lock, spent):
        self.trace, self.lock, self.spent = trace, lock, spent
        self.dataset_id, self.id = trace.dataset_id, trace.id

    def call(self, **kw) -> dict:
        with self.lock:
            self.spent["usd"] += float(kw.get("cost") or 0)
            self.spent["calls"] += 1
            return self.trace.call(**kw)


def judge(ds: dict, group: dict, s, trace, lock, spent) -> dict:
    """One group asked of the model; its proposals checked. Never writes."""
    from . import ai

    members = group["members"]
    try:
        got = ai.generate(model=s.dream_model, instructions=INSTRUCTIONS, text=_group_text(group),
                          schema=SCHEMA, name="dream_proposals", purpose="dream", trace=_Shared(trace, lock, spent),
                          items=[m["id"] for m in members], owner=datasets.owner_of(ds), max_tokens=3000)
        ok, error, cost = True, "", float(got.get("_cost") or 0)
    except Exception as exc:  # noqa: BLE001 - one group failing never stops the night
        got, ok, error, cost = {"proposals": []}, False, f"{type(exc).__name__}: {exc}", 0.0
    return _checked(got, members, ok, error, cost)


def _judge_in_thread(ds, group, s, trace, lock, spent) -> dict:
    from django.db import connection

    try:
        return judge(ds, group, s, trace, lock, spent)
    finally:
        connection.close()


# --- the judge, all of a night's groups in one batch -----------------------------------------------------

#: How long a night waits for its batch before it asks what the batch has not answered at once, in seconds.
BATCH_WAIT = 6 * 3600


def batched(s) -> bool:
    """Whether a night's judging goes through OpenAI's Batch API at half the price: Tune's `dream_batch` (on),
    and Dreaming's model an OpenAI one with a key here (`openai_batch.usable`). Petar, 20 December 2026 (task
    182, step 182-34, cut D)."""
    from . import openai_batch

    return bool(s.get("dream_batch", True)) and not _on_plan(s) and openai_batch.usable(str(s.dream_model))


def _on_plan(s) -> bool:
    """Whether a night is judged on the owner's own plan here, at no cost, so there is nothing to batch."""
    from . import ai

    return bool(ai.roads("synapse_dream", {"org_id": dict.get(s, "_org") or ""}, str(s.dream_model or "")))


def batch_why(s) -> str:
    """Why a night is not batched, in a few words for the Dreams tab ("" when it is): the switch, the model or the
    key. Trial 2001: the switch was on and the tab said full price, with nothing to say why."""
    from . import ai

    if not s.get("dream_batch", True):
        return "off in Tune"
    if _on_plan(s):
        return "it runs on your own plan, at no cost per call"
    if not ai.have_key():
        return "Rouh has no OpenAI key"
    m = str(s.dream_model or "")
    if not m:
        return "Dreaming has no model"
    if ai.backend_of(m) != "openai" or ai.is_claude(m) or m.startswith(("gemini-", "grok-")):
        return f"Dreaming's model, {m}, is not an OpenAI one"
    return ""


def _judge_batch(ds: dict, night: dict, s, todo: list[dict], plan: dict, trace, lock, spent: dict, cap: float,
                 took, save_judged, draw) -> tuple[list[dict], str, dict]:
    """The night's groups asked in one batch (`openai_batch.ask_many`), each answer checked as `judge` checks
    one and handed to `took`. `draw` draws the night on the orb. The batch's id is kept in the night's plan the moment it is sent, so a night
    picked up after a restart waits for the same batch rather than paying for it again.

    Returns `(the groups to ask at once, why the cap stopped the night or "", what the batch did)`: the groups
    the batch did not answer (a failed line, or a batch that failed, expired or took over `BATCH_WAIT`) are
    asked at once by the caller; the groups past the spend cap are left for the next night."""
    from .. import modelstandard
    from . import ai, feeds, openai_batch

    owner = datasets.owner_of(ds)
    model = str(s.dream_model)
    effort = modelstandard.effort(model)
    effort = "" if effort == "none" and ai.is_claude(model) else (effort or "")
    by_seed = {g["seed"]: g for g in todo}
    was = dict(plan.get("batch") or {})
    stopped = ""
    if was.get("id"):
        # Picked up again with a batch already out: the groups it holds that are not judged yet.
        take = [by_seed[x] for x in was.get("seeds") or [] if x in by_seed]
        if len(take) < len(todo):
            stopped = (f"The night's spend cap of ${cap:g} was reached after {len(take)} of {len(todo)} groups left, "
                       "so it stopped there and kept what it had judged.")
    else:
        # The cap, at the batch's price: the night's average so far, or about $0.002 a group at list price.
        each = (spent["usd"] / spent["calls"]) if spent["calls"] else 0.002 * openai_batch.DISCOUNT
        room = max(0.0, cap - spent["usd"])
        n = len(todo) if each <= 0 else min(len(todo), int(room / each))
        take = todo[:n]
        if n < len(todo):
            stopped = (f"The night's spend cap of ${cap:g} was reached after {n} of {len(todo)} groups, so it stopped "
                       "there and kept what it had judged.")
    if not take:
        return [], stopped, {"lines": 0}
    said = {"purpose": "synapse_dream", "subject": f"synapse/{trace.dataset_id}/{trace.id}",
            "user_id": str(owner.get("user_id") or ""), "org_id": str(owner.get("org_id") or ""),
            "source": feeds.of_purpose("dream") or ""}
    reqs = [openai_batch.Request(key=g["seed"], model=model, instructions=INSTRUCTIONS, text=_group_text(g),
                                 schema=SCHEMA, name="dream_proposals", effort=effort, max_tokens=3000, said=said)
            for g in take]

    def submitted(batch_id: str, began: float) -> None:
        db.run("UPDATE synapse.dream SET plan = plan || %s::jsonb WHERE id = %s",
               (Json({"batch": {"id": batch_id, "began": began, "seeds": [g["seed"] for g in take]}}), night["id"]))
        _progress(night["id"], stage="judge", batch=batch_id, batch_lines=len(take))
        draw("tool_update", night, ds, f"{len(take)} groups sent to be compared in one batch")

    def beat(b: dict) -> None:
        counts = b.get("request_counts") or {}
        _progress(night["id"], stage="judge", batch_status=str(b.get("status") or ""),
                  batch_done=int(counts.get("completed") or 0) + int(counts.get("failed") or 0))

    try:
        answers, batch_id, ended = openai_batch.ask_many(
            reqs, org=str(owner.get("org_id") or ds.get("org_id") or ""), purpose="synapse_dream",
            batch_id=str(was.get("id") or ""), began=was.get("began"), on_submitted=submitted, beat=beat,
            give_up_after=BATCH_WAIT)
    except Exception as exc:  # noqa: BLE001 - asked at once instead, as before
        log.warning("night %s: its batch could not go out (%s); its groups are asked at once", night["number"], exc)
        return take, stopped, {"lines": len(take), "ended": f"not sent: {type(exc).__name__}: {str(exc)[:200]}"}
    shared = _Shared(trace, lock, spent)
    left = []
    for g in take:
        a = answers.get(g["seed"])
        if a is None or not a.get("ok"):
            left.append(g)
            continue
        u = a.get("usage") or {}
        cost = float(a.get("cost") or 0.0)
        shared.call(kind="generate", purpose="dream", backend="openai_batch", model=model, version=a.get("served") or model,
                    ms=0, tokens_in=u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                    tokens_out=u.get("output_tokens", 0), cost=cost, items=[m["id"] for m in g["members"]])
        took(g, _checked(a.get("parsed") or {}, g["members"], True, "", cost))
    save_judged(True)
    db.run("UPDATE synapse.dream SET plan = plan - 'batch' WHERE id = %s", (night["id"],))
    if left:
        log.info("night %s: the batch %s %s and left %d of %d groups, asked at once", night["number"], batch_id,
                 ended, len(left), len(take))
    return left, stopped, {"id": batch_id, "lines": len(take), "answered": len(take) - len(left), "ended": ended,
                           "spent": round(sum(float((answers.get(g["seed"]) or {}).get("cost") or 0) for g in take), 6)}


# --- the old versions ------------------------------------------------------------------------------------

#: At most this many old versions are deleted in one night, oldest first.
PRUNE_MOST = 5000


def prune_versions(ds: dict, s) -> dict:
    """Delete the old versions older than `version_days` (D27), oldest first and at most `PRUNE_MOST` a night.
    Until 4 December 2026 nothing did, though the number said 90; it is ten years now, since as-of answers read
    the versions (`recall.as_of_pack`), so this deletes nothing until someone shortens it."""
    days = int(s.get("version_days", 3650) or 0)
    if days < 1:
        return {"days": days, "deleted": 0, "note": "kept for good"}
    n = db.run("DELETE FROM synapse.item_version WHERE id IN (SELECT id FROM synapse.item_version WHERE dataset_id = %s "
               "AND made_at < now() - make_interval(days => %s) ORDER BY made_at LIMIT %s)", (ds["id"], days, PRUNE_MOST))
    return {"days": days, "deleted": int(n or 0)}


# --- the night -------------------------------------------------------------------------------------------

#: How often, at most, the judge stage writes down what it has judged so far.
SAVE_EVERY = 5


class Night:
    """One night while it runs, and the one owner of its state: every stage reads and writes it here.

    `draw` draws the night on the orb (`dreaming._orb`). `resumed` is a night picked up again while it was
    marked running: it carries on from its plan, on the same trace, with what it had spent."""

    def __init__(self, ds: dict, night: dict, s, *, by: str, resumed: bool, draw):
        self.ds, self.night, self.s, self.by, self.resumed, self.draw = ds, night, s, by, resumed, draw
        self.me = datasets.me(ds)
        self.viewer = search.readers_for(self.me)
        #: What the gather made and the judging has added so far, as the night's row keeps it.
        self.plan: dict = dict(night.get("plan") or {}) if resumed else {}
        self.stopped = str(self.plan.get("stopped") or "")
        self.spent = {"usd": float(night.get("cost_usd") or 0) if resumed else 0.0,
                      "calls": int((night.get("progress") or {}).get("calls") or 0) if resumed else 0}
        self.lock = threading.Lock()
        self.trace: Trace | None = None
        self.began = 0.0
        # Gathered.
        self.seeds: list = []
        self.groups: list[dict] = []
        self.scope_ids: list = []
        self.sens: list[dict] = []
        # Judged.
        self.judged_seeds: list = []
        self.changes: list[dict] = []
        self.dropped: list[dict] = []
        self.dropped_n = 0
        self.failed = 0
        self.fresh: list = []   # seeds judged since the last save, their dreamed_at not written yet
        self.saved_at = 0.0
        # Held to what is already there, and to the guard.
        self.written: set = set()
        self.guarded: dict = {}

    def run(self) -> dict:
        """Every stage, in order. Returns the night's row; a failure is on the row, never raised."""
        ds, night = self.ds, self.night
        self.open()
        try:
            self.gather()
            self.judge()
            self.settle()
            self.learn()
            self.guard()
            self.apply()
            self.close()
        except Exception as exc:  # noqa: BLE001 - the row says what stopped it
            log.exception("the night of dreaming %s failed", night["id"])
            _save(night["id"], status="failed", finished_at=_now(), ms=int((time.time() - self.began) * 1000),
                  cost_usd=round(self.spent["usd"], 6), stopped_why=f"It failed: {type(exc).__name__}: {exc}"[:500])
            self.trace.finish("failed", error=str(exc)[:300])
        finally:
            self.draw("tool_end", night, ds)
        return db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],)) or {}

    def open(self) -> None:
        """The night's trace, a new one or the one it was cut off in, and its start on the orb."""
        ds, night = self.ds, self.night
        if self.resumed and night.get("trace_id"):
            self.trace = Trace(ds["id"], "dream", f"Dream {night['number']}", by=self.by, trace_id=night["trace_id"])
        else:
            self.trace = Trace(ds["id"], "dream", f"Dream {night['number']}", by=self.by)
            _save(night["id"], trace_id=self.trace.id)
        self.began = night["started_at"].timestamp() if night.get("started_at") else time.time()
        self.draw("tool_start", night, ds, "carrying on where it was cut off" if self.resumed else "gathering what changed")

    # --- 1. gather, or the groups the night already gathered

    def gather(self) -> None:
        ds, night, s, plan = self.ds, self.night, self.s, self.plan
        if plan.get("groups") is not None:
            self.seeds = list(plan.get("seeds") or [])
            self.groups = _plan_groups(ds["id"], plan)
            self.scope_ids = sorted({m["id"] for g in self.groups for m in g["members"]} | set(self.seeds))
            self.sens = sensitivity_groups(ds, self.scope_ids)
            return
        since = _since(ds["id"], night["number"])
        with self.trace.step("gather", "Gather: what changed since the last night, the oldest unread, and their neighbours") as st:
            sc = scope_of(ds, s, since)
            seeds = self.seeds = sc["changed"] + sc["backfill"]
            _save(night["id"], stage="gather", since=since)
            _progress(night["id"], stage="gather", seeds=len(seeds))
            groups = self.groups = groups_of(ds, seeds, s, self.me)
            scope_ids = self.scope_ids = sorted({m["id"] for g in groups for m in g["members"]} | set(seeds))
            sens = self.sens = sensitivity_groups(ds, scope_ids)
            scope = {"changed": len(sc["changed"]), "backfill": len(sc["backfill"]), "capped": sc["capped"],
                     "neighbours": len(set(scope_ids) - set(seeds)), "items": len(scope_ids), "groups": len(groups),
                     "since": since.isoformat() if since else None}
            st.data.update({**scope, "first_night": since is None, "example_groups": [
                {"seed": g["members"][0]["title"], "with": [f"{m['title']} ({w})" for m, w in zip(g["members"][1:], g["why"][1:])]}
                for g in groups[:12]],
                "threads_with_mixed_sensitivity": [{"thread": g["thread"], "to": g["to"],
                                                    "items": [m["title"] for m in g["members"]]} for g in sens]})
            self.plan = {"seeds": seeds, "groups": [{"seed": g["seed"], "ids": [m["id"] for m in g["members"]],
                                                     "why": g["why"]} for g in groups],
                         "judged": [], "kept": [], "dropped": [], "dropped_n": 0, "failed": 0}
            _save(night["id"], scope=scope, plan=self.plan)

    # --- 2. judge: the groups not judged yet, each one's seed read and its finds kept as soon as it is

    def judge(self) -> None:
        ds, night, s, plan, groups, spent = self.ds, self.night, self.s, self.plan, self.groups, self.spent
        self.judged_seeds = list(plan.get("judged") or [])
        self.changes = list(plan.get("kept") or [])
        self.dropped = list(plan.get("dropped") or [])
        self.dropped_n = int(plan.get("dropped_n") or 0)
        self.failed = int(plan.get("failed") or 0)
        cap = float(s.dream_cap_usd)
        if night.get("stage") not in (None, "", "gather", "judge"):
            return  # cut off after judging: what it found is in the plan
        already = set(self.judged_seeds)
        with self.trace.step("judge", f"Judge: {s.dream_model} proposes for each group, code checks every quote") as st:
            todo = [g for g in groups if g["seed"] not in already]
            self.draw("tool_update", night, ds, f"comparing {len(todo)} groups")
            _save(night["id"], stage="judge")
            _progress(night["id"], stage="judge", groups=len(groups), done=len(self.judged_seeds), found=len(self.changes))
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(s.dream_concurrency)),
                                                         thread_name_prefix="synapse-dream")
            self.saved_at = time.time()
            try:
                if batched(s):
                    # Through OpenAI's Batch API at half the price (task 182, cut D); what it does not
                    # answer is asked at once below, and what the cap leaves is left for the next night.
                    todo, batch_stopped, st.data["batch"] = _judge_batch(ds, night, s, todo, plan, self.trace, self.lock,
                                                                         spent, cap, self.took, self.save_judged, self.draw)
                    self.stopped = self.stopped or batch_stopped
                self.ask_each(pool, todo, cap)
            finally:
                pool.shutdown(wait=True)
                self.save_judged(force=True)
            st.data.update({"groups": len(groups), "judged": len(self.judged_seeds), "calls_failed": self.failed,
                            "proposed": len(self.changes) + self.dropped_n, "passed": len(self.changes), "dropped": self.dropped[:60],
                            "spent": round(spent["usd"], 6), "cap": cap, "stopped": self.stopped, "resumed": self.resumed})
        _save(night["id"], stage="learn", cost_usd=round(spent["usd"], 6))
        _progress(night["id"], stage="learn")

    def ask_each(self, pool, todo: list[dict], cap: float) -> None:
        """Each group asked at once, `dream_concurrency` side by side, until all are judged or the cap is reached."""
        ds, night, s, groups, spent = self.ds, self.night, self.s, self.groups, self.spent
        pending = list(todo)
        running_now: dict = {}
        while pending or running_now:
            while pending and len(running_now) < max(1, int(s.dream_concurrency)):
                avg = spent["usd"] / spent["calls"] if spent["calls"] else 0.002
                if spent["usd"] + avg * (len(running_now) + 1) > cap:
                    self.stopped = (f"The night's spend cap of ${cap:g} was reached after {len(self.judged_seeds) + len(running_now)} "
                                    f"of {len(groups)} groups, so it stopped there and kept what it had judged.")
                    pending = []
                    break
                g = pending.pop(0)
                running_now[pool.submit(_judge_in_thread, ds, g, s, self.trace, self.lock, spent)] = g
            if not running_now:
                break
            finished, _ = concurrent.futures.wait(set(running_now), timeout=30,
                                                  return_when=concurrent.futures.FIRST_COMPLETED)
            for f in finished:
                g = running_now.pop(f)
                self.took(g, f.result())
            self.save_judged()
            _progress(night["id"], stage="judge", groups=len(groups), done=len(self.judged_seeds),
                      found=len(self.changes), calls=spent["calls"])
            _save(night["id"], cost_usd=round(spent["usd"], 6))
            if len(self.judged_seeds) % 10 == 0:
                self.draw("tool_update", night, ds, f"{len(self.judged_seeds)} of {len(groups)} groups compared")

    def took(self, g: dict, got: dict) -> None:
        """One group's answer, checked: what it found and dropped, and its seed as read."""
        self.failed += 0 if got["ok"] else 1
        self.changes += got["kept"]
        self.dropped += got["dropped"]
        self.dropped_n += len(got["dropped"])
        if got["ok"]:
            # A group whose call failed is not read: the next night asks it again.
            self.judged_seeds.append(g["seed"])
            self.fresh.append(g["seed"])

    def save_judged(self, force: bool = False) -> None:
        """What is judged so far, written down at most every `SAVE_EVERY` seconds unless forced."""
        if not self.fresh or (not force and time.time() - self.saved_at < SAVE_EVERY):
            return
        db.run("UPDATE synapse.item SET dreamed_at = now() WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
               (self.ds["id"], sorted(set(self.fresh))))
        db.run("UPDATE synapse.dream SET plan = plan || %s::jsonb, cost_usd = %s WHERE id = %s",
               (Json({"judged": self.judged_seeds, "kept": self.changes, "dropped": self.dropped[:60],
                      "dropped_n": self.dropped_n, "failed": self.failed, "stopped": self.stopped}),
                round(self.spent["usd"], 6), self.night["id"]))
        self.fresh, self.saved_at = [], time.time()

    def settle(self) -> None:
        """The judge's finds with code's own (mixed sensitivity, the same thing stored twice), each once, and
        none settled before."""
        ds, viewer = self.ds, self.viewer
        changes = _dedupe(ds, self.changes, viewer)
        for g in self.sens:
            changes.append({"kind": "sensitivity_mismatch", "items": [m["id"] for m in g["members"]],
                            "old_item": g["raise"][0]["id"], "new_item": max(g["members"], key=lambda m: LEVEL[m["sensitivity"]])["id"],
                            "reason": f"The items of one thread are {', '.join(sorted({m['sensitivity'] for m in g['members']}, key=LEVEL.get))}; "
                                      f"the lower ones are raised to {g['to']}, never lowered.",
                            "evidence": [], "effect": {},
                            "payload": {"thread": g["thread"], "to": g["to"],
                                        "raise": [{"id": m["id"], "from": m["sensitivity"], "title": m["title"]} for m in g["raise"]],
                                        "levels": [{"id": m["id"], "level": m["sensitivity"], "title": m["title"]} for m in g["members"]]}})
        changes = _dedupe(ds, changes + duplicate_pairs(ds, self.scope_ids), viewer)
        written = self.written = _written(self.night["id"])
        # What this night wrote down before it was cut off is its own, not "settled before".
        self.changes = [c for c in changes if _key(c) in written or not _settled_before(ds, c)]

    # --- 3. usage feedback (D57) as a stage of the night

    def learn(self) -> None:
        with self.trace.step("learn", "Usage feedback: link strengths from what answers used (D57)") as st:
            got = learning.plan(self.ds, self.s)
            for m in got["moves"]:
                if m["moved"]:
                    self.changes.append({"kind": "link_strength", "items": [m["src"], m["dst"]], "old_item": m["src"],
                                         "new_item": m["dst"], "reason": f"{m['link']}: {m['why']}.", "evidence": [],
                                         "effect": {}, "payload": {"link": m["id"], "type": m["type"], "from": m["from"],
                                                                   "to": m["to"], "link_words": m["link"]}})
            st.data.update({"questions": got["questions"], "moves": [m for m in got["moves"] if m["moved"]][:40]})

    # --- 4. the guard (D89)

    def guard(self) -> None:
        ds, s = self.ds, self.s
        _save(self.night["id"], stage="guard")
        with self.trace.step("guard", f"Guard: at most {float(s.dream_guard_share):.0%} of an area's claims or of the night's scope") as st:
            self.guarded = guard_check(ds, self.changes, self.scope_ids, s)
            st.data.update(self.guarded)

    # --- 5. apply: the only stage that writes; a change this night already wrote down is not written again

    def apply(self) -> None:
        ds, night, s, changes, written = self.ds, self.night, self.s, self.changes, self.written
        _save(night["id"], stage="apply")
        _progress(night["id"], stage="apply", changes=len(changes))
        self.draw("tool_update", night, ds, f"applying {len(changes)} changes")
        with self.trace.step("apply", "Apply: the only stage that writes; what waits for the owner waits") as st:
            applied, waiting, shown, before = 0, 0, 0, 0
            for ch in changes:
                if _key(ch) in written:
                    before += 1
                    continue
                if ch["kind"] == "contradiction":
                    _insert(ds, night["id"], ch, "shown")
                    shown += 1
                    continue
                row = _insert(ds, night["id"], ch, "waiting")
                if not self.guarded["tripped"] and (auto(s, ch["kind"]) or exact_duplicate(ch, s)):
                    if apply_change(ds, row).get("ok"):
                        applied += 1
                        continue
                waiting += 1
            if any(c["kind"] == "link_strength" for c in changes):
                # The moves are changes now, waiting or applied: the next night does not plan them again.
                learning.mark_learned(ds["id"])
            st.data.update({"applied": applied, "waiting": waiting, "shown": shown, "written_before_the_cut": before,
                            "rule": "superseded, closed asks and promises and link moves apply by themselves; merges, "
                                    "kind changes and sensitivity wait; contradictions are only shown (D91)"})
        # Read: every seed a judged group started from, and every seed that made no group of its own (it was
        # alone, or all in a group already taken). A night the cap stopped leaves the rest for the next. Written
        # again after apply, so an item a change touched is not counted as changed since it was read.
        judged = set(self.judged_seeds) | (set(self.seeds) - {g["seed"] for g in self.groups})
        db.run("UPDATE synapse.item SET dreamed_at = now() WHERE dataset_id = %s AND id = ANY(%s::uuid[])",
               (ds["id"], sorted(judged)))

    # --- 6. what a night does besides, and its end

    def close(self) -> None:
        ds, s, trace = self.ds, self.s, self.trace
        with trace.step("versions", "Old versions past the days they are kept, deleted (D27, 217-02)") as st:
            st.data.update(prune_versions(ds, s))
        if s.get("owner_profile", True):
            with trace.step("owner_profile", "The owner's profile brought up to date from their own words (217-02)") as st:
                from . import layers

                st.data.update(layers.queue_owner(ds))
        if s.get("read_pictures", True):
            with trace.step("pictures", "Pictures kept before Synapse could see, queued to be read (217-02)") as st:
                from . import vision

                st.data.update(vision.backfill(ds, most=int(s.get("picture_backfill", 500))))
        status = "stopped" if self.stopped else "done"
        _finish(ds, self.night, trace, self.began, self.spent, status=status, stopped=self.stopped, guard=self.guarded,
                dropped=self.dropped)


def _finish(ds, night, trace, began, spent, *, status, stopped, guard, dropped) -> None:
    ms = int((time.time() - began) * 1000)
    row = db.row("SELECT * FROM synapse.dream WHERE id = %s", (night["id"],))
    pr = row.get("progress") or {}
    row.update({"counts": _counts(night["id"]), "ms": ms, "cost_usd": round(spent["usd"], 6), "status": status})
    _save(night["id"], status=status, stage="done", finished_at=_now(), ms=ms, cost_usd=round(spent["usd"], 6),
          counts=row["counts"], health=health(ds), guard=guard, stopped_why=stopped,
          progress={"stage": "done", **{k: pr[k] for k in ("tries", "cuts") if k in pr}}, plan={},
          summary=summary_text(row), diary=diary(ds, row, dropped, guard, stopped))
    trace.finish("done", night=night["number"], changes=sum(_n(row["counts"], k) for k in row["counts"]),
                 cost=round(spent["usd"], 6), guard=guard.get("tripped"), stopped=bool(stopped))
