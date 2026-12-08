"""A try marked as not counted, and a try whose run was started for it alone (`rouh/trials/__init__.py`).

Petar, 8 December 2026, task 207 step 207-09: five tries went into the wrong journey, and the only way to clean
up was to delete them. A try can now be marked as not counted, with why and by whom, and put back; nothing is
deleted. And Delete on a try stops its run only when that run was started for that try alone, never a job's own
run that is testing several things. Columns added only, each with an empty default: nothing existing changes,
and the code before this reads on unchanged.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0306_purchase_cards'),
    ]

    operations = [
        migrations.AddField(model_name='trial', name='void_at',
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name='trial', name='void_why',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='trial', name='void_by',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='trial', name='run_alone',
                            field=models.BooleanField(default=False)),
    ]
