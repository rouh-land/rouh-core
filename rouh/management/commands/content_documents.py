"""``python manage.py content_documents``: the pages that were made from documents, and the way back.

‹owner›, 2 January 2027: a document they read becomes a normal page, by the conversion `content_page.follow` does
the first time it is opened. The document stays beside its page, untouched.

    python manage.py content_documents          # how many pages were made from a document, and how many typed on
    python manage.py content_documents --undo   # those nobody typed on are put aside, and their documents open as before

Put aside is the `.deleted` folder of the item, as a page deleted by hand is. One that was typed on is kept: the
words are in it and nowhere else.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "The pages made from documents, and the way back (rouh/content_page.py)."

    def add_arguments(self, parser):
        parser.add_argument("--undo", action="store_true")

    def handle(self, *args, undo=False, **options):
        from rouh import content_page, saving
        from rouh.config import config

        made = content_page.documents(config.assistant_repo)
        typed = [one for one in made if one["typed"]]
        if not undo:
            self.stdout.write(f"{len(made)} pages were made from a document, and {len(typed)} of them typed on since.")
            return
        for one in made:
            if not one["typed"] and one["md"].is_file():
                content_page.aside(one["page"])
        saving.poke()
        self.stdout.write(f"{len(made) - len(typed)} put aside; {len(typed)} were typed on and stay.")
