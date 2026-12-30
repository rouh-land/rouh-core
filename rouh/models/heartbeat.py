"""The heartbeat, and the quests it carries: the long-running work and its ledger (`rouh/heartbeat.py`,
`rouh/quests.py`).
"""
from django.db import models
from django.db.models import Q


# --- the heartbeat (`rouh/heartbeat.py`) -------------------------------------


class HeartbeatState(models.Model):
    """One person's heartbeat: whether it beats, how often, what it may spend, and what wakes it.

    One row per person. The heartbeat is general, part of Rouh's arsenal: its own duties
    and the long-running pieces of work it carries (`LongWork`) are what it does; nothing
    of any one piece of work is kept here. `config` holds every setting the page changes
    (hours, what wakes it, skips, messaging limits and the duties, `heartbeat.config_of`);
    the rest is what the loop needs to decide whether the next beat is worth a model call.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: "on" or "paused".
    state = models.TextField(default="on")
    interval_minutes = models.IntegerField(default=30)
    #: The most its own per-use spend may be in a day, across every beat, in dollars: $1 on a new
    #: install since beats became jobs (18 November 2026), $3 before.
    daily_cap = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    #: The conversation every duties beat runs in, "Heartbeat"; never General.
    chat_id = models.TextField(blank=True, default="")
    #: Every setting, read with its defaults by `heartbeat.config_of`.
    config = models.JSONField(default=dict)
    #: Events not yet handed to a beat, oldest first: [{"kind", "at", "what", ...}].
    pending = models.JSONField(default=list)
    #: What is the heartbeat's own: {"runs", "threads", "files", "told"}.
    own = models.JSONField(default=dict)
    #: Silent notes for Rouh's next real turn with Petar: [{"at", "text", "seen"}].
    notes = models.JSONField(default=list)
    #: When its own next beat is due, and why (`heartbeat_next`); 0 for none.
    due_at = models.FloatField(default=0)
    due_what = models.TextField(blank=True, default="")
    last_beat_at = models.FloatField(default=0)
    last_full_at = models.FloatField(default=0)
    last_telegram_at = models.FloatField(default=0)
    #: When each of its Telegrams went, for the hourly and daily limits.
    sent = models.JSONField(default=list)
    #: Messages kept back during quiet hours, sent together when they end: [{"at", "text"}].
    held = models.JSONField(default=list)
    #: The day ("2026-10-05", Petar's clock) the daily summary last went.
    summary_day = models.TextField(blank=True, default="")
    #: Event wakes in the flood guard's window.
    wakes = models.JSONField(default=list)
    created_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "heartbeat_state"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"],
                                               name="heartbeat_state_one")]


class HeartbeatBeat(models.Model):
    """One beat: what woke it, and whether it was skipped and why, or what it did and cost.

    A beat is either the heartbeat's own, on its duties, in the Heartbeat chat, or one
    on a long-running piece of work (`work_id`), in that work's own chat.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: "timer", "event", "due", "now" (asked for), "answer" (Petar answered the queue)
    #: or "summary" (the daily summary's time).
    trigger = models.TextField()
    #: The piece of work it was on, or None for the heartbeat's own duties.
    work_id = models.BigIntegerField(null=True, blank=True)
    #: The duties it said it acted on (`heartbeat.DUTIES` ids).
    duties = models.JSONField(default=list)
    #: The events it was handed, as in `HeartbeatState.pending`.
    events = models.JSONField(default=list)
    #: "skipped", "running", "done" or "failed".
    status = models.TextField(default="running")
    #: Why it was skipped, or what went wrong.
    reason = models.TextField(blank=True, default="")
    #: How it ended: "nothing", "note" or "telegram", and what it said.
    outcome = models.TextField(blank=True, default="")
    said = models.TextField(blank=True, default="")
    #: Every tool it called, in order: [{"name", "held"?}].
    tools = models.JSONField(default=list)
    cost = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    started_at = models.FloatField()
    finished_at = models.FloatField(null=True, blank=True)
    #: "turn", a turn in a chat that grew with every beat (until 18 November 2026), or "job",
    #: a background job of its own, started fresh from a written brief (`rouh/heartbeat_jobs.py`).
    kind = models.TextField(default="turn", db_default="turn")
    #: The background job a beat of kind "job" ran as (`objects.Run`), or "".
    run_id = models.TextField(blank=True, default="", db_default="")
    #: What the beat was about, each "kind:ref" ("task:182", "run:abc", "quest:4", "mail:<thread>"),
    #: so only those subjects' records were in its brief (`heartbeat_jobs.subjects_of`).
    subjects = models.JSONField(default=list, db_default=[])

    class Meta:
        db_table = "heartbeat_beats"
        indexes = [models.Index(fields=["org_id", "user_id", "started_at"],
                                name="heartbeat_beats_whose")]


class HeartbeatSubject(models.Model):
    """What the heartbeat did about one subject, a few lines, newest last: a task, a step, a run, a
    quest or a mail thread (`rouh/heartbeat_jobs.py`).

    A beat is handed only the records of the subjects it is about, so a beat on task 1 never
    carries task 2, and none carries a chat that grew with every beat before it."""

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: "task", "step", "run", "quest" or "mail".
    kind = models.TextField()
    #: The task's or step's id, the run's id, the quest's record id, the mail thread's id.
    ref = models.TextField()
    title = models.TextField(blank=True, default="")
    #: [{"at", "beat", "text"}], newest last, at most `heartbeat_jobs.SUBJECT_LINES`.
    lines = models.JSONField(default=list)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "heartbeat_subjects"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "kind", "ref"],
                                               name="heartbeat_subject_one")]


