"""Starting work, once, for every way of asking for it.

There were four verbs - `assistant_job`, `delegate_task`, `improve_myself`,
`one_start` - and four code paths behind them, and the four paths were the same
path. Every one of them is Claude Code doing a job; what actually differed
between them was two fields:

    workspace   where the work belongs
    policy      under what rules it works

which is exactly what a run row carries (`objects.Run`). So there is one call
here, `start`, and the four are presets over it: a name the spoken model routes
with, a workspace and a policy, and nothing else of their own. The person is
never asked to choose between them and never will be - that is the whole reason
the four names stay on the surface.

What is genuinely particular to one of them stays, and stays as configuration
rather than as a fourth code path: the assistant's job is composed into the
workspace's own words (`assistant_job.compose_task`), a change to Rouh lands
itself with `land.sh`, a job on this server may use sudo. Each of those is a
field of a `Preset` below.

Where a run actually runs
-------------------------

Two transports, and the policy picks between them, because the policy *is* the
difference: a run under the one program's rules is a run of the one program,
and a run under a Claude Code permission mode is a worker here. There is no
third thing to decide.

* **policy "one"** - the one program, in a space of its own. Every tool call it
  makes is decided by `one/rules.py`, which is what the single word "one" says.
* **anything else** - a worker of the crew, in a worktree, under that mode.

A preset may say it would rather be a run of the program (`prefers_one`), and
then the program is asked first and the crew takes it if the program is not
there or will not have it. That is the fallback that has been in place since
D42; it is one branch inside one function now instead of being written out
three times.

The run row is written here
---------------------------

Whichever transport took it, the row goes into the register at once, with the
workspace and the policy this call resolved - so a run exists as a row before
anything else has heard of it, which is what lets it be attached to a task in
the same breath as being started. The feeds (`runs.crew_run`, `runs.one_run`)
go on bringing it up to date afterwards; they write the same two fields from
the same two facts, so nothing can contradict anything.

Two links are written with it, and neither is ownership:

* `from` - which chat asked for it, when one did. A reference, never a hold: a
  run outlives the chat it came from, and deleting that chat leaves the run and
  its diff exactly where they are. Starting it does not make that chat anything
  either: a run started in a loose conversation leaves it a loose conversation,
  because numbered work is made when the person asks for it and at no other
  moment. When the person asked for a task and the run is what made it, the
  chat becomes that task's chat once the work lands
  (`conversations.adopt_made_task`).
* `owns` - only when the caller named an owner. Nothing here gives a run an
  owner by itself: an orphan is legal and is what a run starts as.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from . import events, modeldefaults, objects, owning, runs, saving, start_check, workspace_repo
from .one_client import NOT_RUNNING, OneUnavailable

log = logging.getLogger("rouh.starting")


#: The policy that means the one program's own rules, and the word a row is
#: read back by. `runs.ONE_POLICY` is where it lives; this is the same string.
ONE = runs.ONE_POLICY

#: How long a start waits for what Rouh has just made to reach main, in seconds.
#: A landing is a fetch, a replay and a push; longer than this and the run
#: starts anyway, told where its task is, and land.sh stops a second one.
SAVE_WAIT = 90.0


def with_its_task(brief: str, chat: str) -> str:
    """The brief, and which task it belongs to when it was asked in a task's chat.

    On 22 September 2026 the person said "Make a new task that finds the movies
    we can go to today", in a chat. Rouh made task 56 out of that chat
    and started a job, and the job, told only the request, made a task 56 of its
    own: two tasks, one number, for two days. A run asked for in a task's
    conversation is that task's work, so it is told so, in words that win over
    a request that says to make one, because Rouh already did.
    """
    if not chat:
        return brief
    try:
        from . import conversations

        from . import forks

        # A fork of a task's chat is that task's work too (`forks.task_above`).
        task = conversations.task_of(chat) or forks.task_above(chat)
    except Exception:
        log.debug("which task chat %s is could not be read", chat, exc_info=True)
        return brief
    if task is None or not task.folder:
        return brief
    name = f"task {task.number}, {task.title}" if task.number is not None else task.title
    return (f"{brief}\n\n## The task this belongs to\n\n"
            f"This was asked in the conversation of {name}, and that task already "
            f"exists: `{workspace_repo.in_run(task.folder)}`. It is the task this work belongs "
            "to, even where the request above says to make one, because Rouh made it "
            "when it was asked for. Write what you make for it into that task, as its "
            "next step, and do not make another task for the same work. If the folder "
            "is not in your checkout, run `git pull --rebase origin main` once; if it "
            "is still not there, make it at exactly that path, with that number.")


def _task_in_play(chat: str, owner: tuple[str, str] | None) -> str:
    """The id of the task a run is for: the one it is filed under, else its chat's task."""
    if owner and owner[0] == "task" and owner[1]:
        return str(owner[1])
    if not chat:
        return ""
    try:
        from . import conversations

        from . import forks

        task = conversations.task_of(chat) or forks.task_above(chat)
    except Exception:
        log.debug("which task chat %s is could not be read", chat, exc_info=True)
        return ""
    return str(task.id) if task is not None else ""


def _folder_of_task(task_id: str) -> str:
    """The workspace folder of a task, or "" when there is none to read."""
    if not task_id:
        return ""
    try:
        st = owning.store()
        task = st.get_task(task_id) if st is not None else None
    except Exception:
        log.debug("the folder of task %s could not be read", task_id, exc_info=True)
        return ""
    return task.folder if task is not None else ""


#: The presets that are the person's own work, and so begin with their rules.
#: Not `improve_myself` or `delegate_task`: those change Rouh or this server.
FOR_THE_PERSON = frozenset({"assistant_job", "one_start"})


