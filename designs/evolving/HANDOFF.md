# Handoff: the evolving screen and the Evolving tag

**Where the code is.** The screen is `evolving()` in `guard/rescue/page.py`, served by `guard/rescue/service.py`, with its picture in `guard/rescue/orb/`. The tag and its panel are `rouh/static/app/offline.js` and `rouh/static/offline.css`. `build.py` here draws the prototype out of the real page, so the two cannot drift apart.

**Tokens, the same in a dark and a light setting** (Rouh is dark only, `color-scheme: dark`):

| Token | Value | For |
|---|---|---|
| ground | `#000` to the orb's own black | the picture has no edge |
| `--text` | near white | headline, what is changing |
| `--dim` | grey | the lead line, which chat |
| `--accent` | `#5ec2ff` | the one filled button, only once something is wrong |
| `--new` | yellow | the new tentacle, nothing else |
| tag | `--warn`, `--good`, `--panel-2` | Rouh's own, `rouh/static/app.css` |

**States.** calm, start, late (5 minutes), stopped, lost (30 s with no answer), ready. Each is a class on `body`; the words are all in the page and the class picks them.

**The picture.** `orb.js` grows the live orb's tentacles from `orb-branching.json` with its rules, bends them in the vertex shader, and adds one. It says when it has drawn; until then, and without 3D, `still.svg` stands there. It holds still for `prefers-reduced-motion` and stops when the page is hidden.

**The tag.** One press opens its panel, at every width, and a second press or Escape folds it; where there is room it opens by itself. In it: each change, its chat (icon and name) and task, "Ready in a minute or two" at its foot, and the Recovery page as a button once it takes too long or stopped. No sentences. It never leaves the screen the person is on; the chat's name is the link to the chat.
