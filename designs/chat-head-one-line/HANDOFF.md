# Handoff: one chat head, the bar on the left as the path

## Journeys and targets (all met in the real code at 1440 and 390 px)
1. Back: 1 press, far left of the one head line, every chat (at 390 px Back and Forward stay in the bottom bar, as before).
2. Up to any chat above, up to 3 levels: 1 press on its strip.
3. Chats: 1 press on the blue strip at the top of the bar.
4. How deep: the strips' numbers, no menu.
5. Back and Forward on Chats: beside the title, pressable.
6. On into the sub-chat: the strip on the right.

## Navigation
Head: Back, Forward | fork glyph (sub-chat), this chat's number on its path (sub-chat), icon, title ... dots, cross (sub-chat), Hide. One line always.
Left bar, top to bottom: Chats (not in a task's chat, not on Chats), then each chat above, main chat first, parent last; at most 3 (`FORK_UP`), the nearest kept: with Chats, four strips, the most that keeps words in every name. Right bar: the sub-chat from this one.

## Old -> new
- The "2 / 2" count, its path menu and its two arrows -> gone; the bar is the path.
- Back/Forward's own row over a sub-chat's head -> the head's line.

## Data
Nothing new: the strip of forks the server already sends.

## Tokens
The existing ones, both themes: --panel, --panel-2, --line, --dimmer (strip names), --accent (Chats strip), --strip-peek, --strip-gap, --top-chip, --radius.
New sizes: a stacked strip at least 64 px tall, gap 8 px; the orb's room under the last strip, safe area + 190 px.

## Dropped, and why
The path menu: the bar shows the whole path. The stepper's arrows: the strips and the trackpad stroke do it.

## Open
The chat on screen has no number of its own. Paths deeper than 4 keep only the nearest 3 above.
