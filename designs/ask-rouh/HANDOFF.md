# Handoff: Ask Rouh, one bar

Built into `rouh/static/app/ask_box.js`, `rouh/static/askbar.css` and the dialog `#rabBar` in `rouh/templates/rouh/index.html`; the server is `rouh/mac_ask.py` and `rouh/web/ask.py`. The Mac's own is `Sources/RouhForMac/Companion/QuickAsk.swift` in rouh-mac.

## Journeys and targets

All eight in journeys.md, met in the real page (Playwright, 1440 and 390 px) and in the real app on a Mac.

## The key

- Option+Command+R on a Mac, Ctrl+Alt+R elsewhere, read by the key's place (`KeyR`), never with Shift, and never Alt Gr, which writes a letter on Windows.
- Cmd+R and Ctrl+R are the reload's, which takes no Alt.
- One press, one bar: with Rouh for Mac running, macOS gives the key to the app and no page hears it. In front of Rouh's own window the app calls `RouhAsk.toggle()`; elsewhere its own bar opens.
- Pressed inside a page on the canvas, it is handed up (`ASK_KEY_MESSAGE`, rouh/pages.py).

## Before and now

| Before | Now |
|---|---|
| What was typed on the Mac became a task nobody answered | A new chat in Chats, answered at once |
| The window closed on Return | The words stay, the answer comes under them, Return opens the chat |
| The key worked only through Rouh for Mac | In Rouh's window and any browser too |

## Data

`POST /api/ask {id, text}` and `GET /api/ask/<id>`; the same id sent again is never asked twice. The bar keeps its words in this tab's sessionStorage.

## Tokens

Dark (Rouh's page has no light theme): glass `rgba(24,29,38,.9)`, line `rgba(255,255,255,.16)`, `--text`, `--accent`, soft `#a4b0c0`, bad `#ff9a92`. Bar 60 px tall (52 on a phone), radius 30, card radius 26, gaps 10, text 22 / 16 / 15.
Light, for the Mac: glass white .86, line `rgba(18,26,51,.16)`, ink `#121a33`, soft `#465069`, bad `#b3261e`. The Mac's one main button is the app's amber.

## Open

- No light theme in the page.
- On a phone the bar needs a keyboard to be opened; Chats' own "New chat…" is one tap away there.
