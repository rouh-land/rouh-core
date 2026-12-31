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

## Small change, 21 December 2026: one thickness, one end, even gaps

Petar, after seeing round two live: "the size of the squares should be the same size as the vertical bars which should be the same size as the title bar"; the gaps on the left "should be designerishly aligned"; "that vertical line should disappear"; the round, half-round and flat ends are "a definite inconsistency that needs to be resolved"; "there is an arrow that appears when all slots are filled ... Can we remove it? ... I do like the +4 items hidden and how many red dots".

| Journey it touches | Target | Met |
|---|---|---|
| Which slot is the screen I am on? (journey 7) | under 1 s, without hovering, at any depth of sub-chats | yes: the open circle alone is filled with its own colour, inside a ring of the text's colour; joined to nothing |
| Rename or finish a slot, the ⋯ (journey 5) | hit first time with a mouse | yes: dots 20 px from the circle and 20 px from the next bar, the whole 44 x 48 px between them presses |
| See the slots that do not fit | how many, how many need him, 1 press to reach them | yes: "+N ●M" at both ends of the list, never an arrow; wheel, press, Tab and Enter all reach them |
| Open a group and see each thing (journey 6) | 1 click | yes: its things stand in a bar of the same width and ends |

Must keep, untouched: the 4 dashes, no spinner, one red number, the name card at once with no second tip, the ⋯ menu, quick switching, groups that open, the gap between the title bar, the content, the Canvas and the window's edge; the phone.

## Where I scroll it is where it stays (24 December 2026)

"I scrolled to the end to reach the last ones: they stay in front of me." Target: 1 scroll, the last slot whole above the count, and nothing moves by itself afterwards, whatever changes in the list. Must keep: the count of what is out of view with its red number, History at the foot, the open slot shown when it is opened from elsewhere.

## Small change, 24 December 2026 (evening): nothing switches while I scroll

Petar: "don't make a switch ... just keep the gradient on, make it whatever length you think is adequate for always on"; "the numbers should change as we scroll, not when the scroll stops".

| Journey it touches | Target | Met |
|---|---|---|
| Scroll the bar up and down | both ends look the same at the top, in the middle and at the end; nothing appears or goes | yes: one fade at each end, always on |
| How many are left, and how many need me? | the count and the red number are right on every step of the scroll | yes: they change as each slot goes past the edge |
| Reach the first or the last slot | whole, not faded | yes: at either end the fade lies over the list's own empty room |

Must keep: the bar stays where it is scrolled; the first circle's top is the title bar's top.

## Small change, 24 December 2026 (22:48): an arrow each way, with its own count

Petar: "also if it is bottom put arrow down +4, if it is top put arrow top +2 and then obviously add red dot if that is existing too".

| Journey it touches | Target | Met |
|---|---|---|
| What is hidden, and which way? | "↓ +4" below, "↑ +2" above, both in the middle; right on every step of a scroll | yes |
| Does anything hidden need me, and which way? | a red number beside the arrow it belongs to, only when there is one | yes |
| Go there | 1 press moves that way | yes, all the way to the end when less than a slot is left |

Must keep: nothing moves the list or covers the first or the last slot when an arrow comes, goes or grows wider.

## Small change, 24 December 2026 (23:55): the open one is square, and the bar has a header

Petar: "the white ring that denotes the selected one - can it be more visible? ... maybe the selected one becomes square (keeping the border too)?"; "maybe we can have a sign "⚡️Active" under it the pill, those two should be combined as high as the title bar, and then the first active circle should line up with vertical bar and top edge of the content".

| Journey it touches | Target | Met |
|---|---|---|
| Which one am I on? | under 1 s, among coloured circles and red numbers | yes: the only square, filled with its colour inside a 3.5 px ring; nothing moves when it changes |
| What is hidden, and which way? | each arrow at the end it points to | yes: "↑ +N" under the sign, "↓ +N" at the foot |
| Scroll the bar | the sign and the slots do not jump when the up arrow comes or goes | yes: its room is always kept |

