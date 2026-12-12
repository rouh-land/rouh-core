# Handoff: the Control room as a box of the menu, and the Put in box

Built 13 December 2026 from `a-menu-box/`, the full tier, one direction.
The owner's words: "What if we didn't take all that space on the top, but instead we have another box like Guide that opens a list of the control room." And of the box: "I want to see a preview, so I know how it would look. The emoji needs to reuse our emoji search and picker. Colors are not enough. We need like 15 at least. We need the ability to add to a previous tab that is already open."

## What changed

- **The menu.** The block of slots above the navigation is gone. The Control room is the first box of the rail, above the Guide (`rouh/genes` GROUPS, id `control`, its own glyph: two tiles with lines). Its panel, where any group's links stand, is the head line ("1 your turn · 2 working") with +, the slots, "N more below" when they scroll, and History, the `control` gene's one link, which left Work. The rail and every other box stand where they stood before 12 December.
- **Which box is picked.** The one picked last on this device (`rouh.navPick`), else the Control room. A pick kept under the old key `rouh.navGroup` is not read, so every device opens on the Control room once.
- **The count on the box.** The slots on his turn, red; else the slots working, grey; else none. The box's name for a screen reader says the same ("Control room, 1 your turn").
- **Folded on a desk.** The strip of emoji tiles, as before.
- **The Put in box.** In order: what is put in; "Add to a slot you have", every slot as a chip with its tile and word, one press each (the slot already holding it is shown "in it now", dashed, not a button; past the chips that fit, the last row fades and the heading says "all N, scroll for more"); "or make a new slot"; "A new slot takes it out of …" when it is in one; "How it will look", the very slot row the list draws, drawn again at every pick; the emoji as a button that opens Rouh's own picker (`RouhTaskIcon.pick`, the one a chat's icon opens, with its search), with its own emoji suggested; the word; seventeen colours with the picked one named; Cancel and "Put in a new slot". On a phone the box opens with the first slot to add to in focus, so the keyboard comes only when the word is pressed, and the picker stands at the top of the screen, above the keyboard.
- **The emoji, colour and word box** of a slot's ⋯ has the same preview, emoji button and colours.

## Journeys and how each is met

| # | Journey | How | Target |
|---|---|---|---|
| 1 | Glance from the menu | Control room picked by default, red count on its box, slots beside it | 0 taps |
| 2 | Switch | Press the slot | 1 tap |
| 3 | The navigation where it was | Rail unmoved; Memory one press | 1 tap |
| 4 | Add to a slot already open | First thing in the Put in box, one chip per slot | 1 tap |
| 5 | New slot with a preview | Preview row updates on every emoji, colour and word | 1 per choice (emoji 2: open, pick) |
| 6 | History | Foot of the Control room's panel, the only History | 2 taps |
| 7 | Desk, column shut | The strip of tiles | 0 |

## Tokens

The slot colours, as `--crr-<name>` in `rouh/static/controlslots.css`. Dark (Rouh today): the first ten round the wheel at `oklch(0.74 0.13 h)` (blue 262, teal 198, indigo 285, violet 305, magenta 330, rose 356, red 24), with sky `oklch(0.80 0.10 240)`, cyan `oklch(0.67 0.12 218)` and orange `oklch(0.72 0.14 38)` moved in lightness or hue so the cool four and the orange stay apart from each other and from amber; navy, plum, wine and petrol at `oklch(0.58 …)`; brown `oklch(0.66 0.07 58)`, slate `oklch(0.74 0.03 250)`, stone `oklch(0.62 0.02 80)`. Light, for when Rouh has a light theme: the same hues at lightness 0.56 (the darker four at 0.40, brown 0.48, stone 0.44), chroma 0.15, with the tile's fill mixed at 20% instead of 26%. None is amber or green, which are "your turn" (filled amber dot) and "working" (green ring).
The count on the box is `.sb-tab-count`, `.urgent` (Rouh's `--bad`) for your turn, as Now's.

## Left as they are

- Picking an emoji is two presses (open the picker, pick), because the owner asked for Rouh's own picker.
- Undo is in the note after Done or Dropped, as before, not in the ⋯ menu.
