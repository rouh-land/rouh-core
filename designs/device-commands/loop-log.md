# Critic loop

## Round 1: 6 blockers (4 seen, 2 not shown)
- Journey 1 took 3 clicks (dropdown): now a three-way switch on each row, 2 clicks (open, choose).
- Journey 3 had no control on an activity row: each row whose command is on has "Turn off" (with Undo).
- Journey 4 had the status button inside a closed disclosure: it sits above both disclosures, 1 click.
- 30 rows cut off in an inner scroll: no inner scroll; the newest 8 show, then "Show all 29".
- Undo and Asking.../unreachable states not shown: shot (state-undo-*, state-asking-*, state-unreached-*).
- Quality fixed: one name per mode ("Ask each time"; writes "Ask, with Face ID"); the answer says "you"; Off is no
  longer greyed; the places button is secondary (one primary per view: Add phone); a waiting approval names its
  Decision; placeholder contrast; the repeated subtitle went (one line under the grants says what Allowed means);
  a second phone shows its own counts.

## Round 2: 3 blockers
- An unreached request was logged as "No answer in time" while the line above said it could not be reached: the
  activity row now says "Could not reach the phone" with the square, in Rouh (`shown`) and on the page.
- The 30 rows at 390 px and the failed save were not shown: shot (state-all30-phone, state-failsave-desk; the toast
  says Rouh did not answer and the switch stays on Allowed).
- Quality: activity now comes before the grants (it is the frequent journey later); sample rows are no longer
  identical; Turn off lines up with the row's text.

## Round 3: 1 blocker
- "Show all" grew the page by about 4,000 px at 390 px: the full list now scrolls inside the card (at most 60% of the
  screen), with a fade at its foot while there is more, focusable for the keyboard.
- Quality: a failed save names the command and what it stays; Send places names the iPhone(s) and skips phones that
  cannot watch places; the name placeholder no longer repeats a saved place.
- The skill stops at 3 rounds, but Rouh's landing needs the last round clean, so a fourth round confirms the fix.

## Round 4: 1 blocker
- The prototype's stand-in answered "Battery 81%" for the second phone, whose notifications are off, and put the row
  in the first phone's list. The stand-in was wrong, not Rouh: Rouh's `ask` marks a push that did not go as not
  reached (proved in sim/commands-e2e.mjs). The stand-in now keeps each phone's own list and answers "Could not reach
  the phone" for it; the card also says beside the button, before any press, that a phone with notifications off
  will not be reached (state-secondphone-*).

## Round 5: 0 blockers
- Taken: the timeout says iPhone "may have" held the wake back (Rouh only knows there was no answer); a refused
  command's name is quoted; no "Turn off" on a write still waiting for its approval.
- Left as quality for later: a link from a refused row to its setting; "Turn off" on every row; places typed as
  coordinates. Rouh has one (dark) theme, so there is no light theme to check.
