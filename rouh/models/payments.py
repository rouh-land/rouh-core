"""Payments: the card vault, who is billed, every purchase, and Stripe (`rouh/payments.py`)."""
from django.db import models


class PaymentSettings(models.Model):
    """One person's Stripe key; their cards are `PaymentCard`s, each with its own caps.

    The Stripe key and the webhook's signing secret are sealed with `encryption.SecretBox`
    and opened only where they are used; only a masked key is ever shown or said.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    stripe_sealed = models.TextField(blank=True, default="")
    #: The key as it may be shown: "rk_test_…a1b2".
    stripe_hint = models.TextField(blank=True, default="")
    #: "test" or "live", from the key's own prefix.
    stripe_mode = models.TextField(blank=True, default="")
    stripe_saved_at = models.FloatField(default=0)
    #: The webhook: the random part of its address here, Stripe's id for it, the
    #: address, and its signing secret, sealed.
    hook_token = models.TextField(blank=True, default="")
    hook_id = models.TextField(blank=True, default="")
    hook_url = models.TextField(blank=True, default="")
    hook_sealed = models.TextField(blank=True, default="")
    hook_saved_at = models.FloatField(default=0)
    #: A card for each purchase (`rouh/purchase_cards.py`, task 222, 7 December 2026): ""
    #: when purchases are paid with the vault's own card, "stripe" when each one is paid
    #: with a new virtual card from Stripe Issuing, capped at that purchase's amount.
    issuing = models.TextField(blank=True, default="")
    #: What Stripe said when Issuing was last checked, and when: "ready" or its own words.
    issuing_said = models.TextField(blank=True, default="")
    issuing_checked_at = models.FloatField(default=0)
    #: The currency Issuing makes its cards in ("eur"), as Stripe said.
    issuing_currency = models.TextField(blank=True, default="")
    #: The Issuing cardholder made for each billing entity, {"<entity id>": "ich_..."}.
    issuing_holders = models.TextField(blank=True, default="")
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "payment_settings"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"],
                                               name="payment_settings_one")]


class BillingEntity(models.Model):
    """Who a card's purchases are billed to (`rouh/payments.py`): one of a person's
    companies, or themselves.

    Petar, 14 October 2026 (fr_7c47d56e9a95): "we also need company details for the
    invoices- company, vat, and if anything else is filled. We actually need to have
    multiple entities saved. I have two business entities and one personal set of cards".
    `label` is how the Payments page and every message name it; the company, VAT number,
    registration number and invoice email are each optional, and a checkout is filled
    only with the ones that are set. The billing address is required, as a card's was.
    None of it is a credential, so it is kept in the clear and shown on the page.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    label = models.TextField()
    company = models.TextField(blank=True, default="")
    vat = models.TextField(blank=True, default="")
    reg_number = models.TextField(blank=True, default="")
    email = models.TextField(blank=True, default="")
    line1 = models.TextField(blank=True, default="")
    line2 = models.TextField(blank=True, default="")
    city = models.TextField(blank=True, default="")
    postal_code = models.TextField(blank=True, default="")
    state = models.TextField(blank=True, default="")
    country = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "billing_entities"
        indexes = [models.Index(fields=["org_id", "user_id", "created_at"],
                                name="billing_entities_whose")]


