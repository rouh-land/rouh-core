"""What Rouh takes a whole Notion to be, and its owner's corrections (`rouh/notion_read.py`)."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0361_therapist_knows'),
    ]

    operations = [
        migrations.AddField(
            model_name='notionitem',
            name='alone',
            field=models.TextField(blank=True, db_default='', default=''),
        ),
        migrations.AddField(
            model_name='notionitem',
            name='into',
            field=models.IntegerField(db_default=-1, default=-1),
        ),
        migrations.AddField(
            model_name='notionitem',
            name='thing',
            field=models.BigIntegerField(db_default=0, default=0),
        ),
        migrations.CreateModel(
            name='NotionFix',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('before', models.JSONField(default=dict)),
                ('made_at', models.FloatField()),
                ('made_from', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='fixes', to='rouh.notionimport')),
            ],
            options={
                'db_table': 'notion_fix',
                'indexes': [models.Index(fields=['made_from', '-id'], name='notion_fix_of')],
            },
        ),
        migrations.CreateModel(
            name='NotionRead',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('under', models.BigIntegerField(default=0)),
                ('state', models.TextField(default='waiting')),
                ('step', models.TextField(blank=True, default='')),
                ('done', models.IntegerField(default=0)),
                ('total', models.IntegerField(default=0)),
                ('error', models.TextField(blank=True, default='')),
                ('claim', models.TextField(blank=True, default='')),
                ('beat', models.FloatField(default=0)),
                ('made_at', models.FloatField()),
                ('counts', models.JSONField(default=dict)),
                ('made_from', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='reads', to='rouh.notionimport')),
            ],
            options={
                'db_table': 'notion_read',
                'indexes': [models.Index(fields=['made_from', '-id'], name='notion_read_of')],
            },
        ),
        migrations.CreateModel(
            name='NotionThing',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('n', models.IntegerField()),
                ('pages', models.IntegerField(default=1)),
                ('kind', models.TextField()),
                ('first', models.TextField()),
                ('sure', models.IntegerField(default=0)),
                ('lock', models.BooleanField(default=False)),
                ('how', models.TextField(default='map')),
                ('told', models.BooleanField(default=False)),
                ('said', models.TextField(blank=True, default='')),
                ('made_from', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='things', to='rouh.notionimport')),
            ],
            options={
                'db_table': 'notion_thing',
                'indexes': [models.Index(fields=['made_from', 'n'], name='notion_thing_of')],
            },
        ),
    ]
