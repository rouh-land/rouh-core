"""What a connected Rouh may do, as abilities, and which silos it reaches, as a set (task 189,
11 December 2026: Petar asked for "two columns ... what this person is allowed to do ... which silos
(multiselect)" in place of the five named levels), and an invite emailed from the person's own mail.

Adds columns, then writes every existing connection and connect link out as the abilities its level
gave and the silos its level and silo reached, so nothing any Rouh could do changes:

- Stranger: watch, comment. Known: and see free or busy, propose. Colleague and Family: and edit.
  Delegate: and decide for you.
- In one silo: that silo. In none: every silo of the organisation's own, less Personal for a
  Colleague and Work for Family (which those levels never reached).

The old `trust` and `silo` columns are kept and still filled: `trust` is what an older Rouh is told.
Going back removes the new columns; the old ones were never changed.
"""
from django.db import migrations, models

FROM_LEVEL = {
    "stranger": ["watch", "comment"],
    "known": ["watch", "comment", "status", "propose"],
    "colleague": ["watch", "comment", "status", "propose", "edit"],
    "family": ["watch", "comment", "status", "propose", "edit"],
    "delegate": ["watch", "comment", "status", "propose", "edit", "decide"],
}


def _silo_keys(Silo, org: str, cache: dict) -> list[str]:
    if org not in cache:
        keys = []
        for key in Silo.objects.filter(org_id=org).order_by("position", "id").values_list("key", flat=True):
            if key not in keys:
                keys.append(key)
        cache[org] = keys or ["work", "personal"]
    return cache[org]


def _fill(apps, schema_editor):
    Silo = apps.get_model("rouh", "Silo")
    cache: dict = {}
    for name in ("LinkPeer", "LinkInvite"):
        Model = apps.get_model("rouh", name)
        for row in Model.objects.all().iterator():
            if row.can:
                continue
            level = row.trust if row.trust in FROM_LEVEL else "known"
            if row.silo:
                silos = [row.silo]
            else:
                silos = [k for k in _silo_keys(Silo, row.org_id, cache)
                         if not ((level == "colleague" and k == "personal") or (level == "family" and k == "work"))]
            Model.objects.filter(id=row.id).update(can=FROM_LEVEL[level], silos=silos)


class Migration(migrations.Migration):
    dependencies = [("rouh", "0310_link_invite_kept")]

    operations = [
        migrations.AddField("linkpeer", "can", models.JSONField(default=list, blank=True)),
        migrations.AddField("linkpeer", "silos", models.JSONField(default=list, blank=True)),
        migrations.AddField("linkinvite", "can", models.JSONField(default=list, blank=True)),
        migrations.AddField("linkinvite", "silos", models.JSONField(default=list, blank=True)),
        migrations.AddField("linkinvite", "sent_to", models.TextField(blank=True, default="")),
        migrations.AddField("linkinvite", "sent_at", models.FloatField(null=True, blank=True)),
        migrations.AddField("linkinvite", "send_failed", models.TextField(blank=True, default="")),
        migrations.RunPython(_fill, migrations.RunPython.noop),
    ]
