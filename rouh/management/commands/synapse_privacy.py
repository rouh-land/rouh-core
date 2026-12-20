"""``python manage.py synapse_privacy``: privacy and deletion proved on this Rouh's Master
(`rouh/synapse/privacy.py`, task 85, item 6).

    python manage.py synapse_privacy leaks [--n 25]      adversarial probes as every other reader and silo
    python manage.py synapse_privacy forgotten [--n 60]  forgotten items checked for anything left
    python manage.py synapse_privacy outbound [--days 30] what left the machine, to which provider
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Leak probes, forget checks and the map of what leaves the machine, for Synapse Master."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("leaks", "forgotten", "outbound"))
        parser.add_argument("--n", type=int, default=0)
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, **opts):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        from rouh import telegram
        from rouh.synapse import master, privacy
        from rouh.tenancy import Tenancy

        owner = telegram.phone_owner(Tenancy())
        ds = master.of(str(owner.org_id), str(owner.user_id)) if owner is not None else None
        if ds is None:
            raise CommandError("This Rouh has no Synapse Master.")
        if opts["action"] == "leaks":
            got = [privacy.leak_probe(ds, a, n=opts["n"] or 25) for a in privacy.askers(ds)]
        elif opts["action"] == "forgotten":
            got = privacy.forgotten(ds, n=opts["n"] or 60)
        else:
            got = {"exports": privacy.EXPORTS, "outbound": privacy.outbound(opts["days"])}
        self.stdout.write(json.dumps(got, indent=1, default=str))