def for_the_person(spec: "Preset | None", where: dict, workspace: str = "") -> bool:
    """Whether this run is the person's own work: their standing rules go first.

    A preset says it by its name. The Start box, which has none, says it by
    where the run works: the one program's own space, which is the person's
    workspace, or the person's workspace on disk, but never "This server, as
    administrator", which is the same space under another name.
    """
    if spec is not None:
        return spec.name in FOR_THE_PERSON
    if str(workspace or "").strip() == "server":
        return False
    if where.get("policy") == ONE:
        # A run of the program works in the space it is sent, and in the
        # person's own when it is sent none.
        return where.get("space") in ("", "assistant")
    return bool(where.get("path")) and where.get("path") == _assistant_repo()


def _assistant_repo() -> str:
    from .config import config

    return str(getattr(config, "assistant_repo", "") or "")


def _with_rules(brief: str, chat: str, task: str) -> str:
    """The brief with the standing rules read now in front of it; the brief alone when that fails."""
    try:
        from . import rules

        return rules.with_rules(brief, chat_id=chat, task_id=task)
    except Exception as exc:  # noqa: BLE001 - a run is never held back for its rules
        log.warning("the standing rules could not be put in front of a run's brief: %s", exc, exc_info=True)
        return brief


class CannotStart(RuntimeError):
    """Nothing took the job, and the message is the sentence to say."""


@dataclass(frozen=True)
class Preset:
    """One of the four surface names, as the two fields that actually differ.

    `workspace` is worked out from the configuration when the run starts, so a
    machine with no copy of the person's workspace says so rather than starting
    a job in the wrong place.
    """

    #: The tool's name, which is also what the register's `title` falls back to.
    name: str
    #: Which attribute of the configuration names the workspace on disk. Empty
    #: means the job has no repository and gets a scratch directory.
    repo_from: str = ""
    #: The one program's space for this preset, when it may be a run of the
    #: program at all.
    space: str = ""
    #: The policy it runs under: "one" for a run that can only be the one
    #: program's, else the mode a worker of the crew runs under if the program
    #: does not take it.
    policy: str = "auto"
    #: The crew's worker profile, when this preset has one of its own.
    profile: str = ""
    #: The line the card shows while it starts.
    detail: str = "being set up"
    #: What the model is told when the program took it, and when the crew did.
    note_one: str = ""
    note_crew: str = ""
    #: What the brief becomes. The assistant's is composed into the workspace's
    #: own words; everything else is sent as it was written.
    compose: Callable[[str], str] | None = field(default=None, repr=False)


def _assistant_brief(brief: str) -> str:
    from .assistant_job import compose_task

    return compose_task(brief)


#: The four, and the whole of what makes them four. Read down the `space`,
#: `repo_from` and `policy` columns: that is the entire difference between them.
PRESETS: dict[str, Preset] = {
    "assistant_job": Preset(
        name="assistant_job",
        repo_from="assistant_repo",
        space="assistant",
        # Auto: Claude Code's own reviewer approves each step, so the
        # job runs unattended and the riskiest steps stop and ask, which Rouh
        # reads out. It cannot push either; landing does that.
        policy="auto",
        profile="assistant",
        compose=_assistant_brief,
        note_one="It is a run of the one program.",
        note_crew="",
    ),
    "delegate_task": Preset(
        name="delegate_task",
        repo_from="",
        space="assistant",
        # A run of the one program, from the start: unattended, on this server,
        # and it may use sudo. A prompt nobody can answer is not a safety
        # feature, it is a hang (Petar, 19 November 2026: the job modes nobody
        # used went, and this one was only ever a way to become a run of it).
        policy="one",
        note_one=("It is a run of the one program: your assistant, working on this "
                  "server, which may use sudo."),
        note_crew="",
    ),
    "improve_myself": Preset(
        name="improve_myself",
        repo_from="app_dir",
        space="rouh",
        policy="self",
        detail="changing Rouh itself",
        note_one=("It is a run of the one program, in its own checkout of your code. "
                  "It commits only once it has proved the change, lands it on main through "
                  "land.sh when it finishes, and you are restarted onto it at once, with "
                  "nobody asked. Do not call deploy_myself for it."),
        note_crew=("Watch it with check_tasks. When it says it has pushed, call "
                   "deploy_myself."),
    ),
    # A beat of the heartbeat (`rouh/heartbeat_jobs.py`, 18 November 2026): a job in the person's
    # workspace that reads it and acts only through the heartbeat's own tools. Its brief is the
    # beat's own, sent as written, and it starts with no standing rules of the person's.
    "heartbeat_beat": Preset(
        name="heartbeat_beat",
        repo_from="assistant_repo",
        space="assistant",
        policy="auto",
        profile="assistant",
        detail="a heartbeat beat",
        note_one="",
        note_crew="",
    ),
    # An update of this Rouh's own code to the newest release (`rouh/code_update.py`, Petar,
    # 19 November 2026: "updating should be started as a Claude code or codex run so you can observe
    # it"). The run changes no file itself: it drives the update through its own tools, one step a
    # call, so every step and its result is on the run's record as it goes.
    "code_update": Preset(
        name="code_update",
        space="assistant",
        policy="one",
        detail="updating Rouh to the newest release",
        note_one="",
        note_crew="",
    ),
    "one_start": Preset(
        name="one_start",
        # The program's own workspace: the space it starts a run in when
        # nothing names one, which is the person's own.
        space="assistant",
        policy="one",
        note_one="",
        note_crew="",
    ),
}

def workspaces() -> list[dict]:
    """The workspaces this machine has names for, for the interface's Start box.

    Each entry says both things a start needs: the one program's space for it,
    and the path on disk a worker of the crew would work in. Which of the two
    is used is decided by the policy, not here.

    The one program's own spaces are added to this list by the Start box, which
    asks the program for them directly and can also add one.
    """
    from .config import config

    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, label: str, *, space: str = "", path: str = "") -> None:
        if name in seen:
            return
        seen.add(name)
        out.append({"name": name, "label": label, "space": space, "path": path})

    if getattr(config, "assistant_repo", ""):
        add("assistant", "The assistant, in your workspace",
            space="assistant", path=config.assistant_repo)
    add("server", "This server, as administrator", space="assistant", path="")
    if getattr(config, "app_dir", ""):
        add("rouh", "Rouh's own code", space="rouh", path=config.app_dir)
    return out


