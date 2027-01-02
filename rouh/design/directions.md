# Two directions, and easy to find your way in

Everything Rouh makes for a person to look at comes out in one of two directions, and is as easy to use as it is good to look at. Each gets a mark of its own, and neither makes up for the other: a lovely screen that is slow to use fails, and so does a quick one that nobody would show a friend. Choose the direction from what the thing is, write it and the reason in the first line of `brief.md` (or `journeys.md`), and never ask the owner which.

| | For | What it is |
|---|---|---|
| **World** | An app: a place somebody goes to for one part of life (dreams, travel, health, money, a garden, a wedding). Also a game, an invitation, a present | A world of its own, from its subject, unlike every other app |
| **Midnight** | Everything else that is Rouh or that Rouh writes: general screens, settings, lists, logs, the Guide, explainers, reports, drawn cards | One shared night, the same everywhere |
| **Brand** | Something made for a client, a company or another product | That brand's own look, from its own site. Rouh's look stays out of it |

Is it an app or a screen? If somebody would put it on their phone's home screen for its own sake, it is a World. If it shows, sets or explains something of Rouh's, it is Midnight. A beautiful metaphor on a screen people come to for help is a fault: it gives them a second thing to understand.

## First: what is this screen for?

Decide it for each screen, not for the whole thing, and write it beside the screen in `ia.md`.

- **A working screen:** somebody comes to find, change or go through something (a list, settings, an inbox, files, a packing list). **What they came for is the first thing under the title**, and fills at least two thirds of the first screen of a phone. The character is in everything else, and there is plenty of it: the ground and its light, the letters, real things drawn small in the rows, what a press looks like, how a thing moves when it is done, the sky behind the title, the empty and the finished state. A headline is there when there is an answer to give ("3 to read"), in two lines at most; otherwise the title is the headline.
- **An arriving screen:** the front of an app, a report's first page, a screen whose answer is a shape (a chart, a map, a trip). The picture leads, at the size its direction says, with the thing to do next in sight under it.

When unsure, it is a working screen.

## Then: where am I?

Decide this on plain boxes and test it, then draw.

1. **Home.** One screen is home. It carries the thing's name, it opens first, and it has no way back of its own. When the thing holds several of something (trips, dreams, accounts), home is the list of them, what is current or next first, and never the inside of one of them. Making a new one is a button on home. What is over, the settings and the master copy are one press from home, by name.
2. **Two levels.** Home, and one thing opened. What looks like a third level is a state of the second: edited in place, a sheet over it, a part that opens. Go deeper only when a journey cannot work without it, and say which. A page that only lists other pages is a level too: put its rows on home under a heading instead.
3. **One way back,** top left, one level up, named after where it goes ("Your trips", not "Back"). It stays in sight while the page scrolls, except where the top of the page is a picture: there it goes with the picture, and no bar comes down in its place (one that held only the way back and the title was taken out of Travel as pointless). The phone's back gesture and Escape do the same, and it lands where the person left, scrolled to the same row. Somebody who arrives by a link goes back to home, not out.
4. **Every screen says where it is,** once, in its title, in the same words as the row that opened it. Two or three equals (Upcoming and Past) are tabs side by side with the open one plainly chosen.
5. **The same thing in the same place on every screen:** the title, the way back, search, and the one thing to do here (in the foot or beside the title). Nothing floats over words.
6. **An app inside Rouh fills its pane and has one header, its own.** Rouh's own head row is taken out of sight, as Travel does (`.run-head` at the top of `rouh/static/travelpage.css`); left in, its dark pills stand over the picture and give a second way back. Rouh's round menu button keeps the lower left corner of a phone and covers what scrolls under it: keep what is pressed on the right of a row, and each page ends with enough room under it that nothing to press or read rests behind the button, and a foot of the app's own starts to the right of it. Add no second menu.

Write it in `ia.md` as a map: each screen, what it is for, working or arriving, its level, its way back.

## Menus, sections and headings

