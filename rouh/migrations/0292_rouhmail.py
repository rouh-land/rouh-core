"""This Rouh's own address on rouhmail.com (`rouh/rouhmail.py`, `rouh/models/rouhmail.py`).

Expand only: two new tables, `rouhmail_boxes` and `rouhmail_messages`, and nothing else is touched. Going
back drops them, and the mail kept in them with them.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0291_spotify'),
    ]

    operations = [
        migrations.CreateModel(
            name='RouhMailbox',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField(blank=True, default='')),
                ('state', models.TextField(blank=True, default='')),
                ('address', models.TextField(blank=True, default='')),
                ('standing', models.TextField(blank=True, default='')),
                ('said', models.TextField(blank=True, default='')),
                ('sending', models.BooleanField(default=False)),
                ('send_new', models.BooleanField(default=False)),
                ('cap', models.IntegerField(default=0)),
                ('sent_today', models.IntegerField(default=0)),
                ('hold_days', models.IntegerField(default=0)),
                ('wake_hash', models.TextField(blank=True, default='')),
                ('asked_at', models.FloatField(default=0)),
                ('took_at', models.FloatField(default=0)),
                ('trouble_at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'rouhmail_boxes',
                'constraints': [models.UniqueConstraint(fields=('org_id',), name='rouhmail_boxes_one')],
            },
        ),
        migrations.CreateModel(
            name='RouhMailMessage',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('direction', models.TextField()),
                ('remote_id', models.TextField(blank=True, default='')),
                ('message_id', models.TextField(blank=True, default='')),
                ('in_reply_to', models.TextField(blank=True, default='')),
                ('references', models.TextField(blank=True, default='')),
                ('from_addr', models.TextField(blank=True, default='')),
                ('from_name', models.TextField(blank=True, default='')),
                ('to_addr', models.TextField(blank=True, default='')),
                ('subject', models.TextField(blank=True, default='')),
                ('text', models.TextField(blank=True, default='')),
                ('files', models.JSONField(blank=True, default=list)),
                ('raw', models.BinaryField(blank=True, null=True)),
                ('size', models.IntegerField(default=0)),
                ('verified', models.BooleanField(default=False)),
                ('sent_at', models.FloatField(default=0)),
                ('made_at', models.FloatField(default=0)),
                ('read_at', models.FloatField(default=0)),
                ('state', models.TextField(blank=True, default='')),
                ('why', models.TextField(blank=True, default='')),
            ],
            options={
                'db_table': 'rouhmail_messages',
                'indexes': [models.Index(fields=['org_id', 'user_id', 'made_at'], name='rouhmail_messages_when')],
                'constraints': [models.UniqueConstraint(fields=('org_id', 'direction', 'remote_id'), name='rouhmail_messages_once')],
            },
        ),
    ]
