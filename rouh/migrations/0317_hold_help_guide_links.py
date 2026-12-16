"""The Guide links of a hold-for-help card, where the organisation changed them (`rouh/hold_help.py`).

The owner, 16 December 2026: every tip a hold shows links to the Guide, sometimes to more than one
place, and the links are edited on the Help texts page beside the words. One column, added with an
empty default, so every row there now keeps the registry's own links."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0316_share_totals_chosen")]

    operations = [
        migrations.AddField(model_name="holdhelptext", name="guide",
                            field=models.TextField(blank=True, default="")),
    ]
