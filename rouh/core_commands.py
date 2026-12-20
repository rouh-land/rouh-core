"""A job asks Rouh's core to run one management command from a short allowlist.

Petar, 11 November 2026: "I am not supposed to run manually commands." A job works in the worker
container, which never reaches the live database and holds no password for it (`CONTAINERS.md`,
walls.worker-no-database), so a ``manage.py`` command that needs the database could only be typed
by a person, in a shell of the core. This is the narrow way round that: the job gateway's
``core_command`` tool (`rouh/job_gateway.py`), which names one command from `COMMANDS` and
nothing else. There is no shell, no argument of the job's is passed to a command, and no
credential leaves the core.

- **Read** commands (`job_policy.CORE_READS`) run in the core at once, in a thread, within
  `SECONDS`, and their output is the answer.
- **Maintenance** commands (`job_policy.CORE_MAINTENANCE`) are ones the owner has already agreed
  to. They are started in the core's background and the answer says they started; their
  progress is read with the matching read command. The first is the scrub of private reasoning
  out of the model request log (`rouh/reasoning_scrub.py`), agreed 11 November 2026.
- **Logged**: every call is a row of `job_requests` (kind ``command``, the command in ``tool``,
  what was said in ``answer``), which the job reads back with request_status and the owner sees
  on Metabolism, and a line in Rouh's log.

A job doing a trusted contact's work never has it (`job_policy.decide`). A command not in
`COMMANDS` is refused before anything runs.
"""
from __future__ import annotations

import asyncio
import io
import logging
import time

from . import job_policy as policy

log = logging.getLogger("rouh.core_commands")

#: How long a read command may take.
SECONDS = 60.0
#: The most of a command's output handed back.
MOST = 20_000

#: Every command a job may name: what it is, its class, and how it runs.
COMMANDS = {
    "table_sizes": {
        "what": "The database's size and its largest tables, with rows, table, TOAST and index "
                "sizes (manage.py table_sizes). Only reads.",
        "manage": ["table_sizes"],
    },
    "slow_pages": {
        "what": "The slowest pages and readings of the last week, from what really happened: what the person "
                "opened and waited a second or more for in the browser (ui.ready), and the server's code paths "
                "by how often they took a second or more, with their database time (manage.py slow_pages, "
                "rouh/request_times.py). Only reads.",
        "manage": ["slow_pages"],
    },
    "scrub_status": {
        "what": "How far the core's scrub of private reasoning out of llm_requests and llm_pieces "
                "has got: its phase, rows read and scrubbed, its resume point, the sizes before and "
                "after, and roughly how long is left (manage.py scrub_encrypted_reasoning --status). "
                "Only reads.",
        "manage": ["scrub_encrypted_reasoning", "--status"],
    },
    "code_release_status": {
        "what": "Rouh's releases on rouh.land: what is released, the next commit a release by hand "
                "would take, this Rouh's recorded starting version, and what update_rouh's check "
                "says here (manage.py code_release). Only reads.",
        "manage": ["code_release"],
        "release_maker": True,
    },
    "code_release_publish": {
        "what": "Publish the newest commit of rouh-core's main that passed master's Tests on main "
                "and comes after the release before it as Rouh's release on rouh.land, now, signed "
                "by this Rouh (manage.py code_release --publish --record-start). Only the Creator "
                "Rouh can. The owner agreed to it on 12 November 2026.",
        "manage": ["code_release", "--publish", "--record-start"],
        "release_maker": True,
    },
    "scrub_encrypted_reasoning": {
        "what": "Start the core's scrub of OpenAI encrypted_content and Anthropic thinking "
                "signatures and redacted_thinking out of the stored model log now, in small "
                "batches, carrying on from where it last got to, then ordinary VACUUM on both "
                "tables. Answers at once; read its progress with scrub_status. Nothing happens if "
                "it is running or done. The owner agreed to it on 11 November 2026.",
        "start": "reasoning_scrub",
        "release_maker": True,
    },
    "rule_tiers_status": {
        "what": "Where this Rouh's built-in rules are told: which tiered plan is applied and since when, and each "
                "moved rule's tools and topics (manage.py rule_tiers status). Only reads.",
        "manage": ["rule_tiers", "status"],
    },
    "rule_tiers_week": {
        "what": "The week since the built-in rules went into tiers against the week before, from the model log: "
                "the cached instructions' size, cache read and write tokens and cost per call and per chat message, "
                "cold and warm, and the messages flagged as touching a topic with none of its rules, by topic, with "
                "the newest flagged turns cut short (manage.py rule_tiers week). Only reads.",
        "manage": ["rule_tiers", "week"],
    },
    "rule_tiers_apply": {
        "what": "Move this Rouh's built-in rules into their three tiers (always, with their tool, with a message "
                "about them), keeping where each was so it can be taken back in one step (manage.py rule_tiers "
                "apply). This Rouh only, nothing published. The owner agreed to it on 25 November 2026 (task 182).",
        "manage": ["rule_tiers", "apply"],
        "release_maker": True,
    },
    "rule_tiers_revert": {
        "what": "Put every built-in rule the tiered plan moved back where it was told before, in one step "
                "(manage.py rule_tiers revert). The owner agreed to it on 25 November 2026 (task 182).",
        "manage": ["rule_tiers", "revert"],
        "release_maker": True,
    },
}
assert set(COMMANDS) == set(policy.CORE_READS) | set(policy.CORE_MAINTENANCE), \
    "core_commands.COMMANDS and job_policy's CORE_ lists must name the same commands"


