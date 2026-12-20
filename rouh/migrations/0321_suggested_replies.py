"""The replies an answer offers as buttons under it, and what became of each (`rouh/suggested_replies.py`).

A new table and nothing else: back drops it.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0320_general_retired'),
    ]

    operations = [
        migrations.CreateModel(
            name='SuggestedReply',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('session_id', models.TextField()),
                ('root', models.BigIntegerField()),
                ('message_id', models.BigIntegerField()),
                ('mode', models.TextField(default='one')),
                ('options', models.JSONField(default=list)),
                ('created_at', models.FloatField()),
                ('closed_at', models.FloatField(blank=True, null=True)),
                ('closed_how', models.TextField(blank=True, default='')),
            ],
            options={
                'db_table': 'suggested_replies',
                'indexes': [models.Index(fields=['session_id', 'root'], name='suggested_replies_chat')],
            },
        ),
    ]
