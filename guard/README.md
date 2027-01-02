# rouh-guard: a Rouh's protected core

Task 98, step 98-23, built on 24 October 2026.
The small set of safety and repair parts that leave a Rouh's own code, so the Rouh can use them and not edit them, and Rouh's makers can still fix them.
It ships as its own image, `ghcr.io/rouh-land/rouh-guard`, named by digest in the same signed release on rouh.land as the base.

Why: a Rouh's code is its own (`/code`, a git repository each Rouh changes itself and no update touches).
Until this, everything that kept a Rouh safe and repairable lived there too, so a Rouh could rewrite its own safety parts, and no fix of ours could reach them.
Petar's rule since this day: **a gene may change Rouh in any way except the protected core** (GENES.md, "What a gene may change").

## What is here

| Path | What it is |
|---|---|
| `rouh_guard/keyproxy.py` | The key proxy: adds the model keys to the workers' calls on the way out, and the owner's GitHub token while a timed grant is open; reaches the servers a timed grant lists (`deploy/grants/README.md`). It runs on this image itself, never from `/code`. |
| `bin/rouh-check`, `bin/check-base.sh` | The check a new base must pass with a Rouh's own code, in a throwaway container. |
| `frozen/` | The frozen copy of the security checks, which call the Rouh only through its check face (`rouh/checkface.py`), and their runner. |
| `rouh_guard/server.py`, `rouh_guard/daemon.py`, `bin/rouh-guard` | The guard service and its socket (the changes contract). |
| `rouh_guard/changes.py` | The change step: a proposed commit checked, then made the code that runs, with an undo point kept where the Rouh cannot reach it. |
| `rouh_guard/doctor.py` | The doctor: puts `/code` back to the last undo point when Rouh stops answering right after a change. |
| `rouh_guard/geneverify.py` | The signature checks on a shared gene (moved from `rouh/genelab.py`). The guard runs them when the Rouh asks, over the changes contract (`gene {fn, ...}`, `server.GENE_FNS`): it does not re-check a gene on its own, before or after it is installed. A gene installed from the Gene Pool starts an `improve_myself` run whose brief is the other Rouh's text (`rouh/genelab.py`, `install`). |
| `rouh_guard/stackpolicy.py`, `policy/` | The stack check: what a Rouh's own stack file may and may not ask for. `policy/stack-policy.json` is the one allow-list: each release signs this commit's copy of it, and both checks read the release's. A Linux machine runs this file out of the release's guard image (`deploy/container/linux_stack.py`). Rouh for Mac's `StackPolicy.swift` (in `rouh-land/rouh-mac`) is its twin; both are held to `policy/fixtures/`, and Rouh for Mac's build stops while its copy of these files is not the one the live release names (`check_sha256`). No file of the machine may reach a stack: `include`, `extends` and `label_file` are refused in the stack file's text, an `env_file` must be the release's settings file or one of the stack's own folder, and Linux resolves the Rouh's own stack sealed; `policy/fixtures/host_files.py` proves it on real Docker on every push to main. |
| `bin/rouh-core-entrypoint`, `bin/rouh-workers-entrypoint`, `bin/rouh-guard-run` | How the core and the worker start: the core asks the guard first (`verify`), and both run their program under `rouh-guard-run`, which starts it again when the guard puts other code in place. |
| `rouh_guard/deploywait.py`, `bin/rouh-deploy-wait` | No deploy cuts a chat answer: before a restart, wait until Rouh says no answer is in progress (`rouh/answers_now.py` keeps the count), ten minutes at most; `rouh-guard-run` runs it in the containers and `update-all.sh` on a server (below). |
| `rouh_guard/unstuck.py`, `bin/rouh-catch-up` | Unstuck (core 1.2, task 98, gap G20): the owner's press on Meta, Changes when the Rouh's update is stuck behind a change it cannot take. A full copy of the database first (`/guard/unstuck/<time>/before.dump`, the newest three kept), then the core's own copy of `bin/rouh-catch-up --stuck`, built into this image (never the Rouh's copy in `/code`), as one undo point through the change step; how it went is in `status`'s `unstuck`. One that was cut off (the machine went off, this container started again) goes on by itself two minutes after the next start, three times at most (`resume`, core 1.3): nothing of it had run, because only the finished whole is handed to the change step. `rouh-guard unstuck-restore <time>`, with the core stopped, puts the database back as it was before. |
| `rescue/`, `bin/rouh-rescue`, `front/`, `bin/rouh-frpc` | The recovery page, `/recover` on every Rouh (core 1.3, below): a small service beside Rouh's server in the core's container, the door in front of that server, and frp's client told to it first. |
| `rouh_guard/opened.py`, `opencheck.py`, `datafit.py`, `releases.py` | Whether the screen of the code that runs opens in a real browser, what follows when it does not, whether the data fits an older version, and which release is the newest signed one (core 1.3, below). |
| `bin/rouh-propose` | For a run in the worker: hands the commits of its clone of the code to the guard through Rouh, and waits for the answer. |
| `bin/rouh-code-install` | A Rouh's first start: the newest tested Rouh into `/code`, free, with no account (the commit from rouh.land's signed record or the signed release, the code from the public GitHub repository), and the libraries it needs into `/extra`. |
| `bin/rouh-keys`, `bin/rouh-extra-pip`, `bin/rouh-guard-install` | Keys into the keys volume; a library into `/extra`; these files into a volume. |
| `bin/rouh-backup` | The stack's backup part, on PostgreSQL's own image: a copy of the database every night into the backups volume, keeping the number of copies the owner confirmed in Rouh (Anatomy, Meta, What Rouh keeps and runs; ROUH_BACKUP_KEEP until then), and a copy put back (`linux_stack.py restore`). The only part besides those above that mounts these files, read-only (`policy/stack-policy.json`). |

