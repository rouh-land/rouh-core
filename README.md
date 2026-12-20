# Rouh

**A personal assistant that rewrites its own code, every night, around the one person it lives with.**

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

[Website](https://rouh.land) · [Docs](https://rouh.land/docs/) · [Demo video](https://rouh.land/#demo) · [Hosted](https://rouh.land/hosted/) · [Discussions](https://github.com/rouh-land/rouh-core/discussions)

[![Watch the demo: a wish typed in the chat becomes a working feature](docs/images/rouh-demo-video.jpg)](https://rouh.land/#demo)

Rouh is a personal assistant that runs on your own Mac or server and handles your mail, calendar, meetings and tasks. What makes it different is that **it is allowed to change its own code.** Ask it for something it can't do and it writes the feature, tests it, ships it and keeps an undo. Leave it alone and it does the same at night: it looks at how you work, picks a few things that would help, builds them and has them waiting in the morning.

No two Rouhs stay the same. Each one grows into the shape of its person.

Rouh is experimental and still rough in places.

## Why this exists

> One morning I woke up to a feature I never asked for. My assistant had noticed the invoices piling up in my mail and built a page: pick a month, get every invoice extracted, a spreadsheet of them, all zipped for my accountants. It just decided I needed it, and built it.

I use Claude every day, and Claude Code for building. They're great, but in the chat apps I sit in the passenger seat: I get the features their makers ship, when they ship them. Claude Code and Codex can build almost anything, but they are tools for building, not an assistant that lives with me.

So I put the two together. I gave my assistant a real memory of my work, and the ability to start Claude Code and Codex sessions on its own, test what they built in a browser, and deploy it. Then I gave it one more permission, to change itself freely, and it stopped being a fixed program.

In its first 75 nights it built 387 small features. I turned off 17 of them, each with a sentence saying why, and Rouh reads those sentences before it picks the next night's work. At four new features a night I can't approve them all any more, so everything goes live by default and I say when I don't want something. Rouh also wrote 1,029 of the 1,045 commits in this repository, so the repository is part of the proof.

It became more complex than I wished, and more powerful than anything I have found to use instead. I don't think I'll go back to static software that waits on releases.

— Petar Petrov, author of Rouh. The longer story: [Three months of letting my assistant rewrite its own code](https://petar.blog/2026/12/20/three-months-of-letting-my-assistant-rewrite-its-own-code/) and [Continuous co-evolution](https://petar.blog/2026/11/13/continuous-co-evolution/).

## What it does that other assistants don't

- **It builds what it doesn't have.** A wish in plain words becomes working code, run as a background job in Claude Code or Codex, proved in a real browser, then shipped. Point it at another assistant and say "build that", and it will.
- **It grows at night, by itself.** Each night it keeps a list of ideas, researches more, chooses a few and builds them. Each one is a **gene**: a feature with its own switch. New genes go live by default and are introduced to you the next day.
- **You steer it in your own words.** "I see a button here, kill that gene" turns one off, and the reason shapes what it builds next. Every change it made to itself is listed and can be taken back.
- **It remembers your whole working life.** Its memory, Synapse, takes in all your mail, chats, tasks, files, calendar and meeting transcripts, finds things by meaning without being told to remember, and knows when a later decision replaced an earlier one. It is built to hold more than 100,000 items, and it measures and improves its own search every night.
- **It works for you, not just with you.** Before a client meeting it can read the other side's people, your past transcripts and mail, and hand you how to steer the conversation and what outcome to aim for.
- **It can't break its own safety rails.** A protected core, signed and outside Rouh's reach, checks every change against frozen rules before it goes live.

## Features

<table>
<tr>
<td width="33%" valign="top">
<h3>🧬 Grows by itself</h3>
<ul><li>Writes, tests and ships new code for itself</li><li>Builds new features every night, as <b>genes</b></li><li>Turn off a gene in your own words; it learns why</li><li>Every change listed, with one-press undo</li><li>Puts itself back if a change breaks it</li><li>Imports an OpenClaw or Hermes setup</li></ul>
</td>
<td width="33%" valign="top">
<h3>🧪 Builds like a software team</h3>
<ul><li>Every job gets its own copy of the code</li><li>A throwaway test copy of the app, with its own database</li><li>Proved in a real browser at desk and phone sizes</li><li>Made-up testers with their own personas try each change before it ships</li><li>A design standard every screen and page is built to</li><li>Deploys with undo points; broken versions roll back</li></ul>
</td>
<td width="33%" valign="top">
<h3>🧠 Memory (Synapse)</h3>
<ul><li>Mail, calendar, files, chats, contacts, tasks and meetings in one memory</li><li>Finds things by meaning, without “remember this”</li><li>Knows when a newer decision replaced an older one</li><li>Silos keep work and personal apart</li><li>Measures and improves its own search every night</li></ul>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<h3>📬 Mail, calendar & docs</h3>
<ul><li>Gmail: read, send, reply in thread, label, archive</li><li>Every calendar you can see; blocks focus and away time</li><li>Drive, Docs, Sheets and Slides: edit and comment</li><li>Contacts, synced with Apple contacts</li><li>Meeting library with transcripts and decisions</li><li>Slack and Microsoft Teams; promises become reminders</li></ul>
</td>
<td width="33%" valign="top">
<h3>🗂️ Tasks & pages</h3>
<ul><li>Every piece of work is a numbered task with steps</li><li>Results come back as rich HTML pages and visual explainers</li><li>Ask AI on any page: select text, ask, it edits</li><li>Side chats: fork any conversation and keep both</li><li>Active: everything open and running, in one list</li><li>Find, jump to a day, and every file, in each chat</li></ul>
</td>
<td width="33%" valign="top">
<h3>🔎 Research</h3>
<ul><li>Research comes back as a task with a page, not a chat reply</li><li>LinkedIn: people and companies before you meet them</li><li>YouTube: search and read transcripts</li><li>Reddit and the web, with every source cited</li><li>Meeting prep: who they are, what was said, how to steer it</li></ul>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<h3>💬 Talk to it anywhere</h3>
<ul><li>Web from anywhere, at its own rouh.is address</li><li>Voice: press once and talk (ElevenLabs)</li><li>Telegram, WhatsApp, Signal, Discord, Slack</li><li>iMessage, through a Mac</li><li>Its own email address for trusted contacts</li><li>Phone calls (trial)</li></ul>
</td>
<td width="33%" valign="top">
<h3>💻 Your devices</h3>
<ul><li>Rouh for Mac: your folders, and your apps with Touch ID before anything final</li><li>iPhone app (in testing): photos, location, reminders on your grant</li><li>Chrome extension: acts in your logged-in browser</li><li>A live browser you can watch and take over</li></ul>
</td>
<td width="33%" valign="top">
<h3>🛠️ Does the work</h3>
<ul><li>Background jobs in Claude Code or Codex, several at once</li><li>Pages, charts and decks; PDF and Google Docs export</li><li>Pictures and video clips</li><li>Sets up a server and builds, hosts and manages apps on it</li><li>Buys what you asked for, from a card vault with caps</li></ul>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<h3>⏰ Works on its own</h3>
<ul><li>Morning brief</li><li>Clockwork: reminders and timed jobs</li><li>Heartbeat: notices what needs you, unasked</li><li>Goals for what's next, projects for the long run</li><li>Quests carried forward for days</li><li>Webhooks, and watching mail and Slack for promises</li></ul>
</td>
<td width="33%" valign="top">
<h3>💭 Thoughts & boxes</h3>
<ul><li>Thoughts: jot one line; it researches it, thinks it through and makes it a page</li><li>A journal of thoughts, searchable by words and topics</li><li>Boxes: passwords and keys Rouh itself can never read</li><li>Opened for a job only when you name the box</li><li>Rules and notes it keeps when you say so</li></ul>
</td>
<td width="33%" valign="top">
<h3>🧭 Getting started</h3>
<ul><li>A Guide with a lesson for every feature</li><li>Ideas: things to ask for, to get you going</li><li>Genes it offers at the right moment, so you learn what it can do</li><li>Suggested replies to press instead of typing</li><li>Demo mode blurs your content so you can show Rouh safely</li></ul>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<h3>🤖 Any model</h3>
<ul><li>Anthropic, OpenAI, Google, xAI, OpenRouter</li><li>Local: Ollama, LM Studio, vLLM, llama.cpp</li><li>Pick the model for each use, no code</li><li>Claude or ChatGPT plan for jobs; switches when one runs out</li><li>Blind side-by-side model comparisons</li></ul>
</td>
<td width="33%" valign="top">
<h3>🛡️ Safety & control</h3>
<ul><li><i>Ask first</i> or <i>Unrestricted</i>, your choice</li><li>Protected core with 15 frozen checks Rouh can’t edit</li><li>Security rules enforced in code, not prompts</li><li>Jobs never see your keys (key proxy)</li><li>Spending limits per day, month, build and card</li><li>“What Rouh did”: every action, with undo</li></ul>
</td>
<td width="33%" valign="top">
<h3>👥 People & other Rouhs</h3>
<ul><li>Trusted contacts get limited, expiring access</li><li>Live spaces: up to 5 Rouhs on one task at once</li><li>Rouh Link: signed messages between Rouhs</li><li>Books meetings by sharing only free and busy</li><li>Its own identity: address, numbers, web address</li></ul>
</td>
</tr>
<tr>
<td width="33%" valign="top">
<h3>🔌 Connections & skills</h3>
<ul><li>MCP servers: GitHub, Notion, Linear and more</li><li>Cloudflare, GitHub, Spotify, iCloud Contacts</li><li>Skills from OpenClaw's ClawHub and the Hermes Skills Hub, checked first</li><li>Skills from agentskills.io</li><li>Gene Pool: Rouhs share ideas, not code</li></ul>
</td>
<td width="33%" valign="top">
<h3>🏠 Home & hardware</h3>
<ul><li>Philips Hue lights</li><li>Robot vacuum</li><li>A robot with camera, mic, speaker and a head</li><li>A wall projector, run by a Raspberry Pi</li><li>Alexa skill</li></ul>
</td>
<td width="33%" valign="top">
<h3>🎬 Music & watching</h3>
<ul><li>Spotify on any speaker, by voice</li><li>A watch list of films and shows, with posters</li><li>Seasons and episodes ticked off, with an Up next list</li><li>Your own ratings, notes, and who recommended it</li></ul>
</td>
</tr>
</table>

> ### ✨ Your feature not here? Rouh will build it for you.
> This is only your starting point.

How it stands next to OpenClaw, Hermes, Claude, ChatGPT and 7 more, feature by feature: [rouh.land/compare](https://rouh.land/compare/).

## Quick start

**Linux** (Ubuntu 22.04/24.04, Debian 12/13; run as a normal user with sudo):

```bash
curl -fsSL https://rouh.land/install.sh | sh
```

**Mac:** download Rouh for Mac from [rouh.land/start](https://rouh.land/start/), drag it into Applications and press **Set up Rouh**.

Have two things ready:

- **An API key with credit** from Anthropic, OpenAI or Google (Gemini). Rouh's chats use it, and setup checks it with a real answer.
- **A Claude plan (Pro or Max) or a ChatGPT plan (Plus or Pro)**, strongly recommended. Rouh's background jobs and nightly builds run Claude Code or Codex, and on a plan they cost a fixed monthly price instead of being billed by use on your key. Setup connects it with a sign-in code; you can skip it, but every job then costs much more.

The install itself takes about 5 minutes and downloads about 2 GB. Google (mail, calendar, Drive) is connected afterwards; see [Connecting Google](#connecting-google).

## Installation

### Requirements

| | Minimum |
|---|---|
| **Mac** | Apple silicon or Intel, macOS 14+, 8 GB RAM, 40 GB free disk |
| **Linux** | 64-bit (x86 or ARM), 4 cores, 8 GB RAM, 64 GB disk, Docker (installed for you if missing) |
| **Windows** | Not supported yet. Run Rouh on a Mac, on Linux or [hosted](https://rouh.land/hosted/), and open it from a Windows browser |
| **AI key** | An Anthropic, OpenAI or Google (Gemini) API key with credit (about $20 is a good start) |
| **Plan, strongly recommended** | A Claude plan (Pro or Max) or a ChatGPT plan (Plus or Pro), so background jobs and nightly builds run on the plan instead of your key |
| **Google** | Your own Google Cloud app for Gmail, Calendar and Drive (free, about 20–30 minutes once) |
| **Optional** | ElevenLabs key for voice, or a local model server |

### Linux, step by step

If you'd rather read the script before running it:

```bash
curl -fsSL https://rouh.land/install.sh -o install.sh
less install.sh
sh install.sh
```

The installer says what it will change before changing anything. It checks the release against its signature, starts the containers and walks you through setup in the terminal. It downloads about 2 GB.

For every `rouh` command, plus updates, backups and phone access, see [deploy/container/INSTALL-LINUX.md](deploy/container/INSTALL-LINUX.md).

### Connecting Google

Rouh has no shared Google app: Google doesn't approve one public app with access to everybody's mail. Instead **you make your own Google Cloud app** once, paste its client ID and secret into Rouh, and connect your account. Rouh walks you through it, and [GOOGLE.md](GOOGLE.md) has the details.

One step matters: on a Google Workspace account, make the app **Internal**; on a gmail.com account, press **Publish app** so it says **In production**. An app left in *Testing* loses its connection every 7 days.

### Connected or Independent

Setup asks one question first:

- **Connected** (recommended, free): makes a rouh.land account with your email. Your Rouh gets its own `https://<name>.rouh.is` address that works from your phone anywhere, with no ports to open.
- **Independent** (coming soon): no account at all. Reach it on your home network or through an SSH tunnel, Tailscale or WireGuard, or your own domain.

## Usage

Open Rouh in your browser and talk to it. Ask it for things it can't do yet:

```text
I wish I could pick a month and get every invoice from my mail, extracted,
in a spreadsheet, zipped for my accountant.

Before Thursday's meeting with Acme, read their people's LinkedIn, our past
meetings and mail, and tell me how to steer it and what to aim for.

Look at OpenClaw and build the top 5 features it has that you don't.

What did you build last night, and why?

I see a "share" button on the inbox. Kill that gene, I never use it.

What did we decide about pricing in October, and did it change later?

Import my OpenClaw setup.        (with a .zip of ~/.openclaw or ~/.hermes attached)
```

Anything longer than a quick answer becomes a **job** that runs in the background and reports back. You can see every change Rouh made to itself, and undo any of them, under **Meta → Changes**.

Useful commands on the host:

```bash
rouh open                 # print an SSH tunnel line to reach it from elsewhere
rouh domain example.com   # serve it on your own domain
docker compose exec core python manage.py import_agent   # import OpenClaw/Hermes from the terminal
```

## Configuration

Most settings live in the app:

- **Models → Providers:** add keys, OpenRouter, or a local OpenAI-compatible server.
- **Models → Each use:** choose which model answers chats, briefs, code runs and the nightly run.
- **Settings → Behaviour → Permissions:** switch between *Unrestricted* and *Ask first*.
- **Spending limits:** chats and briefs stop at $20 a day and $300 a month by default ([`rouh/spending_limit.py`](rouh/spending_limit.py)). On an API key alone, each build stops at $50 ([`one/costcap.py`](one/costcap.py)).

Installation-wide settings are environment variables, all listed with their reasoning in [`rouh/config.py`](rouh/config.py). Start from [`deploy/installation.env.example`](deploy/installation.env.example). [SETUP.md](SETUP.md) covers owners and fresh installs, and [GOOGLE.md](GOOGLE.md) covers connecting Google with your own OAuth client.

## What it costs

| | Cost |
|---|---|
| Rouh | **$0**, Apache 2.0 |
| AI | Paid directly to Anthropic or OpenAI. A typical month is about **$40**: a $20 Claude Pro or ChatGPT Plus plan plus $20 of prepaid API credit |
| Hosting | Your own machine, or [hosted](https://rouh.land/hosted/) from EUR 88/month |

On our test install, a busy first day cost $7.24, and builds cost $1–14 each.

## Hosted vs. self-hosted

| | Self-hosted | [Hosted](https://rouh.land/hosted/) |
|---|---|---|
| Price | Free | From EUR 88/month |
| Where it runs | Your Mac or Linux server | A dedicated server of its own, kept on for you |
| Your data | Stays on your machine | Stays on that server |
| AI key | Bring your own | Bring your own |
| Same software | ✅ | ✅ |

## How it works

```text
 you ──► web / phone / Telegram / Slack / …
            │
            ▼
   ┌──────────────────┐     ┌──────────────┐
   │ core (Django +   │────►│ worker: jobs │──► Claude Code / Codex
   │ PostgreSQL)      │     └──────────────┘
   └────────┬─────────┘
            │                ┌──────────────┐
            ├───────────────►│ key proxy    │──► Anthropic / OpenAI / local
            │                └──────────────┘    (jobs never see your keys)
            ▼
   ┌──────────────────┐
   │ guard/ (signed,  │  frozen security checks every change must pass;
   │ Rouh can't edit) │  each live change is an undo point
   └──────────────────┘
```

- Rouh runs as a few Docker containers: the core, a worker, a key proxy, a browser and the protected core ([`deploy/stack/compose.yml`](deploy/stack/compose.yml)).
- Your work is kept as tasks and steps in **your own workspace**, a git repository separate from this code.
- A new ability becomes a **gene**, a feature with its own switch. See [GENES.md](GENES.md) and [EVOLUTION.md](EVOLUTION.md).
- [docs/design-notes.md](docs/design-notes.md) is the long version.

## Privacy and security

- Your data stays on your machine. Only what a request needs goes to the AI provider you chose, under your key. rouh.land never sees it.
- The protected core enforces 15 frozen checks, such as *"somebody else's email can never send, forward or post"* and *"the browser never presses pay, book or submit by itself"*.
- The full account of what is stored and what leaves is in [PRIVACY.md](PRIVACY.md).
- **Found a vulnerability?** Please don't open a public issue. Follow [SECURITY.md](SECURITY.md).

## Documentation

- **[rouh.land/docs](https://rouh.land/docs/)**: the user guide
- [Comparison with OpenClaw](https://rouh.land/compare/openclaw/) · [Comparison with Hermes Agent](https://rouh.land/compare/hermes/) · [Coming from another agent](https://rouh.land/coming-from/)
- [One change, walked through line by line](https://rouh.land/docs/changes/)
- [CHANGELOG.md](CHANGELOG.md): every release

## Roadmap

- Windows support (an installer exists but hasn't been tested on real Windows hardware or signed yet)
- Independent Rouh (no rouh.land account)
- Phone calls through Twilio (in testing)
- **Gene Pool.** Once born, every Rouh drifts away from this code, so features can't be shared as code. Instead Rouhs will share *ideas* in a short contract format, and each Rouh writes its own version.

Ideas and plans are tracked in [Issues](https://github.com/rouh-land/rouh-core/issues) and [Discussions](https://github.com/rouh-land/rouh-core/discussions).

## FAQ

**Setup says my key failed.** A new key with no credit fails. Add credit at Anthropic, OpenAI or Google and try again.

**Google disconnects after a week.** Your Google app is still in *Testing*. Make it Internal (Workspace) or press Publish app (gmail.com), then connect again.

**Background jobs are expensive.** Add a Claude or ChatGPT plan. Without one, every job is billed by the token on your key. The nightly run doesn't run on a key alone.

**Rouh stops when my laptop sleeps.** It runs where you installed it. Use an always-on server, or the [hosted](https://rouh.land/hosted/) version.

**Can I reach it from my phone?** With a Connected Rouh, yes, at its `rouh.is` address. With an Independent one, use an SSH tunnel, Tailscale, WireGuard or your own domain.

**A change Rouh made broke something.** Go to **Meta → Changes** and put back an earlier undo point.

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

Run Rouh from source:

```bash
pyenv install 3.12.14     # version from .python-version
uv sync
createdb rouh             # PostgreSQL 18 with vector and pg_trgm
uv run manage.py migrate
uv run manage.py account add alex --generate
export ANTHROPIC_API_KEY=...
uv run python -m uvicorn rouh.server:app --host 127.0.0.1 --port 8021
```

`./run-local.sh` does the same on a laptop. Changes are proved by driving the real app in a browser. `./e2e.sh serve` starts a throwaway Rouh with a test account and no network access.

- Sign off every commit under the DCO (`git commit -s`). There's no contributor agreement.
- **AI coding agents:** read [AGENTS.md](AGENTS.md) before changing anything.

## Code of conduct

Everyone taking part follows our [Code of Conduct](CODE_OF_CONDUCT.md).

## Support

- Questions and ideas: [GitHub Discussions](https://github.com/rouh-land/rouh-core/discussions)
- Bugs: [GitHub Issues](https://github.com/rouh-land/rouh-core/issues)
- Email: hello@rouh.land

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

"Rouh" is a trademark of TwoGears EOOD. The license covers the code, not the name (see [CONTRIBUTING.md](CONTRIBUTING.md#the-name)).

## Acknowledgments

Built with [Claude Code](https://claude.com/claude-code) and [Codex](https://openai.com/codex/), and inspired by [OpenClaw](https://github.com/openclaw/openclaw) and Hermes Agent. Third-party components are listed in [`third_party/`](third_party/).
