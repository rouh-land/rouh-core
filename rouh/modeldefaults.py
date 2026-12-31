"""Which model each use of a model asks: three modes, two tiers, and a tier for every use.

Petar, 24 October 2026, the design agreed in chat that day, and what it decided here:

- **Four providers**: Anthropic, OpenAI, Google (Gemini) and xAI (Grok). Google's and
  xAI's keys are typed into Anatomy, Behaviour, Models (`rouh/providerkeys.py`); every call still
  goes through the LLM service with its cost written down (`rouh/llm.py`, principle D3).
- **Each tier is an ordered list of models across the providers**, not one OpenAI and
  one Anthropic model with a main one, and so is a use on a model of its own (Custom).
  An install asks the first model on the list whose provider it has a key for
  (`Now.model_for`), so an install with only one provider's key works end to end.
- **Each use asks its tier's list in an order of its own** (`modelstandard.use_order`),
  set for every use and every tier in the standard rather than one order for all, so
  rouh.land can move a model up for one use from that use's blind votes without moving it
  for another. Until there is data the order is Anthropic, OpenAI, Google, xAI, except
  that Cheaper keeps OpenAI's GPT-6 Luna first: every use ran on Luna there the day the
  lists came, and nothing anybody runs on changed (the old two-company tiers are read as
  their main model, then the other, then the standard's Google and xAI models: `_tier_held`).
- **A use tied to one provider says so and has a fallback** (`Use.only`, `Use.fallback`):
  Claude Code runs ask only Anthropic's models and Codex runs only OpenAI's, both signed
  in on their own subscription, so neither needs a key here; the router of Balanced is
  OpenAI's Decisions API, and without it Balanced asks the cheapest model this install
  can ask a plain question, easy or hard (`router_question`, `rouh/modelrouter.py`); Ask
  AI, its comment pass and look_into are loops written for Anthropic's API, and without
  an Anthropic key they answer as one plain question to the first model the install has
  (`Pair.fallback`), saying so.
- **Sharing is two separate choices, neither of them Auto**: the anonymous daily totals
  (`share_totals`, `shares`), and the blind comparisons (`compare`, `compares`), off until
  turned on, because they send the person's own request to a second provider
  (`rouh/modelvotes.py`). The double calls of 18 October, judged by a model, run only
  with the comparisons on, for the same reason (`double_rate`).

Petar, 23 October 2026 (card 1842): **two tiers**, Smart (Opus 5.5, and GPT-6.1 Sol
for what can only ask OpenAI) and Cheaper (GPT-6 Luna), and **three modes**, the one
choice most people see at the top of the Models page (`mode`):

- **Best**: the chats are always answered on Smart.
- **Balanced**, the default: the router reads each chat message and drops to
  Cheaper only when it is surer than the bar that the message is easy
  (`rouh/modelrouter.py`, OpenAI's Decisions API).
- **Saver**: the chats are always answered on Cheaper, and no use paid per token
  asks anything above Cheaper. A use that runs on a subscription the person
  already has (`Use.subscription`: Claude Code and Codex runs) keeps its tier.

The mode moves only what nobody changed by hand: a locked use keeps its own, and a
use on a model of its own (Custom) or off stays as it is. Best, the third tier
(GPT-6 Astra), went the same day: a row or a standard that names Best or Daily
means Smart (`modelstandard.tier_id`). What follows is how the tiers and uses
worked from 18 October 2026, and still work behind Customise.

Petar, 18 October 2026: "most Rouh users will not know which model to pick. They
end up with a weaker model and worse results, or pay more than they need to."

So nobody has to pick a model, and nobody picks how deeply it thinks:

- **Three tiers**: **Cheaper**, **Daily**, the daily driver, and **Best**, the
  most capable and the dearest. Each holds one of OpenAI's models and one of
  Anthropic's, and one of the two is its main one. Each starts on the model
  standard's (`rouh/modelstandard.py`), and an organisation may put other
  models in any of them on the Models page. Daily was called Recommended until
  the evening of 18 October 2026; "recommended" is now only the dot on the
  standard's own choice.
- **Every use of a model is on a tier** (`USES`): the chats, Rouh itself, a
  chat's title, a run, Ask AI and every other place Rouh asks a model. Each
  starts on the tier the standard recommends for it, with its reason, and may
  be moved to another in one press, or put on a model of its own (**Custom**).
  The heartbeat's wake-up check may also be off.
- **How deeply a model thinks comes with the model** (`modelstandard.effort`),
  from its benchmarks and score cards. Opus 5.5 thinks at medium wherever it
  answers.

A use that can only ask one company - Claude Code is Anthropic's, Codex is
OpenAI's - asks its tier's pick of that company; every other use asks the
tier's main one. Petar, the evening of 18 October 2026: a use that could only
ask Anthropic quietly answered with Haiku 4.5 while every tier on the page said
an OpenAI model, which is hidden behaviour, so both picks are on the page, each
can be changed, and every use's row says the exact model it asks. A use that
could ask OpenAI, on an install with no OpenAI key, asks its tier's Anthropic
pick rather than nobody.

Until 18 October 2026 there were two pairs, a model and a level for every chat
but General and another for General, a model picked per use, and before that a
model picked per chat in the box beside the composer. All three are gone, and
nothing of them still decides anything (principle A3).

**Auto, Sync and locks** (Petar, the evening of 18 October 2026: "Auto is a
toggle. Sync is a one time button press."). Each box on the Models page has its
own **Auto**: one for the three tiers (`auto_tiers`) and one for every use
(`auto_uses`), each independent of the other. On, the default, everything in
that box follows the Rouh model service on rouh.land, the standard Rouh fetches
from it each day, except what is **locked** (`locked`), which keeps its manual
value. Off, the organisation's own **manual** settings apply (`manual`), which
no standard moves; they are kept while Auto is on, so turning it off again
brings them back exactly. While either box is on Auto, the day's anonymous
counts go to rouh.land (`rouh/modeloutcomes.py`) and a small share of read-only
answers is asked of a second model too and judged (`rouh/llm.py`, double
calls). This replaced "Join the Rouh pool", which did all three for the whole
page.

**Sync** is a one-time press in a box with Auto off: its manual settings are made
what the service says now, except what is locked. The values it replaced are
kept (`undo`) until the next change, so the page can offer Undo for that one
press. **Reset to defaults** is the same for the standard built into this Rouh.

**Where it is kept.** One row of `model_defaults` per organisation
(`rouh.models.ModelDefaults`), keyed and read by `org_id` as `tenancy.py`
requires. It is changed three ways, and every one is a function of
`modeldefaults_writing.py`: the Models page (`rouh/web/defaults.py`), Rouh itself when asked (the
`model_defaults` tool), and `manage.py model_defaults`. Only an organisation's
administrator may change it from a screen or by voice.

**Which organisation.** Chats carry no organisation, so a turn asks `org_now`:
whoever is speaking, else the one person this install has, else the default
organisation.

**Where the code is.** This module is the way in: everything public of the model choices is reached from
here by its own name. The parts, each reading only those before it: `modeldefaults_kinds.py` (the words
a choice is made of), `modeldefaults_uses.py` (`USES`, every use of a model), `modeldefaults_reading.py`
(whose models apply, and an organisation's row), `modeldefaults_roads.py` (the owner's plans or a paid key),
`modeldefaults_now.py` (`Now`, what every use asks at this moment), `modeldefaults_sharing.py` (the totals,
the blind comparisons and a second opinion), `modeldefaults_service.py` (Fetch now, and the files `land.sh`
and the one program read), `modeldefaults_writing.py` (every change) and `modeldefaults_page.py` (what the
Models page draws and Rouh says).
"""
from __future__ import annotations

