"""Mini Me: which files went with a message of the owner's, and, for the cases judged before anybody asked, which had any."""
import json

from django.db import migrations, models


def files_of(row, said) -> list[dict]:
    """The files of the message a case ended with, from the chat's own record of it."""
    words = " ".join(row.final_words.split())
    for content in said:
        try:
            blocks = json.loads(content)
        except (TypeError, ValueError):
            continue
        if not isinstance(blocks, list):
            continue
        text = " ".join(" ".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict) and b.get("type") == "text").split())
        if words and words[:200] in text:
            return [{"name": str(b.get("name") or "")[:200], "kind": str(b.get("kind") or "file")[:20]}
                    for b in blocks if isinstance(b, dict) and b.get("type") == "attachment"][:20]
    return []


def look_back(apps, schema_editor):
    """The new version of the measure changes only cases with files, so the others keep their score as it stands and
    nobody is asked about them again; the ones with files are judged again (`chief_score.due`)."""
    Draft = apps.get_model("rouh", "ChiefDraft")
    Message = apps.get_model("rouh", "TranscriptMessage")
    for row in Draft.objects.filter(scored_by="1").only("id", "chat_id", "final_words", "acted_at", "choice").iterator():
        said = Message.objects.filter(session_id=row.chat_id, role="user", ts__gt=row.acted_at - 60, ts__lt=row.acted_at + 1800,
                                      content__contains='"attachment"').order_by("ts").values_list("content", flat=True)[:5]
        files = files_of(row, list(said))
        if files:
            Draft.objects.filter(id=row.id).update(files=files)
        if not files or row.choice in ("sent", "loved"):
            Draft.objects.filter(id=row.id).update(scored_by="2")


class Migration(migrations.Migration):
    dependencies = [("rouh", "0334_mini_me_score")]
    operations = [
        migrations.AddField("chiefdraft", "files", models.JSONField(default=list, blank=True, db_default=[])),
        migrations.RunPython(look_back, migrations.RunPython.noop),
    ]
