# Handoff

- **Prototype:** `a-sidebar/index.html`, one file, built by `build.py` from `page.js`, `page.css`, `host.js` and an invented Notion (`made-up.js`). `?as=new`, `noplan`, `reading`, `failed` and `settled` show the other states. `build.py live` takes the scripts Rouh serves.
- **In Rouh:** `page.js` is `rouh/static/notionread.js`; `page.css` is the last part of `rouh/static/notionimport.css`; `host.js` is `rouh/static/notionimport.js`. The server's side is `rouh/notion_tree.py`, its words `rouh/notion_kinds.py`.
- **One list of decisions.** `NotionMark` holds what its owner said of a page; what Rouh read (`NotionThing`) stands behind it. Both views, the counts and the pictures are worked out from these two at each answer, so they cannot disagree.
- **A word holds downwards.** The nearest word of theirs above a page wins over what was read inside; what was read otherwise stays on the row ("I read: Tasks") and is made an exception in one press.
- **Page numbers begin at 0.** Nothing opened is `null`, what is locked is `-1`.
- **Sizes:** two columns from 900 px of the frame's own width; one below it; from 520 to 899 px it stands beside a chat, and the first 60 px at the top left belong to Rouh's own button.
- **Pictures:** `hall`, `hall2` (from a tenth settled), `hall3` (from just over half), `street` (all settled, and the second view). Pages have none: the page's own icon, or Notion's sheet with or without lines.
- **Back:** the page says how deep it is in ten fixed words (`at0` to `at9`), and Rouh's page keeps that many steps of the browser's history (`roadLevel` in `app/runs.js`).
- **Not built:** reading the whole of what is an app, and drawing it. The second view says so.
