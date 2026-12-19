# Structure: Ideas

One page at `/ideas`, a layer on the canvas like every page of Rouh, reached from the Now group of the menu.

## The page, top to bottom

1. **Heading** "Ideas", with the layer's close button.
2. **Headline sentence:** "71 things Rouh can do for you. 52 are ready to start now." (both counts from the data, after hidden ones are taken out).
3. **Find and groups:** a search box, then a strip of group chips (All, then each group with its count). The strip wraps on a phone; it never scrolls sideways.
4. **The groups,** in a fixed order, each a heading and its ideas as rows: glyph, the offer in bold, the second line in grey, and on the right either nothing (ready) or a small "Needs Google" tag. A row is one button that opens the sheet; a "..." button beside it opens Not for me.
5. **Foot:** "Hidden (3)" when the person has hidden any, opening them with Show again; and one line on where the ideas come from: "Rouh's makers add ideas as Rouh learns new things."

## The sheet (one idea)

A dialog over the page (a bottom sheet on a phone):
- the glyph, the offer, the second line;
- **What Rouh needs:** each need with its state (Connected / Not connected, On / Off) and, when not ready, a link to its Guide tip;
- **What Rouh will be asked:** the exact words, in a quiet box;
- **Start in a chat** (primary), **Change the words first**, then quieter: **More like this**, **Learn how in the Guide** (when a tip teaches it), **Not for me**.
- Esc, the close button or a press outside closes it.

Each idea has an address, `/ideas/<id>`, which opens the page with its sheet open, so an idea can be linked from the Guide, a message or the brief.

## Walk of each journey

1. Menu > Ideas: 1 click. Headline and the first group visible.
2. Row > Start in a chat: 2 clicks.
3. Row > Change the words first: 2 clicks.
4. The tag on the row says the need; row > Learn how / Connect: 2 clicks.
5. Chip: 1 click. Find: keys.
6. "..." > Not for me: 2 clicks; Undo in the toast.
7. Row > More like this: 2 clicks.
8. Row > Learn how in the Guide: 2 clicks.

## Must keep -> where

- Offer, second line, group: the row and the sheet.
- One press to a chat: Start in a chat.
- Needs and readiness: the row's tag, the sheet's What Rouh needs.
- Not for me with Undo, and Hidden: the row's "...", the sheet, the toast, the foot.
- More like this: the sheet.
- Guide link: the sheet.
- Data file: `rouh/ideas.json`.
