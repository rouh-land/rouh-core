"""**offline**: something done offline that could not simply be carried out (`rouh/offline.py`)."""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _yes_from, log


class OfflineSource(Source):
    """Something done offline that could not simply be carried out when it came back (`rouh/offline.py`).

    Petar, 12 October 2026 (card 1457): "If what an action acted on has changed since (a newer
    email in the thread, a decision already answered, a page edited by a job), the action is not
    carried out but becomes a decision in the decisions list, showing both versions." So a page
    edited here and offline in the same lines, an answer to a question that was answered or asked
    differently meanwhile, a reply to a thread with a newer email in it, and a send or an answer
    that needs a confirmation it was not given, each wait here with both sides until he says.
    """

    kind = "offline"
    label = "Offline"
    tag = "Offline"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("Something ‹he› did ‹himself› offline could not be carried out as "
                                "it was, and both sides are ‹his›.")
    notifies = False

    def collect(self, who) -> list[Ask] | None:
        from .. import offline

        try:
            rows = offline.asking(who)
        except Exception:
            log.exception("decisions: the offline outbox could not be read")
            return None
        out = []
        for r in rows:
            q = offline.question_of(r, who)
            out.append(Ask(
                source_id=r.action_id, key=decisions.key_of("offline", r.action_id, r.status),
                title=q["title"], question=q["question"], why=q.get("why", ""),
                then="Whatever you choose is carried out once, and both devices show it.",
                link="/offline", context=f"Offline · {r.device_name or r.device_kind or 'a device'}",
                project="Rouh", batch="offline", options=q["options"],
                recommended=q.get("recommended", ""), recommended_why=q.get("recommended_why", ""),
                allow_other=False, answer_type="choice", urgency=q.get("urgency", "today"),
                risk=q.get("risk", "reversible"), risk_note=q.get("risk_note", ""),
                prepared=q.get("prepared", []), asked_at=r.received_at,
                history=[{"at": r.made_at, "kind": "raised",
                          "detail": f"Done offline on {r.device_name or r.device_kind or 'a device'}."}],
                yes_does=_yes_from(q["options"], q.get("recommended", "") or
                                   next((o.get("id") for o in q["options"] if o.get("detail")), ""),
                                   note=q.get("risk_note", "")),
                wait_cost=("What you did offline on "
                           + (r.device_name or r.device_kind or "a device")
                           + " is held until you answer."),
                blocks=True))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import offline

        r = offline.one(who, row.source_id)
        if r is None:
            return Settled(decisions.WITHDRAWN, result="It is not in the outbox any more.")
        if r.status in ("done", "dropped"):
            return Settled(decisions.APPLIED, said=r.result, channel="offline", result=r.result)
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        from .. import offline

        pick = ((row.answer or {}).get("choice") or [""])[0]
        ok, said = await offline.resolve(who, row.source_id, pick)
        return Applied(ok, said)
