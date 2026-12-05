"""Rouh Phone: rented voice from several vendors, every decision in Rouh's own code (`rouh/calls/`).

Petar, 5 December 2026: "rouh can you build voice calling. I will give you the spec", with the spec
"Rouh Phone: Rented Voice with Multiple Vendors". Two tables:

- `PhoneSetup`: one per organisation - Rouh's number and which vendor carries it, the owner's own
  numbers (a call from one is the owner), where a call is handed over to, the greeting, what is kept
  of a call, the ordered vendor lists per job (inbound, outbound, SMS) with a monthly cap per vendor,
  and the secret the vendors' brain requests carry, sealed.
- `PhoneCall`: the normalized call record, the same whatever the vendor (spec, "Normalized call
  record"): who, when, which vendor and mode, the transcript, the recording link, the outcome, what
  was done, the cost, time to first audio and each turn's latency, and error codes.

Every row names its organisation, and a call names the person whose line it rang (`AGENTS.md`, "Whose
data is it").
"""
from django.db import models


class PhoneSetup(models.Model):
    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    #: Whether Rouh answers its number at all; off, a call hears the plain answering line.
    answering = models.BooleanField(default=False)
    #: Rouh's own number as +digits, the vendor that carries it and that vendor's id for it.
    number = models.TextField(blank=True, default="")
    number_vendor = models.TextField(blank=True, default="")
    number_ref = models.TextField(blank=True, default="")
    #: The owner's own numbers, +digits: a call from one is the owner.
    owner_numbers = models.JSONField(default=list, blank=True)
    #: Where a call is handed over to (the owner's mobile), +digits, or "".
    transfer_to = models.TextField(blank=True, default="")
    #: What Rouh says first, "" for the default.
    greeting = models.TextField(blank=True, default="")
    #: What is kept of a call (`phone.record.KEEPS`): "transcript" (the default), "recording", "summary".
    keep = models.TextField(blank=True, default="transcript")
    keep_days = models.IntegerField(default=90)
    #: {"inbound": [...], "outbound": [...], "sms": [...]}: vendor ids in the order they are tried.
    routing = models.JSONField(default=dict, blank=True)
    #: {vendor: dollars a month}: above it routing skips the vendor and tells the owner.
    caps = models.JSONField(default=dict, blank=True)
    #: The lab's test number (+digits) and its own settings.
    lab = models.JSONField(default=dict, blank=True)
    #: The secret every vendor's brain request carries, sealed (`encryption.SecretBox`).
    brain_secret_sealed = models.TextField(blank=True, default="")
    #: The last health check of each vendor: {vendor: {"ok": bool, "said": str, "at": float}}.
    health = models.JSONField(default=dict, blank=True)
    saved_by = models.TextField(blank=True, default="")
    saved_at = models.FloatField(default=0)

    class Meta:
        db_table = "phone_setups"
        constraints = [models.UniqueConstraint(fields=["org_id"], name="phone_setups_one")]


class PhoneCall(models.Model):
    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField(blank=True, default="")
    #: Rouh's own id for the call, "pc_" and 20 letters: what every turn and the vendor's socket carry.
    call_id = models.TextField(unique=True)
    vendor = models.TextField()
    #: The vendor's own id for it (Twilio's CallSid).
    vendor_ref = models.TextField(blank=True, default="", db_index=True)
    #: "A" (Rouh is the brain) or "B" (the vendor's brain with Rouh's tools).
    mode = models.TextField(default="A")
    direction = models.TextField(default="inbound")
    from_number = models.TextField(blank=True, default="")
    to_number = models.TextField(blank=True, default="")
    #: Who the caller was matched to: "owner", "trusted" or "stranger", with a name and contact.
    caller_kind = models.TextField(default="stranger")
    caller_name = models.TextField(blank=True, default="")
    contact_id = models.TextField(blank=True, default="")
    #: A lab call, and its scenario: never counted as a real one.
    lab = models.BooleanField(default=False)
    scenario = models.TextField(blank=True, default="")
    started_at = models.FloatField(default=0)
    answered_at = models.FloatField(default=0)
    ended_at = models.FloatField(default=0)
    #: "message", "answered", "transferred", "fallback", "failed", "missed", "" while it lasts.
    outcome = models.TextField(blank=True, default="")
    #: [{"who": "caller"|"rouh", "text": str, "at": float, "cut": bool}]
    transcript = models.JSONField(default=list, blank=True)
    recording_url = models.TextField(blank=True, default="")
    #: [{"kind": "message"|"end"|"transfer"|..., "at": float, ...}]
    actions = models.JSONField(default=list, blank=True)
    summary = models.TextField(blank=True, default="")
    cost_usd = models.FloatField(default=0)
    duration_s = models.IntegerField(default=0)
    first_audio_ms = models.IntegerField(default=0)
    #: Each turn's time from the caller's last word to Rouh's first, in ms.
    turn_ms = models.JSONField(default=list, blank=True)
    longest_silence_ms = models.IntegerField(default=0)
    transferred = models.BooleanField(default=False)
    errors = models.JSONField(default=list, blank=True)
    told_owner = models.BooleanField(default=False)
    made_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "phone_calls"
        indexes = [models.Index(fields=["org_id", "started_at"], name="phone_calls_when")]
