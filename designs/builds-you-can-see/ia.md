# Structure

No new page. Two additions to the main screen, each where the person already is.

## The morning (journeys 1 to 3): a dialog, once
Opened a moment after the main screen loads, on the first opening after a finished night among the person's first seven, that registered at least one live gene. It takes the place of the first-night explanation, which becomes its last block.
- Headline sentence: "While you slept, Rouh built 1 thing for you" (or "3 things").
- One block per gene, in the order built: name (the block's heading), kind and state as words ("Shows up by itself · On"), What it does, Why Rouh built it, Where to find it. Then its two presses: Keep it (primary in the block only for one gene; for several, every block's Keep it is a plain button) and Turn it off; and a link Take it out, to its page in Mutations.
- The result of a press is said in the block, in words (role=status): "Kept. It stays on." / "Turned off. Its code is kept; turn it on again in Mutations."
- Last block: "Rouh does this every night at 04:30", what it may spend, and Pause the nightly run (only on the first morning: where the first-night explanation used to be).
- Foot: Open Mutations (link) and Close (primary). Closing any way puts it away for good.
- At 10 genes the list scrolls inside the dialog, the headline and foot stay.

## The wait (journeys 4 and 5): a line under the started call
Under the chat's line for a call that started a run (improve_myself, assistant_job, delegate_task), one block that updates live from the run's own messages:
- First line: state word and time: "Building, 12 min" / "Waiting for you, 40 min" / "Going live, 31 min" / "Finished after 34 min" / "Stopped after 8 min".
- A strip of four stages, Reading, Changing, Testing, Going live; reached stages filled, the current one marked, each with its word (not colour alone).
- "Now:" the run's latest step, one line, cut with an ellipsis.
- Watch it live: a link to /run/<id>.
- After a reload it is drawn again from the chat's kept line and the run list.

## Old -> new
- The first-night dialog -> the morning dialog's last block, on a first morning that built something; unchanged when the first night built nothing yet (night still running).
- The green `improve_myself` line with nothing under it -> the same line, with the wait block under it.
- Mutations, Metabolism, /run/<id> unchanged.
