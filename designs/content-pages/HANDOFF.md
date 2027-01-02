# Handoff

- **The page** is the item's own file, drawn in the frame as before. Typing is `rouh/static/askai/typing.js`; saving is `/api/type` with `ops`, `rouh/page_typing.py`.
- **Which page opens first**, a page begun empty and documents that are pages: `rouh/content_page.py`.
- **What is inside** is the item's own screen (`rouh/objectindex_level.py`) at `?doc=contents`; its address without it goes to the page.
- **The bar**: Content, then the item, which turns it over. "What's inside" is at the end of the page's own tools, "Saved" beside it for a moment after typing, and the item's other pages and subitems stand in one line under them (`itemDraw`, `content_page.beside`).
- Colours are the tokens of `app.css`; a page that stands alone carries its own.
- Every Rouh has it, with no switch.
- **No project yet** is a list of its own over the columns, drawn only while something is in it.
- **Status** in the three dots says "Make it a task" for an item, and ends with "Not a task" for a task.
- **New** on the list makes an item with no status and a blank page (`content_page.new_item`), with the caret in its name; the name typed there is the item's.
- **A document** (Markdown) becomes a page the first time it is opened (`content_page.follow`); it stays beside its page, and `manage.py content_documents --undo` is the way back.
- **Ask Rouh to change a part** is the pointer in the tools. There is no Edit button: a press on words is the edit.
