"""What its owner wants done with an import from Notion, and the doing of it (`rouh/notion_plan.py`, `rouh/notion_doing.py`).

Each new column has a default in the database too: for the minute in which the old code still runs beside it."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0356_travel_posters'),
    ]

    operations = [
        migrations.AddField('notionimport', 'plan', models.JSONField(default=dict, db_default={})),
        migrations.AddField('notionitem', 'topic', models.TextField(blank=True, default='', db_default='')),
        migrations.AddField('notionitem', 'want', models.TextField(blank=True, default='', db_default='')),
        migrations.AddField('notionitem', 'ran', models.BigIntegerField(default=0, db_default=0)),
        migrations.AddIndex('notionitem', models.Index(fields=['made_from', 'topic', 'n'], name='notion_item_topic')),
        migrations.CreateModel(
            name='NotionRun',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('topic', models.TextField()),
                ('want', models.TextField()),
                ('state', models.TextField(default='waiting')),
                ('done', models.IntegerField(default=0)),
                ('total', models.IntegerField(default=0)),
                ('made', models.TextField(blank=True, default='')),
                ('counts', models.JSONField(default=dict)),
                ('error', models.TextField(blank=True, default='')),
                ('claim', models.TextField(blank=True, default='')),
                ('beat', models.FloatField(default=0)),
                ('made_at', models.FloatField()),
                ('made_from', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='runs', to='rouh.notionimport')),
            ],
            options={
                'db_table': 'notion_run',
                'indexes': [models.Index(fields=['made_from', '-id'], name='notion_run_of')],
            },
        ),
    ]
