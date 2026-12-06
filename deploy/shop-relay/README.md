# Rouh's checkout relay

One Shopify agent for every Rouh.
Shopify approves one agent per key and published agent profile, and every person's Rouh is its own install, so Rouh, the project, registers once with Shopify as one agent platform and this small service is that agent (Petar, 5 December 2026, "option 1").
It holds the one approved Shopify key, publishes the one agent profile, and completes UCP checkouts (UCP: the Universal Commerce Protocol, Shopify's and Google's open standard for agents that shop) for each Rouh that asks.

Who holds it is a setting, never code: `SHOP_RELAY_HOLDER`, `SHOP_RELAY_HOLDER_URL` and `SHOP_RELAY_CONTACT` in its settings file.
TwoGears EOOD holds it now; when the foundation (task 129) takes it over, those three lines change, and so do the key and, if it moves, the address every Rouh is pointed at (`ROUH_SHOP_RELAY_URL`, `https://rouh.land/shop/` unless set).

| File | What it is |
|---|---|
| `shop_relay.py` | The service and the holder's commands. Standard library and `cryptography`. |
| `../../rouh/ucp.py` | The UCP client it speaks to shops with, copied beside it on the server. A Rouh with its own Shopify key uses the same file. |
| `shop-relay.env.example` | Its settings, as `/etc/rouh-shop-relay/env`. |
| `rouh-shop-relay.service` | Keeps it running, as its own system user. |
| `nginx-shop-relay.conf` | The `location /shop/` it is served under, with no access log. |
| `install.sh` | Puts it on a server, or brings it up to date. |

The Rouh side is `rouh/shop_checkout.py`, and the stand-in shop its proof runs against is `rouh/testing/fake_ucp_shop.py`.

## What it promises

- Every install is known: a Rouh registers with its birth key (the Ed25519 key its name comes from) and signs every request with it.
  The signature covers the method, the path, the time, a nonce used once and the body's sha256 (`X-Rouh-Key`, `X-Rouh-Time`, `X-Rouh-Nonce`, `X-Rouh-Signature`), the way rouh.land's other services are asked.
- Each install has its own limits: requests a minute, checkouts an hour, payments a day; and all installs together stay under Shopify's limit for the one key (about 5 requests a second, `SHOP_RELAY_ALL_PER_SECOND`, 4 by default).
- Shopify wants the buyer's own address with every token-tier call (`Shopify-Buyer-IP`): the relay sends the one a Rouh says (`buyer_ip`), else the address the Rouh called from, which for a Rouh at home is its person's.
- One install can be cut off alone, with its reason, and every other goes on.
  An install whose payments fail or are refused five times in a day is cut off by itself until the holder looks.
- Everything it does is written down, one row an action: the install, the shop, the checkout, the amount and what came of it.
  Never a card, an address, a buyer's name, email or phone.
- A card is held only for the checkout it pays: it arrives in the body of `complete`, goes to the shop's card handler's tokenizer in that same request, and is dropped when the request ends.
  The checkout is paid with the token, never the card (UCP does not allow a card number in a checkout).
- Nothing completes before Shopify allows it: `SHOP_RELAY_APPROVED=1` is set only once Shopify has granted the key the checkout-completion permission.
  Until then `complete` answers `waiting_for_approval`, and every Rouh buys on the shop's own checkout in its live browser, as before.

## The wire

Public, no signature:

- `GET /shop/`: who holds it, its contact, its profile's address, its endpoint, whether checkout is `open` or `waiting` and why, and its limits.
- `GET /shop/ucp-agent.json`: the UCP agent profile Shopify verifies, with the public key of its signed requests.

Signed by the install, JSON in and out, under `/shop/v1/`:

| Address | In | Out |
|---|---|---|
| `register` | `name`, `address`, `version` | `install`, `state` (`active`, `pending`, `cut_off`), `checkout` |
| `status` | nothing | `state`, `checkout` (`open` or `waiting`), `why`, `holder`, `completes_left_today` |
| `checkout` | `shop`, `currency`, `items` (`id` a variant's gid, `quantity`), `address` (the delivery's line1, line2, city, postal_code, state, country, name, phone), `buyer` (`email`, `phone_number`) | the checkout: `id`, `status`, `currency`, `total` and `totals` in minor units, `delivery`, `destination`, `disclosure` (Shopify's words for the buyer), `continue_url`, `can_complete` |
| `complete` | `shop`, `checkout`, `card` (number, exp_month, exp_year, cvc, name, brand), `billing`, `total` and `currency` as agreed, `idempotency_key` | the checkout after, `outcome` (`paid`, `declined`, `escalate`, `unknown`), `said`, `order` |
| `cancel` | `shop`, `checkout` | the checkout |

A refusal is an HTTP error with `error` (a code) and `said` (words): `unknown_install`, `cut_off`, `pending`, `rate_limited`, `waiting_for_approval`, `total_changed`, `no_card_handler`, `card_refused` and the shop's own.
`complete` pays only a checkout that is ready, in the agreed currency, at exactly the agreed total, read again from Shopify just before.

## Putting it on rouh.land

As root on the server, from a copy of this repository:

```bash
deploy/shop-relay/install.sh
# edit /etc/rouh-shop-relay/env: the holder's details
systemctl restart rouh-shop-relay
# add nginx-shop-relay.conf's location to rouh.land's server block, then:
nginx -t && systemctl reload nginx
curl -s https://rouh.land/shop/
```

To bring it up to date, run `install.sh` again; it keeps the settings and the signing key.
To stop it: `systemctl disable --now rouh-shop-relay` and take the location out of nginx; every Rouh then buys in its browser, saying the relay could not be reached.

## Sign in with Shop (Shop MCP)

Petar, 6 December 2026: every Rouh buys through Shopify inside Rouh, not only on the shop's page.
Shopify's support said the same day that with Shop MCP (Shopify's hosted MCP server, `https://mcp.shop.com/`) no special approval is needed: the buyer signs in with their Shop account, and `complete_checkout` then works in the agent, paid with Shop Pay.
A distributed app registers one OAuth client of its own in Shopify's Dev Dashboard; this relay holds it for every Rouh, and its one redirect URL is `https://rouh.land/shopify/callback`.