## How a Rouh reaches it

The Rouh's code never imports it. It talks to it through four numbered contracts (`rouh_guard/__init__.py`, `CONTRACTS`):

| Contract | Way | Carries |
|---|---|---|
| keys 1 | HTTP, `http://keyproxy:8080/anthropic/...`, `/openai/...`, `/health` | model calls, with the key added on the way out |
| changes 1 | the socket `/run/guard/guard.sock`, one line of JSON a request and one a reply | `status`, `points`, `propose {commit, why}`, `undo {point}`, `verify {who}`, `gene {fn, ...}`, `unstuck {by}` (1.2), `rescue`, `go_back {by}`, `update_now {by}`, `look`, `open_check`, `open_check_session` (1.3) |
| check 1 | the last line a check prints, `ROUH-CHECK {json}` | passed, failed with reasons, known gaps |
| checkface 1 | `rouh/checkface.py` in the Rouh's code | the few calls the frozen security checks make |

Within one number the core only adds; an old number is kept for at least a year.
A gene that needs a newer core says `"needs_guard": ">=1.1"` in its manifest; the change step makes it wait until that core arrives.

## Where it sits in the stack

`deploy/stack/compose.yml` (the Rouh's own stack file; `/code/deploy/stack/` in a running Rouh):

- `guard-init` copies `/opt/rouh-guard` of this image into the `guard-bin` volume on every start; the guard, the core, the worker and the code install mount it read-only.
- `guard` runs `rouh-guard serve` on the base image, with `/code` read-write, its own `guard-state` volume (undo points and their history), `guard-run` (the socket, mounted only by the core) and `guard-signal` (what the start scripts read, read-only to the core and the worker).
- `keyproxy` runs this image. It mounts the keys, read-only, and nothing of the Rouh's.
- `checkdb` is a throwaway PostgreSQL in memory, on a network shared only with the guard, for checking a proposed change.

No container has the Docker socket, so nothing inside the machine can change which containers run: only Rouh for Mac, or `linux_stack.py` on a Linux machine, applies a stack file, after its check.

## Building it

```bash
docker buildx build -f guard/Dockerfile -t rouh-guard .
guard/bin/check-base.sh --base rouh-base:1.0.2 --guard rouh-guard --code-dir .
```

`.github/workflows/base.yml` builds it with each base level, for Intel and Arm, and the signed release names it by digest.

## A change, from start to finish

1. A run in the worker clones `/code`, changes it, commits, and runs `rouh-propose "what it is"`. Or the Rouh commits in `/code` itself.
2. Rouh (`rouh/codechanges.py`) reads the commits into `/code` and asks the guard to `propose` them. A main moved without the guard is proposed by the core's start (`verify`).
3. The guard checks the commit in a folder of its own, as a user that can write nothing of its own (`checks.py`): the frozen security checks, then the Rouh's own, against `checkdb`. About 30 seconds.
4. Passed: an undo point is kept in `/guard/history.git`, `/code`'s main moves to it, and the core (and the worker, when the one program changed) start again on it. Failed: nothing runs, and a commit already on main is kept on a branch `refused/<time>`.
5. The person sees each in Meta, Changes, with Put back on every earlier point, and a notice.
6. If Rouh then stops answering for fifteen minutes (within half an hour of the change), the doctor puts the code back to the point before and says so once (`ROUH_GUARD_DOCTOR_PATIENCE`, 900 seconds; five until 11 November 2026, when Petar found it too low because some operations take longer).
   The fifteen minutes count from when the core really started on the change, as its start asks `verify`, never from a core still busy with the code before: a start still migrating for other code has not run this one.
   The start's migrations run under `rouh-guard-run --step`, so a migration that takes too long is stopped when the doctor puts other code back, and the container starts again on that code (11 November 2026: undo point 174's migration ran for fourteen minutes, nothing stopped it, and the doctor blamed 173 too, which had never started).

