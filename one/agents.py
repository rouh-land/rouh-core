"""Runs of Claude Code or of Codex: the brief, the hooks, and turning each hook into entries.

Everything here is plain functions, so a check of your own can drive a run's
whole life with nothing but dictionaries. ``runs.py`` does the waiting and the starting.

The hooks were watched working on the server on 14 September 2026 against
Claude Code 2.1.263, with a throwaway listener in place of the program:

* ``PreToolUse`` answered ``deny`` with a reason: the command did not run, and
  Claude said the reason back.
* ``PreToolUse`` answered ``allow``: the command ran with no prompt, although
  the run was in the mode that asks before everything.
* ``Stop`` answered ``{"decision": "block", "reason": ...}``: Claude carried on
  and did what the reason said, and the next ``Stop`` carried
  ``stop_hook_active: true``.
* ``SessionStart`` did not arrive in a run started with ``-p``. Every other
  hook carries ``session_id`` and ``transcript_path``, so the session is taken
  from whichever hook comes first.
* ``Stop`` carries the run's closing words in ``last_assistant_message``.
"""
from __future__ import annotations

import json
import os
import re
import shlex
from typing import Any, Mapping

from rouh import attachments, browser_handoff
from rouh.run_report import plain_name, waited_for

from . import billing as _billing
from .briefs import (
    BROWSER_RULE,
    CARRIED_ON,
    CODEX_RULE,
    CODE_BRIEF,
    CODE_ELSEWHERE,
    CODE_HERE,
    FILES_RULE,
    FINISHED_IN_WORKSPACE,
    FINISHED_ON_BRANCH,
    FINISHED_TO_MAIN,
    FINISHED_TO_WORKSPACE,
    FINISHING,
    FINISH_THE_WORK,
    FOLDER_BRIEF,
    MAIL_RULE,
    PUSH_AND_DEPLOY,
    RESTARTED,
    ROUH_NOTE,
    RULES,
    SAVED_ON_BRANCH,
    SAVED_TO_MAIN,
    SCRATCH_BRIEF,
    SESSION_BRIEF,
    SESSION_CODE,
    SESSION_FOLDER,
    SESSION_SCRATCH,
    SIGNUPS_RULE,
    STILL_RUNNING,
    WORKSPACE_BRIEF,
    WORKSPACE_IN_THE_CHECKOUT,
    WORKSPACE_IS_THE_CHECKOUT,
    _code_parts,
    _rules_for,
    compose_brief,
    finish_the_work,
    fix_the_checks,
    first_prompt,
    session_brief,
    workspace_layout,
)
# Keep the existing import paths for callers that start runs through agents.
from .engines import (CODEX_HOOKS, DEFAULT_API_BASE_URL, DEFAULT_ENGINE, ENGINES,
                      ENGINE_WORDS, _toml_string, claude_args, codex_args,
                      codex_hook_overrides, engine_of)
from .hookbodies import (INPUT_FIELDS, INPUT_TEXT, _STEP, _effort, closed_body, plain,
                         simple_entry, small_input, step_of, tool_body)
from .keys import _ESCAPE, _KEYS, typed_text

#: Every hook a run is given, the name it arrives under, and how long Claude
#: Code waits for the answer. The two that can wait on a person, or on
#: landing the run's work, wait up to the longest Claude Code allows.
HOOKS: dict[str, tuple[str, str]] = {
    "SessionStart": ("session_start", "short"),
    "UserPromptSubmit": ("prompt", "short"),
    "PreToolUse": ("pre_tool_use", "long"),
    # The second chance. On the server on 14 September, twice, a run's first
    # tool call never reached the program through PreToolUse: once Claude
    # Code asked on its own screen, once a read-only command simply ran.
    # PermissionRequest fires whenever Claude Code is about to ask on its
    # own screen, so the program decides those too, with the same rules.
    "PermissionRequest": ("permission_request", "long"),
    "PostToolUse": ("post_tool_use", "short"),
    "SubagentStart": ("subagent_start", "short"),
    "SubagentStop": ("subagent_stop", "short"),
    "Notification": ("notification", "short"),
    "Stop": ("stop", "long"),
    # Claude Code sends this *instead of* Stop when an API error ended the
    # turn: a connection lost mid-response, an overloaded or failing server,
    # a rate limit. Until 28 November 2026 it was not asked for, so such a
    # turn ended with no hook at all: run 67bb6fe8 lost its connection at
    # 08:00:16, its end was only caught a minute later from the idle
    # Notification, as if it had finished, and it was archived as succeeded
    # with its page never made (`Runs.api_error`). Fire and forget: Claude
    # Code ignores the answer, so the program carries it on by typing.
    "StopFailure": ("stop_failure", "short"),
    "SessionEnd": ("session_end", "end"),
}

