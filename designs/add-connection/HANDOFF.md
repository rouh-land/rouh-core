# Handoff

The prototype is built from the page that ships (`rouh/static/addconnectionpage.js` and `.css`) by `build.py`, with a stand-in for the server and made-up data. Every state is a link at its foot.

- Address: `/anatomy/connections/add/<category>`, category one of llms, communication, home, servers, other; anything else is other.
- Server: `rouh/new_connection.py`, `rouh/web/new_connection.py`. The page polls every 2 s only while a look runs.
- One column, 640 px at most. The facts are two columns, one under 560 px of the screen's own width (`data-cq`).

## Tokens (Rouh's own, from app.css; the light set is the prototype's, Rouh itself is dark only)

| Token | Dark | Light | Used for |
|---|---|---|---|
| --bg | #0a0c10 | #f6f7f9 | page |
| --panel | #12161c | #ffffff | box, notices |
| --panel-2 | #171c24 | #e9edf2 | the person's words |
| --line / --line-soft | #232a34 / #1b2129 | #cfd6df / #e0e5eb | borders, rows |
| --text / --dim | #e7ecf3 / #8d9aac | #121821 / #4f5b6b | words, labels |
| --accent / --accent-ink | #5ec2ff / #04121c | #0a66a6 / #ffffff | the one main button, links, focus |
| --good, --warn, --bad | #57d9a3, #f2b45e, #ff7a70 | #137a4f, #8a5a00, #b3261e | verdict marks, each with its own shape |

Type: 18/600 the lead sentence, 14 words, 16 in boxes, 13 notes. Spaces 8, 12, 16. Radius 12 boxes, pill buttons, 44 px at least.
