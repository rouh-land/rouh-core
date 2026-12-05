# Loop log: Phone calls

One direction, A, in seven states (`a-setup`, `a-numbers`, `a-off`, `a-busy`, `a-trouble`, `a-lab`, `a-member`), each at 1440 and 390 px, dark and light.
The critic was a new helper each round, given `critic-prompt.md` word for word, the brief, journeys, states, the guide's paths and the screenshots.

Before the critic, the self-check by eye found: a busy line drew all 20 messages and 30 calls (now 5 and 8, with Show all); one opened call drew twice (in Messages and in Calls; now only where it was pressed); the seven milestones were too tall (the later ones fold); nothing said the vendor table scrolls on a phone (now said).

## Round 1: 4 blockers (fix)

1. What a press said appeared at the top of the page, out of sight: now drawn inside the card that was pressed (the line, the lab, the setup).
2. No way to the Keys page once set up, even when Twilio refused the keys: the trouble headline now carries "Check the keys on the Keys page", and Setup always says where the keys are, with the link.
3. Set-up steps 2 and 3 did not say why they wait, and the switch was disabled without a reason; no state showed a call with the fallback: each now says what it waits for, and the busy state opens a call where the trouble line was said.
4. The prototype's data disagreed (8 of 9 lab calls in the vendor table with no lab calls; every call opened the same transcript): every call now opens its own transcript, the lab calls come from the lab's number, and the counts agree.

Quality items also fixed: the vendor's health has its own line beside its state; "end" reads "Ended the call"; the trouble headline no longer repeats itself; a lab call is looked for every 5 s until it is in the list; a member sees why the lab and Setup are read-only; only one primary button in the trouble state.

## Round 2: 4 blockers (fix)

1. A notice's link to an older call (`?call=`) opened nothing, because the call sat behind Show all: the list that holds it now opens, and the page scrolls to the call. The busy state opens such a call (one where the trouble line was said).
2. The vendor's state was only in the table, far down: a line under the headline now says the vendor, healthy or not, when it was checked, and that it is not proved by a real call yet, with its pill.
3. No recording link: the table's last real call links its recording, and an opened call with a recording plays it, fetched through Rouh with the vendor's keys (`GET /api/settings/calls/recording`), never linked to the vendor.
4. (With 1.) The fallback call was hidden.

Also: money shows "$0.00", not "$0.000"; the prototype's month cost and cost a minute are computed from its calls.

## Round 3: 1 blocker (fix)

1. In the prototype's made-up data, the plain-answering lab call (the one that proves milestone 1) opened a wrong-number transcript with no recording: it now opens the plain answering line and its recording.

Quality items also fixed, the last one a real bug in the page: a look that finds nothing new no longer redraws the page, so an open fold, a choice not yet saved, the field being typed in and a recording playing stay as they are (Copy changes its own button only, the fold and the unsaved choice are kept); an opened call says the vendor's name; an opened message no longer repeats its gist a third time; a member sees no Check now and disabled fields are dashed; the trouble headline says calls may go unanswered and the vendor line no longer repeats Trouble; the first number's Wire is the primary button; the AI-assistant line shows only while answering; missed calls cost nothing and last no time.

The rule is at most 3 rounds, but landing refuses while the last round left a blocker, so a fourth round checked the fix.

## Round 4: 1 blocker (fix)

1. The line under the headline said "Not proved by a real call yet" whenever the vendor was not green, even beside a real call with its recording: it now says exactly what is missing for green, in the table's own terms (no real call recorded yet, no lab calls this week, or how many of this week's lab calls passed).

Also: Copy says "Copied" only when the clipboard took it; Run a lab call is disabled until Rouh's number and the lab's number are set, and is the primary button only while answering; the prototype's month cost is the sum of its calls.

## Round 5: 1 blocker (fix)

1. In the prototype's made-up data, a member's page showed a call with its recording while the vendor table said no real call: the data now agree (the vendor's last real call is that recorded call).

Also, from the first trial in a test world: the line under the headline now says only whether the company carrying the calls is working (what proves it lives under Voice vendors and the lab, where it cannot be read as being about the calls listed), Voice vendors and the milestones say what they are in plain words, Calls says it is every call with or without a message, "Read the call" is "Read the transcript", and a notice says the caller once and then the message. The lab's own caller number is never offered to wire as Rouh's. The prototype's call costs follow their length.

## Round 6: 1 blocker (fix)

1. The prototype's made-up figures still disagreed between a vendor's row and its calls in the member and lab states: the builder now works out every vendor figure (replies, cost a minute, this month, the last call outside the lab, the lab week, green) and each call's own figures from the calls themselves, in every state.

Also, in the page: green is kept for proved only, so a working vendor's pill is plain; the trouble line is listed again in an opened call; "Not set up" is no longer the red of failure; the table's column says "Last call outside the lab", so a lab call proving milestone 1 does not read as a contradiction.

## Round 7: 1 blocker (fix)

1. At desk width the vendor table was wider than its box, its last column cut with no sign of more (the "scrolls sideways" note shows only on a phone): the table now takes its wide minimum only on a phone, where the note says it scrolls, and fits its box at every desk width (checked at 1100, 1280 and 1440).

After round 7, in the real app the Anatomy pane beside the chat is narrower than the prototype's (543 px at 1440), so the table could still be wider than its box at a desk: the "scrolls sideways" note now shows whenever the table is wider than its box, at any width, measured once it is drawn.

## Round 8: 0 blockers (ship)

Left as quality items, in HANDOFF.md under "Dropped, and open".
