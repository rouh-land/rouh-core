# Handoff: the Active bar on a desk

Built into `rouh/static/app/controlslots.js` (`drawStrip`, `stripMore`, `cardShow`, `menuCopy`) and `rouh/static/controlslots.css` ("the Active bar, on a desk").

## Journeys and targets

All eight in journeys.md, each met in the real page (proved over Playwright on a test world with ten slots as in the owner's screenshot).

## Navigation

- The bar: desk (900 px and wider), menu shut, at least one slot. 104 px wide since 21 December 2026: the page's gap (12), a circle (48), the ⋯'s room (44). 88 before.
- The menu on a desk while the bar can show (desk, one slot or more): Active's box and panel are hidden (`hidden`), so its red dots do not roll up into the menu button; another group is shown if Active was. On a phone, or with no slots, Active is in the menu as before.
- To undo point 5: make `menuCopy()` in `controlslots.js` return without hiding (or delete its call in `draw()`). Nothing else depends on it.
- History: the clock at the bar's foot (`#crStripHistory`, to /control); Search still finds it.
- The chat's "see Active" press (`showActive`) on a desk shuts the menu and focuses the open slot's tile.

## Old place to new home

| Before | Now |
|---|---|
| Red dot and a count on a tile | One red number, top right (`.crr-sbadge`, carries `data-dot`) |
| Spinner top right | Kept on the first build; **Replaced (20 December 2026, later, Petar: "remove the spinner. 4 dashes are good enough to show progress"):** no spinner, the dashes alone |
| Name only in the browser's delayed tooltip | Hover card at once, on pointer and on focus (`#crStripCard`) |
| No stage dashes | Under each tile, one line of four per thing, three at most, then "+N" |
| ⋯ only in the menu's list | ⋯ on the right of each tile and each opened thing; same menu (`menuOpen`), opening beside the bar |
| Groups only in the menu's list | > on the left opens the group under the tile; fold state shared with the list |
| Selected: a slightly lighter square | First build: a filled box with a text-coloured ring. **Replaced (20 December 2026, later, Petar: "the selection box is horrible ... something that tells you I am connected physically to this content"):** the slot is a tab in the page's panel colour and border, 8 px corners on the left, open on its right where it breaks the bar's thin edge line and runs into the page; the open thing inside an opened group sits in a quiet box. **Replaced (21 December 2026, Petar: "that vertical line should disappear ... maybe independently selected without feeling connection"):** no line, no tab; the open circle is filled with its own colour inside a ring of the text's colour, within its own footprint |
| Reordering by dragging the menu's rows | Drag a slot on the bar, or Option Up/Down with a tile focused |

## Views and states

MUST states 1 to 8 handled (states.md). Reduced motion stops the moving dash and keeps its shape.

## Data

Nothing new from the server: everything is read from what the page already holds (`slotNow`, `itemNow`, `lineOf`, `runStage`).

## One thickness and one end (21 December 2026)

`--bar-w` (48 px) and `--bar-round` (half of it), in app.css: the title bar's height, the width of Chats, of each chat above and of the Canvas put away, and the Active bar's circles. The emoji is 25 px. The ⋯ stands in the middle of `--crr-dots-room` (44 px), 20 px clear on both sides. Slots are one page gap (12 px) apart, and the first circle's top is the title bar's top.

## Tokens

Rouh's own (app.css); the bar adds none. Light values for when Rouh has a light theme, as in the prototype: `--panel-2 #e2e6ec`, `--text #12161c`, `--dim #4c5868`, `--accent #0a6fb0`, `--good #11845a`, `--warn #a76200`, `--bad #c9362c`. The red number's ink is `#1a0503` on `--bad` in dark.

## Dropped, and open

- The menu's "Edit" is now "Rename or edit" in both places, so renaming is found by its word.
- Open: the hover card is for a pointer and a keyboard; the bar is desk-only, so there is no touch version.

## It stays where it is scrolled (24 December 2026)

- The scrolling list, the count and History are made once (`stripParts`); a redraw changes only the slots in the list.
- The count's room is there for as long as the slots do not fit without it (`stripRoom`), at either end too. It used to be taken out and put back on every look, and Safari then moved a list standing at its end up by 36 px, under the count.
- After a redraw the first slot on screen is where it was, whatever came or went above it; at the end, the bar stays at the end (`stripPlaceNow`, `stripPlaceBack`). A slot folded or opened stays under the pointer.
- The count says how many are below, and at the end, where nothing is, "Top", which is where a press there goes. **Replaced:** it counted what was above as well, so "+3" stood under the very last slot. The red number still counts everything out of view that needs the person, above or below.

## The ends always fade, and the count is live (24 December 2026, evening)

- Both ends of the list fade over 12 px (`--crr-fade`, one page gap), always. **Replaced:** 28 px fades that came and went with where the list stood (`more-above`, `more-below`). The list's own padding at each end is as long as the fade, so the first and the last slot are whole.
- The count and its red number are worked out on every step of a scroll. **Replaced:** 120 ms after it stopped. The pill is written again only when it says something else.

## An arrow each way (24 December 2026, 22:48)

- `.crr-smores` holds two pills, "↑ +N ●M" over "↓ +N ●M". **Replaced:** one pill with one count, and the word "Top" at the end; and the rule of 21 December that there is never an arrow, which was about another one.
- Both keep their room (`visibility`) for as long as the slots do not fit, so an arrow coming or going never changes the list's height.
- An opened group counts once on the side its circle is out of view, and its things one by one on the other side; each red number counts only the things hidden its way.

## A square for the open one, and a header (24 December 2026, 23:55)

- The open slot is a rounded square (13 px corners) with a 3.5 px ring. **Replaced:** a circle with a 2.5 px ring. In an opened group the slot is square without the ring, and the open thing's face is the ringed square. Still, never pulsing or spinning: movement on the bar means running.
- `.crr-shead`: the sign "⚡️Active" over the up arrow, together `--bar-w` high at the title bar's top. **Replaced:** both arrows in `.crr-smores` at the foot. The arrow's room is always there (`visibility`), on a short list too.
- The list starts at the title bar's foot and fades over 10 px (`--crr-fade`, the gap over `.col-chat`'s panel), so the first circle's top is the content's top. The outermost 4 px of each fade are empty, so a circle going past an arrow ends short of it (a tester read it as covered). **Replaced:** 12 px, with the first circle at the title bar's top.
- Only the down arrow takes room from the list (`stripRoom`).

