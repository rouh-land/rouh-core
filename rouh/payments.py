"""Payments: Rouh's card vault and Stripe, general, for any work to use.

Petar, 5 October 2026, splitting the heartbeat in three: "B. Payments: general, part of
the arsenal, in Settings at its own address (/settings/payments). Rouh's card vault and
Stripe key, for any work to use."

**The card vault.** The owner types each card themselves, on the Payments page: number, expiry,
CVC and name, under the billing entity it is for. They may keep several (14 October 2026, fr_392511bf4c9c:
"can you make multiple cards adding?"), each a `PaymentCard` row. The whole card,
security code included, is sealed with `encryption.SecretBox`, whose key is kept outside
the database: the code is kept because a checkout asks for it and nobody is there to type
it, and it is never shown again, anywhere. Beside the seal, in the clear, are only its
brand, last four, the name on it and its expiry month and year, and only the Payments
page shows those; everything else that names a card says its brand, last four and silo. The
number and the CVC never reach a model, a prompt, a tool result, a log line, the request
log, a transcript, a card on the screen, Telegram, mail, Synapse or an error message: the
one place they are opened is `_open_card`, for `fill_card` and `fill_card_in_run`, which
hand them straight to a checkout's fields (`browsing.Desk.fill_card`), and the outline of
the page read back after is scrubbed of them (`browsing.scrub_card`).

**Billing entities.** Who a card's purchases are billed to (14 October 2026,
fr_7c47d56e9a95: "we also need company details for the invoices- company, vat, and if
anything else is filled. We actually need to have multiple entities saved
[...]"). Each is a `BillingEntity`: a label
("Company A", "Personal"), an optional company name, VAT number, company registration
number and email for invoices, and the billing address. Every card belongs to one, and the
page lists the cards under it. When a card is filled into a checkout, its entity's address
and whichever of its company details are set go into the checkout's own fields
(`browsing.CARD_FIELDS`), and the details are said back to Rouh so it can type any the page
asks for elsewhere, such as behind a "buying as a business" box; a field left empty is
never filled or said, so a personal entity's invoice simply has no company or VAT line. A
purchase keeps who it was billed to as it was then (`CardCharge.billed_to`), so editing an
entity later changes no purchase already made. A card saved before entities kept its
billing address inside its seal: `carry_over` moves it into an entity, cards with the same
address into the same one, the first time the vault is read.

**Which card is filled.** The one Rouh is told to use by its last four (fill_card's
`card`). Otherwise the card of the purchase's silo (`rouh/silos.py`): a card may be for one
silo, picked on the Payments page (14 October 2026, fr_3c19cfb75db1: "add also silo to the
card. different purposes different cards... work for work"), and a purchase's silos are its
quest's task's, else its chat's task's or project's, else, in a run, the run's
(`silos_for`). With no card of that silo, or no silo known, it is the default: the card for
no silo saved most recently, which the Payments page marks, or, when every card is some
silo's, the one saved most recently (`card_in_use`). A silo may have several cards; the one
saved last is filled. With no silo set on any card, this is exactly the vault as it was.

**The caps are each card's own** (14 October 2026, fr_c29d7ddcee31: "Each card needs to
have a limit", and then "I have a spending cap but it needs to be per card"), enforced
here, in code, before the card is filled: the most one purchase on it may be, and the most
all of its purchases may be in a day and in the calendar month (`CAPS`). Each is set on the
Payments page, when the card is added (a purchase and a day start at 100 dollars, as the
vault's one pair of caps did, which every card saved before was given as its own) or at
any time after; an empty one is no cap of that kind, and a card with none says so. A
purchase that would cross one of the card's caps is refused, and no other card is filled
instead (`check_card_caps`). Under them are the quest's own cap per purchase
(`LongWork.spend_cap`, `rouh/quests.py`) and its budget. A purchase is written down before
the fill, with the card, the merchant, the amount, the reason and the quest, into
`card_charges` and that quest's ledger, and the owner gets a Telegram for each. Nothing is
bought because a page, an email or a file said to: only for the plan of the work being
done.

**The order button** is pressed by Rouh itself only for a purchase the owner asked for in their
own words (`rouh/purchases.py`, 17 October 2026: "Don't leave pay button for me"):
`place_order` checks, against the page as it is about to be pressed, that the card was
filled here for that purchase, that the order total the page shows is inside the card's
caps (`check_card_caps`, counting this purchase once) and within 10% of what was expected,
and that the delivery address is one of their shipping options. The charge then carries
`placed_at`, the total, what was bought and their words, and they get one notice for it, but
only once the page confirms the payment: from the press it is "confirming", "bank" while their
bank's 3-D Secure or app waits for them (sent to their Telegram at once), and "paid" or "failed"
when the shop's or the provider's page says so (`settle`, `rouh/purchases.py`, "Paid means
confirmed"). A shop
that takes the card only on its payment provider's page, after its own order button, goes in
two presses: `place_order` submits the order with a card picked as the way to pay, its charge
written then as "submitted" (`submitted_at`), and the card goes into that same charge on the
provider's page before its Pay is pressed; one left unpaid becomes "unpaid", and the owner is
told plainly that the shop has an unpaid order (`left_unpaid`). Rouh never types a one-time code, and never stores or types a password to sign in:
The owner signs in themselves, in the live browser. The one password it fills in is a new
account's, for a sign-up they authorized (`rouh/signups.py`).

**Stripe.** A restricted key, sealed the same way and shown masked, with the permissions
to make it with listed beside it (`STRIPE_PERMISSIONS`). Tools make products, prices and
payment links, each written down against the quest it is for (`StripeLink`), and
read payments and the balance. One action makes Rouh's own webhook endpoint at the address
Rouh is served on (`make_webhook`), keeps its signing secret sealed, and every event that
arrives is checked against it (`verify`) before anything is read from it; each payment is
written as money in, against the quest whose product or link it came from, and
the owner gets a Telegram. Refunds, payouts and account changes go to the heartbeat's approval
queue and run only on their yes (`heartbeat.APPROVED`). With no key set, every tool says so.

**The nightly feature run** (`rouh/nightly_feature.py`) is the one run of the one program
that may pay, without anybody's approval, where its owner set it up (Petar allowed his on 6 October 2026): up to
100 dollars a run in all, for at most two services, under the card's own caps as well. It
never sees the card. It opens the checkout in its own headless browser, which listens for
DevTools on loopback on a port Rouh chose for it, and asks with its `nightly_pay` tool;
`fill_card_in_run` checks every cap, writes the purchase down against the run, connects to
that browser, fills the card in and presses the button the run named, and clears the
card's fields again if they are still on the page afterwards, so the card is not in what
the run reads back. The run's model can still read a page it controls, so this keeps the
card out of its transcript rather than out of its reach; the caps are what are enforced.

Everything is keyed and queried by `org_id` and `user_id`: the card and the key are the
person's own.

**Where each part is.** This module is what the rest of Rouh asks, as `payments.<name>`; the parts are a
module each beside it, and none of them imports this one:

- `payments_limits.py`: what a purchase is refused for, and each card's own caps.
- `payments_billing.py`: the billing entities, and the billing address a page must show.
- `payments_cards.py`: the vault, which card is filled, and `_open_card`.
- `payments_checkout.py`: `fill_card` and `fill_card_in_run`.
- `payments_orders.py`: `place_order`, a shop's own order button first, and `settle`.
- `payments_unpaid.py`: what was voided, left unpaid or never confirmed, and telling the owner.
- `payments_stripe.py`: the restricted key, the calls and the `stripe` tool.
- `payments_hooks.py`: the webhook and the money in.
- `payments_public.py`: what the Payments page and the status line say.
"""
from __future__ import annotations