def here() -> dict:
    """The commands this Rouh offers. Those marked ``release_maker`` (Rouh's releases on rouh.land,
    and the maintenance its owner agreed to on that Rouh, with the day) only on the Rouh that makes
    Rouh's releases: until 15 December 2026 every Rouh's jobs were offered them, with the Creator
    Rouh owner's consent in their words (185-07, items 3 and 7)."""
    from . import base_patches

    if base_patches.known_to_make_releases():
        return dict(COMMANDS)
    return {n: c for n, c in COMMANDS.items() if not c.get("release_maker")}


def tool_definition() -> dict:
    """The gateway's ``core_command`` tool, in MCP's shape."""
    offered = here()
    listed = "\n".join(f"- {name}: {c['what']}" for name, c in offered.items())
    return {
        "name": policy.CORE_COMMAND,
        "description": (
            "Have Rouh's core run one management command from a short allowlist, for what needs "
            "the live database, which a job cannot reach. No shell and no other command; each "
            "call is logged, and request_status lists this job's calls with what they said. "
            "The commands:\n" + listed),
        "inputSchema": {"type": "object", "properties": {
            "command": {"type": "string", "enum": list(offered),
                        "description": "One command from the list."},
            policy.WHY_ARG: {"type": "string", "description": (
                "Why the work needs it, in one plain sentence; it is logged with the call.")}},
            "required": ["command"], "additionalProperties": False}}


def _manage(argv: list[str]) -> str:
    """One management command in this process, its output as text. On a thread."""
    from django.core.management import call_command

    from . import dbwork

    out = io.StringIO()
    try:
        call_command(*argv, stdout=out, stderr=out)
    finally:
        dbwork.release()
    return out.getvalue()


async def run(command: str) -> tuple[str, str]:
    """(outcome, text): "ran", "started" or "failed", and what to hand the job."""
    spec = COMMANDS.get(command)
    if spec is not None and spec.get("release_maker"):
        from . import base_patches

        if not await asyncio.to_thread(base_patches.makes_releases):
            spec = None
    if spec is None:
        return "refused", (f"{command!r} is not a command the core runs for a job here. The commands: "
                           + ", ".join(here()) + ".")
    if spec.get("start") == "reasoning_scrub":
        from . import reasoning_scrub

        got = await asyncio.to_thread(reasoning_scrub.start)
        # A moment for a new run to write its first state, so the answer says where it is.
        for _ in range(20):
            if got != "started" or await asyncio.to_thread(reasoning_scrub.state):
                break
            await asyncio.sleep(0.25)
        said = {"started": "Started in the core now, on a background thread of its own.",
                "running": "It is already running in the core, so nothing new was started.",
                "done": "It has already finished, so nothing was started."}[got]
        text = said + "\n\n" + await asyncio.to_thread(reasoning_scrub.describe)
        return ("started" if got == "started" else "ran"), text
    try:
        text = await asyncio.wait_for(asyncio.to_thread(_manage, list(spec["manage"])), SECONDS)
    except asyncio.TimeoutError:
        return "failed", f"{command} did not finish within {SECONDS:.0f} seconds."
    except Exception as exc:  # noqa: BLE001 - said to the job
        log.exception("core command %s failed", command)
        return "failed", f"{command} failed: {type(exc).__name__}: {exc}"
    text = text.strip() or "(it printed nothing)"
    if len(text) > MOST:
        text = text[:MOST] + f"\n[... cut: {len(text) - MOST:,} more characters]"
    return "ran", text


async def call(scope, args: dict, why: str = "") -> dict:
    """The gateway's ``core_command``: run, logged as a row of `job_requests`, answered."""
    from . import job_gateway

    command = str((args or {}).get("command") or "").strip()
    began = time.time()
    outcome, text = await run(command)
    took = time.time() - began
    await asyncio.to_thread(job_gateway._row, scope, kind="command", tool=command[:100],
                            need=f"core_command {command}"[:300], why=why[:1000],
                            outcome=outcome, answer=text[:4000], settled_at=time.time())
    log.info("%s had the core run %s: %s in %.1f s", job_gateway._job_said(scope), command,
             outcome, took)
    return {"ok": outcome in ("ran", "started"), "text": text}


__all__ = ["COMMANDS", "call", "here", "run", "tool_definition"]
