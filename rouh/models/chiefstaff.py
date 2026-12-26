"""Mini Me: his next message, drafted when work reports back or Rouh answers (`rouh/chief_of_staff.py`).

‹owner›, 25 December 2026: "every time a tasks stops working - either completes or stops or struggles or
something else, I have to decide what to do and act on it." One `ChiefDraft` is one such moment, kept whole
from the first one on: what he was shown, what trying the result found, every idea and why it was kept or
dropped, the draft, what he did and his own final words. It is the source of truth: what Rouh believes
about his taste (`ChiefTaste`) is only a reading of these rows, and can be thrown away and read again.
Every row carries `org_id` and `user_id` and is always asked for with both (`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class ChiefDraft(models.Model):
    """One moment that waited for him in a chat, and the message drafted for him there."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    chat_id = models.TextField()
    #: The report's own message in the chat, and the run that reported.
    report_id = models.BigIntegerField()
    run_id = models.TextField(blank=True, default="")
    #: How the work stopped, as the report says it: change, page, files, answer, needs_you, cut_short ... Or "chat",
    #: an answer of Rouh's in the chat itself (`rouh/chief_talk.py`).
    reported = models.TextField(blank=True, default="")
    #: trying (the result is being used), writing, ready (on the screen, waiting for him), acted (he did
    #: something, `choice`), auto (sent for him), superseded (newer work reported first), failed.
    state = models.TextField(default="writing")
    #: What kind of moment it was: work (work reported back), talk (a discussion) or quick (a passing question).
    moment = models.TextField(default="work", db_default="work")
    #: What else he could say, written with the draft: {"mode": "one" (instead of it) or "many" (added to it), "options":
    #: [text]}, {} for none; and which of them, by place, were in what he sent.
    others = models.JSONField(default=dict, blank=True, db_default={})
    took = models.JSONField(default=list, blank=True, db_default=[])
    #: Until 26 December 2026, the replies the answer itself offered: {"id", "options", "same"}. Kept, no longer written.
    offer = models.JSONField(default=dict, blank=True, db_default={})
    #: What he did: sent, loved, edited, picked (another choice beside it is in what he sent, `took`), own (his own words while a draft was there), before (his own words
    #: before the draft was ready), file (he sent only a file), feedback (he said what he thought of it, and it was drafted again),
    #: correct (there was nothing to do, and he said that was right). "" while nothing, and when it was sent for him.
    choice = models.TextField(blank=True, default="")

    #: Whether he was already writing when it was ready, null when that is not known; and whether he then added it to his own
    #: words. So one he read and passed over is told from one that came too late.
    came_late = models.BooleanField(null=True, blank=True)
    added = models.BooleanField(default=False, db_default=False)

    #: What he was shown: {"title", "report", "files", "said": [his messages in the chat, newest last]}.
    shown = models.JSONField(default=dict, blank=True)
    #: The run that tried the result, and what it found: {"tried", "saw", "faults", "feel", "not_tried"}.
    try_run = models.TextField(blank=True, default="")
    found = models.JSONField(default=dict, blank=True)
    #: What he is after, as the drafter read it, and each idea: {"angle", "idea", "kept", "why"}.
    after = models.TextField(blank=True, default="")
    ideas = models.JSONField(default=list, blank=True)
    draft = models.TextField(blank=True, default="")
    #: next, answer, redirect or close, or nothing: there was nothing for him to do or say, and `draft` is empty; how sure it was, 0 to 100; what in it needs his own yes.
    kind = models.TextField(blank=True, default="")
    sure = models.IntegerField(default=0)
    needs_yes = models.JSONField(default=list, blank=True)
    #: How likely he was to send it as it stood, 0 to 99, worked out from what became of the drafts before it, and how many
    #: those were (`rouh/chief_sure.py`); null on the cases from before 27 December 2026.
    confidence = models.IntegerField(null=True, blank=True)
    confidence_of = models.IntegerField(default=0, db_default=0)
    #: The drafter said this draft follows something somebody else wrote. Such a one is never sent by itself.
    outside = models.BooleanField(default=False, db_default=False)
    #: When it goes by itself unless he stops it, 0 when it does not; kept on one that went until its message is seen in the
    #: chat's record (`Desk.look`). `held`: he touched it, or was writing, so it waits for him for good.
    send_at = models.FloatField(default=0, db_default=0)
    held = models.BooleanField(default=False, db_default=False)
    #: The runs a draft sent by itself started or spoke to: [{"run", "at"}] (`rouh/chief_guess.py`).
    steered = models.JSONField(default=list, blank=True, db_default=[])
    model = models.TextField(blank=True, default="")
    #: Which notes on his taste it was given, by id.
    notes_used = models.JSONField(default=list, blank=True)

    final_words = models.TextField(blank=True, default="")
    #: The files that went with his message: [{"name", "kind"}]. Never scored; they let the judge tell a point only the
    #: file could have given him from one the draft should have seen (`rouh/chief_score.py`).
    files = models.JSONField(default=list, blank=True, db_default=[])
    #: What he thought of this draft, in his exact words, whole, and when. Kept beside `choice`, because he can say
    #: it of a message that was already sent for him too. Never a message, and never his yes to anything.
    feedback = models.TextField(blank=True, default="", db_default="")
    feedback_at = models.FloatField(default=0, db_default=0)
    #: The case whose feedback this one was drafted again from, 0 for the first draft under a report.
    again_of = models.BigIntegerField(default=0, db_default=0)
    #: The step that missed when he changed or replaced it: saw (never saw the problem), idea (never had the
    #: idea), choice (had it and dropped it), words (put it badly), other, or "" (nothing missed, or not read yet).
    missed = models.TextField(blank=True, default="")
    missed_why = models.TextField(blank=True, default="")
    #: How much of what he really said was in the draft, 0 to 100, null while it is not known or does not count
    #: (`rouh/chief_score.py`); the points it was worked out from, each {"text", "of": both|half|his|draft|file}, `file` one of his that
    #: only his file could have given him, which is in no sum; why, in
    #: a sentence; which version of the measure said so, and when it was looked at.
    score = models.IntegerField(null=True, blank=True)
    score_points = models.JSONField(default=list, blank=True, db_default=[])
    score_why = models.TextField(blank=True, default="", db_default="")
    scored_by = models.TextField(blank=True, default="", db_default="")
    scored_at = models.FloatField(default=0, db_default=0)
    #: He took back later what this message asked for, and in which words.
    undone_at = models.FloatField(default=0)
    undone_words = models.TextField(blank=True, default="")

    created_at = models.FloatField(default=0)
    #: When the try ended and the draft was on the screen, and when he acted.
    tried_at = models.FloatField(default=0)
    ready_at = models.FloatField(default=0)
    acted_at = models.FloatField(default=0)
    #: When the case was read for what it says about his taste (`chief_drafter.learn`), 0 until then.
    read_at = models.FloatField(default=0)
    #: How often its making was started (a restart starts it again), and why it failed.
    starts = models.IntegerField(default=0)
    failed_why = models.TextField(blank=True, default="")

    class Meta:
        db_table = "chief_draft"
        indexes = [
            models.Index(fields=["chat_id", "state"], name="chief_draft_chat"),
            models.Index(fields=["org_id", "user_id", "-created_at"], name="chief_draft_newest"),
            models.Index(fields=["state"], name="chief_draft_state"),
            models.Index(fields=["org_id", "user_id", "-id"], name="chief_draft_scored",
                         condition=models.Q(score__isnull=False)),
        ]


class ChiefChat(models.Model):
    """What sending by itself has to know of one chat: when Rouh last read somebody else's words there, and since when
    he has words or files of his own in its message box (0: none)."""

    chat_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    outside_at = models.FloatField(default=0, db_default=0)
    writing_at = models.FloatField(default=0, db_default=0)

    class Meta:
        db_table = "chief_chat"


class ChiefTaste(models.Model):
    """One thing believed about his taste, with the words of his it was read from."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    text = models.TextField()
    #: His own words, exactly, and the case and chat they are from.
    quote = models.TextField(blank=True, default="")
    draft = models.ForeignKey(ChiefDraft, on_delete=models.CASCADE, related_name="taste")
    chat_id = models.TextField(blank=True, default="")
    #: What wrote it, so a later way of learning can tell its own notes from these.
    made_by = models.TextField(default="one-case")
    #: When he said it is wrong, 0 while it stands. Kept, so it is not learned again.
    wrong_at = models.FloatField(default=0)
    created_at = models.FloatField(default=0)

    class Meta:
        db_table = "chief_taste"
        indexes = [models.Index(fields=["org_id", "user_id", "wrong_at"], name="chief_taste_whose")]
