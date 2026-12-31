"""Every job and every record What Rouh keeps and runs holds: what each is called, its modes, and the
tables and rows a record's sweep works on.

`ITEMS` is the list, in the page's order; `Part` says which rows of which table are a record's, and what
of them is always kept. Also the days, copies and versions the menus offer, Undo's floor, and the words
for each mode. Only values: nothing here reads or removes anything.

Part of `lean`; callers reach every name they use as `lean.<name>`.
"""
from __future__ import annotations

import dataclasses

#: The days a kept record offers, besides its preset's own value (a value set another way, 1 to
#: 3,650, is offered too). 180 and 365 since 10 December 2026: the owner asked for 180 days
#: of AI requests and memory searches, and the menu stopped at 90.
DAYS = (7, 14, 30, 90, 180, 365)
#: The copies the nightly database copies offer; never fewer than one (the floor).
COPIES = (1, 2, 3, 5, 7)
#: The newest versions a version record offers to keep of each thing; never fewer than UNDO_FLOOR.
VERSIONS = (20, 50, 100, 200)
#: The newest versions of each memory item, contact, page, card and file always kept, whatever the limit (Undo's floor).
UNDO_FLOOR = 20

MODE_SAID = {
    "off": "Off", "on": "On", "lab": "Only in the Synapse lab, by hand", "later": "On once its test passes (D86)",
    "follow": "Follows the nightly feature run", "list": "Only the list of installed genes",
    "trigger": "On, as a trigger at landing", "forever": "Keep forever", "keep": "Keep",
    "versions": "Keep the newest",
}


@dataclasses.dataclass(frozen=True)
class Part:
    """One table a record's sweep works on."""
    table: str
    pk: str
    when: str
    #: "epoch" (seconds since 1970) or "ts" (timestamptz).
    kind: str = "epoch"
    #: "org" (an org_id column, `org_col`), "dataset" (a Synapse dataset_id), "file" (a file_id of the
    #: organisation's files), "install" (no owner column: only the install's own organisation sweeps it)
    #: or "all".
    scope: str = "org"
    org_col: str = "org_id"
    #: More of the WHERE clause, already safe SQL.
    extra: str = ""
    #: Columns set to blank instead of deleting the row; empty means delete.
    blank: str = ""
    #: The newest N of each group kept whatever their age (Undo's floor): (group by, order by).
    floor: tuple[str, str] | None = None
    #: For a part that blanks: the rows that still hold something, so a row already blank is never counted.
    full: str = ""
    #: A column naming a file on disk that goes with the row (a file version's kept copy).
    unlink: str = ""
    #: (table, DELETE statement) of what belongs only to the rows about to go, each given their keys as
    #: `%(keys)s`, run with the delete in one transaction a small batch at a time (a memory search's
    #: own trace, its steps and calls, and the shows nobody learns from).
    children: tuple[tuple[str, str], ...] = ()


@dataclasses.dataclass(frozen=True)
class Item:
    id: str
    kind: str                # "job" or "record"
    name: str
    what: str
    modes: tuple[str, ...]
    wave: int = 1
    #: Measured on the Creator Rouh (185-01), GB a day of growth when kept forever.
    rate: float | None = None
    #: The money line for a job, as measured or capped.
    money: str = ""
    #: Copies rather than days.
    copies: bool = False
    #: For copies: the numbers the menu offers, and the fewest allowed (0 means none of this kind).
    counts: tuple[int, ...] = ()
    least: int = 1
    most: int = 30
    #: What off means, for a record whose rows Rouh reads while it works.
    off_means: str = ""
    parts: tuple[Part, ...] = ()
    #: Tables whose size is shown, when not the parts' own.
    sized: tuple[str, ...] = ()
    #: Why the sweep does not act on it yet, when it does not.
    not_yet: str = ""
    #: The question and answer of the item's choice that a setting off loses.
    note: str = ""
    #: Earlier versions, which Undo reads: never off, and kept by days or as the newest number of each.
    versions: bool = False
    #: Removed outside Rouh's database: "copies" (the protected core's copy part), "run_logs" (the one
    #: program) or "offsite" (the copies in the bucket off this machine, `rouh/offsite.py`).
    outside: str = ""
    #: The page where the same setting is also changed, and the words of the link to it.
    link: str = ""
    link_said: str = ""


