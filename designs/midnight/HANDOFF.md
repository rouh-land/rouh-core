# Handoff

One look for all of Rouh's general screens. The values live in `rouh/static/midnight.css`, part 1, and nowhere else.

| Name | Value | For |
|---|---|---|
| `--bg` / `--void` | `#070e2f` / `#081237` | the night / the sheet a page stands on |
| `--panel`, `--panel-2`, `--panel-3` | `#0f1945`, `#1c265f`, `#26327b` | what is read, what is pressed, what is pressed inside a card |
| `--line`, `--line-soft` | `#27336c`, `#1b2556` | a line between rows, never a box round what is only read |
| `--text`, `--dim`, `--dimmer` | `#eef1fb`, `#b3bcdf`, `#a3add6` | words |
| `--accent` / `--accent-ink` | `#a8c4ff` / `#070e2f` | the one thing to press |
| `--warn` | `#ffb547` | your move |
| `--good`, `--bad` | `#7fe0b4`, `#ff8d84` | how it went, always with a word or a shape |
| `--box` | `#172050` | where a message is written: no lighter than the bar at the top of the chat |
| `--focus` | `#dbe6ff` | the keyboard is here |
| `--cut` | `14px 14px 5px 14px` | the corner of what is pressed |
| `--display` | Rouh Display (Bricolage Grotesque, OFL) | names and headlines |

**Both themes.** Rouh is dark only, by design, so a device set to light gets the same night. The standalone pages that follow the device keep their light values.

**A new screen** draws with these names and nothing fixed, gets the look by itself, and looks right with the look off. A fixed neutral colour in a general screen is a fault.

**The pictures** are made by `night.py`, from shapes. Nothing is painted and nothing is fetched.

`--main` `#ffd04a` with `--main-ink` `#1d1402` is the one main button of a screen, set only where `midnight_yellow` is on (`midnight.yellow`, `data-main="yellow"` on the page); without it a main button is the accent. `mainButton` in `app/helpers.js` keeps it to at most one. Amber `#ffb547` stays "your move", thin and never a filled button.