1. **A name says what is inside, in the person's words.** Cover the rest and read the name alone: would somebody new know what is in there, and what is not? "Behaviour", "Meta", "Other", "General" and "Advanced" fail; "Permissions", "Backup" and "Cards and spending limit" do not. One name for a thing everywhere: the row, the title, the button.
2. **Order by use.** What is opened most comes first, and a thing that takes half the visits to its group stands outside the group, in sight, one press from home. The rare things are still there, by name, under a heading that says what they have in common.
3. **Groups of three to seven, each under a heading,** open on the page rather than behind a press. If a thing could be looked for in two places, it is in one, and search finds it by both names.
4. **A row answers before it is opened.** It shows how the thing stands now ("Backup: last night", "Time zone: Lisbon"), and a plain switch is turned right there. At most one short line says what it is, and only when its name cannot.
5. **Read only the headings, top to bottom.** They tell the whole page, each naming its part in the person's words. Two sizes of heading at most, each plainly larger than what is under it, with about twice as much space above as below, so that each belongs to what follows it.
6. **A page longer than three phone screens can be jumped through.** Its parts are named in sight under the title, each one press away, and that stays in reach as the page scrolls. Better still, shorten it.
7. **More than about twenty things: a search,** in the same place as the title, that takes the person's own words and shows what matches as they type, with where it is.

## Somebody new does real things in it

Opinions of a picture do not show whether a thing can be used, so ease of use is counted. Write five to eight **jobs** from `journeys.md`, the most frequent first, each as a person would say it and never with a word that is on the screen ("make it ask you before it sends anything", not "change Permissions"). Put in one that looks for something rare, and one that changes something and then goes back to the beginning.

A new helper does them on the clickable drawing, a phone's size, through `rouh/design/walk.py`, which shows a picture, takes one press at a time and counts ("The newcomer" in `critic.md`). When there is a screen today, another new helper does the same jobs there. The mark is arithmetic (`record.py ease`): each job starts at 10 and loses 1 for each step (a press or a scroll) more than the shortest way either version has, and 1 more for each press that was a guess; not finished is 0. The ease mark is the average.

**It passes at 7 or more, and when it is no worse than today:** the mark is not lower by more than a quarter, no job that could be done fails, and none of the three most frequent takes more steps. Prettier and slower does not pass. Mend the name, the order or the place, never by adding a line of explanation, and have somebody new do it again.

**Where am I,** in the same test: one picture of each screen, shuffled, one at a time, and nothing else, not even the thing's name ("The stranger" in `critic.md`). Each screen with a wrong answer or "I can't tell" is lost. Mend the structure or the title. A long page scrolled down counts as a screen: its parts say what they are ("Read in 2026", not "2026"). Both are done once on the plain boxes and once on the finished screens.

## Redesigning a section that exists

Before any drawing, write `before.md`:

1. **What people really do there, and how often.** From the event log (`EVENTS.md`: `analytics.object_daily` for how often each part is opened, and two openings in a row within seconds for somebody who looked in the wrong place), or from the owner's own words when there is no log. Numbers, most used first.
2. **Where it goes wrong today:** the newcomer's count on today's screen, the wrong turns in the log, every complaint.
3. **What must survive:** every control, every setting, every state and address on it, in one list. Each is ticked off against the drawing, with where it is now. What is thought out and liked stays as it is, where it is.
4. **The structure, today beside the new one:** two maps, and one line for everything that is moved, joined, renamed or brought up, with the number that is the reason. If this list is empty, it is only a new coat of paint: say so, or go back to 1.

Then the plain boxes, the tests, and the look. A thing people find by habit moves only when the count says that they do not find it.

## World: a place of its own

Each of these separates the apps that were loved from first versions that had passed every check and were called ugly. Those had a system typeface, a near-black ground, rounded grey chips, and one tidy flat illustration in a rounded box.

