"""The person's mail as Rouh watches it: Gmail's push and the mail alerts, the read-only mailboxes and
the ghost list, and the drafts the person changed before sending (`rouh/mail_alerts.py`,
`rouh/mailboxes.py`, `rouh/ghosts.py`, `rouh/draft_edits.py`).
"""
from django.db import models


# --- mail alerts on Telegram (`rouh/mail_alerts.py`) --------------------------


class GmailPush(models.Model):
    """One organisation's Gmail push: its Pub/Sub topic and the address Google posts to.

    The topic is in the organisation's own Google Cloud project, the one its
    OAuth client is in. The push address carries a random token, which is the
    only thing that lets a caller from outside reach it: kept sealed for showing
    to an administrator again, and as a hash for finding the organisation a
    notification belongs to without opening every row.
    """

    org_id = models.TextField(primary_key=True)
    topic = models.TextField(blank=True, default="")
    token_hash = models.TextField(unique=True)
    token_sealed = models.TextField()
    updated_at = models.FloatField(default=0)
    updated_by = models.TextField(blank=True, default="")
    #: When Google last posted a notification here, for anybody in it.
    last_push_at = models.FloatField(default=0)

    class Meta:
        db_table = "gmail_push"


class MailAlert(models.Model):
    """One person's mail alerts: on or off, the Gmail watch, and where reading got to."""

    user_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    enabled = models.BooleanField(default=False)
    #: The mailbox the watch is on, as Gmail named it when it was made.
    mailbox = models.TextField(blank=True, default="")
    #: Gmail's history id Rouh has read up to. Everything after it is new.
    history_id = models.TextField(blank=True, default="")
    watch_topic = models.TextField(blank=True, default="")
    watch_expires_at = models.FloatField(default=0)
    watch_renewed_at = models.FloatField(default=0)
    #: Why the last watch or the last look at the mailbox failed, in words.
    trouble = models.TextField(blank=True, default="")
    last_push_at = models.FloatField(default=0)
    last_checked_at = models.FloatField(default=0)
    # `guidance`, what the person said was worth a note to the small model
    # that judged each message, went with that model on 25 September 2026
    # (0025). The column is left in the database, with a default, so a Rouh
    # rolled back past it can still read and write a row.
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "mail_alerts"
        indexes = [models.Index(fields=["org_id", "enabled"], name="mail_alerts_org")]


