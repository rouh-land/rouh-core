"""``python manage.py slow_pages``: the slowest pages and readings, from what really happened. Only reads.

    python manage.py slow_pages              the last 7 days
    python manage.py slow_pages --days 1     the last day
    python manage.py slow_pages --json       the same, as JSON

What the person opened and waited for in the browser (`ui.ready` in the event log) and the server's
own time for each code path (`analytics.request_hourly`), both from `rouh/request_times.py`. A job
asks the core for it with ``core_command slow_pages`` (`rouh/core_commands.py`).
"""
from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from rouh import request_times


class Command(BaseCommand):
    help = "The slowest pages and readings of the last days (rouh/request_times.py). Only reads."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=float, default=7)
        parser.add_argument("--most", type=int, default=20)
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, **opts):
        days, most = opts["days"], opts["most"]
        if opts["json"]:
            self.stdout.write(json.dumps({"browser": request_times.browser_slowest(days, most),
                                          "server": request_times.server_slowest(days, most)}, indent=1))
            return
        self.stdout.write(request_times.said(days, most))
