"""``python manage.py relay_watch``: the rouh.page relay opened from outside now (`rouh/relay_watch.py`).

    python manage.py relay_watch          open the relay's own address now and say what came back
    python manage.py relay_watch on       this Rouh operates the relay: tell its owner when it breaks
    python manage.py relay_watch off      stop telling (the check every Rouh makes goes on)

In the containers, from the machine: docker exec -u rouh <core> python manage.py relay_watch on
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "The rouh.page relay opened from outside, and whether this Rouh is told when it breaks."

    def add_arguments(self, parser):
        parser.add_argument("what", nargs="?", choices=["check", "on", "off"], default="check")

    def handle(self, *args, **opts):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        from rouh import relay_watch

        if opts["what"] in ("on", "off"):
            relay_watch.switch(opts["what"] == "on")
        got = relay_watch.canary(fresh=True)
        got.pop("heals", None)
        self.stdout.write(json.dumps({**relay_watch.status(), "now": got}, indent=2))
