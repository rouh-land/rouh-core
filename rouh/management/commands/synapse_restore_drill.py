"""``python manage.py synapse_restore_drill``: bring Synapse Master back from the newest nightly copy of the
database into a throwaway PostgreSQL and check it against the live one (`rouh/synapse/restore_drill.py`).

    python manage.py synapse_restore_drill            the drill, and its report
    python manage.py synapse_restore_drill --keep     leave the throwaway database's folder
    python manage.py synapse_restore_drill --last     the last drill's report

In the containers it runs for about ten minutes: start it in a one-off container of the core, so a
restart of the core does not end it.
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Restore Synapse Master from the newest nightly copy into a throwaway database, and check it."

    def add_arguments(self, parser):
        parser.add_argument("--keep", action="store_true")
        parser.add_argument("--last", action="store_true")
        parser.add_argument("--folder", default="")

    def handle(self, *args, **opts):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        from rouh.synapse import restore_drill

        got = restore_drill.last() if opts["last"] else restore_drill.run(keep=opts["keep"], folder=opts["folder"])
        self.stdout.write(json.dumps({k: v for k, v in got.items() if k != "steps"}, indent=1, default=str))
        self.stdout.write(got.get("human", ""))