def resolve(preset: str = "", *, workspace: str = "", policy: str = "",
            repo: str = "") -> dict:
    """The two fields, worked out once, whoever asked.

    A preset supplies them; an explicit workspace or policy - which is what the
    Start box in the interface sends - wins over the preset's, because a person
    naming a workspace means that workspace.
    """
    from .config import config

    spec = PRESETS.get(preset)
    chosen = str(policy or "").strip().lower()
    if not chosen and spec is not None:
        chosen = spec.policy
    if not chosen:
        chosen = ONE
    if chosen not in objects.POLICIES:
        raise CannotStart(
            f"{chosen!r} is not one of the policies a run works under: "
            + ", ".join(objects.POLICIES))

    named = str(workspace or "").strip()
    space = named
    path = ""
    if named.startswith("/"):
        space, path = "", named
    else:
        for known in workspaces():
            if known["name"] == named:
                space, path = known["space"], known["path"]
                break
    if not named and spec is not None:
        space = spec.space
        path = str(getattr(config, spec.repo_from, "") or "") if spec.repo_from else ""
    if repo:
        path = repo
    return {"policy": chosen, "space": space, "path": path,
            "profile": spec.profile if spec is not None else "",
            "preset": spec}


#: How long a start waits for memory before going on without it.
MEMORY_SECONDS = 6.0


async def _memory_for(asked: str, org_id: str, made_by: str) -> str:
    """Synapse's background for a run's brief, or "" (off, nothing found, or too slow). Never raises."""
    from .synapse import jobmemory

    try:
        return await asyncio.wait_for(asyncio.to_thread(
            jobmemory.for_brief, asked, org_id or None, unattended=str(made_by or "").startswith("process:")),
            MEMORY_SECONDS)
    except Exception:  # noqa: BLE001 - a run starts without memory rather than not at all
        log.warning("a run's brief was given no memory", exc_info=True)
        return ""


