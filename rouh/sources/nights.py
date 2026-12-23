"""**dream**, **nightly** and **genes**: what a night's work proposed.

Synapse's dreaming (`rouh/synapse/dreaming.py`), the nightly run's question
(`rouh/nightly_feature.py`) and the genes it built (`rouh/evolution.py`).
"""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _epoch, _owner, log

_DREAM_ASK = {
    "superseded": "Is the older one replaced by the newer?",
    "ask_closed": "Is this ask closed?",
    "promise_kept": "Was this promise kept?",
    "duplicate": "Are these the same, to be merged into one?",
    "misfiled_rule": "Is this a fact rather than a standing rule of yours?",
    "contradiction": "These two say different things. Which stands?",
    "sensitivity_mismatch": "Should this be kept as private as what it came from?",
    "link_strength": "Should these be linked more strongly, as they are used together?",
}
#: What one night's changes of a kind are called, one and many.
_DREAM_NOUN = {
    "superseded": ("replacement", "replacements"),
    "ask_closed": ("ask to close", "asks to close"),
    "promise_kept": ("promise kept", "promises kept"),
    "duplicate": ("merge", "merges"),
    "misfiled_rule": ("rule to refile as a fact", "rules to refile as facts"),
    "contradiction": ("contradiction", "contradictions"),
    "sensitivity_mismatch": ("sensitivity change", "sensitivity changes"),
    "link_strength": ("link change", "link changes"),
}


def _dream_noun(kind: str, n: int) -> str:
    one, many = _DREAM_NOUN.get(kind, ("change", "changes"))
    return f"{n} {one if n == 1 else many}"


