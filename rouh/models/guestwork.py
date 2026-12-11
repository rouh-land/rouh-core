"""A larger change asked for on a shared page, and where it runs (`rouh/guest_requests.py`).

Petar, 11 December 2026 (task 182): "you choose whether a share is allowed to go on paid API for bigger requests. if
yes, then it uses that. If not, tom's request waits for my approval. I need to approve each request of his ... if tom
has a subscription tied to his rouh.land ... then his subscription is used for that."

A guest's small change is made in their own turn, held to hard limits (`rouh/guest_limits.py`). Anything past a limit
becomes one of these rows, and runs as a boxed job (`one/boxed_job.py`) on the guest's own Claude subscription, on the
paid API when their share allows it, or on the owner's subscription only once the owner approved this very request.
A trusted contact's "use" level job is one of these too (`kind` "contact_job"), and waits for the owner the same way.

Every query names the owner and their organisation (`owner_id`, `org_id`): the row is the owner's, about a guest.
"""
from django.db import models


class GuestRequest(models.Model):
    id = models.BigAutoField(primary_key=True)
    #: The page's owner and their organisation: whose page it is, who approves, whose history the change goes in.
    owner_id = models.TextField()
    org_id = models.TextField(blank=True, default="")
    #: "page": a change to a shared page. "contact_job": a trusted contact's job, in its task folder.
    kind = models.TextField(default="page")
    #: The page, as the workspace names it, and its title; for a contact's job, the task folder it works in.
    doc = models.TextField(blank=True, default="")
    title = models.TextField(blank=True, default="")
    #: The page's shared room (`rouh/rooms.py`), where the proposal card is drawn.
    room = models.TextField(blank=True, default="")
    #: Who asked: their Rouh user id ("link:<token>" for a public link's visitor), name, address and kind
    #: ("guest", "link" or "contact"), and the share their permission came from.
    who_id = models.TextField(blank=True, default="")
    who_name = models.TextField(blank=True, default="")
    who_email = models.TextField(blank=True, default="")
    who_kind = models.TextField(default="guest")
    share_token = models.TextField(blank=True, default="")
    #: What they asked, word for word, the passage they selected, and the part of the page it is about.
    words = models.TextField(blank=True, default="")
    quote = models.TextField(blank=True, default="")
    section = models.TextField(blank=True, default="")
    #: The request as the owner changed it before approving it ("Approve and edit"), else "".
    edited_words = models.TextField(blank=True, default="")
    #: Which limit made it larger than a quick change, in words, and the size estimated before anything was sent.
    why_large = models.TextField(blank=True, default="")
    estimate_usd = models.FloatField(default=0)
    estimate_tokens = models.IntegerField(default=0)
    #: Where it runs: "guest_subscription", "api" or "owner_approved"; "" while it waits for the owner.
    route = models.TextField(blank=True, default="")
    #: waiting, running, done, declined, cancelled or failed.
    status = models.TextField(default="waiting")
    #: What came of it, in words: Rouh's summary of the change, or why it was not made.
    said = models.TextField(blank=True, default="")
    #: The page changes it made (`AskEdit` ids), each undoable.
    edits = models.JSONField(default=list)
    #: What it cost on the paid API (counted against the guest's monthly cap), and what the same job would have cost
    #: at list prices on a subscription.
    cost_usd = models.FloatField(default=0)
    list_usd = models.FloatField(default=0)
    #: For a contact's job: the case it came from and the task folder's run reference the case waits on.
    case_id = models.TextField(blank=True, default="")
    run_ref = models.TextField(blank=True, default="")
    #: The proposal card in the room, and the Telegram message, so both can be brought up to date.
    card = models.IntegerField(null=True, blank=True)
    decided_by = models.TextField(blank=True, default="")
    decided_at = models.FloatField(null=True, blank=True)
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "guest_requests"
        indexes = [models.Index(fields=["owner_id", "org_id", "status"], name="guest_requests_open"),
                   models.Index(fields=["who_id", "doc"], name="guest_requests_who")]
