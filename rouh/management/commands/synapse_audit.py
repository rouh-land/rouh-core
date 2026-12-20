"""``python manage.py synapse_audit``: the audit of memory's own mistakes (`rouh/synapse/audit.py`, task 85).

    python manage.py synapse_audit run [--per-kind 40]   sample, grade on the owner's Claude plan, error rates
    python manage.py synapse_audit undo                  undo of each kind checked on real rows, rolled back
    python manage.py synapse_audit agree 3,17,41         the spot-checked samples the owner disagreed with
    python manage.py synapse_audit remeasure             the last run's rates again, without what memory took back
    python manage.py synapse_audit owner 20=wrong,25=right [--samples <file>]   the owner's own verdicts, by
                                                         spot-check number in the published samples (n40 for an
                                                         audit number)
    python manage.py synapse_audit recheck replaced|labels|labels-back [--apply] [--no-judge]
                                                         decisions held to the stricter rules of 85-05 and the
                                                         ones that break them taken back (`recheck.py`)
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Audit memory's links, merges, replaced facts, sensitivity labels and duplicates."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("run", "undo", "agree", "remeasure", "owner", "recheck"))
        parser.add_argument("numbers", nargs="?", default="")
        parser.add_argument("--per-kind", type=int, default=40)
        parser.add_argument("--apply", action="store_true", help="recheck: take back what breaks the rule")
        parser.add_argument("--samples", default="", help="owner: the published spot-check samples (JSON)")
        parser.add_argument("--no-judge", action="store_true", help="recheck: ask nothing, use the verdicts kept")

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
        elif opts["action"] == "recheck":
            from rouh.synapse import master, recheck

            ds = master.of(str(owner.org_id), str(owner.user_id))
            what = opts["numbers"]
            if what == "replaced":
                got = recheck.replacements(ds, apply=opts["apply"], judge=not opts["no_judge"], say=self.stdout.write)
            elif what == "labels":
                got = recheck.labels(ds, apply=opts["apply"], judge=not opts["no_judge"], say=self.stdout.write)
            elif what == "labels-back":
                got = recheck.labels_back(ds, apply=opts["apply"])
            else:
                raise CommandError("recheck replaced, recheck labels, or recheck labels-back")
            self.stdout.write(json.dumps(got, indent=1, default=str))
        elif opts["action"] == "owner":
            path = os.path.join(audit._dir(), "audit.json")
            with open(path, encoding="utf-8") as fh:
                result = json.load(fh)
            spot = {}
            for part in opts["numbers"].replace(" ", "").split(","):
                if part:
                    no, _, verdict = part.partition("=")
                    spot[no] = verdict
            samples = None
            if opts["samples"]:
                with open(opts["samples"], encoding="utf-8") as fh:
                    got = json.load(fh)
                samples = got.get("samples") if isinstance(got, dict) else got
            try:
                owner_said = audit.owner_says(result, spot, samples)
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=1, default=str)
            self.stdout.write(json.dumps(owner_said, indent=1))
        elif opts["action"] == "undo":
            self.stdout.write(json.dumps(audit.undo_check(owner), indent=1, default=str))
        else:
            with open(os.path.join(audit._dir(), "audit.json"), encoding="utf-8") as fh:
                result = json.load(fh)
            no = {int(x) for x in opts["numbers"].replace(" ", "").split(",") if x}
            self.stdout.write(json.dumps(audit.agreement(result, no), indent=1))
