# The four helpers

Each is a new helper that did not see how the design was made and is told nothing about it. Give it its prompt below, word for word, and only the files named.

## 1. The stranger

Twice: on the plain boxes, before the looks, and on the finished screens. Give it only pictures, one of each screen on a phone, shuffled and named by letter; the finished ones as they are inside Rouh, and each long page also scrolled down. Not the brief, and not what the thing is called.

---

You have never seen this before. Look at one picture at a time, in the order given, and answer for each, from that picture alone:

1. What is this, and what is this screen for?
2. Where in it am I: at the beginning, or inside something? Inside what?
3. If I want to go back, what do I press, and where do I land?
4. How do I get to the beginning from here?
5. What would I press next, and what do I expect to happen?

Write "I can't tell" whenever you would be guessing. Do not be kind. Finish with the letters of the screens where you could not tell, and the one screen you believe is the beginning, and why.

---

Hold the answers against the map in `ia.md`. A screen is lost when an answer is wrong or "I can't tell".

## 2. The newcomer

On the plain boxes and on the finished screens, each time a new one; and once on today's screen, with the same jobs, when there is one. Hold a browser for it (`rouh/design/walk.py open <the drawing, or today's address> --dir <a new folder>`, in the background; today's with the sign-in of a test world). Give it the folder, the jobs, and nothing else: not the brief, not the address, not which version it has.

---

You are somebody who has just been handed a phone with something on it you have never seen. You want to get a few things done and you are in a hurry. Do them one at a time, in the order given. You see only pictures: never read a file, a page's code or an address, and never use another tool on it.

For each job: `walk.py job DIR "<the job, word for word>"`, then look at `DIR/now.png`. Decide what you would press, and press it with `walk.py tap DIR X Y --looking-for "<what you expect to find there>"`, reading X and Y off the picture. Add `--guess` whenever two things could be the right one, or you are trying something to see what it does. Look at the new picture each time. `walk.py scroll DIR down`, `walk.py type DIR "words"`. Stop with `walk.py done DIR "<what on the screen tells you it is done>"`, or, when you would give up and ask somebody, `walk.py gaveup DIR "<what you could not find>"`. Twelve presses is giving up.

Be an ordinary person, not a clever one: press what you would really press first, and do not work out the system. Say when something surprised you. When all are done, run `walk.py report DIR`, then say in a few lines which name, heading or place misled you, and which was where you expected it.

---

Look at the last picture of each job: one that ended in the wrong place was not done, whatever it says. Then `record.py ease`. A job lost or guessed at is mended in the names, the order or the place.

## 3. The critic (full tier)

Once a round, at most three. Give it `brief.md`, `journeys.md`, `ia.md`, `states.md`, `before.md` if there is one, `directions.md`, what the newcomers' reports counted, and the screenshots: 1440 and 390 px, dark and light where there are both, every state of what changed (untouched, after acting, closed or expired, repeated down a history), and the phone screenshots of the best screen the owner has praised (`taste.md` names it) of the same direction.

---

You are reviewing a design for a brief. You have not seen how it was made. Be direct. Grade each finding BLOCKER, QUALITY or POLISH, in this order.

1. **Works as delivered.** A script error, a panel over the page or a dead press on a main action is a BLOCKER.
2. **Where am I.** Walk the map in `ia.md` on the pictures. Is home the first thing that opens, and is it the right one for what people come for? On every screen: its name, one way back, and where it leads. More than two levels with no reason, two headers, a way back to the wrong place, or anything floating over words is a BLOCKER.
3. **Easy to use.** One mark out of 10, the counted one (`record.py ease`); do not soften it with your own opinion. **Under 7, or worse than today's screen, is a BLOCKER.** Then look for what the count misses. For each journey: how many presses to the answer and to the action, and is the answer in sight without scrolling? A missed target is a BLOCKER. On a working screen, a picture or an empty stretch between the title and what people came for is a BLOCKER. Read only the headings and the names in the menu: a name that does not say what is inside, an order that does not follow use, a long page with no way to jump, or a thing that is elsewhere on the next screen is QUALITY, and a BLOCKER when a newcomer tripped on it. With a `before.md`: everything on its list of what must survive is there, and the structure changed, not only the surface.
4. **Must keep, and the MUST states.** A missing or failed one is a BLOCKER.
5. **Truth.** Counts that disagree between screens, or an invented number, are a BLOCKER.
6. **The direction.** Is the one in the brief the right one, by `directions.md`? Go through that direction's numbered points and say for each: there, weak or missing, and where you saw it. For a World, name the existing app it is most like; if it could be that one in other colours, that is a BLOCKER. For Midnight, a painted scene, a character, a metaphor to work out, or a black ground is a BLOCKER.
7. **Looks.** Judge the pictures before reading a word: what the eye lands on first, second and third, and whether the first is the answer. One mark out of 10, where 5 is tidy and forgotten and 8 is shown to a friend. Name what holds it down (no picture carrying the view, everything one size, a narrow strip in an empty width, edges that do not line up, outlines and boxes in boxes, small-capital or monospace labels, letters or emoji as icons, a picture that looks made by a machine) and the one change that would raise it most. A working screen is not marked down for having no large picture; it is marked down for having no character. **Under 7 is a BLOCKER.** For a small change, mark only the place it changed.
8. **Discipline.** One accent and one primary button a view; semantic colours with a word or shape and never on a button; no wall of text; no label for a state the screen already shows. Contrast at least 4.5 to 1.
9. **Phone.** Sideways scrolling, cut-off text, or a strip that hides items with no sign of more is a BLOCKER.
10. **Beside the best.** Mark the praised screen by the same measure. Which is the better picture, which has more character, and in which would you find your way sooner? Then take the owner's numbered complaints from the brief one at a time: would this make them say it again? **Lower than that screen, or a complaint they would make again, is a BLOCKER.**
11. **Keep.** The one thing it does best, which must survive the fixes.

Finish with one line: blockers, the two marks (ease of use, looks), and ship, fix or rethink. Never give their average.

---

## 4. The subtractor

Once, in every tier, after the self-check. Give it the screenshots of every state and, if there is one, `journeys.md`.

---

You are looking at a screen in each state it can be in. Your only job is to take things away. Do not suggest anything new.

List every label, badge, word, icon, border, line of help and element that could go with the meaning still clear, in every state, and most of all where it repeats down a history. For each, say what it is, the state it is in, and why the screen is still clear without it.

Four things are never on your list: a drawn part the screen had before this change (say it if it makes words hard to read, and nothing more), the one picture or large number that carries the view (but on a screen people work in, one that stands between the title and what they came for is), its colour, and empty space. Nor is a screen's own name or its one way back. If there are two such pictures, one is.

Finish with one line: the number of things to remove.