_OLD_ROWS = "status <> 'running'"
#: What belongs only to a memory search, removed with it (`synapse_searches`): the shows of its items
#: nobody learns from (an evaluation's, a night of dreaming's, or not engaged), and its own trace with
#: that trace's steps and calls. The shows of a person's own questions stay: they are what memory
#: learned from, and every reader joins them to their question as maybe gone (`synapse/learning.py`).
_SEARCH_TRACES = "(SELECT trace_id FROM synapse.query WHERE id = ANY(%(keys)s) AND trace_id IS NOT NULL)"
_SEARCH_CHILDREN = (
    ("synapse.use", "DELETE FROM synapse.use u USING synapse.query q WHERE q.id = u.query_id "
                    "AND q.id = ANY(%(keys)s) AND (NOT u.engaged OR q.by IN ('eval', 'dream'))"),
    ("synapse.trace_step", f"DELETE FROM synapse.trace_step WHERE trace_id IN {_SEARCH_TRACES}"),
    ("synapse.call", f"DELETE FROM synapse.call WHERE trace_id IN {_SEARCH_TRACES}"),
    ("synapse.trace", f"DELETE FROM synapse.trace WHERE kind = 'query' AND id IN {_SEARCH_TRACES}"),
)

#: The memory items that are people: their versions are contacts' (`synapse/sources/contacts.write`).
_PERSON = "item_id IN (SELECT id FROM synapse.item WHERE kind = 'person')"

#: What an Off heartbeat stops, said on its row here and on the Heartbeat page (`rouh/heartbeat.py`).
HEARTBEAT_OFF = ("Off: nothing beats by itself. Quests don't advance by themselves, its duties (waiting "
                 "work, unreported runs, Rouh's inbox, the calendar, goal steps) are not looked at, no "
                 "Telegram comes from it, and mail and finished runs don't wake it. A yes "
                 "you give in Decisions still runs exactly what was queued, and jobs' requests still reach "
                 "you; Beat now and a quest's Check now still run one beat when you press them.")

