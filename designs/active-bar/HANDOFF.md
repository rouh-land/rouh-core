# Handoff: the Active bar on a desk

Built into `rouh/static/app/controlslots.js` (`drawStrip`, `stripMore`, `cardShow`, `menuCopy`) and `rouh/static/controlslots.css` ("the Active bar, on a desk").

## Journeys and targets

All eight in journeys.md, each met in the real page (proved over Playwright on a test world with ten slots as in the owner's screenshot).

## Navigation

- The bar: desk (900 px and wider), menu shut, at least one slot. 88 px wide (56 before, 68 on the first build; 20 more for the ⋯'s room, 20 December 2026 later).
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
| Selected: a slightly lighter square | First build: a filled box with a text-coloured ring. **Replaced (20 December 2026, later, Petar: "the selection box is horrible ... something that tells you I am connected physically to this content"):** the slot is a tab in the page's panel colour and border, 8 px corners on the left, open on its right where it breaks the bar's thin edge line and runs into the page; the open thing inside an opened group sits in a quiet box |
| Reordering by dragging the menu's rows | Drag a slot on the bar, or Option Up/Down with a tile focused |

## Views and states

MUST states 1 to 8 handled (states.md). Reduced motion stops the moving dash and keeps its shape.

## Data

Nothing new from the server: everything is read from what the page already holds (`slotNow`, `itemNow`, `lineOf`, `runStage`).

## Tokens

Rouh's own (app.css); the bar adds none. Light values for when Rouh has a light theme, as in the prototype: `--panel-2 #e2e6ec`, `--text #12161c`, `--dim #4c5868`, `--accent #0a6fb0`, `--good #11845a`, `--warn #a76200`, `--bad #c9362c`. The red number's ink is `#1a0503` on `--bad` in dark.

## Dropped, and open

- The menu's "Edit" is now "Rename or edit" in both places, so renaming is found by its word.
- Open: the hover card is for a pointer and a keyboard; the bar is desk-only, so there is no touch version.
