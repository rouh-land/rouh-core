# Privacy: where a Rouh keeps its data, and what it sends where

The technical account behind the Guide's tip "Where your data lives, and what leaves it" (`rouh/handholding.json`, tip `privacy`, at `/guide/lesson/privacy`).
Petar asked for it on 25 November 2026, before Rouh's public release: "add a tip for privacy - where they data is stored, kept, what is sent where".
Every line below was read from the code that day. When the code changes what it stores or sends, change this file and the tip in the same commit.

Paths are for the container install (`deploy/stack/compose.yml`); a Rouh run straight on a server keeps the same things under `/var/www/rouh/`.

## Where it is kept

| What | Where |
|---|---|
| Chats and messages (`chat`, `message`, the model's transcript `messages`), tasks, projects, decisions, reminders, rules, contacts' rows, connection sign-ins | PostgreSQL, database `rouh`, volume `pgdata` |
| Memory (Synapse Master): every task, workspace file, chat, contact, each dream of the dream journal that is not locked (readable by its owner alone, `rouh/synapse/sleepdreams.py`), and the copies below | the same database, schema `synapse` |
| The therapy memory: what was said about dreams, the therapist's notes, and earlier therapy its owner had moved out of Memory (`rouh/private_memory.py`) | tables `private_section`, `private_item` and `private_mark`, each thing sealed; only the dream journal's lock opens them. Without a lock they are sealed with this Rouh's own key. A talk about a dream that is not locked is also kept with the dream, under this Rouh's own key; one that earlier therapy went into is shown only with the lock open. While the journal is open what is in it is in the core's memory. Whoever controls the whole machine could open it with the journal's spare key. Backups made before something was moved keep the old copy until they rotate out, and the original stays where it came from (a chat, a file, the meeting library) |
| Every request to a model, with what was asked, the answer, the reasoning, tokens, cost | `llm_requests` and `llm_pieces` (`rouh/llmlog.py`), written where the bytes go out |
| Copies from outside services | calendar: the events of every calendar the Google account reads, from 90 days before it was first connected and everything ahead (a Rouh connected before 26 December 2026 keeps the whole history), synced every minute (`rouh/synapse/sources/calsync.py`); Gmail: a whole inbox only when it is switched on (`rouh/synapse/sources/gmailsync.py`, `manage.py synapse_mail add`); every mail Rouh handles from someone else (`mail_cases`); Slack messages the app can see (`rouh/models/slack.py`); meeting summaries and transcripts from the owner's meeting library (`rouh/synapse/sources/meetings.py`). Drive is read live and not copied. |
| The workspace (tasks, steps, pages) | git: working copy `/data/workspace` on `core-data`, main repository on `workspace`; pushed elsewhere only if `ROUH_WORKSPACE_REMOTE` is set |
| Rouh's data folder and logs | `/data/rouh` on `core-data`; `logs/core.log` (10 MB, 5 files), `sent.log` (the full text of every message Rouh sends to someone other than the owner), `google-writes.log`, `contacts-writes.log` (these three are not rotated) |
| Uploaded files and their versions | `/run/one/files` on `one-run` (`rouh/filestore.py`) |
| Runs of Claude Code and Codex | the worker's home, `worker-home`: checkouts, run logs, and the tools' own transcripts (`~/.claude/projects`, `~/.codex/sessions`) |
| Nightly database copies | `backups`, made with `pg_dump` by `guard/bin/rouh-backup` |
| An export from Notion | encrypted in `notion-imports` in the data folder, in no backup, no memory and no chat; when its owner presses for a group or a page to be read, Claude reads those open pages on their own Claude plan, and what it said of each is kept here, encrypted with that page (`rouh/notion_look.py`); until the owner chooses for a group of its pages that it is copied, made into an app, tasks or contacts, or added to memory, and presses Start: those copies are then kept, backed up and read by models like anything else there (`rouh/notion_doing.py`), with marks nobody can read of which pages went in, which outlive the upload so that a later one does not put them in twice (`rouh/notion_marks.py`); the intimate pages, and the original file, sealed to the dream journal's lock (`rouh/notion_import.py`) |
| The browser | no volume; its profile is temporary, and saved logins are sealed rows of `browser_logins` |

**Sealed:** connection secrets, provider keys and browser logins are encrypted with Fernet (`rouh/encryption.py`), with a key made once at `/keys/encryption.key` on `keys`, readable by the `rouh` user alone. **Not sealed one by one:** chats, memory, the copies above, the logs and the nightly dumps (file permissions 0600). Whoever can read this machine's disk can read them, so encrypt the disk.

## What leaves, and to whom

Only to a service the owner set up, on the owner's own account or key (`rouh/service_keys.py`, `rouh/providerkeys.py`).

| Service | What it is sent | Code |
|---|---|---|
| The model provider: Anthropic, OpenAI, Google (Gemini), xAI | each request: the conversation, the system prompt, tool results, and the memory, mail and files picked for it; web search runs as the provider's own server-side tool; each dream of the dream journal once, to Anthropic, for its title and a plan of its picture, and the picture, to be looked at (a locked one too, which its owner is told where they first lock one); to whichever service draws the pictures, OpenAI on the owner's ChatGPT plan unless another is picked, that plan, and the picture with the owner's words when they ask for a change; and a dream the owner chooses to explore with the therapist, to Anthropic only, on the owner's Claude plan, with what was said about it, what Rouh's memory has on what is in it, the other dreams that are not locked, what earlier talks found, and earlier therapy while the journal is open; the place and month of the next trip in Travel, once, for its poster, and the words of a thing added to a packing list there that none of Rouh's own pictures is of, with the name of its group, once, for its picture, both to whichever service draws them, OpenAI on the owner's ChatGPT plan unless another is picked; each dream that is not locked once more, to the model that reads the rest of memory (`synapse_helper`: Claude, ChatGPT or a key, as it is set up), with no word of it kept in Rouh's own log | `rouh/llm.py`, `rouh/brain.py`, `rouh/dream_pictures.py`, `one/codex_draw.py`, `rouh/dream_talk.py`, `rouh/dream_sessions.py`, `rouh/travel_posters.py`, `rouh/travel_things.py` |
| Claude Code and Codex runs | the run's prompt, the files it reads, its tool calls, to Anthropic or OpenAI | `one/` |
| Google (Gmail, Calendar, Drive, Docs, Sheets, Slides, Contacts) | reads and writes through the organisation's own OAuth client; there is no shared Rouh client | `GOOGLE.md`, `rouh/google_api/` |
| Telegram | messages to and from the owner's bot | `rouh/telegram*` |
| Slack | what Rouh posts and reads | `rouh/slack.py` |
| ElevenLabs | speech to be written down, answers to be spoken; a dream said aloud in the dream journal | `rouh/speech.py`, `rouh/web/dream_journal.py` |
| Voyage AI | memory text to be embedded for search by meaning, open dreams included (nothing goes there while the vectors are made on the machine, voyage-4-nano) | `rouh/service_keys.py` (`voyage`) |
| Philips Hue cloud, Dreame and Xiaomi clouds | light and vacuum commands | `rouh/hue.py`, `rouh/dreame.py`, `rouh/dreame_mi.py` |
| Notion | the download link of an export, when the owner pastes it, to fetch the file | `rouh/notion_link.py` |
| iCloud | contacts, synced both ways | `rouh/apple_contacts.py` |
| Apify, YouTube, Reddit | the names and words looked up | `rouh/linkedin.py`, `rouh/service_keys.py` |
| Open-Meteo, OpenStreetMap Nominatim | a location, for the weather and the place's name; the place of a trip in Travel, for its forecast | `rouh/location.py`, `rouh/morning_brief.py`, `rouh/travel_read.py` |
| Brevo | letters sent from Rouh's own address (a shared page, a password reset) | `rouh/mailer.py` |
| Stripe, Cloudflare, GitHub | what the owner asks Rouh to do there, with the owner's token | `rouh/payments.py`, `rouh/cloudflare.py`, `service_keys.py` (`github_runs`, `workspace`) |
| An S3 bucket of the owner's (daily copy off the machine) | the whole Rouh: database, keys, data folder, workspace and own code, encrypted with age to the owner's key or passphrase; 7 daily, 4 weekly and 3 monthly kept unless changed | `rouh/offsite.py` |

The core holds the keys. The worker, the browser and the runs hold none: their only way out is the key proxy, which adds the key on the way out and refuses this machine and private networks (`deploy/stack/compose.yml`, `keyproxy`).

## What reaches Rouh's makers

- **Which version a Connected Rouh runs** (since 21 December 2026). With the signed check-in it makes to rouh.land about every six hours, a Connected Rouh sends three facts: its version, when its code last updated, and whether an update is stuck. No chat, no task name, nothing about use. It is there so Rouh's makers can see how many Rouhs are current, behind or stuck. **It is not anonymous:** the check-in is signed by this Rouh, which is in its owner's rouh.land account. rouh.land keeps only the latest answer, with the Rouh's own record, shown to rouh.land's administrators and to the owner. It is on by default, and said in the setup. The owner switches it off on Your Rouh, under rouh.land; rouh.land then empties what it had at the next check-in, and the relay's claim leaves the version out too. Disconnecting stops it as well; the last answer then stays with the Rouh's record until the account is deleted. An Independent Rouh sends none of it (`rouh/version_report.py`).
- **Why an update of a Connected Rouh failed** (since 30 December 2026). Beside the version, and at once when an update does not go in, it says three facts: the number of the release it tried, which of Rouh's own published changes it stopped at (that change's public id), and the reason, as one word of a fixed list. It is there so Rouh's makers can repair it without its owner having to write. The words of an error, a file, the owner's own code or changes, a chat, a task, a name and anything about use are never sent; what the update wrote down stays on the Rouh and is read there to pick the word. The whole list is in `rouh/update_report.py`; rouh.land drops anything that is not in these forms, and so does the Rouh that makes the releases, which is the only one rouh.land tells. A repair is made in Rouh's shared code and gives nobody access to the Rouh. **It is not anonymous**, as the version is not. The version's switch covers it: off, none of it is sent, and rouh.land empties what it had at the next check-in. Only the latest answer is kept, shown to rouh.land's administrators. A Rouh connected before this tells its owner in a notice and starts three days later. An Independent Rouh sends none of it.
- **The details of a failed update, sent by hand.** Where the makers were not told, and wherever the owner wants to say more, Changes shows what could be sent, every word of it, to change or take out. It goes only when an administrator presses Send, the way Feedback does, with their name and email; an Independent Rouh offers the words to copy instead (`rouh/update_report.py`).
- **What a Connected Rouh runs on, and its owner's apps** (since 24 December 2026). Beside the version, in the same check-in, it says the kind of machine it runs on (Linux, Rouh for Mac or a hosted server) and its system, and for each app its owner paired on Devices (Rouh Mobile, Rouh for Mac, Rouh in Your Browser) the kind, the version, the system and the day it was last used. It is there so that a problem somebody reports can be looked into. Never a device's name or model, a place, an address, anything in an app, a removed device, or a device of anybody else on that Rouh. **It is not anonymous**, as the version is not. rouh.land keeps only the latest answer, shown to rouh.land's administrators and to the owner. It has its own switch on Your Rouh, and is off whenever the version's is; off, rouh.land empties what it had at the next check-in. A Rouh connected before this tells its owner in a notice and starts three days later (`rouh/apps_report.py`).
- **No usage analytics and no crash reporting**, and no telemetry besides the three reports above. None in the Python, its dependencies, the templates or the static scripts. (`WORK_TREE.md`, called `TELEMETRY.md` until 25 November 2026, describes the orb's picture of the work running on this machine; it is drawn in the owner's own page and never leaves.)
- **A Connected Rouh** sends rouh.land its birth (a name and a public key; the private half never leaves) and the owner's email, for the account, and asks rouh.land about every six hours how its keys stand (`rouh/birth.py`, `rouh/templates/rouh/firstrun.html`). It joins the Gene Pool with its name and public key; a gene leaves only after an administrator approves it, as its name, sentence, contract and description with names, addresses and numbers taken out, never its code (`rouh/genepool.py`). For genes it gave or installed it sends banded usage figures daily, never a chat or a person's words (`genepool.py`).
- **Model totals** (counts, errors, cost, response times per model, with an install hash that changes monthly, never a request or an answer) are built, and only sent when `ROUH_MODEL_OUTCOMES_SEND` is on. It is off: today it is a dry run and nothing leaves (`rouh/modeloutcomes.py`, `rouh/config.py`).
- **The relay** gives a Connected Rouh `<name>.rouh.is`. It routes HTTPS by host name and passes it on still encrypted; only the Rouh holds the certificate. It sees the host name, connection metadata and the byte count. The owner closes it at the foot of Your Rouh (`rouh/relay.py`). What the relay's own server logs is not in this repository.
- **Sharing a page with one person** asks rouh.land to vouch for the guest's email; rouh.land never sees the page (`rouh/landshare.py`). Published pages are served by the Rouh itself at `/p/<token>` (`rouh/pages.py`).
- **Downloads every Rouh makes:** the model list and starting rules from rouh.land daily, and, for a Connected Rouh on Ride along, its updates (`release.json` from rouh.land, code from GitHub). They send a User-Agent and nothing of the owner's; the servers see the IP address (`rouh/modelstandard.py`, `rouh/ruledefaults.py`, `rouh/code_update.py`). A Rouh on its own checks for updates only when told.
- `rouh.it` is retired and never called (`rouh/site.py`).

