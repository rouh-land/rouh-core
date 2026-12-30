"""Reminders and the other things Rouh does at a time (`rouh/reminders.py`)."""
from django.db import models


class Reminder(models.Model):
    """One thing Rouh does at a time: says it, or does it.

    `kind` is `remind` (say these words to the person) or `do` (do this piece
    of work then, and say what was found; a goal's step Rouh is to do at a
    time is one of these, `timekeeper.schedule_step`), or `server` (one of
    Rouh's own server jobs, named by `job` and started by code, never a chat
    turn: the nightly Synapse run, `rouh/synapse/nightly.py`). `next_at` is the next moment it is due, in seconds since 1970,
    and None once a one-off has been said. The rule it repeats by is the four
    columns after it, read on its person's own clock (`reminders.Rule`, `clock.zone`).
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    kind = models.TextField(default="remind")
    #: One short line that says on its own what this is about, for the list and
    #: the morning brief (`reminders.title_of`). Empty until it is written: a
    #: row made before 8 October 2026, or without one, is given one by a model
    #: (`rouh/reminder_titles.py`).
    title = models.TextField(blank=True, default="")
    #: Everything else: the detail under the title, which Rouh is handed with
    #: it when it is due. May be empty when the title says it all.
    what = models.TextField()
    #: The conversation it is said in: the one it was asked for in.
    chat_id = models.TextField(blank=True, default="")
    #: "once", "daily", "weekdays", "weekly" or "monthly".
    repeat = models.TextField(default="once")
    #: "HH:MM", on the person's clock, for a rule that repeats.
    at_time = models.TextField(blank=True, default="")
    #: The days of a weekly rule, "mon,thu".
    days = models.TextField(blank=True, default="")
    #: The day of the month of a monthly rule.
    month_day = models.IntegerField(default=0)
    next_at = models.FloatField(null=True, blank=True)
    #: "on", "paused" or "done".
    state = models.TextField(default="on")
    created_at = models.FloatField()
    updated_at = models.FloatField()
    last_at = models.FloatField(null=True, blank=True)
    #: What happened the last time, in a line: what was said, or why not.
    last_said = models.TextField(blank=True, default="")
    fired = models.IntegerField(default=0)
    #: For a row of kind `server`, which of Rouh's own server jobs it starts
    #: (`reminders.SERVER_JOBS`); empty for every other row.
    job = models.TextField(blank=True, default="")
    #: The person's own words that asked for it, as a list of what they said, oldest first:
    #: what they typed on the Clockwork page, or their own messages in the chat a turn of
    #: theirs scheduled it from (`reminders.asked_of`). Never Rouh's words, an email's or a
    #: tool's. A turn it starts with nobody watching may share and give a trusted contact
    #: authority on these words alone (`tools.ToolRegistry._delegate`). Empty for a row
    #: nobody asked for in words: a goal's step, a server job.
    asked = models.JSONField(default=list, blank=True)
    #: The trusted contact it was made for (`TrustedContact.id`), under their Clockwork
    #: grant (Petar, 11 October 2026), or None for Petar's own. An owner other than
    #: Petar is how an item made for somebody else is told apart: no other flag.
    #: Their grant lets Rouh make and change only the items they own (`rouh/grants.py`).
    owner_contact_id = models.BigIntegerField(null=True, blank=True)
    #: Who an item made for a trusted contact goes to (Petar, 12 October 2026: Clockwork is a
    #: time modifier): "owner" ("petar" on older rows), told about what they told the
    #: owner (Clockwork alone); "contact", a message to them; "both". "" for the person's own
    #: items and for "owner".
    goes_to = models.TextField(blank=True, default="")
    #: The contact's other grants its work uses, beyond Clockwork itself ("memory", "use",
    #: "shared_task"): checked against what they hold each time it runs (`clockwork_grants`).
    uses = models.JSONField(default=list, blank=True)
    #: The words the contact gets when it goes to them, in their language.
    message = models.TextField(blank=True, default="")
    #: Where the contact gets it: "email" or "telegram"; "" for the channel of its case.
    channel = models.TextField(blank=True, default="")
    #: The case it was made in (`MailCase.id`): the contact's channels and the outbox's key.
    case_id = models.BigIntegerField(null=True, blank=True)
    #: Why a contact's item stopped when it came due: a grant it needs was taken away, or
    #: they were removed. Cleared when it is resumed.
    stopped_why = models.TextField(blank=True, default="")
    #: The silos it belongs to (`rouh/silos.py`, `Silo.key`): set as it is made from the chat or
    #: task it was made in, changed on its page; empty when nothing says, which is unlabelled.
    silos = models.JSONField(default=list, blank=True, db_default=[])
    #: Whether it is about Rouh itself - its code, its genes, its own upkeep - rather than the
    #: person's life (Petar, 18 October 2026, fr_5db528986cf6). Set as it is made: always for
    #: Rouh's own server jobs, by the model's `schedule` or Luna's reading of typed words for the
    #: rest; changed on Clockwork. One that also repeats is left out of the morning brief.
    about_rouh = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "reminders"
        indexes = [models.Index(fields=["org_id", "user_id"], name="reminders_whose"),
                   models.Index(fields=["state", "next_at"], name="reminders_due")]
