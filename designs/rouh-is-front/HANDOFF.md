# Handoff - rouh.is front page

Served by the relay itself, not by Rouh's code: `rouh-land/rouh-relay`, `relay/front.py` with its page in `relay/front/index.html` (this folder's `a-night/index.html`, built by `build.py` from `template.html`, with rouh.land's Bricolage font and the Rouh mark inside the file).
Installed with `install.sh front --yes` (OLD_LINKS_TO=https://pepe.rouh.is for the owner's old links).

## Journeys and targets

1. Reach my own Rouh: type the name, press Open, land on `https://<name>.rouh.is/` - 1 field + 1 press. Met.
2. What is this: the sentence on Rouh and the one on rouh.is are the first two things under the eyebrow, above the fold at 390 px. Met.
3. Get one myself: "Get a free Rouh" in the header (every width, no scrolling) and in the New here panel - 1 press to rouh.land/start/. Met.
4. Forgot my name: "Sign in on rouh.land" under the form - 1 press. Met.
5. Report an abuse: footer, abuse@rouh.is and security@rouh.is, with the Relay Terms. Met.

## Navigation

None: one view. The header's mark goes to `/`; the header's one link is Get a free Rouh (outlined, so the page keeps one filled primary per area: Open in the hero, Get a free Rouh in the New here panel).

## Old page -> new home

The owner's Rouh at the bare address -> `https://pepe.rouh.is` (its own name on the relay). Every path but `/`, `/robots.txt` and `/favicon.ico` on the bare domain answers 308 to the same path there, so mail links, task, step and chat links made before keep working. `www.` answers 301 to the bare domain.

## Views and states

- Empty field + Open: "Type the name of your Rouh first.", with an icon, the field outlined, focus kept.
- Not a name: "A Rouh's name has only letters, numbers and dashes, with no spaces."
- A pasted address (`https://pepe.rouh.is/x`, `pepe.rouh.is`): cut to its name and opened.
- Scripts off: the form is a GET to `/?name=...`, which the server answers with a 302 to the name.
- Reduced motion: the few twinkling stars hold still.

## Data the backend supplies

None. `front.json`: `domain` (the relay's) and `old_links_to`.

## Tokens

Ground (follows the theme): light `--bg #f6f7fb`, `--ink #121a33`, `--ink-mute #5d6684`, `--link #a8520a`; dark `--bg #0a1028`, `--ink #eef1fb`, `--ink-mute #949dbb`, `--link #ffc670`.
Night band (both themes): `--ink #f2f4ff`, `--ink-soft #c9d0ec`, `--ink-mute #a3acd0`, accent `#ffb547` on `--accent-ink #1b1203`, link `#ffc670`, error `#ffb4a8`, gradient `#050a1f -> #0b1640 -> #222b68 -> #3a3577`, ridge `#1b2460`.
Type: Bricolage (display, 720/700), system sans 17 px body. Radius: pills 999 px, panel 18 px.

## Dropped, and why

- A list of Rouhs or a search by name: the relay does not publish its names, and must not.
- rouh.land's video and long story: rouh.land has them; this page sends people there.

## Open

- The page is the relay's: a change to it is a change in rouh-relay, built here with `build.py`.
