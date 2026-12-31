"""The outcome `held` of a night of memory's test: held off, with nothing wrong, because the owner's Claude plan was
past the share memory leaves to them (`rouh/synapse/lab/night.py`, `_hold`; 31 December 2026)."""
from django.db import migrations

SQL = r"""
ALTER TABLE synapse.attempt DROP CONSTRAINT IF EXISTS attempt_outcome_known;
ALTER TABLE synapse.attempt ADD CONSTRAINT attempt_outcome_known CHECK (outcome IN
    ('running', 'kept', 'kept_experience', 'discarded', 'needs_decision', 'failed', 'baseline', 'held'));
"""

UNDO = r"""
UPDATE synapse.attempt SET outcome = 'failed' WHERE outcome = 'held';
ALTER TABLE synapse.attempt DROP CONSTRAINT IF EXISTS attempt_outcome_known;
ALTER TABLE synapse.attempt ADD CONSTRAINT attempt_outcome_known CHECK (outcome IN
    ('running', 'kept', 'kept_experience', 'discarded', 'needs_decision', 'failed', 'baseline'));
"""


class Migration(migrations.Migration):

    dependencies = [("rouh", "0343_orb_tentacle_switches_gone")]

    operations = [migrations.RunSQL(SQL, UNDO)]
