"""**memory_reads**: whether memory reads on the owner's plan or on their paid key (`rouh/synapse/reads_road.py`)."""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _owner, log


class MemoryReadsSource(Source):
    """Asked once, of an owner whose Rouh has both a plan signed in and a paid key (Petar, 28 December 2026: "great
    idea asking the user to make a decision"), with about what a day costs and what Rouh recommends. Until it is
    answered nothing changes and nothing is spent. The same choice is on the Models page, and made there it closes
    this one; dismissing it keeps the plan."""

    kind = "memory_reads"
    label = "Memory"
    tag = "Memory"
    can_dismiss = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("Reading memory on a paid key spends ‹his› money every day, so it is ‹his› to choose.")

    def collect(self, who) -> list[Ask] | None:
        from ..synapse import reads_road as road

        if not _owner(who):
            return None
        org = str(who.org_id or "")
        try:
            if road.state(org).get("on") or not road.key_model(org) or not road.has_plan(org):
                return []
            each, usd = road.a_day(org), road.about_a_day(org)
            if not each:
                return []
            shown = road.shown(org)
        except Exception:
            log.exception("decisions: where memory reads could not be read")
            return None
        key = each > road.room_on_plans(org)
        cost = f"about ${max(usd, 0.01):.2f} a day"
        return [Ask(
            source_id="memory", key=decisions.key_of("memory_reads", org),
            title="Should memory read on your plan or on your paid key?",
            question=f"Memory makes about {each:,} readings a day. They can run on your Claude or ChatGPT plan at no "
                     f"extra cost, or on your paid key at {cost}.",
            why="You have both, and only you can say whether it may cost you money.",
            then="Memory's new readings go where you say from then on. You can change it on the Models page.",
            link="/anatomy/behaviour/models", context="Memory", project="Rouh", batch="memory_reads",
            options=[{"id": road.PLAN, "label": "My plan",
                      "detail": "No extra cost. It uses some of your plan, and waits when the plan is busy."},
                     {"id": road.KEY, "label": "My paid key",
                      "detail": f"{cost[0].upper()}{cost[1:]} with {shown['model']}, never above ${road.LIMIT:.0f} a "
                                "day. Your plan stays free for your own work.", "go": True}],
            recommended=road.KEY if key else road.PLAN,
            recommended_why=(f"Memory makes about {each:,} readings a day, more than your plan has room for, so some "
                             "would wait."
                             if key else "Your plan has room for that many, and it costs nothing."),
            allow_other=False, answer_type="choice", urgency="whenever",
            risk="money", risk_note=f"Your paid key costs {cost}, never above ${road.LIMIT:.0f} a day.",
            yes_does=f"On your paid key memory costs {cost}, never above ${road.LIMIT:.0f}. On your plan it costs "
                     "nothing extra.",
            wait_cost="Nothing: memory keeps reading on your plan.")]

    def settled(self, who, row) -> Settled | None:
        from ..synapse import reads_road as road

        on = road.state(str(who.org_id or "")).get("on")
        if not on:
            return Settled(decisions.WITHDRAWN, result="There is only one way for memory to read here now.")
        said = "My paid key" if on == road.KEY else "My plan"
        return Settled(decisions.APPLIED, said=said, channel="Models", result=f"Chosen on the Models page: {said}.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from ..synapse import reads_road as road

        picked = ((row.answer or {}).get("choice") or [""])[0]
        try:
            await asyncio.to_thread(road.put, str(who.org_id or ""), picked, by=str(who.user_id))
        except road.Refused as exc:
            return Applied(False, str(exc))
        return Applied(True, f"Memory reads on your paid key now, up to ${road.LIMIT:.0f} a day."
                       if picked == road.KEY else "Memory reads on your plan, at no extra cost.")

    def dismiss(self, who, row) -> str:
        from ..synapse import reads_road as road

        road.put(str(who.org_id or ""), road.PLAN, by=str(who.user_id))
        return "Memory stays on your plan."