class PaymentCard(models.Model):
    """One card in a person's vault (`rouh/payments.py`); a person may keep several.

    The card itself (number, expiry, security code, name and billing address, as one JSON
    text) is sealed with `encryption.SecretBox` and opened only by `payments._open_card`,
    to be filled into a checkout. Beside it, in the clear, only what the Payments page
    shows: the brand, the last four digits, the name on the card and the expiry month and
    year (0 for a card saved before 14 October 2026, when they were only in the seal).

    `silo` is the key of the one silo it is for (`rouh/silos.py`), or "" for none: a
    purchase in that silo fills it before any other card (14 October 2026, fr_3c19cfb75db1).

    `entity_id` is the `BillingEntity` it belongs to, whose company details and address
    a checkout is filled with (14 October 2026, fr_7c47d56e9a95); None for a card saved
    before entities whose sealed billing address has not been carried over yet
    (`payments.carry_over`). A card's billing address is its entity's, not the seal's.

    `per_purchase`, `per_day` and `per_month` are the card's own spending caps in dollars,
    each None for no cap of that kind: the most one purchase may be, and all of the card's
    purchases in a day and in a calendar month (14 October 2026, fr_c29d7ddcee31: "Each card
    needs to have a limit", and then "I have a spending cap but it needs to be per card").
    They took the place of one cap a purchase and a day for the whole vault, which every
    card was given as its own when they did. A purchase that would cross one is refused
    before the fill.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    sealed = models.TextField()
    brand = models.TextField(blank=True, default="")
    last4 = models.TextField(blank=True, default="")
    name = models.TextField(blank=True, default="")
    exp_month = models.IntegerField(default=0)
    exp_year = models.IntegerField(default=0)
    saved_at = models.FloatField()
    silo = models.TextField(blank=True, default="")
    entity_id = models.BigIntegerField(null=True, blank=True)
    per_purchase = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    per_day = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    per_month = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "payment_cards"
        indexes = [models.Index(fields=["org_id", "user_id", "saved_at"],
                                name="payment_cards_whose")]


class CardCharge(models.Model):
    """One purchase made with the vault's card: filled into a checkout page by Rouh.

    Written before the card is filled, so the caps count it whatever the page does next;
    `state` is "filled", or "void" when Petar says it never went through. One Rouh placed
    the order for itself has `placed_at`. An order submitted at a shop before the card, to be
    paid on its payment provider's page, is "submitted" until the card goes in there, and
    "unpaid" when it was left without being paid.

    A press of the Pay or order button is not a payment (17 October 2026, charge 2 at
    an online shop, which was told as paid while the bank's 3-D Secure still waited): from the
    press the charge is "confirming", "bank" while the page asks for Petar's bank approval,
    and "paid" only once the page shows the shop's or the payment provider's confirmation;
    "failed" when the page says it was declined, and "unconfirmed" when nothing was seen
    either way (`payments.settle`).
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    work_id = models.BigIntegerField(null=True, blank=True)
    merchant = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.TextField(default="USD")
    reason = models.TextField()
    brand = models.TextField(blank=True, default="")
    last4 = models.TextField(blank=True, default="")
    state = models.TextField(default="filled")
    at = models.FloatField()
    #: The run of the one program that paid, for the nightly feature run's own cap a run
    #: (`rouh/nightly_feature.py`); empty for a purchase Rouh made in its live browser.
    run_id = models.TextField(blank=True, default="")
    #: Who it was billed to, as the card's billing entity was named when it was filled
    #: ("Company A (Company A Ltd)"), so editing the entity later does not rewrite it.
    billed_to = models.TextField(blank=True, default="")
    #: The `PaymentCard` it was filled from, for that card's own caps; None for a purchase
    #: made before 14 October 2026, which the caps count by its brand and last four.
    card_id = models.BigIntegerField(null=True, blank=True)
    #: When Rouh pressed the order button itself, for a purchase Petar asked for in his own
    #: words (`rouh/purchases.py`, `payments.place_order`); None when it did not. Then
    #: `amount` is the total the page showed, `bought` what was ordered and `words` his
    #: words that authorized it.
    placed_at = models.FloatField(null=True, blank=True)
    bought = models.TextField(blank=True, default="")
    words = models.TextField(blank=True, default="")
    #: When Rouh pressed the order button of a shop that takes the card only afterwards, on
    #: its payment provider's page (`payments._submit`); the charge is then "submitted"
    #: until the card is filled there, and "unpaid" if it never was.
    submitted_at = models.FloatField(null=True, blank=True)
    #: The workspace task it was for, "122" or "122-04", when one was named rather than a
    #: quest (`payments.task_ref`); "" when none was.
    task_ref = models.TextField(blank=True, default="")
    #: The address it was billed to, the card's billing entity's as it was then, and where it
    #: was delivered, a shipping option's label and place, for an order Rouh placed: each kept
    #: so the Payments page shows both and Petar can check them (fr_cd4ba48083df). "" for a
    #: purchase made before 17 October 2026, or one whose page showed neither.
    billing_address = models.TextField(blank=True, default="")
    delivered_to = models.TextField(blank=True, default="")
    #: When Rouh pressed the button that pays (`payments.place_order`), and the page's own
    #: words about what became of it: a decline, the bank's request, or the confirmation.
    #: `placed_at` is set only when the payment is confirmed.
    pressed_at = models.FloatField(null=True, blank=True)
    outcome = models.TextField(blank=True, default="")
    #: The card made for this purchase alone (`rouh/purchase_cards.py`): Stripe's id for
    #: it and its last four, "" when the vault's own card was filled; and when it was
    #: cancelled, after the purchase failed, was voided, or was paid and its time ran out.
    issued_id = models.TextField(blank=True, default="")
    issued_last4 = models.TextField(blank=True, default="")
    issued_retired_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "card_charges"
        indexes = [models.Index(fields=["org_id", "user_id", "at"], name="card_charges_whose")]


class StripeLink(models.Model):
    """A Stripe product, price or payment link Rouh made, and the piece of work it is for."""

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    work_id = models.BigIntegerField(null=True, blank=True)
    #: "product", "price" or "payment_link".
    kind = models.TextField()
    stripe_id = models.TextField()
    name = models.TextField(blank=True, default="")
    url = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "stripe_links"
        indexes = [models.Index(fields=["org_id", "user_id", "stripe_id"],
                                name="stripe_links_whose")]