ITEMS: tuple[Item, ...] = (
    # ---- night and background jobs ----
    Item("heartbeat", "job", "The heartbeat",
         "Rouh's own work nobody asked for: when a run it started ends, mail reaches Rouh's own inbox, "
         "something waits on you or a duty finds work, a beat starts one background job on it, and it "
         "carries the quests. With nothing to do it starts nothing.",
         ("off", "on"), money="nothing per use on your Claude Code or Codex subscription; a daily cap, "
         "$1 a day unless you set another, where they run on an API key", note=HEARTBEAT_OFF,
         link="/anatomy/behaviour/heartbeat/settings", link_said="Heartbeat settings"),
    Item("synapse_nightly", "job", "Synapse's nightly improvement try (02:00)",
         "Each night an Opus coding run tries to make Synapse, Rouh's memory search, better.",
         ("off", "on"), money="one Opus coding run a night; not measured"),
    Item("synapse_tests", "job", "Synapse's test runs and benchmark",
         "Test runs of Synapse against a frozen set of questions, started in the lab, the chat or a command.",
         ("off", "lab", "on"), money="only when started; 5.0 of the 5.66 GB of saved searches were October's test runs"),
    Item("memory_judge", "job", "The memory judge",
         "A second model that grades Synapse's answers in judged test runs, never on a normal question.",
         ("off", "lab", "on"), money="$99.58 in October on Opus 5.5, about $3.51 a judged run"),
    Item("nightly_refactor", "job", "Nightly refactoring run (03:00)",
         "A run each night that tidies Rouh's code.",
         ("off", "on"), money="a paid run some nights; not measured"),
    Item("nightly_feature", "job", "Nightly feature run (04:30)",
         "Builds new Rouh features each night, as changes to Rouh's own code, and ships each on trial.",
         ("off", "on"), money="up to $100 a night with the card in the vault, and nothing without one"),
    Item("gene_log", "job", "Gene log of what lands",
         "Writes each change of Rouh's code into the gene log when it lands, with a daily catch-up.",
         ("off", "list", "on", "trigger"), money="a model call only for a change with no gene label"),
    Item("trial_stage", "job", "Tester stage in gene-therapy briefs",
         "When Rouh changes its own code, a made-up tester tries each new screen on a phone.",
         ("off", "on"), money="extra model calls each run; not measured"),
    Item("tester_problems", "job", "Tester problems from the owner's messages",
         "Turns what the owner says is confusing into problems on the testers' list.",
         ("off", "on"), money="none"),
    Item("gap_tracker", "job", "The gap tracker",
         "A tool that lists the gaps between Rouh's own turn loop and the Claude Agent SDK.",
         ("off", "on"), money="its words in every turn"),
    Item("dreaming", "job", "Synapse dreaming (01:00)",
         "A nightly tidy of memory, started from its Clockwork row.",
         ("off", "later", "on"), wave=3, money="up to $2 a night"),
    Item("mutations", "job", "Mutations upkeep",
         "Every 15 minutes brings in the genes the nightly feature run built, starts and decides their trials.",
         ("off", "follow", "on"), wave=3, money="none"),
    Item("version_report", "job", "Tell rouh.land this Rouh's version",
         "A Connected Rouh says its version, when it last updated and whether an update is stuck, so Rouh's "
         "makers see how many are behind; when an update fails, also which version, which of Rouh's own changes "
         "and why, from a fixed list, so they can repair it. Not anonymous: it is tied to your rouh.land "
         "account. An Independent Rouh sends nothing.",
         ("off", "on"), money="none", link="/anatomy/your-rouh", link_said="Your Rouh"),
    Item("apps_report", "job", "Tell rouh.land your apps and when you last used them",
         "Beside its version, a Connected Rouh says what it runs on and which apps you paired, each with its version, "
         "its system and the day it was last used, so a problem you report can be looked into. Not anonymous. Off "
         "whenever the version is.",
         ("off", "on"), money="none", link="/anatomy/your-rouh", link_said="Your Rouh"),
    # ---- records ----
    Item("model_words", "record", "Model calls: their full words",
         "Every word sent to a model and back, with its reasoning. Cost and tokens are kept apart, below.",
         ("off", "keep", "forever"), rate=0.9,
         parts=(Part("llm_requests", "id", "started_at",
                     blank="text = '', reasoning = '', response = NULL, settings = '{}'::jsonb, "
                           "message_pieces = '[]'::jsonb, system_piece = '', tools_piece = ''",
                     full="(text <> '' OR reasoning <> '' OR response IS NOT NULL OR system_piece <> '' "
                          "OR message_pieces <> '[]'::jsonb)"),),
         sized=("llm_requests", "llm_pieces")),
    Item("synapse_working", "record", "Synapse searches: their working",
         "For each memory search, the path it took and the passages handed to the model.",
         ("off", "keep", "forever"), rate=0.007,
         off_means="Off keeps a day: an answer's sources are opened from it while its chat is fresh.",
         parts=(Part("synapse.query", "id", "created_at", kind="ts", scope="dataset", extra=_OLD_ROWS,
                     blank="walk = '{}'::jsonb, pack = '{}'::jsonb",
                     full="(walk <> '{}'::jsonb OR pack <> '{}'::jsonb)"),),
         sized=("synapse.query",)),
    Item("synapse_steps", "record", "Synapse step logs",
         "A log of every step and call of every search; each search's cost total is kept.",
         ("off", "keep", "forever"), rate=0.08,
         off_means="Off keeps a day: Rouh reads a search's steps while it runs.",
         parts=(Part("synapse.trace_step", "id", "started_at", kind="ts", scope="dataset"),
                Part("synapse.call", "id", "at", kind="ts", scope="dataset"))),
    Item("synapse_searches", "record", "Synapse searches: the whole record",
         "Each memory search as a whole: the question, its answer, its working and its step log. Your memory "
         "itself, and what it learned from your own questions, always stay.",
         ("off", "keep", "forever"), wave=2, rate=0.06,
         off_means="Off keeps a day: an answer's sources are opened from it while its chat is fresh.",
         parts=(Part("synapse.query", "id", "created_at", kind="ts", scope="dataset", extra=_OLD_ROWS,
                     children=_SEARCH_CHILDREN),),
         sized=("synapse.query", "synapse.trace", "synapse.trace_step")),
    Item("nightly_copies", "record", "Nightly database copies on this machine",
         "A whole copy of the database each night, in case it is lost. Counted in copies. With a bucket set up "
         "on Backups none stays here: each goes to the bucket and is removed from this machine once it is "
         "checked there, so this many are kept only while there is no bucket.",
         ("keep",), copies=True, outside="copies", counts=COPIES,
         note="The protected core's copy part keeps this many. A lower number removes the oldest copies "
              "at the next night's copy, and only after you pressed to remove them here."),
    # The owner, 10 December 2026: "I want daily backups, 14 max, 4 weekly after those 14 and 2 monthly
    # after those 14." Each a number of copies of the whole Rouh in the bucket (`rouh/offsite.py`, `keep_set`).
    Item("offsite_daily", "record", "Copies in your bucket: daily",
         "A copy of the whole Rouh goes to the bucket off this machine every day (Backups). The newest this "
         "many days are kept, one copy a day.",
         ("keep",), wave=2, copies=True, outside="offsite", counts=(3, 7, 14, 30), least=1, most=90,
         note="Only with a bucket set up on Backups. A lower number removes the copies it no longer keeps "
              "from the bucket at the next copy, and only after you pressed to remove them here."),
    Item("offsite_weekly", "record", "Copies in your bucket: weekly",
         "After the daily copies, one copy a week is kept, for this many weeks older than them.",
         ("keep",), wave=2, copies=True, outside="offsite", counts=(0, 2, 4, 8, 12), least=0, most=104,
         note="Only with a bucket set up on Backups."),
    Item("offsite_monthly", "record", "Copies in your bucket: monthly",
         "After the weekly copies, one copy a month is kept, for this many months older than them.",
         ("keep",), wave=2, copies=True, outside="offsite", counts=(0, 1, 2, 3, 6, 12), least=0, most=120,
         note="Only with a bucket set up on Backups."),
    Item("turn_records", "record", "Turn records and recall timelines",
         "What happened in each turn of a conversation, and how memory and the model were picked for it.",
         ("off", "keep", "forever"), wave=2, rate=0.0002,
         off_means="Off keeps a day: the line under a fresh answer is drawn from it.",
         parts=(Part("turn_records", "turn_id", "started_at"),
                Part("recall_timelines", "message_id", "ts", scope="all"),
                Part("route_timelines", "call", "ts", scope="all"))),
    Item("model_outcome", "record", "How each model call turned out",
         "Whether a model call worked, which is how Rouh compares models.",
         ("off", "keep", "forever"), wave=2, rate=0.0022,
         off_means="Off keeps a day: Rouh counts each day's outcomes.",
         parts=(Part("model_outcome", "id", "started_at"),)),
    Item("usage_events", "record", "Usage events",
         "Each press and opening, for the Stats page. The hourly totals are always kept.",
         ("off", "keep", "forever"), wave=2, rate=0.00042,
         off_means="Off keeps a day: the totals are counted from it first.",
         parts=(Part("analytics.event", "id, occurred_at", "occurred_at", kind="ts"),)),
    Item("synapse_jobs", "record", "Finished memory-import jobs",
         "The rows of memory imports that have finished. Nothing reads them afterwards.",
         ("off", "keep", "forever"), wave=2, rate=0.0018,
         off_means="Off keeps a day after a job finishes.",
         parts=(Part("synapse.job", "id", "done_at", kind="ts", scope="dataset", extra="done_at IS NOT NULL"),)),
    Item("audit_trails", "record", "Debug and audit trails",
         "How each email case was handled, problems with agent instructions, and the heartbeat's beats.",
         ("off", "keep", "forever"), wave=2, rate=0.0008,
         off_means="Off keeps a day: a case being handled reads its own trail.",
         parts=(Part("mail_case_traces", "id", "at"),
                Part("agent_instruction_issue", "id", "at"),
                Part("heartbeat_beats", "id", "started_at", extra="finished_at IS NOT NULL"))),
    Item("old_versions", "record", "Old versions of memory items",
         f"Earlier versions of what memory holds, besides contacts. The newest {UNDO_FLOOR} of each are "
         "always kept, so Undo always works.",
         ("keep", "versions", "forever"), wave=2, versions=True,
         parts=(Part("synapse.item_version", "id", "made_at", kind="ts", scope="dataset",
                     extra=f"(keep_until IS NULL OR keep_until < now()) AND NOT {_PERSON}",
                     floor=("dataset_id, item_id", "version")),)),
    Item("contact_versions", "record", "Old versions of contacts",
         f"Each contact as it was before a change, which 'what changed on a contact' reads and puts back. "
         f"The newest {UNDO_FLOOR} of each are always kept.",
         ("keep", "versions", "forever"), wave=2, versions=True,
         parts=(Part("synapse.item_version", "id", "made_at", kind="ts", scope="dataset",
                     extra=f"(keep_until IS NULL OR keep_until < now()) AND {_PERSON}",
                     floor=("dataset_id, item_id", "version")),)),
    Item("page_versions", "record", "Old versions of workspace pages",
         f"Each change Ask AI or a comment made to a page, whole, for its history and Undo. The newest "
         f"{UNDO_FLOOR} of each page, and every version you kept as an option, are always kept.",
         ("keep", "versions", "forever"), wave=2, versions=True,
         parts=(Part("askai_edits", "id", "created_at", org_col="page_org_id", extra="keep = ''",
                     floor=("page_org_id, doc", "id")),)),
    Item("card_versions", "record", "Old versions of cards",
         f"Each earlier version of a card, page or document on the canvas. Its first version, the one shown "
         f"and the newest {UNDO_FLOOR} are always kept. Versions carry no date, so they are counted.",
         ("versions", "forever"), wave=2, versions=True,
         parts=(Part("artifact_version", "artifact_id, version", "", scope="install",
                     extra="version > 1 AND (artifact_id, version) NOT IN (SELECT id, head_version FROM artifact)",
                     floor=("artifact_id", "version")),)),
    Item("file_versions", "record", "Old versions of files",
         f"Each earlier state of a file on the list, with its copy on this disk. Its first state and the "
         f"newest {UNDO_FLOOR} are always kept, and so is every version kept in the weekly copy's store.",
         ("keep", "versions", "forever"), wave=2, versions=True,
         parts=(Part("file_version", "id", "made_at", scope="file", extra="number > 1 AND r2_key = ''",
                     floor=("file_id", "number"), unlink="kept_at"),)),
    Item("run_logs", "record", "Run logs on disk",
         "The terminal log of each job, removed once the job ended that long ago. The job and its report stay.",
         ("off", "keep", "forever"), wave=2, outside="run_logs",
         off_means="Off keeps a day after a job ends."),
    Item("model_costs", "record", "Model calls: cost, tokens and time",
         "What each model call cost and how long it took. Rouh's budgets read it.",
         ("off", "keep", "forever"),
         off_means="Off keeps a day: budgets read today's spending from it.",
         parts=(Part("llm_requests", "id", "started_at"),), sized=("-",),
         note="Removing a call's row removes its words too."),
)
BY_ID: dict[str, Item] = {i.id: i for i in ITEMS}
JOBS = tuple(i.id for i in ITEMS if i.kind == "job")
RECORDS = tuple(i.id for i in ITEMS if i.kind == "record")
