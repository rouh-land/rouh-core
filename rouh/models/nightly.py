"""The nightly runs: the feature run's nights and the services they signed up for, and the code refactoring
run's nights (`rouh/nightly_feature.py`, `rouh/nightly_refactor.py`).
"""
from django.db import models


class NightlyFeatureNight(models.Model):
    """One night of the nightly Rouh feature run: its run, what it built, and Petar's answer.

    Written when the night starts, before the run does, so there is always a row. The run
    fills in what it built when it asks its one question (`nightly_feature.ask`), and the
    answer is written here when Petar gives it (`decision_sources.NightlySource`).
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: 1, 2, 3, ... for this person.
    number = models.IntegerField()
    run_id = models.TextField(blank=True, default="")
    #: The port the run's browser opens DevTools on, on loopback, so Rouh can fill the
    #: vault's card into its checkout (`payments.fill_card_in_run`).
    browser_port = models.IntegerField(default=0)
    #: "running", "ended" or "failed" (it never started; `why` says why).
    state = models.TextField(default="running")
    why = models.TextField(blank=True, default="")
    started_at = models.FloatField()
    #: What the run built, as it asked about it.
    feature = models.TextField(blank=True, default="")
    switch = models.TextField(blank=True, default="")
    built = models.TextField(blank=True, default="")
    try_it = models.TextField(blank=True, default="")
    saves = models.TextField(blank=True, default="")
    #: Workspace paths of its screenshots, and of the night's report page.
    screenshots = models.JSONField(default=list, blank=True)
    report = models.TextField(blank=True, default="")
    asked_at = models.FloatField(null=True, blank=True)
    #: Petar's answer: "accepted", "rejected" or "other", with his own words for other.
    verdict = models.TextField(blank=True, default="")
    words = models.TextField(blank=True, default="")
    decided_at = models.FloatField(null=True, blank=True)
    #: The run that reverts and cancels it, on Reject and undo.
    undo_run_id = models.TextField(blank=True, default="")
    #: When a later night's brief carried the answer on, so it is carried once.
    handed_on = models.FloatField(null=True, blank=True)
    #: What Parameters asked of this night when it started, {"total", and each kind}: the number
    #: of genes it has to finish, not a ceiling on the ideas it may try (`nightly_feature.progress`).
    target = models.JSONField(default=dict, blank=True)
    #: How many of each kind it finished, written when the night ends, and why it ended short of
    #: its target when it did: an operational blocker, in words, never "no good idea".
    filled = models.JSONField(default=dict, blank=True)
    short_why = models.TextField(blank=True, default="")
    #: Each time Rouh sent the run back to work short of its target: {"at", "done"}.
    nudges = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "nightly_feature_nights"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"],
                                               name="nightly_feature_night_number")]


class NightlyFeatureService(models.Model):
    """A service a night signed up for: counted against the two a night, its login sealed.

    The service log Petar reads is the task's services.md, which the run writes before
    every sign-up; this row is what Rouh needs to hold itself: the count, the address, and
    the login the run made, sealed with `encryption.SecretBox` and never in a file.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    night_id = models.BigIntegerField()
    #: One lowercase word, as the address carries it: rouh+<service>@<Rouh's own mailbox's domain>
    #: (`inbox.own`).
    service = models.TextField()
    address = models.TextField()
    why = models.TextField(blank=True, default="")
    #: The user name the login is under, which may be shown; the password never is.
    login_name = models.TextField(blank=True, default="")
    login_sealed = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "nightly_feature_services"
        indexes = [models.Index(fields=["org_id", "user_id", "service"],
                                name="nightly_service_whose")]


class NightlyRefactorNight(models.Model):
    """One night of the nightly code refactoring run (`rouh/nightly_refactor.py`): its run,
    what it refactored and the commits it landed, and the run that undid them, if Petar asked.

    Written when the night's time comes, before the run starts, so a night that waits for the
    feature run to land is a row too, and its wait outlives a restart.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    #: 1, 2, 3, ... for this person.
    number = models.IntegerField()
    run_id = models.TextField(blank=True, default="")
    #: "waiting" (for the feature run, or the home task), "running", "ended" or "failed"
    #: (it never started; `why` says why).
    state = models.TextField(default="waiting")
    why = models.TextField(blank=True, default="")
    #: When its time came, and when its run started.
    started_at = models.FloatField()
    began_at = models.FloatField(null=True, blank=True)
    #: What the run said it did (`refactor_done`): "refactored", "nothing" or "failed", a summary,
    #: each item ({id, title, commits, files, result}), every commit it landed, and how many
    #: candidates are still on the list.
    outcome = models.TextField(blank=True, default="")
    summary = models.TextField(blank=True, default="")
    items = models.JSONField(default=list, blank=True)
    commits = models.JSONField(default=list, blank=True)
    left = models.IntegerField(default=0)
    reported_at = models.FloatField(null=True, blank=True)
    #: The run that reverts its commits, on Undo in the morning brief.
    undo_run_id = models.TextField(blank=True, default="")
    undone_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "nightly_refactor_nights"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"],
                                               name="nightly_refactor_night_number")]
