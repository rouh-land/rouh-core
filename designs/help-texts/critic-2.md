# Critic round 2 (a new helper, critic-prompt.md word for word)

Blockers: 1.

1. Works as delivered: the prototype wrote a correction's "Before" after it had already updated the words, so before and after were the same. Fixed: the correction is written from the words before the save (the real page writes it on the server, from the words in the database before the change).

Quality and polish also fixed: Save, Put back and the downloads are 44 px tall; the downloads sit together on their own row; Put back stays at the left of its row and the state at the right; "Saved, on the card now" says the change is live; the tick is drawn, not a font glyph; with the filter on and nothing searched it says "your words"; someone who is not the owner sees "Corrections" and "Changed by the owner"; a line when hold for help is off (?off).
