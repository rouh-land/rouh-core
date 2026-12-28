# Handoff: Birthdays and name days

Direction: `a-cards`. `build.py` draws the prototype from the page that ships (`rouh/static/greetingspage.js` and `.css`) with made-up people. In the menu: Other, third, after Music and Watch list. The address is still `/birthdays`.

| Journey | Target | In the design |
|---|---|---|
| 1. Send him something | 1 press, then Copy | The notification opens `/birthdays/<n>`: the card, Copy |
| 2. Who is it today? | 0 to read, 1 to copy | The big card on top of the page; the brief's section |
| 3. Not that word | 1 press | Change words: all of it is lit, a press lights one word, typing replaces what is lit; kept by itself; Undo |
| 4. What do I get her? | 1 press, 1 to the shop | Her photo or the notification: ideas under the message, the best one largest, "A guess" on a guess |
| 5. Who is coming up? | 1 press | Birthdays in the menu: by day, then the family's photos on a string |
| 6. Why him? | 2 presses | Change words, then No message; Who Rouh writes for finds anybody |
| 7. Did I write? | 1 to see, 2 to be on one | Earlier messages, ticked when copied |

## Data

`GET /api/greetings`: `today`, `soon`, `earlier` (each `{id, name, occasion, day, when, away, feast, age, text, copied, example, photo}`), `family` (`{id, name, ideas, when, age, photo}`). `GET /api/greetings/<n>` adds `person {key, name, as, why}` and `ideas {state: none|looking|ready|failed, known, note, items[]}`; an item has `guess` when Rouh only guesses. The people carry `photo`. A photo is the contact's own; without one the first letter is drawn. The brief's people carry `greeting`.

## Tokens (dark, light)

| Token | Dark | Light |
|---|---|---|
| `--gree-go`, the one accent | #ffc0a3 on #3b160a | #a63a22 on #ffffff |

The papers, rose for a birthday and leaf for a name day, are at the top of `greetingspage.css` for both themes, with the ink of each. The message is in a serif, what Rouh says in Rouh's own type. A birthday always has a cake and a name day flowers, so the colour is never alone. Narrow is 620 px of the canvas or less (`gree-max-620`), and 330 for the smallest photos.
