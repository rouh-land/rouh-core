"""What a client may have done: the messages that act.

Starting, stopping, answering and talking to runs, adding a space, Rouh's shell and
the robot, one question or a whole chat asked of Claude Code or Codex, and the
sign-ins the runs use.

:class:`Actions` is one part of :class:`one.protocol.Client`, which owns the
connection and checks every message against the rules, with the place the device
was paired as, before a handler here is looked up. Taking a run's keyboard and
pairing a device are not here: they are the connection's own, and stay with it.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import os

from . import billing, codex_signin, rules
from .documents import DocumentsError


class Actions:
    """The acting half of a client's messages, by the name each is sent under."""

    async def _do_add_space(self, m):
        try:
            got = await self.p.documents.add_space(str(m.get("repo") or ""),
                                                   str(m.get("name") or "") or None,
                                                   folder=str(m.get("folder") or ""))
        except DocumentsError as exc:
            raise rules.Refused(str(exc))
        body = {"space": got["name"], **{k: v for k, v in got.items() if k != "name"}}
        self.p.list.append("space.added", by=self.device_id, body=body)
        return body

    async def _do_start(self, m):
        opts = rules.start_options(self.surface or "", m)
        if (opts.get("engine") == "codex" and opts.get("billing") != billing.API
                and not m.get("billing") and codex_signin.prefers_api_key()):
            # The person chose, on the Codex sign-in page, to bill every run of Codex to the
            # OpenAI key; a run that says nothing about billing follows that choice.
            opts["billing"] = billing.API
            if not self.p.api_key.available():
                raise rules.Refused("Codex runs are set to the OpenAI key on the Codex sign-in page "
                                    f"({self.p.codex_signin.page()}), and no key has reached the program, "
                                    "so the run was not started and nothing was billed")
        if not self.p.documents.has_space(opts["space"]):
            raise rules.Refused(f"there is no space called {opts['space']!r}: add it from a "
                                "terminal with one space add owner/name")
        if opts.get("billing") == billing.API and not self.p.api_key.available():
            raise rules.Refused("no OpenAI API key has reached the program, so a run cannot be "
                                "billed to it. Start it on the ChatGPT subscription instead.")
        run_id = self.p.runs.request(opts, by=self.device_id, surface=self.surface or "")
        # Whether it waits its turn, and behind which runs, said in the answer itself so
        # whoever started it can say so at once (Petar, 29 November 2026).
        held = None
        run = self.p.views.runs.get(run_id)
        if run is not None and run.get("kind") == "agent":
            with contextlib.suppress(Exception):
                held = self.p.scheduler.hold(run)
        if held:
            return {"run": run_id, "queued": held[0], "behind": held[1]}
        return {"run": run_id}

    async def _do_stop(self, m):
        # Who asked, in the asker's own words: which tool, in which chat, and why
        # (`Runs.stop`). A device that says nothing is still named, by its id.
        await self.p.runs.stop(self._run_id(m), by=self.device_id,
                               source=str(m.get("from") or self.device_id)[:200],
                               why=str(m.get("why") or "")[:400])
        return {}

    async def _do_archive(self, m):
        """Put a run out of the list's way, or bring it back.

        Putting it away stops it: the person is done with it, so the terminal
        behind it is closed too. Bringing it back starts nothing.
        """
        run = await self.p.runs.archive(self._run_id(m), by=self.device_id,
                                        on=bool(m.get("on", True)))
        return {"run": self._run(run)}

    async def _do_forget(self, m):
        """Forget an ended run for good (`Runs.forget`), or, with `after`, once it has
        ended and that many seconds have gone (`Runs.forget_later`): only from a terminal."""
        if m.get("after") is not None:
            self.p.runs.forget_later(self._run_id(m), by=self.device_id, after=float(m["after"]))
            return {"later": True}
        dropped = await self.p.runs.forget(self._run_id(m), by=self.device_id)
        return {"dropped": dropped}

    async def _do_run_logs(self, m):
        """The terminal logs of runs that ended more than `days` days ago: counted, and removed
        unless `dry` (`Runs.trim_logs`): only from Rouh's own connection, which sends it once the
        owner confirmed the limit on Rouh's page (task 185)."""
        try:
            days = float(m.get("days"))
        except (TypeError, ValueError):
            raise ValueError("say after how many days") from None
        return await self.p.runs.trim_logs(days, dry=bool(m.get("dry", True)), by=self.device_id)

    async def _do_disk_cleanup(self, m):
        """The worker's part of Rouh's nightly clean-up (`Runs.disk_cleanup`, `one/disk_cleanup.py`):
        landed run folders three days on and caches unused two weeks, removed unless `dry`; only from
        Rouh's own connection, which runs the clean-up (`rouh/disk_cleanup.py`)."""
        return await self.p.runs.disk_cleanup(dry=bool(m.get("dry", True)), by=self.device_id)

    async def _do_proof(self, m):
        """What a run saw while it proved its change: its pictures and the screens its design
        check covered (`one/proof.py`); it only reads."""
        return await asyncio.to_thread(self.p.runs.proof, self._run_id(m))

    async def _do_retitle(self, m):
        """Give a run another title, and another brief when one is sent: only from a terminal."""
        self.p.runs.retitle(self._run_id(m), str(m.get("title") or ""), by=self.device_id,
                            brief=m.get("brief"))
        return {}

    async def _do_resume(self, m):
        await self.p.runs.carry_on(self._run_id(m), by=self.device_id)
        return {}

    async def _do_say(self, m):
        how = await self.p.runs.say(self._run_id(m), str(m.get("text") or ""), by=self.device_id,
                                    files=_files_of(m.get("files")))
        return {"how": how}

    async def _do_answer(self, m):
        qid, answer = str(m.get("question") or ""), str(m.get("answer") or "").strip().lower()
        q = dict(self.p.views.questions.get(qid) or {})
        if not self.p.questions.answer(qid, answer, by=self.device_id):
            raise rules.Refused("that question is closed, or the answer was not yes or no")
        # What the answer does, in the words its button said, for whoever
        # answered by voice and has to say it back.
        choices = q.get("choices") or {}
        return {"said": choices.get(answer)} if choices.get(answer) else {}

    async def _do_codex_key(self, m):
        """Rouh hands over the OpenAI API key, for runs of Codex billed to it.

        Held in memory and nowhere else (billing.Key). Nothing about it is
        answered back, written to the list or logged.
        """
        self.p.api_key.give(str(m.get("key") or ""))
        return {"codex_api": self.p.api_key.available()}

    async def _do_shell(self, m):
        """Rouh's shell, in the containers only (one/shell.py): read-only, or the owner's chat's whole one."""
        if os.environ.get("ONE_SHELL_FOR_ROUH") != "1":
            raise rules.Refused("this program does not run Rouh's shell")
        from . import shell

        if m.get("free"):
            # The owner's own chat, while their switch is Unrestricted: Rouh's core decided that
            # (`rouh/tools.py`, `_run_command`), and only its connection may ask (rules "voice").
            text = await asyncio.to_thread(
                shell.run_free, str(m.get("command") or ""), holders=self.p.chat_holders,
                timeout=float(m.get("timeout") or shell.FREE_TIMEOUT), limit=int(m.get("limit") or 8000))
            return {"text": text}
        text = await asyncio.to_thread(shell.run, m.get("stages"), cwd=str(self.p.settings.workspace or ""),
                                       timeout=float(m.get("timeout") or 20), limit=int(m.get("limit") or 4000))
        return {"text": text}

    async def _do_robot_bluetooth(self, m):
        """The robot's Bluetooth, on the robot over the worker's link to it (one/robot.py)."""
        from . import robot

        seconds = m.get("seconds")
        return await asyncio.to_thread(robot.bluetooth, str(m.get("action") or "status"),
                                       str(m.get("name") or ""), bool(m.get("restart")),
                                       float(seconds) if isinstance(seconds, (int, float)) else None)

    async def _do_robot_volume(self, m):
        """How loud the robot speaks, on the robot over the worker's link to it (one/robot.py)."""
        from . import robot

        level = m.get("level")
        return await asyncio.to_thread(robot.volume, str(m.get("action") or "status"),
                                       level if isinstance(level, (int, float)) else None,
                                       str(m.get("which") or ""))

    async def _do_claude_signin(self, m):
        """Rouh's page signs Claude Code in, in the containers (one/claude_signin.py).

        ``do`` is status, start (answers the sign-in page's address), code
        (the code Claude showed), cancel, or api_key with ``on``: Claude Code
        sent through the key proxy, which adds the installation's key.
        """
        return await self.p.claude_signin.handle(str(m.get("do") or "status"), m)

    async def _do_claude_ask(self, m):
        """One question asked of Claude Code on the worker's own Claude sign-in, for a use the
        Models page runs on Claude Code (one/claude_ask.py, Petar, 1 December 2026: Trials).

        ``system``, ``messages`` (Anthropic's shape, pictures and all), ``model``, ``effort`` and
        ``timeout``; answers ``text``, ``model``, ``usage`` and ``list_usd``.
        """
        from . import claude_ask

        return await claude_ask.ask(system=str(m.get("system") or ""), messages=m.get("messages"),
                                    model=str(m.get("model") or ""), effort=str(m.get("effort") or ""),
                                    timeout=float(m.get("timeout") or 300), claude=self.p.settings.claude)

    async def _do_codex_ask(self, m):
        """One question asked of Codex on the worker's own ChatGPT plan sign-in, on the owner's own Rouh when
        its Claude plan cannot answer one of the uses moved onto it (one/codex_ask.py, rouh/codex_plan.py,
        Petar, 20 December 2026, task 182). Never on an API key.

        ``system``, ``messages`` (Anthropic's shape, pictures and all), ``model``, ``effort`` and
        ``timeout``; answers ``text``, ``model``, ``usage`` and ``ms``.
        """
        from . import codex_ask

        return await codex_ask.ask(system=str(m.get("system") or ""), messages=m.get("messages"),
                                   model=str(m.get("model") or ""), effort=str(m.get("effort") or ""),
                                   timeout=float(m.get("timeout") or 300), codex=self.p.settings.codex)

    async def _do_codex_draw(self, m):
        """One picture drawn by ChatGPT's own picture tool on the worker's own ChatGPT plan, for the dream journal
        (one/codex_draw.py, the owner, 31 December 2026). Never on an API key, and nothing of it is kept here.

        ``prompt``, and to change a picture ``image`` (base64) and ``image_type``; answers ``image``,
        ``image_type``, ``usage`` and ``ms``.
        """
        from . import codex_draw

        return await codex_draw.draw(prompt=str(m.get("prompt") or ""), image=str(m.get("image") or ""),
                                     image_type=str(m.get("image_type") or ""),
                                     timeout=float(m.get("timeout") or codex_draw.MOST_SECONDS), codex=self.p.settings.codex)

    async def _do_boxed_job(self, m):
        """A guest's big change to a page, by Claude Code in a box the kernel holds shut, on a scratch copy
        of the page's folder (one/boxed_job.py).

        ``job`` (an id naming its scratch folder; the message's own ``id`` when it is not given), ``connection`` (guest, owner or api), ``user`` (the
        guest's Rouh user, for ``guest``), ``files`` ({path: text}), ``prompt``, ``system``, ``model``,
        ``effort`` and ``timeout``. Answers ``ok``, ``error``, ``said``, ``files`` ({path: text, or None
        when removed}), ``refused``, ``model``, ``usage``, ``list_usd``, ``seconds`` and ``box``.
        """
        from . import boxed_job

        return await boxed_job.run(self.p.settings, job_id=str(m.get("job") or m.get("id") or ""),
                                   connection=str(m.get("connection") or ""), user=str(m.get("user") or ""),
                                   files=m.get("files"), prompt=str(m.get("prompt") or ""),
                                   system=str(m.get("system") or ""), model=str(m.get("model") or ""),
                                   effort=str(m.get("effort") or ""),
                                   timeout=float(m.get("timeout") or boxed_job.DEFAULT_SECONDS))

    async def _do_claude_chat(self, m):
        """One turn of a free chat, on a Claude Code session of its own (one/claude_chat.py, Petar,
        3 December 2026: Free Chat).

        ``chat`` (the chat's id, which names its folder), ``user`` (the Rouh user whose own Claude
        Code folder and subscription it runs on, never anybody else's), ``message`` (Anthropic's content, words
        and pictures), ``session`` (the id to carry on, or none), ``options`` (model, effort, where,
        may, browser), ``system`` (words added to Claude Code's system prompt) and ``timeout``.
        Every word, tool call and tool's end is pushed as ``claude_chat_event`` with ``for`` this
        message's id while it runs; answers the whole turn: ``session``, ``text``, ``model``,
        ``usage``, ``list_usd``, ``fresh``, ``lost``.
        """
        from . import claude_chat

        rid = m.get("id")

        def push(event: dict) -> None:
            self.push({"t": "claude_chat_event", "for": rid, **event})

        options = m.get("options") if isinstance(m.get("options"), dict) else {}
        return await claude_chat.chat(self.p.settings, chat_id=str(m.get("chat") or ""), user=str(m.get("user") or ""),
                                      connection=str(m.get("connection") or "own"),
                                      message=m.get("message"),
                                      session=str(m.get("session") or ""), options=options,
                                      job=str(m.get("job") or ""), docs=self.p.documents,
                                      holders=self.p.free_chat_holders,
                                      system=str(m.get("system") or ""), push=push,
                                      timeout=float(m.get("timeout") or 1800))

    async def _do_claude_live(self, m):
        """A chat answered by a live Claude Code session (one/claude_live.py): ``do`` is ``turn`` (the
        fields of ``claude_chat``, the session kept running after it, events pushed as
        ``claude_live_event``), ``warm`` (its process started before its message), ``steer`` (a message folded into
        the answer being written), ``unsteer`` (such a message taken back before it is read), ``btw`` (a side
        question on a fork of the session), ``call`` (one tool call as the
        session's record keeps it), ``held`` (the chats whose work is not on main), ``land`` (one of them
        landed again, its session merging what collides), ``status``, ``list`` (the live sessions) or ``close`` (``chats``, or
        every one of ``user``'s): what turning Rouh's switch off does, so they go at once."""
        from . import claude_live

        pool = getattr(self.p, "_claude_live", None)
        if pool is None:
            pool = self.p._claude_live = claude_live.Pool(self.p.settings, self.p.documents,
                                                          self.p.free_chat_holders)
        do = str(m.get("do") or "turn")
        user, chat = str(m.get("user") or ""), str(m.get("chat") or "")
        if do == "list":
            return {"sessions": pool.listing(user)}
        if do == "close":
            # ``forget`` for a deleted chat (its prompt's file goes too), ``now`` to stop an answer under way.
            chats = [str(c) for c in m.get("chats") or []] if isinstance(m.get("chats"), list) else []
            return {"closed": await pool.close(user=user, chats=chats, why=str(m.get("why") or ""),
                                               forget=bool(m.get("forget")), now=bool(m.get("now")))}
        if do == "steer":
            # A message sent while the chat's answer is being written, folded into it (`Pool.steer`).
            return {"taken": await pool.steer(chat_id=chat, user=user, message=m.get("message"),
                                              uid=str(m.get("uid") or ""))}
        if do == "unsteer":
            # Such a message taken back, while Claude Code has not read it (`Pool.unsteer`).
            return {"gone": await pool.unsteer(chat_id=chat, user=user, uid=str(m.get("uid") or ""))}
        if do == "call":
            # One tool call of the chat, whole, for its own view on the page (`rouh/call_detail.py`).
            from . import claude_chat

            return await asyncio.to_thread(claude_chat.call_kept, self.p.settings, chat_id=chat, user=user,
                                           connection=str(m.get("connection") or "own"),
                                           session=str(m.get("session") or ""), call=str(m.get("call") or ""))
        if do == "status":
            return pool.status_of(chat_id=chat, user=user)
        if do == "warm":
            # The chat's process started before its message: the chat just opened, or the next new one
            # (`Pool.warm`, task 232).
            options = m.get("options") if isinstance(m.get("options"), dict) else {}
            return await pool.warm(chat_id=chat, user=user, connection=str(m.get("connection") or "own"),
                                   session=str(m.get("session") or ""), options=options, job=str(m.get("job") or ""),
                                   system=str(m.get("system") or ""), why=str(m.get("why") or "open"))
        if do == "held":
            # The chats whose committed work is not on main, for the core to land again (`rouh/chat_landings.py`).
            return {"held": await pool.held()}
        if do not in ("turn", "btw", "land"):
            raise rules.Refused(f"claude_live has no step called {do!r}")
        rid = m.get("id")

        def push(event: dict) -> None:
            self.push({"t": "claude_live_event", "for": rid, **event})

        options = m.get("options") if isinstance(m.get("options"), dict) else {}
        if do == "land":
            return await pool.land_held(chat_id=chat, user=user, session=str(m.get("session") or ""), options=options,
                                        job=str(m.get("job") or ""), system=str(m.get("system") or ""), push=push,
                                        timeout=float(m.get("timeout") or 1800))
        if do == "btw":
            return await pool.btw(chat_id=chat, user=user, connection=str(m.get("connection") or "own"),
                                  message=m.get("message"), session=str(m.get("session") or ""), options=options,
                                  push=push)
        return await pool.turn(chat_id=chat, user=user,
                               connection=str(m.get("connection") or "own"), message=m.get("message"),
                               session=str(m.get("session") or ""), options=options, job=str(m.get("job") or ""),
                               system=str(m.get("system") or ""), push=push,
                               timeout=float(m.get("timeout") or 1800), history=str(m.get("history") or ""))

    async def _do_claude_account(self, m):
        """A Rouh user's own Claude subscription for Free Chat (one/claude_chat.py `Account`): ``do`` is
        status, start (Claude Code's own ``claude auth login`` in their own folder), send (one line
        typed at its prompt), cancel or logout. Answers whether it is connected, to which plan, and what
        Claude Code printed. Nothing that passes through is logged or kept."""
        from . import claude_chat

        account = getattr(self.p, "_claude_accounts", None)
        if account is None:
            account = self.p._claude_accounts = claude_chat.Account(self.p.settings)
        return await account.handle(str(m.get("user") or ""), str(m.get("do") or "status"), str(m.get("line") or ""),
                                    connection=str(m.get("connection") or "own"))

    async def _do_codex_signin(self, m):
        """Rouh's page signs Codex in with a ChatGPT plan, in the containers (one/codex_signin.py).

        ``do`` is status, start (answers the address and the one-time code), cancel, logout,
        test (one trivial run), or api_key with ``on``: the person's own choice of billing
        every run of Codex to the OpenAI key instead.
        """
        return await self.p.codex_signin.handle(str(m.get("do") or "status"), m)


def _files_of(raw) -> list[tuple[str, str, bytes]]:
    """The files a ``say`` carries: each {"name", "type", "data"}, data in base64.

    Rouh sends the pictures a person asked it to hand to a run this way,
    because the folder it keeps them in is one no run can read.
    """
    if not raw:
        return []
    if not isinstance(raw, list):
        raise ValueError("files has to be a list")
    out = []
    for one in raw:
        if not isinstance(one, dict):
            raise ValueError("each file has to be a name, a type and its data")
        try:
            data = base64.b64decode(str(one.get("data") or ""), validate=True)
        except ValueError:
            raise ValueError(f"{one.get('name') or 'a file'} did not arrive whole") from None
        out.append((str(one.get("name") or ""), str(one.get("type") or ""), data))
    return out
