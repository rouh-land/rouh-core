"""A turn's tools: which it is given, which its conversation already called, and running the ones it asks for.

`ToolRunning` is a part of `rouh.brain.Brain`: every loop, whichever model answers, gets its tools from
`tool_entries` and runs what the model asked for with `_run_tools`.
"""
from __future__ import annotations

import asyncio
import logging
import time

from . import events, start_check, telegram_chat, toolresults, toolsearch, turntrace, worklabel
from .brain_blocks import _say_for, chat_reads
from .brain_results import _FIRST_LINE_SAYS, _result_content, _run_started, _summarise, shallow

log = logging.getLogger("rouh.brain")


def has_tool_calls(messages) -> bool:
    """Whether a conversation holds a tool call or its result, which the API refuses without the tool declared."""
    for m in messages or []:
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and str(b.get("type") or "") in (
                    "tool_use", "tool_result", "server_tool_use", "mcp_tool_use", "mcp_tool_result",
                    "function_call", "function_call_output") or (isinstance(b, dict)
                                                                 and str(b.get("type") or "").endswith("_tool_result")):
                return True
    return False


def _called_names(messages) -> set[str]:
    """The names of the tools a conversation already called, which a request must still declare for the
    provider to take the history back (`has_tool_calls`)."""
    out: set[str] = set()
    for m in messages or []:
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and str(b.get("type") or "") in (
                    "tool_use", "server_tool_use", "mcp_tool_use", "function_call") and b.get("name"):
                out.add(str(b["name"]))
    return out


def plain_tools(chat_id: str, messages) -> bool:
    """Whether this turn's tools go whole, with no search tool and no catalogue: Simple chat, unless the
    conversation already searched for a tool, whose call the provider refuses without the search declared."""
    if not chat_reads(chat_id).get("plain"):
        return False
    return not any(n in toolsearch.SEARCH_NAMES or n.startswith("tool_search_tool")
                   for n in _called_names(messages))


def _tool_names(tools) -> set[str]:
    try:
        return set(tools.names()) if tools is not None else set()
    except Exception:
        return set()


