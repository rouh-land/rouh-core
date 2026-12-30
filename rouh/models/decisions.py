"""Decisions: everything waiting on the person, in one place (`rouh/decisions.py`)."""
from django.db import models
from django.db.models import Q


class Decision(models.Model):
    """One thing waiting on a person's answer, wherever it came from.

    A task's question, a heartbeat or quest approval, a goal step's decision, a run of the one
    program asking leave, a landing that collided: each source keeps its own record of what it
    asked, and this is the one copy of it that every place draws - the Decisions page, the
    task's page, the run's card, Telegram and Rouh's own `decisions` tool. `source` and
    `source_id` say where it came from, and `key` which question of it: a source that asks
    something new asks it under a new key, so an answer is always to the words it was given.
    The answer goes back through the source (`decision_sources`), once, whoever gave it and
    wherever. See `rouh/decisions.py` for what every column means.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: What the person says and sees for it, "Decision 42": 1 for their first decision and one
    #: more for each after, never given twice (`decision_numbers`, `decisions._Numbers`). None
    #: only for a row made by code older than numbers, until the next sync gives it one.
    number = models.IntegerField(null=True, blank=True)
    #: The handle (a482) a decision asked between 8 and 18 October 2026 was given. Nothing gives,
    #: shows or reads one any more (29 October 2026: the number is a decision's only name); the
    #: column is kept as the record of what was said then.
    handle = models.TextField(blank=True, default="", db_default="")
    #: "task", "goal", "approval", "run" or "conflict".
    source = models.TextField()
    #: The source's own id for it: a task's id, a step's folder, an approval's number, ...
    source_id = models.TextField()
    #: Which question of that source: its id and the words it asked, hashed.
    key = models.TextField()
    #: Where its context is (an address in Rouh), and what to call it there.
    link = models.TextField(blank=True, default="")
    context = models.TextField(blank=True, default="")
    #: The project it belongs to, for grouping ("Work", "Personal", "Rouh"), or "".
    project = models.TextField(blank=True, default="")
    #: Related questions share it, and are drawn together.
    batch = models.TextField(blank=True, default="")
    title = models.TextField()
    question = models.TextField()
    why = models.TextField(blank=True, default="")
    then = models.TextField(blank=True, default="")
    #: What Rouh already prepared: [{"label", "href"?, "text"?}].
    prepared = models.JSONField(default=list)
    #: [{"id", "label", "detail", "go"}]; `go` is an option that carries out the risk.
    options = models.JSONField(default=list)
    #: The small questions it holds, each answered with its options, all at once or one by
    #: one: [{"id", "label", "text", "href", "detail", "why", "sides"}]. A night of Synapse's
    #: changes of one kind is one decision with its changes here (`decision_sources`).
    items = models.JSONField(default=list, db_default=[])
    #: Its line on the Decisions page and in the tool's list (`decisions.line_of`): {"yes",
    #: "wait", "blocks", "tags", "advice"}, what a yes does and what waiting costs.
    line = models.JSONField(default=dict, db_default={})
    recommended = models.TextField(blank=True, default="")
    recommended_why = models.TextField(blank=True, default="")
    allow_other = models.BooleanField(default=True)
    #: "choice", "multi", "yes_no", "text", "date" or "approval".
    answer_type = models.TextField(default="choice")
    #: "now", "today", "soon" or "whenever".
    urgency = models.TextField(default="soon")
    due_at = models.FloatField(null=True, blank=True)
    #: "reversible", "money", "sending", "publishing" or "irreversible".
    risk = models.TextField(default="reversible")
    #: The risk in plain words, as the person confirms it: "Sends an email to ...".
    risk_note = models.TextField(blank=True, default="")
    #: open, snoozed, answered, applying, applied, failed, expired, withdrawn or dismissed.
    status = models.TextField(default="open")
    snoozed_until = models.FloatField(null=True, blank=True)
    #: {"choice": [option ids], "text": his own words, "said": the answer as a sentence}.
    answer = models.JSONField(default=dict)
    #: The account that answered, or "rouh" when he asked Rouh to decide.
    answered_by = models.TextField(blank=True, default="")
    #: "screen", "telegram", "voice", or where the source itself was answered.
    channel = models.TextField(blank=True, default="")
    #: What the source said when the answer went back to it.
    result = models.TextField(blank=True, default="")
    #: When the answer goes back to its source, so it can be undone until then.
    apply_at = models.FloatField(null=True, blank=True)
    #: The Telegram message it was sent in, so its buttons can be taken off once answered.
    telegram_message = models.BigIntegerField(null=True, blank=True)
    #: "action" for a hands-on step only the person can do (`rouh/actions.py`, Petar, 7
    #: November 2026), "decision" for a choice, "" for one not read yet, drawn as a decision
    #: until `actions.read_pending` reads it.
    kind = models.TextField(blank=True, default="", db_default="")
    #: An action's own page: {"do", "minutes", "steps": [{"id", "text", "href"?}], "after",
    #: "check", "story", "work": [{"label", "href"}], "ticked": [step ids], "qa": [{"q", "a",
    #: "at"}], "stale"?, "tries"?}. Empty for a decision.
    action = models.JSONField(default=dict, db_default={})
    created_at = models.FloatField()
    updated_at = models.FloatField()
    answered_at = models.FloatField(null=True, blank=True)
    resolved_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "decisions"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "source", "key"],
                                               name="decisions_one_per_question"),
                       models.UniqueConstraint(fields=["org_id", "user_id", "handle"],
                                               condition=~models.Q(handle=""),
                                               name="decisions_one_handle"),
                       models.UniqueConstraint(fields=["org_id", "user_id", "number"],
                                               condition=models.Q(number__isnull=False),
                                               name="decisions_one_number")]
        indexes = [models.Index(fields=["org_id", "user_id", "status"], name="decisions_whose"),
                   models.Index(fields=["status", "apply_at"], name="decisions_due"),
                   models.Index(fields=["org_id", "user_id", "kind", "status"],
                                name="decisions_kind")]


class DecisionEvent(models.Model):
    """One line of a decision's history: asked, snoozed, answered, undone, applied, withdrawn.

    Kept for good, beside the decision, so what was answered, by whom, where and with what
    result can always be read back."""

    id = models.BigAutoField(primary_key=True)
    decision_id = models.BigIntegerField()
    user_id = models.TextField()
    org_id = models.TextField()
    #: "asked", "changed", "snoozed", "woke", "answered", "undone", "applying", "applied",
    #: "failed", "withdrawn", "dismissed", "expired", "told".
    kind = models.TextField()
    by = models.TextField(blank=True, default="")
    channel = models.TextField(blank=True, default="")
    detail = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "decision_events"
        indexes = [models.Index(fields=["decision_id", "at"], name="decision_events_of")]


class DecisionGate(models.Model):
    """What the gate in front of the decisions said of one question (`rouh/decision_gate.py`).

    Petar, 18 October 2026: a question is put to him only when work he asked for has truly
    stopped without him and the answer is his to give. Every question a source asks is judged
    once, under its key, and this is that judgement: let through ("ask"), kept from him
    ("clear"), or still to be judged ("pending"). It is the log of what the gate refused, for
    whoever debugs it, and it is never drawn for him. A question he opened again himself is
    "ask" by "person", and is never judged again."""

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    source = models.TextField()
    source_id = models.TextField(blank=True, default="")
    #: The question's key, as the decision has it (`decisions.key_of`).
    key = models.TextField()
    #: "pending", "ask" or "clear".
    verdict = models.TextField(default="pending")
    #: "code" (the source's own rule), "model" (the judge), "fallback" (the judge could not be
    #: asked) or "person" (he opened it again).
    by = models.TextField(blank=True, default="")
    reason = models.TextField(blank=True, default="")
    #: Rouh's recommendation instead of the question, in words.
    recommendation = models.TextField(blank=True, default="")
    #: The judge's reading of the work: "finished", "stopped" or "going".
    work = models.TextField(blank=True, default="")
    title = models.TextField(blank=True, default="")
    question = models.TextField(blank=True, default="")
    #: What the judge is given, kept so a pending question is judged as it was asked.
    facts = models.JSONField(default=dict)
    model = models.TextField(blank=True, default="")
    tries = models.IntegerField(default=0)
    #: When the judge may be asked again after it could not answer.
    retry_at = models.FloatField(null=True, blank=True)
    created_at = models.FloatField()
    judged_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "decision_gate"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "source", "key"],
                                               name="decision_gate_one_per_question")]
        indexes = [models.Index(fields=["org_id", "user_id", "verdict"], name="decision_gate_whose")]
