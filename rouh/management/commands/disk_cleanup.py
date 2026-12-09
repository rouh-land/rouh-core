"""``python manage.py disk_cleanup``: the nightly clean-up, now (`rouh/disk_cleanup.py`).

    python manage.py disk_cleanup           remove what is over its limit, and write the row into What Rouh did
    python manage.py disk_cleanup --dry     only say what would go
    python manage.py disk_cleanup --last    what the last night's clean-up did

In a stack: docker compose exec -u rouh core python manage.py disk_cleanup --dry
"""
from __future__ import annotations

import asyncio

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "The nightly clean-up: old copies and leftovers of finished work over their limits, removed."

    def add_arguments(self, parser):
        parser.add_argument("--dry", action="store_true", help="only say what would go")
        parser.add_argument("--last", action="store_true", help="what the last night's clean-up did")

    def handle(self, *args, **opts):
        from rouh import disk_cleanup, telegram
        from rouh.tenancy import Tenancy

        if opts["last"]:
            self.stdout.write(disk_cleanup.describe()["human"])
            return
        result = asyncio.run(disk_cleanup.run(dry=opts["dry"]))
        line, detail = disk_cleanup.summary(result)
        self.stdout.write(("Would go: " if opts["dry"] else "") + line)
        self.stdout.write(detail)
        if not opts["dry"]:
            owner = telegram.phone_owner(Tenancy())
            if owner is not None and disk_cleanup.record(owner, result):
                self.stdout.write("Written into What Rouh did.")
