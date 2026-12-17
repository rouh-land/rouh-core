# Brief: cards stay in the chat, open in a drawer, and are kept open on purpose

## The request, word for word (17 December 2026)

> As things load slowly I have time to see a screen that appears quickly and I never see it afterwards. Can you tell me what this screen is, I believe it should be removed if it still exists.

The screen was the phone's empty canvas with the "Cards open in Chat | Canvas" switch. Then, after more talk:

> Sometimes you may want to switch, but maybe the settings need to be next to the button that displays that chat content on canvas? ... should this content ever go to canvas on its own or not? I might have a page opened on the side. Maybe the widgets should open in a drawer, covering other stuff if someone wants them full display? Like how feedback does it.

> Basically like pin this hovering thing, because I will have more widgets coming in the follow up conversation? I like that

> I didn't mean specifically pin a name, just concept. Pin is associated these days with favorites. Or starred... Don't get a feel that this is not about favorites.

What was agreed, phone and desk:
1. A card never goes to the canvas on its own. Whatever is open on the canvas stays until the person changes it.
2. No "Cards open in" setting anywhere, and its stored choice is dropped.
3. Each card in the chat has its own controls. Open: the card in a drawer over everything, the way the Feedback drawer slides in; closing it returns exactly to where the person was. At a desk also Keep open: that card goes onto the canvas on purpose, from the card in the chat and from the open drawer. Kept cards stay while new cards keep arriving in the chat; several can be kept, newest on top, each with Close. Nothing closes or replaces a kept card by itself. On a phone only Open (the drawer is the whole screen).
4. Words: "Keep open", and "Close" on a kept card. Not Pin, not a star, not a bookmark: this is not favourites, and Pin already means the Control Room's pins.
5. A phone opening Rouh never flashes the empty canvas (already live).

## What this is
How a card Rouh draws in a conversation (a table, a list, a page, a job's report) is read: in the conversation, bigger in a drawer, or kept beside the conversation while it goes on.

## Who comes here, and how often
Petar, all day, at a desk with a task page often open on the canvas, and on his iPhone. Several cards a conversation, sometimes a run of them one after another.

## Journeys
See journeys.md (7 journeys; 1 and 2 most frequent).

## Freedom
The card's head buttons, the line a card leaves in the conversation while it is elsewhere, and the bare canvas's words may all change. The drawer is new. The conversation, the canvas's pages (tasks, runs, Settings) and the card's own blocks are not part of this.

## Must keep
- One copy of each card: it is moved, never drawn twice.
- A card's place in the conversation, with a line naming it (number and title) while it is read elsewhere.
- The card's number, title, versions, filing chip, Copy and live controls.
- Whatever page is open on the canvas stays open until the person changes it.
- Escape closes the top thing first.
- A card opened by itself at its address (`/artifact/<id>`) still opens as it does today.

## Style
Rouh's existing look: app.css's tokens, one accent (Rouh's blue), the small pill buttons of a card's head (`.ctl small`), the Feedback drawer's slide and edge. Plain words with a simple side-panel glyph, no star, pin or bookmark. Desk at 1440 px first, and a phone at 390 px.

## Inputs
- Today's screens in a test world (not committed): a desk with a card taken onto the canvas by itself as it was drawn; a phone with the bare canvas and its switch.
- Real counts: a conversation can hold 0 to 30 cards; a card title can be 80 characters; a card can be a wide table or a whole page (html); a run of 3 to 5 cards can arrive in one answer.

## Settled words
Open; Keep open; Close; Kept open beside the chat (on the card's line in the conversation).