class MailAlertSeen(models.Model):
    """One new message Rouh read for a person, and what Rouh did about it.

    Until 25 September 2026 a small model judged each message and this row
    said whether it was worth a note. Since then Rouh itself handles every
    message in a conversation of its own (`rouh/mail_alerts.py`), and the row
    is the record of that: where it got to, what was done, and the note that
    went to the phone. The columns kept their names, so rows from before read
    as what they were.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    message_id = models.TextField()
    at = models.FloatField()
    sender = models.TextField(blank=True, default="")
    subject = models.TextField(blank=True, default="")
    #: Handed to Rouh, rather than passed over (Spam, the Bin, a draft).
    #: Before 25 September 2026: judged worth a note.
    worth = models.BooleanField(default=False)
    #: What Rouh did about it, in one or two sentences; why it was passed over.
    why = models.TextField(blank=True, default="")
    #: A note about it went to the phone on Telegram.
    sent = models.BooleanField(default=False)
    #: What went wrong, when something did.
    error = models.TextField(blank=True, default="")
    # What the log shows (`MailAlerts.decisions`, 0015). Each with a default in
    # the database as well, so a Rouh rolled back past 0015 can still write a
    # row.
    #: Where it got to: "waiting" for Rouh, "handling", "handled",
    #: "unhandled" (Rouh could not finish, and the plain note went instead),
    #: "gone", "passed". Before 25 September 2026: "judged" or "unjudged".
    stage = models.TextField(blank=True, default="", db_default="")
    #: The sender's address, which `sender` (the name) leaves out.
    address = models.TextField(blank=True, default="", db_default="")
    #: Gmail's labels on it, as Gmail names them.
    labels = models.TextField(blank=True, default="", db_default="")
    #: The start of the message.
    snippet = models.TextField(blank=True, default="", db_default="")
    # `own`, the person's own address as the small model was told it, went
    # with that model (0025). The column stays, with its default.
    #: Which model handled it, and Rouh's own last words about it.
    model = models.TextField(blank=True, default="", db_default="")
    answer = models.TextField(blank=True, default="", db_default="")
    #: The Telegram note, word for word, every one that went about it.
    note = models.TextField(blank=True, default="", db_default="")
    #: Gmail's thread, and the conversation in Rouh it was handled in: the
    #: next message in the same thread is handled in the same conversation.
    thread_id = models.TextField(blank=True, default="", db_default="")
    chat_id = models.TextField(blank=True, default="", db_default="")
    #: It was the person's own mail, from one of their addresses, and Gmail
    #: confirmed it came from there: their instruction, carried out.
    from_petar = models.BooleanField(default=False, db_default=False)
    #: Rouh answered it by email.
    replied = models.BooleanField(default=False, db_default=False)
    # Its stages, written for everybody's mail for a few hours on 30 September
    # 2026 (`rouh/mail_flow.py`) and kept for those rows. Since that evening
    # somebody else's email is a case (`rouh/mail_cases.py`), which keeps its
    # own stages, and this row is its arrival log: seen, the conversation,
    # junk and why (stage "junk": skipped on arrival, or read as junk and moved
    # to Gmail's Spam, never deleted), and where the case got to. Only
    # Petar's own mail still writes `work` here.
    #: The sender is somebody Petar trusts, and how that was checked, in words.
    trusted = models.BooleanField(default=False, db_default=False)
    trust = models.TextField(blank=True, default="", db_default="")
    #: Petar had said who the sender is to him, so an answer may be sent.
    known = models.BooleanField(default=False, db_default=False)
    #: "rouh" (Rouh may see it through) or "petar" (the owner is needed), what
    #: they want or the owner's question, and when it was decided.
    triage = models.TextField(blank=True, default="", db_default="")
    triage_note = models.TextField(blank=True, default="", db_default="")
    triaged_at = models.FloatField(default=0, db_default=0)
    help_needed = models.BooleanField(default=False, db_default=False)
    reply_owed = models.BooleanField(default=False, db_default=False)
    #: The background jobs started for it: {"run", "title", "state", "at",
    #: and once it has finished "said", "ended", "seen"}.
    work = models.JSONField(default=list, db_default=[])
    #: "verified" or "blocked", in words, and when.
    outcome = models.TextField(blank=True, default="", db_default="")
    outcome_note = models.TextField(blank=True, default="", db_default="")
    outcome_at = models.FloatField(default=0, db_default=0)
    #: The answer's Gmail id, once it went, the moment one was claimed, and
    #: when it went: a message was answered once. Not written since every
    #: email became a case; a row carrying them is never answered again.
    reply_id = models.TextField(blank=True, default="", db_default="")
    reply_claimed_at = models.FloatField(default=0, db_default=0)
    replied_at = models.FloatField(default=0, db_default=0)
    drafted = models.BooleanField(default=False, db_default=False)
    #: When the last note about it reached the phone.
    told_at = models.FloatField(default=0, db_default=0)
    #: How many times Petar asked for it to be handled again.
    replays = models.IntegerField(default=0, db_default=0)

    class Meta:
        db_table = "mail_alert_seen"
        indexes = [models.Index(fields=["user_id", "org_id", "at"], name="mail_alert_seen_mine")]
        constraints = [
            models.UniqueConstraint(fields=["user_id", "message_id"],
                                    name="mail_alert_seen_once"),
        ]


# --- read-only mailboxes and the ghost list (`rouh/mailboxes.py`, `rouh/ghosts.py`) ---


class ReadMailbox(models.Model):
    """One mailbox a person connected to Rouh to be read and never written to.

    Not the Google connection (`GoogleConnection`), which is Rouh's own mailbox
    with every grant it acts through. This is one of the person's own
    mailboxes, as many as they connect, each granted `gmail.readonly` and
    nothing more, through their organisation's OAuth client. The tokens are
    sealed like every other credential. `scan` is the last look for sent mail
    nobody answered (`ghosts.py`), as JSON, so the brief can draw it at once.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    email = models.TextField(blank=True, default="")
    #: Google's own id of the account (`sub`), which stays when an address changes.
    google_account = models.TextField()
    access_sealed = models.TextField(blank=True, default="")
    refresh_sealed = models.TextField(blank=True, default="")
    expires_at = models.FloatField(default=0)
    scopes = models.TextField(blank=True, default="")
    connected_at = models.FloatField(default=0)
    needs_reconnect = models.BooleanField(default=False)
    trouble = models.TextField(blank=True, default="")
    #: JSON: the last look at the sent mail, and when it was made.
    scan = models.TextField(blank=True, default="")
    scanned_at = models.FloatField(default=0)

    class Meta:
        db_table = "read_mailboxes"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "google_account"],
                                               name="read_mailboxes_once_each")]
        indexes = [models.Index(fields=["org_id", "user_id"], name="read_mailboxes_whose")]


class GhostMark(models.Model):
    """What the person did about one email on the brief: deferred, dismissed or handled it.

    An unanswered ask of theirs, or unread mail in the inbox (fr_dfce915c2c6d).
    Kept in Rouh only: nothing about it is written to the mailbox. Keyed on
    the mailbox and the thread, and on the message it was given to, so a
    dismissed ask comes back when a new ask is sent in the same thread, and a
    new email in a handled conversation shows as new.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    mailbox_id = models.BigIntegerField()
    thread_id = models.TextField()
    message_id = models.TextField()
    #: "snoozed" (an ask deferred), "deferred" (an email that came in, deferred:
    #: read again by its id when its day comes), "dismissed", "handled", or
    #: "nudged" (a nudge was sent from the brief as a reply, `ghosts.send_nudge`).
    state = models.TextField()
    #: Until when a deferral holds; 0 for the others.
    until = models.FloatField(default=0)
    at = models.FloatField()

    class Meta:
        db_table = "ghost_marks"
        constraints = [models.UniqueConstraint(
            fields=["org_id", "user_id", "mailbox_id", "thread_id"], name="ghost_marks_one")]


# --- Drafts learn your edits (`rouh/draft_edits.py`) -----------------------


class DraftEdit(models.Model):
    """One email Rouh drafted on a card that the person changed before pressing Send.

    ``drafted`` is the draft as Rouh first wrote it and ``sent`` the email as it went, each
    ``{fields: {name: value}, body}``, kept whole; ``changes`` is each place they differ,
    ``{part, was, now}``. Recorded only, for a later analysis of how drafts should be
    written: nothing reads it back into a prompt. ``card`` and ``chat`` say where it was.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    at = models.FloatField()
    card = models.TextField(default="")
    chat = models.TextField(default="")
    to = models.TextField(default="")
    subject = models.TextField(default="")
    drafted = models.JSONField(default=dict)
    sent = models.JSONField(default=dict)
    changes = models.JSONField(default=list)

    class Meta:
        db_table = "draft_edits"
        indexes = [models.Index(fields=["org_id", "user_id", "-id"], name="draft_edits_newest")]
