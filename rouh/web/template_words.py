"""Rouh's templates as they are, or in Content's words while that is on (`rouh/wording.py`).

Django keeps each template once it is read, so the two are kept apart by name: turning the switch shows on the
next page opened, with nothing started again. Only Rouh's own templates are touched, and only what they say
themselves: it happens before anything of the person's is put into one.
"""
from __future__ import annotations

from pathlib import Path

from django.template.loaders import cached

from .. import content, wording

OURS = str(Path(__file__).resolve().parents[1] / "templates")


class Loader(cached.Loader):
    def cache_key(self, template_name, skip=None):
        return super().cache_key(template_name, skip) + ("-content" if content.on() else "")

    def get_contents(self, origin):
        text = super().get_contents(origin)
        if content.on() and str(origin.name).startswith(OURS):
            return wording.markup(text)
        return text
