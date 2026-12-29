"""Starting a crewmate: a job becomes a checkout, a brief, a command and a tmux window.

`Spawning` is one of the parts `CrewManager` (`rouh/crew.py`) is made of. `spawn` does it all in order and returns at
once, and `_build_command` composes the argument list tmux runs, asking the installed Claude Code which flags it takes
first (`_supported_flags`). The checkout is made in `crew_landing.py`, and the brief, the hooks and the MCP servers in
`crew_settings.py`.
"""
from __future__ import annotations

import contextlib
import logging
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import clock
from . import owner as _owner
from .crew_landing import _worktree_admin
from .crew_model import CrewError, Crewmate, TmuxError, _expects, _new_id, slugify
from .crew_profiles import MODES, ModeSpec, WorkerProfile, _cannot_run_as, _flag_value, _skips_permissions

LOG = logging.getLogger("rouh.crew")

# Passing the prompt as an argv element is the cleanest route (tmux hands argv to
# execvp untouched), but Linux caps a single argument at 128 KiB. Above this, the
# crewmate is pointed at the prompt file instead.
MAX_INLINE_PROMPT_BYTES = 32 * 1024


class Spawning:
    """Hand a job to a new Claude Code session, and build the command it runs."""

    async def spawn(
        self,
        task: str,
        repo: str | None = None,
        mode: str = "auto",
        title: str | None = None,
        *,
        base: str = "HEAD",
        env: Mapping[str, str] | None = None,
        profile: str | None = None,
        expects: Sequence[str] | None = None,
        in_play: str | None = None,
        secrets: Sequence[Mapping[str, Any]] | None = None,
    ) -> Crewmate:
        """Hand a job to a new Claude Code crewmate and return immediately.

        ``repo``  a git repository to work in. A fresh worktree on a fresh branch is
                  created for it, and when none can be, nothing is started and
                  ``CrewError`` says why. Only a job given no repo (None) gets a
                  scratch directory under the workspace.
        ``mode``  ``auto`` or ``self`` (`MODES`).
        ``base``  what the new branch starts from. Defaults to the repo's current HEAD.
        ``expects``  the files this job says it will touch. Kept on the row, and
                  compared against the jobs already running: see
                  :meth:`already_working_on`. It is never a refusal here, because
                  the crew has no queue to put a job in, but it is on the row and
                  in the log, so a collision has a name before it happens.
        ``in_play``  the task this job is for, when it is one task's work: its own
                  record is put after the agent instructions it starts with.
        ``secrets``  the boxes the person handed this job, ``{"number", "content"}``
                  each (`rouh/boxes.py`): written to ``.secrets/box-<n>`` in its
                  folder before it starts, and shredded when it ends (`_shred_boxes`).
        """
        if not task or not task.strip():
            raise ValueError("task must not be empty")

        prof: WorkerProfile | None = None
        if profile:
            prof = self.profiles.get(profile)
            if prof is None:
                raise ValueError(
                    f"unknown worker profile {profile!r}; known: "
                    f"{', '.join(self.profiles) or 'none'}"
                )

        spec = MODES.get(mode)
        if spec is None:
            raise ValueError(f"unknown mode {mode!r}; expected one of {', '.join(MODES)}")

        if not await self.tmux.available():
            raise CrewError(
                f"tmux is not usable (tried {self.tmux.binary!r}). A crewmate needs a "
                "tmux window to live in."
            )
        if (problem := _cannot_run_as((prof.run_as if prof else None) or self.run_as)):
            raise CrewError(problem)

        # The cheap prevention on card 488: a job says up front what it expects
        # to touch, and a job whose files are already being worked on is worth
        # knowing about before it starts rather than when its work will not go
        # onto main. The one program queues such a run; the crew has no queue,
        # so here it is said in the log and kept on the row.
        if (clash := self.already_working_on(expects)):
            LOG.warning("a new job expects to touch %s, which %s is already working on",
                        ", ".join(sorted(clash[1])[:3]), clash[0])

        crew_id = _new_id()
        slug = slugify(task)
        title = (title or task.strip().splitlines()[0])[:120]
        window_name = f"jv-{crew_id}-{slug}"[:60]

        workdir, repo_root, branch, is_worktree = await self._prepare_workdir(
            crew_id, repo, slug, base, prof
        )

        if secrets:
            from . import boxes

            boxes.write_folder(str(workdir), list(secrets))
        prompt = self._compose_prompt(task=task, spec=spec, crew_id=crew_id,
                                      workdir=workdir, branch=branch, repo=repo_root,
                                      prof=prof)
        prompt_path = self._write_prompt(workdir, prompt)
        self._write_settings(workdir, crew_id, spec)
        if self.seed_trust:
            self._seed_workspace_trust(workdir, prof, bypass=_skips_permissions(spec))

        now = clock.utc_iso(timespec="seconds")
        mate = Crewmate(
            id=crew_id,
            title=title,
            task=task,
            mode=spec.name,
            status="starting",
            session=self.session,
            window_name=window_name,
            workdir=str(workdir),
            repo=str(repo_root) if repo_root else None,
            branch=branch,
            is_worktree=is_worktree,
            created_at=now,
            updated_at=now,
            started_at=now,
            meta={
                "prompt_path": str(prompt_path),
                "slug": slug,
                **({"expects": list(declared)} if (declared := _expects(expects)) else {}),
                **({"in_play": str(in_play)} if in_play else {}),
                **({"boxes": sorted(int(b["number"]) for b in secrets)} if secrets else {}),
                **({"base_sha": base_sha} if (base_sha := self._base_shas.pop(crew_id, "")) else {}),
                **({"profile": prof.name, "git_user": prof.git_user, "run_as": prof.run_as}
                   if prof else {}),
            },
        )

        self._hand_over(workdir, prof.run_as if prof else None)
        # And the worktree's own administrative directory, which is not inside
        # it: it is `<repo>/.git/worktrees/<id>`, and `git worktree add` leaves
        # it owned by whoever ran the command, which is root whenever the
        # profile names no git user. A worker that cannot write there cannot
        # commit - "Unable to create ... index.lock: Permission denied" - and
        # so ends with everything it did still in its checkout, which is the
        # one failure this whole repository's rules exist to stop. Found on
        # 24 September 2026 by job be7dec58, at the moment it tried to commit.
        if is_worktree:
            admin = _worktree_admin(workdir)
            if admin is not None:
                self._hand_over(admin, prof.run_as if prof else None)
        # Before the command is built: the command names this directory, and
        # tmux quietly goes back to a shared socket in /tmp if it is not there.
        self.prepare_tmux_dir(crew_id, (prof.run_as if prof else None) or self.run_as)
        command = self._behind_the_launcher(
            mate, self._build_command(mate, spec, prompt, prompt_path, prof))
        mate.meta["command"] = list(command)

        await self._ensure_session()

        # The environment has to be set on the session BEFORE the window is
        # created. tmux copies it into a pane at creation time, so setting it
        # afterwards reaches nothing, and the worker starts with no credentials
        # and dies about ten seconds later with exit code 1 and no output.
        merged_env = {**(self.default_env or {}), **(dict(env) if env else {})}
        for key, value in merged_env.items():
            await self.tmux.run(
                "set-environment", "-t", f"={self.session}", str(key), str(value), check=False
            )

        try:
            window_id, pane_id = await self.tmux.new_window(
                self.session, name=window_name, cwd=str(workdir), command=command
            )
        except TmuxError:
            LOG.exception("could not open a tmux window for %s; cleaning up", crew_id)
            if is_worktree and repo_root:
                await self._remove_worktree(repo_root, workdir, branch)
            raise

        mate.window_id = window_id
        mate.pane_id = pane_id

        # Keep the window after the process exits so the final screen can still be read
        # and the exit code recovered. If this loses a race against an instant crash the
        # window is simply gone, and reconciliation calls that "lost", which is correct.
        target = window_id or f"={self.session}:{window_name}"
        await self.tmux.set_window_option(target, "remain-on-exit", "on")
        await self.tmux.set_window_option(target, "automatic-rename", "off")

        # Everything the window prints also goes to a file, from now until it
        # dies. tmux only keeps what fits in the pane, so an hour-long job has
        # scrolled most of its life away by the time anyone asks what happened.
        # `-o` means "only if not already piping", so a reconnect cannot double it.
        log_path = self._log_path(mate)
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            await self.tmux.run(
                "pipe-pane", "-o", "-t", target,
                f"cat >> {shlex.quote(str(log_path))}",
                check=False,
            )
        except Exception as exc:
            LOG.warning("could not start a log for %s: %s", crew_id, exc)

        # And only now is the worker itself started. The launcher in front of
        # it has been waiting for this file, so everything the worker prints,
        # from its first byte, is in the log above and on a window that is
        # kept when it exits - which is what a worker that dies at once has
        # left to say why (`crew_launch.py`).
        self._let_go(mate)

        self._insert(mate)
        self._log_event(crew_id, "spawned", "starting", {
            "mode": spec.name, "workdir": str(workdir), "branch": branch,
            "window": window_name, "window_id": window_id,
        })
        LOG.info(
            "spawned %s (%s) mode=%s window=%s workdir=%s branch=%s",
            crew_id, title, spec.name, window_name, workdir, branch or "-",
        )
        return mate

    def _supported_flags(self) -> set[str]:
        """The long options this build of Claude Code accepts, read from --help."""
        if self._flags_cache is not None:
            return self._flags_cache
        flags: set[str] = set()
        try:
            program = self._launcher[0] if not callable(self._launcher) else "claude"
            out = subprocess.run(
                [str(program), "--help"], capture_output=True, text=True, timeout=20
            )
            said = (out.stdout or "") + (out.stderr or "")
            flags = set(re.findall(r"--[a-z][a-z0-9-]*", said))
            # 2.1.280 lists the file form only as "--append-system-prompt[-file]".
            if "--append-system-prompt[-file]" in said:
                flags.add("--append-system-prompt-file")
        except Exception:
            LOG.warning("could not read the flags this claude supports; using the safe subset")
        self._flags_cache = flags
        return flags

    def _build_command(
        self, mate: Crewmate, spec: ModeSpec, prompt: str, prompt_path: Path,
        prof: WorkerProfile | None = None,
    ) -> list[str]:
        """Build the argv tmux will exec. Never a shell string.

        A callable ``launcher`` gets full control and is what tests use, so the suite
        never spends a token. A sequence is treated as the program plus its leading
        arguments, with the mode flags and the prompt appended.

        Either way the result is wrapped in this crewmate's own tmux world, so
        even a launcher that decides everything else cannot decide that.
        """
        if callable(self._launcher):
            built = self._launcher(mate=mate, spec=spec, prompt=prompt, prompt_path=prompt_path)
            return [*self._own_tmux_env(mate), *[str(part) for part in built]]

        argv = [str(part) for part in self._launcher]
        argv += spec.claude_flags()
        if prof:
            argv += list(prof.extra_flags)

        # Claude Code's flags differ between versions, and the machine this was
        # written on is not the machine it runs on. 2.1.2 has no --name at all
        # and spells the deny flag --disallowed, while later builds use
        # --disallowed-tools. An unknown flag is not a warning: the process
        # prints one line and exits, the pane dies with status 1, and the only
        # symptom upstream is a job that "failed" with no output. So ask the
        # binary what it accepts rather than assuming.
        supported = self._supported_flags()
        # This machine's own MCP servers, which a brand new worktree has no
        # other way of getting. Asked of the binary first, like every other
        # flag here: a build without --mcp-config would print one line, exit 1,
        # and look exactly like a job that failed with no output.
        if "--mcp-config" in supported:
            mcp = self._merged_mcp_config(Path(mate.workdir), job_id=mate.id,
                                          outbox_url=self.outbox_url)
            if mcp:
                argv += ["--mcp-config", str(mcp)]
        if "--name" in supported:
            argv += ["--name", f"rouh-{mate.id}"]
        # Which model the worker is and how hard it thinks: the default pair,
        # asked for now, so a change in Settings reaches the next worker. A
        # launcher or a profile that names its own model or effort keeps it.
        # The effort only when this build takes the flag, for the same reason
        # --name is: a build that does not know --effort prints one line,
        # exits 1, and the job looks like it failed with no output.
        model, effort = "", self.effort
        if self.defaults is not None:
            try:
                work = self.defaults()
                model, effort = work.model, work.effort
            except Exception:
                LOG.exception("the default model could not be read; the worker is "
                              "started without one")
        if model and not _flag_value(argv, "--model"):
            argv += ["--model", model]
        if effort and "--effort" in supported and "--effort" not in argv:
            argv += ["--effort", effort]
        # The agent instructions, read from the database now, before anything
        # else the worker is told: Claude Code puts them in its system prompt.
        # As a file beside the prompt, never on the command line: tmux refuses
        # a command of more than about 16 KB ("command too long", tmux 3.6),
        # and the instructions alone are 13 KB. The file is this worker's copy
        # of what it was given, made from the rows a moment ago; nothing reads
        # it but this worker. Never a reason not to start the worker.
        if self.instructions is not None and "--append-system-prompt-file" in supported:
            told = ""
            try:
                told = self.instructions(mate.id, str((mate.meta or {}).get("in_play") or ""))
            except Exception:
                LOG.exception("the agent instructions could not be read; the worker is "
                              "started without them")
            if told:
                given = prompt_path.with_name("instructions.md")
                given.write_text(_owner.say(told), encoding="utf-8")
                with contextlib.suppress(Exception):
                    if (who := (prof.run_as if prof else None) or self.run_as):
                        shutil.chown(given, user=who, group=who)
                argv += ["--append-system-prompt-file", str(given)]
        # The deny rules are NOT passed on the command line, and that is
        # deliberate. Both spellings of the flag take "<rules...>", which
        # commander treats as variadic: it keeps eating arguments until the next
        # option. The prompt is the last argument, so the final --disallowed
        # swallowed the entire task as if it were one more rule. Claude Code
        # then started with no instruction at all and sat at an empty prompt
        # for ever, looking exactly like a worker that had hung.
        #
        # permissions.deny in the settings file is the mechanism that actually
        # binds anyway, so nothing is lost by leaving the flag off.

        run_as = (prof.run_as if prof else None) or self.run_as
        run_home = (prof.run_home if prof else None) or self.run_home
        unset = list(prof.unset_env) if prof else []
        # runuser without -l keeps the environment, so the API key set on the
        # tmux session still arrives. Only HOME has to be stated, because
        # Claude Code keeps its config there and root's copy is not readable
        # by this user. A profile can also take variables away, and the one
        # that matters is the key: a job meant to run on the subscription
        # would otherwise quietly run on the key, which Claude Code prefers.
        env_args = self._own_tmux_env(mate, unset=unset,
                                      home=run_home if run_as else None)
        if run_as:
            argv = ["runuser", "-u", run_as, "--", *env_args, *argv]
        else:
            argv = [*env_args, *argv]

        inline = prompt.encode("utf-8")
        if len(inline) <= MAX_INLINE_PROMPT_BYTES:
            argv.append(prompt)
        else:
            # Linux caps one argv element at 128 KiB, so a very long brief is handed
            # over by reference instead. The file is written either way.
            argv.append(
                f"Read the file {prompt_path} and carry out the task it describes. "
                "It is your full brief, including the limits you must work inside."
            )
        return argv
