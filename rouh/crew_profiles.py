"""How a crewmate is run: the two modes, and the worker profiles.

A mode (`MODES`) is a permission mode, a set of deny rules and what the worker is told about its limits. A profile
(`WorkerProfile`) is who a job runs as, and where, when that is not the manager's default. With them is the check that
a worker can be started as the user it names (`_cannot_run_as`), and reading a flag off a command line.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


# --------------------------------------------------------------------------------------
# Modes
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ModeSpec:
    """One named way of running a crewmate.

    ``permission_mode``   value for ``claude --permission-mode``
    ``extra_flags``       further flags, each already split into argv elements
    ``deny``              ``permissions.deny`` rules written into the settings file
    ``instructions``      appended to the prompt so the model knows its own limits
    """

    name: str
    summary: str
    permission_mode: str | None
    extra_flags: tuple[str, ...] = ()
    deny: tuple[str, ...] = ()
    instructions: str = ""

    def claude_flags(self) -> list[str]:
        flags: list[str] = []
        if self.permission_mode:
            flags += ["--permission-mode", self.permission_mode]
        flags += list(self.extra_flags)
        return flags


_PUSH_DENY = (
    "Bash(git push:*)",
    "Bash(git push)",
    "Bash(git remote:*)",
)
_PR_DENY = (
    "Bash(gh:*)",
    "Bash(gh pr:*)",
    "Bash(glab:*)",
)
#: Pushing, for the mode whose work goes to main. Since cards 488 and 489
#: `land.sh` is the only thing allowed to push there, and a rule the model is
#: merely told is a rule a model can talk itself round, so this is the rule it
#: cannot: the script's own push happens inside the script, which Claude Code
#: sees as one `Bash(./land.sh)` call.
_MAIN_PUSH_DENY = (
    "Bash(git push:*)",
    "Bash(git push)",
)

#: The two ways a worker here runs, and the only two (Petar, 19 November 2026:
#: "Delete the ones we don't use"). A job on this server is a run of the one
#: program, under its rules (`runs.ONE_POLICY`), not a worker here, so the
#: crew has no mode for it. "safe", "local-only", "direct-pr" and "yolo" went
#: that day; a row still carrying one is read as `RETIRED_MODES` says.
MODES: dict[str, ModeSpec] = {
    "auto": ModeSpec(
        name="auto",
        summary=(
            "Runs unattended. Claude Code decides what is safe to do on its own, "
            "so it does not stop to ask. Still cannot push or open a pull request."
        ),
        permission_mode="auto",
        deny=_PUSH_DENY + _PR_DENY,
        instructions=(
            "Nobody is watching and nothing will stop to ask you. Work to the end of "
            "the task. You may read, write and run commands inside this workspace. "
            "You must not push to any remote and you must not open a pull request. "
            "If you hit something you genuinely cannot decide, stop and write down "
            "what the choice is and what you would need to make it."
        ),
    ),
    "self": ModeSpec(
        name="self",
        summary=(
            "Rouh working on its own repository. No prompts, and its work does "
            "reach main, because a change that cannot land is a change that "
            "cannot be deployed. It lands through land.sh, never by pushing."
        ),
        permission_mode="bypassPermissions",
        deny=_MAIN_PUSH_DENY,
        instructions=(
            "You are changing Rouh itself, the assistant that started you. Nobody "
            "is watching and nothing will stop to ask.\n"
            "\n"
            "Work in this order and do not skip a step:\n"
            "1. Read the code around what you are changing before changing it.\n"
            "2. Make the change.\n"
            "3. Prove it yourself. There are no committed tests in this repository "
            "and no suite to run: drive the running app in a real browser over "
            "Playwright MCP, and write and run whatever Python check the logic "
            "needs. AGENTS.md there says how.\n"
            "4. Leave what you wrote to prove it out of the commit. No test file "
            "goes back into this repository.\n"
            "5. Commit with a message that says what changed and why.\n"
            "6. End with `./land.sh`, which is the only thing allowed to push to "
            "main. Never `git push` yourself. It replays your work over whatever "
            "landed on main while you worked, one job at a time, pushes it, and "
            "then deploys it and waits for the machine to be serving the commit "
            "it pushed. Read its last line: landing includes deploying, and a "
            "change that is on main and not live is not done. "
            "If it says your work collides with something, it hands you both "
            "sides and what to do: read that, reconcile the intent rather than "
            "the text, prove it in the browser again, and run `./land.sh` "
            "again.\n"
            "\n"
            "Then stop and say what you changed, in plain language, in one or two "
            "sentences. Somebody will read that out loud.\n"
            "\n"
            "If you cannot get the change right, do not push. Say what is wrong and "
            "what you would need. A broken push takes the assistant down, and the "
            "assistant is how anyone would ask you to fix it."
        ),
    ),
}

#: The modes taken out on 19 November 2026, and the mode a job that carried one
#: runs under if it is ever started again (a restart, a retry). Each of the four
#: was a worker here that did not push; "auto" is that, unattended.
RETIRED_MODES: dict[str, str] = {
    "safe": "auto",
    "local-only": "auto",
    "direct-pr": "auto",
    "yolo": "auto",
}


def mode_now(mode: str | None) -> str:
    """The mode a job runs under today: its own, or what a retired one became."""
    name = str(mode or "").strip().lower()
    if name in MODES:
        return name
    return RETIRED_MODES.get(name, "auto")


@dataclass(frozen=True)
class WorkerProfile:
    """Who a job runs as, and where, when that is not the manager's default.

    The default worker is the ``rouh`` user, in a worktree under the crew
    workspace, on Rouh's own API key. A job in the person's assistant
    workspace differs on every one of those: it runs as the
    ``assistant`` user, in that user's repository, on the person's Claude
    subscription. A profile names those differences once, and a spawn that asks
    for it by name gets all of them together.

    ``run_as`` / ``run_home``  the Linux user the job runs as, and its home
    ``worktrees_dir``         where the job's own checkout is made
    ``git_user``              run git as this user. The repository is theirs, so
                              git refuses root ("dubious ownership"), and a push
                              needs their key
    ``unset_env``             taken out of what the job can see. The API key has
                              to go: Claude Code prefers a key to the
                              subscription whenever both are present
    ``extra_flags``           appended to the claude command line
    ``base``                  what a new branch starts from, fetched first
    ``instructions``          appended to the job's brief
    ``given_repo`` / ``own_checkout``  a job given ``given_repo`` makes its
                              worktree from ``own_checkout``, ``git_user``'s own
                              checkout of the same repository. The person's
                              workspace Rouh serves is root's, and git run as
                              ``git_user`` refuses it ("dubious ownership") and
                              could not write a worktree into it if it did not
    """

    name: str
    run_as: str | None = None
    run_home: str | None = None
    worktrees_dir: Path | None = None
    git_user: str | None = None
    unset_env: tuple[str, ...] = ()
    extra_flags: tuple[str, ...] = ()
    base: str | None = None
    instructions: str = ""
    given_repo: str | None = None
    own_checkout: str | None = None


def _running_as_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _user_exists(name: str) -> bool:
    try:
        import pwd

        pwd.getpwnam(name)
        return True
    except (KeyError, ImportError):
        return False


def _cannot_run_as(user: str | None) -> str | None:
    """Why a worker cannot be started as this user, or None when it can.

    Asked before anything is made, because the launch itself cannot say it:
    `runuser` prints one line and exits, and the window goes with it. From
    22 September 2026, when the machine's `jarvis` user was renamed `rouh`,
    every worker was started as a user that no longer existed and died in the
    same second, with nothing written anywhere a person would look. Refusing
    here turns that into a sentence the person is told.
    """
    if not user:
        return None
    if not _user_exists(user):
        return (f"A worker cannot be started as the user {user!r}: there is no such user "
                "on this machine, so nothing was started. ROUH_CREW_USER names the user "
                "workers run as.")
    if not _running_as_root():
        return (f"A worker cannot be started as the user {user!r} from here: switching "
                "to another user needs root, and Rouh is not running as root, so nothing "
                "was started. Leave ROUH_CREW_USER blank to run workers as Rouh's own "
                "user.")
    return None


def _skips_permissions(spec: ModeSpec) -> bool:
    """True for a mode that runs with Claude Code's permission checks off."""
    return (spec.permission_mode == "bypassPermissions"
            or "--dangerously-skip-permissions" in spec.extra_flags)


def _flag_value(argv: Sequence[str], flag: str) -> str:
    """What a command line gives a flag, as "--flag value" or "--flag=value";
    the last one wins, as it does for Claude Code, and "" when it is not there."""
    found = ""
    for i, part in enumerate(argv):
        if part == flag and i + 1 < len(argv):
            found = argv[i + 1]
        elif part.startswith(flag + "="):
            found = part[len(flag) + 1:]
    return found


def describe_modes() -> str:
    """One line per mode, for a help command or a spoken answer."""
    return "\n".join(f"{spec.name}: {spec.summary}" for spec in MODES.values())