#: The errors of a StopFailure (its ``error``) after which the turn is simply
#: tried again: the model's side failed, not the run's set-up. The others -
#: a sign-in, billing, an unknown model, a request refused as invalid - would
#: only fail the same way, so the run is stopped at once and called failed.
API_ERRORS_RETRIED = frozenset({"server_error", "overloaded", "rate_limit", "unknown",
                                "max_output_tokens", "connection_failed"})


def api_error_words(error: str, message: str) -> str:
    """An API error that ended a turn, in one plain line: what it was and what it said."""
    said = " ".join(str(message or "").split())
    if said.startswith("API Error:"):
        said = said[len("API Error:"):].strip()
    kind = str(error or "unknown").replace("_", " ")
    words = f"{kind}: {said[:300]}" if said else kind
    if os.environ.get("ONE_CLAUDE_SIGNIN", "").strip() == "1" and (
            error == "authentication_failed" or "/login" in said or "auth login" in said):
        # In the containers nobody runs /login: the sign-in is Rouh's page (one/claude_signin.py).
        words += ". To mend it, sign Claude Code in again: Anatomy, Connections, Claude Code, Sign in"
    return words


def api_carry_on(words: str, tries: int, of: int) -> str:
    """What is typed at a run's prompt to carry on a turn an API error cut off."""
    return (f"Your last turn was cut off by an API error ({words}) before you had finished, "
            f"so nothing of it after that point was done. Carry on with the work from where you "
            f"stopped: look at what is already in your checkout before you write anything "
            f"again, and finish the job as it was asked. (The program sent this by itself, "
            f"try {tries} of {of}.)")


def api_error_of(records: list[dict[str, Any]]) -> dict[str, str] | None:
    """The API error a transcript's last turn ended on, or None.

    Claude Code writes the error as an assistant message of its own, marked
    ``isApiErrorMessage``, with the kind in ``error`` (and, from 2.1.316,
    ``apiError``). The records after it that are not part of the
    conversation - the turn's duration, the cost, the last prompt - are
    passed over; a prompt or an answer after it means the turn carried on.
    """
    for record in reversed(records):
        if not isinstance(record, dict) or record.get("type") not in ("assistant", "user"):
            continue
        if record.get("isMeta") or record.get("isSidechain"):
            continue
        if record.get("type") == "assistant" and record.get("isApiErrorMessage"):
            content = (record.get("message") or {}).get("content")
            text = ""
            if isinstance(content, list):
                text = " ".join(str(c.get("text") or "") for c in content
                                if isinstance(c, dict) and c.get("type") == "text")
            elif isinstance(content, str):
                text = content
            return {"error": str(record.get("error") or record.get("apiError") or "unknown"),
                    "message": text.strip()}
        return None
    return None

