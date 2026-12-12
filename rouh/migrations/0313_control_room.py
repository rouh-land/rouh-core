"""The Control room's slots and what is in them (`rouh/models/controlroom.py`, `rouh/controlslots.py`).
Two new tables only, so the code before it runs unchanged.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0312_evolution_night_instructions'),
    ]

    operations = [
        migrations.CreateModel(
            name='ControlSlot',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('position', models.IntegerField(default=0)),
                ('emoji', models.TextField(default='')),
                ('colour', models.TextField(default='blue')),
                ('word', models.TextField(blank=True, default='')),
                ('created_at', models.FloatField(default=0)),
                ('touched_at', models.FloatField(default=0)),
                ('taken_out_at', models.FloatField(default=0)),
                ('how', models.TextField(blank=True, default='')),
            ],
            options={
                'db_table': 'control_slot',
                'indexes': [models.Index(fields=['org_id', 'user_id', 'taken_out_at'], name='control_slot_whose')],
            },
        ),
        migrations.CreateModel(
            name='ControlItem',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('kind', models.TextField()),
                ('ref', models.TextField()),
                ('title', models.TextField(blank=True, default='')),
                ('position', models.IntegerField(default=0)),
                ('added_at', models.FloatField(default=0)),
                ('opened_at', models.FloatField(default=0)),
                ('slot', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='rouh.controlslot')),
            ],
            options={
                'db_table': 'control_item',
                'indexes': [models.Index(fields=['org_id', 'user_id', 'kind', 'ref'], name='control_item_whose')],
            },
        ),
    ]
