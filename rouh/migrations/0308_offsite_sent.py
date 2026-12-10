"""The copies that reached the bucket off this machine and were checked there (`rouh/models/offsite.py`).

The owner, 10 December 2026: with a bucket set up, no backup stays on the machine. The stack's backup part
removes a nightly copy only once one at least as new is recorded here. A new table only: nothing existing
changes, and the code before this reads on unchanged.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0307_trial_not_counted'),
    ]

    operations = [
        migrations.CreateModel(
            name='OffsiteSent',
            fields=[
                ('name', models.TextField(primary_key=True, serialize=False)),
                ('key', models.TextField()),
                ('bytes', models.BigIntegerField(default=0)),
                ('sha256', models.TextField(blank=True, default='')),
                ('read_back', models.TextField(blank=True, default='')),
                ('checked_at', models.FloatField(default=0)),
            ],
            options={'db_table': 'offsite_sent'},
        ),
    ]