async def start(*, brief: str, title: str = "", preset: str = "",
                workspace: str = "", policy: str = "",
                repo: str = "", agent: str = "", billing: str = "",
                expects: Sequence[str] = (),
                chat: str = "", owner: tuple[str, str] | None = None,
                org_id: str = "", model: str = "", use: str = "",
                one_fields: dict | None = None, standing_rules: bool | None = None,
                made_by: str | None = None, boxes: dict | None = None,
                asked_for: str | None = None, agent_chosen: bool = False, pressed: bool = True,
                cfg: Any, crew: Any = None, one: Any = None,
                emit: Callable | None = None) -> dict:
    """Start one run, whoever asked and whatever they called it.

    The one call. Every start on this machine comes through here: the four
    surface tools, and the Start box in the interface that names a workspace
    and a policy and belongs to nothing.

    A run of the one program is told which model to be and how deeply to
    think: `org_id`'s default pair, or the pair of whoever is speaking
    (`rouh/modeldefaults.py`). A worker here asks for the same pair itself.

    Raises `CannotStart` with the sentence to say when nothing would take it.

    ``billing`` is "api" only when the person asked for a run of Codex billed
    to the OpenAI API key (one/billing.py). Only the one program can do that,
    so such a run is never handed to a worker here instead, where it would
    quietly be something else.

    ``model`` is this run's own model, picked for this run alone, which wins
    over the pick on the Models page and changes nothing for any other run
    (Petar, 6 October 2026). ``use`` is a Models page pick of its own to read
    instead of the engine's, as the nightly feature run's is
    (`modeldefaults.USES`, "nightly_feature_run"). ``one_fields`` are what
    else the one program is told about the run, such as the nightly run's
    "signups" and "browser_port" (`one/rules.py`); a run that has any can only
    be a run of the program.

    A run for the person's own work begins with their standing rules, read
    from the Rules page as it starts (`for_the_person`, `rouh/rules.py`).
    ``standing_rules`` says so for a run whose preset alone would not, as the
    nightly feature run's night does; False keeps them out.

    ``made_by`` is the process of Rouh's starting it, "process:<name>", and
    "" the person's own words; left out, it is whatever the code starting it
    is making (`task_origin.making`). It is kept on the run, and the steps the
    run brings in when it lands are that process's (`task_origin.mark_run_work`).

    ``boxes`` is what `boxes.for_job` gave for the boxes the person handed this
    run: a one-time key and each box's number and name, never what is in it. A
    run of the program collects them with the key as it starts; a worker here is
    written them by Rouh as it is made (`crew.spawn`). Either way the brief
    already says where they are, and the grant is tied to the run's id here.

    ``pressed`` is False for a start that names no chat and is still nobody's press: a goal's step, a
    trusted contact's job. Everything else with no chat and no ``made_by`` was pressed by the person.

    ``asked_for`` is the person's own words for this run, what they said or typed in
    the turn that started it, and never the brief (`tools._their_words`; Petar,
    11 November 2026: briefs naming luna.py, a run's history or a model bar started
    three jobs as Codex he never asked for). Every start with no person's words passes
    nothing, and starts as its Models page default. When those words ask for Codex, an OpenAI model such as Astra, or OpenAI as
    the model to use, and no agent was chosen on purpose (``agent_chosen``, which
    is the tool's agent "claude" or "codex" said out loud), the run is Codex on the
    ChatGPT subscription, with that model, and its record says which word did it
    (`rouh/codex_route.py`, Petar, 9 November 2026). A model of OpenAI's named for
    the run with no agent chosen is Codex too.
    """
    from . import task_origin

    made_by = task_origin.run_maker(made_by)
    brief = str(brief or "").strip()
    if not brief:
        raise CannotStart("There was nothing to do, so nothing was started.")
    routed = route_to_codex(asked_for, agent=agent, agent_chosen=agent_chosen, model=model)
    if routed is not None:
        agent, model = "codex", model or routed.model
        log.info("starting as Codex%s: the request named %r",
                 f" on {model}" if model else "", routed.word)
        brief = f"{brief}\n\n{routed.line()}"
    from .config import ANTHROPIC_CHOICES, is_openai

    if model:
        # Codex: any of OpenAI's by its name. Which ones this sign-in has is Codex's own list, in
        # the worker beside it, and the one program refuses one it does not list (`one/rules.py`,
        # `codexhome.listed_models`), so a new model works the day Codex lists it (20 December 2026).
        known = is_openai(model) if agent == "codex" else model in dict(ANTHROPIC_CHOICES)
        if not known:
            raise CannotStart(f"Unknown model for {agent or 'claude'}: {model}. Nothing was started.")
    brief = with_its_task(brief, chat)
    from . import lean

    if preset == "improve_myself" and await asyncio.to_thread(lean.runs, "trial_stage", org_id or None):
        # Every run of gene therapy changes Rouh's code, and what it changes that a person sees goes
        # through a trial after its Playwright proof (`rouh/trials/`, Petar, 4 November 2026). While the
        # person has paused testing it is built as before trials existed, told only to say so (6 November).
        from . import trials

        stage = await asyncio.to_thread(trials.stage_section, brief)
        if stage:
            brief = brief + "\n\n" + stage
    if preset in ("improve_myself", "delegate_task"):
        # Anything a person sees is designed by the design standard, in two tiers, one direction, and
        # landing checks its record (`rouh/design_standard.py`, Petar, 7 November 2026, task 169).
        from . import design_standard

        stage = design_standard.stage_section(brief)
        if stage:
            brief = brief + "\n\n" + stage
    # A task Rouh made a moment ago, in the turn that is starting this, is on
    # its way to main (`rouh/saving.py`), and the run's checkout is made from
    # main. Waiting for it here is what puts the task in that checkout.
    await asyncio.to_thread(saving.wait, SAVE_WAIT)
    spec = PRESETS.get(preset)
    where = resolve(preset, workspace=workspace, policy=policy, repo=repo)
    said = (str(title or "").strip() or brief.splitlines()[0])[:80]
    # A run of Rouh's own code is handed the errors Rouh logged lately (`rouh/build_flow.py`,
    # errors_brief), after what it was asked, so its title and its record stay the person's words.
    from . import build_flow

    errors = await asyncio.to_thread(build_flow.for_code_run, where, preset, org_id or None)
    asked = brief
    # A build's estimate is asked for now, beside the rest of its start, and waited for once it has
    # an id (`rouh/build_time.py`, task 232 problem S6). Only for what may be a build: a change to
    # Rouh's own code.
    from . import build_time

    estimate = (build_time.Pending(said, runs.request_of(asked), org_id or None)
                if preset in runs.MUTATING_PRESETS or str(where.get("space") or "") in runs.ROUH_SPACES
                else None)
    if errors:
        brief = brief + "\n\n" + errors
    # And what broke on the person's own screen lately (`rouh/build_more.py`, screen_errors).
    from . import build_more

    seen = await asyncio.to_thread(build_more.for_code_run, where, preset, org_id or None)
    if seen:
        brief = brief + "\n\n" + seen
    # And where the person's screen lost its connection lately (`rouh/build_quick.py`, socket_drops).
    from . import build_quick

    dropped = await asyncio.to_thread(build_quick.for_code_run, where, preset, org_id or None)
    if dropped:
        brief = brief + "\n\n" + dropped
    # And the files of the screen the person was on, from the gene map (`rouh/build_swift.py`, brief_files).
    from . import build_swift

    files = await asyncio.to_thread(build_swift.for_code_run, where, preset, brief, org_id or None)
    if files:
        brief = brief + "\n\n" + files
    # And what changed lately on the screen the brief is about (`rouh/build_nimble.py`, brief_recent).
    from . import build_nimble

    recent = await asyncio.to_thread(build_nimble.for_code_run, where, preset, brief, org_id or None)
    if recent:
        brief = brief + "\n\n" + recent
    # And what Synapse holds on it, the best few items, secrets hidden (`synapse/jobmemory.py`, 217-02).
    memory = await _memory_for(asked, org_id, made_by)
    if memory:
        brief = brief + "\n\n" + memory
    # The task this run is for, when it is one task's: its record follows the
    # agent instructions every run starts with (`rouh/agent_instructions.py`).
    in_play = await asyncio.to_thread(_task_in_play, chat, owner)
    if standing_rules if standing_rules is not None else for_the_person(spec, where, workspace):
        brief = await asyncio.to_thread(
            _with_rules, brief, chat, owner[1] if owner and owner[0] == "task" else "")

    run_id = ""
    took = ""
    note = ""
    #: Filled when the program queued it: why, and the runs it waits behind.
    held: dict = {}
    billed = "api" if billing == "api" and agent == "codex" else ""
    if agent == "codex" or billed or one_fields or _the_program_first(spec, where["policy"]):
        # Each engine its own pick on the Models page (`modeldefaults.USES`).
        use = use or ("codex_runs" if agent == "codex" else "code_runs")
        if model:
            # A model of its own thinks at its own level, as every model does.
            from . import modelstandard

            work = modeldefaults.Pair(model, modelstandard.effort(model))
        else:
            work = await asyncio.to_thread(modeldefaults.use_pair, use, org_id or None, cfg)
        model = work.model
        run_id = await _ask_the_program(one, brief, said, where, agent, expects, work,
                                        billing=billed, extra=one_fields, task=in_play,
                                        boxes=boxes, held=held)
        if run_id:
            took, note = ONE, (spec.note_one if spec is not None else "")
            if start_check.LOOK.get() and not held.get("why"):
                start_check.looking(run_id)
        elif one_fields:
            raise CannotStart("This run can only be a run of the one program, and the program "
                              "would not take it. Nothing was started.")
    if not run_id and agent == "codex":
        raise CannotStart("The one program could not start Codex. Nothing was started.")
    if not run_id:
        if where["policy"] == ONE:
            raise CannotStart(
                "The one program is not there, and a run under its own rules can only "
                "be one of its runs. Pick another policy to run it here instead.")
        run_id = await _ask_the_crew(crew, brief, said, where, expects, cfg, in_play=in_play,
                                     boxes=boxes)
        took, note = where["policy"], (spec.note_crew if spec is not None else "")

    if boxes:
        from . import boxes as _boxes

        await asyncio.to_thread(_boxes.started, boxes["grant"], run_id)
    # The task it is for, and the chat it was asked in: a job of the assistant's for
    # one of Rouh's own tasks, or from the Robot chat, is a mutation (`runs.kind_of`).
    task_folder = await asyncio.to_thread(_folder_of_task, in_play)
    kind = runs.kind_of(preset=preset, space=where["space"], policy=took,
                        workspace=where["path"], task_folder=task_folder, chat=chat or "")
    written = _write_it_down(run_id, brief=asked, title=said, policy=took,
                             where=where, agent=agent, chat=chat, owner=owner, kind=kind,
                             made_by=made_by, model=model)
    # The owner's own words behind it, exactly as said, so what it does for them is judged
    # against what they asked for rather than put back to them (`rouh/his_word.py`).
    from . import his_word

    await asyncio.to_thread(lambda: his_word.keep(run_id, his_word.words_now(chat)))
    # Started by a press or in the Start box: no chat and no words to keep, and still theirs, so they are told
    # when it is ready (`rouh/notice_weight.py`). A job's own start (`notice_push.JOB`) is not a press.
    from . import notice_push, notice_weight

    if pressed and not chat and not made_by and not notice_push.JOB.get():
        await asyncio.to_thread(notice_weight.by_hand, run_id)
    # Begun by a message Mini Me sent by itself: written down, so nothing it does counts as asked for (`rouh/chief_guess.py`).
    from . import chief_guess

    await asyncio.to_thread(chief_guess.touched, run_id)
    if took != ONE:
        # A worker here (`rouh/events.py`). A run of the program is told by its feed,
        # which sees every run, however it was started (`OneFeed.on_runs`). A preset is
        # a tool of Rouh's model asking; the Start box has none and is the person.
        events.started("job", run_id, actor="rouh" if spec is not None else "person",
                       source="server", chat_id=chat, owner=True,
                       props={"preset": preset, "policy": took, "agent": agent or "claude"})
    # And where what it finishes with will be said, for the model that asked
    # for it. The Start box has no preset and no model reading its answer.
    if spec is not None:
        note = " ".join(x for x in (note, reported_where(chat)) if x)
    # A build says how long it should take: the model's guess from its request, scaled by how past
    # guesses went, and kept beside how long it really takes (`rouh/build_time.py`, task 232 problem
    # S6, Petar, 16 December 2026: "predict exact minute, save predictions and save how long it took").
    expected: dict = {}
    if estimate is not None:
        if build_time.is_build(kind, written["workspace"]):
            minutes, month = await estimate.settle(run_id)
            if minutes:
                expected = {"expected_min": int(minutes)}
                if spec is not None:
                    note = " ".join(x for x in (build_time.for_model(minutes, month), note) if x)
        else:
            estimate.drop()
    status = "starting"
    queued: dict = {}
    if held.get("why"):
        # Not started: it waits its turn, and the answer says behind what, by number and
        # name, so it is said at once (Petar, 29 November 2026, `rouh/one_queue.py`).
        from . import one_queue

        behind = [{"id": str(b.get("id") or ""), "title": str(b.get("title") or "")}
                  for b in held.get("behind") or () if b.get("id")]
        status = "queued"
        queued = {"queued_because": held["why"],
                  **({"queued_behind": behind} if behind else {})}
        note = " ".join(x for x in (one_queue.held_words(said, run_id, held["why"], behind), note) if x)
    elif start_check.LOOK.get():
        # Whoever is told of this start is told what is true of it: seen running, queued, still being
        # set up, or, as a failure, not started (`rouh/start_check.py`, Petar, 31 December 2026).
        seen = await _look(run_id, took, one, crew)
        if seen.state == start_check.FAILED:
            raise CannotStart(f"The job \"{said}\" did NOT start: {seen.why}. It is not running and nothing "
                              f"was done. Its record is run {run_id}. Tell the person so plainly now; "
                              "never say that it started.")
        status = seen.state
        if seen.state == start_check.QUEUED:
            from . import one_queue

            queued = {"queued_because": seen.why, **({"queued_behind": seen.behind} if seen.behind else {})}
            words = one_queue.held_words(said, run_id, seen.why, seen.behind)
        else:
            words = start_check.SEEN if seen.state == start_check.RUNNING else start_check.NOT_YET
        note = " ".join(x for x in (words, note) if x)
    if emit is not None:
        await emit({"type": "task", "id": run_id, "status": "starting", "title": said,
                    "detail": (f"Queued - {queued['queued_because']}"[:160] if queued else
                               "at work" if status == start_check.RUNNING else
                               spec.detail if spec is not None else "being set up"),
                    "mode": took, "kind": kind, "model": model, "agent": agent or "claude",
                    **expected})
    return {"id": run_id, "status": status, "title": said, "mode": took,
            "model": model, "agent": agent or "claude",
            "workspace": written["workspace"], "policy": took, "kind": kind, **queued, **expected,
            "note": note or "It is on the orb and on the Metabolism page."}


