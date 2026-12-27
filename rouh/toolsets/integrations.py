"""The registry's small integrations, one part for each group of services:

- `integration_media.py`, `MediaTools`: YouTube, pictures and video clips.
- `integration_people.py`, `PeopleTools`: the people of a meeting, and LinkedIn.
- `integration_browser.py`, `BrowserTools`: the Live browser and the person's own Chrome.
- `integration_buying.py`, `BuyingTools`: what the Live browser does at a checkout or a sign-up.

`IntegrationTools` puts them together, and is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. The
registry calls the declarations in its own order (`ToolRegistry._build`) and holds everything they read off
`self`: the settings, the memory, the connected accounts, the browser and the phone.
"""
from __future__ import annotations

from .integration_browser import BrowserTools
from .integration_buying import BuyingTools
from .integration_media import MediaTools
from .integration_people import PeopleTools


class IntegrationTools(MediaTools, PeopleTools, BrowserTools, BuyingTools):
    """Tools for one outside service each: declared, then run."""
