# Handoff: who may do what, on Live

Direction: `a-two-columns`. Built into `rouh/templates/rouh/index.html` (the Live section), `rouh/static/link/live.js` (`accessPicker`, `drawForm`, `makeLink`, `inviteRow`, `peerRow`) and `rouh/static/link/live.css` (`.lv-access`, `.lv-mail`, `.lv-toggle`, `.lv-result`, `.lv-sum`).

## Tokens (the Live page's own, unchanged)

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | #0a0c10 | #f4f6f9 | page |
| `--panel` | #12161c | #ffffff | cards |
| `--line` / `--line-soft` | #232a34 / #1b2129 | #d5dbe3 / #e4e8ee | card edges, the rule between the two columns |
| `--text` | #e7ecf3 | #141a22 | ability names |
| `--dim` | #8d9aac | #56606e | hints, the summary line |
| `--accent` / `--accent-ink` | #5ec2ff / #04121c | #0b6fb3 / #ffffff | ticks, the switch, Invite (the one primary) |
| `--good` / `--warn` / `--bad` | #57d9a3 / #f2b45e / #ff7a70 | #1d7a52 / #8a5a00 / #b3261e | Connected, Waiting (dot and word), Withdraw and Cut as text |

## Parts

- **The picker**: two fieldsets, What it may do (six ticks, each with a one-line hint; Watch is always on) and Which silos (the person's own). Side by side from a 520 px card; below that the silos are one row of ticks under the abilities. Ticking an ability ticks what it needs; unticking one unticks what needs it (`trust.NEEDS`, sent as `abilities[].needs`). The same picker is used for Invite, an ask to connect, a connection (Change what it may do) and Bring a link.
- **Send invite by email**: a switch, on by default. On: the address typed in Who, or a Their email field when none was typed. Off: the link is copied on Invite and shown with Copy link and QR code.
- **Invite**: the one primary button. "Ask its Rouh directly" shows only once a Rouh is picked, quiet.
- **Invites sent**: each row says Emailed, Not emailed (with why), Link only, or You asked its Rouh; then state and expiry; then what it may do and in which silos.

## States

All seven MUST states of `states.md` are handled in the real page; proved in a test world (step 189-12's notes).
