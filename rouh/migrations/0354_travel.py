"""Travel's two tables (`rouh/models/travel.py`): the whole packing list, and the trips made from it."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0353_notion_import'),
    ]

    operations = [
        migrations.CreateModel(
            name='TravelList',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('groups', models.JSONField(blank=True, default=list)),
                ('note', models.TextField(blank=True, db_default='', default='')),
                ('read', models.JSONField(blank=True, db_default={}, default=dict)),
                ('updated_at', models.FloatField(db_default=0, default=0)),
            ],
            options={
                'db_table': 'travel_list',
                'constraints': [models.UniqueConstraint(fields=('org_id', 'user_id'), name='travel_list_one')],
            },
        ),
        migrations.CreateModel(
            name='TravelTrip',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('source', models.TextField(db_default='you', default='you')),
                ('events', models.JSONField(blank=True, db_default=[], default=list)),
                ('place', models.TextField()),
                ('map_name', models.TextField(blank=True, db_default='', default='')),
                ('start', models.DateField()),
                ('end', models.DateField()),
                ('weather', models.JSONField(blank=True, db_default={}, default=dict)),
                ('scene', models.TextField(db_default='city', default='city')),
                ('on', models.JSONField(blank=True, db_default=[], default=list)),
                ('chose', models.BooleanField(db_default=False, default=False)),
                ('choosing_at', models.FloatField(db_default=0, default=0)),
                ('moved', models.BooleanField(db_default=False, default=False)),
                ('packed', models.JSONField(blank=True, db_default={}, default=dict)),
                ('off', models.JSONField(blank=True, db_default=[], default=list)),
                ('counts', models.JSONField(blank=True, db_default={}, default=dict)),
                ('extra', models.JSONField(blank=True, db_default=[], default=list)),
                ('state', models.TextField(db_default='open', default='open')),
                ('learned', models.JSONField(blank=True, db_default={}, default=dict)),
                ('used_at', models.FloatField(db_default=0, default=0)),
                ('ready_told_at', models.FloatField(db_default=0, default=0)),
                ('back_told_at', models.FloatField(db_default=0, default=0)),
                ('created_at', models.FloatField(db_default=0, default=0)),
            ],
            options={
                'db_table': 'travel_trip',
                'indexes': [models.Index(fields=['org_id', 'user_id', 'start'], name='travel_trip_start')],
            },
        ),
    ]
