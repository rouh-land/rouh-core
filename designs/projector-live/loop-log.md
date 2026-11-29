# Critic loop (step 200-09)

Prototype check first (record.py designs), clean, before any screen file of Rouh's code changed; the prototype is built from the same two files that went into `rouh/static/`.

- Round 1: 3 blockers. The microphone's word stuck on "Listening" once words came; a card in the live view never shown; an amber lamp's letters too faint in light. Fixed: the word always the microphone's (Voice / Sound, not a voice / Quiet) with 1, 2 or 3 bars; a card fixture and the right column; --warn-ink white in light. Also: the hidden orb gives its corner back; Rouh's tag "waiting for the rest"; the robot's lamps not "now" while Rouh is out of reach; a thin fade band instead of a mask over the chat (Pi 3); "Waiting" renamed "Question sent".
- Round 2: 2 blockers. Rouh's steps had no times; Rouh out of reach lit the robot Offline. Fixed: every step with its time from the end of the question; the robot's last mode dashed as not known now. Also bigger on/off rings.
- Round 3: 2 blockers. Orb hidden with a card up: the card covered the status (and the phone layout lost its rule); the robot's no-link mode lit no lamp. Fixed: the card's layout is the same with or without the orb, the phone rule wins; no-link (and anything unknown) is Offline. Also step times never wrap.
- Between rounds 3 and 4, from the real app in a test copy: two calls of one tool at once now two rows (keyed by the call's id); Rouh's own errors no longer labelled "Robot:"; a turn that ends in an error closes on Rouh's idle; a new wake word never files under the turn before.
- Round 4: 0 blockers. Its quality points taken: the status keeps its place when a card comes (only the chat makes room); no empty orb band on a phone with the orb hidden; a card on a phone sits over the chat's lower half. The wall itself always sets the dark theme (projector.js), so a light setting in the Pi's browser never reaches it.

Four rounds, one more than the standard's three, because landing needs a round with no blocker. Real-code screen check: 0 faults at 1440 and 390 px, dark and light.
