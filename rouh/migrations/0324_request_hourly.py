"""How long every reading of Rouh took, by code path and hour (`rouh/request_times.py`).

Petar, 20 December 2026: "You should have logs with time for loading, no?" A new table in the event log's
schema, of sums only: no row is rewritten and the running code does not read it."""
from django.db import migrations

SQL = r"""
CREATE TABLE IF NOT EXISTS analytics.request_hourly (
  hour         timestamptz NOT NULL,
  path         text        NOT NULL,
  n            bigint      NOT NULL DEFAULT 0,
  ms_sum       bigint      NOT NULL DEFAULT 0,
  ms_max       bigint      NOT NULL DEFAULT 0,
  db_ms_sum    bigint      NOT NULL DEFAULT 0,
  queries_sum  bigint      NOT NULL DEFAULT 0,
  failed       bigint      NOT NULL DEFAULT 0,
  under_100    bigint      NOT NULL DEFAULT 0,
  under_300    bigint      NOT NULL DEFAULT 0,
  under_1000   bigint      NOT NULL DEFAULT 0,
  under_3000   bigint      NOT NULL DEFAULT 0,
  over_3000    bigint      NOT NULL DEFAULT 0,
  PRIMARY KEY (hour, path)
);
"""


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0323_trial_sighting_by_trial'),
    ]

    operations = [
        migrations.RunSQL(SQL, reverse_sql="DROP TABLE IF EXISTS analytics.request_hourly"),
    ]
