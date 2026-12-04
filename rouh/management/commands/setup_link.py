"""`python manage.py setup_link`: the address that opens this Rouh's first run, or signs its owner in.

For whoever runs Rouh's containers with Docker by hand, where nothing opens the page for them as
Rouh for Mac does: ``docker compose exec core python manage.py setup_link`` prints
``http://127.0.0.1:8420/setup?code=...``, and opening it does what Open Rouh in Rouh for Mac does
(`rouh/web/firstrun.py`). Each address works once: using it writes a new code.

A hosted Rouh (``ROUH_HOSTED=1``, `rouh/hosted.py`) prints its address on the relay instead, the only
way its customer reaches it, and only while it has no owner: the cell's helper hands it to the
control plane on rouh.land, which shows it to the customer once.
"""
from __future__ import annotations

import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Print the address that opens this Rouh's first run, or signs its owner in."

    def handle(self, *args, **opt):
        from rouh import hosted
        from rouh.web import firstrun

        if hosted.enabled():
            try:
                self.stdout.write(hosted.setup_link())
            except hosted.NotReady as exc:
                raise CommandError(str(exc)) from None
            return
        if not firstrun.code_file():
            raise CommandError("This Rouh has no setup code (ROUH_FIRST_RUN_CODE_FILE is not set): its owner "
                               "is made with python manage.py setup, and signs in with a password.")
        code = firstrun._code() or firstrun.new_code()
        port = os.environ.get("ROUH_PUBLISHED_PORT", "").strip() or "8420"
        self.stdout.write(f"http://127.0.0.1:{port}/setup?code={code}")
