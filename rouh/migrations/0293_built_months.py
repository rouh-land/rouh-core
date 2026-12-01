"""Built for you (`rouh/builtforyou.py`, `rouh/models/builtforyou.py`): the person's edits and shares of
their monthly page.

Expand only: one new table, `built_months`, and nothing else is touched. Going back drops it, with the
edits and the record of what was shared (rouh.land keeps its own copy until it is taken down there).
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0292_rouhmail'),
    ]

    operations = [
        migrations.CreateModel(
            name='BuiltMonth',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('month', models.TextField()),
                ('edits', models.JSONField(blank=True, default=dict)),
                ('shared', models.JSONField(blank=True, default=list)),
                ('state', models.TextField(blank=True, default='')),
                ('shared_at', models.FloatField(blank=True, null=True)),
                ('shared_by', models.TextField(blank=True, default='')),
                ('page', models.TextField(blank=True, default='')),
                ('updated_at', models.FloatField()),
            ],
            options={
                'db_table': 'built_months',
                'constraints': [models.UniqueConstraint(fields=('org_id', 'user_id', 'month'), name='built_month_one')],
            },
        ),
    ]
