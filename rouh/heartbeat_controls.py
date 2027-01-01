"""The owner's controls of the heartbeat: pause, resume, Beat now, its settings, and how it stands.

`HeartbeatControls` is one of the parts `Heartbeat` (`heartbeat.py`) is made of. The Heartbeat page, the
`heartbeat` tool and Telegram all come here; what the owner writes on Telegram is read in code (`phone_words`),
the "yes 351" to something waiting included. The settings themselves are checked in `heartbeat_settings.py`.
"""
from __future__ import annotations

import asyncio
import re
from decimal import Decimal, InvalidOperation

from . import owner
from .heartbeat_page import view
from .heartbeat_rows import _dollars, _save, answer_as_decision, decision_holding, ensure, is_off
from .heartbeat_settings import _int_of, config_of, config_patch


class HeartbeatControls:
    """What the owner does with the heartbeat itself, from its page, in a chat or on Telegram."""

    # --- the owner's controls -------------------------------------------------------------

    async def pause(self, who) -> str:
        row = await asyncio.to_thread(ensure, who)
        await asyncio.to_thread(_save, row, state="paused")
        await self._changed()
        if await asyncio.to_thread(is_off, who):
            return ("The heartbeat is paused. It is also off on this Rouh, so nothing beats by "
                    "itself either way.")
        return "The heartbeat is paused. Nothing beats until it is resumed."

    async def resume(self, who) -> str:
        row = await asyncio.to_thread(ensure, who)
        await asyncio.to_thread(_save, row, state="on")
        self.retry_at = 0.0
        self.poke()
        await self._changed()
        if await asyncio.to_thread(is_off, who):
            return ("The pause is lifted, but the heartbeat is off on this Rouh, so nothing beats "
                    "by itself until it is turned on in Heartbeat (Background checks), Settings.")
        return (f"The heartbeat is on again, every {row.interval_minutes} minutes in working "
                "hours, with events in between.")

    def setting_changed(self) -> None:
        """Its On / Off was changed (`lean`): the loop looks again now rather than in ten minutes."""
        self.retry_at = 0.0
        self.poke()

    async def now(self, who) -> str:
        await asyncio.to_thread(ensure, who)
        self.asked_now = True
        self.poke()
        return ("A beat on the heartbeat's duties is starting now, as a background job of its "
                "own; it is on the orb and on the Beats page.")

    async def settings(self, who, changes: dict) -> str:
        """Change any of its settings: interval_minutes, daily_cap, and the parts of `config`."""
        row = await asyncio.to_thread(ensure, who)
        changes = changes if isinstance(changes, dict) else {}
        fields, said = {}, []
        if changes.get("interval_minutes") not in (None, ""):
            minutes = _int_of(changes["interval_minutes"], "The interval in minutes", 5, 24 * 60)
            fields["interval_minutes"] = minutes
            said.append(f"every {minutes} minutes")
        if changes.get("daily_cap") not in (None, ""):
            try:
                cap = Decimal(str(changes["daily_cap"]).strip().lstrip("$")).quantize(Decimal("0.01"))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError("daily_cap is a number of dollars, such as 3.") from None
            if not Decimal("0") <= cap <= Decimal("100"):
                raise ValueError("The daily cap is between 0 and 100 dollars.")
            fields["daily_cap"] = cap
            said.append(f"a daily cap of {_dollars(cap)}")
        parts = {k: changes[k] for k in ("hours", "wakes", "flood", "skip", "messages",
                                         "duties", "extra") if k in changes}
        if parts:
            # Kept with the owner's name written in: a duty starts as `DUTIES` says it, with marks.
            fields["config"] = owner.say_all(config_patch(config_of(row), parts), str(row.user_id))
            said += [{"hours": "its hours", "wakes": "what wakes it", "flood": "its flood guard",
                      "skip": "its skips", "messages": "its messaging limits",
                      "duties": "its duties", "extra": "your own words"}[k] for k in parts]
        if not fields:
            raise ValueError("Say what to change: interval_minutes, daily_cap, hours, wakes, "
                             "flood, skip, messages, duties or extra.")
        await asyncio.to_thread(_save, row, **fields)
        self.retry_at = 0.0
        self.poke()
        await self._changed()
        return "Saved: " + (", ".join(said[:-1]) + " and " + said[-1] if len(said) > 1
                            else said[0]) + "."

    async def phone_words(self, who, text: str) -> str | None:
        """What the owner wrote on Telegram, when it is for the heartbeat: the reply to send, else None.

        "Pause the heartbeat", "resume the heartbeat", and "yes 351" / "no 351" for the queue,
        by the decision's number.
        Done here, in code, and not left to a turn's reading of it.
        """
        words = " ".join(str(text or "").split()).strip()
        if not words or len(words) > 120:
            return None
        low = words.lower().rstrip(".!")
        # "yes 42", "yes #42", "yes decision 42": the approval's decision, by its number
        # (`decision_numbers`), the only number he is shown. Until 29 October 2026 a bare
        # number here was the queue's own id, so "yes 16" meant Decision 351.
        found = re.fullmatch(r"(yes|no|y|n)[\s,:#]+(.+?)(?:[\s,]+(confirm(?:ed)?))?", low)
        if found:
            from . import decisions

            ident = await asyncio.to_thread(decisions.source_of_ref, who, found.group(2),
                                            "approval")
            row = (await asyncio.to_thread(decision_holding, who, ident)
                   if ident is not None else None)
            if row is not None:
                # Through `decisions.answer`, as a press on its page or its own buttons is
                # (191-02 package 1.4): a risk named and confirmed, then its undo window.
                yes = found.group(1).startswith("y")
                got = await answer_as_decision(
                    who, row, yes, channel="telegram",
                    confirm=row.risk if found.group(3) else "")
                if got["confirm"]:
                    return (got["said"] + f" To confirm that, write: yes {row.number} confirm. "
                            "Or answer it on its page.")
                return got["said"]
        if "heartbeat" not in low:
            return None
        if re.search(r"\b(pause|stop|hold|halt|turn off|switch off)\b", low):
            return await self.pause(who)
        if re.search(r"\b(resume|restart|unpause|turn on|switch on|start)\b", low):
            return await self.resume(who)
        return None

    async def status(self, who) -> str:
        v = await asyncio.to_thread(view, who)
        s, c = v["state"], v["config"]
        on = [d["text"] for d in c["duties"] if d.get("on")]
        lines = [f"Heartbeat: {'off on this Rouh' if s['off'] else 'paused' if s['paused'] else 'on'}, every {s['interval_minutes']} "
                 f"minutes between {c['hours']['work_from']} and {c['hours']['work_to']}"
                 + (f", silent {c['hours']['quiet_from']}-{c['hours']['quiet_to']}"
                    if c["hours"]["quiet_on"] else "")
                 + f"; daily cap {s['daily_cap']} across every beat (spent today "
                   f"{s['spent_today']}).",
                 *([s["capped"]] if s.get("capped") and not s["paused"] and not s["off"] else []),
                 *([s["setting"]["off_means"]] if s["off"] else []),
                 f"Duties on ({len(on)}): " + ("; ".join(t[:80] for t in on) or "none") + "."]
        if s["last_full"]:
            lines.append(f"Last full beat: {s['last_full']}.")
        if s["next"]:
            lines.append(f"Next look: {s['next']}.")
        waiting_now = [a for a in v["approvals"] if a["state"] == "waiting"]
        if waiting_now:
            lines.append("Waiting for your yes: " + "; ".join(a["line"] for a in waiting_now[:5]))
        last = next((b for b in v["beats"] if b["status"] != "skipped"), None)
        if last:
            lines.append(f"Last beat ({last['raised']}): {last['outcome'] or last['status']}"
                         + (f", {last['said'][:200]}" if last["said"] else ""))
        if v["works"]:
            lines.append("Quests it carries:")
            lines += [f"- {w['line']}" for w in v["works"]]
        else:
            lines.append("It carries no quests.")
        return "\n".join(lines)
