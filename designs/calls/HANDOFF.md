# Handoff: Phone calls (Anatomy, Connections, Phone calls)

Built into `rouh/static/callspage.js` and `callspage.css` (the same files as `src/`), drawn into `#callsBody` from `GET /api/settings/calls` (`rouh/calls/page.py`, `public`).

## Journeys and targets
1. Who called, any message: 0 presses (1 from the notice, whose link is `/anatomy/connections/calls/<call id>` and opens that call). Messages card, second on the page; first 5, then Show all.
2. Read one call: 1 press on its row or Read the call; the transcript opens in place.
3. Does the phone work: the headline sentence and pill on the first card, 0 presses.
4. Set up: three numbered steps, each 1 press (the Keys page link, Wire this number, the switch).
5. Prove it: Run a lab call, 1 press; results reload after 8 s and 30 s.
6. Change setup: Save, 1 press, said once.
7. Routing: under the vendor table, each vendor with why it is skipped.

## Views and states
One section, six cards: The line, Messages, Calls, Voice vendors (with routing), Call lab and milestones, Setup (with the vendor addresses). States built: a-setup, a-numbers, a-off, a-busy, a-trouble, a-lab, a-member.

## Data the backend supplies
`admin`, `setup{answering, number, owner_numbers, transfer_to, greeting, keep, keep_days, keeps, test_number}`, `hooks{voice, status, brain}`, `keys_page`, `keys_set`, `numbers[]`, `vendors[]` (id, name, wire, order, built, maturity, keys, health, last_real, lab_week, p50_ms, p95_ms, per_min, cap, month_cost, green), `routing{inbound, outbound, sms}[]` (vendor, name, skipped), `calls[]`, `messages[]`, `lab{calls[] with verdict, scenarios}`, `milestones[]` (n, name, done_when, state). One call: `GET /api/settings/calls/call?id=` adds transcript, actions, turn_ms, recording_url.

## Tokens
Rouh's own (`--bg --panel --panel-2 --line --line-soft --text --dim --accent --accent-ink --good --warn --bad --focus --radius --radius-s --mono`), both themes as in `build.py`. No new tokens. One accent (`--accent`) for the primary button, links and the switch. States: good (filled dot), warn (half dot), bad (square), each with a word.

## Dropped, and open
- Buying a number from the page: left out until the owner says yes to spending (Action 526); the adapter can, behind `buy=True`.
- Editing the routing order on the page: the API takes it; the page shows it read-only while only one vendor is built.
- Milestone 1 shows Proved only from a recording on Twilio's own address, never a stand-in's.
- From the last critic round (quality, not blockers): the green Answering pill beside a plain Working pill; amber "In the lab" and "Next" on a healthy line; latency and cost behind the Call details fold; the greeting hint's default words differ from the greeting Rouh says; "Hand calls over to" says "the next milestone" where it is milestone 3; on a phone, the built vendor as a block of its own rather than a table row.
- From the trial (open on the Trials list): the "(says)" label beside a name the caller gave is not explained; the line card comes before the messages; numbers are shown unformatted.
