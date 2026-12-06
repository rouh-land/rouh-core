# Structure: the head of a chat on a phone

- Row 1 (fixed, under the status bar): the chat's name, dots, fork cross, canvas button. It moves with the visible window, as row 2 does, so the keyboard cannot slide it away.
- Row 2 (floating): the context pill on the left, one search icon on the right. "Your questions (N)" is gone from the row.
- Behind the status bar: the conversation itself; nothing pressable there.
- The search icon opens the Find sheet in place of rows 1 and 2:
  - one line of tabs: Search (open first) and List messages, with Done at the right end;
  - Search: the box with an X inside on the right that clears it, then the count with Older and Newer, then where the match is;
  - List messages: a scrollable list of the person's messages, newest first; pressing one closes the sheet and goes to it.
- Old home -> new home: Your questions (row 2) -> List messages tab of the Find sheet. Find's x -> Done in the tab row.
- iPad (900 px and wider) and desk: the two rows are in the page's flow, not floating. Row 2's search icon sits at the right end of the Included content row (its own small row, right-aligned, when there is no pill). Find opens at the top of the conversation in place of both rows, with the same tabs, Done, clear cross and list. Under 900 px (an iPad held upright, a phone) the phone's layout applies.
