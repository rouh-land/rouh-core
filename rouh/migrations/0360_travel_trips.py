"""Each trip keeps a list of its own and one of what is to do, and each new thing has its picture (`rouh/travel.py`)."""
from django.db import migrations, models


def keep(apps, schema_editor):
    """The trips there are stay as they are now, whatever is done to the whole list after this."""
    lists = apps.get_model("rouh", "TravelList").objects
    for row in lists.only("org_id", "user_id", "groups").iterator():
        apps.get_model("rouh", "TravelTrip").objects.filter(org_id=row.org_id, user_id=row.user_id, kept__isnull=True).update(kept=row.groups)


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0359_notion_look'),
    ]

    operations = [
        migrations.AddField(
            model_name='traveltrip',
            name='kept',
            field=models.JSONField(blank=True, default=None, null=True),
        ),
        migrations.AddField(
            model_name='traveltrip',
            name='todo',
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
        migrations.AddField(
            model_name='traveltrip',
            name='like',
            field=models.BigIntegerField(db_default=0, default=0),
        ),
        migrations.AddField(
            model_name='traveltrip',
            name='before',
            field=models.JSONField(blank=True, db_default={}, default=dict),
        ),
        migrations.CreateModel(
            name='TravelThing',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('key', models.TextField()),
                ('words', models.TextField()),
                ('data', models.BinaryField(null=True)),
                ('at', models.FloatField(db_default=0, default=0)),
                ('since', models.FloatField(db_default=0, default=0)),
                ('tries', models.IntegerField(db_default=0, default=0)),
                ('tried', models.FloatField(db_default=0, default=0)),
            ],
            options={
                'db_table': 'travel_thing',
                'constraints': [models.UniqueConstraint(fields=('org_id', 'user_id', 'key'), name='travel_thing_one')],
            },
        ),
        migrations.RunPython(keep, migrations.RunPython.noop),
    ]