Must keep: the smooth scroll, the place held through live changes, both fades always on, counts live, the first and the last slot whole, the phone as it was.

## The open one, from the press on (25 December 2026, 00:38)

- "I want it to immediately have the border and the shape when I click it." From a press on a slot (or Option 1-9) to its square: the next frame, and it stays the square while the thing loads and after. Target: 1 click, under 0.1 s, no frame with two squares or none.
- "Which one am I in?" From anywhere on a desk, one look at the bar. Target: under 1 s, the open slot is the first thing seen among many circles with red numbers.
- Must keep: the red number, the dashes, the three dots, the scroll place, the fades, the arrows and the header as they are.

## Small change, 25 December 2026 (morning): both runs of a chat

Petar: "Some chats have triggered more than one run ... It would be nice if I see both runs in the active bar. Now the challenge here is: how do you determine which of those runs are old (and I don't care about them) and which are relatively current (and I would want to know about them)?"

| Journey it touches | Target | Met |
|---|---|---|
| What is each job of this chat doing? | 0 clicks at a desk: one line of dashes under the tile for each current run; each by name on hover, at once; on a phone each by name under the chat, with its state in words | yes |
| One of them finished: how did it go? | seen at a glance beside the one still working (four green dashes), 1 click to its chat | yes |
| I have seen it, get it out of my way | 0 clicks: it leaves when I leave the chat (**replaced**, 30 December 2026) | yes |
| Something failed days ago and I never saw it | still there, red, with its number | yes |
| My old chats with ten old runs | one line, as before | yes |

**Replaced (30 December 2026, by the last section below):** the rule, which run is current: one that is working, waiting its turn or asking always is. One that finished or failed is until its result was in front of him (its chat or its page on his screen, with him touching the page since), or he wrote in the chat after it. A good result he never looked at is old after three days; a failure or a question never is. With none current, the chat keeps the one line of its newest run.

Must keep: at most three lines under a tile and "+N"; one red number; names on hover without delay; nothing to dismiss; nothing deleted, every run stays in its chat; the open one's square, the scroll place, the arrows.

## Small change, 30 December 2026: an icon that holds several things opens their list

Petar, on his iPad on its side, with Chats folded: "This view gives me neither four listed nor a toggle to open them. Effectively I have no choice but to click the main icon which doesn't take me to exactly where I need. It has to be one of the two - list all visibly nested or a toggle u can open by clicking the main sos icon."

The icon he meant held one chat with six runs, so "several" is counted by the lines of dashes, not by the chats.

| Journey it touches | Target | Met |
|---|---|---|
| Go to exactly one of the things under this icon | 2 presses, 3 s: the icon, then its name | yes, by finger, mouse and keyboard |
| Which of them needs me, and what are the rest doing? | 1 press, 2 s: every one by name with its state in words, none behind a "+3" | yes |
| Open an icon that holds one thing | 1 press, as before | yes |
| Close the list again | 1 press on the icon, or anywhere else, or Escape | yes |
| Read the bar's own sign on an iPad | not under the clock | yes: it starts where the clock's strip ends |

Must keep: the dashes and one red number under and on each icon, the scroll place, the open one's square, the ⋯ menus, Option 1 to 9, dragging; the phone's menu as it is.

## Small change, 30 December 2026: seen is not gone

Petar, with his Help Chat's six jobs down to one row on his phone: "Each of those was a separate item in the sos chat in active items .I could see them expanded and click each separately. What happened? Why did this sub-item layout disappeared?" All six had been marked as seen in the same second, when he opened the chat, and the rule of 25 December took every seen one away as he left it.

| Journey it touches | Target | Met |
|---|---|---|
| Go to exactly one of this chat's jobs | phone: menu, then its row, 2 presses, 3 s; also after I have seen them all | yes |
| What is each job doing? | 0 clicks: each by name, with its state in words and its four dashes, finished ones too | yes |
| A chat where each job replaced the one before | one line, as before: the newest | yes |
| A failure I have seen | still red in its row, no longer counted in the red number | yes |

