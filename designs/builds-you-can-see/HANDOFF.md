# Handoff: builds you can see

Built into Rouh on 1 December 2026 (task 197, step 197-23). Two moments of the main screen.

## Journeys and targets
1. What did it build last night? 0 presses, 5 s. Met.
2. Try what it built: 0 presses to read where, 1 to its page. Met.
3. Undo it: 1 press, said on the spot. Met.
4. Is it still building? 0 presses, 3 s, in the chat. Met.
5. It finished, or it stopped: 0 presses. Met.

## Where it lives
- The morning: `rouh/static/app/nightly_first.js` (`showMorning`), from `GET /api/evolution/nightly/morning` (`nightly_feature.morning`), put away with `POST {"seen": <night>}`. It takes the place of the first-night explanation, which becomes its last block on the first morning. For a person's first seven nights only; after that Mutations says it.
- The wait: `rouh/static/app/build_wait.js`, under a chat line whose `tool_end` carried `results: [{run}]` (`_run_started` in `rouh/brain.py`), drawn from the run's `task` messages (`taskRecs`, the `rouh:runs` event from `app/tasks.js`).

## Navigation
None new. Open its page and Take it out go to `/evolution/mutations/gene/<id>`; Open Mutations to `/evolution/mutations`; Watch it live (See the run, Answer on its page) to `/run/<id>`.

## States
As states.md; all eight MUST states handled. The stage strip: Going live when the run is saving or its step names land.sh, a commit, a push or a deploy; Testing when the step names Playwright, a browser, e2e.sh, a test world, a screenshot or a test; Changing when it starts Editing, Writing, Creating, Making or Changing; Reading when it starts Reading, Searching, Looking, Listing, Finding or Thinking; a step that names none leaves the strip where it was. The strip never moves back on this page.

## The data the backend supplies
- Morning: `night`, `genes[]` (`id`, `name`, `kind`, `what` = the gene's sentence, `why` = its `saves`, `find` = its `words` or `moment`, `state`, `on`, `kept`, `address`), `first`, `state` (the nightly row's), `at`, `spend`.
- Wait: the run's `status`, `detail`, `asking`, `created_at`, `finished_at`, as the run list has always carried them.

## Tokens
Rouh's own, dark only on the page today: `--bg #0a0c10`, `--panel #12161c`, `--panel-2 #171c24`, `--line #232a34`, `--text #e7ecf3`, `--dim #8d9aac`, `--accent #5ec2ff`, `--good #57d9a3`, `--bad #ff7a70`. The prototype's light theme, for when Rouh has one: `--bg #f4f6f9`, `--panel #ffffff`, `--panel-2 #f6f8fb`, `--line #d5dbe4`, `--text #10151c`, `--dim #4c5868`, `--accent #0a6fb0`, `--good #157a52`, `--bad #b8322a`.

## Dropped, and why
- "Live" as the finished word: a run that finished may have landed and not be live; the run's own "Changed: ..., deployed" or "NOT live" says which, so the block says Finished.

## Open
See loop-log.md, "Left as quality".
