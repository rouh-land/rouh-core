# Handoff: cards stay in the chat

## Journeys and targets
1. A card arrives while a page is open (desk): 0 presses; the page does not move.
2. Look at a card properly: Open (1 press) puts it in the drawer; Close, Escape or a press on the dimmed screen (1) puts it back, scrolled where it was.
3. Keep a card beside the chat (desk): Keep open, 1 press, from the card or from the drawer.
4. Several kept, close one: newest kept on top, Close on each, 1 press; nothing else moves.
5. Phone full screen: Open, 1 press; the drawer is the whole screen; × back.
6. Phone on a slow line: the chat is the first frame (landed separately).
7. Find a kept card's place: its line in the conversation, number, title, "Kept open beside the chat", Close.

## Navigation
No new place. A card has three: its slot in the conversation (always, first), the drawer (Open), the canvas (Keep open, desk only). The line it leaves in its slot says where it is.

## Old way -> new home
- A desk sent every card to the canvas as it was drawn, one at a time -> nothing goes by itself; Keep open, and as many as wanted.
- "Open on the canvas" / "Bring it back here" -> Open, Keep open, Close.
- A phone's full-screen glyph (slid the canvas pane in) -> Open, the drawer.
- "Cards open in Chat | Canvas" on a phone's bare canvas, and its stored choice -> gone.

## Views and states
- Card head, in the conversation: Open, Keep open (desk). Kept: Open, Close. In the drawer: Keep open (desk, unless it came from the stack), ×.
- Kept over a page: a bar "N cards kept open ... Show the page"; the page then carries "Show the N kept cards" in the canvas's bottom right corner. Escape over the kept cards shows the page.
- A revision lands where the card is: in the conversation, in its place in the stack, or in the drawer.
- Narrow window: kept cards go back into the conversation, still marked, and are kept again (in the order they were kept) when it widens; a kept card in the drawer stays there and goes home when it closes.
- Chat switched: the drawer closes with its card; kept cards belong to their chat. Along a strip of forks kept cards stay.

## Data
No new data. The card's number, title, versions, filing chip and live state are the card's own (the `ui` message and `/api/canvas/cards`), unchanged.

## Tokens
Rouh is dark only in the app (app.css `:root`). Used: `--panel`, `--panel-2`, `--bg-2`, `--line`, `--line-soft`, `--text`, `--dim`, `--dimmer`, `--accent`, `--accent-soft`, `--void`, `--radius`, `--radius-s`, `--shadow`. The drawer's dimming is `rgba(0, 0, 0, 0.55)`. The prototype also carries a light set (`--bg #f3f5f8`, `--panel #ffffff`, `--text #111820`, `--dim #4d5866`, `--dimmer #5f6a78`, `--accent #0b6fb0`, `--void #e6e9ee`, scrim `rgba(10,14,20,.35)`) for pages that follow the reader's theme.

## Dropped, and why
- The phone's switch: Petar, "remove it", and nothing goes to the canvas by itself any more.
- Folded lines for cards the canvas had moved on from: there is no moving on now.

## Open
- One kept card covers a page open on the canvas (Show the page brings the page back). A canvas split between a page and kept cards is a later question if Petar wants both in view.
