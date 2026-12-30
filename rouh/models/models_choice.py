"""Which model answers: each organisation's choices on the Models page and its keys for other providers,
and what Rouh learns about the models from votes, double calls and how calls turned out
(`rouh/modeldefaults.py`, `rouh/providerkeys.py`, `rouh/modelvotes.py`, `rouh/llm.py`,
`rouh/modeloutcomes.py`).
"""
from django.db import models


class ModelDefaults(models.Model):
    """One organisation's models (`rouh/modeldefaults.py`): whether each box of the
    Models page is on Auto, its own manual set, and what it locked.

    No row, or an empty field, is the standard's, so a new organisation answers
    the way the standard says until somebody changes something on the Models page.
    """

    org_id = models.TextField(primary_key=True)
    #: Auto for the three tiers, and for every use, each on its own. On: that box follows
    #: the Rouh model service on rouh.land. While either is on, the day's anonymous counts
    #: are sent and double calls run. Petar, the evening of 18 October 2026: "Auto is a
    #: toggle. Sync is a one time button press." One `auto` for the page until 0186.
    auto_tiers = models.BooleanField(default=True)
    auto_uses = models.BooleanField(default=True)
    #: The manual set, `{"tiers": {...}, "uses": {...}}`: a tier's two models and its
    #: main one, and a use's choice (a tier, "off" or a model's id), kept while Auto is
    #: on and used for what is locked; empty until it is first written.
    manual = models.JSONField(blank=True, default=dict)
    #: The tiers and uses, by id, that Auto, Sync, Reset and a new standard leave alone.
    locked = models.JSONField(blank=True, default=list)
    #: What the last Sync or Reset replaced, `{"tiers": {...}, "uses": {...}}`, for its
    #: Undo; emptied by the next change.
    undo = models.JSONField(blank=True, default=dict)
    #: The mode, Best, Balanced or Saver (Petar, 23 October 2026), or "" for the service's
    #: default, Balanced. The manual set may also hold `bar`, the router's bar set by hand.
    mode = models.TextField(blank=True, default="")
    #: Petar, 24 October 2026: "a plain toggle 'Share anonymous totals with rouh.land'", apart
    #: from Auto, which it was part of until then (0213 carries each row's Auto over).
    #: None until somebody chooses: then on only on the Creator Rouh (`modeldefaults.shares`;
    #: 185-07, item 12, 15 December 2026, until then on everywhere).
    share_totals = models.BooleanField(null=True, blank=True, default=None)
    #: The blind comparisons, a second opt-in apart from the totals, off until somebody turns
    #: it on: it sends the person's own request to a second provider (`rouh/modelvotes.py`).
    compare = models.BooleanField(default=False)
    #: At most this many comparisons a person a day.
    compare_per_day = models.IntegerField(default=1)
    #: Whether this Rouh's plan features may be answered by Codex on the owner's own ChatGPT plan when Claude
    #: Code cannot answer on the owner's Claude plan (`rouh/codex_plan.py`, task 182): the owner's own consent.
    #: None until they choose, which reads on once Codex is signed in with ChatGPT.
    codex_fallback = models.BooleanField(null=True, blank=True, default=None)
    #: Who changed them last, and when.
    changed_by = models.TextField(blank=True, default="")
    changed_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "model_defaults"


class ModelProviderKey(models.Model):
    """An organisation's own key for a model provider, typed into Anatomy, Behaviour, Models
    (`rouh/providerkeys.py`): Google's Gemini API key or xAI's. Sealed with this instance's
    key (`rouh/encryption.py`) and never given back: the page is told only its last four."""

    pk = models.CompositePrimaryKey("org_id", "provider")
    org_id = models.TextField()
    provider = models.TextField()
    key_sealed = models.TextField()
    last4 = models.TextField(blank=True, default="")
    saved_by = models.TextField(blank=True, default="")
    saved_at = models.FloatField(default=0)

    class Meta:
        db_table = "model_provider_key"


