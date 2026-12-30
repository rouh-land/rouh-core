"""A browser Rouh drives for errands, which the person can watch and take over.

Petar, 24 September 2026, answering task 60, a piece of research into assistants:
"for now I only want 9 - the live visual browser." Idea 9 of that research was
a browser Rouh drives for errands, whose screen the person can watch live, and
which they can take over for the parts only they should do - a login, a
captcha, a payment - and hand back.

What it is
----------

One real Chromium per person, started the first time Rouh is asked to use it
and closed after a quarter of an hour of nobody using it. Rouh drives it with
the `browser` tool (`tools.py`): it opens an address, reads the page as an
outline in which everything it can act on carries a ref, and clicks, types,
picks and presses keys by those refs. The outline is Playwright's own snapshot
for an agent, the one Playwright MCP reads, so a page is read here the way
every background run on this machine already reads one.

The person sees it live. The page's screen goes to every tab of theirs that
has the Live browser open (`webView` in app.js), as JPEG frames from
Chromium's own screencast, and only while somebody is watching: nothing is
drawn, encoded or sent for a browser nobody is looking at. What Rouh is doing
goes with it, in words and as a ring round the thing it is about to press.
Take control stops Rouh and gives them the mouse and the keyboard; Hand back
gives it back and tells Rouh, in the chat the errand belongs to, where the page
is now and how many times they clicked and typed - never what they typed.

What it keeps
-------------

The person's logins, and only in the database, sealed. When the browser closes,
when it is handed back, and every few minutes while it is open, its cookies and
local storage are read out (`storage_state`), sealed with
`encryption.SecretBox` and written to one row keyed by the person and their
organisation (`BrowserLogins`). The next browser starts from them. Nothing of
theirs is left on disk: the profile is Playwright's own temporary directory,
removed with the browser.

What it may not do
------------------

- **Reach this machine or its network.** Every connection the browser makes
  goes through `Gatekeeper`, a SOCKS proxy inside this process, which resolves
  the name itself and refuses any address that is not on the public internet:
  loopback, the private ranges, link-local and everything else `ipaddress`
  does not call global. It then connects to the very address it checked, so a
  name that is public when it is checked and 127.0.0.1 when it is used gets
  nowhere. The one program trusts a caller on this machine, and a web page that
  talked Rouh into opening http://127.0.0.1:... would otherwise be that caller.
- **Run as root.** Rouh does, so where it is root the browser is started as an
  unprivileged user (`ROUH_BROWSER_USER`, nobody unless it says otherwise),
  inside bubblewrap with a filesystem of its own: the system's libraries, its
  fonts and certificates, the browser's build and its profile, and nothing
  else - no workspace, no data directory, no `.env`, and none of this
  process's environment. A browser that cannot be started that way is not
  started at all, and the tool says why.
- **Type a password, a card number or a one-time code.** A field that is one
  is refused in code, whatever the model was told or talked into, and the tool
  says to hand the browser over instead. The one way a card reaches a page is
  `Desk.fill_card`, called by `payments.fill_card` with the vault's card after
  every cap is checked: it fills the checkout's card fields itself, in every
  frame, and the model only ever learns which fields were filled. Every
  outline read back from that browser afterwards has the card scrubbed out of
  it (`scrub_card`), so the digits on the page never reach the model either.
  A one-time code, a card's number and a log-in's password are refused always.
- **Sign up for anything nobody authorized.** The one password the browser
  ever fills in is a new account's, for a sign-up the person authorized
  themselves (`rouh/signups.py`): in their own words in a conversation, or on
  the Sign-ups page in Settings. It is the password they set there, sealed,
  filled in by `fill_password` straight from the seal into a new-password
  field on that site; the model never sees it, and every outline is scrubbed
  of it (`signups.scrub`). On a site with such a sign-up every press is
  judged (`signups.judge`): the registration step goes without asking again,
  and a payment, a price, card or bank details, an identity check, a
  declaration, sending or publishing stops there (`STOPPED`). Petar, 6
  October 2026, after a Stripe sign-up he had asked for stopped at both.

- **Place an order nobody asked for.** A click on a button that reads as the
  one that places an order and pays ("Buy now", "Place order", "Zahlungspflichtig
  bestellen", "Pay") is refused in code (`purchases.final_press`). The one way
  it is pressed is `place_order`, for a purchase the owner asked for themselves, in their
  own words (`rouh/purchases.py`), once the card is in from the vault and the
  total and the delivery address the page shows have been read and checked
  (`Desk.place_order`). At a shop that takes the card only after its order
  button, on its payment provider's page, the order button goes first, with a
  card picked as the way to pay and no card fields on the page, and the pages
  the shop sends the browser to straight after are that purchase's payment
  pages, where the card goes in and the last Pay is pressed (`Desk._follow`). Petar, 17 October 2026: "Don't leave pay button for me,
  you need to learn to do it autonomously. And terms box too should be checked
  by you during purchase process". So a shop's own required terms, privacy and
  withdrawal boxes are Rouh's to tick, and an optional box - a newsletter,
  marketing, making an account, saving the card - is never ticked by Rouh on any
  site (`Desk._guard`).

What it does not stop: Rouh pressing a button that sends a message or books.
The tool tells it to hand the browser over before anything that cannot be
undone, and the person can watch it.

Reading one page
----------------

`Desk.read` is the other thing a browser is for here: one page, read once,
when web_fetch could not read it (`rouh/fetchfallback.py`). It is not the
person's browser. It starts with nobody's logins, nobody watches it and it is
closed the moment the page is read, but it goes out through the same
gatekeeper and starts inside the same jail, so it can reach no more than the
Live browser can.

In the containers
-----------------

There the core holds the keys and the database, and runs no browser beside
them. Every browser it uses is a connection to the stack's browser container
(`browser_remote`, `chromium`): Debian's Chromium, run by the protected core's
own start script (guard/bin/rouh-browser-server) as a user with nothing of
anybody's, on a network only the core and the key proxy share, and out only
through the key proxy, which refuses this machine and private networks as the
gatekeeper does. The container is the jail, so neither the gatekeeper nor
bubblewrap is used there; the screencast, taking over and the sealed logins
are the same, because they are Playwright's and Rouh's, not the browser's.

Where it is
-----------

`Desk`, here, is put together from a part for each subject, and the rest of the browser is
beside it: `browsing_window` opens and closes the browser, `browsing_watching` is the person's
side, `browsing_acting` Rouh's, `browsing_buying` the authorized purchases, and
`browsing_filling` the card, the addresses, a sign-up's password and uploads. Under them are
`browsing_errand` (one open browser), `browsing_page` (reading a page), `browsing_words`,
`browsing_logins`, `browsing_gatekeeper` and `browsing_jail`.
"""
from __future__ import annotations

