"""**phone** and **computer_use**: what is done on the person's own devices, on a signed yes.

A write to their phone (`rouh/mobile_commands.py`), and a committing step in an app on their
Mac (`rouh/computer_use.py`).
"""
from __future__ import annotations

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source


class PhoneSource(Source):
    """A write to the person's phone - a calendar event, a reminder - waiting for their approval
    (`rouh/mobile_commands.py`, task 218, device commands). The question is exactly what will be
    written, line by line; it is pushed to the phone as an approval, and only an answer signed there
    with Face ID (channel "phone", `mobile.answer_decision`) sends the write, with that signature in
    it. An answer given on the computer is refused, and the question stays open for the phone."""

    kind = "phone"
    label = "Phone"
    tag = "Phone"
    notifies = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("Rouh writes to ‹his› phone only with ‹his› Face ID approval.")

    def collect(self, who) -> list[Ask] | None:
        from .. import mobile_commands as mc

        out = []
        for cmd in mc.approvals_waiting(who):
            title, question = mc.write_words(cmd["name"], cmd.get("args") or {}, str(cmd.get("platform") or ""))
            phone, ident = mc.phone_word(cmd.get("platform")), mc.id_words(cmd.get("platform"))
            what = "event" if cmd["name"] == "calendar.add" else "reminder"
            # Another device's write says what it does in its own words (the Mac's move, write and
            # Trash: `rouh/mac_companion.py`), from its catalog's "approval_words".
            own = (mc.COMMANDS.get(cmd["name"]) or {}).get("approval_words")
            w = own(cmd.get("args") or {}) if callable(own) else {}
            out.append(Ask(
                source_id=cmd["id"], key=decisions.key_of("phone", cmd["id"]), title=title,
                question=question, why=cmd.get("why") or w.get("why") or f"Rouh wants to add this {what} to your {phone}.",
                then=w.get("then") or f"Your {phone} adds this {what}, exactly as shown.", link="/devices",
                context=w.get("context") or "Phone", project="Rouh", batch="phone",
                options=[{"id": "yes", "label": "Approve", "detail": w.get("yes") or f"{ident[0].upper()}{ident[1:]} on your {phone} adds the {what}. Pressed here, it is sent there again.",
                          "go": True},
                         {"id": "no", "label": "Decline", "detail": w.get("no") or "Nothing is added."}],
                allow_other=False, answer_type="yes_no", urgency="today", kind="decision",
                due_at=float(cmd.get("expires_at") or 0) or None, risk="reversible", risk_note="",
                asked_at=float(cmd.get("created_at") or 0) or None,
                yes_does=w.get("yes_does") or f"Adds this {what} to your {phone}, after {ident} on the phone.",
                wait_cost=w.get("wait_cost") or "Nothing is added until you approve it on your phone.", blocks=False,
                # An event with no notes ended in "Notes: ", was kept as "Notes:", and the phone then refused what
                # the person had just approved with Face ID (26 December 2026).
                signed=True))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import mobile_commands as mc

        cmd = mc._get(row.source_id)
        if cmd is None or cmd.get("state") == mc.EXPIRED:
            return Settled(decisions.EXPIRED, result="The request ran out; nothing was added.")
        return Settled(decisions.WITHDRAWN, result=mc.STATE_WORDS.get(cmd.get("state"), ""))

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import mobile_commands as mc

        ok, said = await asyncio.to_thread(mc.carry_out_write, who, row.source_id, channel=channel,
                                           choice=(row.answer or {}).get("choice") or [])
        return Applied(ok, said)


class ComputerUseSource(Source):
    """A committing step of computer use (`rouh/computer_use.py`, task 219): send, save over, delete,
    pay or submit in a Mac app. Its question carries the step's fingerprint, so the Face ID or Touch ID
    signature on the answer covers exactly that step and its preview; the companion presses only with
    that signature (`computer_use.keep_signed`). A yes from a page is not signed: the run asks for it on
    the phone or the Mac instead."""

    kind = "computer_use"
    label = "Computer use"
    tag = "Computer use"
    # The run tells the phone (a Face ID approval) and the screen itself the moment it asks
    # (`computer_use.ask_commit`, `_commit`), so the desk does not tell them twice.
    notifies = True

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("Rouh is about to send, delete, pay, submit or save over in an app on "
                                "‹his› Mac, and only ‹he› approves that.")

    def collect(self, who) -> list[Ask] | None:
        from .. import computer_use as cu

        out = []
        for r in cu.open_commits(who.user_id, who.org_id or ""):
            out.append(Ask(
                source_id=r["id"], key=decisions.key_of("computer_use", r["id"]),
                title=r["title"], question=r["question"],
                why=f"Rouh is using {r['app_name']} on your Mac and this step commits.",
                then="Approve with Face ID or Touch ID and Rouh presses it once; decline and nothing is pressed.",
                context=f"Computer use · {r['app_name']}", project="Rouh", batch="computer_use",
                options=[{"id": "yes", "label": "Approve", "detail": "Rouh presses it once, now."},
                         {"id": "no", "label": "Decline", "detail": "Nothing is pressed; the run stops."}],
                allow_other=False, answer_type="choice", urgency="now", risk=r["risk"],
                risk_note=f"In {r['app_name']} on your Mac: {r['what']}",
                asked_at=r["asked"], yes_does=f"Presses “{r['ticket']['label']}” in {r['app_name']} once.",
                wait_cost=f"Rouh's run in {r['app_name']} waits until you answer.", blocks=True, kind="decision",
                tags=["Mac"]))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import computer_use as cu

        r = cu.commit_rec(row.source_id)
        if r is None:
            return Settled(decisions.WITHDRAWN, result="The run is over.")
        if r["status"] == "expired":
            return Settled(decisions.EXPIRED, result=r.get("said") or "No answer came in time; nothing was pressed.")
        if r["status"] in ("done", "failed"):
            return Settled(decisions.APPLIED, said=r.get("said", ""), result=r.get("said", ""))
        return None

    async def apply(self, who, row, channel: str) -> Applied:
        from asgiref.sync import sync_to_async

        return await sync_to_async(self._apply, thread_sensitive=True)(row)

    def _apply(self, row) -> Applied:
        from .. import computer_use as cu

        r = cu.commit_rec(row.source_id)
        if r is None:
            return Applied(False, "The run is over.")
        yes = "yes" in ((row.answer or {}).get("choice") or [])
        if r.get("signed"):
            return Applied(True, "Approved with Face ID or Touch ID." if yes else "Declined.")
        r["status"] = "declined" if not yes else "answered_unsigned"
        cu._put(cu.PREFIX + "commit:" + r["id"], r)
        if not yes:
            return Applied(True, "Declined: nothing is pressed.")
        return Applied(False, "A yes here is not signed. Approve it on your phone or Mac with Face ID or Touch ID.")
