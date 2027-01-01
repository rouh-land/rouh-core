"""What the heartbeat asks the owner, and how that is answered.

`HeartbeatAsks` is one of the parts `Heartbeat` (`heartbeat.py`) is made of: a beat putting one thing it may not
do by itself in the approval queue (`ask`), the owner's yes or no, on which exactly the queued action runs or
nothing does (`answer`), the waiting mail a rule now lets go by itself (`settle_by_rule`), and deleting what waits.
The queue's rows are read and written in `heartbeat_rows.py`.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable

from . import owner, quests
from .heartbeat_policy import BEAT, CONTROL, OWN, _mail_refusal
from .heartbeat_rows import (
    RULE_STATE, _models, _name_of, _numbers_of, _whose, delete_approvals, queue, was_deleted)

log = logging.getLogger("rouh.heartbeat")


class HeartbeatAsks:
    """The approval queue: what a beat asks, and what each answer does."""

    async def ask(self, *, tool: str, args, what: str, to_whom: str, why: str, cost: str,
                  blocking: bool, known: Callable[[str], bool], duty: str = "") -> str:
        beat = BEAT.get()
        if beat is None:
            return "heartbeat_ask is only for a beat."
        tool = str(tool or "").strip()
        if tool and not known(tool):
            return f"There is no tool called {tool}. Leave tool out for a decision with nothing to run."
        if tool in OWN or tool in CONTROL:
            return "That is the heartbeat's own tool, and is not queued."
        if args is not None and not isinstance(args, dict):
            return "args is an object: exactly the arguments the tool will be called with."
        missing = [k for k, v in (("what", what), ("why", why), ("cost", cost)) if not str(v or "").strip()]
        if missing:
            return "Say " + ", ".join(missing) + ": ‹owner› is told exactly that."
        from . import mail_sends

        sends, judged = mail_sends.as_send(tool, args or {})
        if sends == "send_mail" and not await asyncio.to_thread(
                _mail_refusal, (beat.user_id, beat.org_id), beat.work_id, judged):
            return ("Not queued: this mail needs nobody's yes. It goes from Rouh's own inbox to "
                    "the people you work with on this quest, about it, so send it yourself with "
                    f"{tool} now, exactly as you would have queued it, keeping to the quest's "
                    "own rules on when and how often.")
        duty = str(duty or "").strip()
        ident = await asyncio.to_thread(
            queue, beat, (beat.user_id, beat.org_id), tool=tool, args=args or {},
            what=str(what).strip(), to_whom=str(to_whom or "").strip(), why=str(why).strip(),
            cost=str(cost).strip(), blocking=bool(blocking), duty=duty)
        await self._changed()
        number = (await asyncio.to_thread(_numbers_of, beat.user_id, beat.org_id,
                                          [ident])).get(str(ident))
        queued = f"Queued as Decision {number}" if number else "Queued"
        if beat.work_id is not None and not tool:
            from . import delegation

            decides = await asyncio.to_thread(delegation.work_line, beat.user_id, beat.org_id,
                                              quest_id=str(beat.work_id))
            if decides:
                return (f"{queued}, for the person who decides for this quest, who is "
                        "emailed it with its decision's number. Do not tell ‹owner›'s phone for it; the next "
                        "beat hears the answer.")
        return (f"{queued}. Nothing runs until ‹owner› says yes; on a yes exactly this "
                "runs and nothing else, and the next beat hears the answer. If ‹he› should know "
                + (f"now, end with heartbeat_end how \"telegram\" reason \"needs_yes\" approvals [{number}]."
                   if number else "now, end with heartbeat_end how \"telegram\" reason \"needs_yes\"."))

    async def answer(self, who, approval_id, yes: bool, *, on: str, words: str = "") -> str:
        """The owner's yes or no to one entry of the queue. On a yes exactly the queued action runs.

        An entry a background job queued through Rouh's gateway (`job_gateway.DUTY`) is the job's,
        not a beat's: the jobs that asked are told the answer, with `words` if the owner gave any,
        and no beat is woken for it (`job_gateway.answered`)."""
        m = _models()
        try:
            ident = int(str(approval_id).strip().lstrip("#"))
        except (TypeError, ValueError):
            return "Which one? Give its number."
        row = await asyncio.to_thread(
            lambda: m.HeartbeatApproval.objects.filter(**_whose(who), id=ident).first())
        if row is None:
            if await asyncio.to_thread(was_deleted, who, ident):
                return f"Approval #{ident} no longer exists: it was deleted. Nothing was done."
            return f"There is no heartbeat approval #{ident}."
        name = await asyncio.to_thread(_name_of, row)
        if row.state != "waiting":
            return f"{name} was already answered: {row.state}."
        now = time.time()
        won = await asyncio.to_thread(
            lambda: m.HeartbeatApproval.objects.filter(id=row.id, state="waiting").update(
                state="yes" if yes else "no", answered_on=on, answered_at=now))
        if not won:
            if await asyncio.to_thread(was_deleted, who, ident):
                return f"Approval #{ident} no longer exists: it was deleted. Nothing was done."
            return f"{name} was already answered."
        result, state = "", "yes" if yes else "no"
        if yes and row.tool:
            if self.call_tool is None:
                result, state = "Nothing here can run it.", "failed"
            else:
                chat = ""
                work = (await asyncio.to_thread(quests.get, who, row.work_id)
                        if row.work_id is not None else None)
                if work is not None:
                    chat = work.chat_id
                # A job's call keeps its undo steps, for What Rouh did when the switch to
                # Unrestricted let it through (`unrestricted.ran_released`).
                from . import unrestricted

                steps: list = []
                kept = (unrestricted.UNDO.set(steps) if str(row.duty or "").startswith("job:")
                        else None)
                try:
                    result = str(await self.call_tool(who, row.tool, dict(row.args or {}), chat))
                except Exception as exc:  # noqa: BLE001 - written on the entry
                    log.exception("approved heartbeat action #%s failed", ident)
                    result, state = f"It failed: {type(exc).__name__}: {exc}", "failed"
                finally:
                    if kept is not None:
                        unrestricted.UNDO.reset(kept)
                if kept is not None:
                    await asyncio.to_thread(unrestricted.ran_released, row, state=state,
                                            result=result, steps=steps)
            await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id).update(
                    state=state, result=result[:4000]))
        from . import job_gateway

        if job_gateway.is_jobs(row):
            await job_gateway.answered(row, state, result, words)
        else:
            said = {"yes": "yes", "no": "no", "failed": "yes, and it failed"}[state]
            # Kept with the beat's events, so the name is written in, not a mark.
            await self.event("answer", owner.say(f"‹owner› answered {name} ({row.what[:200]}): "
                                                 f"{said}." + (f" It answered: "
                                                               f"{' '.join(result.split())[:300]}"
                                                               if result else ""),
                                                 str(row.user_id)),
                             approval=ident, work_id=row.work_id)
        await self._changed()
        hears = "the job that asked is told" if job_gateway.is_jobs(row) else "the heartbeat will hear it"
        if not yes:
            return f"{name}: no. Nothing was done, and {hears}."
        if state == "failed":
            return f"{name}: yes, but it could not run: {result[:300]}"
        return (f"{name}: yes. " + (f"It ran, and answered: {' '.join(result.split())[:300]}"
                                      if row.tool else f"Nothing runs; {hears}."))

    async def settle_by_rule(self, who) -> list[int]:
        """Run, once, each waiting approval a beat on its quest may now do by itself, and say so
        on it as the rule's and never as ‹owner›'s yes (state "rule", `RULE_STATE`).

        A mail queued before a beat could write to the people it works with on a quest
        (`_mail_refusal`) waits for no answer: it goes exactly as queued, from Rouh's own
        inbox. A quest paused, or a mail its gate would still refuse, is left waiting."""
        if self.call_tool is None:
            return []
        from . import mail_sends

        m = _models()
        # bounded: one person's emails still waiting for their yes, a handful
        rows = await asyncio.to_thread(lambda: list(m.HeartbeatApproval.objects.filter(
            **_whose(who), state="waiting", tool__in=("send_mail", "rouh_mail"), work_id__isnull=False)
            .order_by("id")))
        done = []
        for row in rows:
            work = await asyncio.to_thread(quests.get, who, row.work_id)
            if work is None or getattr(work, "state", "on") != "on":
                continue
            sends, judged = mail_sends.as_send(row.tool, dict(row.args or {}))
            if sends != "send_mail" or await asyncio.to_thread(
                    _mail_refusal, (str(who.user_id), str(who.org_id)), row.work_id, judged):
                continue
            won = await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id, state="waiting").update(
                    state=RULE_STATE, answered_on="rule", answered_at=time.time()))
            if not won:
                continue
            ok = True
            try:
                result = str(await self.call_tool(who, row.tool, dict(row.args or {}),
                                                  work.chat_id))
            except Exception as exc:  # noqa: BLE001 - written on the entry, never tried again
                log.exception("heartbeat approval #%s, allowed by the rule, failed", row.id)
                result, ok = f"It failed: {type(exc).__name__}: {exc}", False
            await asyncio.to_thread(
                lambda: m.HeartbeatApproval.objects.filter(id=row.id).update(result=result[:4000]))
            log.info("heartbeat approval #%s ran by the rule (%s): %s", row.id,
                     "ok" if ok else "failed", " ".join(result.split())[:200])
            name = await asyncio.to_thread(_name_of, row)
            await self.event("answer", f"{name} ({row.what[:200]}) needed nobody's yes: it is "
                             "mail from Rouh's own inbox to the people you work with on this "
                             "quest, about it, so it "
                             + ("went exactly as queued." if ok else
                                "was tried exactly as queued, and failed.")
                             + (f" It answered: {' '.join(result.split())[:300]}" if result
                                else ""), approval=row.id, work_id=row.work_id)
            done.append(row.id)
        if done:
            await self._changed()
        return done

    async def delete_approvals(self, who, ids) -> str:
        """Delete waiting approvals for good (`delete_approvals`), and tell the open pages."""
        said = await asyncio.to_thread(delete_approvals, who, ids)
        await self._changed()
        return said
