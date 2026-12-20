# Structure: the Active bar on a desk

One strip down the left edge of the window, 68 px wide (56 before), shown on a desk (900 px and wider) whenever there is at least one slot and the menu is shut.

Each slot, top to bottom, with 12 px between slots so each status belongs to the tile above it:

```
 [>] [ tile 34 ] [⋯]
     [ dashes  ]        one line of 4 per thing, up to 3 lines, "+N" past them
```

- `>` on the left, only on a slot with more than one thing: opens the group under the tile.
- The tile: the slot's emoji on its colour. One click opens the slot. Its corner carries ONE mark: a red number when things in it need him (or stopped), else the green spinner when something is working, else nothing.
- `⋯` on the right, shown on hover, on focus, and always on the selected slot: Edit, Done, Dropped (with Undo); on a thing in an open group, Take out of this slot, Move to another slot.
- Under the tile, the dashes: one line of four per thing, the same colours as the Active list and the run's card.
- The selected slot (the one this screen is in): the whole slot in a filled box, the tile ringed in the accent.
- Opened group: under the slot, each thing as a small emoji (24 px) with its own one line of dashes and its own red dot or spinner; a thin line on the left joins them to the slot; each has its ⋯ on hover.
- Hover card: on pointer enter (or keyboard focus) on any tile, a card to the right of the bar at once, no delay: the slot's name in bold, the thing opened last (its emoji, name, + N more), and each thing's status in words ("Building, step 2 of 4", "Needs you", "Stopped at Checking").
- At the foot: History (a clock), to /control; the "+N" sign when tiles are below the edge.

The menu on a desk (point 5): while the bar is there (desk, one slot or more), the rail's Active box and its panel are left out; another group is picked if Active was. With no slots the box stays (its empty state says how to add one). On a phone nothing changes.

Old place → new home:
- Red dot + number on a tile → one red number.
- Tooltip with name (after the browser's delay) → hover card at once.
- Spinner on the tile → kept, same corner, when nothing needs him.
- ⋯ menu (only in the menu's Active list) → on the bar too.
- Group open (only in the menu's Active list) → on the bar too, by >.
- History (foot of the menu's Active) → foot of the bar on a desk.