import asyncio

from . import purchases
from .browsing_acting import ACTIONS, Acting  # noqa: F401
from .browsing_buying import Buying
from .browsing_errand import Errand
from .browsing_filling import FillingIn
from .browsing_gatekeeper import (Gatekeeper, _allowed_list, chromium, is_public,  # noqa: F401
                                  remote)
from .browsing_jail import Jail  # noqa: F401
from .browsing_logins import Logins
from .browsing_page import Reading, _field_kind, _page_url, _settle  # noqa: F401
from .browsing_watching import Watching
from .browsing_window import Window
from .browsing_words import STOPPED, CannotBrowse, _bare, _masked  # noqa: F401
# How a checkout is filled lives in its own module; the public names are re-exported here
# for the callers that reach them through browsing (`payments`).
from .checkout_fields import CARD_FIELDS, fill_card_over_cdp, scrub_card  # noqa: F401


class Desk(Window, Watching, Acting, Buying, FillingIn):
    """Every person's browser, and the one way to each of them.

    The tool, the person's tabs and the clock all come here: the tool with
    what Rouh wants done, the tabs with watching, taking, handing back and
    what the person clicks and types, and the clock with closing a browser
    nobody is using. `tabs` and `announce` are handed in by runtime.py, so this
    knows nothing about sockets or turns.
    """

    def __init__(self, cfg, *, tabs, announce, box=None) -> None:
        self.cfg = cfg
        self._tabs = tabs
        self._announce = announce
        self.logins = Logins(box) if box is not None else None
        self.gate = Gatekeeper(getattr(cfg, "browser_allow", ""))
        self._errands: dict[tuple[str, str], Errand] = {}
        self._driver = None
        self._starting: dict[tuple[str, str], asyncio.Lock] = {}
        self._sweeper: asyncio.Task | None = None
        #: When each person last pressed Stop, so the next open is told.
        self._stopped: dict[tuple[str, str], float] = {}
        #: The purchases each person authorized, by site, until each is placed
        #: (`rouh/purchases.py`). Kept in memory only: a restart asks for them again.
        self._purchases: dict[tuple[str, str], dict[str, purchases.Purchase]] = {}