#: The deny rules written into a run's settings as well. They are the third
#: line, behind the program's two chances to answer: Claude Code enforces
#: them itself, so they bind even when no hook is heard at all.
#: Pushing is not among them since 19 September 2026. The person's standing
#: policy is that work which passes its tests goes to main and is deployed from
#: there, with nobody asked, so a rule that refused the push was refusing the
#: last step of the job (see PUSH_AND_DEPLOY below).
DENY = (
    "Bash(sudo:*)", "Bash(ssh:*)", "Bash(scp:*)",
    "Read(**/.env)", "Read(**/.env.*)", "Read(~/.ssh/**)", "Read(~/.claude.json)",
    "Read(~/.claude/settings.json)", "Read(**/*.pem)", "Read(**/id_rsa*)", "Read(**/id_ed25519*)",
    "Edit(**/.env)", "Edit(~/.ssh/**)", "Edit(~/.claude/**)",
)

#: What a Codex run has not got, and what the program loses with it. Said here
#: rather than in a comment because the write-up and the page both quote it.
CODEX_GAPS = (
    ("Notification", "Codex has no Notification hook. Claude Code sends one when it is "
                     "waiting on its own screen, and the program uses it twice: to tell the "
                     "person a run is stuck at a question, and to end a turn whose Stop hook "
                     "was lost. Neither happens for a Codex run."),
    ("deny list", "Codex has no deny rules in its own settings. A Claude Code run is refused "
                  "pushing, sudo, ssh and key files by Claude Code itself, with no hook "
                  "involved; for a Codex run the same rules hold only through the hook, which "
                  "is why a hook that cannot reach the program refuses the call."),
    ("hook trust", "Codex runs with its hooks silently switched off unless it is started with "
                   "--dangerously-bypass-hook-trust, because the program writes the hooks and "
                   "Codex has not been told by a person to trust them. The program passes that "
                   "flag and then proves the hooks are live: a Codex run that has not sent "
                   "SessionStart within ONE_CODEX_HANDSHAKE seconds is stopped."),
    ("hosted tools", "A tool that runs on OpenAI's side rather than on this machine never reaches "
                     "a hook at all, so the program would never see it or be able to refuse it. "
                     "Codex's web search is the one of those, and this is why a run is never "
                     "started with --search: the only tools a Codex run has are the ones the "
                     "program can decide."),
)

#: Codex reads ``permissionDecision: "ask"`` and then refuses it as unsupported.
#: The program never sends it: ``runs.py`` turns an "ask" rule into a question
#: to the person first and sends allow or deny once that is answered. Written
#: down so nobody adds one later and finds out the hard way. ``"allow"`` is
#: refused the same way, so ``codexhook.py`` answers an allowed call with nothing.
CODEX_NO_ASK = True


def hook_settings(run_id: str, key: str, hook_url: str, *, long_timeout: int = 600,
                  access: str = "full") -> dict[str, Any]:
    """The settings file a run starts with: every hook pointing at the program.

    With full access (D8) nothing is refused, so the deny rules are left out;
    the hooks stay, because every call is still written down.
    """
    timeouts = {"short": 15, "long": long_timeout, "end": 5}
    hooks: dict[str, Any] = {}
    for event, (kind, length) in HOOKS.items():
        url = f"{hook_url}?run={run_id}&kind={kind}&key={key}"
        if event == "SessionStart":
            # Claude Code sends no HTTP hook for SessionStart ("HTTP hooks are
            # not supported for SessionStart", its own debug log on the server,
            # 14 September). A command hook posting the same payload does the
            # same job, and tells the program the moment a run is up.
            command = (f"curl -sS -m 5 -X POST -H 'Content-Type: application/json' "
                       f"--data-binary @- {shlex.quote(url)} >/dev/null 2>&1 || true")
            hooks[event] = [{"hooks": [{"type": "command", "command": command, "timeout": 10}]}]
            continue
        hooks[event] = [{"hooks": [{"type": "http", "url": url, "timeout": timeouts[length]}]}]
    settings: dict[str, Any] = {"hooks": hooks}
    if access != "full":
        settings["permissions"] = {"deny": list(DENY)}
    return settings


#: How Rouh names a model of the person's own server (`rouh/config.py`, ``LOCAL``).
LOCAL_PREFIX = "local/"


