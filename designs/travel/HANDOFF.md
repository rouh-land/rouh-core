# Travel, as built

`rouh/static/travelpage.js` and `travelpage.css` are both the screen and the prototype: `build.py` puts them, the fonts and the pictures in one page with made-up trips.

## The world
Painted railway posters. One suitcase, the traveller's own, goes through every page: on the ski lift, in the deckchair, at the red door, asleep in bed. The page goes on in the colour of the ground it stands on. It is light in both of Rouh's themes, as a printed poster is.

## Pictures (`rouh/static/travelart/`)
| File | What |
| --- | --- |
| `<scene>.webp`, `<scene>-tall.webp` | snow, sun, city, hills, door, home, new, list: 16:9 for a computer, 3:4 for a phone |
| `things-1..15.webp` | the painted things, 12 a sheet; `travel_pics.py` names them |
| `labels.webp`, `case.webp` | twelve stickers, and the suitcase they go on |
| `leather.webp`, `brush.webp` | the foot of the page, and the brushed edge of a picture on a computer |
| `poster.woff2`, `words.woff2` | the letters (open licence, texts beside them) |

A trip's own place is painted once over its scene by `travel_posters.py`, on the plan of whoever owns this Rouh, and kept in `TravelPoster`. With no plan the scene stays. What is painted is checked to leave the sky calm behind the words.
A thing's picture is known by its words, or chosen once by a small model for words nobody listed; with neither it is a parcel, never a wrong thing.

## Tokens (the same in both themes)
| Token | Value | For |
| --- | --- | --- |
| `--ink` | `#1b1530` | every word on the ground |
| `--paper` | `#fff8e6` | what can be pressed: tickets, tags, days |
| `--red` / `--on-red` | `#bd2318` / `#fff4dc` | the one thing to press next; the red of the suitcase's tag |
| `--leather` | `#c9761a` | the foot |
| `--print` | ink at 20 % | the shape a packed thing leaves |
| `--sky` | `#fff4dc`, ink on light skies | words on a poster |
| `--ground` | snow `#c6d9f4`, sun `#fccb70`, city `#dfa0aa`, hills `#c9da62`, door `#e97f4f`, home `#f29a9a`, new `#fdbd80`, list `#c3d0a2` | the page below its poster |

## Rules worth keeping
- One header, and it is the poster's. At most one way back, one level up; from the last check it goes where the trip was opened.
- On a trip, the groups it switched on come first; the list itself keeps its own order.
- What is pressed stays under the finger: it flies into the suitcase and leaves its print. It moves and folds only when the trip is next opened.
- The red ticket is red only when it is its turn: all packed, or the day of leaving.
- "Off you go" only when everything is in.
- Words never stand on a busy part of a picture; snow starts below them.
- Everything that moves is a part of the picture itself, cut out by a mask, and stops for whoever asks for less motion.
- A change on a trip never touches the whole list; "Keep for next trips" is the one way across.
- Presses are kept on the device until Rouh has them, so packing works with no connection.

## Every trip, copies, things to do, painted things

- **Your trips** (`/travel`, All trips at `/travel/trips` until 2 January 2027) is a station, ground `#cfc1e2` (`trips.webp`, `trips-tall.webp`). A trip ahead is a poster with a paper stub; one that is over is its sticker. 40 that are over at a time.
- **The sheet** is paper under a brass clip (`clip.webp`): errands, never things. Folded to one line while packing, with what is left as a number, or "All done".
- **A picture in the making** is a brush (`paintbrush.webp`) over its own stroke (`wash.webp`), 3.2 s a round, and still for who asks for less movement. The page asks every 3 seconds and changes that one picture in place: nothing else moves.
- **A thing's own picture** is painted from `paint-from.webp` on magenta and cut out to 288 px (`rouh/travel_things.py`).
- **A sticker on a past trip** is lifted by its own height, so no shape of it reaches the list.

## Trips first, a new trip from anything, not needed this time (2 January 2027)

- **Tabs** (`.trv-tabs`): two halves of one ticket, ink on the one that is open. Each keeps its own place in the list. At the foot, Master list on paper and New trip in red.
- **A new trip** is the sheet of paper under the brass clip: one field that grows, 20,000 letters, and up to four pictures, made at most 2,000 px wide on the device before they are sent. Then what was read, in the same form as Change place or days. What was not there is a question mark and a line that says so. Pictures and words are kept nowhere.
- **Not needed** is a plain ink cross, 17 px in a press of 44 by 44, above and outside the top right corner of a thing, and beside the name of a group. It is not there on a thing that is packed; Edit has it there. The thing goes down and fades; the count follows; Undo puts it back as it was.
- **The end of a trip's list** holds what is not needed, groups first, at half strength with a plus. One press brings it back to its place.
