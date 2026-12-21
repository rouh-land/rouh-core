# Journeys: the Active bar on a desk

Written by Rouh from the owner's messages of 20 December 2026, in his order. Most frequent: 1 and 2.

| # | Journey | Starts | Question in his head | Data that answers it | Action | Target |
|---|---|---|---|---|---|---|
| 1 ★ | Switch between jobs | Any desk screen, menu shut | "Back to that one" | The slot's tile in the bar | Click the tile | 1 click, 1 s |
| 2 ★ | See what each one is doing | The bar | "Which are working, how far, which stopped, which need me?" | Under each tile its stage dashes (one line per thing, up to 3), the green spinner on a working tile, one red number on a tile that needs him | none | 0 clicks, 2 s |
| 3 | Tell which one is which | The bar, pointer on a tile | "Which job is the snail?" | The slot's name and, under it, the name of the thing opened last (+N more) and its status in words, shown the moment the pointer arrives | Hover | 0 clicks, no delay |
| 4 | One badge, not two | The bar | "How many need me here?" | One red number on the tile's corner, nothing else red on it | none | 0 clicks, 1 s |
| 5 | Rename it or mark it done | The bar | "This one is finished" / "call it Launch" | The ⋯ on the tile's right side | Click ⋯, then Done (or Edit) | 2 clicks, Undo in the toast |
| 6 | Open a group and see each thing | A tile with a > on its left | "Which of the three needs me?" | Under the tile, each thing's own emoji with its own dashes and red dot, its name on hover | Click > | 1 click, then 1 click to open one |
| 7 | Know which is open now | Any screen open from a slot | "Which one am I in?" | The open slot's tile in a filled accent box with an accent ring | none | 0 clicks, 1 s |
| 8 | The menu without the copy (point 5) | Menu opened on a desk while the bar is there | "Where is everything else?" | The menu without the Active box; History from the clock at the foot of the bar | none | 0 clicks |

Must keep: see brief.md.

## Small change, 20 December 2026 (later that evening)

Petar looked at it live and asked for four things only: "remove the spinner. 4 dashes are good enough to show progress"; "the three dots are too close to the item. hard to nail with mouse ... like 20px maybe"; "there is a second hover tip that covers the first. should be removed"; "the selection box is horrible. it is not centered, too much rounded corners ... maybe something that tells you I am connected physically to this content".

| Journey it touches | Target | Met |
|---|---|---|
| Which slot is the screen I am on? | seen in under 1 s, at a glance, without hovering | yes: the open slot is a tab in the page's own colour that breaks the bar's edge line and runs into the page |
| What is that slot called? (point at a tile) | the name card at once, nothing covering it | yes: Help's resting line stays away from the bar's tiles; ? then click still explains a tile |
| Rename or finish a slot (the ⋯) | 1 press, hit first time with a mouse | yes: the ⋯ is 8 px clear of the tile, its dots 20 px from the icon, a 24 x 36 px target |
| How far has each thing got? | read from the 4 dashes under the tile | yes: the dashes alone, now centred under the tile; no spinner |

Must keep, untouched: quick switching by a press or Option 1 to 9, the 4 dashes, the name card on hover with no delay, one red number per tile, groups that open.

## Small change, 21 December 2026: a press shows at once

Petar, 21 December 2026, 06:22: "the most important thing is that chats and tasks load blazingly fast. I don't want to be clicking the active buttons on the side and waiting few seconds before I see changes on the screen. sometimes it feels like it is not working at all and you have a sense of urge to press again and again".

| Journey it touches | Target | Met |
|---|---|---|
| Switch to a chat in Active (journey 1) | the press is seen in under 100 ms; the chat's messages readable in well under 1 s, cold or warm, through the relay | measured in the test world, see the run's report |
| Switch to a task in Active (journey 1) | the press is seen in under 100 ms; the task's page usable in well under 1 s, task 197 included | measured in the test world |
| Know which is open now (journey 7) | the tab moves to the pressed tile the moment it is pressed, not when the server answers | yes: the tile is marked at the press (`stripHereNow`) |
| Press it again, impatient | nothing queues and nothing jumps | yes: a press on the chat or task on the screen does nothing; the server's answer to a press finds the chat already drawn |
| Open a chat from Chats, the list | the same as from Active | yes: the list's rows read ahead on hover and on the press |

Must keep, untouched: everything above; the chat opens on its newest messages with older ones read as the reader scrolls up; a chat that changed since it was kept is drawn again from the server's answer, never left stale.
