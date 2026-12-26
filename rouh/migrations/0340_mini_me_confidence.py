"""Mini Me: how likely the owner is to send each draft as it stands, and what sending one by itself needs to know:
when it goes, whether they stopped it, whether it follows somebody else's words, and which runs it steered."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0339_mini_me_others")]
    operations = [
        migrations.AddField("chiefdraft", "confidence", models.IntegerField(blank=True, null=True)),
        migrations.AddField("chiefdraft", "confidence_of", models.IntegerField(db_default=0, default=0)),
        migrations.AddField("chiefdraft", "outside", models.BooleanField(db_default=False, default=False)),
        migrations.AddField("chiefdraft", "send_at", models.FloatField(db_default=0, default=0)),
        migrations.AddField("chiefdraft", "held", models.BooleanField(db_default=False, default=False)),
        migrations.AddField("chiefdraft", "steered", models.JSONField(blank=True, db_default=[], default=list)),
        migrations.CreateModel(
            name="ChiefChat",
            fields=[
                ("chat_id", models.TextField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("user_id", models.TextField()),
                ("outside_at", models.FloatField(db_default=0, default=0)),
                ("writing_at", models.FloatField(db_default=0, default=0)),
            ],
            options={"db_table": "chief_chat"},
        ),
    ]
