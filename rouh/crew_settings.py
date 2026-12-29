"""What a new worker is handed: its brief, its hooks and deny rules, and its MCP servers.

`BriefAndSettings` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. It writes the files a worker starts
with into its own checkout: ``.rouh/prompt.md``, ``.claude/settings.local.json`` with the hooks that call back, and
``.rouh/mcp.json``, this machine's servers merged with the checkout's own. The words every brief ends with (email, the
browser, the files it is given) are the constants here. Marking the new checkout trusted, so Claude Code reads any of
it, is in `rouh/crew.py`.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
from pathlib import Path
from typing import Any

from . import attachments, browser_handoff
from . import owner as _owner
from .crew_model import CrewError, UnknownCrewmate
from .crew_profiles import ModeSpec, WorkerProfile
from .crew_tmux import _run

LOG = logging.getLogger("rouh.crew")


#: The MCP servers every agent on this machine gets, wherever it runs. One
#: file, committed at the top of this repository, read by this module and by
#: one/asuser.py, which are the two places that start an agent. Adding a server
#: for every run means editing that file and nothing else. See AGENTS.md,
#: "The MCP servers every run gets".
MACHINE_MCP_SERVERS = Path(__file__).resolve().parent.parent / "mcp-servers.json"


def _read_mcp_servers(path: Path) -> dict[str, Any]:
    """The ``mcpServers`` table in one of these files, or nothing at all.

    Never raises. A missing file is the ordinary case for a checkout with no
    .mcp.json of its own, and a machine still serving a deploy from before
    mcp-servers.json existed reads nothing here rather than failing to start a
    job.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        servers = data.get("mcpServers")
        return dict(servers) if isinstance(servers, dict) else {}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _machine_mcp_servers() -> dict[str, Any]:
    """This machine's own servers, from MACHINE_MCP_SERVERS, with ``{repo}`` filled in.

    ``{repo}`` is the folder that file is in: this deployment's own checkout,
    which no job can change. It is how a server that is a file of this
    repository - `rouh/worker_mcp.py` - is named, whatever checkout the job
    works in, or none. one/asuser.py fills it in the same way from its own copy.
    """
    here = str(MACHINE_MCP_SERVERS.parent)

    def fill(value: Any) -> Any:
        if isinstance(value, str):
            return value.replace("{repo}", here)
        if isinstance(value, list):
            return [fill(v) for v in value]
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        return value

    return {name: fill(spec) for name, spec in _read_mcp_servers(MACHINE_MCP_SERVERS).items()}


#: The machine's server whose one tool queues an email to the person
#: (`rouh/worker_mcp.py`), which is told here which job it belongs to.
OUTBOX_SERVER = "rouh"


def _report_shape() -> str:
    """How a job writes its last message, the report a person reads (`run_report.REPORT_SHAPE`)."""
    from .run_report import REPORT_SHAPE

    return REPORT_SHAPE


#: What every worker is told about email, because it cannot send any and used
#: to spend its time finding that out (`rouh/outbox.py`). The one program tells
#: its runs the same thing (`one/agents.py`, MAIL_RULE).
MAIL_INSTRUCTION = (
    "You cannot send email: this server has no mail and you have no account to send "
    "from, so never try with a command or look for credentials. If you are asked to "
    "email or message the person, call the notify_owner tool with a subject and the "
    "text. It queues them for Rouh, which says who it goes to, asks the person, and "
    "sends it from their own account after you finish. Say in your last message that "
    "you queued it. Anything that needs the person's or Rouh's accounts - mail and its "
    "files (mail_find, mail_file), calendar, Drive and Docs, contacts, Slack, meetings, "
    "memory - you do with the rouh server's tools: Rouh runs them with its own logins, so "
    "never say a job cannot get it, and never look for a login. A call that sends, shares, "
    "pays or deletes comes back pending, as a decision for the person: carry on. For "
    "anything no tool gives, call request_from_rouh with what you need, why and what you do "
    "meanwhile, and carry on with the rest of the work rather than stopping. When your work "
    "makes an Action or a Decision that Rouh or a job asked the person unnecessary, withdraw "
    "it yourself with owner_asks, with the reason, and update one whose details changed: "
    "never ask the person to dismiss, ignore or close one on its page.")

#: What every worker is told about its browser (`rouh/browser_handoff.py`): the
#: headless one it has is for work nobody watches, and a step that is the
#: person's is stopped at and handed to Rouh's live browser. The one program
#: tells its runs the same thing (`one/agents.py`, BROWSER_RULE).
BROWSER_INSTRUCTION = browser_handoff.WORKER_RULE[2:]

