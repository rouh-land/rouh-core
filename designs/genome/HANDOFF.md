# Handoff: Genome (a view of Mutations)

Built into the real code: `rouh/static/genomepage.js` and `genomepage.css`, drawn by `evolutionpage.js` at /evolution/mutations/genome; data from `GET /api/genes/genome` (`genelog.genome`).

## Journeys and targets (all met in the real screen)
1. See my Rouh's body: 1 click from Mutations' Genome link, headline and seven rows in the first desk screen.
2. Save it to post: 1 press, a PNG drawn in the browser.
3. What is this band: 1 press (or pointing, at a desk), the name in the strip.
4. Open a gene: 2 presses, to /evolution/mutations/log/<id>.
5. Which part is biggest: 0 presses, counts under each row's name.
6. What came from other Rouhs: 0 presses, rings over bands and the givers line.
Also reached by typing or saying "genome" to Rouh (a fixed answer, `rouh/eastereggs.py`).

## Navigation
Mutations' small links: Every change, Month, Gene log, Genome. The view has its own "Mutations / Genome" trail and none of Mutations' lists over it.

## Views and states
Picture (default) and List. Loading; gene log off or failing ("The genome could not be drawn." and Back to Mutations); no genes read yet ("No genes written down yet." and Open the gene log); not born (no name: "Your Rouh has N genes, grown since <first gene's day>"); use not counted (every band the same width, said so); a big Rouh (rows wrap, no sideways scroll); an empty row ("None yet").

## Data the backend supplies (`genelog.genome`)
`rouh`: name, born_at, born_words, first_at, first_words. `on`. `groups`: Rouh's navigation groups in order, then Underneath. `genes`: id, name, sentence, group, made_at, made_words, uses (30 days), from (giver's name or ""), on_trial. Rejected and removed genes are left out; a gene without a manifest is Underneath.

## Tokens (scoped to `.gnm`)
Dark (Rouh's screens are dark): ground var(--bg) #0a0c10, panel #12161c, line #232a34, text #e7ecf3, dim #a3afbf, dimmer #8792a2, accent #5ec2ff on #04121c, focus #ffd76a.
Rows: Guide #72a6f7, Now #e2b04d, Work #4cc4b0, Memory #f07ea2, Evolution #ab8ff3, Anatomy #7ec86c, Underneath #a3adbb; ring #ffffff.
Light (prototype only, for when Rouh's screens get a light theme): ground #f5f6f8, panel #ffffff, line #d9dee5, text #12161c, dim #4b5563, dimmer #5d6775, accent #0b6fae on #ffffff, focus #9a6a00; rows #2a6fd0, #a8730a, #138a76, #c4386a, #6d4fd0, #3d8a2c, #6b7584; ring #12161c.

## Dropped, and why
A growing animation on open (motion with no meaning). A tip over each band at a desk (the strip already names it, and a tip hides neighbours).

## Open
Bands are as thin as 3 px; the List view and Previous and Next are the touch-friendly ways in. The PNG is dark whatever the theme.