Proven on 24 October 2026 in this server's Docker, with every step driven in a real browser (task 98, step 98-23).

## The Creator Rouh's push (task 161)

Every Rouh instance stops at "restart": a checked change is live as an undo point and goes nowhere
else. The Creator Rouh, Petar's own, where Rouh's code is made, sets one more setting in its
settings file, `ROUH_GUARD_UPSTREAM=git@github.com:rouh-land/rouh-core.git`, and makes the key once:

    docker compose exec guard python -I /opt/rouh-guard/bin/rouh-guard upstream-key

which prints only the public half; it goes on rouh-core as a deploy key with write access
(GitHub's API, `repos/rouh-land/rouh-core/keys`), so it can write to that one repository and no
other. The private half stays in the guard's own volume, which nothing else mounts.

From then on (`rouh_guard/upstream.py`) the guard pushes a change to rouh-core's main only after
its checks passed, its undo point was saved and Rouh answered on it for
`ROUH_GUARD_UPSTREAM_SETTLE` seconds without the doctor putting it back; never forced. It fetches
rouh-core into /code as `refs/upstream/...` every `ROUH_GUARD_UPSTREAM_EVERY` seconds, so a run's
landing fits its work onto rouh-core's main with land.sh's own steps (`bin/rouh-land`), and a main
that moved on elsewhere runs here only once it passed here. The 00:40 base level is pushed as
`base-patch/<level>` by `push_branch`, only when it changes `deploy/container/base/` alone and its
checks pass. It reaches GitHub through the key proxy (`rouh-connect`, ssh.github.com:443, GitHub's
host key pinned). Turning it off: remove the setting and delete the deploy key.

## No deploy cuts a chat answer (3 November 2026)

Petar, 3 November 2026: "don't group a couple, but lets wait if a chat answer is in progress. make sure it doesn't cut a chat answer. so restart only if a chat answer is not in progress."
Every restart a deploy makes waits first (`rouh_guard/deploywait.py`): in the containers `rouh-guard-run`, when the guard moves a restart number - a change landed by a run or a nightly job, `deploy_myself`'s change, an undo, the doctor - and on a server `update-all.sh`, which `land.sh` and `deploy_myself` run.
Deploys are not grouped: each waits only for the answers in progress when it comes.

- Rouh counts every answer from the moment its turn starts until its answer and its speaking are over (`rouh/answers_now.py`): General, task chats, forks, mail cases, Telegram, Slack and scheduled turns all start through `runtime.Turns.start`. An entry is taken off by its tasks' own done callbacks, and one that has sent nothing for five minutes (`ROUH_ANSWER_EXPIRE`) is not counted, so a crashed turn cannot hold a deploy.
- The waiter writes `ask.json` in Rouh's data folder, `deploy-wait/`; Rouh writes `state.json` there every second. With nothing in progress Rouh says ready at once. With answers in progress new turns still start for 20 seconds (`ROUH_DEPLOY_GRACE`), then are held back - kept, not refused: what the person typed or said on a screen is also written to `held.json` and answered by the next Rouh, in the same chat and as them; Telegram is not read while held, so its messages wait at Telegram - the last answers finish, and Rouh says ready.
- At ten minutes (`ROUH_DEPLOY_WAIT_CAP`) the deploy goes anyway and names each answer it cut in `cut.json`; the next Rouh writes under it that an update cut it and after how long.
- Every wait is a line of `deploy-wait/waits.log`: who, how long, for which answers, how it ended (`idle`, `ready`, `cap`, `no-app`).
- The worker's program waits too, watching the same count, which the core also writes beside the runs (`/run/one/deploy-wait/state.json`); it may not ask the core to hold anything.
- A Rouh that keeps no count (not running, not answering, or from before this) is not waited for.

Checked in the containers by `core.deploy-waits-for-answers` (CONTAINERS.md). Not yet waiting: a whole-stack update by `deploy/container/linux_stack.py update`, which replaces the images.

## The recovery page (core 1.3, 26 December 2026)

Petar, 26 December 2026: "Even if the screen is completely broken, there should always be a way to get into a Rouh and fix it, without touching the machine."
An update stopped partway had left a Rouh that answered every health check while its screen was drawn and nothing on it answered a press.

`/recover` on a Rouh's own address is drawn by `rescue/page.py` and served by `rescue/service.py`, from this image, so no change of the Rouh's own code reaches it.
It is plain HTML with its own style and script inside, works with scripts off, and asks for no file of Rouh's.

- **How it is there when Rouh is not.** The service runs in the core's container from the first line of the start script (`bin/rouh-core-entrypoint`). While Rouh's server is not on port 8021 the service is: every other address then shows the evolving screen, below. When the server starts, `front/sitecustomize.py` (loaded by Python itself, before any of the Rouh's code) takes the port over from it and hands every request for `/recover` to the service, before the Rouh's code sees it.
- **Through the relay too.** While Rouh's own tunnel is not there the service opens it with the settings Rouh last had; `bin/rouh-frpc` ends that one before Rouh's begins.
- **A server that hangs** holds the port and answers nothing. The service asks it every ten seconds, and after three minutes without an answer starts Rouh again.
- **Who gets in: the owner, nobody else.** By the code Rouh emails, the password, or a sign-in this browser already has. There is no other key: not the makers', not the machine's, not a link. Every press is a form with a token of that sign-in, from this address only. While the database does not answer, a browser that was signed in before still gets in (`people.py` keeps hashes, never the sign-in itself).
- **What it offers.** Go back to the last version whose screen opened, update to the newest signed release, start again, and a problem report, shown before it goes. None erases data.

- **Two versions of one release are told apart by what the newer has more**, in the changes' own titles, with the time the older one stopped running (core 1.3.1, 27 December 2026). A change without a title is counted, never quoted. When no newer release is out the page says that it is on the newest, or that this is not known because rouh.land did not answer.
- **In Rouh's phone app** the page is shown with no browser round it, when a link to it is pressed inside a chat. It keeps clear of the clock and the home bar itself, and every step has "Back to Rouh". A phone's own sign-in is not enough here: only Rouh knows whether that phone was taken off.
- **Update there works on a phone, and does not wait for the Rouh's once-a-day update.** The page says since when it goes and that it can be closed. The newest release is asked for again every two minutes while somebody has the page open.

## The evolving screen (core 1.4, 31 December 2026)

‹owner›, 31 December 2026, who had opened the app in the middle of an update: "I refreshed the app and got a screen telling me I can't connect. This is very wrong. If it is evolving, it should tell me so clearly, calmly to wait, it should automatically redirect me when done, with manual retry just in case and recovery link and settings just as a backup."

Every address but `/recover` shows it while Rouh is away (`page.evolving`), and goes on to what was asked for once Rouh answers.

- **Evolving, starting, or not running** are told apart by the mark Rouh leaves as it stops on purpose (`stopped-on-purpose.json`), kept here because Rouh's next start takes it away. After five minutes the screen stops being calm and leads to the recovery page; after thirty seconds with no answer from anything it says so.
- **What is changing**, and the chat each change is from, comes first, with no paragraph round it. The browser's own memory says it (`rouh/evolving.py` told the page as it went), or this service does: Rouh leaves the same words in `evolving.json` in its data folder as it stops, and they are read for twenty minutes, after a stop on purpose, and only for the owner's own signed-in browser. A visitor is told nothing of it.
- **The picture** is Rouh's 3D orb with one new yellow tentacle: `rescue/orb/orb.js`, drawn with the release's own `three.module.min.js` and `orb-branching.json`, of which the image keeps a copy. They are the only files this service serves, from `/recover/orb/`. Without scripts or 3D it is `still.svg`, which `designs/evolving/still.mjs` makes.
- **In Rouh's phone app**, its first question (`POST /api/mobile/session`) is answered with this screen's own address, so the app opens it instead of saying that Rouh cannot be reached. It signs nobody in.
- **Nobody waits for the gap.** A Rouh that lets go of its port while it finishes is answered for from that moment, and after a stop on purpose the address is kept open a second after Rouh's own tunnel ends.

**When the updater itself is broken**, three ways round it are not the Rouh's own code: Update on the recovery page runs this image's own `rouh-catch-up`; the update step (core 1.1.1) keeps `rouh/code_evolution.py` at the release's; and this image comes from a signed base level, which the machine's updater installs apart from the Rouh's code.

## A change counts once its screen opened (core 1.3)

When a new undo point runs and its server answers, `opened.py` has a real browser (`opencheck.py`, as a user that can write nothing) open the screen on a phone's size and a computer's and press something, then up to two pages of the menu.
It comes in on a sign-in of fifteen minutes the core makes when asked and ends after, and it writes nothing: every request that would is stopped inside the browser.
Rouh says that it updated itself only after that.

Three looks that fail in a row, and in this order:

1. files of this version that are missing or changed are put right by starting again;
2. Rouh goes back by itself to the last version whose screen opened, when the data fits it, once, and says so;
   the release it left is not taken again by itself (`screen_hold`, `rouh/code_update.py`), only the next one or the owner's own press;
3. else it asks for a newer signed release every ten minutes, whatever its own hours for updates are, and takes it by itself (`unstuck.py`, with a copy of the database first).

A look that could not be made at all is no reason for anything. `ROUH_GUARD_OPEN=0` in the installation's settings turns the looks off.

**A change is put in place whole or not at all.** Nothing starts with less than 300 MB free on the disk (`ROUH_GUARD_ROOM_MB`), and that is said. When the files cannot all be written, the version before is put back at once (`Changes._put`); when the machine goes off in the middle, the next start does it (`_finish_move`). An undo point's number that no record names, and git's own lock files, are leftovers of the same moment: the next change replaces and clears them (`_keep`, `_unlock`). `updates.cut-off` in the stack test ends everything at each of those moments.

## Going back never costs data (core 1.3)

Before anything goes back, by itself, by the doctor or by a press on `/recover`, `datafit.py` compares the database as it is with what the older version's own migrations make, built empty on the throwaway database.
A table, a column or a kind of value the older version needs and does not find means that going back is not safe: it is not done, and the reason is said.
What only the newer version has stays where it is; a new column that would refuse the older version's rows is given a default. Nothing is dropped, and nothing is restored over what is there.

## What is still out of reach

The recovery page is a part of the running stack. With the computer off or asleep, without internet, with Docker stopped, or with the core's container unable to start at all (a full disk, a base image that is gone), nothing on the Rouh's address answers.
Through rouh.is the person then sees the relay's own page, "No Rouh here", or it is not switched on right now; at the computer, Rouh for Mac's or Docker's own controls start it.

## Taking a released master change (task 140, step 140-19)

Changes contract 1 adds `features.master_changes`, `features.database_rehearsal`, `database_inventory` (schema names and types, plus applied migration names; no row data), and an optional `update` field on `propose`.
Older clients keep their existing proposal behaviour; the new updater refuses to use an older core that would ignore its proof.
`updatecheck.py` runs the adapting job's proof as the isolated check user, on the old and new trees for security changes.
A before failure must be an explicit vulnerability with named assertions, and the same assertions must pass afterwards; a crashed test is not proof.

The protected database gate has a migration connection on the database network, apart from the check database.
Its credentials never reach the worker or ordinary checks.
The materialised old and new code and the proof program are root-owned and read-only; check users can write only their scratch data, so a leftover check cannot rewrite code that later receives a live connection.
The base includes the line's PostgreSQL server and backup tools in `/opt/pg`, with private libraries so they do not replace the base's other libraries.
`database_update.py` makes a new full backup, restores it into a private disk-backed PostgreSQL instance (`rehearsal.py`), rehearses the adapted atomic migration, compares counts and existing values table by table (including declared renames), and runs the change's proof and the Rouh's own self-checks against the copy.
The earlier code must also pass its own checks against the migrated copy; otherwise the job must replan as expand and contract before any live application.
Only afterwards does `rouh-update-database` lock writers, hold a full backup of that exact snapshot, and migrate the real schema and check preservation in one transaction; it reads back committed counts afterwards too. Original values are compared under the migration’s writer locks; a later session refresh or memory edit is recorded as live activity rather than falsely reported as migration data loss.
The real helper starts with unusable credentials and database access denied during Django startup; a readiness handshake grants its live connection only after startup completes without such access or extra threads.
After application, another full backup is restored into a second private instance and the change proof and self-checks run again.
Each rehearsal has its own PostgreSQL role, socket and data directory, with no TCP listener, and is removed with its WAL afterwards. Disk space is checked against the real database size.
A failed rehearsal leaves the real database alone; a failed transaction rolls back. An interrupted final verification records an uncertain application outcome, never a known rollback.
Each attempt keeps its backup, counts, result and reverse/restore instructions under `/guard/database-updates/`, beside the protected undo history.
The migration's model must be frontier even when its files could otherwise have been copied exactly.

## Core 1.1: exact copies, and the update step brought up to date (17 November 2026)

A Rouh on core 1.0.0 stopped taking released changes: one change vendored three.js (700 KB on one line), its own update step could only hand such a file to a model as cut-off text, and the 35 changes after it waited behind it, because nearly every change also touches `rouh/genes/owners.json`.
The fixed update step (`rouh/code_evolution.py`, which copies each released file exactly by git and makes only real dependants wait) is itself a released change, and would have waited behind the same one.
So core 1.1.0 adds two things, and contract 1 only grows:

- **Exact copies, checked by the core** (`updatecheck.exact`, `features.exact_copies`). A proposal's `update` evidence may name `exact: {path: blob}` and `merged: [...]`; the Rouh fetches the release commit into /code as `refs/rouh/update/master`, and the core refuses the change unless each named file's blob in the proposed commit is the release's, hash for hash. A change that is nothing but such copies, of files this Rouh had exactly as the change found them, is the released change itself: it needs no adapting job's proof, unless it changes the database.
- **The update step brought up to date by the core itself** (`updatestep.py`, `features.update_step`, op `update_step`). A couple of minutes after the core starts, and every six hours until it is done, the core looks whether the Rouh's `rouh/code_evolution.py` says `EXACT_COPIES = 1`. If not, and the newest release's (rouh.land's `release.json`, its code fetched from shared main on GitHub) does, it copies exactly the files that release names as `UPDATE_STEP` over the Rouh's own, blob for blob, through the ordinary change step: the checks, an undo point the person can put back, the core started again. A file the Rouh changed itself (not a version shared main ever had) is left alone and the core says so in its status. Nothing else of the Rouh's code is touched; the Creator Rouh, which makes the releases, does not do it; `ROUH_GUARD_UPDATE_STEP=0` turns it off.

So a Rouh stuck on core 1.0.0 needs nothing but the signed release that carries core 1.1.0 (Rouh for Mac applies it by itself; on Linux `linux_stack.py update`) and a release of the code made after this change: the core then copies the update step, and the Rouh's next update (riding along, or one press of Update to the newest Rouh) takes the waiting changes.
Proven on 17 November 2026 with real git and this core in a process of its own: a Rouh installed at 7a226c58 with a gene of its own was stuck exactly as described on core 1.0.0 (three.js waiting, 36 behind it); on core 1.1.0 the update step came in as an undo point and all 42 changes went in, three.js byte for byte (sha256 `08fd7545d13d...`), and the orb loaded it from the Rouh's own server in Chromium.

## Core 1.1.1: the update step kept at the release's (19 November 2026)

On Rouhs on core 1.1.0, 85 changes waited behind one: 125a033e, a mended stack test, which the update step read as an urgent security and database change because its message names the check `updates.security-database-frontier` and a test file holds a made-up `CREATE TABLE`.
No model can prove a hole that change never closed, so the core refused it every half hour, and everything touching `rouh/tools.py` or a name it adds waited behind it.
The fix is in the update step (`rouh/code_evolution.py`, classification 4), and it was itself a released change behind the same one.
Core 1.0 and 1.1.0 brought the update step up to date only when it lacked `EXACT_COPIES = 1`; core 1.1.1 brings it to the release's whenever it is behind (`features.update_step` 2), under the same rule: only files this Rouh never changed itself, blob for blob, through the change step's checks and an undo point.
No proof is skipped: a change that really touches security or the database still needs the same proofs and rehearsal.



## Core 1.3.2: a version from an urgent release is no edit of the Rouh's own (30 December 2026)

An urgent release (`rouh/urgent_release.py`) is tied to shared main by a merge that changes no file, and git's log leaves that side out by itself.
A Rouh with the update step of one would then read as having changed its own, and be left behind; `updatestep.py` now reads every side (`--full-history`).

## Core 1.3.3: what is sent to Rouh while it is away is never "too much" (31 December 2026)

While Rouh starts again the recovery page's service answers on its address, and it refused every request over 64 kB with 413, "Too much was sent."
A 421 kB photo for a chat, sent during an update, came back 413 on the owner's iPad.
Only the recovery page's own forms are held to 64 kB now; anything else is read off the line, kept nowhere, and answered 503 with `Retry-After`, like every other request while Rouh is away.
The page sends the file again by itself once Rouh is back, whichever core answers (`sendUp` in `rouh/static/app/helpers.js`).

## Core 1.4.1: what base 1.0.33 left out (31 December 2026)

Base 1.0.33 (core 1.4.0) was published on 31 December 2026, 19:52 Sofia time, with the evolving screen and the recovery fix for photos alone, which is what the owner had said yes to.
The update step's and the catch-up's reading of urgent releases (written as 1.3.2) and the key proxy's higher limit on open files are in main, and reach a Rouh with the next level after it.

## Core 1.4.2: the evolving screen says what is coming, and from which chat (31 December 2026)

‹owner›, 31 December 2026: "I am not supposed to get a block of text with useless info. The main things are the things I had before- what feature is coming up and from which plan."
The screen's paragraphs are gone: under the headline are the changes, each with its chat, by icon and name, and its task, and then one short line.
A browser that slept while Rouh went is told them too (`evolving.json`, above), on the screen and in the answer to `/healthz`, once its own session says it is the owner's.

## Core 1.4.3: a Rouh whose updater went quiet (2 January 2027)

‹owner›: "we need to resolve this for all kinds of situations and future scenarios, not just today's problem."
A Rouh takes releases and unsticks itself with its own code, and the update step (core 1.1.1) replaces only two files of it, so an updater broken anywhere else would have stood still for good, saying nothing.
Rouh now says every half hour how it takes releases (`riding`), and the look at the newest release, every six hours while it is on, counts how often a newer one was there and was not taken.
After eight (`OVERDUE`, two days of being on; a computer that sleeps counts nothing) the newest comes in by Unstuck, with its copy of the database, its checks and its undo point, each release once.
An owner who presses for each release, or goes their own way, is left alone.
Proved by `tests/updates/broken_updater.py`, in Tests on main.
