# Critic rounds

## Round 1: 5 blockers
1. Back, Forward, the dots and the cross did nothing in the prototype. Fixed: they work (Back and Forward walk the states visited, the cross goes to the parent).
2. At a desk, 4 deep, the strips showed the emoji alone. Fixed: in a stack a strip gives its chevron's room to its name (its number says where it goes), Chats drops its glyph, and names are cut after their last whole word.
3. Hide was missing. Fixed.
4. The cross was hidden on a phone. Fixed.
5. (Counted under 1) holding Back. Kept as today, said in ia.md.

## Round 2: 1 blocker
1. Where a sideways trackpad stroke goes with four parents on the bar was not said. Fixed: one step, to the parent or the sub-chat, as today (ia.md, and wired in the prototype).

## Round 3: 0 blockers
Quality, not done: the chat on screen shows no number of its own (the head's fork glyph says it is a sub-chat); a stacked strip has no chevron while a lone one does (on purpose, for the name's room); the head's 32 px circles are the existing head's, unchanged.

## In the real code, after the rounds
- The orb at a desk covered the foot of the bar, the parent's strip: the orb's room is now under the last strip at every width.
- On Chats, Back and Forward could not be pressed (the head lets presses through to the list): they take presses and have the title's glass.
- Trial 2051 (round 1, phone): the tester could not tell the strips led up once a stacked strip had lost its chevron, and the parent's name was cut shortest. Every strip keeps its chevron; the parent takes the orb's room and half a share more. With four chats above, the middle strips kept only their emoji, so the bar keeps the nearest three (a chat four deep shows its whole path).
- Trial 2052 (round 2, phone): 3 steps instead of 5, but the strips' numbers did not say "path". The sub-chat's own number now stands in its head, before its title, so 1, 2, 3 on the bar and 4 in the head read as levels.
