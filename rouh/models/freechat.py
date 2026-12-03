"""Free Chat: a chat answered by a Claude Code session (`rouh/freechat.py`).

One row for each free chat: whose it is, the Claude Code session it carries on, and the options it is
asked with. The chat itself, its messages and its tool lines are the ordinary chat's tables.
"""
from django.db import models


class FreeChat(models.Model):
    """A free chat: the chat it is, the session it carries on, and its options."""

    chat_id = models.TextField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The Claude Code session the next turn carries on (`claude --resume`), "" before the first.
    session = models.TextField(blank=True, default="")
    #: model, effort, where, may, context, browser, extra (`freechat.OPTIONS`).
    options = models.JSONField(default=dict, blank=True)
    #: The model that answered last, as Claude Code said it.
    model = models.TextField(blank=True, default="")
    turns = models.IntegerField(default=0)
    created_at = models.FloatField()
    last_at = models.FloatField()

    class Meta:
        db_table = "free_chat"
        indexes = [models.Index(fields=["org_id", "user_id", "-last_at"], name="free_chat_recent")]
