# Handoff: the Control room and History

Built 12 December 2026 from the direction in `a-control-room/`, the full tier, one direction.

## What it is

**Replaced in part (13 December 2026, by `designs/control-room-menu/`):** the slots are no longer a block above the navigation but the panel of the Control room's own box, first in the rail, and History is there and no longer in Work. The rest below still holds.

The Control room is a vertical list of slots at the very top of the left column, above the navigation with the Guide.
A slot holds one or more chats or runs, with an emoji, a picked colour, an optional word, a state dot and an unread count.
Folded, only the emoji tiles stay, in a strip down the left edge that ends above the orb.
History, at `/control`, lists every slot, in the room now and taken out, newest first.
The old map of clusters, which was the Control room until 12 December 2026, is one press inside History until 12 January 2027.

## Journeys and how each is met

| # | Journey | How | Target |
|---|---|---|---|
| 1 | Glance | Dot (filled amber your turn, green ring working, hollow ring quiet), count, "N your turn" in the heading, tiles when folded, "+N ●M" under folded tiles that do not fit | 0 clicks |
| 2 | Switch | Click a slot, or Option + its number; opens what waits first, else the last opened | 1 click |
| 3 | Put in | + in the heading, Option D, or Put in Control room in a row's menu; Enter | 1 gesture + Enter |
| 4 | Add to a slot | The Put in box lists the slots; one press adds it there, and it leaves any slot it was in | 2 clicks |
| 5 | Done or Dropped | ⋯ on the slot, then Done or Dropped; Undo for 8 seconds puts it back where it was | 2 clicks |
| 6 | Quick job | A new chat is never put in by itself | 0 extra |
| 7 | Find a taken-out slot | History link at the foot of the room; search, All / In the room / Done / Dropped, Open, Put back | 2 clicks |
| 8 | Phone | The same slots at the top of the menu, 48 px rows; the menu opens scrolled to them | 1 tap |
| 9 | Browser tab | The tab's icon is the slot's emoji with its state dot; the title is "(n) word" | 0 clicks |

## Old to new

- The Control room (the cluster map at `/control`) is now the old map, inside History.
- The page at `/control` is History; its title and close button say so.
- Pinned stays as it is: it is in the runs list, shows only when something is pinned, and keeps a different thing (a run kept at the top), so the Control room does not replace it.
- Nothing is put in automatically, and nothing from before shows up: the room starts empty.

## Data

- `control_slot`: org, user, position, emoji, colour, word, created, touched, taken out (0 while in the room), how (done or dropped).
- `control_item`: its slot, org, user, kind (chat or run), ref, title, position, added, opened.
- Every query names org and user (`rouh/controlslots.py`).
- First paint reads the slots into the page (`rouhControlSlots`); every change comes back over the socket as `control_slots` to all the person's tabs. The state dots are worked out in the page from the chats and runs it already holds.
- `GET/POST /api/control/slots`: `do` is put, edit, order, out, back, remove or opened.

## Tokens

Rouh draws dark only today; the light values are kept here for when it has a light theme.

| Token | Dark | Light |
|---|---|---|
| `--crr-blue` | `var(--cat-blue)` | `#3b6fd4` |
| `--crr-teal` | `var(--cat-teal)` | `#16867a` |
| `--crr-rose` | `var(--cat-rose)` | `#c2456b` |
| `--crr-violet` | `var(--cat-violet)` | `#7b5bd6` |
| `--crr-brown` | `#b08968` | `#8a6440` |
| `--crr-slate` | `var(--cat-slate)` | `#5b6678` |
| your turn | `var(--warn)`, filled dot | `#b7791f`, filled dot |
| working | `var(--good)`, spinning ring | `#2f855a`, spinning ring |
| quiet | `var(--muted)`, hollow ring | `#8a93a3`, hollow ring |
| `--crr-row` | 44 px, 48 px on a phone | same |
| `--crr-strip` | 56 px | same |

A slot's colour is never amber or green, so it is never read as a state. The accent is the Put in button and the focus ring only.

## Not built (slices 2 and 3)

- Tasks and steps as slot items, a voice command to put something in, and a nudge when a slot has been quiet for days.
- Several Rouh browser tabs each holding a different slot is supported only as far as the title and icon follow what each tab has open.
