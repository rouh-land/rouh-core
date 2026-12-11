"""A larger change a guest asked for on a shared page, and the share's own switch for the paid API
(`rouh/models/guestwork.py`, `rouh/guest_requests.py`).

Petar, 11 December 2026 (task 182): a guest's big change runs on their own subscription, on the paid API when their
share allows it, or waits for the owner's approval of that very request. A new table, and one new column with a
database default of false, so the code before this reads on unchanged.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0308_offsite_sent'),
    ]

    operations = [
        migrations.AddField(
            model_name='pageguest',
            name='large_on_api',
            field=models.BooleanField(default=False, db_default=False),
        ),
        migrations.CreateModel(
            name='GuestRequest',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('owner_id', models.TextField()),
                ('org_id', models.TextField(blank=True, default='')),
                ('kind', models.TextField(default='page')),
                ('doc', models.TextField(blank=True, default='')),
                ('title', models.TextField(blank=True, default='')),
                ('room', models.TextField(blank=True, default='')),
                ('who_id', models.TextField(blank=True, default='')),
                ('who_name', models.TextField(blank=True, default='')),
                ('who_email', models.TextField(blank=True, default='')),
                ('who_kind', models.TextField(default='guest')),
                ('share_token', models.TextField(blank=True, default='')),
                ('words', models.TextField(blank=True, default='')),
                ('quote', models.TextField(blank=True, default='')),
                ('section', models.TextField(blank=True, default='')),
                ('edited_words', models.TextField(blank=True, default='')),
                ('why_large', models.TextField(blank=True, default='')),
                ('estimate_usd', models.FloatField(default=0)),
                ('estimate_tokens', models.IntegerField(default=0)),
                ('route', models.TextField(blank=True, default='')),
                ('status', models.TextField(default='waiting')),
                ('said', models.TextField(blank=True, default='')),
                ('edits', models.JSONField(default=list)),
                ('cost_usd', models.FloatField(default=0)),
                ('list_usd', models.FloatField(default=0)),
                ('case_id', models.TextField(blank=True, default='')),
                ('run_ref', models.TextField(blank=True, default='')),
                ('card', models.IntegerField(blank=True, null=True)),
                ('decided_by', models.TextField(blank=True, default='')),
                ('decided_at', models.FloatField(blank=True, null=True)),
                ('created_at', models.FloatField()),
                ('updated_at', models.FloatField()),
            ],
            options={
                'db_table': 'guest_requests',
                'indexes': [models.Index(fields=['owner_id', 'org_id', 'status'], name='guest_requests_open'),
                            models.Index(fields=['who_id', 'doc'], name='guest_requests_who')],
            },
        ),
    ]
