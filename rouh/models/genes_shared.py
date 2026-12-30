"""Shared genes: the registry an organisation points at, and its lab (`rouh/genelab.py`)."""
from django.db import models


class GeneRegistry(models.Model):
    """The gene registry an organisation fetches shared genes from, and the key it pins.

    No row, or a row with no address, is the lab switched off: Rouh asks no registry
    anything until a person points it at one in Meta, Gene registry. What was last fetched is
    kept here only after its signature held against the pinned key.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    #: The registry's address, such as https://rouh.land/registry/; "" is off.
    url = models.TextField(blank=True, default="")
    #: The registry's Ed25519 public key, PEM, pinned here by a person.
    public_key = models.TextField(blank=True, default="")
    key_id = models.TextField(blank=True, default="")
    set_by = models.TextField(blank=True, default="")
    set_at = models.FloatField(default=0)
    #: The last index and blocklist whose signatures held, as their payloads.
    index = models.JSONField(default=dict, blank=True)
    blocklist = models.JSONField(default=dict, blank=True)
    #: When each was made by the registry (its own made_at), so an older one is refused.
    index_made_at = models.TextField(blank=True, default="")
    blocklist_made_at = models.TextField(blank=True, default="")
    fetched_at = models.FloatField(default=0)
    #: What went wrong the last time, said as a sentence; "" when it went well.
    error = models.TextField(blank=True, default="")
    error_at = models.FloatField(default=0)

    class Meta:
        db_table = "gene_registries"
        constraints = [models.UniqueConstraint(fields=["org_id"], name="gene_registry_one")]


class SharedGene(models.Model):
    """One shared gene in an organisation's lab: its contract, its files, its switch.

    Installed only on a person's yes, after its contract was shown to them, and always
    switched off at first. Its files are kept here and never run. Removing it deletes this
    row and its switch, and checks that nothing named for it is left.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    #: The registry's id, "<publisher>/<name>".
    gene = models.TextField()
    publisher = models.TextField()
    name = models.TextField()
    version = models.TextField()
    kind = models.TextField(blank=True, default="")
    #: The contract as the signed index gave it, and its hash, which the person saw.
    contract = models.JSONField(default=dict)
    contract_sha256 = models.TextField()
    #: The rest of the index's row: publisher, rating, provenance, as information.
    listing = models.JSONField(default=dict, blank=True)
    artifact_url = models.TextField()
    artifact_sha256 = models.TextField()
    artifact = models.BinaryField()
    #: Each file in it: {path, size, sha256}.
    files = models.JSONField(default=list, blank=True)
    #: How its Sigstore signature went: {state, said, identity}.
    sigstore = models.JSONField(default=dict, blank=True)
    #: Its own feature switch (`rouh/switches.py`), off when it arrives.
    switch = models.TextField()
    #: "lab", or "blocked" once the registry's blocklist names it.
    state = models.TextField(default="lab")
    blocked = models.JSONField(default=dict, blank=True)
    #: A newer version the index offers, with what changed in its contract; never installed by itself.
    update = models.JSONField(default=dict, blank=True)
    #: What the lab held just before it was installed, for the check after it is removed.
    before = models.JSONField(default=dict, blank=True)
    installed_by = models.TextField(blank=True, default="")
    installed_by_name = models.TextField(blank=True, default="")
    installed_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "shared_genes"
        constraints = [models.UniqueConstraint(fields=["org_id", "gene"], name="shared_gene_one")]


class GeneLabEvent(models.Model):
    """What was done in an organisation's lab, and by whom: installed, switched on or off,
    updated, removed and checked, blocklisted. The lab's history, kept after a gene is gone."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    gene = models.TextField()
    version = models.TextField(blank=True, default="")
    what = models.TextField()
    said = models.TextField(blank=True, default="")
    by = models.TextField(blank=True, default="")
    detail = models.JSONField(default=dict, blank=True)
    at = models.FloatField()

    class Meta:
        db_table = "gene_lab_events"
        indexes = [models.Index(fields=["org_id", "at"], name="gene_lab_events_when")]
