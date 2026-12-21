"""``python manage.py rouh_end``: what tells rouh.land this Rouh was deleted, signed, as one line of JSON.

    {"end": {"url": "https://rouh.land/relay/end", "body": {...}, "name": "Still Heron"}}
    {"end": null}      this Rouh is not registered on rouh.land: there is nobody to tell

For the programs outside a Rouh that delete it for good (`rouh uninstall --wipe`, Rouh for Mac, Rouh for
Windows): they ask for it before they delete, because only the Rouh's own key can sign it and that key goes
with the Rouh, and send `body` to `url` after, and only when the deletion is done. Printing it ends
nothing; sending it does. It holds a day (`birth.END_HOURS`), so keep it in memory and never in a file.
"""
import json

from django.core.management.base import BaseCommand

from rouh import birth
from rouh.models import DEFAULT_ORG_ID


class Command(BaseCommand):
    help = "The signed statement a deletion sends to rouh.land afterwards. Printing it changes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--org", default=DEFAULT_ORG_ID, help="the organisation (default: the first)")

    def handle(self, org, **_):
        self.stdout.write(json.dumps({"end": birth.signed_end(str(org))}, ensure_ascii=True, separators=(",", ":")))
