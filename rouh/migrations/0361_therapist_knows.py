from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0360_travel_trips")]

    operations = [
        migrations.AddField("therapist", "knows", models.TextField(blank=True, db_default="", default="")),
        migrations.AddField("therapist", "knows_at", models.FloatField(db_default=0, default=0)),
    ]
