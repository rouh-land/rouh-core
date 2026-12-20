<div align="center">

# Rouh

**A self-hosted personal assistant that writes its own new features.**

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Tests on main](https://github.com/rouh-land/rouh-core/actions/workflows/main-tests.yml/badge.svg)](https://github.com/rouh-land/rouh-core/actions/workflows/main-tests.yml)
[![Stack tests](https://github.com/rouh-land/rouh-core/actions/workflows/stack-tests.yml/badge.svg)](https://github.com/rouh-land/rouh-core/actions/workflows/stack-tests.yml)
[![Release](https://img.shields.io/github/v/release/rouh-land/rouh-core)](https://github.com/rouh-land/rouh-core/releases)
[![Stars](https://img.shields.io/github/stars/rouh-land/rouh-core?style=social)](https://github.com/rouh-land/rouh-core/stargazers)

[Website](https://rouh.land) · [Docs](https://rouh.land/docs/) · [Demo video](https://rouh.land/) · [Hosted](https://rouh.land/hosted/) · [Discussions](https://github.com/rouh-land/rouh-core/discussions)

[![Watch the demo: a wish typed in the chat becomes a working feature](docs/images/rouh-demo-video.jpg)](https://rouh.land/)

</div>

Rouh handles your mail, calendar and tasks from your own computer or server. Tell it what you wish it did, such as *"chase my late invoices"*, and it sets that up. When it needs a skill it doesn't have, it writes the code, tests it, ships it, and keeps a one-click undo.

It's for people who want a capable AI assistant without handing their inbox to someone else's cloud. Unlike assistants that only collect prompts or "skills", Rouh changes its own program, and a protected core that Rouh itself can't edit checks every change.

## Why this exists

Assistants are either locked to a vendor's cloud or frozen at whatever their developers shipped. We wanted one that **lives on your machine, keeps your data there, and grows by itself**, with the safety rails written into code instead of promises. Rouh wrote all but 3 of the more than 1,100 commits in this repository itself, so the repository is the proof.

## Features

- **Wishes become features.** Describe what you want in plain words. Rouh sets it up with what it already has, or writes new code when it needs to.
- **Safe self-change.** Every change passes the frozen checks in [`guard/`](guard/README.md), is listed for you to see, and can be undone.
- **Nightly builds.** If you allow it, Rouh builds small new features from your idea list each night, each one behind its own switch.
- **Mail, calendar, Drive and contacts** through your Google account.
- **Talk or type.** It can answer out loud (with an ElevenLabs key) and draws tables, charts and pages on a canvas beside the chat.
- **Reaches you anywhere:** web (desktop and phone), Telegram, Slack, Discord, Signal, WhatsApp, iMessage (through a Mac) and phone calls.
- **Background jobs** run as Claude Code or Codex in their own checkout and report back when they finish.
- **Memory (Synapse)** finds your tasks, files, chats, mail and calendar by meaning.
- **You set the permissions.** Choose *Ask first*, and anything it would send, share or run in your name waits for your yes. Spending past your limit, deleting for good, and giving anyone access always wait.
- **Any model.** Anthropic or OpenAI to start, plus Gemini, Grok, OpenRouter, or local models through Ollama, LM Studio, vLLM or llama.cpp.
- **No telemetry.** Rouh sends no analytics or crash reports anywhere.

## Quick start

**Linux** (Ubuntu 22.04/24.04, Debian 12/13; run as a normal user with sudo):

```bash
curl -fsSL https://rouh.land/install.sh | sh
```

**Mac:** download Rouh for Mac from [rouh.land/start](https://rouh.land/start/), drag it into Applications and press **Set up Rouh**.

Have an Anthropic or OpenAI API key with credit ready. Setup checks the key with a real answer. On a clean server, the first answer comes in 6–8 minutes.

## Installation

### Requirements

| | Minimum |
|---|---|
| **Mac** | Apple silicon or Intel, macOS 14+, 8 GB RAM, 40 GB free disk |
| **Linux** | 64-bit (x86 or ARM), 4 cores, 8 GB RAM, 64 GB disk, Docker (installed for you if missing) |
| **Windows** | Not supported yet. Run Rouh on a Mac, on Linux or [hosted](https://rouh.land/hosted/), and open it from a Windows browser |
| **AI key** | An Anthropic or OpenAI API key with credit (about $20 is a good start) |
| **Recommended** | A Claude or ChatGPT plan, so background jobs use the plan instead of your key |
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

### Connected or Independent

Setup asks one question first:

- **Connected** (recommended, free): makes a rouh.land account with your email. Your Rouh gets its own `https://<name>.rouh.is` address that works from your phone anywhere, with no ports to open.
- **Independent** (coming soon): no account at all. Reach it on your home network or through an SSH tunnel, Tailscale or WireGuard, or your own domain.

## Usage

Open Rouh in your browser and talk to it. Some examples:

```text
I wish you chased my late invoices.
What's on my calendar this week, and what needs me?
Look at OpenClaw and implement the top 5 features it has that you don't.
Import my OpenClaw setup.        (with a .zip of ~/.openclaw or ~/.hermes attached)
```

Anything longer than a quick answer becomes a **job** that runs in the background and reports back. You can see every change Rouh made to itself, and undo any of them, under **Meta → Changes**.

Useful commands on the host:

```bash
rouh open                 # a one-time sign-in link (or the SSH tunnel line to type elsewhere)
rouh domain example.com   # serve it on your own domain
docker compose -p rouh -f ~/rouh/stack/stack.json exec core \
  python manage.py import_agent --apply   # import OpenClaw/Hermes; leave out --apply to preview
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

Ideas and plans are tracked in [Issues](https://github.com/rouh-land/rouh-core/issues) and [Discussions](https://github.com/rouh-land/rouh-core/discussions).

## FAQ

**Setup says my key failed.** A new key with no credit fails. Add credit at Anthropic or OpenAI and try again.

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

[![Star History Chart](https://api.star-history.com/svg?repos=rouh-land/rouh-core&type=Date)](https://star-history.com/#rouh-land/rouh-core&Date)
