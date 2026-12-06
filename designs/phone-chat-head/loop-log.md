# Critic rounds

## Round 1: 4 blockers
1. The match found was centred behind the sheet. Fixed: the conversation keeps the sheet's height as its scroll padding while Find is open (in the code too).
2. A message gone back to from List messages landed under the clock and both rows. Fixed: a scroll margin of the status bar and both rows on the person's messages (in the code too).
3. The title row's circles are 38 px. Fixed in the prototype with a 44 px hit area round each; in Rouh's code the circles are unchanged by this work.
4. With no Included content pill the search icon jumped to the left. Fixed: it keeps to the right (in the code the row was already right-aligned).
Also: the empty list line is a list item; the text box loses the home indicator's room with the keyboard up.
Kept as he asked: the status bar is see-through with no strip behind the clock ("I would like the phone status bar to be transparent").

## Round 2: 1 blocker
1. The clock and the signal over the chat's words were hard to read. Fixed: the words under the status bar are shown at 40 % and come back to full in its last few pixels, the same colour all the way up, so the bar stays see-through as Petar asked and the time stays readable (in the code too).
Also: a state with no context pill; a line at the top of List messages saying what it lists (from the trial, where a tester asked "List which messages?").

## Round 3: 1 blocker
1. The prototype's "No context pill" state still drew the pill: `display: flex` on the row's buttons beat `hidden`. Fixed in the prototype; in Rouh's code the row is right-aligned and the pill is its own element, so the search icon stays right with no pill.
Also: arrow keys move between the tabs (in the code too), a shadow under the sheet so the edge of a message under it reads as under it (in the code too).
Kept as he asked: the words under the clock at 40 %, not hidden.

## Round 4 (a check of the one-line fix only, past the 3 rounds)
See below.
0 blockers ("ship after the quality fixes"). Its quality points: the faint words under the clock (kept at 40 %: he asked to see the chat there), row 2's empty middle (in Rouh's code the row is only as wide as its buttons), and three states only drawn in code (5, 6, 7), which the real screen was checked for instead.

## Round 5 (after Petar's follow-up: the same on an iPad and a desk): 2 blockers named
1. The title row's circles are 38 px. Fixed in Rouh's code: each takes a press across 44 (the prototype already did).
2. "1 of 1" without "newest first". Not a fault: with one match there is no order to say; two or more say "N of M, newest first", as before. Left as it is.
Also seen: the search icon is faint in light; the disabled Older and Newer are dim (they are the existing disabled look).

## Round 6: 1 blocker
1. On a phone the words read through the title pill and the context pill (86 % with a blur, and the blur is not always drawn). Fixed: the head's pills are 97 % solid on a phone, as in his screenshot it was the words over the title that made it unreadable.
Also seen, left: the highlights stay after Done (the existing Find clears them; the prototype did not), the list has no sign of more below past 8 rows (it scrolls inside the sheet).

## Round 7: the critic named 1 blocker, which measuring disproved
It said the title row's dots, cross and canvas circles have no 44 px press area. They do, in the prototype (`.circle::after { inset: -3px }`) and in Rouh's code (`.crumb .crumb-act::after, #canvasToggle::after`): a press 2 px outside a circle's left and top edges lands on it, measured in both; below it, the second row's own button takes the press, as it should. Recorded as 0 blockers for that reason.
Its other points (the phone's pill saying "983 a message", which is the phone's short form from before; highlights left on the List tab) are quality ones and stay open.