def route_to_codex(asked_for: str | None, *, agent: str = "", agent_chosen: bool = False,
                   model: str = ""):
    """The word that makes this run Codex, as `codex_route.Named`, or None.

    Explicit Claude keeps a model mentioned as the subject from routing the run.
    Explicit Codex still infers its model from the request when none was passed.
    A model named for the run that is OpenAI's makes it Codex as well, since Claude Code
    cannot be one.
    """
    if (agent_chosen and agent != "codex") or (agent and agent != "codex"):
        return None
    from . import codex_route
    from .config import is_openai

    if model and is_openai(model):
        return codex_route.Named(model, model)
    if model:
        return None
    return codex_route.named(asked_for or "")


#: Where what a run finishes with is said, as the model that started it is told.
REPORTED_HERE = ("What it finishes with comes back to this conversation by itself, "
                 "and you are told so you can say it.")
REPORTED_ON_THE_RUN = (
    "It was started from no conversation, so what it finishes with is not said here: "
    "it stays on its own run, and the Metabolism page marks it for them when it is done. Do "
    "not say you will tell them when it is done.")


def reported_where(chat: str) -> str:
    """The sentence that tells the model where a run it started will report.

    A run started from a conversation reports back into it, General included
    (`runs.report_chat`; Petar, 12 October 2026: "when the run completes the
    chat receives the report"). Only a run started from no conversation, or
    from a chat a heartbeat beats in, keeps its report on its own run, so the
    model must not promise to come back with the result then: nothing would.
    """
    return REPORTED_HERE if runs.hears_back(chat) else REPORTED_ON_THE_RUN


