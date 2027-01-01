"""Starting a run: from being asked for to its terminal being up, and starting one again.

:class:`RunLaunching` is one part of :class:`one.runs.Runs`. It writes the request down, makes the
run's checkout, hands it its boxes, its hook settings, its brief and the agent instructions, starts
its terminal under its holder, and stops a run of Codex that never showed its hooks are live. A run
paused on who pays for it is started again here too.

``Runs`` creates and owns every piece of state used here, and supplies the lifecycle operations of
the other parts (``stop``, ``_close``, ``_on_exit``, ``_see_claude_out``). The scheduler calls
``launch``; everything else reaches these methods through the program's one ``Runs``.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import pwd
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

from . import agents, billing, codex_signin, codexhome, sealed, subscriptions
from .documents import CutOff, DocumentsError
from .run_words import RunError
from .views import ENDED

#: The runs' own log, whichever of their files a line is written from.
log = logging.getLogger("one.runs")


def _codex_signed_in(home: str) -> bool | None:
    """Whether Codex has its ChatGPT login for the user whose home this is: True, False, or None
    when this process may not look (another user's folder, on the server)."""
    folder = codexhome.folder(home)
    try:
        os.stat(os.path.join(folder, "auth.json"))
        return True
    except FileNotFoundError:
        try:
            os.stat(home)
        except OSError:
            return None
        return False
    except OSError:
        return None


class RunLaunching:
    """The starting of a run, on the same instance as the rest of ``Runs``."""

    # -- asking for a run ------------------------------------------------------------

    def request(self, opts: dict[str, Any], *, by: str, surface: str) -> str:
        run_id = secrets.token_hex(4)
        opts = dict(opts)
        box_key = opts.pop("box_key", None)
        if box_key and opts.get("boxes"):
            self._box_keys[run_id] = str(box_key)
        # The brief is kept whole: it is read back from this entry when the run starts.
        self.list.append("run.requested", run=run_id, by=by, body={**opts, "surface": surface},
                         whole=("brief",))
        self.p.scheduler.wake()
        return run_id

    # -- starting ----------------------------------------------------------------------

    #: How long to wait before each new try at a start that failed while the run was being set up, in
    #: seconds. Longer in all than this program takes to notice it is being stopped, so a restart finds
    #: the run still queued.
    START_AGAIN = (3.0, 10.0, 20.0)
    #: No new try once this long has gone by since the first, in seconds: the person is told instead.
    START_AGAIN_FOR = 20 * 60.0

    def launching(self, run_id: str) -> bool:
        return run_id in self._launching

    async def _start_one(self, run_id: str, **how: Any) -> bool:
        """One run started, tried again when setting it up failed. False when this program
        is going away, and the run is left as it is for the next one to start.

        Tried again: a signal that cut the setting up off, and, since 1 January 2027, anything of this
        machine's that failed before the run had its terminal (a checkout, a file, a process that could
        not be started). Nothing was done by then, so nothing can be done twice. Until that day run
        07aab80c, whose checkout a busy disk made slow, waited for the person to type "Try again".
        Not tried again: a ``RunError``, which is this program's own no and would be the same no.

        On 25, 30 and 31 December 2026 four jobs were lost here: a deploy restarted the program while
        ``worktree-add`` was making their checkout, the signal ended that first, and what was
        restarting was written down as "failed-to-start", an end nothing starts again. A run nothing
        was said to have ended is started by the scheduler, or carried on (`adopt_all`), as it
        comes back.
        """
        since = time.monotonic()
        for wait in (*self.START_AGAIN, None):
            run = self._run(run_id)
            self._given_terminal.discard(run_id)
            try:
                if run["kind"] == "shell":
                    await self._launch_shell(run)
                else:
                    await self._launch_agent(run, **how)
                return True
            except Exception as exc:
                again = (isinstance(exc, (DocumentsError, OSError)) and wait is not None
                         and run_id not in self._given_terminal and run_id not in self.stopping
                         and time.monotonic() - since < self.START_AGAIN_FOR)
                if not self.p.going and not again:
                    raise
                log.warning("run %s was %s while it was being started (%s)%s", run_id,
                            "cut off" if isinstance(exc, CutOff) else "stopped by a failure", exc,
                            "" if self.p.going else f": trying again in {wait:.0f} s")
            if not self.p.going:
                await asyncio.sleep(wait or 0)
            if self.p.going:
                log.warning("run %s is left for the program that comes back to start", run_id)
                return False
        return False

    async def launch(self, run_id: str, *, resume: bool = False, prompt: str | None = None,
                     codex_session: str | None = None, fresh: bool = False) -> None:
        """Start a run the scheduler let through. Failing to start ends it, saying why.

        ``codex_session`` carries a run of Codex on in that conversation
        (``codex resume``) rather than in a new one. Started again with
        ``resume`` and none given, a run of Codex goes back to the
        conversation it had, as Claude Code's ``--resume`` does; ``fresh``
        is the one case that starts a new one, because the person said so.
        """
        if resume and not prompt:
            # Started again before it was given the message it was carried on with.
            prompt = self._unheard.get(run_id)
        # A new process says who it is again when it is up, and its state follows.
        self._session_seen.discard(run_id)
        self._launching.add(run_id)
        try:
            await self._start_one(run_id, resume=resume, prompt=prompt,
                                  codex_session=codex_session, fresh=fresh)
        except Exception as exc:
            log.exception("run %s could not start", run_id)
            stopped = self.stopping.pop(run_id, None)
            self.list.append("run.ended", run=run_id, body={"how": stopped, "code": None} if stopped else {
                # ``ok`` false is what has Rouh say it in the chat that asked (`rouh/one_jobs.py`,
                # ``cut_short``). Until 31 December 2026 it was left out here, and every start that
                # failed was a silence.
                "how": "failed-to-start", "code": None, "ok": False, "why": f"{type(exc).__name__}: {exc}"[:600]})
            self._never_heard(run_id)
            run = self.views.runs.get(run_id)
            if run is not None:
                await self._shred_boxes(run)
                await self._drop_unused(run)
            self.p.scheduler.wake()
        finally:
            self._launching.discard(run_id)
            self._given_terminal.discard(run_id)
            self._set_up.pop(run_id, None)

    async def _drop_unused(self, run: dict[str, Any]) -> None:
        """Take away the checkout made for a run that then never started. The run has no record of it,
        so nothing else would, and nobody ever worked in it. Never raises."""
        made = self._set_up.get(run["id"])
        if not made or not made.get("repo") or run.get("cwd") or run["id"] in self._given_terminal:
            return
        try:
            await self.docs.remove(made["cwd"], made.get("branch"), space=run["space"])
        except Exception as exc:  # noqa: BLE001 - it only holds disk
            log.warning("run %s: its unused checkout could not be removed (%s)", run["id"], exc)

    async def _never_saved(self, run: dict[str, Any], engine: str, cwd: str) -> bool:
        """Whether a run of Claude Code being carried on has no conversation to carry on.

        Claude Code writes its session file at its first message, so a run stopped in the
        seconds before that has a session id and nothing behind it, and ``--resume`` of it
        says "No conversation found with session ID" and exits 1, every time it is started
        again. On 28 November 2026 run cf0b1615 was started at 10:08:23, the worker went down
        for a deploy five seconds later, and it died three times that way and ended having
        done nothing. Such a run starts again from its brief, in a new session, instead.
        Only a file that is plainly not there counts: one that could not be read is resumed.
        """
        session = str(run.get("session_id") or "")
        if engine != "claude" or not session:
            return False
        path = str(run.get("transcript") or "")
        if not path.endswith(f"{session}.jsonl"):
            # Where Claude Code keeps it: the checkout's path with every other character a dash.
            folder = "".join(c if c.isalnum() else "-" for c in cwd)
            path = os.path.join(self._home(run), ".claude", "projects", folder, f"{session}.jsonl")
        records, why = await self.p.transcripts._whole(path, self.s.space(run.get("space")).user)
        if records or why != "its transcript is empty or gone":
            return False
        log.warning("run %s has no conversation saved for session %s: starting it from its brief",
                    run["id"], session)
        self.list.append("run.fresh", run=run["id"], body={
            "why": "its conversation was never saved, so it was started again from its brief",
            "session_id": session})
        return True

    async def _checkout(self, run: dict[str, Any]) -> dict[str, Any]:
        """The run's folder: the one it has, or a fresh one in its space."""
        await self._tidied(run["id"])
        cwd = run.get("cwd")
        own = run.get("own") or (f"{cwd}/.one" if cwd else None)
        # A folder is not enough for a run with a repository. On 22 December 2026 run 5e75b4bc was
        # carried on with a screenshot after its checkout had been taken away: writing the picture
        # made its folder again, the folder was taken for the checkout, and it worked, and was
        # landed, where there was no repository.
        whole = not run.get("repo") or (cwd and os.path.lexists(os.path.join(cwd, ".git")))
        if cwd and whole and os.path.isdir(cwd) and own and os.path.isdir(os.path.dirname(own)):
            return {"cwd": cwd, "branch": run.get("branch"), "repo": run.get("repo"),
                    "target": run.get("target"), "flow": run.get("flow"), "own": own,
                    "base_sha": run.get("base_sha")}
        made = self._set_up.get(run["id"])
        if made and os.path.isdir(made["cwd"]):
            # The last try made it, and failed at something after it.
            return dict(made)
        got = await self.docs.make_checkout(run["id"], run["title"], run["space"], again=run)
        where = {name: got.get(name)
                 for name in ("cwd", "branch", "repo", "target", "flow", "own", "base_sha")}
        if cwd:
            # Its checkout was removed once its work was saved. The
            # conversation is Claude Code's own and carries on; the files
            # start again from where its work was saved.
            self.list.append("run.checkout", run=run["id"], body=where)
            where["again"] = True
        self._set_up[run["id"]] = dict(where)
        return where

    async def _launch_agent(self, run: dict[str, Any], *, resume: bool, prompt: str | None,
                            codex_session: str | None = None, fresh: bool = False) -> None:
        run_id, space = run["id"], run["space"]
        engine = agents.engine_of(run.get("engine"))
        if engine == "codex" and resume and not codex_session and not fresh:
            # Until 27 October 2026 this was a new Codex, told only that it
            # had been started again: a run closed and then asked what it had
            # done opened a blank terminal that knew nothing (fr_21b395a23dcf).
            codex_session = self._codex_conversation(run)
            if not codex_session:
                raise RunError("Codex never said which conversation it was, so it could not "
                               "be carried on, and no new one was started in its place")
        if codex_session:
            self._codex_resuming.add(run_id)
        pays = billing.billing_of(engine, run.get("billing"))
        if pays == billing.API and not self.p.api_key.available():
            # Never the subscription instead: the person asked for the key.
            raise RunError("it is to be billed to the OpenAI API key, and no key has reached "
                           "the program, so it was not started and nothing was billed")
        if engine == "codex" and pays == billing.SUBSCRIPTION and _codex_signed_in(self._home(run)) is False:
            # Without its login Codex opens on its "Sign in with ChatGPT" screen and waits there, sends
            # no hook, and was stopped a minute later as "ungoverned": every nightly refactoring run in
            # the containers from 1 to 5 November 2026 ended that way, saying nothing of the reason.
            # Since 6 November 2026 it says one line, with where the button is, and the phone is
            # told once until Codex is signed in again (codex_signin.py), not once a run.
            self.p.codex_signin.tell_lost()
            raise RunError(codex_signin.needs_line(self.s.public_url))
        if engine == "codex" and pays == billing.SUBSCRIPTION:
            # Whatever account is signed in through Connections is the one that runs, whatever
            # its plan or workspace. From 9 to 10 November 2026 a run was refused here when the
            # signed-in workspace was not the one chosen beside the sign-in, and a "prolite" plan
            # was never recognised as either, so every subscription run failed. A workspace still
            # held from then is let go, so Codex itself never refuses the account signed in.
            with contextlib.suppress(OSError):
                subscriptions.release(self._home(run))
        where = await self._checkout(run)
        cwd, branch = where["cwd"], where["branch"]
        remade = bool(where.pop("again", False))
        if not resume:
            await self._hand_boxes(run, cwd)
        key = self._key_for(run_id)
        settings_path = f"{where['own']}/settings.json"
        if engine == "claude":
            settings = agents.hook_settings(run_id, key, self.s.hook_url,
                                            long_timeout=self.s.hook_timeout, access=self.s.access)
            model = run.get("model") or self.s.model
            if agents.is_local_model(model):
                # A model of the person's own server, asked through Rouh (`rouh/local_runs.py`):
                # no cloud key or sign-in is used for this run.
                try:
                    settings["env"] = agents.local_model_env(model, self.s.rouh_url, run_id)
                except RuntimeError as exc:
                    raise RunError(str(exc)) from None
            await self.docs.write(settings_path, json.dumps(settings, indent=2), mode="600", space=space)
        # What the brief says about who the run works as and where its work
        # is saved.
        told = {"access": self.s.access,
                "user": self.s.space(space).user or pwd.getpwuid(os.getuid()).pw_name,
                "target": where["target"], "flow": where["flow"], "engine": engine}
        # The agent instructions first, before anything else the run is told:
        # read from Rouh's database as it starts (`_instructions`).
        append = await self._instructions(run) or None
        if resume and remade and branch:
            # Its conversation remembers the checkout it had, which is gone.
            fresh = (f"# Your checkout is a new one\n\nYour earlier checkout was taken away once its work was "
                     f"saved. {cwd} is a fresh checkout of the repository, on the branch {branch}, made from "
                     f"what is on {where['target']} now, your earlier work included. Work and commit there; "
                     f"make no other checkout for it.")
            append = f"{append}\n\n---\n\n{fresh}" if append else fresh
        if run.get("interactive"):
            # The person's own session: they type every prompt, so how the run
            # works is added to Claude Code's own instructions instead.
            told_how = agents.session_brief(space=space, run_id=run_id, cwd=cwd,
                                            branch=branch,
                                            code_repo=str(Path(self.s.spaces_dir) / "rouh"),
                                            **told)
            append = f"{append}\n\n---\n\n{told_how}" if append else told_how
            if resume and run.get("session_id") and not await self._never_saved(run, engine, cwd):
                session, resume_id = None, run["session_id"]
            else:
                session, resume_id = str(uuid.uuid4()), None
            first = prompt
        elif resume and not await self._never_saved(run, engine, cwd):
            session, resume_id = None, run.get("session_id")
            first = prompt or agents.RESTARTED
        else:
            brief = agents.compose_brief(run["brief"], space=space,
                                         surface=run.get("surface"), run_id=run_id, cwd=cwd,
                                         branch=branch, signups=bool(run.get("signups")),
                                         code_repo=str(Path(self.s.spaces_dir) / "rouh"),
                                         **told)
            brief_path = f"{where['own']}/brief.md"
            await self.docs.write(brief_path, brief, mode="600", space=space)
            session, resume_id = str(uuid.uuid4()), None
            first = agents.first_prompt(brief, brief_path)
            if resume and prompt:
                # Carried on with something to say, but from the start: it is said after the brief.
                first = f"{first}\n\n{prompt}"
        mcp_config = await self.docs.seed_trust(cwd, bypass=self.s.access == "full",
                                                space=space, engine=engine)
        if engine == "codex":
            # Codex has no flag for extra instructions and no setting for a
            # file of them, so how this run works is given to it as the answer
            # to its SessionStart hook, which puts it in front of the model as
            # a developer message. It is kept here until that hook arrives.
            self._context[run_id] = append or ""
            args = agents.codex_args(
                model=run.get("model") or self.s.codex_model, run_id=run_id,
                hook_url=self.s.hook_url, poster=str(self.s.codexhook_path),
                python=self.s.asuser_python, prompt=first,
                long_timeout=self.s.hook_timeout, access=self.s.access,
                effort=run.get("effort") or self.s.agent_effort(engine), billing=pays,
                api_base_url=self.s.codex_api_base_url, resume_session=codex_session,
                browser_port=int(run.get("browser_port") or 0), mcp_config=mcp_config)
        else:
            args = agents.claude_args(
                model=run.get("model") or self.s.model, settings_path=settings_path,
                session_id=session, resume=resume_id, run_id=run_id, prompt=first,
                debug_file=f"{where['own']}/claude-debug.log" if self.s.claude_debug else None,
                access=self.s.access, effort=run.get("effort") or self.s.agent_effort(engine),
                mcp_config=mcp_config, append_system_prompt=append)
        key_file = ""
        if engine == "codex" and pays == billing.API:
            # The key goes to the run through a file of its own user's, mode
            # 600, which asuser.py reads and deletes before Codex starts: it is
            # never an argument, and never an entry in the list.
            key_file = f"{where['own']}/{billing.KEY_FILE}"
            await self.docs.write(key_file, self.p.api_key.get(), mode="600", space=space)
        if not resume:
            self.list.append("run.started", run=run_id,
                             body={**where, "session_id": session, "engine": engine,
                                   "billing": pays})
        self.list.append("run.credentials", run=run_id,
                         body={"stamp": self._credential_stamp(run)})
        hardware = await self._hardware(run)
        await self._hold(run_id, self.docs.agent_argv(run_id, cwd, args, space=space,
                                                      engine=engine, hook_key=key,
                                                      api_key_file=key_file,
                                                      browser_port=int(run.get("browser_port") or 0),
                                                      hardware=hardware))
        if engine == "codex":
            self._spawn(self._prove_governed(run_id))

    async def _hand_boxes(self, run: dict[str, Any], cwd: str) -> None:
        """Put the boxes the person handed this run in its folder, before the agent starts.

        Collected from Rouh once, with the key the run was started with (``agents.collect_boxes``),
        and written as the run's own user at ``.secrets/box-<n>`` (``sealed.py``). What is in them
        is held here only for as long as that takes, and never written to the list or a log. A run
        that cannot have its boxes is not started: it would go on without what it was told it has.
        """
        run_id, boxes = run["id"], run.get("boxes") or []
        if not boxes or run.get("boxes_handed"):
            return
        key = self._box_keys.pop(run_id, "")
        if not key:
            raise RunError("it was handed boxes, and the key to collect them was lost when the "
                           "program started again before the run did; ask for it again")
        got = await asyncio.to_thread(agents.collect_boxes, self.s.rouh_url, key=key, run_id=run_id)
        try:
            written = await self.docs.put_secrets(cwd, got, space=run["space"])
        except DocumentsError as exc:
            # Not tried again: Rouh gives a box out once, and its key is used.
            raise RunError(str(exc)) from None
        finally:
            got.clear()
        self.list.append("run.boxes", run=run_id, body={
            "what": "handed", "written": written,
            "numbers": [int(b.get("number") or 0) for b in boxes]})

    async def _shred_boxes(self, run: dict[str, Any]) -> None:
        """Shred the boxes handed to a run that has ended, and tell Rouh. Never raises."""
        run_id = run["id"]
        self._box_keys.pop(run_id, None)
        if not run.get("boxes") or run.get("boxes_shredded"):
            return
        cwd = run.get("cwd")
        got: dict[str, Any] = {"shredded": 0, "scrubbed": 0}
        try:
            if cwd and os.path.isdir(os.path.dirname(cwd.rstrip("/")) or "/"):
                # The program's own record of the run's terminal first: only the program can
                # write it, and only the run's user can read the boxes (`sealed.py`).
                held = await self.docs.read_secrets(cwd, space=run["space"])
                try:
                    if held:
                        tty = self.p.terminals.folder(run_id) / "tty.log"
                        await asyncio.to_thread(sealed.scrub, str(tty), held)
                finally:
                    held.clear()
                got = await self.docs.shred_secrets(cwd, space=run["space"],
                                                    scrub=[str(run.get("transcript") or "")])
                if not got.get("ok", True):
                    log.warning("run %s: its boxes could not be shredded: %s", run_id,
                                got.get("reason"))
                    return
        except Exception:  # noqa: BLE001 - tried again by the sweep
            log.exception("run %s: its boxes could not be shredded", run_id)
            return
        self.list.append("run.boxes-shredded", run=run_id, body={
            "shredded": int(got.get("shredded") or 0), "scrubbed": int(got.get("scrubbed") or 0)})
        try:
            await asyncio.to_thread(agents.boxes_ended, self.s.rouh_url, run_id=run_id)
        except Exception as exc:  # noqa: BLE001 - the files are gone either way
            log.warning("run %s: Rouh could not be told its boxes were shredded (%s)", run_id, exc)

    async def boxes_sweep(self) -> None:
        """Every ended run whose boxes were never shredded: after a restart, and now and then."""
        for run in list(self.views.runs.values()):
            if run["state"] in ENDED and run.get("boxes") and not run.get("boxes_shredded"):
                await self._shred_boxes(run)

    async def _hardware(self, run: dict[str, Any]) -> list[str]:
        """The machine's hardware this run may use, from Rouh as it starts (`one/hardware.py`):
        ["gpu"] for the owner's own run while the switch is Unrestricted, else nothing. Asked only
        when the worker has a graphics card; a Rouh that does not answer gives nothing, so the run
        is locked out of the card. Said in the list either way."""
        from . import hardware

        if not hardware.nodes():
            return []
        run_id = run["id"]
        try:
            got = await asyncio.to_thread(agents.fetch_hardware, self.s.rouh_url, run_id=run_id)
            given, why = [g for g in got.get("hardware") or [] if g == hardware.GPU], str(got.get("why") or "")
        except Exception as exc:  # noqa: BLE001 - fails closed: no card, and said
            given, why = [], f"Rouh could not be asked ({exc})"[:300]
        self.list.append("run.hardware", run=run_id, body={
            "what": "given the graphics card" if given else "locked out of the graphics card",
            "given": given, "why": why})
        return given

    async def _instructions(self, run: dict[str, Any]) -> str:
        """The agent instructions this run starts with, from Rouh, and where they came from.

        Asked of Rouh each time a run is started or started again, so a change
        on its Agent instructions page reaches the very next run. When Rouh
        does not answer, the copy the last run was given, said so in the list;
        with none, the run starts without them, said so too. Never a reason
        not to start a run.
        """
        run_id = run["id"]
        try:
            text = await asyncio.to_thread(agents.fetch_instructions, self.s.rouh_url,
                                           run_id=run_id, task=str(run.get("task") or ""))
            source = "rouh"
            self._last_instructions = text
        except Exception as exc:  # noqa: BLE001 - said in the list, and the run still starts
            text, source = self._last_instructions, ("the last copy" if self._last_instructions
                                                     else "none")
            log.warning("run %s: the agent instructions could not be read from Rouh (%s); %s",
                        run_id, exc, "it is given the last copy" if text else "it starts without them")
            self.list.append("run.instructions", run=run_id, body={
                "what": ("started with the last agent instructions Rouh gave"
                         if text else "started without agent instructions"),
                "why": str(exc)[:300], "from": source, "chars": len(text)})
            return text
        self.list.append("run.instructions", run=run_id, body={
            "what": f"started with Rouh's agent instructions, {len(text):,} characters",
            "from": source, "chars": len(text)})
        return text

    async def _prove_governed(self, run_id: str) -> None:
        """Stop a Codex run that has not shown its hooks are live.

        Codex will not run a hook a person has not told it to trust, and it
        says nothing when it skips one: on this server on 17 September 2026 a
        Codex run started with the program's hooks and without
        ``--dangerously-bypass-hook-trust`` ran its command, wrote its file and
        reported success, having asked the program nothing. The program passes
        that flag, and this is what stops the flag from being the only thing in
        the way: SessionStart is the first hook Codex sends, so a run that has
        not sent one by now is a run whose hooks are not running, and a run
        whose hooks are not running has none of the program's rules. It is
        stopped rather than left going.

        Claude Code needs none of this. Its hooks are in the settings file the
        program writes and hands it on its own command line, and nothing can
        switch them off.
        """
        await asyncio.sleep(self.s.codex_handshake)
        run = self.views.runs.get(run_id)
        if run is None or run["state"] in ENDED or run_id in self._session_seen:
            return
        if self.p.terminals.get(run_id) is None:
            return  # it has gone already, and its going was dealt with then
        self.list.append("run.ungoverned", run=run_id, body={
            "engine": "codex", "waited": self.s.codex_handshake,
            "why": ("Codex did not send its SessionStart hook, so the program cannot tell "
                    "whether its rules are running. A run the program cannot decide for is "
                    "not left going.")})
        await self.stop(run_id, by="the program", source="the program's Codex hook check",
                        why="Codex did not send its SessionStart hook")

    async def _launch_shell(self, run: dict[str, Any]) -> None:
        run_id = run["id"]
        where = await self._checkout(run)
        self.list.append("run.started", run=run_id, body=where)
        hardware = await self._hardware(run)
        await self._hold(run_id, self.docs.shell_argv(run_id, where["cwd"], space=run["space"],
                                                      hardware=hardware))

    async def _hold(self, run_id: str, argv: list[str]) -> None:
        self._given_terminal.add(run_id)  # from here on it may be at work: never started a second time
        most = self.p.scheduler.run_memory_max()
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/"),
               "LANG": "C.UTF-8", "TERM": "xterm-256color",
               # What the holder writes onto this run's own cgroup, so that a
               # run that leaks is the thing that dies for it and not the
               # program nor the run beside it (holder.Holder._ceiling).
               "ONE_RUN_MEMORY_MAX": str(most)}
        if 0 < most < self.s.run_memory_max:
            env["ONE_RUN_MEMORY_FROM"] = "worker"
        # A world a test stands up gives its agents a home of its own
        # (tests/dev_server.py), and the agent has to be given it too. Until
        # 24 September 2026 only the program's own calls of asuser.py were,
        # so every stand-in agent in every world wrote into the real home,
        # and the Read tab, which reads the transcript where the world's home
        # says it is, found none. On the server this is never set: sudo gives
        # asuser.py the run's user's own home.
        if os.environ.get("ONE_ASUSER_HOME"):
            env["ONE_ASUSER_HOME"] = os.environ["ONE_ASUSER_HOME"]
        # In the containers a run's only way out is the key proxy, and its only way to Rouh the key
        # Rouh made for the worker (one/asuser.py, PASSED_ON). On the server sudo, between here and
        # the run, takes them off again, and the program's own environment has none of them anyway.
        from .asuser import PASSED_ON

        env.update({name: os.environ[name] for name in PASSED_ON if os.environ.get(name)})
        terminal = await self.p.terminals.start(run_id, argv, cols=self.s.cols, rows=self.s.rows,
                                                env=env)
        terminal.on_exit = self._on_exit
        if terminal.exit is not None and not terminal.connected:
            await self._on_exit(terminal, terminal.exit)
        elif run_id in self.stopping or self._run(run_id).get("close_wanted"):
            # Asked to end while it was starting, when there was no terminal
            # to ask yet. It is asked now, or it would go on for good.
            self.stopping.setdefault(run_id, self._run(run_id).get("close_wanted") or "stopped")
            self._close(run_id, terminal)

    def _key_for(self, run_id: str) -> str:
        key = self.keys.get(run_id)
        if not key:
            key = secrets.token_urlsafe(18)
            self.keys[run_id] = key
            path = self.p.terminals.folder(run_id) / "hook.key"
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write(key)
        return key

    # -- starting again as it now is ---------------------------------------------------------

    def _start_again(self, run_id: str, *, by: str, codex_session: str | None, prompt: str,
                     why: str, credentials: bool = False) -> None:
        """Ask Codex to leave at its prompt, then start it again as it now is.

        Never mid-request: the run is paused on a question, at its prompt,
        because the turn it was on has already ended.
        """
        how = {"codex_session": codex_session, "prompt": prompt, "why": why, "by": by, "credentials": credentials}
        terminal = self.p.terminals.get(run_id)
        if terminal is None:
            self._relaunch(run_id, how)
            return
        self.switching[run_id] = how
        self._spawn(self._see_claude_out(run_id, terminal))

    def _relaunch(self, run_id: str, how: dict[str, Any]) -> None:
        self.list.append("run.restarted", run=run_id, by=how.get("by") or "program",
                         body={"why": how["why"], "billing": True, "credentials": bool(how.get("credentials"))})
        self._spawn(self.launch(run_id, resume=True, prompt=how["prompt"],
                                codex_session=how.get("codex_session"),
                                fresh=not how.get("codex_session") and not how.get("credentials")))
