# Handoff: the bar at the foot of a phone, and signposts for moved chats

One direction, `a-one-bar/`, built into Rouh's page on 16 December 2026.

## What maps to what
| Before | Now |
|---|---|
| The corner glyph that switched between the chat and the canvas (`#canvasToggle`) | The switch in the bar, `#bbSwitch`: Chat on the left, what is open on the right (`addrName`), the side on screen filled. A swipe across it does what a press does. The old glyph stays in the page unseen under 900 px, for what still presses it. |
| The 66 px circle above the text box: a press opened the menu, a hold opened the orb | **Replaced (16 December 2026, the same evening, on Petar's word: "I would like to keep my old orb/menu combined floating circle"):** the circle is back exactly as it was, floating above the text box, which stands on the bar; the bar holds the switch alone, and the title row on a phone runs to the right hand edge where the corner glyph was. What it had replaced, for the record: two controls: `#bbMenu` (the menu, with the menu's red dot from `bell`) and the orb drawn in `#bbOrbSpot` (`bbarOn`, `orbTarget`), whose press opens it, with a red count of jobs waiting on the person (`rouh:orbwaiting`). |
| A fork's mark in General: its title, "Open it" | "Continued in" before the title or the task's number and name. |
| Nothing at the top of a chat that came off another | "← From your conversation on <weekday day month>", a link back (`came_from`, `forks.came_off`). |
| A task's chat in Search: its number in front | The same, and a tag with a folder: "now in 20" for a day, then "in 20"; the task's name too at a desk. |
| A long first message | "Hi <name>, I'm <Rouh's name>. Ask me anything ..." with two examples (`firstrun.GREETING`, rule `new-rouh` version 4). |

At a desk (900 px and wider) nothing changes: both panes are on the screen, so there is nothing to switch, and the circle stays the menu button.

## Tokens
Rouh's page has one, dark, theme; the bar uses its tokens and adds none:
`--bg-2` (the bar), `--line` (its top edge and the switch's outline), `--panel` (the pill and the round buttons), `--accent` / `--accent-ink` (the side on the screen), `--dim` (the side off the screen, "Continued in"), `--bad` (the red dot and count).
Sizes: the bar is a 48 px row plus the safe area, faces of 40 px in targets of 44 px, the switch 22% Chat and the rest the name.
The prototype's light theme stands for a future light page; its accent there is `#0b6fb0` with white text (5.3:1).

## States
The bar steps aside while the keyboard is up (`bbar-kb`), and under the open orb. (Until the circle came back the same evening, the menu button became a cross while the menu was open.) A name too long ends in an ellipsis; the shape never changes.
