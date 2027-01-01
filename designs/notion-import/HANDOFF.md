# Handoff

- Page: `/notion`, a layer of Rouh's page holding a frame (`notionLook` in `app/runs.js`); the frame's own document is `rouh/templates/rouh/notion_import.html` with `notionimport.js` and `notionimport.css`, in a closed shadow root. Rouh's page never reads the frame.
- The prototype is the same script and sheet over an invented export. The part after `#` picks a state: `empty`, `bad`, `nopin`, `going`, `offline`, `stopped`, `fetching`, `nolink`, `opening`, `failed`, `whole`, `two`. The PIN is 1234.
- One theme, dark, as all of Rouh.

| Token | Value | Use |
|---|---|---|
| `--ground` | `#0a0c10` | the page |
| `--raise`, `--raise-2` | `#12161c`, `#1b212a` | buttons, panels |
| `--text`, `--dim` | `#e7ecf3`, `#9aa7b8` | words |
| `--accent`, `--ink` | `#5ec2ff`, `#04121c` | the one primary button, and what becomes an app |
| `--page`, `--archive`, `--locked` | `#1f557b`, `#1a3549`, `#1b212a` | the other pieces, each darker |
| `--bad` | `#ff8d84` | deleting, and what went wrong |

- The band is a flex row with each piece's share of the pages and a least width, so a handful can still be read and pressed beside thousands.
- Numbers come from `state` (the groups, the locked, the files), never from counting rows on the page.
