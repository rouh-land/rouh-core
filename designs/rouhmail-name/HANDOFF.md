# Handoff: picking Rouh's email address

**Where:** Settings, Email and calendar, the card "Rouh's own address". `name.html`, `name.css` and `name.js` are the form as it stands in `rouh/templates/rouh/index.html`, `rouh/static/app.css` and `rouh/static/app/runs.js`; `build.py` puts them in one page with stand-ins.

**Journeys and targets:** journeys.md, all met (presses counted from the card).

**States:** nothing typed (suggestions free or not, the button for Rouh's full name), suggestions being checked, none of them free, no suggestion, one pressed, checking, free, taken, refused, gone just now, rouh.land away, has an address, off.

**What the server supplies** (`GET /api/settings/rouh-address`): `state` (`choose` or `ready`) and `address`; before there is one, `suggest` (up to four names, in order) and `own_name`. `POST .../name/look {names: [...]}` answers `looks`, one each. `POST .../name/look {name}` and `POST .../name {name}`: `state` (`free`, `taken`, `refused`), `name`, `address`, `why`; the second answers `ready` with the whole `summary` once the address is given.

**Tokens:** Rouh's own (`app.css`): `--bg`, `--panel`, `--panel-2`, `--line`, `--text`, `--dim`, `--dimmer`, `--accent`, `--good`, `--warn`, `--radius-s`, `--mono`. The table is `.rmail-suggest`, a free row's button `.rmail-use`. Rouh is dark only, by its own standing choice, so there is no light set.

**Dropped:** nothing a person used. "Your Rouh gets its address by itself" is no longer true and is gone.

**Open:** whether an address may ever be changed ("No changing ever for now"). Rules for taking a name back from somebody who pretends to be another belong in the email terms, not on this card.
