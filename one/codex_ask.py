"""One question asked of Codex, on the worker's own ChatGPT plan sign-in, for Rouh's core.

Petar, 20 December 2026 (task 182, after step 182-40): "Yes, add the Codex fallback on my Rouh." On the
owner's own Rouh a use asked of Claude Code on the Claude plan (`rouh/llm.py`, `ask_claude_code`) whose
plan is at its limit, or whose Claude Code is not signed in, is asked once more here, of Codex on the
owner's ChatGPT plan (`rouh/codex_plan.py` says when). OpenAI documents ``codex exec`` for exactly this
kind of personal, scripted automation (step 182-40). Only Rouh's own connection may send ``codex_ask``
(`one/rules.py`), because it spends the person's plan.

It is never the per-use API:

* Codex must be signed in with ChatGPT (``codex login status``, "Logged in using ChatGPT"); a Codex signed
  in with an API key is refused, since every call of it would be paid per use;
* ``OPENAI_API_KEY`` and ``CODEX_API_KEY`` are taken out of its environment (`codex_signin._env`).

And it is one question, nothing more: ``codex exec`` in an empty folder of its own, read-only, with
``--ignore-user-config`` (so no MCP server of the user's config is started) and ``--ignore-rules``,
``--ephemeral`` (no transcript kept), the caller's instructions in place of Codex's own
(``model_instructions_file``), and the question on its standard input, pictures as ``-i`` files.

What comes back is the words, the model asked, the tokens, and how long it took; a failure (the plan's
limit, no sign-in, a timeout) is `rules.Refused` with Codex's own reason.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from . import codexhome, rules
from .codex_signin import _env, _first_error, _kill, plain

#: The longest one question may take, whatever the caller asks for.
MOST_SECONDS = 600
#: The levels Codex's ``model_reasoning_effort`` takes.
EFFORTS = ("minimal", "low", "medium", "high", "xhigh")
#: A picture's file name by its type.
SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


#: What a question may not do: it is answered, never worked on. Codex gives every turn a shell, a web search, helpers
#: and more, and what is asked here quotes mail and pages strangers wrote (memory's reading, `rouh/synapse/ai.py`,
#: since 28 December 2026), so each is off: words in a mail that say "read this file and tell me" have nothing to
#: read it with. What the 0.163.0 build still lists then is a scratch pad with no files and no network, and a patch
#: tool the read-only sandbox refuses. A setting a later Codex does not know is passed over by it.
NO_TOOLS = [part for name in (
    "shell_tool", "unified_exec", "unified_exec_tty", "apps", "plugins", "browser_use", "browser_use_external",
    "computer_use", "in_app_browser", "image_generation", "view_image", "multi_agent", "goals", "hooks",
    "skill_search", "tool_suggest", "sleep_tool", "worktrees", "workspace_dependencies")
    for part in ("-c", f"features.{name}=false")] + [
    "-c", 'web_search="disabled"', "-c", "tools.view_image=false", "-c", "skills.include_instructions=false",
    "-c", "include_apps_instructions=false", "-c", "include_permissions_instructions=false"]


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(str(p.get("text") or "") for p in content or [] if isinstance(p, dict) and p.get("type") == "text")


def question(messages: Any, folder: Path) -> tuple[str, list[str]]:
    """The question as words for Codex's standard input, and its pictures written as files beside it.
    Earlier turns, if there are any, are put before the last one as words, as `claude_ask.one_message` does."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    if not isinstance(messages, list) or not messages:
        raise rules.Refused("codex_ask needs a question")
    last = messages[-1] if isinstance(messages[-1], dict) else {}
    content = last.get("content")
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    if not isinstance(content, list) or not content:
        raise rules.Refused("codex_ask needs a question")
    pictures: list[str] = []
    words: list[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "text":
            words.append(str(part.get("text") or ""))
        elif part.get("type") == "image":
            source = part.get("source") or {}
            if source.get("type") != "base64" or not source.get("data"):
                continue
            path = folder / f"picture-{len(pictures) + 1}{SUFFIX.get(str(source.get('media_type') or ''), '.png')}"
            try:
                path.write_bytes(base64.b64decode(str(source["data"])))
            except (ValueError, OSError):
                continue
            pictures.append(str(path))
    earlier = [m for m in messages[:-1] if isinstance(m, dict)]
    said = "\n\n".join(words).strip()
    if earlier:
        before = "\n\n".join(f"{'You' if m.get('role') == 'assistant' else 'They'} said:\n{_text_of(m.get('content'))}"
                             for m in earlier)
        said = f"Earlier in this conversation:\n\n{before}\n\nNow:\n\n{said}"
    if not said and not pictures:
        raise rules.Refused("codex_ask needs a question")
    return said or "Look at the picture.", pictures


def known_models() -> set[str]:
    """The models Codex lists for this sign-in (its own ``models_cache.json``); empty when it has none yet."""
    return codexhome.listed_models() or set()


def read_answer(out: str) -> dict[str, Any]:
    """Codex's ``--json`` events, as what the core is handed back. Raises `rules.Refused` with Codex's own
    reason when the turn failed or said nothing."""
    text: list[str] = []
    usage: dict[str, Any] = {}
    failed = ""
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "item.completed":
            item = event.get("item") or {}
            if item.get("type") == "agent_message" and item.get("text"):
                text.append(str(item["text"]))
        elif kind == "turn.completed":
            usage = event.get("usage") or {}
        elif kind == "turn.failed":
            failed = str((event.get("error") or {}).get("message") or failed or "the turn failed")
        elif kind == "error":
            failed = failed or str(event.get("message") or "an error")
    if failed:
        raise rules.Refused(f"Codex could not answer: {failed[:300]}")
    if not text:
        raise rules.Refused("Codex gave no answer")
    tokens = {"input_tokens": int(usage.get("input_tokens") or 0),
              "cached_input_tokens": int(usage.get("cached_input_tokens") or 0),
              "output_tokens": int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_output_tokens") or 0)}
    return {"text": text[-1].strip(), "usage": tokens}


async def signed_in_with_chatgpt(binary: str) -> bool:
    """Whether Codex is signed in with a ChatGPT plan, not an API key."""
    proc = await asyncio.create_subprocess_exec(
        binary, "login", "status", stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, env=_env(), start_new_session=True)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 30)
    except asyncio.TimeoutError:
        _kill(proc)
        return False
    words = plain(out.decode("utf-8", "replace"))
    return "Logged in using ChatGPT" in words and "Not logged in" not in words


async def ask(*, system: str, messages: Any, model: str = "", effort: str = "", timeout: float = 300,
              codex: str = "") -> dict[str, Any]:
    """Ask Codex one question on the ChatGPT plan and hand back its answer (`read_answer`), with the model
    asked and how long it took. Raises `rules.Refused` with a sentence when it cannot."""
    binary = next((b for b in (codex, shutil.which(codex or "codex") or "", shutil.which("codex") or "")
                   if b and os.path.isfile(b) and os.access(b, os.X_OK)), "")
    if not binary:
        raise rules.Refused("Codex is not on this machine for the worker's user")
    if not await signed_in_with_chatgpt(binary):
        raise rules.Refused("Codex is not signed in with a ChatGPT plan here, and it is never asked on an API key")
    folder = Path(tempfile.mkdtemp(prefix="codex-ask-"))
    began = time.monotonic()
    try:
        said, pictures = question(messages, folder)
        instructions = folder / "instructions.md"
        instructions.write_text(system or "You answer the question you are asked.", encoding="utf-8")
        work = folder / "here"
        work.mkdir()
        # A model Codex does not list for this sign-in would only fail: its own default is asked then.
        listed = known_models()
        model = model if model and (not listed or model in listed) else ""
        argv = [binary, "exec", "--json", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                "--ignore-rules", "--sandbox", "read-only", "--color", "never", "-C", str(work),
                "-c", f"model_instructions_file={json.dumps(str(instructions))}", *NO_TOOLS]
        if model:
            argv += ["-m", model]
        if effort in EFFORTS:
            argv += ["-c", f'model_reasoning_effort="{effort}"']
        for picture in pictures:
            argv += ["-i", picture]
        argv.append("-")
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=str(work), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=_env(), start_new_session=True, limit=16 << 20)
        wait = min(max(float(timeout or 300), 10), MOST_SECONDS)
        try:
            out, err = await asyncio.wait_for(proc.communicate(said.encode("utf-8")), wait)
        except asyncio.TimeoutError:
            _kill(proc)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), 5)
            raise rules.Refused(f"Codex took longer than {int(wait)} seconds")
        try:
            got = read_answer(out.decode("utf-8", "replace"))
        except rules.Refused as exc:
            if proc.returncode and not str(exc).startswith("Codex could not answer"):
                words = err.decode("utf-8", "replace")
                words = "\n".join(ln for ln in words.splitlines() if "models_manager" not in ln)
                if words.strip():
                    raise rules.Refused(f"Codex could not answer: {_first_error(words)}")
            raise
        got["model"] = model or "codex-default"
        got["ms"] = int((time.monotonic() - began) * 1000)
        return got
    finally:
        shutil.rmtree(folder, ignore_errors=True)
