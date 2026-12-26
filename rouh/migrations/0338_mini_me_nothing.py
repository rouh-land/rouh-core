"""Mini Me: version 3 of the measure counts the moments with nothing to do apart. No case answered so far is one, so each
keeps its score as it stands and nobody is asked about it again. The drafts still waiting in a box that only say there is
nothing to do, in the drafter's one fixed phrase for it, become that answer: a label over the box, not text in it. The old
words are kept in `shown`."""
from django.db import migrations

OLD = "No further action needed"


def carry(apps, schema_editor):
    drafts = apps.get_model("rouh", "ChiefDraft").objects
    drafts.filter(scored_by="2").update(scored_by="3")
    for row in drafts.filter(state="ready", kind="close", draft__startswith=OLD).iterator():
        row.shown = {**(row.shown or {}), "was": row.draft}
        row.kind, row.draft, row.offer = "nothing", "", {}
        row.save(update_fields=["shown", "kind", "draft", "offer"])


class Migration(migrations.Migration):
    dependencies = [("rouh", "0337_calendar_since")]
    operations = [migrations.RunPython(carry, migrations.RunPython.noop)]
