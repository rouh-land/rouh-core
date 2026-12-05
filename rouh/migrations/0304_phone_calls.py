"""Rouh Phone (`rouh/calls/`, `rouh/models/calls.py`).

Petar, 5 December 2026: "rouh can you build voice calling". Two new tables: the organisation's phone
setup (its number, routing, what is kept, the brain's secret sealed) and the normalized call record.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0303_teams'),
    ]

    operations = [
        migrations.CreateModel(
            name='PhoneCall',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField(blank=True, default='')),
                ('call_id', models.TextField(unique=True)),
                ('vendor', models.TextField()),
                ('vendor_ref', models.TextField(blank=True, db_index=True, default='')),
                ('mode', models.TextField(default='A')),
                ('direction', models.TextField(default='inbound')),
                ('from_number', models.TextField(blank=True, default='')),
                ('to_number', models.TextField(blank=True, default='')),
                ('caller_kind', models.TextField(default='stranger')),
                ('caller_name', models.TextField(blank=True, default='')),
                ('contact_id', models.TextField(blank=True, default='')),
                ('lab', models.BooleanField(default=False)),
                ('scenario', models.TextField(blank=True, default='')),
                ('started_at', models.FloatField(default=0)),
                ('answered_at', models.FloatField(default=0)),
                ('ended_at', models.FloatField(default=0)),
                ('outcome', models.TextField(blank=True, default='')),
                ('transcript', models.JSONField(blank=True, default=list)),
                ('recording_url', models.TextField(blank=True, default='')),
                ('actions', models.JSONField(blank=True, default=list)),
                ('summary', models.TextField(blank=True, default='')),
                ('cost_usd', models.FloatField(default=0)),
                ('duration_s', models.IntegerField(default=0)),
                ('first_audio_ms', models.IntegerField(default=0)),
                ('turn_ms', models.JSONField(blank=True, default=list)),
                ('longest_silence_ms', models.IntegerField(default=0)),
                ('transferred', models.BooleanField(default=False)),
                ('errors', models.JSONField(blank=True, default=list)),
                ('told_owner', models.BooleanField(default=False)),
                ('made_at', models.FloatField(default=0)),
                ('updated_at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'phone_calls',
                'indexes': [models.Index(fields=['org_id', 'started_at'], name='phone_calls_when')],
            },
        ),
        migrations.CreateModel(
            name='PhoneSetup',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('answering', models.BooleanField(default=False)),
                ('number', models.TextField(blank=True, default='')),
                ('number_vendor', models.TextField(blank=True, default='')),
                ('number_ref', models.TextField(blank=True, default='')),
                ('owner_numbers', models.JSONField(blank=True, default=list)),
                ('transfer_to', models.TextField(blank=True, default='')),
                ('greeting', models.TextField(blank=True, default='')),
                ('keep', models.TextField(blank=True, default='transcript')),
                ('keep_days', models.IntegerField(default=90)),
                ('routing', models.JSONField(blank=True, default=dict)),
                ('caps', models.JSONField(blank=True, default=dict)),
                ('lab', models.JSONField(blank=True, default=dict)),
                ('brain_secret_sealed', models.TextField(blank=True, default='')),
                ('health', models.JSONField(blank=True, default=dict)),
                ('saved_by', models.TextField(blank=True, default='')),
                ('saved_at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'phone_setups',
                'constraints': [models.UniqueConstraint(fields=('org_id',), name='phone_setups_one')],
            },
        ),
    ]
