"""Another picture of one thing, asked for by hand, beside the ones it had (`rouh/travel_things.py`)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0367_status_is_optional'),
    ]

    operations = [
        migrations.AddField(model_name='travelthing', name='item', field=models.TextField(blank=True, db_default='', default='')),
        migrations.AddField(model_name='travelthing', name='also', field=models.TextField(blank=True, db_default='', default='')),
        migrations.AddField(model_name='travelthing', name='shown', field=models.BooleanField(db_default=False, default=False)),
    ]
