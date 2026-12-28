"""Where decisions come from, and where their answers go back to (`rouh/decisions.py`).

One adapter per part of Rouh that asks the person something. Each one says three things and
does one:

- `collect(who)`: what it asks now, each as a `decisions.Ask`, or None when it cannot be read
  this time (the one program not connected, no workspace), which leaves its questions alone.
- `settled(who, row)`: what became of a question it no longer asks: answered at the source
  (its own page, Telegram, the terminal), dismissed there, or simply not asked any more.
- `apply(who, row, channel)`: carry the answer out, through the source's own way of being
  answered, which is the only thing that knows what an answer does there. Awaited by the
  desk once the answer's window to be undone has passed.
- and, where the source has the idea, `dismiss(who, row)`: close it without an answer.

The adapters keep no state of their own and never decide anything: the source decides what
an answer means, and `decisions.answer` has already checked that it is an answer at all and
that its risk was confirmed. What runs inside Rouh's process - a turn in a task's chat, the
heartbeat, the one program's socket, the timekeeper, the conflict desk - is handed to them by
the runtime through `hooks`, so the adapters can be read and checked without any of it running.

They live in `rouh/sources/`, a module for each kind, on what they share in `sources/base.py`.
This module lists them, and is where the rest of Rouh imports them and `hooks` from.

The sources, in the order the Decisions page groups them:

- **task** - a task waiting on the person, or a finished one that still asks something: the
  question in its meta, else the passage in its notes (`waiting.py`); an answer goes
  into the task's chat as his own words, and Rouh hands it to a job (`brain.WAITING`), the
  same as from the task's own page, which records it (`answering.record`).
- **goal** - a goal step whose part for him is a decision (`goals.KINDS`): the choice is
  written into the step and the step is marked complete by him, which starts what follows.
- **approval** - the heartbeat's and the quests' approval queue (`heartbeat.py`): yes runs
  exactly what was queued, no runs nothing; his own words are a no with his words passed on.
- **run** - a run of the one program asking leave, or posing a choice (`one/questions.py`).
- **gate** - a tool call held at its permission gate until he says yes (`permissions.py`,
  `gates.py`): Allow runs it once, Not now does not, and no answer in time is a refusal.
- **job** - a background job stopped at its prompt, or on a step it handed to the live
  browser (LIVE BROWSER NEEDED, `browser_handoff.py`): his words go to its prompt
  (`reply_to_task`).
- **conflict** - a landing that collided, with its four fixed choices (`conflicts.py`).
- **dream** - a night of Synapse's dreaming's changes of one kind, left for his Approve or
  Reject, as one decision holding them (`synapse/dreaming.py`): all at once or one by one,
  each decided as on the Dreams page, where it can be undone.
- **meeting** - the guests of a meeting within a day whom Rouh could not be sure of on
  LinkedIn, one question for the meeting (`meeting_people.py`): the profile he names is
  harvested and kept on that guest's contact.
- **after_meeting** - the work a meeting he just had calls for, read from its notes in the
  meeting library (`meeting_next.py`): Start begins a run briefed with the meeting, filed in
  the task named; Not needed drops it.
- **mail** - an email or a Telegram message from somebody else waiting for his yes
  (`mail_cases.py`), with what the yes does as A, the reply that goes at once, B, the
  action, and C, the reply with the result: approve and decline go through the case's own
  decision (`CaseDesk.decide`), bound to exactly what he was shown.
- **genes** - every gene the nightly run built that waits on his answer, each a decision of
  its own that opens the gene's page in Mutations, where it is answered (`rouh/evolution.py`).
- **promise** - a promise made to him in Slack that is late, with nothing since to show it kept
  (`slack_promises.py`): Chase, which posts a nudge as Rouh's bot on his yes, Wait, or Drop. One a
  later message showed kept closes by itself, with Undo in the history. His own promises are
  never here: they are Clockwork reminders, because a promise is a deadline until it is late.
- **casefix** - a run fixing the check behind a step he marked a false alarm that failed,
  or that would have had to loosen a safety rule (`case_fixes.py`): Try again starts a new
  fix run with his words, Leave it closes it.
- **contribution** - a pull request to rouh-core, reviewed in plain words on the Creator Rouh
  (`contributions.py`, task 98, gap G11): Merge, Ask for changes, Decline, or Rouh rebuilds it
  our way, each carried out by a run; let on once a week together, a security fix at once.
- **memory_reads** - once, of an owner with both a plan and a paid key: which one memory reads on
  (`synapse/reads_road.py`), with about what a day costs. The same choice is on the Models page.

And each says whether its questions may reach the person at all (`gate`, `rouh/decision_gate.py`,
Petar, 18 October 2026): only when work he asked for truly stopped without him and the answer
is his to give. What can be told by code is told here; a task's question and a goal step's
decision are read by the gate's judge.

Each also counts what it asks at the source itself (`census`) and says why something it
counts has no open decision (`why_not`), which is what `manage.py decisions_migrate`
reports before and after.
"""
from __future__ import annotations

from .sources.approvals import ApprovalSource, GateSource, risk_of_tool  # noqa: F401 - imported from here
from .sources.base import Hooks, Source, _owner, hooks  # noqa: F401 - imported from here
from .sources.contributions import ContributionSource
from .sources.devices import ComputerUseSource, PhoneSource
from .sources.goal_steps import GoalSource
from .sources.mail import CaseFixSource, MailSource
from .sources.meetings import AfterMeetingSource, ContactPicksSource, MeetingSource
from .sources.nights import DreamSource, GeneSource, NightlySource
from .sources.memory_reads import MemoryReadsSource
from .sources.offline import OfflineSource
from .sources.people import DelegateSource, GuestRequestSource
from .sources.promises import PromiseSource
from .sources.runs import ConflictSource, JobSource, RunSource
from .sources.tasks import TaskSource

_SOURCES: dict[str, Source] = {s.kind: s for s in (
    TaskSource(), GoalSource(), ApprovalSource(), MailSource(), RunSource(), GateSource(), JobSource(),
    ConflictSource(), DreamSource(), NightlySource(), GeneSource(), MeetingSource(), ContactPicksSource(), AfterMeetingSource(),
    CaseFixSource(), DelegateSource(), OfflineSource(), PromiseSource(), ContributionSource(), PhoneSource(),
    ComputerUseSource(), GuestRequestSource(), MemoryReadsSource())}


def sources() -> dict[str, Source]:
    return _SOURCES