class ModelVote(models.Model):
    """One blind comparison's vote (`rouh/modelvotes.py`): the use, the two models, which
    side each was on, and the vote. Never the request or either answer, and nothing that
    says whose: `org_id` is only which organisation's daily totals it goes into, as every
    row here is keyed (AGENTS.md, "Whose data is it")."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    use = models.TextField()
    #: The models on the left (A) and on the right (B), and which of them was the answer
    #: the person was given first: "a" or "b".
    model_a = models.TextField()
    model_b = models.TextField()
    first = models.TextField()
    #: a, b, tie or neither; "" while it waits, and skip once it was put away or ignored.
    vote = models.TextField(blank=True, default="")
    #: The day (UTC, YYYY-MM-DD) it was asked on, and whose daily totals it went into.
    day = models.TextField()
    counted_on = models.TextField(blank=True, default="")
    #: The one-time word the page votes with: it says nothing and is emptied once used.
    token = models.TextField(blank=True, default="")

    class Meta:
        db_table = "model_vote"
        indexes = [models.Index(fields=["org_id", "day"], name="model_vote_org_day")]


class ModelDouble(models.Model):
    """One double call's conclusion (`rouh/llm.py`): the same read-only request answered
    by two models and judged on the Cheaper tier. Never the request or the answers."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    use = models.TextField()
    first_model = models.TextField()
    first_effort = models.TextField(blank=True, default="")
    second_model = models.TextField()
    second_effort = models.TextField(blank=True, default="")
    #: first, second or same.
    winner = models.TextField()
    #: What each answer cost, and the judge: the second answer and the judge are what
    #: double calls add.
    first_cost_usd = models.FloatField(null=True, blank=True)
    second_cost_usd = models.FloatField(null=True, blank=True)
    judge_cost_usd = models.FloatField(null=True, blank=True)
    first_ms = models.IntegerField(null=True, blank=True)
    second_ms = models.IntegerField(null=True, blank=True)
    at = models.FloatField()
    #: The day whose counts it went into, once sent.
    counted_on = models.TextField(blank=True, default="")

    class Meta:
        db_table = "model_double"
        indexes = [models.Index(fields=["org_id", "at"], name="model_double_org_at")]


class ModelOutcome(models.Model):
    """How one call to a model turned out, and never what was asked or answered
    (`rouh/modeloutcomes.py`).

    A call is what a person sees as one: a turn, with every request it made, a run
    of the one program, or one request of anything else. Its outcome is read from
    what the person did next - asked again, pressed Redo or Stop, corrected it,
    rejected it with a reason - or from a run's own end, and is only quiet, never a
    success, once nothing of the kind came within the window (24 October 2026). `call` and `session_id` are what
    the signals find it by, here only: what leaves is counts (`modeloutcomes.payload`).
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField(blank=True, default="")
    call = models.TextField(unique=True)
    session_id = models.TextField(blank=True, default="")
    use = models.TextField()
    tier = models.TextField(blank=True, default="")
    model = models.TextField()
    effort = models.TextField(blank=True, default="")
    #: pending, failure, or quiet once the window passed with nothing said against it;
    #: "success" is what quiet was called until 24 October 2026, and is not one any more.
    outcome = models.TextField(default="pending")
    #: What made it a failure: repeated, redo, stopped, corrected, rejected, run_failed;
    #: "" for a quiet call (one_shot until 24 October 2026).
    signal = models.TextField(blank=True, default="")
    requests = models.IntegerField(default=0)
    cost_usd = models.FloatField(null=True, blank=True)
    latency_ms = models.IntegerField(null=True, blank=True)
    started_at = models.FloatField()
    ended_at = models.FloatField(null=True, blank=True)
    settled_at = models.FloatField(null=True, blank=True)
    #: The day (UTC, YYYY-MM-DD) whose counts it went into, once they were made.
    counted_on = models.TextField(blank=True, default="")
    #: The exchange of the conversation it answered, so the answer's (i) can be read back.
    root = models.BigIntegerField(null=True, blank=True)
    #: On Auto (`rouh/modelrouter.py`): the tier was the router's pick, or its fallback
    #: (`router_ok` false), with its one-line reason, how long it took and what it cost.
    auto = models.BooleanField(default=False)
    router_ok = models.BooleanField(default=False)
    route_reason = models.TextField(blank=True, default="")
    router_ms = models.IntegerField(null=True, blank=True)
    router_cost_usd = models.FloatField(null=True, blank=True)
    #: Requests of the call that failed (an error from the provider), counted for
    #: troubleshooting: since 24 October 2026 none of these numbers ranks a model.
    errors = models.IntegerField(default=0)

    class Meta:
        db_table = "model_outcome"
        indexes = [
            models.Index(fields=["org_id", "outcome"], name="model_outcome_open"),
            models.Index(fields=["session_id", "-started_at"], name="model_outcome_chat"),
        ]