def is_local_model(model: object) -> bool:
    """Whether a run's model is one of the person's own server's ("local/qwen2.5:7b")."""
    name = str(model or "").strip()
    return name.startswith(LOCAL_PREFIX) and len(name) > len(LOCAL_PREFIX)


def local_model_env(model: str, rouh_url: str, run_id: str) -> dict[str, str]:
    """What a Claude Code run on a model of the person's own server is started with, in its settings'
    ``env`` (Petar, 5 December 2026: background jobs on Ollama, LM Studio, vLLM or llama.cpp at $0).

    Claude Code speaks Anthropic's Messages API; Rouh answers it at ``/internal/localmodel`` and asks
    the server through Chat Completions (`rouh/local_runs.py`). Every model name Claude Code has - the
    main one, the small one it titles and summarises with, and a subagent's - is that one model, so
    nothing is asked of Anthropic. The token is a stand-in that wins over any sign-in or key (Claude
    Code's order of credentials), so neither ever leaves the worker; Rouh lets the run in by the
    worker's key, as it does every internal call, and knows whose run it is by its id.
    """
    said = _rouh_worker_file()
    rouh_url = rouh_url or str(said.get("url") or "")
    if not rouh_url:
        raise RuntimeError("its model is on your own server, and the program has no address for Rouh "
                           "(ONE_ROUH_URL) to ask it through")
    headers = [f"X-Rouh-Job: {run_id}"]
    key = str(said.get("token") or "")
    if key:
        headers.append(f"X-Rouh-Worker-Key: {key}")
    return {
        "ANTHROPIC_BASE_URL": f"{rouh_url.rstrip('/')}/internal/localmodel",
        "ANTHROPIC_AUTH_TOKEN": "rouh-local-run",
        "ANTHROPIC_CUSTOM_HEADERS": "\n".join(headers),
        "ANTHROPIC_MODEL": model,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
        "ANTHROPIC_SMALL_FAST_MODEL": model,
        "CLAUDE_CODE_SUBAGENT_MODEL": model,
        # A model on a processor can take minutes over Claude Code's long instructions.
        "API_TIMEOUT_MS": "1800000",
        # A server of your own holds tens of thousands of tokens, not Claude's hundreds.
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "8192",
        # No call home to Anthropic for anything else (updates, reports, the small model's errands).
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_PROMPT_CACHING": "1",
    }


def session_context(brief: str) -> dict[str, Any]:
    """How a Codex run is told the way this run works, as the SessionStart answer.

    Claude Code takes it as ``--append-system-prompt``. Codex has no such
    flag, and no config setting for one either; what it has is a SessionStart
    hook whose ``additionalContext`` is put in front of the model as a
    developer message. Proven on this server on 17 September 2026 by reading
    what the model was actually sent.
    """
    return {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                   "additionalContext": brief}}


def prompt_context(message: str) -> dict[str, Any]:
    """A message sent to a run before it began, as the answer to its first UserPromptSubmit."""
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
        "This was sent to you after your brief was written and before you began. It is part of what "
        "you are asked, and where the two differ, this is newer:\n\n" + message)}}


# ---------------------------------------------------------------------------
# The agent instructions
# ---------------------------------------------------------------------------


#: How long a starting run waits for Rouh to say its agent instructions.
INSTRUCTIONS_TIMEOUT = 8.0


def _rouh_worker_file() -> dict:
    """What Rouh wrote for a worker in another container (`rouh/workerkey.py`): its key and its
    address, or {}."""
    path = os.environ.get("ROUH_WORKER_KEY_FILE", "").strip() or "/run/one/rouh-worker.json"
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _rouh_worker_key() -> str:
    """The key Rouh made for a worker in another container (`rouh/workerkey.py`), or ""."""
    return str(_rouh_worker_file().get("token") or "")