- A Rouh asks `v1/shop-signin` (signed) with its own address to come back to, a state and the PKCE S256 challenge of a verifier only it holds; the relay answers Shop's authorize URL (`https://accounts.shop.app/oauth/authorize`, scopes `openid personal_agent`, resource `https://mcp.shop.com`) with a state of its own, bound to that install.
- Shop sends the browser to `/shopify/callback`; the relay keeps only the code's hash, spends its state, and sends the browser on to that Rouh's `/auth/shop/callback`.
- That Rouh asks `v1/shop-token` with the code and its verifier: only the install that started the sign-in, once, within ten minutes, and only when the verifier matches. The relay changes the code at `https://accounts.shop.app/oauth/token` with the client secret and answers the tokens to that Rouh, keeping none of them.
- `v1/shop-refresh` and `v1/shop-revoke` do the same for a refresh token the Rouh holds. Each person's tokens live sealed in their own Rouh only (`rouh/shop_mcp.py`, table `shop_connections`).
- Search is not here (Petar's decision, 129-11): each Rouh searches the catalog on its own. The relay is for buying only.
- Until `SHOP_APP_CLIENT_ID` and `SHOP_APP_CLIENT_SECRET` are set, `GET /shop/` and `status` say `shop_signin: waiting`, no Rouh offers Sign in with Shop, and every Rouh buys on the shop's own checkout page as before.

In a Rouh, the person picks a product off a catalog card, presses Sign in with Shop once, and Rouh makes the checkout with their Shop account (`shop_catalog checkout`) and draws it: the exact total and how it is made up, the shop, the delivery, the Shop Pay method and the shop's terms.
It pays (`shop_catalog pay`) only after the person approves that exact total in their own words after it was shown, inside the card vault's caps (the vault card with the Shop Pay card's last four digits, else the chat's), with the Shop Pay instrument sent back exactly as the checkout offered it; Rouh never handles a card.
If Shopify will not complete it (`requires_escalation`), nothing is paid and the purchase goes on on the shop's own checkout page in the live browser.

### What the holder enters in Shopify's Dev Dashboard

Under the TwoGears EOOD organisation, at `https://dev.shopify.com/dashboard`:

1. Create an app. Name: `Rouh`.
2. Versions, Release: under Access, Select scopes, choose **Shop App**, and select `shop_app:oauth` and `personal_agent`.
3. Redirect URLs: `https://rouh.land/shopify/callback` (only this one).
4. Release, then copy the Client ID and Client secret from Settings.

Then on rouh.land, in `/etc/rouh-shop-relay/env`: `SHOP_APP_CLIENT_ID=` and `SHOP_APP_CLIENT_SECRET=` with those two, and `systemctl restart rouh-shop-relay`.
Every Rouh sees Sign in with Shop within ten minutes.
The OAuth `scope` the relay asks for is `openid personal_agent`; `shop_app:oauth` is a Dev Dashboard scope only and is never sent in it.
If Shopify's sign-in refuses with `invalid_scope`, check that the app's released version has the `personal_agent` scope and the `https://mcp.shop.com` resource enabled (Shopify's own words: basic Shop OAuth provisioning alone does not grant it).

## The holder's commands

```bash
sudo -u rouh-shop-relay env $(sudo cat /etc/rouh-shop-relay/env | xargs) python3 /opt/rouh-shop-relay/shop_relay.py installs
... shop_relay.py cut-off ri_0123456789abcdef --why "payments refused at several shops"
... shop_relay.py restore ri_0123456789abcdef
... shop_relay.py log --install ri_0123456789abcdef --last 100
... shop_relay.py profile
```

## When Shopify approves it

1. Put the Dev Dashboard key Shopify approved in `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET`.
2. If Shopify gives a tokenizer for its card handler (`dev.shopify.card`, whose spec it hands out through developer support), name it in `SHOP_RELAY_TOKENIZERS`.
3. Set `SHOP_RELAY_APPROVED=1` and restart.
   Every Rouh sees checkout `open` within ten minutes and pays through the relay from then on.

## What Shopify's application asks of this code

There is no public form: Shopify grants checkout completion case by case (its staff, September 2026), through its partner and developer support, and turns the agent's channel on with each merchant. The Universal Checkout early-access form does not grant it (there the buyer approves in Shop Pay).
What the holder gives them:

- The agent profile's address: `https://rouh.land/shop/ucp-agent.json`, also at `https://rouh.land/.well-known/ucp` (no redirects; it publishes the ES256 key `rouh-relay-1` its signed requests are made with).
- The platform's endpoint and status page: `https://rouh.land/shop/` and `https://rouh.land/shop/v1/`.
- The Dev Dashboard key's client id (the key itself stays in the settings file).
- The holder's legal name, site and contact: `SHOP_RELAY_HOLDER`, `SHOP_RELAY_HOLDER_URL`, `SHOP_RELAY_CONTACT`.
- How buyers are protected: every payment on the buyer's own words, their own card under caps they set, the total checked against what they agreed, `Shopify-Buyer-IP` sent with every call, a card only tokenized and never kept.
- That it is one platform serving many separate installs, each signed, limited and able to be cut off alone, with a record of every action.
