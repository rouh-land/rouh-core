# Handoff: Ideas

The design for the Ideas page (19 December 2026, task 239), made before the code from `journeys.md`, after Meta Muse's Ideas tab. One direction, A ("rows"), built by `build.py` from the page's own `rouh/static/ideaspage.js` and `ideaspage.css` and the list `rouh/ideas.json`, with a stand-in for `/api/ideas` and made-up connection states.

## Journeys and targets

| Journey | Target | In the design |
|---|---|---|
| 1. What can Rouh do for me? | 1 click, 6 ideas with no scroll | Headline with the counts, then the groups and rows |
| 2. Do this one | 2 clicks | Row, then Start in a chat (sends the words in a new chat) |
| 3. Say it my own way | 2 clicks, cursor at the end | Row, then Change the words first (the words in a new chat's box, unsent); an idea whose words end open does this with its main button |
| 4. Why can't I start this one? | Visible on the row; 2 clicks to the fix | "Needs Google" on the row; the sheet's What Rouh needs with the state and How to connect (the tip that connects it) |
| 5. Only the money ones | 1 click | Group chips with counts; Find |
| 6. Not for me | 2 clicks, Undo | "..." or the sheet, Not for me; Undo for 8 s; Hidden (n) at the foot with Show again |
| 7. More like this | 2 clicks | The sheet or "...": asks Rouh in a new chat for five more like it |
| 8. How does it work? | 2 clicks | Learn how: the idea's tip in the Guide |

## Navigation

One link, Ideas, in the Now group of the navigation (its gene, `rouh/genes/manifests/ideas.json`), at `/ideas`; a layer beside the chat like Music. One idea's sheet has its own address, `/ideas/<id>`, so a link can open it. A desk keeps the page open beside the new chat; a phone goes to the chat.

## The data the backend supplies

`GET /api/ideas`: `title`, `intro`, `more`, `groups[] {id, name, about}`, `glyphs {name: svg path}`, `ideas[] {id, group, offer, line, say, glyph, lesson, lesson_title, gene, origin, makes[], needs[] {key, name, kind (live, attention, off, unknown), words, said, lesson}, ready}`, `hidden {id: when}`. Needs come from the Guide's connection badges (`handholding.status`); an idea whose gene is off is left out. `POST /api/ideas/hidden {idea, hidden}` answers `{hidden}`.

## Growing the list

Add an idea to `rouh/ideas.json` (id, group, offer up to 120 characters, line up to 220, the exact words `say`, a glyph, what it needs, its Guide tip, its gene if it has one, and what you'll get) and run `python -m rouh.ideas`: it names every problem.

## Tokens

Rouh's own, from `app.css`: `--bg`, `--panel`, `--line`, `--line-soft`, `--text`, `--dim`, `--dimmer` (disabled only), `--accent` (the one accent: glyph tiles, Start, the chosen group), `--accent-ink`, `--accent-soft`, `--good` (Connected, with a dot; What you'll get, with a tick), `--warn` (Needs, with a diamond), `--focus`, `--radius` 14, `--radius-s` 9, `--shadow`. The page's own: `--ide-tile`, `--ide-row-hover`, `--ide-max` 880 px.
Rouh is dark only; the prototype's light tokens (`build.py`) are for the check and for a light theme if Rouh gets one.
