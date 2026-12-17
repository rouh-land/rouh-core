"""General's sub-chats become chats of their own, at the top of the list of chats (`forks.unfold`).

Petar, 17 December 2026: "Disassemble the general chat. Make each of the forks of the general chat a root
level chat. Keep the date respective of when the chat was really created. Leave in general only the
messages directly written to it."

A new column, `chat_fork.unfolded_at`, and one update: every fork of General still laid out beside it is
cut (`cut_at`), as a fork the person detaches is, and marked unfolded at the same moment. Nothing is
deleted and nothing else is changed: each keeps its row, so `parent_id` still says it came off General and
`at` still says how much of General it carries, which the model goes on reading above its first words
(`memory.Memory._window`) and its tier goes on following (`chatkinds.of_general`). The chat row is not
touched, so its `created_at` and `last_activity` are when it was really made and last used.

Back: every row marked unfolded is laid out beside General again (`cut_at` and `unfolded_at` cleared),
and the column goes. A fork cut before this, into a task or detached by the person, has no mark and is
never touched either way.
"""
import time

from django.db import migrations, models

GENERAL = "conversation"


def forward(apps, schema_editor):
    now = time.time()
    apps.get_model("rouh", "ChatFork").objects.filter(parent_id=GENERAL, cut_at__isnull=True).update(
        cut_at=now, unfolded_at=now)


def back(apps, schema_editor):
    apps.get_model("rouh", "ChatFork").objects.filter(unfolded_at__isnull=False).update(
        cut_at=None, unfolded_at=None)


class Migration(migrations.Migration):

    dependencies = [("rouh", "0318_build_estimate")]

    operations = [
        migrations.AddField(
            model_name="chatfork",
            name="unfolded_at",
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.RunPython(forward, back),
    ]
