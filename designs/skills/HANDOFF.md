# Handoff: Find an ability (Anatomy, Connections, /anatomy/connections/skills)

**Moved, 26 December 2026:** a page of the Gene Pool now, at `/evolution/pool/find`, opened from a card on `/evolution/pool`; the old addresses are sent there (`genes.WENT`). What follows is as it was built.

## Second design (the owner's second word, 4 December 2026): what changed
- One box, Find, answered by rouh.land (`GET /api/settings/skills/find?q=` -> `rouh/abilities.py` -> `https://rouh.land/abilities/search.json`): results mixed, each with its kind first. Gene rows: shared by which Rouh, Rebuild (`POST .../rebuild {id, name, summary, url}`), its page. Skill rows: catalog, publisher, licence and safety pills (with a shape and a word), Check, listing, Report (`POST .../report {catalog, ref, hash, reason}`). Build it last every time (`POST .../build {query}`).
- Installed rows: "Changed here: <files>" and Offer as a gene (`POST .../offer {name}`) when a skill was improved here; "Installed anyway" with the reason.
- When rouh.land cannot answer, the catalogs are searched directly and one line says so (`from: "here"`).
- A gene's pill is outlined in the text colour (one accent only); the licence and safety pills carry a tick, triangle or cross with their word.

The first design's notes follow, still true where not replaced above.

# Handoff: Skills (Anatomy, Connections, /anatomy/connections/skills)

## Journeys and targets
1. Find a skill for a job: type, Search (2 presses), first results without scrolling.
2. Check one: Check (1 press); the verdict sentence opens under its row and is scrolled to the top.
3. Install it: Install (1 press); toast "Installed X. Every job Rouh starts can use it now."; it is first in From catalogs.
4. Install anyway (administrator): Install anyway..., a reason, Install anyway (2 presses and a sentence); the reason shows on the skill.
5. See what is installed: 0 presses; the verdict sentence counts both kinds; From catalogs newest first.
6. Remove one: Remove (1 press); toast with Undo for 8 s, which puts the exact folder back.

## Navigation
A section of Anatomy, Connections, after MCP servers (gene manifest `skills`, anatomy order 43). Drawn by `rouh/static/skillspage.js` into `#skillsBody`; Anatomy calls `RouhSkills.shown` / `hidden` (`settingsPages` in app/runs.js). There was no page before: nothing moves.

## Views and states
One view. Head (lede, verdict), Find a skill (field, Both / ClawHub / Hermes Skills Hub, Search, catalog sizes, results with Check and the listing link, the check in place), From catalogs (cards with Remove), This workspace's own (a fold). States: empty, a catalog not searched (with why), nothing matched, checking (busy line), would install, installs only if you say so (with the reason form), cannot be installed (dangerous or name taken), not an administrator (no Install or Remove, one line why), toast with Undo.

## Data the backend supplies
- `GET /api/settings/skills`: `skills[]` {name, title, summary, source, catalog, ref, url, version, licence, spdx, licence_why, safety, notes, installed_at, installed_by, override {by, why, what}, files, removable, codex}, `workspace`, `counts` {clawhub, hermes, generated}, `can_install`.
- `GET /api/settings/skills/search?q&catalog`: `results[]` {catalog, ref, name, title, summary, publisher, url, downloads?, flagged?, from?, installed}, `said[]` (a catalog not searched, why), `counts`.
- `POST .../look` {catalog, ref}: {token, sha256, decision install|override|refused, why, can_override, can_install, title, version, files[], licence {verdict, spdx, name, note, why, evidence[]}, safety {verdict, findings[] {id, severity, what, file, line, match}, notes[], said[], scripts}, model {done, verdict, summary, worries, why}}.
- `POST .../install` {token, seen, override}; `POST .../remove` {name}; `POST .../restore` {name}: each answers the page's data again with `said`.

## Tokens
Rouh's own (app.css, dark only in the app): --bg #0a0c10, --panel #12161c, --panel-2 #171c24, --line #232a34, --line-soft #1b2129, --text #e7ecf3, --dim #8d9aac, --accent #5ec2ff (one accent: Search's selection, Install, links), --good #57d9a3, --warn #f2b45e, --bad #ff7a70 (each with a shape: tick, triangle, stop sign, and a word).
The prototype's light set, for a light Rouh if one comes: --bg #f6f7f9, --panel #ffffff, --panel-2 #eef1f5, --line #d5dbe3, --text #121821, --dim #4f5b6b, --accent #0a6fb3, --good #137a4f, --warn #8a5a00, --bad #b3261e.

## Dropped, and why
- A dialog for the check: it hid the results; the check opens in place instead.
- Remove for the workspace's own skills: they are the owner's work, not installs; they are listed, not removable here.

## Left open
- A wider index on rouh.land, perhaps merged with the Gene Pool's search: the owner wants to talk about it first (task 197).
- Updates: a skill whose catalog has a newer version is not yet said; Remove then install again does it.
