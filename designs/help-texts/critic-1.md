# Critic round 1 (fresh helper, critic-prompt.md word for word)

Blockers: 5.

1. J1: a search for "You" did not narrow the list (the word "you" is in most texts). Fixed: names are matched first, in a group of their own at the top ("Named "you""), then the texts with those words.
2. Must keep: the short line could not be read or edited in the prototype. Fixed: a second box, labelled "Short line, shown when the pointer rests on it".
3. Must keep: the history did not show Rouh's words at the time from the second correction on. Fixed: each correction shows Rouh's words, then Before (when it differs), then You wrote, and Rouh's first words in a fold.
4. MUST 1, scale: the menu group opened on load (58 boxes). Fixed: every group starts closed.
5. MUST 3, saving fails: no failed path. Fixed: "Not saved: Rouh could not be reached. Your words are still here; press Save to try again.", Save stays.

Quality and polish also fixed: plurals, the corrections count as a pill, "3 texts, 1 yours", the empty box shows the words kept for now, no "Rouh's words" line under every unchanged box, the struck-through block replaced by a muted label, the chevron aligned, Ctrl+Enter named while unsaved, and a line when hold for help is off (real page).
