"""What is uploaded from Notion: the exports, and each thing in them (`rouh/notion_import.py`)."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0352_dream_first_pictures'),
    ]

    operations = [
        migrations.CreateModel(
            name='NotionImport',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('uid', models.TextField(unique=True)),
                ('name', models.TextField()),
                ('size', models.BigIntegerField()),
                ('parts', models.IntegerField()),
                ('state', models.TextField(default='uploading')),
                ('error', models.TextField(blank=True, default='')),
                ('claim', models.TextField(blank=True, default='')),
                ('beat', models.FloatField(default=0)),
                ('done', models.IntegerField(default=0)),
                ('total', models.IntegerField(default=0)),
                ('public_key', models.TextField(blank=True, default='')),
                ('counts', models.JSONField(default=dict)),
                ('made_at', models.FloatField()),
                ('ready_at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'notion_import',
                'indexes': [models.Index(fields=['org_id', 'user_id', '-id'], name='notion_import_whose')],
            },
        ),
        migrations.CreateModel(
            name='NotionItem',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('n', models.IntegerField()),
                ('last', models.IntegerField()),
                ('up', models.IntegerField(default=-1)),
                ('kind', models.TextField()),
                ('apart', models.BooleanField(default=False)),
                ('key', models.TextField()),
                ('about', models.TextField()),
                ('grp', models.TextField(default='archive')),
                ('moved', models.BooleanField(default=False)),
                ('size', models.BigIntegerField(default=0)),
                ('problem', models.TextField(blank=True, default='')),
                ('made_from', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='rouh.notionimport')),
            ],
            options={
                'db_table': 'notion_item',
                'indexes': [models.Index(fields=['made_from', 'up', 'n'], name='notion_item_inside'), models.Index(fields=['made_from', 'problem', 'n'], name='notion_item_problem')],
                'constraints': [models.UniqueConstraint(fields=('made_from', 'n'), name='notion_item_once')],
            },
        ),
    ]