# Everything public of the parts is here under its old name, for the modules that name it as
# `modeldefaults`' own and for the code of another Rouh that may.
from . import modelstandard as standard  # noqa: F401
from .config import MODEL_CHOICES, PROVIDERS, model_name  # noqa: F401
from .modeldefaults_kinds import (AUTO_FALLBACK, BOX_NAMES, BOXES, CHOICE_NAMES, CUSTOM, NONE,  # noqa: F401
                                  Pair, Refused, box_of, company, is_custom)
from .modeldefaults_now import (Now, next_on_key, per_use_model, use_model, use_of, use_pair,  # noqa: F401
                                use_tier)
from .modeldefaults_page import said, shown  # noqa: F401
from .modeldefaults_reading import _row, org_now  # noqa: F401
from .modeldefaults_roads import (CODEX_FALLBACK_SAID, FREE_WITH_PLAN_SAID, NOT_ON_PLAN,  # noqa: F401
                                  ON_CODEX_SAID, ON_OWN_PLAN_SAID, ON_PLAN_SAID, PLAN_ONLY_SAID,
                                  READS_EFFORT, READS_ON_CLAUDE_SAID, READS_ON_CODEX_SAID,
                                  READS_ON_KEY_SAID, next_claude_model, on_claude_code, plan_reader,
                                  reads_effort, reads_on_key)
from .modeldefaults_service import MODE_FILE, fetch_now, publish_merge_pick, publish_mode  # noqa: F401
from .modeldefaults_sharing import (compare_per_day, compares, double_rate, second_opinion,  # noqa: F401
                                    shares)
from .modeldefaults_uses import BY_ID, GROUPS, ITEMS, LOCAL_RUNS_CAN_NOT, USES, Use  # noqa: F401
from .modeldefaults_writing import (may_change, put, put_auto, put_bar, put_lock, put_mode,  # noqa: F401
                                    put_share, put_tier, put_use, reset, sync, undo_sync)
from .modelstandard import (ANTHROPIC, AUTO, BALANCED, BEST, CHEAPER, MODE_NAMES, MODES, OFF,  # noqa: F401
                            OPENAI, SAVER, SMART, TIER_NAMES, TIERS)

__all__ = ["AUTO", "BALANCED", "BEST", "BOXES", "CHEAPER", "CUSTOM", "MODES", "MODE_NAMES", "NONE",
           "OFF", "SAVER", "SMART", "TIERS", "TIER_NAMES"]
