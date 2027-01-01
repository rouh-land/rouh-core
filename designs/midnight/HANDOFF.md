# Handoff

One look for all of Rouh's general screens. The values live in `rouh/static/midnight.css`, part 1, and nowhere else.

| Name | Value | For |
|---|---|---|
| `--bg` / `--void` | `#0a1238` / `#0c1742` | the night / the sheet a page stands on |
| `--panel`, `--panel-2`, `--panel-3` | `#141f52`, `#202c6b`, `#2a3786` | what is read, what is pressed, what is pressed inside a card |
| `--line`, `--line-soft` | `#2b3876`, `#202b62` | a line between rows, never a box round what is only read |
| `--text`, `--dim`, `--dimmer` | `#eef1fb`, `#b3bcdf`, `#a3add6` | words |
| `--accent` / `--accent-ink` | `#a8c4ff` / `#0a1238` | the one thing to press |
| `--warn` | `#ffb547` | your move |
| `--good`, `--bad` | `#7fe0b4`, `#ff8d84` | how it went, always with a word or a shape |
| `--focus` | `#ffd98a` | the keyboard is here |
| `--cut` | `14px 14px 5px 14px` | the corner of what is pressed |
| `--display` | Rouh Display (Bricolage Grotesque, OFL) | names and headlines |

**Both themes.** Rouh is dark only, by design, so a device set to light gets the same night. The standalone pages that follow the device keep their light values.

**A new screen** draws with these names and nothing fixed, gets the look by itself, and looks right with the look off. A fixed neutral colour in a general screen is a fault.

**The pictures** are made by `night.py`, from shapes. Nothing is painted and nothing is fetched.
