# Rouh

**The assistant that rewrites its own code.**

A personal assistant for your mail, calendar and tasks, on your own computer or server.
Tell it what you wish it did, like "chase my late invoices", and it sets that up.
When it needs a skill it does not have, it writes that into its own code.

Every change it makes to itself is tested before it goes live, listed for you to see, and can be taken back.
You decide how free it is: on Ask first, anything it sends, shares or runs in your name waits for your yes. Spending past your limit, deleting for good and giving anyone access always wait for you.

Free and open source under the Apache License 2.0 (`LICENSE`, `NOTICE`). Self-hosted, in Docker: your data stays on your machine, and only what a request needs goes to the AI company you choose.

**In one minute:** a Mac app, or `curl -fsSL https://rouh.land/install.sh | sh` on Linux ([install](#install)), or [hosted for you](https://rouh.land/hosted/); not on Windows itself yet.
$0 for Rouh; you bring an Anthropic or OpenAI key, and can add a model of your own (Ollama, LM Studio, vLLM) after setup.
The key is prepaid; answers stop at a limit you set ($20 a day to start), and on a key alone each build stops at $50.
The nightly run that builds new features by itself builds on its own only on a Claude or ChatGPT plan: on an API key alone the scheduled night waits, so it never costs by the token unasked (in every release since 9 December). You can turn it off, or change its time, on its own page.
Docs: [rouh.land/docs](https://rouh.land/docs/).

## What really happened, on our test install (1 December 2026)

**The wish.** Alex typed "I wish you chased my late invoices." Rouh asked one question (where the invoices are kept). Under twenty minutes later there was an Invoices page and a check every morning at 8: two invoices late, $2,490 owed, and a polite chase email drafted for each. Nothing was sent.

![Three frames from the recording: the wish typed in the chat; the Invoices page saying two invoices are late, $2,490.00 owed; the chase email to Northwind Traders, drafted and not sent](docs/images/late-invoices-three-stills.jpg)

That one needed no new code: Rouh set it up with what it already had (a page and a morning job), for $2.76 of AI.

**The code change.** Asked to copy the five OpenClaw features it lacked, Rouh wrote them into its own code in 47 minutes: skills inside chats, webhooks, voice notes, and /help, /status and /stop on Discord, Signal and WhatsApp. Tested, live, listed as a change, and it can be taken back. On its own the next night, it added "Where your work stands" to the morning brief.

![Three frames from the recording: the request "Look at OpenClaw and let's implement the top 5 features it has"; Rouh's list of what it built, five features; a door sensor calling its new webhook, which Rouh notes and never takes orders from](docs/images/openclaw-five-three-stills.jpg)

That change was 23 files, 1,109 lines added and 30 taken out, $13.53 of AI on a key with no Claude or ChatGPT plan.
Alex Morgan is a made-up owner; the install, the builds, the numbers and the costs are real.
[Watch both, with captions, on rouh.land](https://rouh.land/#demo).

## Check it yourself, in two minutes

You do not have to take our word for any of it. Everything below is in this repository.

- **One change, line by line.** On 25 November its owner said a video on a page would not play. Rouh found why, changed 5 files (212 lines added, 10 taken out), proved it in a real browser, and shipped it: commit [`67f47e40`](https://github.com/rouh-land/rouh-core/commit/67f47e40). Its message is the job's own report. [rouh.land/docs/changes](https://rouh.land/docs/changes/) walks through it step by step.
- **Who wrote this code.** `git shortlog -sn` on this repository: 1,029 of its 1,045 commits since 7 November 2026 are by Rouh, the Rouh that makes Rouh's releases, at its owner's asking or by itself at night; 3 are by a person; 13 are release stamps (17 December 2026).
- **What it built at night, with nobody asking.** The commits named "night 52" to "night 76" are its nightly feature run, which picks the work itself from its owner's list of ideas: one commit a night, about eight small features each, each behind its own switch, such as "a key in your message is caught before it is sent" (night 61, [`4e4bf5f3`](https://github.com/rouh-land/rouh-core/commit/4e4bf5f3)). [CHANGELOG.md](CHANGELOG.md) lists every release, written by itself.
- **What it cannot change.** The checks every change must pass live in the protected core, [`guard/`](guard/README.md), a separate signed image the Rouh cannot edit: 15 frozen security checks, such as "somebody else's email can never send, forward or post" and "the browser never presses pay, book or submit by itself".
- **How a change is taken back.** Each change that goes live is an undo point. Meta, Changes can put back any earlier point, and Rouh starts again on it.

## Three plain answers

- **Which computer?** A Mac, or Linux (a small rented server from about $10 a month works, opened from any browser or phone). It runs as a few Docker containers on your own hardware ([deploy/stack/compose.yml](deploy/stack/compose.yml)); or [we host one for you](https://rouh.land/hosted/) on a server of its own, from EUR 88 a month. Windows: not yet; an installer exists but has not been tested on a real Windows computer or signed. A Windows laptop opens a Rouh running elsewhere in its browser.
- **What does it cost?** **A month: about $40, and never more than you choose**: a $20 Claude Pro or ChatGPT Plus plan, and $20 of prepaid credit on a key, which charges nothing more unless you top it up. Rouh itself is $0. Its thinking comes from Anthropic or OpenAI, paid to them: a key for quick answers, prepaid (you buy about $20 of credit and nothing more is charged unless you top it up; a busy first day on our test install cost $7.24), and, recommended, a Claude or ChatGPT plan, on which building new features today uses the plan's allowance rather than your key (Anthropic's and OpenAI's rule today, which can change). Chats, briefs and other answers stop at a daily and monthly limit ($20 a day and $300 a month to start, [rouh/spending_limit.py](rouh/spending_limit.py)); build runs are not in it: on a key alone each build stops at $50 ([one/costcap.py](one/costcap.py)); on our test install they cost $1 to $14 each.
- **Your data, and your clients' data?** It stays on your own computer or server. Only what a request needs goes to the AI company you chose, under your key. rouh.land never sees it. Rouh sends no telemetry, analytics or crash reports anywhere.

Coming from OpenClaw or Hermes? [Bring your setup with you](#coming-from-openclaw-or-hermes).

You talk to it or type; it answers out loud and puts anything worth reading on a screen beside the conversation.

![A card Rouh drew on its canvas: open tasks, three things that need you this week, and a small calendar table](docs/images/rouh-desk.png)

*A card Rouh drew on the canvas, beside the conversation, with made-up data. At a desk the conversation and the canvas sit side by side; on a phone they take turns on the screen.*

## Install

Pick the machine it will run on. Installing is free and needs no account; setup then makes a free rouh.land account by email (a Connected Rouh).
Have an Anthropic or OpenAI API key with credit ready first (see below); getting one takes about ten minutes if you have none.
On Linux, clean servers went from the command below to Rouh's first answer in six to eight minutes, setup typed in by hand; it downloads about 2 GB, so a line slower than about 40 Mbit/s takes longer.

**On a Mac** (Apple silicon or Intel, macOS 14 or newer, 8 GB memory, 40 GB free):
download Rouh for Mac from [rouh.land/start](https://rouh.land/start/), drag it into Applications, open it and press **Set up Rouh**.
It installs what it needs, starts Rouh, and opens it in your browser. It updates itself from then on.

**On Linux** (64-bit, Intel, AMD or ARM; Ubuntu 22.04 or 24.04, Debian 12 or 13 are tested; 4 cores, 8 GB memory and 64 GB disk to run well; SSH is enough):

```bash
curl -fsSL https://rouh.land/install.sh | sh
```

Or read it before it runs: `curl -fsSL https://rouh.land/install.sh -o install.sh && less install.sh && sh install.sh`.

Run it as a normal user with sudo, not as root.
It says what it will install before it changes anything, installs Docker if it is missing, checks Rouh's release against its signature, starts it, and then sets Rouh up right there in the terminal.
The whole guide, with every `rouh` command, updates, backups and reaching it from a phone: [deploy/container/INSTALL-LINUX.md](deploy/container/INSTALL-LINUX.md).

**Windows**: not yet. An installer exists but has not been tested on a real Windows computer or signed. Until then, run Rouh on a Mac, on Linux or [hosted](https://rouh.land/hosted/), and open it from your Windows browser.

### Connected or Independent

Setup asks one question first.

- **Connected Rouh** (recommended): you make a free rouh.land account with your email.
  Your Rouh gets its own address, `https://<its name>.rouh.is`, which works from your phone anywhere, behind any router, with no port opened.
  It can share pages privately and join the Gene Pool (where Rouhs share abilities).
- **Independent Rouh** (coming soon; it cannot be chosen yet): no account anywhere. Your data stays on your machine.
  See the limits below.

Both are free. Until the Independent Rouh opens, setup makes a Connected one.

## What you need, and what it doesn't do yet

Read this before you install. It is the honest list.

**You need:**

- **A paid API key from Anthropic or OpenAI, with credit on it.** That is Rouh's brain, and setup will not finish without one: it checks the key with a real answer.
  A new key with no credit fails. About 20 dollars of credit is a good start; you pay the company directly, and Rouh shows what each use costs.
  Google (Gemini) and xAI (Grok) keys can be added afterwards, as extra models.
- **Strongly recommended: a Claude or ChatGPT plan** for the background work (Rouh's jobs run as Claude Code or Codex).
  Without one every job runs on the API key and costs much more; setup warns you before you skip it.
- **Optional: a model on your own machine.** Rouh can also answer with a model you run yourself: any server that speaks OpenAI's Chat Completions, such as Ollama, LM Studio, vLLM or llama.cpp's server, set under **Models, Providers**, at $0 a call.
  OpenRouter works the same way.
  Background jobs can run on it too, at $0 and with no cloud key: set **Code runs** (or a nightly run) to one of its models under **Models, Each use**, and the job's Claude Code asks your server through Rouh.
  A job on your own model has no web search and reads pictures only if the model does, and a small model on a processor is slow and much weaker with tools than Claude.
  Setup itself still checks one cloud key for the chat's first answers.
- **For voice: an ElevenLabs key.** Rouh hears and speaks through ElevenLabs.
  Without it, Rouh works fully by typing.
- **Your own machine, kept on.** Rouh runs where you installed it, and when that machine is off, Rouh is off. A [hosted Rouh](https://rouh.land/hosted/) is the same Rouh on a rented server of its own, kept on for you, from EUR 88 a month.

**It reaches you through:** its own web page (desk and phone), Telegram, Slack, Discord, Signal, WhatsApp, iMessage (through a Mac, `docs/imessage.md`), a phone number of its own that answers calls and takes messages (Twilio first, being proved; `docs/phone-calls.md`), and email through your Google account (Gmail, plus Calendar, Drive and Contacts).

**It does not do yet:**

- **Windows.** Not yet: an installer exists but has not been tested on a real Windows computer or signed. Mac, Linux and hosted today.
- **Free hosting.** None. You run your own, or pay for a [hosted Rouh](https://rouh.land/hosted/) (from EUR 88 a month); either way you bring your own AI key.

**What an Independent Rouh still reads from rouh.land.**
It has no account and sends nothing about you, but it downloads, like every Rouh, with nothing of yours in the request:

- the model list and prices, once a day (`rouh/modelstandard.py`);
- the starting rules every Rouh gets, once a day (`rouh/ruledefaults.py`);
- the release of what it runs on (the base image and the protected core), when Rouh for Mac or the Linux updater updates.

It never takes a new version of its own code by itself: it looks only when you press **Update** (`rouh/code_update.py`).
The servers it downloads from see its internet address, as any download does.

**An Independent Rouh has no phone address.**
It has no `rouh.is` address, so it opens only on the machine itself or on your home network.
To reach it from elsewhere, set up one of: an SSH tunnel (`rouh open` prints the line), a private network between your devices such as Tailscale or WireGuard, or your own domain (`rouh domain NAME`).
The Linux guide has each one, under "Reaching it from a phone".

Where your data is kept, and exactly what is sent to whom: [PRIVACY.md](PRIVACY.md).
Rouh sends no telemetry, analytics or crash reports anywhere.

## Coming from OpenClaw or Hermes

Bring your setup with you.
Send your Rouh a `.zip` of your `~/.openclaw` or `~/.hermes` folder in the conversation and say "import my OpenClaw setup" (or Hermes), and it brings in the persona, what it knows about you, its memory and its skills.
Ask for a preview first if you want one; it overwrites nothing, skips what it already knows, and every import can be taken back.
Keys are left behind unless you ask for them.
From a terminal it is `python manage.py import_agent` (in the containers, `docker compose exec core python manage.py import_agent`); `rouh/agent_import.py` has the whole map of what goes where, and [rouh.land/coming-from](https://rouh.land/coming-from/) the whole guide.

What is different: OpenClaw and Hermes learn new skills, notes the model reads.
A Rouh changes its own program, screens and connections included: it writes the change, tests it in a test world of its own, ships it, and keeps a way to undo it.

## How it works, in one minute

- **One machine, one owner.** Rouh runs as a few containers (`deploy/stack/compose.yml`): the core (a Django app on PostgreSQL), a worker for background jobs, a key proxy that holds the API keys so jobs never see them, and a browser.
- **The conversation and the canvas.** You talk or type in the conversation; tables, charts, pages and pictures go on the canvas beside it.
- **Jobs.** Anything longer than an answer becomes a job: Claude Code or Codex in a checkout of its own, which reports back when it is done. Work is kept as tasks and steps in your own workspace, a git repository separate from this code.
- **Memory.** Synapse keeps your tasks, files, chats, contacts and the mail and calendar you connect, and finds them by meaning.
- **You decide how free it is.** A new Rouh acts when you ask (Unrestricted) until you choose Ask first in Settings, Behaviour, Permissions; then anything that sends, publishes, shares or runs in your name waits for your yes. Spending past your limit, deleting for good and giving anyone access always wait. It pays for nothing, with one exception you choose: with a payment card in its vault, the nightly build may pay up to $100 a night for a service a new feature needs.
- **It changes itself.** Ask for a new ability and Rouh writes it into its own code as a gene. Every change passes the protected core's checks (`guard/`), which Rouh cannot edit, and every change can be taken back.
- **Models are settings, not code.** Which model answers each use is set on the Models page, from the model standard published on rouh.land.

## Running it from this repository

For working on Rouh itself, not for using it:

```bash
pyenv install 3.12.14        # the Python .python-version names
uv sync
createdb rouh                # PostgreSQL 18 with the vector and pg_trgm extensions
uv run manage.py migrate
uv run manage.py account add alex --generate
export ANTHROPIC_API_KEY=...
uv run python -m uvicorn rouh.server:app --host 127.0.0.1 --port 8021
```

`./run-local.sh` does the same on a laptop.
Every setting is an environment variable, listed with its reasoning in `rouh/config.py`; an installation's own values are in `SETUP.md`.

**If you are an AI coding agent:** read [AGENTS.md](AGENTS.md) before you change anything. It is the standing instruction for every person and agent working here: there are no committed tests, every change is proved by driving the real app in a browser, and `./e2e.sh serve` stands up a throwaway copy of Rouh with a test account and nothing that reaches the network.

## Where to read more

The short version of all of it is [rouh.land/docs](https://rouh.land/docs/), with honest comparisons with [OpenClaw](https://rouh.land/compare/openclaw/) and [Hermes Agent](https://rouh.land/compare/hermes/).

| File | What it is |
|---|---|
| [docs/design-notes.md](docs/design-notes.md) | How every part works and why: the long account that was this README |
| [AGENTS.md](AGENTS.md) | Rules for anyone changing the code, person or agent |
| [PRIVACY.md](PRIVACY.md) | Where data is kept, what leaves, and how long it is kept |
| [SETUP.md](SETUP.md) | Whose Rouh it is: the owner, an installation's settings, a fresh install |
| [deploy/container/INSTALL-LINUX.md](deploy/container/INSTALL-LINUX.md) | Installing and running on Linux |
| [deploy/container/README.md](deploy/container/README.md) | The containers, the base image and updates |
| [guard/README.md](guard/README.md) | The protected core: the key proxy, the checks every change passes, undo |
| [GENES.md](GENES.md) and [EVOLUTION.md](EVOLUTION.md) | Genes (Rouh's abilities) and how Rouh changes itself |
| [GOOGLE.md](GOOGLE.md) | Connecting Google with your own OAuth client |
| [MAIL.md](MAIL.md), [CAPABILITIES.md](CAPABILITIES.md), [DELEGATION.md](DELEGATION.md) | What Rouh may do for people other than its owner |
| [DECISIONS.md](DECISIONS.md) | Everything waiting on your yes, in one model |
| [PROTOCOL.md](PROTOCOL.md), [EVENTS.md](EVENTS.md), [WORK_TREE.md](WORK_TREE.md) | The page's wire protocol, the local event log, the orb's work tree |
| [one/README.md](one/README.md) | The one program, which runs Claude Code and Codex jobs |
| [CONTAINERS.md](CONTAINERS.md) | Every feature, and whether it works in the containers |

## Contributing, conduct and security

- Contributions are welcome: [CONTRIBUTING.md](CONTRIBUTING.md). Every commit is signed off under the Developer Certificate of Origin (`git commit -s`); there is no contributor agreement.
- Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
- Found a security problem? Do not open a public issue: [SECURITY.md](SECURITY.md) says how to report it privately.
- Questions and ideas: [GitHub Discussions](https://github.com/rouh-land/rouh-core/discussions), or hello@rouh.land.

"Rouh" is a trade mark of TwoGears EOOD; the licence covers the code, not the name (`CONTRIBUTING.md`, "The name").