The rule: working, waiting its turn and asking always stand; finished or failed for three days, seen or not, and a failure not seen for as long as it takes. One that ran by itself, was seen, and was followed by a newer job of the chat leaves at once; jobs that ran side by side are separate things and stay. `python -m rouh.active_runs` holds the page and Rouh's own reading to it.

Must keep: rows open without a press on a phone; nothing to dismiss; at most three lines and "+N" under a tile; the red number.

## Small change, 31 December 2026: the same arrows at every size

Petar: "I have already defined the perfect pill for how many active are hidden ... Remove that crappy bug, nothing looking button and add the one we have defined for all screen sizes".

| Journey it touches | Target | Met |
|---|---|---|
| What is hidden in the open menu, which way, and does any of it need me? | 0 presses, 1 s, phone and iPad: "↑ +4 ●2" over the list, "↓ +7 ●3" under it | yes, right on every step of a scroll |
| Go there | 1 press moves that way, to the very end when less than a slot is left | yes |

Must keep: the list never moves as an arrow comes or goes; a list that fits has no arrows and no empty room; History under the list; the bar as it is.

## Small change, 31 December 2026: outdated jobs leave by themselves

Petar: "Some of those runs are old and outdated. We were supposed to have a mechanism to decide which run is outdated but I guess it don't work". Two jobs he had stopped after a minute, and two whose ideas he had turned down, stood in his groups because each pair had overlapped, one of them by 17 seconds, and jobs side by side never left before three days.

| Journey it touches | Target | Met |
|---|---|---|
| See only the jobs that still matter in this chat | 0 clicks: one that was replaced or turned down leaves within a few minutes of the chat going on | yes |
| Several jobs about different things, all seen | all stay, also when one of them gets a follow-up | yes |
| Something works, waits for me, or ended unseen | never leaves for this | yes |

The rule adds one line to the one above: a seen, finished job that a later job or his own words overtook leaves. Which ones is read from the chat by a model (`rouh/outdated_runs.py`), only when the chat has gone on, and when in doubt the job stays. Nothing drawn changes.

## 31 December 2026: the clearer look

Petar picked "Clearer status" from four versions of this bar, with three changes: "instead of +3 if we have more than 3 run for a group, we should list all status bars", "slightly less spacing on the left and right of the context menu dots and maybe slightly more around the >", and "keep the main title one line like it is now ... Dint make font bigger to offset that gain".

- "Which of my groups needs me, and how is each of its jobs?" Every job has its bar under the picture, told apart by shape and colour. 0 presses, 1 s.
- "What are they called?" Resting on the icon: every job by name and state, however many. 0 presses.
- "Open that one." One press, marked at once, as before.
- On a phone, "which group is this?" The status is under the picture, so the name has a third more room on its one line. 0 presses.

### The × on every row of an opened group (the same day)

Petar: "When I open the group with multiple chats, I should be able to have an x on each run to basically get rid of it from the group. Some of those runs are old and outdated."

| Journey it touches | Target | Met |
|---|---|---|
| Get rid of an old run in this group | open the group, 1 press, nothing to confirm; the row and its bar go at once | yes |
| That was the wrong one | Undo in the note, 1 press; later the chat's three dots, Jobs taken out, 3 presses | yes |
| It was still working and now it needs me | 0 presses: it is back by itself, a chat within 15 s | yes |
| Where did the old ones go that left by themselves? | the same list, with why each left | yes |

What he took out or put back is kept on the run (`Run.by_hand`) and wins over every rule (`rouh/active_hand.py`, `handStands`). Must keep: no name shorter (a run's name has 149 px on a phone, 145 before); the press on a row, its three dots and its red dot as they were; an × of 34 x 44 px on a phone. To make the room, a run's bar stands before its words and a chat's under its picture. The only thing in a group has no ×: it leaves with the group's Done or Drop.
