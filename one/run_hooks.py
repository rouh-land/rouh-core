"""The hooks an agent sends from inside a run, and the answer each is given.

:class:`RunHooks` is one part of :class:`one.runs.Runs`. It checks a hook is really that run's,
decides a tool call on the program's first chance (PreToolUse) or its second (PermissionRequest),
asks the person when it must, writes down a call or a turn's end nobody told the program about, and
ends a turn: the run's work is landed, and what is waiting for the run is handed to it.

``Runs`` creates and owns every piece of state used here (``keys``, ``_decided``, ``_caught``,
``_context``), and supplies the other parts' operations (``_land``, ``_land_beside``, ``api_error``,
``_type_message``, ``_start_again``). The program's web address for hooks calls ``on_hook``.
"""
from __future__ import annotations

import json
import logging
import secrets
from typing import Any

from . import agents, rules
from .hookbodies import CLOSING_TEXT
from .views import ENDED

#: The runs' own log, whichever of their files a line is written from.
log = logging.getLogger("one.runs")

#: Claude Code's own questions on its screen that only a terminal can answer.
TERMINAL_QUESTIONS = frozenset({"permission_prompt", "elicitation_dialog", "agent_needs_input"})


class RunHooks:
    """The answering of a run's hooks, on the same instance as the rest of ``Runs``."""

    # -- the hooks -----------------------------------------------------------------------

    async def on_hook(self, run_id: str, key: str, kind: str, payload: dict[str, Any]) -> dict:
        """Take one hook from a run and give Claude Code its answer."""
        expected = self.keys.get(run_id or "", "")
        if not expected or not secrets.compare_digest(expected, key or ""):
            log.warning("a hook for run %r without its key was ignored", run_id)
            return {}
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED:
            return {}
        if run_id not in self._session_seen and payload.get("transcript_path"):
            self._session_seen.add(run_id)
            self._codex_resuming.discard(run_id)
            self.list.append("agent.session", run=run_id, by="run", body={
                "session_id": payload.get("session_id"),
                "transcript": payload.get("transcript_path")})
            if agents.engine_of(run.get("engine")) == "codex":
                self._watch_codex(run_id)
        if kind == "session_start":
            # A Codex run is told how it works here, because there is nowhere
            # earlier to tell it. A Claude Code run was told on its command
            # line and has nothing waiting.
            context = self._context.pop(run_id, "")
            if context:
                return agents.session_context(context)
            return {}
        if kind == "pre_tool_use":
            return await self._pre_tool(run, payload)
        if kind == "permission_request":
            return await self._permission_request(run, payload)
        if kind == "stop":
            return await self._turn_ended(run, payload)
        if kind == "stop_failure":
            # Claude Code's turn ended on an API error instead of a Stop.
            await self.api_error(run, payload)
            return {}
        if kind == "post_tool_use":
            given = self._note_if_missed(run_id, payload)
            if given:
                payload = {**payload, "tool_use_id": given}
        if (kind == "notification" and payload.get("notification_type") == "idle_prompt"
                and run["kind"] == "agent" and run["state"] in ("working", "saving")
                and not run.get("waiting_on")):
            # (A paused run sits at its prompt on purpose, waiting on what it
            # started, and its Stop hook was heard: that is not a lost one.)
            # Claude Code says it is waiting at its prompt, but the program never
            # heard its turn end: the Stop hook was lost, as one was on 14
            # September to a connection being closed. The turn is ended here
            # instead, a minute late, so its work still lands.
            #
            # Unless the turn did not end at all, but was cut off by an API
            # error, whose StopFailure hook was lost too (or came from a
            # Claude Code that does not send it): the transcript says so, and
            # then the turn is carried on rather than saved as finished. Run
            # 67bb6fe8, 28 November 2026, was caught here as a finished turn
            # and archived as succeeded with its work not done.
            cut = await self._cut_off(run)
            if cut is not None:
                self.list.append("hook.missed", run=run_id, body={
                    "hook": "StopFailure", "tool": "", "what": "an API error that ended a turn",
                    "caught": "Notification"})
                await self.api_error(run, {"error": cut["error"],
                                           "last_assistant_message": cut["message"]})
                return {}
            self.list.append("hook.missed", run=run_id, body={
                "hook": "Stop", "tool": "", "what": "the end of a turn", "caught": "Notification"})
            follow_up = await self._turn_ended(run, {"last_assistant_message": "",
                                                     "stop_hook_active": False})
            terminal = self.p.terminals.get(run_id)
            if (follow_up or {}).get("reason") and terminal is not None:
                # Not waited for here: Claude Code is waiting on this hook, and
                # takes nothing typed until it has its answer.
                self._spawn(self._type_message(run_id, terminal, follow_up["reason"],
                                               by="program", via="end of turn", sent=False))
            return {}
        found = agents.simple_entry(kind, payload)
        if found is None:
            return {}
        entry_kind, body = found
        first = kind == "prompt" and not run.get("last_prompt")
        self.list.append(entry_kind, run=run_id, by="run", body=body)
        if kind == "prompt":
            self._unheard.pop(run_id, None)
        if kind == "prompt" and run_id in self._typing:
            self._typing[run_id].set()
        if kind == "prompt" and run_id in self.takeovers:
            self.takeovers[run_id].prompts.append(body["text"][:500])
        if kind == "notification" and body.get("type") in TERMINAL_QUESTIONS:
            self.p.tell(run_id, f"{run['title']} is waiting for you in its terminal: "
                                f"{body.get('message') or 'it has a question'}",
                        reason="terminal-question")
        return self._with_its_brief(run) if first else {}

    def _with_its_brief(self, run: dict[str, Any]) -> dict:
        """What was said to a run before it began, handed to it with its first prompt.

        Such a message waited for the end of the run's turn, like one sent in the middle of its work.
        On 31 December 2026 run b5a1ead4 was told its goal two seconds before it began, was handed it
        an hour later, with its work finished and saved, and reported a second time because of it; two
        days before, a change to run 2b296be3's brief sat out the whole of the work it was meant to
        change. Claude Code reads the answer to this hook beside the prompt. Codex is not known to, so
        its messages wait as they did.
        """
        run_id = run["id"]
        if agents.engine_of(run.get("engine")) != "claude" or run_id in self.takeovers \
                or not self.pending.get(run_id):
            return {}
        text = "\n\n".join(self.pending.pop(run_id))
        self.list.append("message.sent", run=run_id, body={
            "text": agents.plain(text, 4000), "via": "with its brief"})
        return agents.prompt_context(text)

    async def _pre_tool(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        run_id = run["id"]
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        decision = rules.decide(tool, tool_input, cwd=run.get("cwd") or payload.get("cwd") or "/",
                                scratch=payload.get("scratchpad_dir"), home=self._home(run))
        body = agents.tool_body(payload)
        if self.s.access == "full":
            # Full access, the person's decision (D8): nothing is refused and
            # nobody is asked. The call is still written down, marked with
            # what the guarded rules would have done, so those stand out.
            if decision.rule != "ordinary":
                body["rule"] = decision.rule
            if decision.decision != "allow":
                body["guarded"] = decision.decision
            self._mark_decided(run_id, body.get("call"))
            self.list.append("tool.opened", run=run_id, by="run", body=body)
            return _pre_tool_answer("allow", "Allowed: this run has full access.")
        if decision.decision == "ask":
            # The reason is the question; the call itself goes beside it,
            # whole, so it can be read before it is allowed.
            answer = await self.p.questions.ask(
                run_id, text=f"{decision.why} Allow it?", tool=tool, what=body["what"],
                detail=_call_in_full(tool, tool_input), why=decision.why)
            if answer == "yes":
                decision = rules.Decision("allow", "person-said-yes", "The person allowed it.")
            elif answer == "no":
                decision = rules.Decision("deny", "person-said-no", (
                    "The person said no to this. Do not try it another way: carry on without it, "
                    "or stop and say what you needed."))
            else:
                decision = rules.Decision("deny", "nobody-answered", (
                    "Nobody answered in time, so it was not allowed. Carry on without it, or stop "
                    "and say what you needed."))
        self._mark_decided(run_id, body.get("call"))
        if decision.decision == "deny":
            self.list.append("permission.decided", run=run_id, body={
                "call": body.get("call"), "tool": tool, "decision": "deny", "rule": decision.rule,
                "why": decision.why, "what": body["what"]})
            return _pre_tool_answer("deny", decision.why)
        if decision.rule != "ordinary":
            body["rule"] = decision.rule
        self.list.append("tool.opened", run=run_id, by="run", body=body)
        return _pre_tool_answer("allow", "Allowed by the one program's rules.")

    async def _permission_request(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        """The second chance: Claude Code is about to ask on its own screen.

        That only happens when the program did not decide the call first, so
        it is written down as missed, then decided exactly as PreToolUse
        would have been. Watched on the server on 14 September: this hook
        carries the tool's name and its whole input but no call id, and an
        "allow" answer skips the dialog.

        With no input to judge the call by, the program does not guess: it
        steps aside, Claude Code asks on its own screen, and its notification
        tells the person.
        """
        run_id = run["id"]
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict) or not tool_input:
            self.list.append("hook.missed", run=run_id, body={
                "hook": "PreToolUse", "tool": tool, "what": tool, "caught": None,
                "why": "the second chance did not say what the call would do"})
            return {}
        given = "caught-" + secrets.token_hex(6)
        payload = {**payload, "tool_use_id": given}
        self.list.append("hook.missed", run=run_id, body={
            "hook": "PreToolUse", "tool": tool, "call": given,
            "what": agents.tool_body(payload)["what"], "caught": "PermissionRequest"})
        answer = (await self._pre_tool(run, payload)).get("hookSpecificOutput") or {}
        if answer.get("permissionDecision") == "allow":
            self._caught.setdefault(run_id, []).append((_fingerprint(tool, tool_input), given))
            return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                           "decision": {"behavior": "allow"}}}
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "deny",
            "message": answer.get("permissionDecisionReason") or "Refused by the one program's rules."}}}

    def _mark_decided(self, run_id: str, call: Any) -> None:
        if call:
            self._decided.setdefault(run_id, set()).add(str(call))

    def _note_if_missed(self, run_id: str, payload: dict[str, Any]) -> str | None:
        """A call finished that the program never decided: say so in the list.

        A call decided at the second chance is recognised by its tool and
        input, because that hook carries no call id; the id the program gave
        it then is returned, so the call closes under the id it opened with.
        Anything else ran without the program being asked, which Claude Code
        does by itself with a read-only command such as ``ls``; it is written
        down, never silent.
        """
        call = str(payload.get("tool_use_id") or "")
        if not call or call in self._decided.get(run_id, set()):
            return None
        tool = str(payload.get("tool_name") or "tool")
        tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        mark = _fingerprint(tool, tool_input)
        caught = self._caught.get(run_id) or []
        for i, (seen, given) in enumerate(caught):
            if seen == mark:
                del caught[i]
                self._mark_decided(run_id, call)
                return given
        self._mark_decided(run_id, call)
        self.list.append("hook.missed", run=run_id, body={
            "hook": "PreToolUse", "tool": tool, "call": call,
            "what": agents.tool_body(payload)["what"], "caught": None})
        return None

    async def _turn_ended(self, run: dict[str, Any], payload: dict[str, Any]) -> dict:
        run_id = run["id"]
        closing = str(payload.get("last_assistant_message") or "").strip()
        if closing.startswith("API Error:") and not agents.paused_on(payload):
            # A Claude Code that ends an errored turn with Stop rather than
            # StopFailure: its last words are the error, not an answer.
            await self.api_error(run, {"error": "unknown", "last_assistant_message": closing})
            return {}
        # A run in a repository, the workspace or Rouh's own code, saves its
        # work to main at the end of every turn.
        saving = bool(self.s.space(run["space"]).repo and run.get("repo") and run.get("cwd"))
        # What the run started that will wake it again: a sub-agent, a
        # background command, a monitor, a scheduled wake-up. Claude Code names
        # them in the Stop hook (`agents.paused_on`), and while any is live the
        # turn's end is a pause, not the end of the work: the session is
        # prompted again by itself the moment one of them reports.
        #
        # So nothing is landed, nobody is told and the run is not sent back:
        # it stays working, waiting on what it named, until its next turn ends
        # with nothing left in flight, or until it has been silent for
        # ``pause_silence`` (`end_stale_pauses`), or its process goes. Until
        # 18 October 2026 a turn like that was landed and reported like any
        # other, so run 9854c2fa, whose helper was still converting files, was
        # sent back once, stopped again, and was announced to the person as a
        # change that had stopped unsaved while it carried on working.
        waiting = agents.paused_on(payload)
        # In the person's own session they always hold the keyboard, and a
        # clash still goes back to Claude, with them watching it being fixed.
        driving = run_id in self.takeovers and not run.get("interactive")
        if waiting:
            self.list.append("agent.stopped", run=run_id, by="run", body={
                "message": agents.plain(payload.get("last_assistant_message"), CLOSING_TEXT),
                "again": bool(payload.get("stop_hook_active")), "saving": False,
                "paused": True, "background": waiting,
                "commands_only": agents.only_commands(payload),
                "report": agents.is_report(closing)}, whole=("message",))
            follow_up = None
            if self.pending.get(run_id) and not driving:
                follow_up = "\n\n".join(self.pending.pop(run_id))
                self.list.append("message.sent", run=run_id, body={
                    "text": agents.plain(follow_up, 4000), "via": "end of turn"})
            self.p.scheduler.wake()
            return {"decision": "block", "reason": follow_up} if follow_up else {}
        self.list.append("agent.stopped", run=run_id, by="run", body={
            "message": agents.plain(payload.get("last_assistant_message"), CLOSING_TEXT),
            "again": bool(payload.get("stop_hook_active")), "saving": saving},
            whole=("message",))
        follow_up = await self._end_turn(run, driving=driving)
        if follow_up is None and self.pending.get(run_id) and not driving:
            follow_up = "\n\n".join(self.pending.pop(run_id))
            self.list.append("message.sent", run=run_id, body={
                "text": agents.plain(follow_up, 4000), "via": "end of turn"})
        self.p.scheduler.wake()
        if follow_up:
            if run.get("credential_stamp") != self._credential_stamp(run):
                engine = agents.engine_of(run.get("engine"))
                session = self._codex_conversation(run) if engine == "codex" else None
                if run.get("session_id") and (engine != "codex" or session):
                    self._start_again(run_id, by="program", codex_session=session, prompt=follow_up,
                                      why="reloaded the changed subscription sign-in", credentials=True)
                    return {}
            return {"decision": "block", "reason": follow_up}
        return {}

    async def _end_turn(self, run: dict[str, Any], *, driving: bool,
                        at_turn_end: bool = True) -> str | None:
        """Save a turn that is really over: land its work, or say what it left."""
        if not (self.s.space(run["space"]).repo and run.get("repo") and run.get("cwd")):
            return None
        follow_up = await self._land(run, driving=driving, at_turn_end=at_turn_end)
        beside = await self._land_beside(run, at_turn_end=at_turn_end and not driving)
        return follow_up or beside


def _fingerprint(tool: str, tool_input: dict[str, Any]) -> int:
    """A call known by its tool and input, within this process only."""
    return hash((tool, json.dumps(tool_input or {}, sort_keys=True, default=str)))


def _call_in_full(tool: str, tool_input: dict[str, Any]) -> str:
    """A tool call as a person would want to read it before allowing it, secrets hidden."""
    if tool == "Bash":
        text = "$ " + str(tool_input.get("command") or "")
    else:
        shown = {k: v for k, v in tool_input.items()
                 if isinstance(v, (str, int, float, bool)) and k not in ("content", "new_string",
                                                                          "old_string")}
        text = f"{tool} " + json.dumps(shown, ensure_ascii=False)
    return agents.plain(text, 1200)


def _pre_tool_answer(decision: str, why: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": why}}