def fetch_instructions(rouh_url: str, *, run_id: str, task: str = "",
                       timeout: float = INSTRUCTIONS_TIMEOUT) -> str:
    """The agent instructions a run starts with, from Rouh on this machine.

    They were two files in the workspace, ``workspace/AGENTS.md`` and the
    ``AGENTS_ASSISTANT.md`` it imported, until 15 October 2026, when Petar had
    them kept in Rouh's database instead and given to every run as it starts
    (``rouh/agent_instructions.py``): "I need it to be dynamically, because we
    end up modifying the system all the time and no need to save in files".
    Rouh assembles them fresh for each run and writes down what it gave, with
    ``task`` the task in play when there is one. Raises when Rouh does not
    answer with them, saying why.
    """
    import urllib.error
    import urllib.parse
    import urllib.request

    if not rouh_url:
        raise RuntimeError("no address for Rouh is set (ONE_ROUH_URL)")
    query = {"run": run_id, "via": "the one program"}
    if task:
        query["task"] = task
    url = f"{rouh_url}/internal/agent-instructions?{urllib.parse.urlencode(query)}"
    # In the containers Rouh is in another container, and the worker shows the key Rouh made
    # for it (`rouh/workerkey.py`); never through a proxy, which Rouh refuses.
    headers = {}
    key = _rouh_worker_key()
    if key:
        headers["X-Rouh-Worker-Key"] = key
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as reply:
            got = json.loads(reply.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read().decode("utf-8") or "{}").get("error") or ""
        except ValueError:
            said = ""
        raise RuntimeError(said or f"Rouh answered {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Rouh could not be reached at {rouh_url} ({exc})") from None
    text = str(got.get("text") or "") if got.get("ok") else ""
    if not text.strip():
        raise RuntimeError(str(got.get("error") or "Rouh answered with no instructions"))
    return text


def fetch_hardware(rouh_url: str, *, run_id: str, timeout: float = INSTRUCTIONS_TIMEOUT) -> dict:
    """What of the machine's hardware Rouh gives a run as it starts (`one/hardware.py`):
    {"hardware": ["gpu"] or [], "why": ...}. Raises when Rouh does not answer."""
    import urllib.parse
    import urllib.request

    if not rouh_url:
        raise RuntimeError("no address for Rouh is set (ONE_ROUH_URL)")
    url = f"{rouh_url}/internal/run-hardware?{urllib.parse.urlencode({'run': run_id})}"
    headers = {}
    key = _rouh_worker_key()
    if key:
        headers["X-Rouh-Worker-Key"] = key
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as reply:
            got = json.loads(reply.read().decode("utf-8") or "{}")
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Rouh could not be reached at {rouh_url} ({exc})") from None
    if not got.get("ok"):
        raise RuntimeError(str(got.get("error") or "Rouh answered with nothing"))
    return got


def _post_rouh(rouh_url: str, path: str, body: dict, timeout: float) -> dict:
    """POST JSON to Rouh on this machine, never through a proxy, with the worker's key in the
    containers; the answer, or a RuntimeError saying why there is none. The body is never logged."""
    import urllib.error
    import urllib.request

    if not rouh_url:
        raise RuntimeError("no address for Rouh is set (ONE_ROUH_URL)")
    headers = {"Content-Type": "application/json"}
    key = _rouh_worker_key()
    if key:
        headers["X-Rouh-Worker-Key"] = key
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(f"{rouh_url}{path}", data=json.dumps(body).encode("utf-8"),
                                     headers=headers, method="POST")
    try:
        with opener.open(request, timeout=timeout) as reply:
            return json.loads(reply.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read().decode("utf-8") or "{}").get("error") or ""
        except ValueError:
            said = ""
        raise RuntimeError(said or f"Rouh answered {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Rouh could not be reached at {rouh_url} ({type(exc).__name__})") from None


def collect_boxes(rouh_url: str, *, key: str, run_id: str, timeout: float = 20.0) -> list[dict]:
    """The boxes a run was handed, ``[{"number", "content"}]``, collected from Rouh once
    (``rouh/boxes.py``, ``collect``). Raises saying why when there are none to collect."""
    got = _post_rouh(rouh_url, "/internal/boxes/collect", {"key": key, "run": run_id}, timeout)
    if not got.get("ok"):
        raise RuntimeError(f"its boxes could not be collected from Rouh: "
                           f"{got.get('error') or 'Rouh gave none'}")
    return [{"number": int(b["number"]), "content": str(b.get("content") or "")}
            for b in got.get("boxes") or []]


