# Handoff: Rmail

- **Journeys:** journeys.md, all ten met. The two most frequent: 1 click from the menu to what is new; 1 click to read, 2 more to answer.
- **Places:** ia.md. The page is one layer, `rmlView`, at `/rmail` and under it; `rmailpage.js` draws it, `rmailpage.css` holds every style (`rml-`).
- **Data:** `GET /api/rmail` (one list, its counts, how the address stands), `GET /api/rmail/threads`, `POST /api/rmail/act`, `/sender`, `/reply`, `GET /api/rmail/file/<message>/<part>` (`rouh/web/rmail.py`). Lists are 40 lines, Reading 10 letters, the next by a cursor.
- **Tokens:** Rouh's own (`app.css`): `--accent` the only accent, `--warn` always with a triangle and words, `--good` with a tick, `--focus` for a note. The page adds `--rml-over` (hover), `--rml-face` (a sender's circle) and `--rml-edge` (a pile's edge), each mixed from `--text`, so they hold in both themes.
- **The one thing to remember:** the piles. One letter: a card. Two: one edge above it. Three or more: two edges.
- **Taken from HEY's site, 24 December 2026, as ways of working:** letting people in, three boxes, new above seen, the two piles, answering in a row, bringing back, reading several in one go, one line for a busy sender, muting, renaming, merging, private notes, quiet by default, files, hidden pictures blocked.
- **Left out, and why:** writing first to somebody (off at rouh.land), clips, collections, workflows, labels, shared links and threads, a code that skips the door, cover pictures, big files, saved answers, an away answer, other mailboxes, the calendar. None is needed to read and answer this address's mail; each can be a step of its own. Pictures in letters are never loaded, so newsletters are words.
