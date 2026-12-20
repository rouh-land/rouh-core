"""``python manage.py synapse_audit``: the audit of memory's own mistakes (`rouh/synapse/audit.py`, task 85).

    python manage.py synapse_audit run [--per-kind 40]   sample, grade on the owner's Claude plan, error rates
    python manage.py synapse_audit undo                  undo of each kind checked on real rows, rolled back
    python manage.py synapse_audit agree 3,17,41         the spot-checked samples the owner disagreed with
    python manage.py synapse_audit remeasure             the last run's rates again, without what memory took back
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Audit memory's links, merges, replaced facts, sensitivity labels and duplicates."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("run", "undo", "agree", "remeasure"))
        parser.add_argument("numbers", nargs="?", default="")
        parser.add_argument("--per-kind", type=int, default=40)

    def handle(self, *args, **opts):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        from rouh import telegram
        from rouh.synapse import audit
        from rouh.tenancy import Tenancy

        owner = telegram.phone_owner(Tenancy())
        if owner is None:
            raise CommandError("This Rouh has no owner yet.")
        if opts["action"] == "run":
            got = audit.run(owner, per_kind=opts["per_kind"], say=self.stdout.write)
            self.stdout.write(json.dumps(got["rates"], indent=1))
        elif opts["action"] == "remeasure":
            self.stdout.write(json.dumps(audit.remeasure(owner), indent=1, default=str))
        elif opts["action"] == "undo":
            self.stdout.write(json.dumps(audit.undo_check(owner), indent=1, default=str))
        else:
            with open(os.path.join(audit._dir(), "audit.json"), encoding="utf-8") as fh:
                result = json.load(fh)
            no = {int(x) for x in opts["numbers"].replace(" ", "").split(",") if x}
            self.stdout.write(json.dumps(audit.agreement(result, no), indent=1))