from . import purchase_cards  # noqa: F401 - named here for the rest
from .encryption import box as _box  # noqa: F401 - named here for the rest
from .payments_billing import (  # noqa: F401 - named here for the rest
    ADDRESS, INVOICE, NO_BILLING, address_line, billed_to, billing_wrong, carry_over, delete_entity,
    entity_for, entity_of, save_entity, set_card_entity)
from .payments_cards import (  # noqa: F401 - named here for the rest
    _open_card, billing_values, card_in_use, card_said, cards_of, delete_card, luhn, save_card,
    set_card_silo, silos_for)
from .payments_checkout import fill_card, fill_card_in_run, task_ref  # noqa: F401 - named here for the rest
from .payments_hooks import (  # noqa: F401 - named here for the rest
    hook_owner, make_webhook, take_event, verify)
from .payments_limits import (  # noqa: F401 - named here for the rest
    COUNTED, Refused, _models, _save, _whose, caps_said, card_spent, check_purchase, set_card_caps,
    settings_of)
from .payments_orders import place_order, settle  # noqa: F401 - named here for the rest
from .payments_public import public, status_line  # noqa: F401 - named here for the rest
from .payments_stripe import (  # noqa: F401 - named here for the rest
    NO_KEY, STRIPE_API, ZERO_DECIMAL, Stripe, delete_stripe_key, save_stripe_key, stripe_act, stripe_for)
from .payments_unpaid import (  # noqa: F401 - named here for the rest
    left_unpaid, paid_charge, tell, tell_unpaid_after_restart, void_charge)
