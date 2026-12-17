"""General goes: its own messages are an ordinary chat, "Earlier messages" (`conversations.GENERAL`).

Petar, 17 December 2026: "Separate chats, and no General at all ... The 'New chat…' box is the one place to
write, so a person never has to choose a chat before speaking. Rouh names the chat and files it, which covers
General's job", and "Okay, do that."

One row is changed and one is added. The chat "conversation" keeps its id, every message, card, file and fork
it has, and its `created_at` and `last_activity`, so it sits in the list of chats where its last message puts
it; only its title becomes "Earlier messages" and it is no longer pinned. What it was is written down first,
in `app_state` under `general.retired` (its id, title and pin, and when), so this can be undone.

Back: the title and the pin are put back from that row, and the row goes. Nothing is ever deleted.
"""
import json
import time

from django.db import migrations

GENERAL = "conversation"
KEY = "general.retired"
TITLE = "\N{CARD INDEX DIVIDERS}\N{VARIATION SELECTOR-16} Earlier messages"


def forward(apps, schema_editor):
    Chat = apps.get_model("rouh", "Chat")
    AppState = apps.get_model("rouh", "AppState")
    row = Chat.objects.filter(id=GENERAL).first()
    if row is None or AppState.objects.filter(key=KEY).exists():
        return
    AppState.objects.create(key=KEY, value=json.dumps(
        {"id": GENERAL, "title": row.title, "pinned": row.pinned, "at": time.time()}))
    Chat.objects.filter(id=GENERAL).update(title=TITLE, pinned=False)


def back(apps, schema_editor):
    Chat = apps.get_model("rouh", "Chat")
    AppState = apps.get_model("rouh", "AppState")
    held = AppState.objects.filter(key=KEY).first()
    if held is None:
        return
    was = json.loads(held.value or "{}")
    Chat.objects.filter(id=was.get("id") or GENERAL).update(title=was.get("title"),
                                                           pinned=bool(was.get("pinned", True)))
    held.delete()


class Migration(migrations.Migration):

    dependencies = [("rouh", "0319_general_unfolded")]

    operations = [migrations.RunPython(forward, back)]