def boxes_ended(rouh_url: str, *, run_id: str, timeout: float = 10.0) -> None:
    """Tell Rouh a run's boxes were shredded, so each hand-over's record says so."""
    _post_rouh(rouh_url, "/internal/boxes/shredded", {"run": run_id}, timeout)


#: What Claude Code names in its Stop hook as still going: commands started
#: with ``run_in_background``, sub-agents, monitors, workflows. A turn can end
#: while one of them is still running, which is how run 8109f4b5 came to
#: report itself finished with "Waiting on the `rouh/` suite". Since 18
#: October 2026 such a turn is a pause (`paused_on`), not a finish.
#:
#: Codex sends no such field, so a Codex run is never paused this way and is
#: caught by the checkout instead, which is the rule that holds for both.
BACKGROUND_FIELDS = ("description", "command", "name", "tool_input", "id")


def still_running(payload: Mapping[str, Any]) -> list[str]:
    """What the run started and has not waited for, by name, from a Stop hook.

    Defensive about the shape, because this is somebody else's field, and an
    agent that sends nothing at all is one of the shapes: a list of strings and
    a list of objects both read, and anything else reads as nothing rather than
    as an error at the end of a turn.
    """
    names: list[str] = []
    for task in (payload.get("background_tasks") or []):
        if isinstance(task, str):
            found = task
        elif isinstance(task, Mapping):
            found = next((str(task[f]) for f in BACKGROUND_FIELDS
                          if isinstance(task.get(f), str) and task[f].strip()), "")
        else:
            found = ""
        names.append(plain_name(found)[:120])
    return names[:10]


#: The label every finished run's last message carries (``run_report.REPORT_SHAPE``).
_REPORT = re.compile(r"^\W*Result\s*:", re.M | re.I)


def is_report(message: Any) -> bool:
    """Whether a turn's closing words are the run's finished report, or a step handed to the
    live browser, rather than a word on what it is still waiting for."""
    text = str(message or "")
    return bool(_REPORT.search(text)) or browser_handoff.find(text) is not None


#: How the message that wakes a waiting run starts, so it is told apart from what it waited for.
STILL_WAITING = "(The program sent this by itself.) You have been waiting"


#: How the message starts that asks a run about a command it left running after its report.
LEFT_RUNNING = "(The program sent this by itself.) You wrote your report"


def left_running(names: Any) -> str:
    """What a finished run is asked before it is put away, which would end what it left running."""
    return (f"{LEFT_RUNNING}, and this is still running: {waited_for(names)}. You are about to be "
            "closed, which ends it. If any of your job still depends on it, say in one or two sentences "
            "in everyday words what you are waiting for, not a report, and leave it running: you stay "
            "open and carry on when it ends. If nothing depends on it, stop it and repeat your report.")


def still_waiting(names: Any, minutes: int) -> str:
    """What is typed at the prompt of a run nothing has woken for ``minutes``."""
    return (f"{STILL_WAITING} {minutes} minutes on this, and nothing has come back: {waited_for(names)}. "
            "Look now at where it stands. If it has happened, or whatever was watching for it has "
            "ended or broken, carry the job on to its end. If it is late because something is "
            "wrong, find out what and fix it. If it is simply still to come, make sure one "
            "background command that ends when it happens is running, with a plain description, and end "
            "your turn with one or two sentences in everyday words: what is done, what you are waiting for "
            "and about how long it takes. "
            "If the work is in fact finished, stop what you left running and write your last "
            "message as the report you were asked for.")


#: What a background task's ``status`` says when it is over. Claude Code lists
#: only work in flight, but a field that is somebody else's is read defensively.
OVER = frozenset({"completed", "complete", "done", "failed", "error", "errored", "killed",
                  "stopped", "cancelled", "canceled", "finished", "exited"})