## How long it is kept

Anatomy, Meta, What Rouh keeps and runs (`/anatomy/meta/keeps`, `rouh/lean.py`) sets it; a sweep runs every 23 hours, and lowering a limit deletes only after the owner confirms. A new install (`PRESETS["installed"]`):

| Record | Kept |
|---|---|
| Model calls: their words | 14 days, then blanked |
| Model calls: cost, tokens, time | 400 days |
| Synapse search working and step logs | 14 days |
| Turn records | 30 days |
| Model outcomes, usage events, audit trails | 90 days |
| Old versions of memory items, contacts, pages, files | 90 days, the newest always kept for Undo |
| Old versions of cards | the newest 50 |
| Run logs | 30 days after the run |
| Nightly database copies | the number confirmed there; `ROUH_BACKUP_KEEP` (7) until one is |
| Files in the bin | 30 days (`ROUH_FILES_BIN_DAYS`) |

Kept until deleted: chats ("nothing deletes a chat on a clock"), tasks, the workspace's git history, uploaded files, memory and the copies in it, Slack messages, Claude Code's and Codex's transcripts, and the three unrotated logs above. What a provider keeps of what it was sent is under its own terms.

## Export and delete

- **Export:** `python manage.py export_rouh --out /data/export/rouh.bundle --dump newest` in the core container: one file with the database, both keys, the data folder and the workspace. It opens every saved login, so it is written for its owner alone (`rouh/management/commands/export_rouh.py`). Backups: `rouh-backup now|list|restore` in the backup container.
- **Your data, in plain formats:** You, Your account, Download your data: one zip, made when it is pressed and deleted from the machine once handed over, with every kept chat as Markdown and JSON, every person in Synapse Master as vCards and CSV, every project and task as CSV and JSON with the workspace's text documents, the file store's files as they are, and the account's settings as JSON. Never a password, key, token or saved login, nor a setting whose name says it holds one; never an incognito chat. An administrator's only (`rouh/data_export.py`, task 98, gap G22).
- **Incognito chat:** deleted when it ends, never written to memory; the model log keeps tokens, cost and time without words (`rouh/incognito.py`).
- **Deleting a chat** removes it with everything it owns, its transcript, cards and timelines, and memory's copy (`rouh/owning.py`, `rouh/memory.py`). Its words in `llm_requests` age out with that record (14 days).
- **Deleting a memory item** removes its text, index, links and versions, and a contact from iCloud too; a tombstone keeps the id, source and date (`rouh/synapse/ingest.py`).
- **Locking or deleting a dream** takes it out of memory in the same step: its text, X-ray, summaries, passages, vectors, search words, links and queued work, and whatever used it, with no tombstone. If that fails it is locked all the same, the dream journal says it is still in memory, and it is tried again every minute. Backups made before keep it, sealed with this Rouh's key in the journal's own table and readable in memory's, until they rotate out; the journal says how long that is. Taking the lock off for good puts it back (`rouh/synapse/sleepdreams.py`).
- **Disconnecting Google** revokes the grant at Google and deletes the tokens; copies already in memory stay until deleted (`rouh/google_oauth.py`, `rouh/google_store.py`). Every other connection's page has Disconnect, which deletes its sign-in.
- **Deleting the rouh.land account:** You, Your account, Delete my rouh.land account, on a Connected Rouh. rouh.land is asked first what it holds (the account's email, its Rouhs, passkeys, genes shared) and the sheet says what goes and what stays; one press deletes the account there, and this Rouh becomes Independent, keeping its name, keys and everything on the machine. rouh.land keeps the Rouh's name and key history, which other Rouhs check, and genes already shared; an administrator's account is never deleted this way (`birth.delete_land_account`).
- **Deleting everything:** there is no account deletion command; remove the stack with its volumes. Anything deleted is still in the nightly copies and the copies off the machine until they rotate out.
