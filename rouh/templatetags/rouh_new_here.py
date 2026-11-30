"""``{% new_here_signin %}``: Caps Lock is on, and Show the password, on the pages in front of the
sign-in (`rouh/new_here.py`, night 57), and night 58's Did you mean gmail.com? (`rouh/first_door.py`).

It draws nothing while both switches are off; while either is on, a small script of its own
(`rouh/static/new_here_signin.js`) and which are on. Nobody is signed in on these pages, so the
switches read are the install's own.
"""
import json

from django import template
from django.utils.safestring import mark_safe

from rouh.web.assets import address

register = template.Library()


@register.simple_tag
def new_here_signin() -> str:
    from rouh import first_door, first_way, new_here

    # And night 58's two for the sign-in (`rouh/first_door.py`): Did you mean gmail.com?, and the
    # plain-words password page's use kept for the main page to count.
    on = new_here.for_signin() + first_door.for_signin()
    # And night 59's Other ways in, in plain words (`rouh/first_way.py`), whose use is kept the same way.
    on += first_way.for_signin()
    if not on:
        return ""
    data = json.dumps({"on": on}).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return mark_safe(f'<script type="application/json" id="rouhNewHereSignin">{data}</script>\n'
                     f'<script src="{address("new_here_signin.js")}" defer></script>')


@register.simple_tag
def first_door_on(name: str) -> bool:
    """``{% first_door_on "signin_plain" as plain %}``: one of night 58's sign-in genes is on here."""
    from rouh import first_door

    return first_door.on_signin(name)


@register.simple_tag
def first_way_on(name: str) -> bool:
    """``{% first_way_on "ways_plain" as plain %}``: one of night 59's sign-in genes is on here."""
    from rouh import first_way

    return first_way.on_signin(name)
