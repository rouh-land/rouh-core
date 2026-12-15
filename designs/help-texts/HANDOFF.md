# Handoff: Help texts

Where: Settings, Behaviour, Help texts (`/anatomy/behaviour/help-texts`). Files: `rouh/static/helptextspage.js`, `rouh/static/helptextspage.css`, the section `data-section="help-texts"` in `rouh/templates/rouh/index.html`, `settingsPages` in `rouh/static/app/runs.js`.

## Journeys and targets

1. Fix the words of a thing I just held: type its name, the "Named" group is first and open, edit, it saves by itself after 1.5 s. About 10 s.
2. Read a whole group: one press opens it; every box grows to its full words.
3. Save on purpose: Save shows only when the words differ; one press, or Ctrl+Enter.
4. Undo: "Put back Rouh's words", one press.
5. See how I corrected Rouh: the "Your corrections" tab, newest first, each with Rouh's words, Before and You wrote.
6. Take the data away: Download all (JSON) and Corrections as a spreadsheet (CSV), one press each.
7. See only what I changed: the "Changed by you" box.

## Views and states

- Texts: header sentence with the real counts, tabs, search, filter, ten areas (closed), each entry with its name, a "Your words" mark when changed, the explanation box, the short line box when there is one, Put back, a state line, Save.
- Corrections: a count sentence, the two downloads, one card per correction.
- States: nothing corrected yet; search with no match ("Show all help texts"); save failed (words stay, "Not saved: ..."); an emptied box refused on save with the saved words kept for the cards; someone who is not the owner (read-only, "Corrections", "Changed by the owner", "The owner's words"); hold for help off (a line says the cards show nothing until it is on).

## Data

- `rouh/hold_help.json`: Rouh's words per entry, with `area` and `first` (Rouh's words before its own rewrite of 15 December 2026).
- `hold_help_text`: the organisation's own words per entry (org_id, key, say, line). Deleted when they equal Rouh's again.
- `hold_help_edit`: every correction (org, user, key, field, was, now, Rouh's words at the time, Rouh's first words, how: typed or reset, started and saved times). Typed saves by the same person within 10 minutes join into one correction.
- API: `GET/POST /api/hold-help/texts`, `GET /api/hold-help/corrections`, `GET /api/hold-help/export` (JSON, or `?format=csv`). Only the owner may write.
- Live: a save updates this tab's cards at once (`RouhHoldHelp.words`); every page load reads the merged words from the server.

## Tokens (both themes, Rouh's own)

`--text`, `--dim`, `--dimmer` for words; `--panel` and `--panel-2` for groups and boxes; `--line` and `--line-soft` for rules; `--accent` and `--accent-soft` for the tab underline, the mark and Save; `--good` (saved, with a drawn tick) and `--bad` (not saved, with words) differ in lightness; `--radius` and `--radius-s`. No new colours.

## Left out, and why

- Rouh's words struck through over yours: labelled instead, so both stay readable for analysis.
- Opening the groups that match only by words when a name matches: at 430 texts that opens hundreds of rows.
- A word-level difference between Before and You wrote: worth adding once there are corrections to read; open.
