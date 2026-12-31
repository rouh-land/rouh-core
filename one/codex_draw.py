"""One picture drawn by Codex, on the worker's own ChatGPT plan sign-in, for the dream journal (`rouh/dream_pictures.py`).

the owner, 31 December 2026, of the dream pictures: "Please make them even better. Use a better model". ChatGPT's own
picture tool comes with the plan and Codex has it (its feature `image_generation`), so a picture costs nothing more.
Only Rouh's own connection may send ``codex_draw`` (`one/rules.py`), and it is never the per-use API: `codex_ask.py`
says how that is held.

What is drawn can be a locked dream, so nothing of it may stay. Codex keeps pictures and logs in its home folder; here
it gets a home of its own, in memory only (``/dev/shm``), with nothing in it but a link to the sign-in, and the whole
folder goes the moment the picture is read. If Codex renewed the sign-in meanwhile, the new one is put back first.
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
from .codex_ask import SUFFIX, _env, _kill, read_answer, signed_in_with_chatgpt

#: The longest one picture may take.
MOST_SECONDS = 420
#: The biggest picture handed back: the core reads one line of the socket, which holds 8 MB.
MOST_BYTES = 5_500_000
#: Where a folder is only ever in memory.
MEMORY = "/dev/shm"
#: Everything of Codex's but the picture tool is off: what is drawn is words, never work to do.
ONLY_DRAWS = [part for name in (
    "shell_tool", "unified_exec", "unified_exec_tty", "apps", "plugins", "browser_use", "browser_use_external",
    "computer_use", "in_app_browser", "view_image", "multi_agent", "goals", "hooks", "skill_search", "tool_suggest",
    "sleep_tool", "worktrees", "workspace_dependencies")
    for part in ("-c", f"features.{name}=false")] + [
    "-c", "features.image_generation=true", "-c", 'web_search="disabled"', "-c", "skills.include_instructions=false",
    "-c", "include_apps_instructions=false", "-c", "include_permissions_instructions=false",
    "-c", 'model_reasoning_effort="low"']

NEW = ("Use your image generation tool exactly once to draw one wide 16:9 picture of what follows, keeping to every word of it. "
       "Then answer only: done.\n\n")
CHANGE = ("Use your image generation tool exactly once to change the attached picture, wide 16:9. Change only what follows says. "
          "Everything it does not name stays exactly as it is: every other person, face, pose, object, the place, the light "
          "and the style of painting. Then answer only: done.\n\n")


def _home(folder: Path) -> Path:
    """A home for Codex with the sign-in and nothing else."""
    home = folder / "home"
    home.mkdir(mode=0o700)
    (home / "auth.json").symlink_to(codexhome.auth_file())
    return home


def _renewed(home: Path) -> None:
    """Put a sign-in Codex renewed while it drew back where every run reads it. Its words are never looked at."""
    mine, theirs = home / "auth.json", Path(codexhome.auth_file())
    if mine.is_symlink() or not mine.is_file():
        return
    fresh = theirs.with_name(f".auth-{os.getpid()}.json")
    shutil.copyfile(mine, fresh)
    os.chmod(fresh, 0o600)
    os.replace(fresh, theirs)


async def draw(*, prompt: str, image: str = "", image_type: str = "", timeout: float = MOST_SECONDS,
               codex: str = "") -> dict[str, Any]:
    """Draw `prompt`, or change `image` (base64) the way it says. Gives back the picture as base64, its type and how
    long it took. Raises `rules.Refused` with a sentence when there is none."""
    prompt = str(prompt or "").strip()
    if not prompt:
        raise rules.Refused("codex_draw needs words")
    binary = next((b for b in (codex, shutil.which(codex or "codex") or "", shutil.which("codex") or "")
                   if b and os.path.isfile(b) and os.access(b, os.X_OK)), "")
    if not binary:
        raise rules.Refused("Codex is not on this machine for the worker's user")
    if not await signed_in_with_chatgpt(binary):
        raise rules.Refused("Codex is not signed in with a ChatGPT plan here, and it is never asked on an API key")
    folder = Path(tempfile.mkdtemp(prefix="codex-draw-", dir=MEMORY if os.access(MEMORY, os.W_OK) else None))
    began, home = time.monotonic(), None
    try:
        home = _home(folder)
        work = folder / "here"
        work.mkdir()
        argv = [binary, "exec", "--json", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                "--ignore-rules", "--sandbox", "read-only", "--color", "never", "-C", str(work), *ONLY_DRAWS]
        if image:
            source = folder / f"picture{SUFFIX.get(image_type, '.webp')}"
            source.write_bytes(base64.b64decode(image))
            argv += ["-i", str(source)]
        argv.append("-")
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=str(work), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env={**_env(), "CODEX_HOME": str(home)}, start_new_session=True, limit=16 << 20)
        wait = min(max(float(timeout or MOST_SECONDS), 10), MOST_SECONDS)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(((CHANGE if image else NEW) + prompt).encode()), wait)
        except (asyncio.TimeoutError, asyncio.CancelledError) as exc:
            _kill(proc)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), 5)
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise rules.Refused(f"Codex took longer than {int(wait)} seconds") from None
        made = sorted((home / "generated_images").rglob("*.png"), key=lambda p: p.stat().st_mtime)
        if not made:
            read_answer(out.decode("utf-8", "replace"))   # says the plan's limit, when that is what it was
            raise rules.Refused("Codex drew no picture")
        data = made[-1].read_bytes()
        if len(data) > MOST_BYTES:
            raise rules.Refused("The picture Codex drew is too large")
        usage = next((e.get("usage") or {} for e in map(_event, out.decode("utf-8", "replace").splitlines())
                      if e.get("type") == "turn.completed"), {})
        return {"image": base64.b64encode(data).decode(), "image_type": "image/png", "ms": int((time.monotonic() - began) * 1000),
                "usage": {"input_tokens": int(usage.get("input_tokens") or 0), "output_tokens": int(usage.get("output_tokens") or 0)}}
    finally:
        if home is not None:
            with contextlib.suppress(OSError):
                _renewed(home)
        shutil.rmtree(folder, ignore_errors=True)


def _event(line: str) -> dict:
    try:
        got = json.loads(line)
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}
