"""Every version of a dream's picture is kept (`rouh/dream_stories.py`), and the list is in the order of the days. The
pictures there are become first versions in the next one."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("rouh", "0350_dream_way_back")]

    operations = [
        migrations.CreateModel(
            name="DreamPicture",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("how", models.TextField(default="first", db_default="first")),
                ("by", models.TextField(blank=True, default="", db_default="")),
                ("made_at", models.FloatField()),
                ("dream", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="pictures", to="rouh.dream")),
            ],
            options={"db_table": "dream_picture"},
        ),
        migrations.AddField("dreamjournal", "told_at", models.FloatField(default=0, db_default=0)),
        migrations.AddField("dream", "chosen", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="rouh.dreampicture")),
        migrations.AddField("dreampart", "picture", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="parts", to="rouh.dreampicture")),
        migrations.RemoveConstraint("dreampart", "dream_part_once"),
        migrations.AddConstraint("dreampart", models.UniqueConstraint(fields=["dream", "kind"], condition=models.Q(picture=None), name="dream_part_once")),
        migrations.AddConstraint("dreampart", models.UniqueConstraint(fields=["picture", "kind"], name="dream_picture_part_once")),
        migrations.AddIndex("dream", models.Index(fields=["journal", "-day", "-id"], name="dream_by_day")),
    ]