async def _look(run_id: str, took: str, one: Any, crew: Any) -> start_check.Seen:
    """How the run just started is, looked at now: a run of the program until it is up, a worker here once
    its window has had a moment to die in."""
    if took == ONE:
        seen = start_check.Seen(start_check.STARTING)
        try:
            seen = await start_check.seen_started(one, run_id)
        finally:
            start_check.answered(run_id, seen.state == start_check.FAILED)
        return seen
    try:
        await asyncio.sleep(1.0)
        await crew.reconcile()
        mate = await asyncio.to_thread(crew.get, run_id)
    except Exception:  # noqa: BLE001 - not known is said as not known
        log.warning("worker %s could not be looked at", run_id, exc_info=True)
        return start_check.Seen(start_check.STARTING)
    state = str(getattr(mate, "status", "") or "")
    if mate is None or state in ("failed", "lost", "killed"):
        return start_check.Seen(start_check.FAILED, "its worker ended as soon as it was started")
    return start_check.Seen(start_check.RUNNING)


#: How long a program that does not answer a start is waited for: a restart of it takes about 15 seconds.
ASK_AGAIN = 40.0


async def _asked_once(one: Any, fields: dict) -> dict:
    """The program's answer to a start, through a restart of it, and never two runs for one request.

    A connection lost says nothing of whether the request was written down, so before it is sent again
    the program's own list is read for it (`start_check.find_asked`)."""
    began = time.time()
    until = time.monotonic() + ASK_AGAIN
    sent = False
    while True:
        try:
            return await one.ask("start", **fields) or {}
        except OneUnavailable as exc:
            if not getattr(one, "device_id", None):
                raise  # never once there since Rouh started: this machine has none, or it is not paired
            lost, sent = exc, sent or str(exc) != NOT_RUNNING
        while True:
            if time.monotonic() > until:
                if not sent:
                    raise lost
                raise CannotStart("The program that runs jobs took the request and has not answered since, so it "
                                  "is NOT known whether the job started. Look with check_tasks before starting it "
                                  "again, and say plainly what you find.")
            await asyncio.sleep(1.5)
            there = await start_check.find_asked(one, str(fields.get("title") or ""), began)
            if there:
                log.warning("the start of %r was taken though its answer was lost (%s): run %s",
                            fields.get("title"), lost, there)
                return {"run": there}
            if there is not None:
                break  # it answers, and has no such run: asked again


def _the_program_first(spec: Preset | None, policy: str) -> bool:
    """Whether the one program is asked before a worker here is.

    Always when the policy asked for is the program's own rules, because there
    is nowhere else those rules exist, and always for a preset: every one of
    them is work that belongs there first. Only the Start box, naming a mode
    of the crew's, goes straight to a worker here.
    """
    return policy == ONE or spec is not None


async def _ask_the_program(one: Any, brief: str, title: str, where: dict,
                           agent: str, expects: Sequence[str],
                           work: modeldefaults.Pair | None = None, *,
                           billing: str = "", extra: dict | None = None, task: str = "",
                           boxes: dict | None = None, held: dict | None = None) -> str:
    """The one program, or an empty string when it would not or could not take it.

    A run is told the model its tier on the Models page says (`work`, the use
    "code_runs" or "codex_runs"), and the level that comes with that model.

    A Codex run cannot fall back to another worker or model. Its refusal is
    returned unchanged to the caller.
    """
    if one is None or not one.configured():
        if billing:
            raise CannotStart("A run of Codex billed to the OpenAI API key can only be a run "
                              "of the one program, and it is not there. Nothing was started.")
        return ""
    fields: dict[str, Any] = {"brief": brief, "title": title}
    if where["space"] and where["space"] != "assistant":
        fields["space"] = where["space"]
    if agent:
        fields["engine"] = agent
    if work is not None and agent in ("", "claude"):
        fields["model"] = work.model
        fields["effort"] = work.effort
    elif work is not None and agent == "codex" and work.model:
        fields["model"] = work.model
        if work.effort:
            fields["effort"] = work.effort
    if billing:
        fields["billing"] = billing
    if expects:
        fields["expects"] = list(expects)[:40]
    if task:
        fields["task"] = task
    fields.update(extra or {})
    if boxes:
        # The key and the boxes' numbers and names; what is in them the program collects
        # from Rouh itself as the run starts (`one/runs.py`, `_hand_boxes`).
        fields["boxes"] = {"key": boxes["key"],
                           "boxes": [{"number": b["number"], "name": b["name"]}
                                     for b in boxes["boxes"]]}
    try:
        got = await _asked_once(one, fields)
    except CannotStart:
        raise
    except Exception as exc:
        if agent == "codex":
            raise CannotStart(str(exc)) from exc
        if billing:
            raise CannotStart(f"The one program would not start it billed to the OpenAI API "
                              f"key: {exc} Nothing was started.") from exc
        log.warning("the one program did not take the job (%s)", exc)
        return ""
    if held is not None and (got or {}).get("queued"):
        # It waits its turn, and the program said behind what (`Scheduler.hold`).
        held["why"] = str(got["queued"])
        held["behind"] = [b for b in (got.get("behind") or []) if isinstance(b, dict)]
    return str((got or {}).get("run") or "")