## Marked from the press on, and stronger (25 December 2026)

- The press marks the slot, and every drawing of the bar keeps that mark while the thing is on its way (`PRESSED`, `shownNow`). **Replaced:** a mark the next drawing took off again, because it read what is open from an address written only once the thing had arrived. The mark follows the screen again when the thing is there, when Back or something else is asked for, or when nothing is on its way and it did not come.
- The bar is drawn again as the address is written and on Back and Forward. **Replaced:** at its next look, up to 1.5 s later.
- A chat filed in a task opens beside the task's page, under the task's address: its slot is the open one. **Replaced:** no slot was.
- Pressing past something still loading: the last press wins, on the screen too (`addrLetGo`, `chatStays` in app/address.js).
- The square: its own colour lightened by 16% (it was the plain colour), a 1 px dark line, the 3.5 px ring of the text's colour, a 2 px gap, and a 2 px ring in `--dim`, 54 px in all. The gray ring reaches 3 px past the circle's 48 (`--crr-ring`), and the fades now end 3 px sooner so the first and the last slot's ring is whole. In an opened group the open thing's face has a lighter fill under its ring, and the group over it is a circle with its fill. **Replaced:** a square there too, which made two.
- A tile already whole on the bar does not move when it is pressed (`scroll-margin`).
- Still, never pulsing or spinning.

## An icon with several things opens their list (30 December 2026)

- "Several" is more than one line of dashes: several chats, tasks or runs, or one chat with several current runs. Its icon is the toggle (`data-act="list"`, `listToggle`); an icon with one line opens its thing, as before. Option 1 to 9 does the same as a press.
- The list (`#crStripList`, `.crr-spop`) stands beside the bar, over the page, in the menu's own rows (`thingRows`, `runRows`): name, state in words, dashes and red dot, and only the name where nothing is going on. The chat's row carries a red dot only when the chat itself does, so the red dots add up to the icon's number.
- It closes on a second press, a press elsewhere, Escape, opening something, or its icon being scrolled away.
- **Replaced:** the > as a button of its own, which opened a group under its circle as emoji alone, named only to a pointer. The > stays as a sign on the icon that a list opens.
- The bar's head starts at `max(gutter, env(safe-area-inset-top))`, under an iPad's clock. There the first circle is lower than the content's top by the difference; nothing changes where there is no inset.

## The same two arrows in the open menu (31 December 2026)

- Petar, of the menu's "N more below" button on his iPad: "Remove that crappy bug, nothing looking button and add the one we have defined for all screen sizes". The menu's list (`#crRoomSlots`, below 900 px) now has the bar's own pills, made and worded by the same code (`arrowMake`, `arrowsSay`, `arrowsRoom`): "↑ +N ●M" in the middle over the list, "↓ +N ●M" in the middle under it, History below. **Replaced:** `#crRoomMore`, "4 more below · 1 your turn", beside History.
- What counts is the 24 December rule: a slot counts once on the side its own row is out of view, and the things listed under it one by one where they run past an edge their slot does not. A red number counts what needs him on the row that says so (`data-turns` on the row), never twice.
- Both keep their room while the list does not fit, and take none when it does. A finger has 44 px round the 30 px pill, on the bar too.

## The clearer look (31 December 2026)

On only where the page has `data-active-look="clear"`: the switch `active_clear` (`CREATOR_OWN` in rouh/switches.py), so it reaches no other Rouh. Its drawing is what `CLEAR` guards in `controlslots.js` and the last part of `controlslots.css`.
To give it to everybody, take `active_clear` out of `CREATOR_OWN`, and take out the old look with it. To take it back, press its switch, or revert its one commit.
Up to 4 bars stand in one row, 5 to 24 in two, and more in a third. The room of two rows is always kept, so nothing moves as jobs come and go.

The × of a row (`offButton`), the runs' and chats' bars moved out of its way, and Jobs taken out in the three dots are part of the clearer look: they are drawn only where `CLEAR` is on. What was taken out by hand (`Run.by_hand`, `control_away`) holds in either look.
