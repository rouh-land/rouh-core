"""Background workers: the workers, the notes they ask Rouh to email, what they asked its gateway for,
the owner's words behind a run, and every event of a worker (`rouh/crew.py`, `rouh/outbox.py`,
`rouh/job_gateway.py`, `rouh/his_word.py`).
"""
from django.db import models
from django.db.models import Q


class Crewmate(models.Model):
    """One background worker: Claude Code in a tmux window of its own.

    The times are ISO strings, as the crew has always written them.
    """

    id = models.TextField(primary_key=True)
    title = models.TextField()
    task = models.TextField()
    mode = models.TextField()
    status = models.TextField(db_index=False)
    session = models.TextField()
    window_name = models.TextField()
    workdir = models.TextField()
    repo = models.TextField(null=True, blank=True)
    branch = models.TextField(null=True, blank=True)
    is_worktree = models.BooleanField(default=False)
    window_id = models.TextField(null=True, blank=True)
    pane_id = models.TextField(null=True, blank=True)
    created_at = models.TextField()
    updated_at = models.TextField()
    started_at = models.TextField(null=True, blank=True)
    finished_at = models.TextField(null=True, blank=True)
    exit_code = models.IntegerField(null=True, blank=True)
    last_event = models.TextField(null=True, blank=True)
    archived = models.BooleanField(default=False)
    #: JSON: whatever else the crew keeps about a job.
    meta = models.TextField(default="{}")

    class Meta:
        db_table = "crewmates"
        indexes = [models.Index(fields=["status"], name="crewmates_by_status")]

#: What became of a note a job queued for the person: still waiting to be
#: sent, sent, or not wanted (`rouh/outbox.py`).
WORKER_NOTE_STATUSES = ("pending", "sent", "dismissed")


class WorkerNote(models.Model):
    """A note a background job asked Rouh to email the person, and what became of it.

    There is no recipient column, and that is the point of the table: where a
    note goes is not the job's to say. Rouh works out the person's own address
    at the moment it sends (`outbox.recipient`). A note belongs to the job that
    queued it, the way a row of the run register does.
    """

    id = models.BigAutoField(primary_key=True)
    job_id = models.TextField()
    created_at = models.FloatField()
    subject = models.TextField()
    body = models.TextField()
    status = models.TextField(default="pending")
    sent_at = models.FloatField(null=True, blank=True)
    #: The id Gmail gave the message, once Rouh has sent it.
    message_id = models.TextField(blank=True, default="")

    class Meta:
        db_table = "worker_outbox"
        indexes = [models.Index(fields=["job_id", "status"], name="worker_outbox_job")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=WORKER_NOTE_STATUSES),
                                   name="worker_outbox_status_known"),
        ]


class JobRequest(models.Model):
    """What a background job asked Rouh's gateway for that did not simply run, and what became of
    it (`rouh/job_gateway.py`): a call that needs the owner's yes (`kind` "tool"), or something it
    had no tool for, asked with request_from_rouh (`kind` "need"). One row per ask, so the gaps that
    keep coming back can be counted by `gap`.

    `outcome` is "asking", "tool" (an existing tool does it), "owner" (one decision for the owner),
    "cannot", "pending", "rule" (a standing rule of the owner's covered it), "word" (the owner's
    own words for this job covered it, `rouh/his_word.py`), "yes", "no",
    "answered" (the owner's own words to a question), "failed" or "error". `approval_id` is the heartbeat approval it waits on, shared by every job that asked
    the same. `cost_usd` is what the model Rouh asked cost, and None when none was asked.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    job_id = models.TextField()
    job_title = models.TextField(blank=True, default="")
    #: "owner", "contact" or "process" (`rouh/job_policy.py`).
    scope = models.TextField()
    kind = models.TextField()
    tool = models.TextField(blank=True, default="")
    need = models.TextField(blank=True, default="")
    why = models.TextField(blank=True, default="")
    meanwhile = models.TextField(blank=True, default="")
    #: A short key for the gap, the same for the same thing asked again by any job.
    gap = models.TextField(blank=True, default="")
    outcome = models.TextField(default="asking")
    #: What the job was told.
    answer = models.TextField(blank=True, default="")
    approval_id = models.BigIntegerField(null=True, blank=True)
    model = models.TextField(blank=True, default="")
    cost_usd = models.FloatField(null=True, blank=True)
    #: For a call that ran on the owner's word (`outcome` "word", `rouh/his_word.py`): the words
    #: of theirs that covered it, the judge's one-line reason, and how to undo it where there is a
    #: way. For a call the judge did not find covered, its reason is kept here too.
    words = models.TextField(blank=True, default="", db_default="")
    judged = models.TextField(blank=True, default="", db_default="")
    undo = models.TextField(blank=True, default="", db_default="")
    created_at = models.FloatField()
    settled_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "job_requests"
        indexes = [models.Index(fields=["org_id", "user_id", "-created_at"], name="job_requests_whose"),
                   models.Index(fields=["job_id"], name="job_requests_job"),
                   models.Index(fields=["approval_id"], name="job_requests_approval")]


class RunWords(models.Model):
    """The owner's own words behind one run, exactly as they said them (`rouh/his_word.py`).

    Petar, 2 November 2026: "I want ot undrstand what caused it and to change so tomorrow I don't
    get a decision but whatever the new thing gets done". A run started from a turn of the owner's
    own (typed, spoken or from their own Telegram), or from a scheduled item's stored words, keeps
    them here; so does each thing they say to it later through one_say or reply_to_task, and a run
    a job starts gets its starter's words, marked as carried (`from_run`). What a job's call is
    judged against before it would be queued for the owner's yes (`his_word.judge`). Never words
    from an email, a page, a file or a tool's result: only what a turn the person started heard.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    run_id = models.TextField()
    #: "started" (what started it), "said" (said to it later) or "scheduled" (stored with a
    #: scheduled item that started it).
    how = models.TextField(default="started")
    words = models.TextField()
    #: The run these words were first said to, when they were carried on to this one.
    from_run = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "run_words"
        indexes = [models.Index(fields=["run_id", "at"], name="run_words_run")]


class CrewEvent(models.Model):
    """What became of a job: it stopped, it wants a person, it ended."""

    seq = models.BigAutoField(primary_key=True)
    crew_id = models.TextField()
    kind = models.TextField()
    at = models.TextField()
    status = models.TextField(null=True, blank=True)
    payload = models.TextField(default="{}")

    class Meta:
        db_table = "crew_events"
        indexes = [models.Index(fields=["crew_id", "seq"], name="crew_events_by_crew")]


class CrewTreeEvent(models.Model):
    """Every telemetry hook, raw, exactly as Claude Code sent it.

    The work tree is derived from this on every read. ``at`` is unix seconds
    as a float, because tool calls last milliseconds.
    """

    seq = models.BigAutoField(primary_key=True)
    crew_id = models.TextField()
    kind = models.TextField()
    at = models.FloatField()
    payload = models.TextField(default="{}")

    class Meta:
        db_table = "crew_tree_events"
        indexes = [models.Index(fields=["at"], name="crew_tree_events_by_time")]
