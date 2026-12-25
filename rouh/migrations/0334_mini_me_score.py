"""Mini Me: which kind of moment a draft was for, the replies its answer offered, and how much of what the owner
really said was in it."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rouh", "0333_run_link_words")]
    operations = [
        migrations.AddField("chiefdraft", "moment", models.TextField(default="work", db_default="work")),
        migrations.AddField("chiefdraft", "offer", models.JSONField(default=dict, blank=True, db_default={})),
        migrations.AddField("chiefdraft", "score", models.IntegerField(null=True, blank=True)),
        migrations.AddField("chiefdraft", "score_points", models.JSONField(default=list, blank=True, db_default=[])),
        migrations.AddField("chiefdraft", "score_why", models.TextField(blank=True, default="", db_default="")),
        migrations.AddField("chiefdraft", "scored_by", models.TextField(blank=True, default="", db_default="")),
        migrations.AddField("chiefdraft", "scored_at", models.FloatField(default=0, db_default=0)),
        migrations.AddIndex("chiefdraft", models.Index(fields=["org_id", "user_id", "-id"], name="chief_draft_scored",
                                                       condition=models.Q(score__isnull=False))),
    ]
