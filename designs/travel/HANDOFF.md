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
- **Replaced by the last section: each category holds its own.** **The end of a trip's list** holds what is not needed, groups first, at half strength with a plus. One press brings it back to its place.

## Several people on one trip (2 January 2027)

- **Everybody's bag** (`.trv-bags`, `bags.webp`, three by two): the old suitcase for whoever made the trip, three more for people, the rucksack with the bear for a child, the carrier for a pet. Under each, the name and what is left. A face sits on the bag of somebody who packs for themselves, and on nobody's own. Alone it is one quiet line, and nothing else on the page is different.
- **Somebody's own page** has their bag in the picture, standing where the suitcase stood (`--bx`, `--by`, `--bw` for each scene), over the scene that comes with Rouh.
- **A sheet under the bags** (`.trv-slip`), paper with no clip: who is coming, or what there is to say of one person. One at a time.
- **What is for everyone** (`.trv-one`, `ours`) stands in the categories of the trip (`home_of`), and all together at `/travel/<n>/with/all`. Nobody yet: I'll bring it, a pill, first in its category. Me: You bring it, with a cross. Somebody else: half strength, their name, last, and not to be pressed on one's own list. Packed: the print, with who packed it. Where a thing stands is settled when the page opens (`rank`), so nothing moves under a finger.
- **Replaced by the next section: the page For everyone is a tab now, and this painting is gone.** **The picnic** (`picnic.webp`, `picnic-tall.webp`) is the painting of For everyone alone, whatever the trip's own scene is. Its ground is `#98d7ca`, and the balloon drifts a little. On a phone its top third is empty sky, for the title and the line under it.
- **The hamper** (`hamper.webp`) is the last bag of the row, and is there once somebody else packs for themselves. Under it: how many nobody took, or All taken, or All in. With five in a row on a phone they share the line, and Add is in the corner.
- **A trip somebody else made** stands among one's own, and while it is ahead its card says Shared by and their name, on a slip of paper under the place. Its link, once the trip is in that person's own Rouh, is one page that says so, with a press that opens it there (`shared_in.html`, `home`).
- **One's own bag** opens the one say over one's list: Let the others look at it, off until ticked. Somebody else's sheet then has See the list: the same things with nothing to press.
- **Once packing has begun** with several people, what is to pack moves up: one line under the name, and the to-do list as a label beside Winter and Ski.
- **What a browser may keep**: no answer of a shared trip is stored, not even that it is over, or Undo would not reach the other phone.
- **Two at once**: a page asks every 5 seconds, draws only when something changed, never under a finger, and round a field somebody writes in.

## His phone, the fifth round (2 January 2027)

- **Nothing is laid over a page when it scrolls.** The way back and the menu stand on the picture and leave with it. Inside Rouh the page begins under the phone's clock already, so `--clock` is 0 there and the clock's height only on a shared link: left twice, it was the empty space at the top.
- **Master list** is a ticket of paper at the top right of the station. The foot of the trips holds New trip alone. What is in the strip is centred between its stitching and its lower edge (`32px` above, `12px` below).
- **The lists of a trip are tabs** (`role="tablist"`): a light pad each, and the selected one ink with paper words, so it is told apart without colour and read out as selected. They change the list and never the place on the page (`.trv-list` keeps a least height). At least 24 px of ground lie between the picture and the tabs, 12 once packing has begun.
- **A to-do list with every list**: one's own, each person's, a child's or a pet's, and the common one under Everyone. Somebody's is read with their list, when they allow it, and the server holds that. A pen beside the fold arrow turns each line into a field with a cross; Done ends it. Enter on a field keeps it, and Undo brings a line back to its place.
- **A pad behind each thing** (`--pad`), lighter still when it is packed. The cross is in its top right corner, over a press of 44 by 44. Its number, or three dots when it has none, opens one strip under its row: how many, and whether it is for everyone.
- **The eye** beside a category's name, with how many it holds, opens what is not needed, right under the name. One press brings a thing back. A category with nothing else in it stays, with its eye. Nothing waits at the end of the list, no category has a cross, and there is no Edit.

- **Others can see my list and to-do** (`.trv-seen`) is a line with a switch under the tabs of one's own list, never a box that can be closed, and never in the menu as well.
- **While several pack**, the trip's picture is a low band: its wide painting under the name, its sky going on above it in the one colour of its own corner. The things are then in sight at 390 by 844 inside Rouh, and a whole row of them at 430 by 932.
- **What was just done** is said on the leather strip with its Undo, never over the things.