1. **Name a real tradition, not "an illustration".** One that belongs to the subject and has its own rules about colour, edge and letters: a 1930s railway poster, a painted picture book of the night. Others that have them: botanical plates, tin toys, seed packets, matchbox labels, sea charts, woodblock prints, shop signs, enamel plates, needlework, stage sets. Look at the apps that exist (`designs/`, and the person's own) and take a tradition, a ground, a light and letters none of them has. Write them in one line each, side by side.
2. **One hero, who travels.** A single thing from the subject with a life of its own, met on every page doing what the page is about: a suitcase on a ski lift, waiting at the door, asleep in bed when the trip is over; a bed that walks over the hills. Something slightly impossible is what people remember. It is an object, not a mascot with a face.
3. **The picture is the page.** It reaches the edges, and the page goes on in the colour of the picture's own ground. On an arriving screen it takes a third to a half of the first screen. On a working screen it is the ground, the edge, the sky behind the title and the things in the rows, and the list starts under the title. What the person came for is in sight under it without scrolling, on a phone with Rouh's bar and the app's foot in place. Never a picture in a box on a neutral page, nor one whose ground is almost the page's colour. Paper or grain behind words is so quiet that nobody notices it. The title stands on its calm part, as wide as the sheet, and touches nothing drawn. Look at it again at each width, inside Rouh with a chat beside it too: that is where a title runs into the picture.
4. **Letters from that world,** for titles and numbers, large; a plain readable second face for the rest. Open licences, kept beside the page, the licence too.
5. **What you press is made of it.** Tickets, luggage tags, paper under a clip, a leather foot. One colour, taken from the hero, for the one thing to press next, and it must still look pressable at a glance.
6. **The things in it are pictures too.** A list of socks and boots shows socks and boots, in the same hand. Made from their own words where it can be: a shelf of one cover in six colours is a template.
7. **Their own traces build up in it.** A sticker for each trip that is over, a star for each dream. From real data, and it looks right with none, one and hundreds.
8. **It moves like itself:** snow falls, a lantern breathes, a packed thing flies into the case. Parts of the picture, not effects on boxes. Still for who asks for less motion.
9. **Every page is designed as fully as the front,** above all the one people spend their time on.

What is pressed every day is quick to find, large, and in the same place. If the world slows that down, the world gives way there and comes out somewhere else.

## Midnight: one night for everything else

Calm, grown-up, never childish. The values are in part 1 of `rouh/static/midnight.css`, and only there; the night is drawn by `designs/midnight/night.py`; `designs/midnight/HANDOFF.md` says what each is for.

1. **Blue, never black.** A quiet deep-blue night behind everything, as dark at the foot, where people write, as at the top: no light sky or hill behind words. The fun is in the night all the same: stars, lit windows, a moon, hills with a bright ridge, and a gradient that changes its hue (navy, violet, plum) and not its light.
2. **The answer is the headline,** in the display letters, very large: "3 to read", "All 12 are working". Somebody who reads only that has what they came for. A screen with no answer to give (settings, a menu) has its name there instead, and what people open most right under it.
3. **One picture that carries the view,** drawn from plain shapes: a chart, or the real thing (a message, a page, a calendar). On an arriving screen it is large. On a working screen it is made of the rows themselves (each one drawn as what it is, or as long as it is large), so that looking at the picture is using the list. Strictly to scale, with no least width that makes a small part look big, and its parts told apart without a legend. A number over a bar over a list is what every such screen looks like: find what only this one can show. The hills and the one lit house stand behind a headline or where there is nothing yet, once on a screen.
4. **Yellow is the one main button, thin amber is "your move".** The important step of a screen (Approve, Create, Save) is a filled yellow button: draw it with `class="ctl small primary"`, or with `var(--main, var(--accent))` and `var(--main-ink, var(--accent-ink))` in a button of the screen's own. At most one on a screen, and none where nothing is the main step; where several stand together mark the main one `data-main-btn`. Send, the bottom bar and what is chosen stay pale blue, as does everything else they press; deleting and warning keep their colours. What waits for the person is a thin amber bar, a small mark or words, never a filled button, so the two are never taken for each other. Done and stopped have their own colours, always with a word or a shape.
5. **Fills, no outlines.** What can be pressed is a lighter blue shape with one cut corner. What is only read has no box. No box in a box.
6. **Two voices:** the display letters for names and headlines, the device's own for everything that is read.
7. **Not painted.** No painted scenes, people, animals or characters here: on a screen for every day they look made by a machine, and people ask what they mean.

**A change of tones takes nothing away.** ‹owner›, 2 January 2027, after the night was made darker and its hills, stars and dusk sank into it: "you removed a lot of the graphics ... I liked it and I never said remove it ... I just wanted everything to be darker tones". So a request about tones or colours changes those and nothing else. No drawn part goes, moves or fades until it has to be looked for, unless they say so. Set before and after side by side, on a phone, a tablet and a computer, with the lists as long as theirs, and find every part again. This holds for both directions.

**A screen inside Rouh** draws with the names at the top of `rouh/static/app.css` and no fixed grey, black or blue of its own. Where the midnight look is switched on it has the night by itself, and where somebody has turned it off, it matches the screens round it. Look at both. Headlines: `font-family: var(--display, var(--sans))`.

**A page that stands alone** carries the values in itself (an explainer, a report), or, when Rouh serves it from a template, has `{% midnight %}` at the end of its head. On a screen it is midnight; for a reader whose device is light, and on paper, the same page is ink on white:

| | Night | Light and paper |
|---|---|---|
| Ground, panel, pressed | `--bg`, `--panel`, `--panel-2` of the sheet | `#ffffff`, `#eef1fb`, `#dde3f8` |
| Words, quiet words | `--text`, `--dim` | `#0a1238`, `#454f7d` |
| Pressed, links | `--accent` | `#2c43b8`, white on it |
| Your move | `--warn` | `#8a5200`, or dark words on `#ffb547` |

Print: no night behind the words, every folded part open, nothing cut by the edge of a sheet, no fixed bars.

## Pictures

**Where they come from.** `python3 tools/design/paint.py` paints on this Rouh's own ChatGPT plan at no cost for each picture, and says so when there is no plan. Never a paid picture call for a design. **With a plan, a World is painted**: `paint.py --can` says whether there is one, so never take it for granted that there is none. Midnight is always drawn in code.

**Painted.** Make one picture first and get it right: it sets the paints, the light and the hero. Every other is made `--like` it. Say the tradition, the paints, the light, what stands where, which part stays calm and empty for the title, and "no letters, no numbers". Ask for a tall one for a phone and a wide one for a computer. Look at every picture at full size and throw away the ones with a wrong hand, a wrong thing or a false shadow. Things to press are painted together on one sheet of plain colour and cut out. Keep them as WebP, a first screen under about 400 KB.

**Drawn in code (no plan, and it can be just as good).** Choose a tradition that is flat by nature, so that flatness is the style and not a saving: cut paper, a stencil, a linocut, a woodblock print, a screen-printed poster, enamel signs, a quilt. Then: three to five inks and no more; big overlapping shapes that run off the edges; silhouettes that are recognised in black alone; light as one second colour on one side; one texture of that tradition (the cut edge, the misprint, the grain), not a gradient. Each shape runs off the edge or ends behind another, and each thing stands, grows or hangs somewhere: a hill cut off straight, or vegetables floating over a field, looks broken. A flat sun disc and a hard shadow to one side of every button is what comes by itself (two apps made apart both did it), so choose something else. Draw the hero large, at least half the picture, and give it its time: redraw it until a stranger names it at once. What looks made by a machine is many small even details, soft gradients on everything, and a picture that could be on any page.

## Examples to open

Learn how they are made, then make something that looks like none of them: `designs/travel/` (World, painted), `designs/dream-land/` (World, painted), `designs/midnight/` (Midnight, drawn). Their `loop-log.md` says what was wrong on the way.
