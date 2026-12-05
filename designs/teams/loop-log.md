# Loop log: Microsoft Teams

One direction, A, in seven states (`a-setup`, `a-member`, `a-ready`, `a-connected`, `a-consent`, `a-lapsed`, `a-error`), each at 1440 and 390 px, dark and light.
The critic was a new helper, given `critic-prompt.md` word for word, the brief, journeys, states, the guide's paths and the screenshots.

Before the critic, the self-check found one fault by eye: the setup steps lost their numbers (a list item laid out as a grid has no marker). Fixed.

## Round 1: 0 blockers (ship)

Quality items fixed after the round:
- With a permission waiting for an administrator, Agree for the organisation is the primary button and Check now steps down.
- A lapsed connection's pill says Signed out, not the button's words.
- Back from Microsoft with an error, the fold with the values to check opens by itself.
- The headline no longer repeats the pill's "Not connected".
- The IDs of the Microsoft app each take a full row, so they never break mid-string.
- On a phone the fold keeps its marker.
- Last reached updates with Check now.

Kept as is: Disconnect and Remove are outlined in the red of danger, as every other Anatomy section does (`.ctl.small.danger`), so the page reads like its neighbours.
