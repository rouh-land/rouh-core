"""Each trip's own poster (`rouh/travel_posters.py`)."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0355_private_memory'),
    ]

    operations = [
        migrations.AddField(
            model_name='traveltrip',
            name='art',
            field=models.JSONField(blank=True, db_default={}, default=dict),
        ),
        migrations.CreateModel(
            name='TravelPoster',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('shape', models.TextField()),
                ('data', models.BinaryField()),
                ('at', models.FloatField(db_default=0, default=0)),
                ('trip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='posters', to='rouh.traveltrip')),
            ],
            options={
                'db_table': 'travel_poster',
                'constraints': [models.UniqueConstraint(fields=('trip', 'shape'), name='travel_poster_one')],
            },
        ),
    ]
