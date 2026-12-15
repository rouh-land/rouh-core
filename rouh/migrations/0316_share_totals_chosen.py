"""Sharing model totals with rouh.land reads off until somebody chooses (task 185, 185-07 item 12).

Until 15 December 2026 the toggle read On on every Rouh that never chose, so the day the release
side turned sending on, every such Rouh would have sent. Nothing has ever been sent: sending is
off for every Rouh (`ROUH_MODEL_OUTCOMES_SEND`). The column now holds None until a choice, and an
On written only as the old default goes back to None; an Off somebody chose stays. On the Creator
Rouh None reads On, as before (`modeldefaults.shares`).
"""

from django.db import migrations, models


def forward(apps, schema_editor):
    apps.get_model("rouh", "ModelDefaults").objects.filter(share_totals=True).update(share_totals=None)


def back(apps, schema_editor):
    apps.get_model("rouh", "ModelDefaults").objects.filter(share_totals__isnull=True).update(share_totals=True)


class Migration(migrations.Migration):

    dependencies = [
        ("rouh", "0315_old_map_gone"),
    ]

    operations = [
        migrations.AlterField(
            model_name="modeldefaults",
            name="share_totals",
            field=models.BooleanField(blank=True, default=None, null=True),
        ),
        migrations.RunPython(forward, back),
    ]
