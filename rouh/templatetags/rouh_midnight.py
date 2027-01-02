"""``{% midnight %}``, ``{% midnight both=True %}`` and ``{% midnight signin=True %}``: the midnight look, at the end of
the head of a page that stands alone (`rouh/midnight.py`). Nothing where the look is off."""
from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag(takes_context=True)
def midnight(context, signin: bool = False, both: bool = False, night: bool = False) -> str:
    from rouh import midnight as look

    return mark_safe(look.head(context.get("request"), signin=signin, both=both, night=night))
