"""``python manage.py synapse_heldout``: the sealed held-out benchmark on the live Master
(`rouh/synapse/heldout.py`, task 85, item 2). Creator Rouh only; every model call on the owner's Claude plan.

    python manage.py synapse_heldout write [--per-kind 9]    a new sealed set, written by this job alone
    python manage.py synapse_heldout run [--retrieval-only]  one pass of the set, its numbers kept
    python manage.py synapse_heldout last                    the newest pass, in words

A run that tunes Synapse must never call this or read its files: the set is sealed with the instance's key in
the data directory, and a pass keeps only numbers and ids.
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "The sealed held-out benchmark on the live Synapse Master."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("write", "run", "last"))
        parser.add_argument("--per-kind", type=int, default=9)
        parser.add_argument("--retrieval-only", action="store_true")
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, **opts):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        from rouh import telegram
        from rouh.synapse import heldout
        from rouh.tenancy import Tenancy

        owner = telegram.phone_owner(Tenancy())
        if owner is None:
            raise CommandError("This Rouh has no owner yet.")
        try:
            if opts["action"] == "write":
                got = heldout.write(owner, per_kind=opts["per_kind"], say=self.stdout.write)
                self.stdout.write(json.dumps(got, indent=1, default=str))
                return
            if opts["action"] == "run":
                got = heldout.run(owner, judge=not opts["retrieval_only"], say=self.stdout.write)
            else:
                kept = heldout.results()
                if not kept:
                    raise CommandError("No held-out pass yet.")
                got = kept[-1]
        except heldout.Refused as exc:
            raise CommandError(str(exc)) from exc
        if opts["json"]:
            self.stdout.write(json.dumps({k: v for k, v in got.items() if k != "rows"}, indent=1, default=str))
        self.stdout.write(heldout.human(got))