class HeartbeatApproval(models.Model):
    """One thing a heartbeat may not do by itself, waiting for Petar's yes or no.

    `tool` and `args` are exactly what runs on a yes, and nothing else does; an empty `tool` is a
    decision with nothing to run. `what`, `to_whom`, `why` and `cost` are said to him as they are.
    `duty` or `work_id` says what raised it.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    beat_id = models.BigIntegerField(null=True, blank=True)
    #: The piece of work it is for, or None.
    work_id = models.BigIntegerField(null=True, blank=True)
    #: The duty that raised it ("mail", "payments", ...), or "".
    duty = models.TextField(blank=True, default="")
    tool = models.TextField(blank=True, default="")
    args = models.JSONField(default=dict)
    what = models.TextField()
    to_whom = models.TextField(blank=True, default="")
    why = models.TextField(blank=True, default="")
    cost = models.TextField(blank=True, default="")
    #: Whether other work waits on this answer, which lets its Telegram past the hourly limit.
    blocking = models.BooleanField(default=False)
    #: "waiting", "yes", "no" or "failed" (a yes whose action could not run).
    state = models.TextField(default="waiting")
    #: "screen" or "telegram".
    answered_on = models.TextField(blank=True, default="")
    #: What the action answered, on a yes.
    result = models.TextField(blank=True, default="")
    asked_at = models.FloatField()
    answered_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "heartbeat_approvals"
        indexes = [models.Index(fields=["org_id", "user_id", "state"],
                                name="heartbeat_approvals_whose")]


# --- quests: the long-running work the heartbeat carries (`rouh/quests.py`) ------------


class LongWork(models.Model):
    """One quest's record, such as a money experiment the owner runs as a quest.

    A quest is a numbered task tagged Quest (`task_id`, `task_number`), whose goal, rules,
    plan and notebook are files in its folder; this is what must not live in git: its
    dates, its budget, its own spending cap under the Payments caps, its ledger (its own
    table), its chat, whether the heartbeat carries it, its events and what is its own.
    The table keeps its first name, `long_work`.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    title = models.TextField()
    #: Its task: the object's id ("task-89") and its number (89), which is the quest's.
    task_id = models.TextField(blank=True, default="")
    task_number = models.IntegerField(default=0)
    #: A copy of the four files in its task, written with them, read only without them.
    goal = models.TextField(blank=True, default="")
    rules = models.TextField(blank=True, default="")
    plan = models.TextField(blank=True, default="")
    notebook = models.TextField(blank=True, default="")
    #: "on" or "paused".
    state = models.TextField(default="on")
    #: Whether the heartbeat works on it at all.
    carried = models.BooleanField(default=True)
    #: Its own chat, where every beat on it runs, made at its first beat.
    chat_id = models.TextField(blank=True, default="")
    #: Where its earlier beats ran, before it was a record of its own (the Heartbeat chat).
    earlier_chat_id = models.TextField(blank=True, default="")
    started_at = models.FloatField(default=0)
    #: When it ends; 0 for no end.
    ends_at = models.FloatField(default=0)
    #: Its hard cap in dollars: its model and tool spend plus its card charges. 0 for none.
    budget = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    #: The most one card purchase for it may be, under the Payments caps.
    spend_cap = models.DecimalField(max_digits=10, decimal_places=2, default=50)
    #: Model spend on it before it had a chat of its own (in the Heartbeat chat).
    spent_before = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    #: Events for it not yet handed to a beat.
    pending = models.JSONField(default=list)
    #: What is its own: {"runs", "threads", "files"}.
    own = models.JSONField(default=dict)
    due_at = models.FloatField(default=0)
    due_what = models.TextField(blank=True, default="")
    last_beat_at = models.FloatField(default=0)
    last_full_at = models.FloatField(default=0)
    created_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "long_work"
        indexes = [models.Index(fields=["org_id", "user_id"], name="long_work_whose")]


class LongWorkLedger(models.Model):
    """One amount of a piece of work's money, in or out.

    Written by a beat, by Petar, by a card purchase (`payments.fill_card`) or by a Stripe
    payment (`payments.webhook`); `ref` is the charge's or the payment's id, which is
    written once. A Stripe payment that came from no piece of work has no `work_id`.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    work_id = models.BigIntegerField(null=True, blank=True)
    #: "in" or "out".
    direction = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.TextField(default="USD")
    what = models.TextField()
    #: "heartbeat", "owner" ("petar" on older rows), "card" or "stripe".
    by = models.TextField()
    ref = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "long_work_ledger"
        indexes = [models.Index(fields=["org_id", "user_id", "work_id", "at"],
                                name="long_work_ledger_whose")]
        constraints = [models.UniqueConstraint(
            fields=["org_id", "user_id", "ref"], condition=~Q(ref=""),
            name="long_work_ledger_ref_once")]
