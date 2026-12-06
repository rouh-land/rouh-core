# Handoff: the head of a chat on a phone

Built into `rouh/static/app.css` (the section "the head of a chat on a phone, and its Find sheet") and `rouh/static/app/new_here.js` (chat_find). An iPad and a desk get the same head and sheet, in the page's flow (Petar's follow-up the same day).

## Journeys and targets
1. Type with the head in place: 0 presses. The title row, the canvas glyph and a fork's cross are placed from `--screen-top`, as the body is, so a window slid by iOS for the keyboard takes them along. Met (checked by sliding the window 180 px: the body, the title row, the canvas glyph and row 2 moved together).
2. Read under the clock: 0 presses. The conversation's scroller reaches up under the status bar (negative top margin of `--sa-t`, the same room kept by a first grid row), its words at 40 % there. Met.
3. Find words: 1 press to a focused box, X in the box clears it. Met.
4. Go back to something I asked: icon, List messages, the message: 3 presses; it lands under the two rows (scroll margin of the status bar and both rows). Met.
5. Get out of Find: Done or Escape, 1 press. Met.

## Navigation
Row 1: title, dots, fork cross, canvas. Row 2: Included content pill, search icon. Find sheet: tabs Search / List messages, Done.

## Old place -> new home
Your questions (N) button -> the List messages tab of Find, at every width. Find's x -> Done in the tab row. The desk's row of its own for Find and Your questions -> the search icon at the end of the Included content row.

## Data
None new: List messages reads the person's turns as drawn (`myQuestions`).

## Tokens
Rouh's own, both themes: `--panel`, `--panel-2`, `--line`, `--line-soft`, `--text`, `--dim`, `--accent`, `--accent-soft`, `--radius-s`, `--sa-t`, `--screen-top`, `--top-air`, `--top-chip`.

## Dropped, and open
- Nothing dropped.
- Open: proving the slid window on a real iPhone in the app; the test world emulates the insets and the slide.
