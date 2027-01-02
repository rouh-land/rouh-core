"""Every use of a model in Rouh, as the Models page lists it (`USES`), and what one use says of itself (`Use`).

A new place in Rouh that asks a model is a `Use` here: which group it is under, its name and its line, the
company it can ask and why, and the `llm_requests` purposes its requests are written down under. The tier it
starts on, with the reason, is the standard's (`model_standard.json`, `uses`). The page draws them in this
order. One part of `modeldefaults.py`.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import LOCAL, PROVIDERS
from .modelstandard import ANTHROPIC, GOOGLE, OPENAI, TIERS


@dataclass(frozen=True)
class Use:
    """One place Rouh asks a model, as the Models page lists it."""

    id: str
    group: str
    name: str
    said: str
    #: The one company it can ask, or "" for either. Only where the code that asks
    #: truly needs that company, never because of which client it was handed: since
    #: the evening of 18 October 2026 a single question goes through `rouh/llm.py`,
    #: which asks either company (Petar: "Whatever we select here should be the one
    #: called. No exceptions.").
    only: str = ""
    #: Why it can only ask that company, as the page says it beside the use.
    needs: str = ""
    #: Whether it may be off.
    can_be_off: bool = False
    #: A level of its own, whatever its model's usual one: the router, which
    #: thinks as little as its model allows ("none" on OpenAI's, the lowest level on
    #: Anthropic's), because it has to be quick (`rouh/modelrouter.py`), and the two
    #: uses of the Decisions API, which takes no level at all.
    effort: str = ""
    #: What off is called.
    off_said: str = ""
    #: The `llm_requests.purpose` its requests are written down under.
    purposes: tuple = ()
    #: Whether it asks OpenAI's Decisions API (`llm.decide`), which takes only
    #: `config.DECISIONS_MODELS`: any other model is said not to run on the page.
    decisions: bool = False
    #: Whether an OpenAI model needs Rouh's own OpenAI key here. Codex signs in
    #: by itself, so a Codex run can be any of them whether or not Rouh has one.
    needs_key: bool = True
    #: Whether it runs on a subscription the person already pays for - Claude Code on a
    #: Claude subscription, Codex on a ChatGPT one - rather than per token. Saver leaves
    #: such a use on its tier (Petar, 23 October 2026: "Subscriptions are already paid
    #: for, so Saver may run Opus or Codex through them for code").
    subscription: bool = False
    #: The providers it can ask when it is not tied to one (`only`), or () for all four:
    #: the nightly runs are Claude Code or Codex, so Anthropic's or OpenAI's.
    can_ask: tuple = ()
    #: What happens when the provider it needs has no key here, in words for the page, and
    #: whether it then answers as one plain question to the first model the install can ask
    #: (`Pair.fallback`), or asks another use instead (`fallback_use`).
    fallback: str = ""
    fallback_any: bool = False
    fallback_use: str = ""
    #: Whether its one question is asked of Claude Code on the worker's own Claude sign-in,
    #: through the one program (`one/claude_ask.py`), rather than of Anthropic's per-use API:
    #: the LLM service routes it there (`llm.ask`). Petar, 1 December 2026: "can you move
    #: testing trials to claude code please?" Only with `only=ANTHROPIC`.
    claude_code: bool = False
    #: Whether its one question is asked of Claude Code on the subscription, as `claude_code` is, but
    #: only on the owner's own Rouh (the Creator Rouh, `lean.preset` "creator") and only while its
    #: model is a Claude model: every other Rouh asks the per-use API as before, so nobody else's Rouh
    #: ever runs on the owner's plan (`on_claude_code`). Petar, 20 December 2026 (task 182, step
    #: 182-34): "So, should I be switching those to subscription? Am I allowed? If I am allowed I don't
    #: see why I would not do the switch." The Incubator's scoring and summing up, the morning brief and
    #: memory's self-test judge. When the plan cannot answer (its limit reached) the call fails, and is
    #: never sent to the per-use API instead.
    claude_code_on_own: bool = False
    #: Whether its one question is asked of Claude Code on the subscription on every Rouh whose own Claude
    #: Code is signed in on a Claude plan (`claude_plan`), with a Claude model of its list first: each Rouh
    #: on its own owner's plan, never anybody else's. Petar, 20 December 2026 (task 182): "it needs to be
    #: subscription for everybody, but only if that feature is for everybody. if it is improving the
    #: memory/judge, that is developer and creator only. otherwise none of this should be api-based if it
    #: can be subscription." A Rouh with no sign-in asks the per-use API as before, and the Models page says
    #: it would be free with one; a Rouh with one whose plan cannot answer fails quietly, never paying
    #: instead. Never for a person who is not one of the Rouh's administrators (a guest's question is not
    #: the owner's own use of the plan). The uses that cannot, and why, are in `NOT_ON_PLAN`.
    claude_code_on_plan: bool = False
    #: Whether it is only ever asked on this Rouh's own Claude or ChatGPT plan (with `claude_code_on_plan`): with
    #: neither signed in it waits, and the LLM service refuses it rather than ask the per-use API (`llm.ask`).
    #: Petar, 28 December 2026, of $20 a day of `code_adapt` on a Rouh hardly used: "Not api calls".
    plan_only: bool = False
    #: Whether it is memory's reading (with `claude_code_on_plan`): the most calls Rouh makes, none waited for, so
    #: Claude Code on the owner's Claude plan is asked first, on Haiku 5.5 (`plan_reader`), up to its ceiling a day
    #: (`synapse/ai.py`, `PLAN_CALLS_PER_DAY`), then Codex on their ChatGPT plan, on Luna, and it waits while both
    #: are nearly full (`plan_state.room`). Luna first until 29 December 2026.
    plan_reads: bool = False
    #: Whether what is asked and answered is nobody's but the person's (the dream journal): only Claude Code on
    #: this Rouh's own Claude plan is asked, never Codex and never the per-use API (with `plan_only`), and neither
    #: the words of the answer, nor of a refusal, nor of an error are written down anywhere (`llm.ask_claude_code`).
    #: Its count, tokens and time are kept like any call's.
    private: bool = False

    @property
    def providers(self) -> tuple:
        """The providers whose models it may ask."""
        return (self.only,) if self.only else (self.can_ask or PROVIDERS)


#: What a run on a model of your own server cannot do, said beside each run use that may be on one
#: (Petar, 5 December 2026): the rest of Claude Code - files, commands, the browser over MCP, Rouh's
#: own tools - works the same on it (`rouh/local_runs.py`).
LOCAL_RUNS_CAN_NOT = ("On a model of your own server it costs nothing and needs no cloud key, but it has no "
                      "web search, which runs on Anthropic's side, and reads pictures only if the model "
                      "itself does; a small model is slow on a processor and much weaker with tools.")

#: How every use of Trials is set (Petar, 1 December 2026): one question asked of Claude Code on
#: the worker's own Claude sign-in, so Anthropic's models only and no key needed here.
_TRIALS_ON_CLAUDE_CODE = dict(
    only=ANTHROPIC, claude_code=True, subscription=True, needs_key=False,
    needs="Claude Code asks it on your Claude subscription, never the per-use API, and Claude Code asks "
          "only Anthropic's models.",
    fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here.")

#: The groups, in the order the page reads them.
GROUPS = ("Chats", "Heartbeat", "Runs and helpers", "Pages", "Genes", "Mail", "Slack",
          "Goals and the brief", "Control Room", "Synapse", "Setting up", "Auto")

#: Every use of a model. Synapse's models are its lab's, per dataset
#: (`rouh/synapse/numbers.py`), and are only listed on the page; a picture's model
#: is picked in the picture editor. The tier each starts on, and why, is the
#: standard's (`model_standard.json`, `uses`).
USES: tuple[Use, ...] = (
    Use("code_adapt", "Runs and helpers", "Fitting updates to your own changes",
        "When a new release of Rouh touches lines this Rouh changed itself, a model fits the two together. "
        "Only frontier models from the model standard's Smart tier may do this work, on your own Claude "
        "or ChatGPT plan, never on a paid API key.",
        needs_key=False, subscription=True, can_ask=(ANTHROPIC, OPENAI), claude_code_on_plan=True, plan_only=True),
    # Petar, 19 November 2026: "updating should be started as a Claude code or codex run so you can
    # observe it". Every update of this Rouh's own code is a run of its own (`rouh/code_update.py`),
    # which drives it step by step through its tools: Claude Code on a Claude model, Codex on an
    # OpenAI one, on the subscription.
    Use("code_update_run", "Runs and helpers", "Updating Rouh",
        "The run every update to the newest release is: it takes the released changes one at a "
        "time through Rouh's own steps and says where it got to and why it stopped. Claude Code on "
        "a Claude model, Codex on an OpenAI one.",
        needs_key=False, subscription=True, can_ask=(ANTHROPIC, OPENAI)),
    # The chats themselves, which had a pair of their own each, a model and a level, until
    # 18 October 2026 (`default` and `general`), and before that a box beside the composer.
    Use("general", "Chats", "Earlier messages",
        "The long chat that was General until 17 December 2026, when every chat became a chat of "
        "its own.", purposes=("turn",)),
    Use("chats", "Chats", "Every other chat",
        "A topic, a task's chat, an email's own chat, and a fork of any of them. A turn about "
        "somebody else's email or message is Reading an email or message from somebody else.",
        purposes=("turn",)),
    # Petar, 23 October 2026 (card 1842): Balanced's router is OpenAI's Decisions API, the
    # third kind of call (`llm.decide`): how sure it is that a message is easy, and Cheaper
    # only above the bar. The router of 18 October, a model asked in words (use "router"),
    # went the same day: on a model the Decisions API does not take, off, or when the call
    # fails, the message is answered on Smart (`modelrouter.decide`).
    Use("router_decisions", "Chats", "Choosing the model in Balanced",
        "In Balanced, asks OpenAI's Decisions API how sure it is that each message is easy, "
        "reading the last few turns and the chat's title. Cheaper answers only above the bar; "
        "otherwise, and whenever it is off, slow or fails, Smart answers.",
        only=OPENAI, needs="It is OpenAI's own Decisions API, which takes only GPT-6 Luna.",
        can_be_off=True, off_said="Off: Balanced answers every message on Smart.",
        purposes=("router_decisions",), decisions=True, effort="none",
        fallback="Without an OpenAI key, Balanced asks the cheapest model you have whether the "
                 "message is easy or hard (Choosing the model without OpenAI).",
        fallback_use="router_question"),
    # Petar, 24 October 2026: "Without OpenAI, the Balanced router becomes a plain 'easy or
    # hard?' question to the cheapest available model" (`modelrouter.decide`).
    Use("router_question", "Chats", "Choosing the model without OpenAI",
        "In Balanced, on an install without an OpenAI key, asks the cheapest model you have "
        "whether each message is easy or hard. Cheaper answers only when it says easy; "
        "otherwise, and whenever it is off, slow or fails, Smart answers.",
        can_be_off=True, off_said="Off: without OpenAI, Balanced answers every message on Smart.",
        purposes=("router_question",), effort="none"),
    # Petar, 15 November 2026 (Chat Change Planning, point 3): General's older turns compacted into a running
    # summary so it does not grow forever (`rouh/general_summary.py`).
    Use("general_summary", "Chats", "Summary of earlier messages",
        "Folds what fell out of the window of newest messages of Earlier messages, the long chat that was "
        "General, into one running summary, told in every chat so each knows what was said before.",
        purposes=("general_summary",), claude_code_on_plan=True),
    # Petar, 25 November 2026 (task 182, step 182-21): every other chat sent as its newest messages and a running
    # summary of the rest, chosen in the strip's panel (`rouh/chat_window.py`).
    Use("chat_summary", "Chats", "Chats' running summaries",
        "Folds a chat's older messages into one running summary, sent in front of its newest ones, once the "
        "chat has been quiet for an hour.", purposes=("chat_summary",), claude_code_on_plan=True),
    # Rouh Phone (Petar, 5 December 2026, `rouh/calls/brain.py`): every word Rouh says on a phone call,
    # whichever vendor carries it; a use of its own, separate from the chats', so it can be a fast one.
    Use("phone", "Chats", "Phone calls",
        "Every word Rouh says on a phone call, whichever voice vendor carries it: short answers, written "
        "while the caller waits.", purposes=("phone",)),
    Use("chat_title", "Chats", "Chat titles",
        "Names a chat from its first exchange, in an emoji and a few words.",
        purposes=("chat_title",), claude_code_on_plan=True),
    # Petar, 8 November 2026 (fr_76401247a621): a picture asked for with the picture
    # controls is drawn from the conversation, not the last message alone (`imaging.with_conversation`).
    Use("picture_prompt", "Chats", "Picture descriptions",
        "Writes the description a picture is drawn from, out of what was asked and the chat "
        "before it, so \u201cnow make it blue\u201d keeps the subject and style already settled.",
        purposes=("picture_prompt",), claude_code_on_plan=True),
    # ‹owner›, 31 December 2026: the dream journal's picture and its exploring chat (`rouh/dream_pictures.py`,
    # `rouh/dream_talk.py`). Private: only Claude on this Rouh's own plan, and no word of it is written down.
    Use("dream_read", "Pages", "Dream journal: the picture's scene",
        "Reads one dream and picks its emoji, a title if you wrote none, and plans its picture: the one moment, who is in it and what they feel. "
        "Nothing it reads or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_read",)),
    Use("dream_look", "Pages", "Dream journal: a look at the picture",
        "Looks at a dream's picture before you do, and has it mended when it has too many heads, too few people or the "
        "wrong faces. Nothing it sees or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_look",)),
    Use("dream_talk", "Pages", "Dream journal: exploring a dream",
        "Your therapist's questions about a dream you chose to explore, one at a time: whether to stay, go on or come back. "
        "Nothing it reads or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_talk",)),
    Use("dream_plan", "Pages", "Dream journal: the plan of a talk",
        "Reads the whole dream before the first question, and plans its themes and what is worth finding out. "
        "Nothing it reads or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_plan",)),
    Use("dream_reading", "Pages", "Dream journal: the closing reading",
        "Brings a talk about a dream together: what you may not have seen, each thing with your own words it rests on. "
        "Nothing it reads or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_reading",)),
    # ‹owner›, 2 January 2027: "she should have been able to use the synapse at every message" (`rouh/dream_knows.py`).
    Use("dream_recall", "Pages", "Dream journal: what to look up",
        "Before every answer of your therapist, says which people, names and questions are worth looking up in memory. "
        "Nothing it reads or answers is written down.",
        needs="You are told who reads a dream, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_recall",)),
    Use("dream_person", "Pages", "Dream journal: who you are",
        "Once a day at most, and only when you explore a dream: a page on who you are, from Rouh's memory, for your therapist. "
        "No dream goes into it, and nothing it reads or answers is written down.",
        needs="You are told who reads what is for your therapist, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("dream_person",)),
    # ‹owner›, 1 January 2027: a group of an import from Notion read when its owner presses for it (`rouh/notion_look.py`).
    Use("notion_read", "Pages", "Import from Notion: reading a group",
        "Reads the pages of a group you pressed Read for, says in a line what each is about, and suggests what becomes of it. "
        "It has no tools, never sees a locked page, and nothing it reads or answers is written down outside the import.",
        needs="You are told who reads your pages, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("notion_read",)),
    # ‹owner›, 2 January 2027: what a whole Notion is, thing by thing (`rouh/notion_read.py`, `notion_method.py`).
    Use("notion_map", "Pages", "Import from Notion: finding out what it is",
        "Sees the names, columns and counts of a whole Notion, and some lines from a few pages of each part, and says what each part is, for you to check. "
        "It has no tools, never sees a locked page, and nothing it reads or answers is written down outside the import.",
        needs="You are told who reads your pages, so only Claude may, on your own Claude plan.",
        only=ANTHROPIC, needs_key=False, subscription=True, claude_code_on_plan=True, plan_only=True, private=True,
        purposes=("notion_map",)),
    # Petar, 17 November 2026: a picture dropped into the chat put on a contact, cut square round the face
    # (`rouh/contact_picture.py`).
    Use("contact_picture", "Chats", "Contact pictures",
        "Finds the face in a picture put on a contact, a person's or an animal's, so the square kept "
        "on their card is round it. Off, or when it cannot be asked, the square is the picture's middle.",
        can_be_off=True, off_said="Off: a contact's picture is cut from the middle of the picture.",
        purposes=("contact_picture",), claude_code_on_plan=True),
    # Task 218, Petar 5 December 2026 (device commands): a photo or scan Rouh asked the phone for
    # is read, so the phone can show what Rouh understood (`rouh/mobile_commands.py`).
    Use("phone_photo_read", "Chats", "Photos from the phone",
        "Reads a photo or scan Rouh asked your phone for - a receipt's amount, date and merchant, a "
        "meter reading - so the phone shows what Rouh understood for a quick check. Off, the photo is "
        "still kept on the task, unread.",
        can_be_off=True, off_said="Off: photos from the phone are kept on their task, unread.",
        purposes=("phone_photo_read",), claude_code_on_plan=True),
    Use("task_icon", "Chats", "Task icons",
        "Picks the emoji in front of each new task's title, from its title, many tasks to a "
        "question.", purposes=("task_icon",), claude_code_on_plan=True),
    Use("filing", "Chats", "Filing new tasks",
        "Picks the project a new task belongs in.",
        purposes=("filing",), claude_code_on_plan=True),
    Use("reminder_title", "Chats", "Clockwork titles",
        "Gives a reminder or scheduled work in Clockwork that has none a one-line title that says "
        "on its own what it is about.",
        purposes=("reminder_title",), claude_code_on_plan=True),
    Use("reminder_words", "Chats", "Reading Clockwork's words",
        "Turns words typed into Clockwork, like \u201cnext Tuesday after lunch\u201d, into a day "
        "and a time.", purposes=("reminder_words",), claude_code_on_plan=True),
    Use("heartbeat_check", "Heartbeat", "Wake-up check",
        "An optional first step of a beat with something to do: reads its brief and decides "
        "whether anything in it needs attention. Only when something does is the beat's job "
        "started. Off starts the job for every beat that code found something for.", can_be_off=True,
        off_said="Off: every beat with something to do starts its job",
        purposes=("heartbeat_check",), claude_code_on_plan=True),
    # Petar, 18 November 2026 (task 182): a beat is a background job, not a turn in an
    # ever-growing chat (`rouh/heartbeat_jobs.py`): Claude Code on a Claude model, Codex on an
    # OpenAI one, on the subscription, or on an API key for a person who has none. And the same
    # day: "the defaults should be whatever we have in the model setup ... whatever those claude
    # code and codex have setup anyway as a smart model". So it is on Smart, and changing Smart
    # changes it; a model of its own (Custom) stays possible and is empty unless chosen.
    Use("heartbeat_decide", "Heartbeat", "Beat job",
        "A beat with something to do: a background job, started fresh from a written brief, "
        "that decides what to do and does it, on the Smart model and its level unless you give "
        "it one of its own. Claude Code on a Claude model, Codex on an OpenAI one.",
        needs_key=False, subscription=True, can_ask=(ANTHROPIC, OPENAI)),
    # 24 October 2026: a beat told Petar Anthropic had cut Rouh off, a day after he had
    # raised the cap. Before a beat says a company fails, it asks that company once
    # (`rouh/provider_check.py`), so each company has its own check.
    Use("provider_check_anthropic", "Heartbeat", "Checking Anthropic still fails",
        "Before the heartbeat tells you Anthropic is refusing Rouh's requests, one tiny "
        "question to Anthropic, a few tokens, proves it still is. If it answers, you are "
        "not told.", only=ANTHROPIC, needs="It checks whether Anthropic itself answers.",
        purposes=("provider_check_anthropic",)),
    Use("provider_check_openai", "Heartbeat", "Checking OpenAI still fails",
        "Before the heartbeat tells you OpenAI is refusing Rouh's requests, one tiny "
        "question to OpenAI, a few tokens, proves it still is. If it answers, you are not "
        "told.", only=OPENAI, needs="It checks whether OpenAI itself answers.",
        purposes=("provider_check_openai",)),
    # The first run's brain screen proves a pasted key has credit with one word from that
    # company's model (`rouh/web/firstrun.py`, `check_key`).
    Use("key_check_anthropic", "Setting up", "Checking a new Anthropic key",
        "When a key is pasted on the first run's brain screen, one tiny question to Anthropic, a "
        "few tokens, proves the account has credit, before the chats are given the key.",
        only=ANTHROPIC, needs="It checks the Anthropic key that was just pasted.",
        purposes=("key_check_anthropic",)),
    Use("key_check_openai", "Setting up", "Checking a new OpenAI key",
        "When a key is pasted on the first run's brain screen, one tiny question to OpenAI, a few "
        "tokens, proves the account has credit, before the chats are given the key.",
        only=OPENAI, needs="It checks the OpenAI key that was just pasted.",
        purposes=("key_check_openai",)),
    Use("key_check_google", "Setting up", "Checking a new Google key",
        "When a key is pasted on the first run's brain screen, one tiny question to Google's "
        "Gemini, a few tokens, proves the key works, before the chats are given it.",
        only=GOOGLE, needs="It checks the Google key that was just pasted.",
        purposes=("key_check_google",)),
    # Petar, 5 December 2026: background jobs on a model of your own server too, at $0, as chats
    # already could. Claude Code asks it through Rouh (`rouh/local_runs.py`), so a run is an
    # Anthropic model on the Claude sign-in or a model of your own server with no cloud at all.
    Use("code_runs", "Runs and helpers", "Code runs",
        "Every Claude Code run of the one program that Rouh starts, the runs that change "
        "Rouh's own code among them: on a Claude model, or at $0 on a model of your own server.",
        can_ask=(ANTHROPIC, LOCAL), subscription=True, needs_key=False,
        needs=LOCAL_RUNS_CAN_NOT,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    # Card 1684, 18 October 2026: Rouh merges a clash itself rather than asking Petar.
    # A Claude Code pass run by land.sh, as whichever user lands the work, so the pick
    # reaches it as a file in the landing directory (`publish_merge_pick`).
    Use("merge_pass", "Runs and helpers", "Merging a clash",
        "When a job's work collides with main and its own run could not reconcile the two, "
        "the Claude Code pass that merges them keeping both sides' intent, before anybody "
        "is asked.",
        only=ANTHROPIC, needs="A Claude Code pass, and Claude Code asks only Anthropic's models.",
        subscription=True, needs_key=False,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    Use("codex_runs", "Runs and helpers", "Codex runs",
        "A run of OpenAI's Codex, when one is asked for by name.", needs_key=False,
        only=OPENAI, needs="A Codex run, and Codex asks only OpenAI's models.", subscription=True,
        fallback="It runs on Codex's own ChatGPT sign-in, so it needs no OpenAI key here."),
    # Petar, 6 October 2026: the nightly feature run has a pick of its own, which moves no
    # other run's (`nightly_feature.py`). It was Codex on GPT-6.1 Sol, which the Codex
    # subscription refused on the first night. Either company's model may be its tier's: a
    # Claude model is a Claude Code run and an OpenAI one a Codex run on the subscription, so
    # no key is needed for either.
    Use("nightly_feature_run", "Runs and helpers", "Nightly feature run",
        "The run that researches, picks and builds one new Rouh feature each night: "
        "Claude Code on a Claude model or one of your own server's, Codex on an OpenAI one.",
        needs_key=False, subscription=True, can_ask=(ANTHROPIC, OPENAI, LOCAL)),
    # Petar, 15 October 2026: a refactoring run every night at 03:00, on the subscription as
    # the feature run is (`nightly_refactor.py`), and never the pick for every other run.
    # Its level on Codex, as everywhere, is its model's (`modelstandard.effort`).
    Use("nightly_refactor_run", "Runs and helpers", "Nightly refactoring run",
        "The run that looks over Rouh's code each night and does up to ten refactors side by "
        "side, or fewer and bigger ones, without changing what Rouh does: Claude Code on a Claude "
        "model or one of your own server's, Codex on an OpenAI one, and each of its workers on the same.",
        needs_key=False, subscription=True, can_ask=(ANTHROPIC, OPENAI, LOCAL)),
    Use("workers", "Runs and helpers", "Background workers",
        "Assistant jobs and improve_myself workers, which run in Rouh's own terminals.",
        only=ANTHROPIC, needs="They run Claude Code in Rouh's own terminals, and Claude Code asks only Anthropic's models.",
        subscription=True, needs_key=False,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    # Named for Gene therapy, Feedback until 12 October 2026; the id, which the
    # picks are kept under, is unchanged.
    # Not asked since 23 November 2026, when Gene therapy became Feedback, which builds nothing;
    # kept so the picks made for it and its calls in the log still have their name.
    Use("triage", "Runs and helpers", "Reading Gene therapy (no longer used)",
        "Read what was asked for in Gene therapy until 23 November 2026 and wrote the brief a run "
        "built from. Gene therapy is Feedback now, which builds nothing.", purposes=("triage",)),
    Use("run_summary", "Runs and helpers", "Run summaries",
        "The one line on a finished run's card.",
        purposes=("run_summary",), claude_code_on_plan=True),
    # Petar, 26 December 2026: every job's report in plain words, with a link to each thing it names
    # (`rouh/plain_report.py`).
    Use("plain_report", "Runs and helpers", "Job reports in plain words",
        "Reads each finished job's report as somebody who followed none of it, and writes it so you "
        "understand it: what each number and name is, with a link to it. When a job reports again unasked, finds "
        "what is new in it. Off, the job's own words are shown.",
        purposes=("plain_report",), claude_code_on_plan=True),
    # Petar, 31 December 2026: old jobs stood in his Active groups for days (`rouh/outdated_runs.py`).
    Use("outdated_runs", "Runs and helpers", "Which finished jobs are outdated",
        "Reads a chat on your Active list once it has gone on, and takes the finished jobs you have seen off the list "
        "when a later job or your own words took their place. Off, a finished job stays for three days.",
        purposes=("outdated_runs",), claude_code_on_plan=True),
    # Task 232, problem S6 (16 December 2026): a build says as it starts how long it should take
    # (`rouh/build_time.py`).
    Use("build_estimate", "Runs and helpers", "How long a build will take",
        "Reads a change to Rouh's own code as it starts, says whether it is small, medium or large "
        "and guesses its minutes, which Rouh scales by how past guesses went and says.",
        purposes=("build_estimate",), claude_code_on_plan=True),
    # Petar, 25 October 2026: a job asks Rouh for what none of its tools gives, and carries on
    # (`rouh/job_gateway.py`). Its plain tool calls ask no model at all.
    Use("job_request", "Runs and helpers", "What a job asks Rouh for",
        "Reads a background job's request_from_rouh: whether a tool it has does it, whether only "
        "you can give it, or neither. A job's own calls of Rouh's tools ask no model.",
        purposes=("job_request",), claude_code_on_plan=True),
    # Petar, 2 November 2026: "tomorrow I don't get a decision but whatever the new thing gets
    # done". A job's call that would wait on his yes is first read against his own words for
    # the job and his standing rules (`rouh/his_word.py`); covered, it runs.
    Use("his_word", "Runs and helpers", "Whether you already asked for this",
        "Reads a background job's call or request that would otherwise wait on your yes against your own "
        "words for that job and your standing rules: when they already ask for it, it runs and is "
        "listed under Done on your word on the Metabolism page.", purposes=("his_word",), claude_code_on_plan=True),
    Use("subagent", "Runs and helpers", "Helpers",
        "look_into and the other helpers a turn sends to look something up.", purposes=("subagent",),
        only=ANTHROPIC, needs="Its loop reads the web with Anthropic's own web search and fetch tools, which run on Anthropic's side.",
        fallback="Without an Anthropic key, the first model you have answers it from what it "
                 "knows, without reading the web.", fallback_any=True),
    # Petar, 5 December 2026 (task 219, "Rouh Computer Use: Spec"): "a computer-use capable model chosen
    # on Rouh's Models page under a new 'computer use' setting, so it can be swapped as models improve".
    # It reads an app's accessibility outline and, when the app shows nothing useful, a screenshot of its
    # window, and answers one step at a time (`rouh/computer_use.py`). Off, Rouh never operates Mac apps.
    Use("computer_use", "Runs and helpers", "Computer use",
        "Operates apps on your Mac through Rouh for Mac, one step at a time: reads the window's controls "
        "(and a screenshot when the app shows none), picks the next step, and stops for your approval "
        "before anything is sent, deleted, paid, submitted or saved over.",
        purposes=("computer_use",), can_be_off=True, off_said="Off: Rouh does not operate Mac apps",
        can_ask=(ANTHROPIC, OPENAI)),
    Use("askai", "Pages", "Ask AI",
        "The Ask AI drawer beside a page, and its edits to the page.", purposes=("askai",),
        only=ANTHROPIC, needs="Its loop of tools, page edits and web search is written for Anthropic's Messages API; it has no OpenAI side yet.",
        fallback="Without an Anthropic key, the first model you have answers questions about the "
                 "page, without editing it or reading the web.", fallback_any=True),
    Use("comment_pass", "Pages", "Answering page comments",
        "Ask AI's pass over a page's comments.",
        purposes=("comment_pass",),
        only=ANTHROPIC, needs="It is Ask AI's loop, written for Anthropic's Messages API; it has no OpenAI side yet.",
        fallback="Without an Anthropic key, the first model you have answers each comment, "
                 "without editing the page.", fallback_any=True),
    # Petar, 20 October 2026 (fr_a06689f582ba): Define beside Ask over a selected passage
    # (`rouh/definitions.py`).
    Use("page_define", "Pages", "Defining a passage",
        "Define, beside Ask over a passage selected on a page: a few sentences on what it "
        "means there, in a tooltip.", purposes=("page_define",)),
    # Task 189 (Rouh Link): this Rouh's own work in a live shared space, read by a model with no
    # tools that only proposes edits to that space, which code checks and paces (`rouh/link/worker.py`).
    Use("link_space_work", "Pages", "A Rouh at work in a live shared space",
        "When you ask your Rouh to work on a live shared space (a task page, a trip, a list), it "
        "reads the space with no tools and writes its edits there, a step at a time, as you watch.",
        purposes=("link_space_work",), claude_code_on_plan=True),
    # Petar, 27 October 2026 (mutation request 6 of Listen to this page): a narration that walks
    # the listener through a page, read out in Rouh's voice (`rouh/page_listen.py`).
    Use("page_listen", "Pages", "Narrating a page",
        "Listen, in a page's floating control: the page told as a narration that walks you "
        "through it, part by part, each part tied to the parts of the page it is about.",
        purposes=("page_listen",)),
    # Night 10 of the nightly feature run, 13 October 2026 (`rouh/source_check.py`).
    Use("source_check", "Pages", "Checking a page's sources",
        "Reads each footnoted source of a research page against what the page says it says, and "
        "marks the ones that say less, otherwise or nothing about it.", purposes=("source_check",), claude_code_on_plan=True),
    # Petar, 13 October 2026, task 94 step 94-08: Ask a question on a gene's card in Mutations
    # (the Gene library until 14 October 2026), answered there from the gene's record, with follow-ups (`rouh/gene_questions.py`).
    Use("gene_question", "Pages", "Questions about a gene",
        "Ask a question on a gene's card in Mutations: answered from that gene's own "
        "record, with follow-ups.", purposes=("gene_question",), claude_code_on_plan=True),
    # Task 98, step 98-16 (Petar, 13 October 2026): the gene log, filled by itself from every change
    # that lands (`rouh/genelog.py`), what each gene is worth to the person (`rouh/geneuse.py`), and
    # the Gene Pool's genes matched to how they use Rouh (`rouh/genepool.py`).
    Use("gene_writer", "Genes", "Writing the gene log",
        "Puts a change that landed in Rouh's code to the gene it built on, a new gene or a sub-gene, "
        "when its commit does not say.",
        purposes=("gene_writer",), claude_code_on_plan=True),
    Use("gene_eval", "Genes", "How useful a gene is",
        "Once a month, and when asked: a score, what a gene replaced and the minutes it saves, from "
        "its contract and your relative use of it.",
        purposes=("gene_eval",), claude_code_on_plan=True),
    # Petar, 4 November 2026: every idea of the Incubator scored from parts he can read and change
    # (`rouh/incubator_score.py`), in batches, and each new idea as it comes.
    Use("incubator_score", "Genes", "Scoring the Incubator's ideas",
        "Writes each Incubator idea's score parts, impact, confidence, frequency, pain, clarity and "
        "risk, each with a one-line reason, and suggests its stars; never a part or stars you set.",
        purposes=("incubator_score",), claude_code_on_plan=True),
    # Petar, 7 November 2026: titles are too short to grasp an idea, so each is summed up once, in a line,
    # its problem, who it helps, what it looks like in use, its vision, its size and its lookalikes
    # (`rouh/incubator_gist.py`), kept on the idea and never written again on each view.
    Use("incubator_gist", "Genes", "Summing up the Incubator's ideas",
        "Writes each Incubator idea's one-line summary, its problem, who it helps, what it looks like in "
        "use, its vision and size, and names the ideas that are the same; once per idea, never its words.",
        purposes=("incubator_gist",), claude_code_on_plan=True),
    # Petar, 4 November 2026: Trials (`rouh/trials/`). A made-up person tries each change a person will
    # see, one step at a time, on the Smart tier, and the problems they name are matched against the list.
    # Petar, 1 December 2026: "can you move testing trials to claude code please?" Every one of them asks
    # Claude Code on the subscription (`claude_code`), never the per-use API.
    Use("trial_tester", "Genes", "Trials tester",
        "Plays a made-up person trying a change on a phone, one screen at a time: says what it sees, "
        "thinks and does, and every moment that confuses it.",
        purposes=("trial_tester",), **_TRIALS_ON_CLAUDE_CODE),
    Use("trial_matcher", "Genes", "Trials: the same problem again",
        "Says whether a problem a trial found is one already on the list of problems, so it is "
        "counted again instead of written twice.",
        purposes=("trial_matcher",), **_TRIALS_ON_CLAUDE_CODE),
    Use("trial_writer", "Genes", "Trials: writing a new tester",
        "Writes the whole profile of a new made-up tester from one sentence describing them, for you to "
        "read and change before it is kept.",
        purposes=("trial_writer",), **_TRIALS_ON_CLAUDE_CODE),
    Use("trial_discuss", "Genes", "Trials: talking a problem over",
        "Answers you in a problem's discussion on the Trials page, with the problem, its screenshot and "
        "the try it came from in front of it.",
        purposes=("trial_discuss",), **_TRIALS_ON_CLAUDE_CODE),
    Use("trial_step_names", "Genes", "Trials: naming each step",
        "Gives each step of a try a short name for what the tester was doing, such as \"Looking for the "
        "memory link\", once, for a try from before testers named their own steps.",
        purposes=("trial_step_names",), **_TRIALS_ON_CLAUDE_CODE),
    Use("gene_match", "Genes", "Genes for you from the Gene Pool",
        "Picks the Gene Pool's genes and branches that fit how you use Rouh, says why, and may "
        "propose how one should be different for you.",
        purposes=("gene_match",), claude_code_on_plan=True),
    # What strangers write to rouh.land (`rouh/launch_reader.py`, task 196). On Claude Code alone, which is given no tools for
    # it: never Codex, whose question runs beside a shell, and never the per-use API.
    Use("launch_reader", "Genes", "Launch room: preparing answers",
        "Reads one message somebody wrote to rouh.land, with no tools, and prepares an answer for you to read and send.",
        purposes=("launch_reader",), **_TRIALS_ON_CLAUDE_CODE),
    # Petar, 4 December 2026 (task 197): every skill from ClawHub or the Hermes Skills Hub is read
    # once before it is installed, as quoted data; the model can only make the code's verdict
    # stricter (`rouh/skill_checks.py`).
    Use("skill_review", "Genes", "Checking a skill before it is installed",
        "Reads a skill from ClawHub or the Hermes Skills Hub once, as quoted data, before it is "
        "installed, and says whether following it could harm you; it can only make the checks stricter.",
        purposes=("skill_review",), claude_code_on_plan=True),
    # Petar, 26 December 2026: Add another, in each category of Connections (`rouh/new_connection.py`).
    Use("connection_look", "Setting up", "What a new connection takes",
        "Reads what you ask for under Add another in Connections, with no tools, and says what you would get, "
        "how it would connect, what you provide and what might not work, before anything is built.",
        purposes=("connection_look",), claude_code_on_plan=True),
    # Petar, 23 October 2026 (task 141): about a hundred days after its birth a Rouh reads its
    # own history and gives itself a second name, with a short line on why (`rouh/birth.py`).
    Use("second_name", "Genes", "A Rouh's second name",
        "Once in its life, about a hundred days after its birth, reads its own history (counts and "
        "the names of its genes, never a chat) and gives itself a second name with a line on why.",
        purposes=("second_name",), claude_code_on_plan=True),
    # Petar, 8 October 2026: a step of a case marked a false alarm starts a run that fixes
    # the check behind it (`case_fixes.py`), a Claude Code run of the one program.
    Use("case_fix_run", "Mail", "Fixing a false alarm",
        "The run a false alarm on a mail or Telegram case starts: it fixes the check that "
        "stopped it, proves it on the cases you marked, and lands it.",
        can_ask=(ANTHROPIC, LOCAL), needs=LOCAL_RUNS_CAN_NOT, subscription=True, needs_key=False,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    # 25 December 2026: the owner's next message, drafted when work reports back in a chat
    # (`rouh/chief_drafter.py`). All three on the plan he already has, never a paid call.
    Use("greeting_words", "Goals and the brief", "Birthdays: the ready messages",
        "Writes the short message for the birthday or name day of somebody you are close to, for you to copy and "
        "send yourself.", purposes=("greeting_words",), **_TRIALS_ON_CLAUDE_CODE),
    # 1 January 2027: what in the calendar is a trip, and which groups of the packing list fit it (`rouh/travel_read.py`).
    Use("travel_trips", "Goals and the brief", "Travel: trips and what they take",
        "Reads what could be travel in your calendar, only when that changed and only once you use Travel, and says "
        "where you go, when, in what weather, and which groups of your packing list fit. Reads what you paste or "
        "picture for a new trip, and picks the picture of a new thing on the list too.",
        purposes=("travel_trips",), claude_code_on_plan=True),
    Use("present_ideas", "Goals and the brief", "Birthdays: present ideas",
        "The run that looks for present ideas before a birthday in your family. It reads the web and what Rouh "
        "knows of them, and buys nothing.",
        can_ask=(ANTHROPIC, LOCAL), needs=LOCAL_RUNS_CAN_NOT, subscription=True, needs_key=False,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    Use("chief_try", "Chats", "Mini Me: trying a result",
        "The run that opens what a piece of work just finished and uses it as you would, so your next "
        "message is drafted from what is really there. It can save nothing.",
        can_ask=(ANTHROPIC, LOCAL), needs=LOCAL_RUNS_CAN_NOT, subscription=True, needs_key=False,
        fallback="It runs on your own Claude Code sign-in, so it needs no Anthropic key here."),
    Use("chief_draft", "Chats", "Mini Me: drafting your next message",
        "Writes the message you would probably send next when work reports back in a chat, for you to send, "
        "change or ignore.",
        purposes=("chief_draft",), **_TRIALS_ON_CLAUDE_CODE),
    Use("chief_chat", "Chats", "Mini Me: drafting your reply in a chat",
        "Writes the reply you would probably send after each answer in a chat, for you to send, change or ignore.",
        purposes=("chief_chat",), **_TRIALS_ON_CLAUDE_CODE),
    Use("chief_judge", "Chats", "Mini Me: scoring a draft",
        "Compares a draft with what you really said, point by point, without knowing which is which. The number "
        "beside your drafts is worked out from its lists.",
        purposes=("chief_judge",), **_TRIALS_ON_CLAUDE_CODE),
    Use("chief_learn", "Chats", "Mini Me: reading what you did with a draft",
        "When you change a draft, love it or write your own, says which step of the drafting missed and "
        "whether it shows one thing about your taste.",
        purposes=("chief_learn",), **_TRIALS_ON_CLAUDE_CODE),
    # Petar, 21 October 2026, after a contact's email was started on Cheaper, a
    # routed GPT-6 Luna, which read her ask for edit rights as a hard limit on his accounts: the
    # turns of a case are a use of their own, never routed per message (`chatkinds.use_for`).
    Use("case_read", "Mail", "Reading an email or message from somebody else",
        "The turns of an email, Telegram or Slack message from somebody else: reading what they ask "
        "and mapping each ask to what Rouh would do, then starting what is let through. Never "
        "routed per message.", purposes=("turn",)),
    Use("case_ask", "Mail", "Questions about a mail case",
        "The question box on a mail case's trace page.",
        purposes=("case_ask",), claude_code_on_plan=True),
    # Petar, 16 October 2026: promises made in Slack, by him or to him, wait in Decisions
    # (`rouh/slack_promises.py`). Every message Rouh keeps is read, a conversation a call.
    Use("slack_promises", "Slack", "Promises in Slack",
        "Reads new Slack messages for promises made by you or to you, with a deadline, says which "
        "open ones a later message shows kept, and drafts the nudge for one that is late.", purposes=("slack_promises",), claude_code_on_plan=True),
    # Petar, 16 October 2026: a Slack channel linked to a task has its decisions written into the
    # task's notes (`rouh/slack_tasks.py`), a linked channel a call when Slack goes quiet.
    Use("slack_decisions", "Slack", "Decisions in a linked channel",
        "Reads new messages in a Slack channel linked to a task for clear decisions, and writes each "
        "into that task's notes with a link to the message.", purposes=("slack_decisions",), claude_code_on_plan=True),
    Use("goal_split", "Goals and the brief", "Splitting a goal into steps",
        "Writes a goal's plan as its steps.",
        purposes=("goal_split",), claude_code_on_plan=True),
    Use("goal_revise", "Goals and the brief", "Rewriting a goal's step",
        "Rewrites one step of a goal's plan the way it was asked, before it starts.",
        purposes=("goal_step_revise",), claude_code_on_plan=True),
    Use("morning_brief", "Goals and the brief", "Morning brief",
        "Picks the world stories, the AI news and the day in history for the brief, and reads "
        "which Slack messages wait on you.", purposes=("brief_world", "brief_ai", "brief_history", "brief_slack"),
        claude_code_on_plan=True),
    Use("meeting_brief", "Goals and the brief", "What to raise before a meeting",
        "Reads the mail with a meeting's guests from outside, the contract with them and your goals, and says "
        "what to do before it and what to raise with whom, and where you and each guest left things in Slack.", purposes=("meeting_brief", "meeting_slack"), claude_code_on_plan=True),
    # Petar, 9 October 2026: an answer in his own words to which LinkedIn profile is a meeting
    # guest's is read against the candidates, not failed (`meeting_people.read_with_model`).
    Use("meeting_pick_words", "Goals and the brief", "Reading which profile a meeting guest is",
        "Reads an answer in your own words to which LinkedIn profile is a meeting guest's, when "
        "it is not simply a name and a number, and asks back when the words fit more than one.", purposes=("meeting_pick_words",), claude_code_on_plan=True),
    Use("meeting_next", "Goals and the brief", "Work to start after a meeting",
        "Reads a meeting's notes from the meeting library and says which work it calls for that "
        "Rouh can start, waiting in Decisions.", purposes=("meeting_next",), claude_code_on_plan=True),
    # Night 9 of the nightly feature run, 12 October 2026 (`rouh/answered_in_chat.py`).
    Use("answered_in_chat", "Goals and the brief", "Questions you already answered in a chat",
        "Reads a question waiting in Decisions against what you said in your chats since it was "
        "asked, and says when one of your messages already answers it.", purposes=("answered_in_chat",), claude_code_on_plan=True),
    # Petar, 18 October 2026: a question reaches him only when work he asked for has truly
    # stopped without him and the answer is his to give (`rouh/decision_gate.py`).
    Use("decision_gate", "Goals and the brief", "Whether a question needs you",
        "Reads a task's or a goal step's question before it reaches Decisions, and keeps it from "
        "you unless the work truly stopped on it and the answer is yours to give.", purposes=("decision_gate",), claude_code_on_plan=True),
    # Petar, 7 November 2026: "this is not a decision. This is a blocker action I need to do."
    # What waits on him is read once to tell a hands-on action from a choice, and an action's
    # page is written for someone who forgot everything (`rouh/actions.py`).
    # Petar, 25 November 2026 (task 98, gap G11): every pull request to rouh-core reviewed for
    # him in plain words before he decides (`rouh/contributions.py`).
    Use("contribution_review", "Runs and helpers", "Reviewing a pull request",
        "On the Rouh that makes Rouh's releases, reads each pull request sent to rouh-core and "
        "writes your review of it: what it changes, why, what could go wrong, and what Rouh "
        "recommends.", purposes=("contribution_review",), claude_code_on_own=True),
    Use("action_reader", "Goals and the brief", "Whether it is something only you can do",
        "Reads what waits on you once, tells a hands-on step only you can do from a choice, and "
        "writes the action's page: the steps with their links, how Rouh checks it, and the story "
        "so far.", purposes=("action_reader",), claude_code_on_plan=True),
    Use("action_ask", "Goals and the brief", "Questions about something you have to do",
        "Answers a question you ask on an action's page, in place, from what Rouh knows of the "
        "action and the work it holds up.", purposes=("action_ask",), claude_code_on_plan=True),
    # Petar, the evening of 18 October 2026: "No exceptions", Synapse included. Its lab picked
    # its own models per dataset until then (`rouh/synapse/numbers.py`); now each model job is a
    # use here. Its embeddings are not: a dataset's vectors are all one embedding model's, and a
    # question is embedded with that same model, so that stays with the dataset.
    Use("synapse_helper", "Synapse", "Synapse's helper",
        "Writes Synapse's X-rays, finds links and layers, and names the areas of its map.",
        purposes=("synapse_xray", "synapse_tier", "synapse_map_areas",
                  "synapse_layer_thread", "synapse_layer_topic", "synapse_layer_person",
                  "synapse_layer_profile", "synapse_layer_owner",
                  "synapse_explain", "synapse_test_data"), claude_code_on_plan=True, plan_reads=True),
    # Task 217, step 217-02: the sections of a long file were the largest single cost of Synapse ($54 in 30
    # days), so they are a use of their own, to move to a cheaper model once a test shows they read as well.
    Use("synapse_sections", "Synapse", "Synapse's long-file sections",
        "Reads each part of a long file before Synapse's helper reads the whole, thinking little: at its "
        "model's usual level it spent its whole answer thinking and kept about one fact a part.",
        # Measured 4 December 2026 on 15 sections of real files (task 217, step 217-02): Luna at its usual
        # high level kept 1.2 claims a section for $0.0021 and 26 s; at low, 11.5 claims, every quote found
        # in the file, for $0.0012 and 11 s. Minimal and GPT-4.1 nano answered none.
        purposes=("synapse_xray_section",), claude_code_on_plan=True, plan_reads=True),
    Use("synapse_vision", "Synapse", "Synapse's eyes",
        "Reads a picture Synapse keeps (a photo, a screenshot, a scan) into words: what it shows and the text in "
        "it, so it is found and read like any other item.",
        purposes=("synapse_picture",), can_be_off=True, off_said="Pictures filed by name only",
        claude_code_on_plan=True, plan_reads=True),
    Use("synapse_answer", "Synapse", "Synapse's answers",
        "Picks what Synapse recalls for a question and answers it from that.",
        purposes=("synapse_understand", "synapse_answer"), claude_code_on_own=True),
    Use("synapse_decision", "Synapse", "Synapse's decision backend",
        "Synapse's experimental way of deciding by a model's log probabilities.",
        only=OPENAI, needs="It reads log probabilities, which only OpenAI's GPT-4.1 models give.",
        fallback="Without an OpenAI key, Synapse decides with its other backends, which ask "
                 "its helper's model.",
        purposes=("synapse_decide_tier", "synapse_decide_sensitivity", "synapse_decide_seed_rerank",
                  "synapse_decide_checkpoint_shadow")),
    Use("synapse_decisions_api", "Synapse", "OpenAI's Decisions API",
        "The other decision backend Synapse can try: OpenAI's own Decisions API, when this key may use it.",
        only=OPENAI, needs="It is OpenAI's own Decisions API, which takes only GPT-6 Luna.",
        purposes=("synapse_decisions_probe",), decisions=True, effort="none",
        fallback="Without an OpenAI key it does not run, and Synapse uses its other backends."),
    Use("synapse_recall_first", "Synapse", "Automatic recall's first reader",
        "The model that reads each message for what Synapse should recall; the second reader is "
        "asked only when it fails or is slow.",
        purposes=("synapse_recall_pick",)),
    Use("synapse_recall_second", "Synapse", "Automatic recall's second reader",
        "The second of the two models that read a message for what Synapse should recall: asked "
        "only when the first fails or is silent for 8 seconds."),
    Use("synapse_judge", "Synapse", "Judging Synapse's answers",
        "Scores Synapse's answers and citations in its benchmarks, so a change can be measured.",
        purposes=("synapse_judge",), claude_code_on_own=True),
    # Task 85, item 2 (Petar, 20 December 2026): a held-out set nobody tunes against, written by its own job
    # and answered and judged on the owner's own Claude plan only (`synapse/heldout.py` refuses any other road).
    Use("synapse_heldout", "Synapse", "Synapse's held-out test",
        "Writes the sealed held-out questions from the owner's own memory and answers them from what Synapse "
        "finds, so Synapse is measured on questions nobody tuned it for. Only on the owner's Claude plan.",
        purposes=("synapse_heldout",), claude_code_on_own=True),
    Use("synapse_dream", "Synapse", "Dreaming",
        "Proposes what Synapse should change about itself from what it saw, for the gate to test.",
        purposes=("synapse_dream",), claude_code_on_plan=True, plan_reads=True),
    # Petar, the evening of 18 October 2026: double calls are part of Auto.
    Use("double_judge", "Auto", "Judging double calls",
        "With blind comparisons on, a small share of answers nobody is there to judge, that "
        "only say something, is asked of a second model too, and this compares the two and "
        "says which was better. Only that conclusion is counted.", purposes=("double_call",)),
)


BY_ID = {u.id: u for u in USES}

#: Everything that can be locked, changed and reset: the two tiers and every use.
ITEMS = TIERS + tuple(BY_ID)
