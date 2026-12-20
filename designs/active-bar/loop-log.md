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
