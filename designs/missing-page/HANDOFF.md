# Handoff: the page that does not exist yet

Built into the real code: `rouh/templates/rouh/missing.html`, served by `rouh/web/views.py` `not_found` with status 404 to a signed-in person asking for a page (Accept: text/html). Signed out, Rouh's sign-in sends them on before any page is drawn; `/api/` stays a JSON 404; a page that fails to draw falls back to "Not found.".

## Journeys and targets (all met in the real screen)
1. Where am I: 0 presses, the headline and the address.
2. Back into Rouh: 1 press.
3. Wish for it: 1 press of Put it in the Incubator, with the title made from the address (`eastereggs.idea_title`), which may be changed first; confirmation "Idea N, “title”, is in the Incubator." with See it.
4. See the idea: 1 press, /evolution/incubator/<n>.

## States
Long address: wraps. Nothing to make a title of: "A new page". Empty title: the button waits and says "Write the idea first". Signed out meanwhile: the sentence and a Sign in link. Any other failure: Rouh's own sentence and the button again.

## Data
`path`, `title` and the code note (an HTML comment) from the view; `POST /api/incubator/new` with title, kind gene and a line saying where it was asked for.

## Tokens
Dark: ground #0a0c10, panel #12161c, line #232a34, text #e7ecf3, dim #a3afbf, dimmer #8792a2, accent #5ec2ff on #04121c, focus #ffd76a, done #57d9a3, failed #ff7a70.
Light: ground #f5f6f8, panel #ffffff, line #d9dee5, text #12161c, dim #4b5563, dimmer #5d6775, accent #0b6fae on #ffffff, focus #9a6a00, done #13795b, failed #b42318.

## Open
Nothing.
