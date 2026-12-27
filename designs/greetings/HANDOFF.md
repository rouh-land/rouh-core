# Handoff: Birthdays and name days

`build.py` draws the prototype from the page that ships (`rouh/static/greetingspage.js` and `.css`) with made-up people.

| Journey | Target | In the design |
|---|---|---|
| 1. Send him something | 1 press, then Copy | The notification opens `/birthdays/<n>`: the message, Copy |
| 2. Who is it today? | 0 to read, 1 to copy | The brief's section, the message under the name |
| 3. Not like that | 2 presses | The name, Other words; or type, kept by itself |
| 4. What do I get her? | 1 press, 1 to the shop | The notification opens the same page, ideas under the message |
| 5. Who is coming up? | 1 press | Birthdays in the menu: by day, then the family |
| 6. Why him? | 2 presses | The name, then No message; Who Rouh writes for finds anybody |
| 7. Did I write? | 2 presses | Earlier, ticked when copied |

## Data

`GET /api/greetings`: `today`, `soon`, `earlier` (each `{id, name, occasion, day, when, feast, age, text, copied, example}`), `family` (`{id, name, ideas, when, age}`). `GET /api/greetings/<n>` adds `person {key, name, as, why}` and `ideas {state: none|looking|ready|failed, known, note, items[]}`. The brief's people carry `greeting`.

## Tokens

Rouh's own (`app.css`): `--bg`, `--panel`, `--line`, `--line-soft`, `--text`, `--dim`, `--accent` (Copy when there is one message, the picked choice), `--good` (the tick in Earlier), `--focus`. The page's own: `--gree-max` 720 px, `--gree-hover`. Type: 24, 22, 21 (the message on its own page), 18 (in a list), 16, 14.
