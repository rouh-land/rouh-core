"""A calendar first connected to a new Rouh is kept in memory from 90 days back, with everything ahead
(`rouh/synapse/sources/calsync.py`, `since`).

A row that is here already gets no `since`: that calendar was read whole, and stays as it is.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [("rouh", "0336_mini_me_late")]

    operations = [migrations.RunSQL(
        "ALTER TABLE synapse.calendar_sync ADD COLUMN IF NOT EXISTS since timestamptz;",
        "ALTER TABLE synapse.calendar_sync DROP COLUMN IF EXISTS since;")]