class DreamSource(Source):
    """What a night of Synapse's dreaming left for his Approve or Reject (`synapse/dreaming.py`).

    Until 8 October 2026 every change was a decision of its own, and one night's 142 small,
    reversible changes buried everything else on the Decisions page ("Decisions is
    overflowing, needs a fix"). Since then a night's changes of one kind are ONE decision,
    "Synapse, night 1: 32 link changes", whose `items` are the changes: Approve all, Reject
    all, or open it and decide them one by one. Each change answered goes through
    `dreaming.decide`, exactly as on the Dreams page and as its own decision did before, and
    is undone on the Dreams page the same way. A group answered in part stays open for the
    rest (`Applied.reopen`). The per-change decisions still waiting the day this shipped were
    folded into their group by the first sync (`settled`), which says so on each.
    """

    kind = "dream"
    label = "Synapse"
    tag = "Memory"
    own_page = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.keep_back("Synapse's own housekeeping of its memory: nothing ‹he› asked for "
                              "waits on it, and each change stays on the Dreams page.",
                              "The changes wait on the Dreams page in the Synapse lab.")

    def _master(self, who):
        from ..synapse import db, dreaming

        try:
            if not db.ready() or not dreaming.ready():
                return None
            return db.row("SELECT * FROM synapse.dataset WHERE master AND org_id = %s "
                          "AND user_id = %s ORDER BY created_at LIMIT 1",
                          (str(who.org_id), str(who.user_id)))
        except Exception:
            log.exception("decisions: Synapse could not be read")
            return None

    def _waiting(self, who):
        from ..synapse import datasets, dreaming, search

        ds = self._master(who)
        if ds is None:
            return None, None, None
        viewer = search.readers_for(datasets.me(ds))
        return ds, viewer, dreaming.waiting(ds, viewer)["changes"]

    @staticmethod
    def group_of(night, kind) -> str:
        """A group's own id: its night and its kind."""
        return f"{night}:{kind}"

    def census(self, who):
        from ..synapse import db

        ds = self._master(who)
        if ds is None:
            return None
        rows = db.rows("SELECT d.number AS night, c.kind, count(*) AS n FROM synapse.dream_change c "
                       "JOIN synapse.dream d ON d.id = c.dream_id WHERE c.dataset_id = %s "
                       "AND c.state = 'waiting' GROUP BY 1, 2", (ds["id"],))
        return {self.group_of(r["night"], r["kind"]): f"night {r['night']}: "
                + _dream_noun(r["kind"], int(r["n"])) for r in rows}

    def why_not(self, who, source_id: str) -> str:
        return "it is not readable in full by you (a reader you are not), so it is left on the Dreams page"

    @staticmethod
    def _item(ds, c) -> dict:
        sides = []
        for name in ("old", "new"):
            side = c.get(name) or {}
            if side:
                words = side.get("text") or ""
                if words.strip() == (side.get("title") or "").strip():
                    words = ""  # only its title again
                sides.append({"label": ("Older: " if name == "old" else "Newer: ")
                              + (side.get("title") or "")[:120],
                              "text": words[:600],
                              "href": f"/synapse/{ds['id']}/item/{side['id']}"})
        titles = [(c.get(n) or {}).get("title") or "" for n in ("old", "new")]
        label = " ↔ ".join(t for t in titles if t) or f"Change {c['id']}"
        effect = c.get("effect") or {}
        return {"id": str(c["id"]), "label": label[:300],
                "detail": str(effect.get("said") or "Make the change.")[:400],
                "why": c.get("reason") or "",
                "href": f"/synapse/{ds['id']}/dreams/waiting",
                "sides": [{k: v for k, v in x.items() if v} for x in sides]}

    def collect(self, who) -> list[Ask] | None:
        from ..synapse import dreaming

        try:
            ds, _viewer, changes = self._waiting(who)
        except Exception:
            log.exception("decisions: the dream changes could not be read")
            return None
        if ds is None:
            return None
        groups: dict[tuple, list] = {}
        for c in changes:
            groups.setdefault((c.get("night"), c["kind"]), []).append(c)
        out = []
        for (night, kind), these in groups.items():
            n = len(these)
            noun = _dream_noun(kind, n)
            made = [t for t in (_epoch(c.get("made_at")) for c in these) if t]
            ask = _DREAM_ASK.get(kind, "Should this change be made?")
            out.append(Ask(
                source_id=self.group_of(night, kind),
                key=decisions.key_of("dream-group", night, kind),
                title=f"Synapse, night {night}: {noun}",
                question=f"Synapse's night {night} proposes {noun}. For each: {ask[0].lower()}{ask[1:]}",
                why=("Small changes to your memory, each reversible. Approve all or Reject all "
                     "answers every one the same way; open the list to decide them one by one."),
                then="Approve makes a change in your memory, and it can be undone on the "
                     "Dreams page; Reject leaves it as it is and it is never proposed again. "
                     "What you leave unanswered stays here.",
                link=f"/synapse/{ds['id']}/dreams/waiting",
                context=f"Synapse · night {night} · {dreaming.KIND_WORDS.get(kind, kind)}",
                project="Synapse", batch=f"dream:{night}:{kind}",
                options=[{"id": "approve", "label": f"Approve all {n}" if n > 1 else "Approve",
                          "each": "Approve",
                          "detail": "Make every change; each can be undone on the Dreams page."
                          if n > 1 else str((these[0].get("effect") or {}).get("said")
                                            or "Make the change.")[:400]},
                         {"id": "reject", "label": f"Reject all {n}" if n > 1 else "Reject",
                          "each": "Reject",
                          "detail": "Leave them as they are; none is proposed again." if n > 1
                          else "Leave it as it is; never proposed again."}],
                allow_other=False, answer_type="choice", urgency="whenever", risk="reversible",
                items=[self._item(ds, c) for c in these],
                asked_at=min(made) if made else None,
                history=[{"at": min(made) if made else 0, "kind": "raised",
                          "detail": f"Proposed by Synapse's night {night}."}],
                yes_does=(f"Makes the {noun} in your memory; each can be undone on the Dreams "
                          "page."),
                wait_cost="Nothing waits on it: your memory stays as it is."))
        return out

    def _group_left(self, who, row) -> int | None:
        """How many of a group's changes still wait at the source, or None if unreadable."""
        from ..synapse import db

        night, _, kind = str(row.source_id).partition(":")
        ds = self._master(who)
        if ds is None:
            return None
        try:
            return int(db.value(
                "SELECT count(*) FROM synapse.dream_change c JOIN synapse.dream d ON d.id = c.dream_id "
                "WHERE c.dataset_id = %s AND d.number = %s AND c.kind = %s AND c.state = 'waiting'",
                (ds["id"], int(night), kind)) or 0)
        except Exception:
            return None

    def settled(self, who, row) -> Settled | None:
        from ..synapse import db

        if ":" in str(row.source_id):
            # A group nothing waits in any more: decided on the Dreams page.
            left = self._group_left(who, row)
            if left == 0:
                return Settled(decisions.APPLIED, said="Every change decided",
                               channel="Dreams page",
                               result="Every change in it has been decided, here or on the "
                                      "Dreams page.")
            return Settled(decisions.WITHDRAWN, result="It no longer asks this.")
        try:
            got = db.row("SELECT c.state, c.kind, d.number AS night FROM synapse.dream_change c "
                         "JOIN synapse.dream d ON d.id = c.dream_id WHERE c.id = %s",
                         (int(row.source_id),))
        except Exception:
            return None
        if got is None:
            return Settled(decisions.WITHDRAWN, result="The change is gone.")
        if got["state"] in ("applied", "rejected"):
            return Settled(decisions.APPLIED,
                           said="Approve" if got["state"] == "applied" else "Reject",
                           channel="Dreams page", result=f"{got['state'].title()} on the Dreams page.")
        if got["state"] == "waiting":
            # One change a decision of its own, from before a night's changes were grouped:
            # its question goes on in its group.
            group = (_models_decision().objects.filter(
                user_id=row.user_id, org_id=row.org_id, source=self.kind,
                source_id=self.group_of(got["night"], got["kind"]))
                .exclude(status__in=decisions.DONE).order_by("-id").first())
            where = (f"{group.number or group.id}, {group.title}" if group is not None
                     else f"?, night {got['night']}'s {got['kind']}")
            return Settled(decisions.WITHDRAWN,
                           result=f"{decisions.FOLDED}{where}: one decision for the night's changes "
                                  "of this kind, where it still waits.")
        return Settled(decisions.WITHDRAWN, result=f"It is {got['state']} now.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from ..synapse import dreaming

        answer = row.answer or {}
        each = answer.get("items") or {}
        if not each:
            # A change that was a decision of its own (before grouping), answered in its window.
            verdict = (answer.get("choice") or [""])[0]
            each = {str(row.source_id): verdict} if ":" not in str(row.source_id) else {}
        if not each or any(v not in ("approve", "reject") for v in each.values()):
            return Applied(False, "Approve or reject.")
        ds, viewer, _c = await asyncio.to_thread(self._waiting, who)
        if ds is None:
            return Applied(False, "Synapse (Memory) could not be reached.")
        done = {"approve": 0, "reject": 0}
        gone, failed = 0, []
        for change, verdict in each.items():
            try:
                got = await asyncio.to_thread(dreaming.decide, ds, int(change), verdict, viewer,
                                              by="decisions")
            except Exception as exc:  # noqa: BLE001 - said on the decision
                log.exception("decisions: dream change %s could not be decided", change)
                failed.append(f"{change}: {type(exc).__name__}")
                continue
            if got.get("ok"):
                done[verdict] += 1
            elif "not waiting" in str(got.get("why") or "") or "no such" in str(got.get("why") or "").lower():
                gone += 1
            else:
                failed.append(f"{change}: {got.get('why') or 'it could not be done'}")
        said = []
        if done["approve"]:
            said.append(f"Approved {done['approve']}: made, and each can be undone on the Dreams page")
        if done["reject"]:
            said.append(f"Rejected {done['reject']}: left as they were")
        if gone:
            said.append(f"{gone} already decided elsewhere")
        if failed:
            said.append(f"{len(failed)} could not be done ({'; '.join(failed[:3])})")
        result = ("; ".join(said) or "Nothing was done") + "."
        if ":" not in str(row.source_id):
            ok = not failed
            return Applied(ok, ("Approved: the change is made, and can be undone on the Dreams page."
                                if done["approve"] else "Rejected: left as it was.") if ok
                           and (done["approve"] or done["reject"]) else result)
        left = await asyncio.to_thread(self._group_left, who, row)
        if left is None and (failed or len(each) < len(row.items or [])):
            return Applied(not failed, result, reopen=True)
        if left:
            return Applied(not failed or bool(done["approve"] or done["reject"]),
                           f"{result} {_dream_noun(row.batch.rsplit(':', 1)[-1], left)} still wait.",
                           reopen=True)
        return Applied(not failed, result)


def _models_decision():
    from ..models import Decision

    return Decision


class NightlySource(Source):
    """The nightly feature run's one question a night (`rouh/nightly_feature.py`).

    Petar, 6 October 2026: three answers. Accept marks it accepted. Reject and undo turns
    the feature's switch off at once, then starts a run that reverts the code, deploys, and
    cancels every trial, subscription and account the night made, from services.md. Other
    is his own words, which the next night's run is given first.
    """

    kind = "nightly"
    label = "Nightly feature"
    tag = "Gene"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.keep_back("The night's feature is already live and stays on unless ‹he› "
                              "turns it off; nothing waits on ‹his› answer.",
                              "The feature stays on, as Rouh recommends.")
    text_acts = True

    def collect(self, who) -> list[Ask] | None:
        from .. import nightly_feature

        if not _owner(who):
            return []
        try:
            asked = nightly_feature.unanswered(who)
        except Exception:
            log.exception("decisions: the nightly feature run's nights could not be read")
            return None
        folder = nightly_feature.task_folder()
        out = []
        for r in asked:
            # A night whose genes Mutations keeps is asked there, in Mutations' one
            # line (`GeneSource`), not here as well (Petar, 13 October 2026, task 94 step 94-08).
            if _in_mutations(who, r.number):
                continue
            prepared = [{"label": f"Screenshot {i + 1}", "href": f"/workspace/{p}"}
                        for i, p in enumerate(r.screenshots or [])]
            if r.report:
                prepared.insert(0, {"label": "What was built, with screenshots",
                                    "href": f"/workspace/{r.report}"})
            if r.try_it:
                prepared.insert(0, {"label": "Try this", "text": r.try_it})
            if r.run_id:
                prepared.append({"label": f"The night's run, {r.run_id}", "href": f"/run/{r.run_id}"})
            out.append(Ask(
                source_id=str(r.number), key=decisions.key_of("nightly", r.number),
                title=f"Nightly feature, night {r.number}: {r.feature}",
                question=(r.built or r.feature)[:1600],
                why=(f"What it saves you: {r.saves}" if r.saves else ""),
                then=("Accept keeps it. Reject and undo turns it off at once"
                      + (f" (switch {r.switch})" if r.switch else "")
                      + ", reverts the code, deploys, and cancels everything it signed up for. "
                      "Something else is your own words, which tonight's run reads first."),
                link=f"/task/{folder}" if folder else "",
                context="Nightly Rouh feature run", project="Rouh", batch="nightly",
                options=[{"id": "accept", "label": "Accept",
                          "detail": "Keep the feature, and mark it accepted."},
                         {"id": "reject", "label": "Reject and undo", "go": True,
                          "detail": "Switch it off now, revert the code, redeploy, and cancel "
                                    "every trial, subscription and account it made."}],
                allow_other=True, answer_type="choice", urgency="soon",
                risk="reversible", prepared=prepared, asked_at=r.asked_at,
                history=[{"at": r.started_at, "kind": "raised",
                          "detail": f"Built by night {r.number}'s run {r.run_id}."}],
                yes_does=f"Accept keeps {r.feature.rstrip('.')} in your Rouh, as it is now.",
                wait_cost="Nothing waits on it: the feature stays on as it is."))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import nightly_feature

        r = nightly_feature.night(who, row.source_id)
        if r is None:
            return Settled(decisions.WITHDRAWN, result="The night is gone.")
        if r.verdict:
            return Settled(decisions.APPLIED, said=r.verdict, result=f"Answered: {r.verdict}.")
        if _in_mutations(who, r.number):
            return Settled(decisions.WITHDRAWN,
                           result="Moved to Mutations (Changes), in Evolution: its gene waits in To review, "
                                  "with Keep, Reject (which takes its code out, as Reject and undo "
                                  "did), Decide later and Mutate. Answering it there answers the night.")
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import nightly_feature

        answer = row.answer or {}
        choice = (answer.get("choice") or [""])[0]
        words = str(answer.get("text") or "").strip()
        r = await asyncio.to_thread(nightly_feature.night, who, row.source_id)
        if r is None:
            return Applied(False, "That night is gone.")
        if choice == "accept":
            await asyncio.to_thread(nightly_feature.decide, who, r, "accepted", words)
            return Applied(True, f"Accepted: “{r.feature}” stays.")
        if choice == "reject":
            try:
                said = await nightly_feature.undo(who, r)
            except Exception as exc:  # noqa: BLE001 - answered again once it can start
                log.exception("the nightly feature run's undo could not be started")
                return Applied(False, ("Its switch is off, but " if r.switch else "")
                               + f"the run that undoes it could not be started: {exc}")
            await asyncio.to_thread(nightly_feature.decide, who, r, "rejected", words)
            return Applied(True, said)
        if words:
            await asyncio.to_thread(nightly_feature.decide, who, r, "other", words)
            return Applied(True, "Kept for tonight's run, which reads your words first.")
        return Applied(False, "Accept, Reject and undo, or your own words.")


def _in_mutations(who, number) -> bool:
    from .. import evolution

    try:
        return evolution.night_in_mutations(who, number)
    except Exception:
        log.exception("decisions: whether night %s is in Mutations could not be read", number)
        return False


class GeneSource(Source):
    """Mutations (`rouh/evolution.py`): every gene the nightly run built that waits on the
    person's answer, each a decision of its own that opens that gene's own page in Mutations.

    Petar, 13 October 2026, task 94 step 94-08, had them as one line for the night, "10 genes
    to review", and on 15 October (fr_fa2525969751) that line answered them too, all at once or
    one by one. Petar, 18 October 2026: "Every gene from the nightly run that waits on Petar is
    its own decision line, never one batch line", each linking to the gene's own page, where
    Keep, Reject, Decide later and Mutate are answered with everything there is to know. So the
    line is the gene: its name, one sentence on what it does for him, what Keep would do, and
    its number to say. Answering it on its page closes the line at once (`evolution._poke`), as
    answered there (`settled`).

    Since 18 October 2026 no gene waits on him (`evolution.waiting`): it is on, on trial, the
    moment it is built, so this makes no line, and only closes the ones left from before. Rouh's
    tool can still answer Keep on one (`apply`), as the gene's page would."""

    kind = "genes"
    label = "Mutations"
    tag = "Gene"
    own_page = True

    @staticmethod
    def source_of(g) -> str:
        return f"g{g.id}"

    def gate(self, who, ask):
        """A gene waiting on him is his to keep or reject: it changes his Rouh, and stays off
        (or as it is) until he answers. Petar asked the same day the gate shipped that each be
        a line of its own in Decisions (18 October 2026, "Every gene from the nightly run that
        waits on Petar is its own decision line"), so it is let through."""
        from .. import decision_gate as gate

        return gate.let_through("A gene the nightly run built changes ‹his› Rouh only if ‹he› "
                                "keeps it, and ‹owner› asked for each to be a line in Decisions.")

    def collect(self, who) -> list[Ask] | None:
        """None waits on him since 18 October 2026: every gene is on, on trial, the moment it is
        built, and its trial decides by itself (Petar: "run automatically without my inputs").
        An open line from before is closed by `settled`."""
        return []

    def settled(self, who, row) -> Settled | None:
        """Answered on the gene's page: what became of it, said as his answer there."""
        from .. import evolution

        if not row.source_id.startswith("g"):
            return Settled(decisions.WITHDRAWN, result="Each gene is its own decision now.")
        g = evolution._gene(who, row.source_id[1:])
        if g is None:
            return Settled(decisions.WITHDRAWN, result="The gene is not in Mutations (Changes) any more.")
        said = evolution.STATE_NAMES.get(g.state, g.state)
        if g.state == "trial":
            # Since 18 October 2026 nothing about a gene waits on him: it is on, on trial.
            return Settled(decisions.WITHDRAWN, result=f"{g.name} is on, on trial; its trial "
                                                       "decides by itself.")
        if g.state in evolution.REVIEW and g.state != "later":
            return Settled(decisions.WITHDRAWN, result=f"{g.name}: {said}.")
        return Settled(decisions.APPLIED, said=said, channel="Mutations",
                       result=f"Answered on its page in Mutations: {said}.")

    async def apply(self, who, row, channel: str) -> Applied:
        """Keep or Decide later, as the gene's page would answer it. Reject, which asks why,
        and Mutate are answered on its page."""
        import asyncio

        from .. import evolution

        picked = ((row.answer or {}).get("choice") or [""])[0]
        if picked != "keep":
            return Applied(False, "Keep; the rest is answered on the gene's page.")
        try:
            got = await asyncio.to_thread(evolution.answer, who, row.source_id.lstrip("g"), picked,
                                          channel="decisions")
        except evolution.Refused as exc:
            return Applied(False, str(exc))
        return Applied(True, str((got or {}).get("said") or
                                 "Passed: you kept it."))