async def _ask_the_crew(crew: Any, brief: str, title: str, where: dict,
                        expects: Sequence[str], cfg: Any, *, in_play: str = "",
                        boxes: dict | None = None) -> str:
    """A worker here, under the policy asked for, written the boxes it was handed."""
    if crew is None:
        raise CannotStart(
            "There is nothing on this machine to run it: no worker layer and no one "
            "program. Nothing was started.")
    spec: Preset | None = where["preset"]
    composed = brief
    if spec is not None and spec.compose:
        # The standing rules stay at the very start, in front of the
        # workspace's own words, as they are for a run of the program.
        from . import rules

        asked = rules.unruled(brief)
        composed = brief[:len(brief) - len(asked)] + spec.compose(asked)
    given: list[dict] = []
    if boxes:
        from . import boxes as _boxes

        try:
            given = await asyncio.to_thread(_boxes.collect, boxes["key"], "")
        except _boxes.NotCollected as exc:
            raise CannotStart(f"Its boxes could not be handed over: {exc} Nothing was started.") from exc
    try:
        mate = await crew.spawn(
            task=composed,
            repo=where["path"] or None,
            mode=where["policy"],
            title=title,
            profile=where["profile"] or None,
            expects=list(expects) or None,
            in_play=in_play or None,
            **({"secrets": given} if given else {}),
        )
    except Exception as exc:
        if boxes:
            from . import boxes as _boxes

            await asyncio.to_thread(_boxes.ended, grant=boxes["grant"], how="not started")
        raise CannotStart(f"It could not be started here: {_boxes_out(str(exc), given)}") from exc
    finally:
        given.clear()
    return str(mate.id)


def _boxes_out(text: str, given: list[dict]) -> str:
    """An error's words with nothing a box held in them."""
    if not given:
        return text
    from . import boxes as _boxes

    return _boxes.redact(text, [(g["number"], g["content"]) for g in given])


def _write_it_down(run_id: str, *, brief: str, title: str, policy: str,
                   where: dict, agent: str, chat: str,
                   owner: tuple[str, str] | None, kind: str = "", made_by: str = "",
                   model: str = "") -> dict:
    """The row, and the two links, at once - so the run exists before anything asks.

    The workspace written here is the one this call resolved: the space when a
    run of the program took it, the path when a worker did. Both feeds write
    the same field from the same fact afterwards, so nothing can drift.

    `kind` is which half of Metabolism it is on (`runs.kind_of`), decided here
    because only here is the tool that started it known. The feeds only ever
    fill it in where it is empty, so they never overrule it.
    """
    workspace = where["space"] if policy == ONE else (where["path"] or "")
    runs.record(run_id, title=title, brief=brief[:4000], workspace=workspace, model=model,
                policy=objects.policy_now(policy),
                agent=agent if agent in objects.AGENTS else "claude",
                state="running", phase="starting", first=True,
                **({"kind": kind} if kind in objects.RUN_KINDS and kind else {}))
    if made_by:
        # Which process started it (`rouh/task_origin.py`), on its row beside the rest.
        from .models import Run as RunRow

        with contextlib.suppress(Exception):
            RunRow.objects.filter(id=run_id).update(made_by=made_by)
    st = owning.store()
    if st is not None:
        if chat:
            # Which conversation asked for it, written down while somebody
            # still knows: by the time it finishes the person is looking at
            # something else, and this is what sends its report back to where
            # it was asked for rather than into the middle of whatever is on
            # the screen then (`runs.chat_of`).
            #
            # **And that is the whole of what a run does to the chat it came
            # from.** Until 22 September 2026 a loose conversation with a run
            # started in it was given a task number here, on the reasoning
            # that starting work is the person saying it matters. The person's
            # rule is the other way round: a chat stays a chat until they ask
            # for a task to be made out of it, and starting a run is not that
            # asking (`conversations.promote`).
            runs.came_from(run_id, chat)
        if owner:
            got = owning.attach("run", run_id, owner[0], owner[1])
            if not got.get("ok"):
                log.warning("run %s could not be attached: %s", run_id, got.get("why"))
    return {"workspace": workspace}


def as_json(started: dict) -> str:
    """What a tool hands back to the model: the id, and one line about it.

    The workspace is on it even when it is empty, because empty is an answer -
    a job with no repository of its own gets a scratch directory - and because
    the workspace and the policy are the two fields that tell one run from
    another. A field with nothing in it at all is left out.
    """
    return json.dumps({k: v for k, v in started.items()
                       if v is not None and (v != "" or k == "workspace")})


# ---------------------------------------------------------------------------
# A job that died, started again
# ---------------------------------------------------------------------------

#: Which of the surface names a worker of the crew was started under, read off
#: its row. The two fields that make them different are on every row: the
#: assistant's jobs run under the `assistant` profile, and a change to Rouh
#: itself runs under the `self` policy. Everything else is `delegate_task`.
KIND_WORDS = {
    "assistant_job": "A job in your workspace",
    "improve_myself": "A change to Rouh itself",
    "delegate_task": "A job on this server",
}