def paused_on(payload: Mapping[str, Any]) -> list[str]:
    """What will wake this session again, by name, from a Stop hook, or [].

    A Stop hook is the end of a turn, and not always the end of the work.
    Claude Code says which in two fields of its own (2.1.2xx and later):
    ``background_tasks``, "in-flight background work ... lets hooks
    distinguish 'session is done' from 'session is paused waiting for
    background work to wake it'", and ``session_crons``, the wake-ups it has
    scheduled (ScheduleWakeup, CronCreate, /loop). Either one, while it lasts,
    comes back to the session as a new prompt by itself: a sub-agent's result,
    a background command's exit, a monitor's line, a wake-up firing.

    Until 18 October 2026 every Stop was read as the run being finished. Run
    9854c2fa ended a turn at 06:48:23 with "The call-site helper is still
    converting files; I'll carry on as soon as it reports", its sub-agent
    "Convert call sites to llm.ask" still editing, and was reported to the
    person as a change that had stopped with nothing saved, then carried on
    for hours by itself when the helper reported.
    """
    names: list[str] = []
    for task in (payload.get("background_tasks") or []):
        if isinstance(task, Mapping) and str(task.get("status") or "").lower() in OVER:
            continue
        names.extend(still_running({"background_tasks": [task]}))
    for cron in (payload.get("session_crons") or []):
        if not isinstance(cron, Mapping):
            continue
        what = " ".join(str(cron.get("prompt") or "").split())[:80]
        label = "a wake-up it scheduled"
        if what and not what.startswith("<<") and plain_name(what) == what:
            label += f": {what}"
        names.append(label[:120])
    return names[:10]


#: Claude Code's labels for a background shell command (``type``, "Friendly task-type label (e.g.
#: 'shell', 'subagent', 'monitor', 'workflow'). Falls back to the raw discriminant").
SHELL_TYPES = frozenset({"shell", "local_bash", "bash"})


def only_commands(payload: Mapping[str, Any]) -> bool:
    """Whether everything a paused turn waits on is a shell command it started itself.

    No sub-agent, no monitor, no workflow and no scheduled wake-up: only commands such as a wait
    loop or a server it left running. That is the pause which kept a finished build's block on
    "Building" for twelve minutes after its work was live (197-29, 1 December 2026, runs d54960ca
    and ea9b37e0: "N shells still running"). A task with no type that names a command counts as
    one; anything else, or a shape this does not know, does not.
    """
    tasks = [t for t in (payload.get("background_tasks") or [])
             if not (isinstance(t, Mapping) and str(t.get("status") or "").lower() in OVER)]
    if not tasks or payload.get("session_crons"):
        return False
    for task in tasks:
        if not isinstance(task, Mapping):
            return False
        kind = str(task.get("type") or "").strip().lower()
        if kind in SHELL_TYPES:
            continue
        if not kind and isinstance(task.get("command"), str) and task["command"].strip():
            continue
        return False
    return True


# ---------------------------------------------------------------------------
# Handing a run back
# ---------------------------------------------------------------------------


def hand_back_message(*, device: str, minutes: float, typed: str, prompts: list[str],
                      screen: str) -> str:
    lines = [f"[The person took over this terminal for {_duration(minutes)}, from {device}, "
             "and has now handed it back to you."]
    if prompts:
        lines.append("What they sent you while they had it:")
        lines += [f"- {p}" for p in prompts[-10:]]
    if typed:
        lines.append("Everything they typed, keys included:")
        lines.append(typed)
    if screen:
        lines.append("What the screen showed when they handed it back:")
        lines.append(screen)
    lines.append("Carry on from where things are now, taking into account what they did.]")
    return "\n".join(lines)


def _duration(minutes: float) -> str:
    seconds = int(round(minutes * 60))
    if seconds < 60:
        return f"{seconds} seconds"
    m = round(seconds / 60)
    return "1 minute" if m == 1 else f"{m} minutes"
