# Handoff: Rmail in Settings

- **Prototype**: `a-ledger/index.html`, one file, made by `build.py` from `body.html`, `page.css`, `plan.js`, `mail.js` and `fake.js` (made-up data; states by the address's `#`: thanks, year, ending, late, grace, included, choose, trouble, missed, five, new, asleep, paused, long, empty, alone, back, closed, withdrawn).
- **Built in**: `rouh/static/rouhmailpage.js`, `rouh/static/rouhmailpage.css`, the section `data-section="rouh-address"` of `rouh/templates/rouh/index.html`; the page is `/anatomy/rouh-mail`.
- **Data**: `GET /api/settings/rouh-address`, its `addresses` and `plan` (`PROTOCOL.md`). rouh.land holds every limit, price and date.
- **Tokens**: Rouh's own, both themes from `app.css`: `--text`, `--dim`, `--dimmer`, `--line`, `--line-soft`, `--bg`, `--accent`, `--accent-ink`, `--warn`, `--bad`, `--good`, `--radius-s`, `--mono`. None added.
- **Rules**: one primary button at a time; a bar is grey until its limit is reached, then `--warn`; buttons at least 44 px; in the phone app no price, no buying and no link to billing.
- **Billing**, on rouh.land (`hosted/billing_area.py` there), has the card, the invoices and the billing details.
