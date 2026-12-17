# Critic rounds

## Round 1: 4 blockers
1. The drawer hid the card's own head, so versions and the filing chip were gone in the bigger view. Fixed: the drawer is the card itself, its own head on top (number, versions, time, filing chip) with Keep open and the cross.
2. and 3. No revision was shown: kept and in the drawer. Fixed: a revision redraws the card where it is; a kept card stays in its place in the stack, one in the drawer shows the new version there.
4. A kept card opened in the drawer came back on top of the stack. Fixed: it goes back exactly where it was.
Also: kept cards covered the page with no way to it; now the stack's bar has Show the page, and the page then carries "Show the 3 kept cards"; Escape over the stack shows the page. The drawer is modal (the rest is inert, focus stays inside). Keep open has its own glyph (a panel with an arrow into it); Open is the full-screen corners. A wide table shows a shadow at the edge that has more.

## Round 2: 1 blocker
1. Narrowing the window while a kept card was open in the drawer left an empty drawer over a dead screen. Fixed: the card stays in the drawer (the whole screen on a phone) and goes back into the conversation when it closes; nothing is kept while the window is narrow.
Also: kept cards come back in the order they were kept, newest on top, when the window widens again; the phone drawer clears the iPhone's status bar and home bar; the bottom bar is inert while the drawer is up.
Left as it is: one kept card covers the page open on the canvas, with Show the page on the stack and "Show the kept cards" on the page. Petar asked for the card on the canvas; a split canvas is a later question.

## Round 3: 0 blockers, ship
Quality notes taken into the build: focus goes back to the card's own Open when the drawer closes (the head is drawn again, so the button pressed no longer exists); the drawer is named after the card for a screen reader.
Left as they are: Escape over kept cards laid over a page shows the page and keeps the cards (as Escape over a card put out by hand did before); it never fires while typing. "Show the page" does not name the page: the breadcrumb above already does.
