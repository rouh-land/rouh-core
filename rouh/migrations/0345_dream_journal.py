"""The dream journal's three tables (`rouh/models/dream_journal.py`): sealed dreams, which Rouh cannot open."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0344_synapse_attempt_held")]

    operations = [
        migrations.CreateModel(
            name="DreamJournal",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("org_id", models.TextField()),
                ("user_id", models.TextField()),
                ("public_key", models.TextField()),
                ("proof_hash", models.TextField()),
                ("made_at", models.FloatField()),
                ("erase_at", models.FloatField(blank=True, null=True)),
            ],
            options={"db_table": "dream_journal"},
        ),
        migrations.CreateModel(
            name="DreamWay",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("kind", models.TextField()),
                ("name", models.TextField(blank=True, default="")),
                ("envelope", models.TextField()),
                ("credential", models.TextField(blank=True, default="")),
                ("transports", models.JSONField(blank=True, default=list)),
                ("synced", models.BooleanField(default=False)),
                ("host", models.TextField(blank=True, default="")),
                ("made_at", models.FloatField()),
                ("journal", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ways",
                                              to="rouh.dreamjournal")),
            ],
            options={"db_table": "dream_way"},
        ),
        migrations.CreateModel(
            name="Dream",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("uid", models.TextField()),
                ("sealed", models.TextField()),
                ("rev", models.IntegerField(default=1)),
                ("saved_at", models.FloatField()),
                ("changed_at", models.FloatField()),
                ("journal", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dreams",
                                              to="rouh.dreamjournal")),
            ],
            options={"db_table": "dream"},
        ),
        migrations.AddConstraint(
            model_name="dreamjournal",
            constraint=models.UniqueConstraint(fields=("org_id", "user_id"), name="dream_journal_one_each")),
        migrations.AddConstraint(
            model_name="dreamway",
            constraint=models.UniqueConstraint(condition=models.Q(("kind", "passkey"), _negated=True),
                                               fields=("journal", "kind"), name="dream_way_one_of_a_kind")),
        migrations.AddIndex(model_name="dream", index=models.Index(fields=["journal", "-id"], name="dream_newest")),
        migrations.AddConstraint(
            model_name="dream",
            constraint=models.UniqueConstraint(fields=("journal", "uid"), name="dream_uid_once")),
    ]