class ToolRunning:
    """`Brain`'s tools: what a turn is given and the running of what it asks for."""

    def tool_entries(self, provider: str = "claude", messages=None) -> list:
        """This turn's tools, each carrying the person's rules told with it (`rouh/tool_rules.py`)."""
        from . import prompting, reading, tool_rules

        entries = self.tools.entries()
        reads = chat_reads(self.memory.answering_chat() or "")
        gone = reading.memory_tools_off(reads)
        if gone:
            # Recall from memory off: nothing that reads what is kept is declared; Save to memory off: nothing
            # that keeps something new (`reading.RECALL_TOOLS`, `reading.SAVE_TOOLS`).
            entries = [t for t in entries if t.name not in gone]
        # Rouh Tools and LLM Tools (`rouh/toolsides.py`): a side turned off is not offered at all. A tool of it
        # the conversation already called stays declared, because the provider refuses a history whose
        # calls name a tool it was not given; calling it again is refused (`tools.ToolRegistry.call`).
        from . import toolsides

        called = _called_names(messages)
        entries = [t for t in entries if toolsides.keep(t.name, t.area, reads) or t.name in called]
        situation = prompting.Situation(tools=frozenset(t.name for t in entries), provider=provider)
        try:
            got = [r for r in tool_rules._rules_now(situation) if reading.rule_told(r, reads)]
        except Exception:  # noqa: BLE001 - the tools still go out
            log.exception("the rules told with tools could not be read; the tools go without them")
            got = []
        return tool_rules.attach(entries, situation, rules_now=got, say=_say_for(reads))

    def _tool_plan(self, entries, model: str, messages=None) -> toolsearch.Plan:
        """What a request to this model declares: the tools and their catalogue. Simple chat's few tools (the
        model's own, `reading.SIMPLE`) go whole, with no search tool and no catalogue, as a plain chat with
        the model has them (`plain_tools`)."""
        wanted = getattr(self.cfg, "tool_search", "regex")
        if plain_tools(self.memory.answering_chat() or "", messages):
            wanted = "off"
        return toolsearch.anthropic_plan(
            entries, model=model, wanted=wanted, always=getattr(self.cfg, "tools_always_loaded", ()))

    async def _run_tools(self, calls, emit, *, entries=None, loaded=None) -> list[dict]:
        """Run every requested tool at once and return all results in one message.

        They go back in a single user message on purpose: splitting tool results
        across several messages teaches the model to stop asking for more than
        one at a time, and it is slower for no gain.

        `entries` are the turn's tools, for the search this process runs itself
        (`toolsearch.CLIENT_SEARCH`), which is answered here rather than by the
        registry: it is not a tool of Rouh's but the way the model reaches them.
        What it loads is added to `loaded`.
        """

        async def search(block):
            args = block.input if isinstance(block.input, dict) else {}
            said = worklabel.describe_step(block.name, args)
            await emit({"type": "tool_start", "id": block.id, "name": block.name,
                        "input": shallow(args), "what": said["what"],
                        "detail": said["detail"], "where": "rouh"})
            names = toolsearch.find(entries or [], args.get("query"), args.get("limit"))
            if loaded is not None:
                loaded.extend(names)
            await emit({"type": "tool_end", "id": block.id, "name": block.name, "ok": True,
                        "summary": toolsearch.said_loaded(names),
                        "results": [{"title": name, "url": ""} for name in names],
                        "where": "rouh"})
            return {"type": "tool_result", "tool_use_id": block.id,
                    "content": toolsearch.anthropic_search_result(names)}

        async def one(block):
            if block.name == toolsearch.CLIENT_SEARCH and entries is not None:
                return await search(block)
            said = worklabel.describe_step(block.name, block.input)
            await emit(
                {
                    "type": "tool_start",
                    "id": block.id,
                    "name": block.name,
                    # A command goes whole and with its secrets hidden,
                    # because it is all its line in the chat shows.
                    "input": (worklabel.command_input(block.name, block.input)
                              or shallow(block.input)),
                    "what": said["what"],
                    "detail": said["detail"],
                    "where": "rouh",
                }
            )
            began = time.monotonic()
            outcome = {"ok": True}
            marked = toolresults.CALL_OUTCOME.set(outcome)
            try:
                # The call's own id goes with it, so a tool that has to be
                # asked about can say which call the question is about and the
                # orb can draw the waiting on that call's own twig.
                out = await self.tools.call(block.name, block.input, emit,
                                            call_id=block.id)
                # A tool that ran but did not do it says so (`tools.not_done`).
                ok, payload = outcome["ok"], out
            except Exception as exc:  # a failing tool must not end the turn
                log.exception("tool %s failed", block.name)
                ok, payload = False, start_check.with_unknown(block.name, f"{type(exc).__name__}: {exc}")
            finally:
                toolresults.CALL_OUTCOME.reset(marked)
            # Which tool, how long and whether it worked; never what it was given or said.
            events.emit("tool.called", actor="rouh",
                        source="telegram" if telegram_chat.FROM_PHONE.get() is not None else "server",
                        object_type="tool", object_id=block.name, owner=True,
                        duration_ms=(time.monotonic() - began) * 1000, props={"ok": ok})
            # What a command printed, whole, for the line that shows it
            # under the command. Every other call has only its summary, and a
            # command's is made from the output with its secrets hidden, or
            # the line above the output would show the key it hides.
            output = worklabel.command_output(block.name, payload)
            # How much it gave back, on its bar of the turn's timeline (`rouh/turntrace.py`).
            trace = turntrace.current()
            if trace is not None:
                trace.tool_sized(block.id, len(payload) if isinstance(payload, str) else len(str(payload)))
            await emit(
                {
                    "type": "tool_end",
                    "id": block.id,
                    "name": block.name,
                    "ok": ok,
                    # A link to Rouh read inside Rouh says what it read in its
                    # first line, in Rouh's words, before the page's own box.
                    # So does a YouTube transcript, whether it was stored or
                    # transcribed just now (`rouh/youtube_store.py`).
                    "summary": _summarise(str(payload).split("\n", 1)[0]
                                          if block.name in _FIRST_LINE_SAYS and ok
                                          else output or payload),
                    **({"output": output} if output is not None else {}),
                    # A call that started a run names it, so the chat draws how far it is under
                    # the call's line and keeps that across a reload (`app/build_wait.js`).
                    **({"results": [{"run": run}]} if (run := _run_started(block.name, payload, ok)) else {}),
                    "where": "rouh",
                }
            )
            return {
                "type": "tool_result",
                "tool_use_id": block.id,
                # The same facts in fewer tokens (`toolresults.compact`); this is what is stored and sent.
                "content": toolresults.compact(block.name, _result_content(payload)),
                **({"is_error": True} if not ok else {}),
            }

        return list(await asyncio.gather(*(one(b) for b in calls)))