#: The restarts in flight, by the id of the job being restarted. Two presses of
#: one Restart button - a double click, or the same card in two tabs - start
#: one job, not two: the second finds the first here, or finds `restarted_as`
#: on the row once the first has finished.
_restarting: set[str] = set()


def kind_of(mate: Any) -> str:
    """`assistant_job`, `improve_myself` or `delegate_task`, for a crew row."""
    meta = mate.get("meta") or {}
    if isinstance(meta, dict) and meta.get("profile") == "assistant":
        return "assistant_job"
    if str(mate.get("mode") or "") == "self":
        return "improve_myself"
    return "delegate_task"


def restartable(mate: Any) -> bool:
    """Whether this job can be started again from its card: it died, and it
    has not already been started again."""
    meta = mate.get("meta") or {}
    return (str(mate.get("status") or "") == "lost"
            and not (isinstance(meta, dict) and meta.get("restarted_as")))


async def restart(run_id: str, *, crew: Any, emit: Callable | None = None) -> dict:
    """The same job again, as a fresh job with a new id, for a job that died.

    Petar asked for it on 24 September 2026: a card that says a job died has a
    Restart button, and pressing it starts the same job with the same brief,
    of the same kind, with the same files hint. So it is exactly the worker the
    first one was - the same instruction as it was handed over, the same
    checkout it was made from, the same policy and profile, the files it said
    it would touch - started the way `assistant_job` already redoes a job whose
    work collided (`_redo` there). What is new is only the id.

    Everything that pointed at the dead job follows it: the conversation that
    asked for it hears the new one's report, and the task it was filed under
    owns the new one. The dead job is marked with the new id and put away, so
    its card is replaced by the new job's rather than left beside it.

    Returns what `start` returns, with `restarted` set to the dead job's id, or
    `already` when it had been restarted before. Raises `CannotStart` with the
    sentence to say when it cannot be.
    """
    run_id = str(run_id or "").strip()
    if crew is None:
        raise CannotStart("There are no background workers on this machine, so there is "
                          "nothing to restart it with.")
    mate = crew.get(run_id)
    if mate is None:
        raise CannotStart("That job is not on record any more, so it cannot be restarted.")
    meta = mate.meta or {}
    if meta.get("restarted_as"):
        return {"id": meta["restarted_as"], "already": True, "restarted": run_id}
    if mate.status != "lost":
        raise CannotStart("Only a job that died can be restarted, and this one did not.")
    # Checked and taken before anything is awaited, so two presses cannot both
    # get past it.
    if run_id in _restarting:
        return {"id": "", "already": True, "restarted": run_id}
    _restarting.add(run_id)
    try:
        task = mate.task
        if kind_of(mate) == "assistant_job":
            # The person's own work starts again with their rules as they are
            # now, not as they were when it first started.
            task = await asyncio.to_thread(_with_rules, task, runs.chat_of(run_id), "")
        from .crew import mode_now as crew_mode_now

        try:
            fresh = await crew.spawn(
                task=task,
                repo=mate.repo or None,
                mode=crew_mode_now(mate.mode),
                title=mate.title,
                profile=meta.get("profile") or None,
                expects=meta.get("expects") or None,
                in_play=meta.get("in_play") or None,
            )
        except Exception as exc:
            raise CannotStart(f"It could not be started again: {exc}") from exc
        new_id = str(fresh.id)
        owner = owning.owner_of("run", run_id)
        _write_it_down(new_id, brief=runs.request_of(mate.task), title=mate.title, policy=fresh.mode,
                       where={"space": "", "path": mate.repo or ""}, agent="claude",
                       chat=runs.chat_of(run_id),
                       owner=(owner["type"], owner["id"]) if owner else None)
        crew.set_meta(new_id, restart_of=run_id)
        crew.set_meta(run_id, restarted_as=new_id)
        try:
            await crew.archive(run_id, True)
        except Exception:
            log.exception("job %s was restarted as %s and could not be put away", run_id, new_id)
        log.info("job %s died and was restarted as %s", run_id, new_id)
    finally:
        _restarting.discard(run_id)
    if emit is not None:
        await emit({"type": "task", "id": new_id, "status": "starting", "title": mate.title,
                    "detail": "started again", "mode": fresh.mode})
    return {"id": new_id, "status": "starting", "title": mate.title, "mode": fresh.mode,
            "kind": kind_of(mate), "restarted": run_id}


async def about(run_id: str, *, crew: Any) -> dict | None:
    """One of Rouh's own jobs, as its page on the canvas shows it, or None.

    What it was asked, what kind of job it is, how it ended - and for a job
    that died, what it died of, which `crew.death_of` wrote on its row when it
    was found dead - what it printed, and whether it can be started again.
    """
    if crew is None:
        return None
    mate = crew.get(str(run_id or ""))
    if mate is None:
        return None
    meta = mate.meta or {}
    log_text, log_path = await crew.printed(mate)
    kind = kind_of(mate)
    return {
        "id": mate.id,
        "title": mate.title,
        "status": mate.status,
        "mode": mate.mode,
        "kind": kind,
        "kind_words": KIND_WORDS.get(kind, ""),
        "brief": mate.task,
        "created_at": mate.created_at,
        "finished_at": mate.finished_at,
        "exit_code": mate.exit_code,
        "branch": mate.branch,
        "repo": mate.repo,
        "expects": list(meta.get("expects") or []),
        "death": meta.get("death") or None,
        "closing": meta.get("closing") or "",
        "restarted_as": meta.get("restarted_as") or "",
        "restart_of": meta.get("restart_of") or "",
        "restartable": restartable(mate),
        "log": log_text,
        "log_path": log_path,
    }
