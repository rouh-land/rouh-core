"""One person's open browser and who has it: what `rouh/browsing.py` keeps of it while it is open,
and the size of its window.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from .browsing_jail import Jail

#: The size of the browser's window, in CSS pixels, until somebody watches it.
#: As wide as a small laptop's, so a site lays itself out for a desk, and no
#: wider, because the picture of it is read on a canvas half a screen wide.
#: Watched, it takes the shape of the screen it is watched on (`_fit`).
VIEWPORT = {"width": 1024, "height": 720}
HEIGHTS = (480, 1400)


@dataclass
class Errand:
    """One person's open browser, and who has it."""

    user_id: str
    org_id: str
    #: The chat Rouh was last asked to use it from, where handing it back is
    #: said.
    chat: str
    browser: object = None
    context: object = None
    page: object = None
    jail: Jail | None = None
    #: "rouh" while Rouh may drive it, "person" while they have it.
    control: str = "rouh"
    #: Why Rouh handed it over, in its own words, while it waits for them.
    why: str = ""
    #: Whether the person has it because Rouh asked, rather than because they
    #: took it themselves.
    asked: bool = False
    #: What Rouh is doing this moment, and where on the page.
    doing: str = ""
    mark: dict | None = None
    #: What the page showed in a dialog that was answered for it.
    dialogs: list[str] = field(default_factory=list)
    outline: str = ""
    page_title: str = ""
    width: int = VIEWPORT["width"]
    height: int = VIEWPORT["height"]
    started_at: float = field(default_factory=time.time)
    used_at: float = field(default_factory=time.time)
    rouh_used_at: float = 0.0
    saved_at: float = field(default_factory=time.time)
    clicks: int = 0
    typed: int = 0
    cdp: object = None
    casting: bool = False
    #: The newest picture not sent yet, when the last went out, and the task
    #: sending them (`_frame`).
    latest: tuple | None = None
    sent_at: float = 0.0
    sending: asyncio.Task | None = None
    #: The address last asked for, which is what the page is showing when
    #: all it can show is the browser's own error page.
    tried: str = ""
    #: One of Rouh's actions at a time.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    #: What `fill_card` put into this browser's pages, kept only in memory and only
    #: so every outline read from it afterwards can be scrubbed of it (`scrub_card`).
    card_values: list[str] = field(default_factory=list)
    card_last4: str = ""
    #: The site the card was last filled in on, where Enter is never pressed for the
    #: order (`Desk._held`).
    card_site: str = ""
    #: The delivery address `fill_shipping` last filled in, so `fill_card` knows whether the
    #: card's billing address is another one (`_bill_apart`).
    shipped: dict = field(default_factory=dict)
    #: What the last `fill_card` did to give the billing address a place of its own, in
    #: words (`_bill_apart`), or "".
    bill_note: str = ""
    #: A sign-up's password `fill_password` put into a page, kept only in memory and
    #: only so every outline read from it afterwards can be scrubbed of it.
    secret_values: list[str] = field(default_factory=list)
    #: The site the last page shown was on, and the site an address was last opened on
    #: by somebody's asking, and when: a page the shop sent the browser to is a purchase's
    #: payment page, one opened by address never is (`Desk._follow`).
    last_site: str = ""
    #: What Rouh's own last action did that the page may not show, said once in the next
    #: report (`_upload`).
    notes: list[str] = field(default_factory=list)
    opened_site: str = ""
    opened_at: float = 0.0

    @property
    def key(self) -> tuple[str, str]:
        return (self.org_id, self.user_id)
