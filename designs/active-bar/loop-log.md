# Loop log: the Active bar on a desk

One direction, `a-active-bar`, from the owner's messages of 20 December 2026.

| Round | Blockers | What changed |
|---|---|---|
| 1 | 5 | Option 1 to 9 was not wired in the prototype; the spinner was lost on a tile that also needed him (now the red number stays top right and the spinner moves to the bottom right); an opened group ran off the foot of the bar with no sign (now the list scrolls and the foot shows "+N ●M" for slots below, or an arrow when only an opened group runs on); the twenty-slot and 50-letter states were not shown (now `#twenty`, and the snail slot has a long name that wraps at words). Also: quiet dashes stronger, "+3" larger, the selected box outlined. |
| 2 | 0 | No blocker. Carried into the build: the selected slot's ring and box are in the text colour, so "open here" is never the same blue as running work's dashes; quiet dashes at 60% of the dim grey. |

Built into the real page after round 2. Found while proving it in the browser and fixed there: a click on a thing inside an opened group did nothing (the press looked for the menu list's row only); the menu's foot said "drag the row" (it now says "drag the tile", and the bar's slots drag and move with Option Up and Down, since the menu's list is not on a desk any more); the hover card repeated each status in hidden words.

## Trial (20 December 2026, desktop)

- Round 1 (trial 2043): failed. Most trips were the test world's stand-in runs ("not on record", chat not set up). Fixed: the > toggles drawn in the text colour and larger.
- Round 2 (trial 2046): failed. The tester only taps, so it never saw names (hover only, as asked) and never saw the ⋯. Fixed: the ⋯ always faintly shown, full on hover.
- Round 3 (trial 2050): failed; landed by the rule. Fixed after it: the foot's sign counted slots scrolled above as more; it now counts only those below, and shows ↑ at the end. Left open on the list: names only on hover (his choice), no search over Active.

## Small change (20 December 2026, later)

Petar's four points after seeing it live: no spinner; the ⋯ about 20 px from the icon (now 8 px clear, dots 20 px from the tile, a 24 x 36 px target, bar 88 px); Help's resting line no longer comes over the tile's name card (tiles carry `data-own-tip`, which app/hold_help.js leaves alone; ? then click still explains them); the open slot as a tab joined to the page instead of the ringed tile in a rounded box. Small tier, no critic loop. Subtraction round: 12 found, none removed (11 outside this change, kept as he asked; the 12th says something the tab does not).

Trial round 1 (trial 2058, desktop): failed, though the tester reached the name and Rename in 3 steps. The one problem about this change, "the selected job is marked only by a faint box", is fixed: the tab's outline and the bar's edge line it breaks through are drawn in the text colour at 24%, so the open slot stands out at a glance and still opens into the page. The rest (names only on hover, the dashes, the menu's and the dialog's words, an unrelated notice) are outside these four points and stay as Petar asked.

Trial round 2 (trial 2060): failed, the tester got there partly. Its two problems about this change were fixed: the open slot's outline is now the text colour at 50%, clearly heavier than any panel border, while the bar's long edge line stays at 20%; the ⋯ rests at 75% instead of 50%, so it is seen before it is looked for.

Trial round 3 (trial 2061): failed, landed by the rule. Left open on the list: names only on hover (his choice), the dashes' meaning, the menu's and dialog's words, and "the current job is shown by a faint frame only, and its name appears far away", which now asks mainly for the name on the bar.

## Small change (21 December 2026)

One thickness (48 px) and one end (fully round) for the title bar, Chats, each chat above, the Canvas put away and the Active circles; even gaps; the open slot marked on its own circle; no arrow at the foot. Small tier, no critic loop. Subtraction round: 8 found, 2 removed (a name said twice in the hover card; a second ring on a group whose open thing is already ringed). Found while proving it and fixed: the bar lost its place at the end of a long list each time it was drawn again, which cut the open circle off, and a slot opened from elsewhere could be out of view.

Trial rounds 1 and 2 (trials 2086, 2089, desktop): the tester did it both times in 2 steps, sure of the open chat from the ring; both failed on things outside this change (names only on hover and the dashes, both his choice; the test world's own notices). The one problem about the bar he had not decided, the name twice in the card, is fixed. No third round: nothing within the request was left to fix.
