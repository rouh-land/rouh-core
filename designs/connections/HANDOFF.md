# Handoff: Connections in five lists

- **What it is.** One page, five headed lists of the same row: sign, name, what it does, and its state or what it needs. The AI companies are rows; their plan, allowance and key are on a page of each one's own.
- **Where it is built.** Order and lists: `CONNECTION_CATEGORIES` and `CONNECTION_LINKS` in `rouh/genes/__init__.py`, and each manifest's `anatomy.category`. Companies: `rouh/ai_companies.py`. Page: `rouh/templates/rouh/subscriptions.html`, `rouh/static/app/subscriptions.js`, the `.ai-*` and `.conn-cat` rules of `rouh/static/app.css`.
- **Tokens.** The app's own, nothing new: `--text` names, `--dim` help, `--good` connected, `--warn` with the triangle for what needs the person, `--accent` for the one primary button and links, `--line` and `--panel` for the boards. The app is drawn dark; the prototype `a-five-lists/index.html` holds both themes.
- **A new connection.** Give its manifest a `category` and an `order`. One set up on a page elsewhere goes in `CONNECTION_LINKS`.
- **Pages under a group.** A page whose `nav.under` names a settings group stands under it in the menu and on the Settings page, from the same line.
