# Travel, as built

`rouh/static/travelpage.js` and `travelpage.css` are both the screen and the prototype: `build.py` puts them in one page with made-up trips.

## Views
`/travel` (the next trip, or none), `/travel/<n>` (one trip: ahead, back, done), `/travel/<n>/door` (the last check, under its group's own name), `/travel/new`, `/travel/list`.

## Tokens
Rouh is dark; the light values are there for the day it is not, under `.trv-view[data-theme="light"]`.

| Token | Dark | Light | For |
|---|---|---|---|
| `--trv-bg` | Rouh's `--void` | `#faf9f6` | the ground |
| `--trv-chip` | `#232a34` | `#e9e7e0` | a thing still to pack |
| `--trv-chip-on` | `#151a21` | `#f3f2ed` | a thing that is in |
| `--trv-text` | Rouh's `--text` | `#1b1d21` | words, and a switch that is on |
| `--trv-dim` | `#a5afbd` | `#5b6068` | words that can wait |
| `--trv-line` | `#3a434f` | `#c9c6bc` | the edge of a switch that is off, and of a field |
| `--trv-ink` | `#0a0c10` | `#ffffff` | words on `--trv-text` |

The one colour is the suitcase's yellow, `#ffc530`, on the suitcase, the ticks, the numbers and the one main button of a view. Each scene has one solid ground: snow blue, sun teal, city violet, hills green, door red, home plum.

## Rules worth keeping
- What is pressed stays under the finger; it moves and folds only when the trip is next opened.
- The door button turns yellow only when it is its turn: all packed, or the day of leaving.
- A change on a trip never touches the whole list; "Keep for next trips" is the one way across.
- Presses are kept on the device until Rouh has them, so packing works with no connection.
