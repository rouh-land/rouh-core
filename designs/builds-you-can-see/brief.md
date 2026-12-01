# Brief: builds you can see

## The owner's words
"I want you to launch multiple parallel agents that do and write everything in the appropriate waves-dependencies everything from 197-09." (by voice, task 197's chat, 1 December 2026)
This job is two cards of that list (task 197, step 197-09):

- Item 12, the first week: "Run a fresh Rouh for three nights with a made-up owner. Make sure night one or two builds something visible, and that the morning screen says what, why and how to undo it." The woah: "I woke up and it had built a feature I mentioned yesterday, tested it, and showed me how to use it." It failed if: "Nothing visible happens, so it feels like any other assistant."
- Item 13, asking it for a change: "Pick three requests that always work on a fresh Rouh, including the OpenClaw one. Make the wait show progress. Record each once." The woah: "I typed one sentence, watched it build, and it works." It failed if: "The build takes hours with no news, or fails without a word."

## What this is
Two moments on Rouh's main screen, where a new owner meets Rouh changing itself:

1. **The morning after one of the first nights.** Today a new owner opening Rouh after night 1 sees one dialog, "Rouh has started building new features for itself", which explains the nightly run and says nothing of what it built. Mutations (Evolution) has the gene, but a new owner does not know Mutations exists.
2. **The wait after asking for a change in the chat.** Today the chat shows a green line `improve_myself` and Rouh's sentence "started, it will come back here", then nothing until "Changed: ..." minutes or hours later. Progress exists only on Metabolism and the run's own page.

## Who comes, how often
- A new owner (Daniel, not technical; Jonas, a developer who compares Rouh with Hermes), on their first mornings, once a morning, on a phone in bed or at a desk.
- An owner who just asked for a change, watching for a minute, then leaving and coming back several times over 10 to 90 minutes.
- Maya, who records the screen for a 30-second clip: the wait must read without sound.

## Journeys
In journeys.md, five. Most frequent: "What did it build last night?" and "Is it still building?".

## Freedom
Free: how the morning is shown (dialog, card, panel), its order, its words; how progress is shown in the chat (a line under the started call, a card, a strip), its steps' names. Not free: the data, the decisions below, Rouh's existing look and tokens (dark), the main screen's structure.

## Must keep
- The morning: for each gene the night built, its name, what changes for the owner, why it was built, where to find it or what to press, and whether it is on.
- The morning's answers are Mutations' own: Keep it, Turn it off (at once, code kept), and taking it out of Rouh (Reject, which asks why, on the gene's page in Mutations).
- The first night's explanation is not lost: the nightly run runs every night at its time, changes Rouh's own code, what it may spend, and that it can be paused.
- Said once: closed any way, the morning is put away on every device.
- The wait: the run's own page stays one press away (Watch it live); the run's own finish ("Changed: ..., deployed" or "Failed: ...") still comes back to the chat as it does now.
- Nothing in the wait is invented: what it says comes from the run (its state and its latest step).

## Style
Rouh's own: dark only today (`--bg #0a0c10`, `--panel #12161c`, `--text #e7ecf3`, `--dim #8d9aac`, one accent `--accent #5ec2ff`, `--good #57d9a3`, `--bad #ff7a70`), system sans, dialogs are `dialog.one-dialog` with 44 px buttons, as the nightly run's first-night dialog (`app/nightly_first.js`). The prototype carries light tokens too, for the check; Rouh's page itself is dark only.

## Inputs, real counts
- A new Rouh's night asks Tuning's default, 10 genes (4 invisible, 3 shows up by itself, 2 you ask for it, 1 changes how you work). This change makes its first two nights one gene that shows up by itself, so a morning has 1 gene; the morning must still hold 10 (an owner who set Tuning before night 2).
- A gene's card fields: name (a few words), sentence (one sentence), saves (why, a sentence), words (where to find it), kind, state.
- A run's latest step is a line such as "Reading brief.py in rouh", "Editing tools.js in rouh/static/app", "Start the test world", "Running ./land.sh", "Using browser click from playwright", "Searching the web for "openclaw features"". States: starting, working, waiting (asks a question), saving (landing and deploying), done, failed.
- A build takes 10 to 90 minutes.

## Settled words
Night 1, Keep it, Turn it off, Open its page, Take it out (Reject in Mutations), Watch it live, See the run, Building, Going live, Finished, Stopped.
