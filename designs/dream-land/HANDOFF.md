# Handoff

The direction is `a-night-land/index.html`: the journal's own script and sheet, answered by invented dreams. Add `#none`, `#short`, `#many` or `#down` to its address for the four journals it can stand for.

**Real files.** `rouh/static/dreamjournal.css` and `.js`, the artwork and the two typefaces in `rouh/static/dreamart/`, `rouh/templates/rouh/dream_journal.html` (the faces and the addresses of the artwork), `rouh/web/dream_journal.py` (what the page may load). In Rouh's own page: the one header (`rouh/static/app/runs.js`, `rouh/static/app.css`).

**One look, day and night.** It is a night book, so it is dark in both of Rouh's themes. Writing is dimmer than the rest.

| Token | Value | Use |
| --- | --- | --- |
| `--ground` | #15122f | the page |
| `--cloth`, `--cloth-2` | #262050, #332b66 | fields, quiet buttons |
| `--leaf` | #1c4a46 | the person's own answers |
| `--text`, `--dim`, `--hint` | #f3e9d2, #b9b1d2, #a39bc0 | words |
| `--amber` | #ffb83d | the thing to press, stars, the first letter |
| `--paper` | #f4e6bf | a conclusion, a message |

**Type.** Titles: Climate Crisis, at 2006 on its own scale of years, melting back from 2046 as a page opens. Reading: Vollkorn. Both under the SIL Open Font Licence, cut to Latin and Cyrillic.

**Shape.** The hanging edge (`--drip`) is on every picture and on the paper, and nowhere else. Buttons are pebbles with four different corners.

**Motion.** The picture grows from the list into its page, titles settle, stars sway, the lantern breathes, a wide picture goes by slowly on a narrow phone. All of it is off when the device asks for less motion.

**The foot.** One row that stays (`.foot`, 84 px on a phone, its left 88 px left free for Rouh's round button). What there is to do on a page is there and nowhere else. A page with nothing to do keeps the row empty.

**One road back.** `upFrom(view, arg)` is the whole map: the header, Escape and Rouh's history all go through it. A new page gets a line there, and its level follows.
