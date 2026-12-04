"""A replaced claim marked as an item is read (task 217, step 217-02, 4 December 2026).

When an item's reading says it updates an older item, the older claim it gives a new value for is marked
replaced at once (`dreaming.note_from_reading`), as a change of its own with its before-state and Undo, like a
night's. Such a change belongs to no night, so `synapse.dream_change.dream_id` may be empty. And an index of only the
uses the person engaged in, which the lift for recently used items reads in every walk (`walk.used_lift`):
without it that read scanned 1.7 million evaluation rows, about 150 ms per 400 items; with it 4 ms (measured
on the live database, 4 December 2026, in a transaction rolled back). Expand only: one column made nullable
and one index, nothing removed or rewritten. Going back first removes the changes no night made (their
notes go with them) and makes the column required again.
"""
from django.db import migrations

SCHEMA = r"""
ALTER TABLE synapse.dream_change ALTER COLUMN dream_id DROP NOT NULL;
CREATE INDEX IF NOT EXISTS use_engaged_at ON synapse.use (dataset_id, item_id, at) WHERE engaged;
"""

UNDO = r"""
DROP INDEX IF EXISTS synapse.use_engaged_at;
DELETE FROM synapse.dream_change WHERE dream_id IS NULL;
ALTER TABLE synapse.dream_change ALTER COLUMN dream_id SET NOT NULL;
"""


class Migration(migrations.Migration):

    dependencies = [("rouh", "0301_free_chat")]

    operations = [migrations.RunSQL(SCHEMA, UNDO)]