#: What every worker is told about a file it is handed: open it and look, and
#: if it will not open, ask rather than guess (`rouh/attachments.py`). The one
#: program tells its runs the same thing (`one/agents.py`, FILES_RULE).
FILES_INSTRUCTION = attachments.WORKER_RULE[2:]


class BriefAndSettings:
    """The brief, the settings file and the MCP servers of one new worker."""

    # -- prompt, settings, trust -------------------------------------------------

    def _compose_prompt(self, *, task: str, spec: ModeSpec, crew_id: str,
                        workdir: Path, branch: str | None, repo: Path | None,
                        prof: WorkerProfile | None = None) -> str:
        lines = [task.strip(), "", "---", "", "## How you are running"]
        lines.append(
            f"You are a Rouh crewmate, id `{crew_id}`, running unattended in a tmux "
            f"window in mode `{spec.name}`."
        )
        lines.append(f"Working directory: `{workdir}`.")
        if repo and branch:
            lines.append(
                f"This is a git worktree of `{repo}`, checked out on the new branch "
                f"`{branch}`. That branch is yours. Nothing you do here touches anyone "
                "else's checkout."
            )
        elif repo:
            lines.append(f"Source repository: `{repo}`.")
        else:
            lines.append("This is a scratch directory, not a git repository.")
        if prof and prof.instructions:
            lines += ["", "## What kind of job this is", prof.instructions]
        lines += ["", "## What this mode allows", spec.instructions]
        lines += ["", "## Email", MAIL_INSTRUCTION]
        lines += ["", "## A browser", BROWSER_INSTRUCTION]
        lines += ["", "## Files you are given", FILES_INSTRUCTION]
        lines += [
            "",
            "## Finishing",
            "Nobody is reading the screen. When you stop, your last message is what gets "
            "read back out loud, so no jargon and no shorthand. " + _report_shape(),
        ]
        # A worker's brief leaves Rouh here, past the place model requests have the owner's
        # marks filled in (`rouh/owner.py`), so they are filled in here, for the person this
        # job is for: the one whose turn started it, else the installation's one account.
        return _owner.say("\n".join(lines) + "\n")

    def _write_prompt(self, workdir: Path, prompt: str) -> Path:
        rouh_dir = workdir / ".rouh"
        rouh_dir.mkdir(parents=True, exist_ok=True)
        prompt_path = rouh_dir / "prompt.md"
        prompt_path.write_text(prompt, encoding="utf-8")
        return prompt_path

    def callback_url_for(self, crew_id: str, kind: str) -> str:
        """The URL a hook posts to. The crewmate id rides in the query string.

        Claude Code posts its own hook JSON as the body, and that body has no idea a
        crewmate exists. The id and the kind therefore go in the URL, which this module
        builds itself, so no user text is ever interpolated into it.
        """
        sep = "&" if "?" in self.callback_url else "?"
        return f"{self.callback_url}{sep}crew={crew_id}&kind={kind}"

    def _hook_entry(self, crew_id: str, kind: str) -> dict[str, Any]:
        url = self.callback_url_for(crew_id, kind)
        if self.hook_transport == "http":
            return {"type": "http", "url": url, "timeout": self.hook_timeout}
        # Argument-list curl: no shell anywhere, and the hook JSON arrives on stdin,
        # which "--data-binary @-" forwards untouched.
        return {
            "type": "command",
            "command": "curl",
            "args": [
                "-sS", "-m", str(self.hook_timeout), "-X", "POST",
                "-H", "Content-Type: application/json",
                "--data-binary", "@-", url,
            ],
            "timeout": self.hook_timeout + 5,
        }

    def build_settings(self, crew_id: str, spec: ModeSpec) -> dict[str, Any]:
        """The settings document written into the worktree. Public so tests can read it.

        Three of these hooks say what became of the job. The other four say what
        it is doing while it does it, and they are what the work tree is drawn
        from. All seven are the same shape and the same URL, differing only in
        the ``kind`` in the query string.

        The four telemetry hooks carry no ``matcher``, so they fire for every
        tool rather than a named few. Measured on the server on 8 September 2026
        against Claude Code 2.1.263: ``PreToolUse`` and ``PostToolUse`` both
        carry ``tool_use_id``, so a tool call is one node that opens and closes;
        ``PostToolUse`` adds ``duration_ms``; every event inside a sub-agent
        carries ``agent_id`` and the worker's own events do not, so nothing has
        to be inferred from timing.

        The cost is one curl per tool call, which the tool call waits for. It is
        a request to a port on the same machine, so it is milliseconds, and a
        Rouh that is down refuses the connection immediately rather than
        holding the worker up.
        """
        settings: dict[str, Any] = {
            "hooks": {
                # Claude Code finished a turn. This is the "it landed" signal.
                "Stop": [{"hooks": [self._hook_entry(crew_id, "stop")]}],
                # Claude Code wants a human: a permission prompt, or it has gone idle.
                # No matcher, so every notification subtype arrives.
                "Notification": [{"hooks": [self._hook_entry(crew_id, "notification")]}],
                # The session itself ended. Belt and braces against a missed Stop.
                "SessionEnd": [{"hooks": [self._hook_entry(crew_id, "session_end")]}],
                # A tool is about to run, and has just finished.
                "PreToolUse": [{"hooks": [self._hook_entry(crew_id, "pre_tool_use")]}],
                "PostToolUse": [{"hooks": [self._hook_entry(crew_id, "post_tool_use")]}],
                # A sub-agent opened, and closed. Its own tool calls arrive
                # between these two carrying its agent_id.
                "SubagentStart": [{"hooks": [self._hook_entry(crew_id, "subagent_start")]}],
                "SubagentStop": [{"hooks": [self._hook_entry(crew_id, "subagent_stop")]}],
            }
        }
        if spec.deny:
            settings["permissions"] = {"deny": list(spec.deny)}
        return settings

    def _write_settings(self, workdir: Path, crew_id: str, spec: ModeSpec) -> Path:
        claude_dir = workdir / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        path = claude_dir / "settings.local.json"
        existing: dict[str, Any] = {}
        if path.exists():
            with contextlib.suppress(json.JSONDecodeError, OSError):
                existing = json.loads(path.read_text(encoding="utf-8"))
        merged = {**existing, **self.build_settings(crew_id, spec)}
        path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        return path

    async def verify_hooks(self, crew_id_or_dir: str | os.PathLike[str],
                           *, timeout: float = 45.0) -> dict[str, Any]:
        """Ask Claude Code whether it accepts the settings file we wrote. Costs nothing.

        ``claude doctor`` validates the settings files in the current directory and
        names both the file and the offending key. No model is called and no tokens are
        spent, so this is safe to run on every spawn and it is what the test suite uses
        to prove the hooks config is still valid against the installed Claude Code.

        Returns ``{"ok": bool, "checked": bool, "problems": [...], "output": str}``.
        ``checked`` is False when the claude binary is missing or too slow, which is
        an unknown answer, not a pass.
        """
        target = Path(str(crew_id_or_dir))
        if not target.is_dir():
            mate = self.get(str(crew_id_or_dir))
            if mate is None:
                raise UnknownCrewmate(f"no crewmate or directory {crew_id_or_dir!r}")
            target = mate.workdir_path

        launcher = self._launcher if not callable(self._launcher) else ("claude",)
        binary = str(launcher[0]) if launcher else "claude"
        try:
            rc, out, err = await _run([binary, "doctor"], cwd=target, timeout=timeout)
        except (FileNotFoundError, CrewError) as exc:
            return {"ok": False, "checked": False, "problems": [str(exc)], "output": ""}

        blob = f"{out}\n{err}"
        problems = [
            line.strip(" -")
            for line in blob.splitlines()
            if "settings.local.json" in line and ("Unknown" in line or "Invalid" in line
                                                  or "ignored" in line or "expected" in line)
        ]
        return {"ok": rc == 0 and not problems, "checked": True,
                "problems": problems, "output": blob}

    @staticmethod
    def _project_mcp_servers(workdir: Path) -> list[str]:
        """The servers a checkout's own .mcp.json asks to start, which are allowed.

        A worker here drives a real browser over Playwright MCP, so the server
        the repository committed has to be on before it starts, not waiting
        behind a question nobody is there to answer.
        """
        return sorted(_read_mcp_servers(workdir / ".mcp.json"))

    @property
    def outbox_url(self) -> str:
        """Where this Rouh takes a job's queued email: beside where its hooks go.

        Worked out from the hook address rather than configured again, so a
        world a check stands up on a port of its own gets its own jobs' notes
        instead of sending them to the server on 8021.
        """
        from urllib.parse import urlsplit, urlunsplit

        parts = urlsplit(self.callback_url)
        return urlunsplit((parts.scheme, parts.netloc, "/internal/outbox", "", ""))

    @staticmethod
    def _merged_mcp_config(workdir: Path, *, job_id: str = "",
                           outbox_url: str = "") -> Path | None:
        """Write the MCP servers this job gets, and return the file to hand it.

        A job works in a worktree made a minute ago, and a directory Claude
        Code has never seen has no servers at all. That is why `/mcp` in a new
        job said "No MCP servers configured": the browser this repository
        insists every change is proved in was simply not there.

        Two things are merged: MACHINE_MCP_SERVERS, the list at the top of this
        repository that every job on this machine is entitled to, and the
        checkout's own .mcp.json. **The checkout's own entry wins a name
        collision**, which is what the second dict in the merge below does.

        Everything is then handed over with --mcp-config, including the
        checkout's own, and that is not belt and braces. Measured on Claude
        Code 2.1.274 on 21 September 2026: a checkout's .mcp.json is not loaded
        at all unless something enables it, and the thing that enables it is
        `enabledMcpjsonServers` in the checkout's own .claude/settings.json.
        The per-path approval this module also writes into ~/.claude.json is
        not what this build reads. Two worktrees, one of this repository and
        one of the person's workspace, were approved identically in
        ~/.claude.json and both committed a playwright to .mcp.json; the first
        came up "connected" and the second said "No MCP servers configured",
        and the only difference between them was that this repository commits
        a .claude/settings.json that turns it on. A server passed with
        --mcp-config needs no approval anywhere and came up connected in a git
        directory made seconds earlier, so that is the one road everything
        takes.

        The machine's ``rouh`` server is told which job it belongs to, and
        where this Rouh is, in its own environment (``ROUH_JOB``,
        ``ROUH_OUTBOX_URL``): a note a job queues is tagged with the id this
        manager gave it, never one the model wrote (`rouh/worker_mcp.py`).

        Returns the file to pass, or None when there is nothing to pass.
        """
        machine = _machine_mcp_servers()
        outbox = machine.get(OUTBOX_SERVER)
        if isinstance(outbox, dict) and job_id:
            outbox["env"] = {**(outbox.get("env") or {}), "ROUH_JOB": job_id,
                             **({"ROUH_OUTBOX_URL": outbox_url} if outbox_url else {})}
        wanted = {**machine, **_read_mcp_servers(workdir / ".mcp.json")}
        if not wanted:
            return None
        own = workdir / ".rouh"
        try:
            own.mkdir(parents=True, exist_ok=True)
            # .rouh/ is scratch for the job and must never reach the
            # repository. This repository ignores it by name, but a job also
            # works in the person's own workspace, which does not, so the
            # directory carries the rule with it.
            (own / ".gitignore").write_text("*\n", encoding="utf-8")
            path = own / "mcp.json"
            path.write_text(json.dumps({"mcpServers": wanted}, indent=2) + "\n",
                            encoding="utf-8")
            # The job may run as another user than the one that wrote this.
            path.chmod(0o644)
            return path
        except OSError as exc:
            LOG.warning("could not write the MCP servers into %s: %s", own, exc)
            return None

    def _seed_dangerous_mode(self, config_path: Path | None = None,
                             owner: str | None = None) -> None:
        """Answer the Bypass Permissions disclaimer before anything sees it."""
        settings = (config_path or self.claude_config_path).parent / ".claude" / "settings.json"
        try:
            current: dict[str, Any] = {}
            if settings.exists():
                current = json.loads(settings.read_text(encoding="utf-8")) or {}
            if current.get("skipDangerousModePermissionPrompt") is True:
                return
            current["skipDangerousModePermissionPrompt"] = True
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(json.dumps(current, indent=1), encoding="utf-8")
            self._hand_over(settings.parent, owner)
            LOG.info("accepted the bypass-permissions disclaimer in %s", settings)
        except Exception as exc:
            LOG.warning("could not pre-accept bypass permissions: %s", exc)

    def _hand_over(self, path: Path, user: str | None = None) -> None:
        """Give a directory to the user the worker runs as.

        Without this the worker cannot write in its own workspace and the job
        fails on the first edit with a permission error that looks like nothing
        else in the logs.
        """
        who = user or self.run_as
        if not who:
            return
        try:
            shutil.chown(path, user=who, group=who)
            for child in path.rglob("*"):
                with contextlib.suppress(Exception):
                    shutil.chown(child, user=who, group=who)
        except Exception as exc:
            LOG.warning("could not hand %s to %s: %s", path, who, exc)
