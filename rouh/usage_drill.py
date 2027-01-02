"""Drilling into what the models cost: from the month's total down to one call.

Petar, 12 November 2026 (task 182, step 182-01): "I have great charts but drill down is not
possible." And on 15 November 2026: "build the drilldowns so I can try to understand through
them what is going on."

So the orb's stats screen (`rouh/static/app/orb_costs.js`) can be pressed: from the total to a
company, a model, a use, a day, the chat, run or page that started the calls, the calls
themselves, and one call with why it cost what it did. Every level is a question to the log of
every request made of a model (`llm_requests`, `rouh/llmlog.py`), added up in the database
rather than here, because a month is about 600,000 rows.

What a level is
---------------

A level is a period (the last 30 days unless another is asked for) and a list of choices made on the way down (`filters`), and it is split by
one more thing (`by`): the company, the model, the use, the day, or what started the call
("origin"). The screen asks for the next split in `ORDER` unless the person picks another, so
any order down is allowed and the trail says which was taken.

Every level comes with the same period before it (`previous`), so each row can say what grew:
this month so far against the same days of last month, a week against the week before, a day
against the day before, a range against as many days before it.

Pay per use and the subscriptions
---------------------------------

Every row of `llm_requests` was paid per use, at list price: it was sent with one of Rouh's
own API keys. The exception, since 20 December 2026, is a question asked of Claude Code on the
subscription by the LLM service (`llmlog.plan_call`: Trials, and the Incubator, the morning brief
and memory's judge on the owner's own Rouh): its row costs $0, its endpoint is `claude_code`, and
the split by route names it "On your Claude plan". When that plan could not answer, on the owner's own Rouh
the question is asked of Codex on the ChatGPT plan instead (`codex_plan`): endpoint `codex`, also $0, named
"On your ChatGPT plan, through Codex". The Claude Code and Codex runs of the one program are on the subscriptions, and
their tokens are not in this log at all; what Rouh knows of them is that they ran (`run`). So
the top levels count them beside the money, as runs, and never as dollars. A Codex run billed
to the OpenAI key is counted apart, because its cost is per use and is not in this log either.

Whose it is (`AGENTS.md`, "Whose data is it"): the same as `rouh/usage.py`, an administrator
sees the organisation's calls and anybody else their own. The runs table has neither, so only
an administrator is told about runs.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from django.db import connection

from . import clock, costs
from .usage import _money, named
from .wording import w as _w

#: What a level may be split by, in the order the screen goes down unless told otherwise.
ORDER = ("purpose", "provider", "model", "day", "origin", "person")

#: Every one of them as the screen says it.
DIMS = {"provider": "Company", "model": "Model", "purpose": "Use", "day": "Day",
        "origin": "Chat, job or page", "hour": "Hour", "why": "Why no price",
        "source": "Memory source", "item": "Item",
        # Whose message the call answered: the owner, each person a page is shared with, each public link
        # (`rouh/rooms.py`, `rouh/guest_caps.py`; Petar's brief of 23 November 2026, point 6).
        "person": "Person",
        # How a guest's work ran (`rouh/guest_requests.py`, Petar, 11 December 2026): a quick change in their own
        # turn, or a larger one on the paid API, on their own subscription, or on the owner's once he approved it.
        "route": "Route"}

#: The route of a call, for the split by route: a boxed job's route is kept in `source`.
ROUTE_SQL = r"""(CASE WHEN endpoint = 'claude_code' THEN 'plan' WHEN endpoint = 'codex' THEN 'codex_plan' WHEN purpose = 'guest_job' THEN source
  WHEN purpose = 'askai' THEN 'quick' ELSE '~other' END)"""
ROUTE_NAMES = {"quick": "Quick changes and answers (paid API)", "api": "Larger requests on the paid API",
               "guest_subscription": "Larger requests on their own Claude subscription (not billed to you)",
               "owner_approved": "Larger requests you approved, on your subscription (not billed per use)",
               # A question asked of Claude Code on the subscription (`llmlog.plan_call`, 20 December 2026).
               "plan": "On your Claude plan, through Claude Code ($0 per use)",
               # The same question asked of Codex on the ChatGPT plan when the Claude plan could not answer
               # (`codex_plan`, task 182, 20 December 2026): on the owner's own Rouh only.
               "codex_plan": "On your ChatGPT plan, through Codex ($0 per use)",
               "~other": "Everything else, paid per use"}

#: Which source fed a memory call (Petar, 23 November 2026, task 182, step 182-15: "can we split it by source
#: so we can make that analysis at a later time?"), from the two columns `rouh/synapse/feeds.py` fills. A
#: memory call from before has none ("~none", "Source not recorded"); a call that is not Memory's is "~not".
SOURCE_SQL = r"""(CASE WHEN source <> '' THEN source
  WHEN purpose LIKE 'synapse%%' THEN '~none' ELSE '~not' END)"""
#: And the item it was working on, by its own key: a file's path, a task, a chat, a thread; "~" for none.
ITEM_SQL = "(CASE WHEN source_key <> '' THEN source_key ELSE '~' END)"
#: What a split by item says of a call that worked on no one item.
NO_ITEM = "No one item (a question, a night's dreaming, the map)"

#: Why a call has no price, as the log lets it be worked out (`llmlog`, `costs.request_cost`):
#: a call that failed, was stopped, was lost in a restart or is still waiting has no usage to
#: price; a company that sent no token counts has none either; anything else is a model missing
#: from the price list.
#: A call "sent" is still waiting for its answer; one "lost" was sent by a Rouh that stopped before its
#: answer came (`llmlog.mark_lost`, since 18 November 2026; until then those stayed "sent" for good).
WHY_SQL = r"""(CASE
  WHEN status = 'sent' THEN 'waiting'
  WHEN status = 'lost' THEN 'lost'
  WHEN status = 'error' THEN 'failed'
  WHEN status = 'stopped' THEN 'stopped'
  WHEN input_tokens = 0 AND output_tokens = 0 AND cache_read_tokens = 0 AND cache_write_tokens = 0 THEN 'no_tokens'
  ELSE 'no_price' END)"""

#: Each reason in words.
WHY = {"waiting": "Still waiting for its answer",
       "lost": "Lost in a restart: Rouh stopped before the answer came",
       "failed": "The call failed, so nothing to price",
       "stopped": "Stopped half way, before the usage came",
       "no_tokens": "The company sent no token counts",
       "no_price": "The model has no price in the model template or Rouh's own list"}

# --- what the calls with no price most likely cost ------------------------------------------------
#
# Petar, 18 November 2026 (task 182, step 182-05): beside "Not priced", "about $X not counted", worked
# out the way that page did it. Each call with no price is given the average price of the calls of the
# same use on the same model that did finish (for one that timed out or ran long before it was stopped,
# the average of the slow ones, a minute or more), and is then counted in full where the company most
# likely charged (lost in a restart, timed out, dropped half way, stopped after a minute), at half
# where nobody can tell (stopped early, an answer with no counts, OpenAI's 520, a stream that failed
# part way), and not at all where the call never reached the model (no connection, refused, too busy).

#: How likely the company charged for a call with no price: 1, 0.5 or 0.
CHARGED_SQL = r"""(CASE
  WHEN status IN ('lost', 'sent') THEN 1.0
  WHEN status = 'error' AND http_status IS NULL AND (error LIKE 'ConnectError%%' OR error LIKE 'ConnectTimeout%%'
       OR error LIKE 'PoolTimeout%%' OR error LIKE 'UnsupportedProtocol%%') THEN 0.0
  WHEN status = 'error' AND http_status IS NULL THEN 1.0
  WHEN status = 'error' AND http_status IN (200, 520) THEN 0.5
  WHEN status = 'error' THEN 0.0
  WHEN status = 'stopped' AND coalesce(duration_ms, 0) >= 60000 THEN 1.0
  ELSE 0.5 END)"""

#: Whether a call ran long enough that the slow calls' average is the fairer one.
SLOW_SQL = r"""((status = 'error' AND http_status IS NULL AND error LIKE 'ReadTimeout%%')
  OR (status = 'stopped' AND coalesce(duration_ms, 0) >= 60000))"""

#: How far back the finished calls whose average is used reach, from the end of the period.
AVERAGE_DAYS = 90
#: A slow call takes at least this long.
SLOW_MS = 60000
#: The model of a call, as `_expr("model")` says it, of the finished calls (`r`) the average is taken of.
R_MODEL = "(CASE WHEN r.model <> '' THEN r.model ELSE r.served_model END)"

#: Every token of a call, read or written, for the view of the calls with no price.
TOKENS_SQL = "(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens)"

#: The periods the screen offers. A range is any two days, both included. "days30" is the
#: rolling 30 days ending on a day, today included (Petar, 18 November 2026: "a 30 day
#: running cost, not just day/week/month").
PERIODS = ("day", "week", "month", "days30", "range")

#: How many days the rolling period is (`days30`).
ROLLING = 30

#: How many rows a level lists before it adds the rest up in one line.
ROWS = 40
#: How many calls one page of the list of calls has.
CALLS = 50
#: The longest range that may be asked for.
MOST_DAYS = 400

#: The companies, as a person knows them.
PROVIDERS = {"anthropic": "Anthropic", "openai": "OpenAI", "voyage": "Voyage AI",
             "google": "Google", "xai": "xAI"}

#: Every use the log writes down, in the words the person would use (`purpose`). Anything not
#: here is said from its own name with its underscores gone, so a new use is never hidden.
USES = {
    "turn": "Rouh's chat replies",
    "subagent": "Helpers inside a chat",
    "router": "Choosing the model for a message",
    "router_decisions": "Choosing the model for a message",
    "router_question": "Choosing the model for a message",
    "chat_title": "Naming chats",
    "filing": "Filing new tasks",
    "task_icon": "Task icons",
    "picture": "Drawing pictures",
    "picture_prompt": "Describing pictures to draw",
    "reminder_title": "Naming reminders",
    "reminder_words": "Reading reminders",
    "heartbeat_check": "Rouh's wake-up check",
    "askai": "Ask AI on pages",
    "comment_pass": "Answering page comments",
    "page_define": "Explaining a passage on a page",
    "page_listen": "Reading a page aloud",
    "source_check": "Checking a page's sources",
    "triage": "Reading Gene therapy reports",
    "run_summary": "Summing up runs",
    "plain_report": "Writing job reports in plain words",
    "outdated_runs": "Finding outdated jobs in Active",
    "dream_read": "Choosing the scene of a dream's picture",
    "dream_look": "Checking a dream's picture",
    "dream_talk": "Exploring a dream",
    "dream_plan": "Planning a talk about a dream",
    "dream_recall": "What to look up for a talk about a dream",
    "dream_person": "Who you are, for your therapist",
    "dream_reading": "Bringing a talk about a dream together",
    "notion_read": "Reading pages from Notion, when you press for it",
    "notion_map": "Finding out what your Notion is",
    "job_request": "Jobs asking Rouh for things",
    "his_word": "Checking whether you already asked",
    "case_ask": "Questions about a mail case",
    "case_read": "Reading mail from other people",
    "reply_check": "Checking replies before sending",
    "reply_status": "Checking whether mail was answered",
    "mail_look": "Looking through mail",
    "slack_promises": "Finding promises in Slack",
    "slack_decisions": "Finding decisions in Slack",
    "brief_world": "Morning brief: the world",
    "brief_ai": "Morning brief: AI news",
    "brief_history": "Morning brief: this day in history",
    "brief_slack": "Morning brief: Slack",
    "meeting_brief": "Preparing for meetings",
    "meeting_slack": "Preparing for meetings: Slack",
    "meeting_next": "Work to start after a meeting",
    "meeting_pick_words": "Recognising meeting guests",
    "answered_in_chat": "Questions you already answered",
    "decision_gate": "Whether a question needs you",
    "action_reader": "Whether only you can do something",
    "action_ask": "Questions about your to-dos",
    "goal_split": "Splitting goals into steps",
    "goal_step_revise": "Rewriting goal steps",
    "control_room": "Control Room headlines",
    "gene_question": "Questions about a gene",
    "gene_writer": "Writing the gene log",
    "gene_eval": "Judging how useful a gene is",
    "gene_match": "Matching genes from the Gene Pool",
    "launch_reader": "Preparing answers in the launch room",
    "incubator_score": "Scoring Incubator ideas",
    "incubator_gist": "Summing up Incubator ideas",
    "trial_tester": "Trials: the tester",
    "trial_matcher": "Trials: spotting repeated problems",
    "trial_writer": "Trials: writing testers",
    "trial_discuss": "Trials: talking problems over",
    "trial_step_names": "Trials: naming steps",
    "chief_draft": "Mini Me: drafting your next message",
    "chief_chat": "Mini Me: drafting your reply in a chat",
    "chief_judge": "Mini Me: scoring a draft",
    "chief_learn": "Mini Me: reading what you did with a draft",
    "second_name": "Naming a Rouh",
    "double_call": "Judging double calls",
    "provider_check_anthropic": "Checking Anthropic is back",
    "provider_check_openai": "Checking OpenAI is back",
    "key_check_anthropic": "Checking a new Anthropic key",
    "key_check_openai": "Checking a new OpenAI key",
    "key_check_google": "Checking a new Google key",
    "synapse_xray": "Memory: reading new items (X-ray)",
    "synapse_xray_section": "Memory: reading long items in parts",
    "synapse_tier": "Memory: sorting items",
    "synapse_map_areas": "Memory: mapping areas",
    "synapse_layer_thread": "Memory: following threads",
    "synapse_layer_topic": "Memory: finding topics",
    "synapse_layer_person": "Memory: profiles of people",
    "synapse_layer_profile": "Memory: profiles of people",
    "synapse_explain": "Memory: explaining a link",
    "synapse_test_data": "Memory: making test data",
    "synapse_understand": "Memory: understanding a question",
    "synapse_answer": "Memory: answering a question",
    "synapse_judge": "Memory self-test judge",
    "synapse_chat_recall_judge": "Memory self-test judge: chat recall",
    "synapse_chat_recall_answer": "Memory self-test: chat recall answers",
    "synapse_bench_facts": "Memory self-test: facts",
    "synapse_recall_pick": "Memory: recalling for a chat",
    "synapse_dream": "Memory: dreaming at night",
    "synapse_embed_passages": "Memory: search fingerprints of items",
    "synapse_embed_xray": "Memory: search fingerprints of X-rays",
    "synapse_embed_layer": "Memory: search fingerprints of threads",
    "synapse_embed_query": "Memory: search fingerprints of questions",
    "synapse_message_seeds": "Memory: search fingerprints of messages",
    "synapse_topic_match": "Memory: matching topics",
    "synapse_decide_tier": "Memory decisions: sorting",
    "synapse_decide_sensitivity": "Memory decisions: how private",
    "synapse_decide_seed_rerank": "Memory decisions: ranking",
    "synapse_decide_link_screen": "Memory decisions: links",
    "synapse_decide_contradiction_screen": "Memory decisions: contradictions",
    "synapse_decide_checkpoint_shadow": "Memory decisions: checkpoints",
    "synapse_decisions_probe": "Memory decisions: testing the service",
}


def use_named(purpose: str) -> str:
    """A use as the person says it: "Rouh's chat replies", never "turn"."""
    if not purpose:
        return "Not named by the code that sent it"
    if purpose in USES:
        return _w(USES[purpose])
    words = purpose.replace("_", " ").strip()
    if words.startswith("synapse "):
        words = "Memory: " + words[len("synapse "):]
    return words[:1].upper() + words[1:]


def provider_named(provider: str) -> str:
    return PROVIDERS.get(provider or "", (provider or "Not said").capitalize())


# --- what started a call --------------------------------------------------------------------

#: What started a call, worked out in the database from what the log keeps: the chat it was
#: made in, else the job, run, page, memory item or thing it was about, else nothing.
ORIGIN_SQL = r"""(CASE
  WHEN session_id <> '' THEN 'chat:' || session_id
  WHEN subject ~ '^job [0-9a-f]{6,}$' THEN 'run:' || substr(subject, 5)
  WHEN purpose IN ('run_summary', 'plain_report') AND subject ~ '^[0-9a-f]{8}$' THEN 'run:' || subject
  WHEN subject = 'synapse' THEN ''
  WHEN subject ~ '^synapse/[0-9a-f-]{36}' THEN substring(subject from '^synapse/[0-9a-f-]{36}')
  WHEN subject ~ '^trial [0-9]+' THEN substring(subject from '^trial [0-9]+')
  ELSE regexp_replace(subject, ' [(]thread [0-9]+[)]$', '') END)"""

_PAGE = re.compile(r"^[a-z0-9_-]+(/[^/\s]+){2,}$")
_MEMORY = re.compile(r"^synapse/[0-9a-f-]{36}$")


def _page_name(path: str) -> str:
    """A workspace page as the person knows it: its task's or step's number and name."""
    parts = [p for p in path.split("/") if p]
    folders = [p for p in parts if re.match(r"^\d+(-\d+)?\.", p)]
    last = folders[-1] if folders else re.sub(r"\.(html|md)$", "", parts[-1] if parts else path)
    m = re.match(r"^(\d+(?:-\d+)?)\.(.*)$", last)
    if m:
        name = f"Page {m.group(1)}: {m.group(2).replace('-', ' ')}"
    else:
        name = "Page: " + last.replace("-", " ")
    page = parts[-1] if parts else ""
    if page.endswith((".html", ".md")) and page not in ("index.html", "index.md"):
        name += f" ({re.sub(r'[.](html|md)$', '', page).replace('-', ' ')})"
    return name


def origin_named(key: str, known: dict) -> dict:
    """What started a call, as the screen says it, and where it is when it has an address.
    `known` holds the titles of the chats, runs and memories among the keys (`_titles`)."""
    if not key:
        return {"name": "Not linked to a chat, job or page", "kind": "none", "link": ""}
    title = known.get(key)
    if key.startswith("chat:"):
        cid = key[5:]
        return {"name": f"Chat: {title}" if title else "A chat with no title", "kind": "chat",
                "link": f"/chat/{cid}"}
    if key.startswith("run:"):
        rid = key[4:]
        return {"name": f"Job: {title}" if title else f"Job {rid}", "kind": "run",
                "link": f"/run/{rid}"}
    if _MEMORY.match(key):
        return {"name": f"Memory: {title}" if title else "A memory no longer there", "kind": "memory",
                "link": "/" + key}
    if _PAGE.match(key):
        return {"name": _page_name(key), "kind": "page",
                "link": "/task/" + re.sub(r"/index(\.html)?$", "", key)}
    m = re.match(r"^task-(\d+)$", key)
    if m:
        return {"name": f"{_w("Task ")}{m.group(1)}", "kind": "task", "link": ""}
    m = re.match(r"^INC-(\d+)$", key)
    if m:
        return {"name": f"Incubator idea {m.group(1)}", "kind": "idea", "link": ""}
    if key.startswith("feedback "):
        return {"name": "A Gene therapy report", "kind": "feedback", "link": ""}
    m = re.match(r"^(decision|gene|trial) (\d+)", key)
    if m:
        return {"name": f"{m.group(1).capitalize()} {m.group(2)}", "kind": m.group(1), "link": ""}
    return {"name": key[:1].upper() + key[1:80], "kind": "other", "link": ""}


#: A title's leading emoji or symbols, which chats are given: the screen names the chat in words.
_LEADING = re.compile(r"^[^\w(\[\"'«]+", re.UNICODE)


def _plain(title: str) -> str:
    return _LEADING.sub("", title or "").strip() or (title or "")


def _titles(keys, org_id: str) -> dict:
    """The titles of the chats, runs and memories among these keys, by key, in three queries."""
    from .models import Chat, Run

    keys = [k for k in keys if k]
    chat_ids = [k[5:] for k in keys if k.startswith("chat:")]
    run_ids = [k[4:] for k in keys if k.startswith("run:")]
    set_ids = [k[8:] for k in keys if _MEMORY.match(k)]
    out = {}
    if chat_ids:
        chats = Chat.objects.filter(id__in=chat_ids).values_list("id", "title")
        out.update({f"chat:{i}": _plain(t) for i, t in chats if t})
    if run_ids:
        out.update({f"run:{i}": t for i, t in Run.objects.filter(id__in=run_ids).values_list("id", "title") if t})
    if set_ids:
        for i, name, owner in _rows("SELECT id::text, name, owner_name FROM synapse.dataset"
                                    " WHERE id::text = ANY(%s) AND org_id = %s", [set_ids, org_id]):
            out[f"synapse/{i}"] = f"{name} ({owner})" if owner and owner not in (name or "") else name
        # A memory deleted with the login it was kept for (18 November 2026, migration 0260): the call log
        # keeps its calls as history, and the screen names whose it was.
        gone = [i for i in set_ids if f"synapse/{i}" not in out]
        if gone:
            for i, owner in _rows("SELECT id::text, owner_name FROM synapse.gone_dataset"
                                  " WHERE id::text = ANY(%s) AND org_id = %s", [gone, org_id]):
                out[f"synapse/{i}"] = f"Deleted login ({owner})" if owner else "Deleted login"
    return out


# --- the period -----------------------------------------------------------------------------

def _day(text: str | None, fallback: date) -> date:
    try:
        return date.fromisoformat(str(text)) if text else fallback
    except ValueError:
        raise Refused("a day is written 2026-11-15")


class Refused(ValueError):
    """A question the screen should not have asked, said in words."""


def period_of(kind: str, at: str | None, start: str | None, end: str | None, zone) -> dict:
    """The period asked for and the one before it, as days on the person's clock.

    A period that reaches past today stops at today, and the one before it is then as long as
    what is left of it, so this month so far is set against the same days of last month.
    """
    today = datetime.now(zone).date()
    # The last 30 days is where the screen starts (Petar, 18 November 2026).
    kind = kind if kind in PERIODS else "days30"
    if kind == "range":
        first, last = _day(start, today - timedelta(days=29)), _day(end, today)
        if last < first:
            first, last = last, first
        if (last - first).days >= MOST_DAYS:
            raise Refused(f"a range is at most {MOST_DAYS} days")
        length = (last - first).days + 1
        before_last = first - timedelta(days=1)
        before_first = before_last - timedelta(days=length - 1)
        return _said(kind, first, last, before_first, before_last, today)
    pivot = _day(at, today)
    if kind == "days30":
        # The 30 days ending on the day asked for, against the 30 just before them.
        last = min(pivot, today)
        first = last - timedelta(days=ROLLING - 1)
        before_last = first - timedelta(days=1)
        before_first = before_last - timedelta(days=ROLLING - 1)
        return _said(kind, first, last, before_first, before_last, today)
    if kind == "day":
        first = last = pivot
        before_first = before_last = pivot - timedelta(days=1)
    elif kind == "week":
        first = pivot - timedelta(days=pivot.weekday())
        last = first + timedelta(days=6)
        before_first = first - timedelta(days=7)
        before_last = before_first + timedelta(days=6)
    else:
        first = pivot.replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        before_last = first - timedelta(days=1)
        before_first = before_last.replace(day=1)
    if last > today >= first:
        # So far: the period before it is cut to the same number of days.
        last = today
        if kind != "day":
            before_last = min(before_last, before_first + (last - first))
    return _said(kind, first, last, before_first, before_last, today)


def _words(first: date, last: date) -> str:
    def one(d: date, year: bool) -> str:
        return d.strftime("%a %-d %b") + (d.strftime(" %Y") if year else "")
    if first == last:
        return one(first, first.year != date.today().year)
    if first.day == 1 and (last + timedelta(days=1)).day == 1 and first.month == last.month:
        return first.strftime("%B %Y")
    same_year = first.year == last.year
    return f"{first.strftime('%-d %b') + ('' if same_year else first.strftime(' %Y'))} to {last.strftime('%-d %b %Y')}"


def _short(first: date, last: date) -> str:
    """Two days without their year when both are this year: "19 Oct to 18 Nov"."""
    if first.year == last.year == date.today().year:
        return f"{first.strftime('%-d %b')} to {last.strftime('%-d %b')}"
    return _words(first, last)


def _said(kind, first, last, before_first, before_last, today) -> dict:
    said = _words(first, last)
    if kind == "month" and last == today and first.day == 1 and first != today:
        said = first.strftime("%B %Y") + " so far"
    elif kind == "week" and last == today:
        said = f"This week so far, {_words(first, last)}"
    elif kind == "day" and first == today:
        said = "Today, " + _words(first, last)
    elif kind == "days30":
        said = (f"The last {ROLLING} days ({_short(first, last)})" if last == today
                else f"The {ROLLING} days from {_words(first, last)}")
    return {"kind": kind, "from": first.isoformat(), "to": last.isoformat(), "said": said,
            "before_from": before_first.isoformat(), "before_to": before_last.isoformat(),
            "before_said": _words(before_first, before_last),
            "days": (last - first).days + 1, "today": today.isoformat(),
            "is_now": last == today}


def _bounds(first: str, last: str, zone) -> tuple[float, float]:
    a = datetime.combine(date.fromisoformat(first), datetime.min.time(), zone)
    b = datetime.combine(date.fromisoformat(last) + timedelta(days=1), datetime.min.time(), zone)
    return a.timestamp(), b.timestamp()


# --- the question to the log ----------------------------------------------------------------

def _expr(dim: str, zone_name: str) -> tuple[str, list]:
    """The SQL for one thing a level can be split by, and its parameters."""
    if dim == "provider":
        return "provider", []
    if dim == "model":
        return "(CASE WHEN model <> '' THEN model ELSE served_model END)", []
    if dim == "purpose":
        return "purpose", []
    if dim == "day":
        return "to_char(to_timestamp(started_at) AT TIME ZONE %s, 'YYYY-MM-DD')", [zone_name]
    if dim == "hour":
        return "to_char(to_timestamp(started_at) AT TIME ZONE %s, 'HH24')", [zone_name]
    if dim == "origin":
        return ORIGIN_SQL, []
    if dim == "why":
        return WHY_SQL, []
    if dim == "source":
        return SOURCE_SQL, []
    if dim == "item":
        return ITEM_SQL, []
    if dim == "person":
        return "user_id", []
    if dim == "route":
        return ROUTE_SQL, []
    raise Refused(f"a level is split by one of {', '.join(ORDER)}")


def _where(who, windows, filters: dict, zone_name: str, unpriced: bool = False) -> tuple[str, list]:
    """The rows of this person's in these stretches of time, `(start, end)` in epoch seconds,
    that match every choice made on the way down; only the calls with no price when asked."""
    sql = ["org_id = %s", "(" + " OR ".join(["(started_at >= %s AND started_at < %s)"] * len(windows)) + ")"]
    if unpriced:
        sql.append("cost_usd IS NULL")
    args: list = [who.org_id] + [t for w in windows for t in w]
    if not who.is_admin:
        sql.append("user_id = %s")
        args.append(who.user_id)
    for dim, value in filters.items():
        if dim == "day":
            continue  # the day is the period itself
        expr, more = _expr(dim, zone_name)
        sql.append(f"{expr} = %s")
        args += more + [value]
    return " AND ".join(sql), args


def _rows(sql: str, args: list) -> list[tuple]:
    with connection.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def _filters_of(asked: dict) -> dict:
    # In the order they were made, which is the order of the trail.
    out = {}
    for dim, value in asked.items():
        if dim in (*ORDER, "hour", "why", "source", "item") and value is not None and value != "":
            out[dim] = str(value)
    if "hour" in out and "day" not in out:
        raise Refused("an hour is always of a day")
    if "item" in out and "source" not in out:
        raise Refused("an item is always of a memory source")
    return out


def _default_by(filters: dict, left: list[str]) -> str:
    """The split a level gets when none is asked for: inside Memory, its source and then its items; otherwise
    the next in `ORDER` (`orb_costs.js`, `ouNext`, says the same)."""
    if "source" in left and str(filters.get("purpose") or "").startswith("synapse"):
        return "source"
    if "item" in left and filters.get("source") not in (None, "~not"):
        return "item"
    if "route" in left and "person" in filters:
        return "route"
    return next((d for d in left if d in ORDER), left[0] if left else "")


def _zone_name(zone) -> str:
    return getattr(zone, "key", None) or str(zone)


def _sum(cost) -> float:
    return float(cost or 0)


def _calls_said(n) -> str:
    return f"{int(n or 0):,} call" + ("" if n == 1 else "s")


def _change(now: float, before: float, began_after: bool, calls: bool = False) -> dict:
    """What grew, in words and in dollars (or in calls, for the calls with no price), or
    nothing to say when there was no before."""
    if began_after:
        return {"said": "no log before this", "delta": None, "pct": None, "dir": "none"}
    delta = now - before
    if abs(delta) < 0.005:
        return {"said": "about the same", "delta": 0.0, "pct": 0, "dir": "same"}
    pct = None if before <= 0 else round(delta / before * 100)
    arrow = "up" if delta > 0 else "down"
    amount = _calls_said(abs(int(delta))) if calls else costs.money(abs(delta))
    said = f"{arrow} {amount}"
    if pct is not None and abs(pct) < 1000:
        said += f" ({abs(pct)}%)"
    elif before <= 0:
        said = f"new, {amount}"
    return {"said": said, "delta": delta, "pct": pct, "dir": arrow}


def _began(who) -> float | None:
    from .usage import everything

    first = everything(who).order_by("started_at").values_list("started_at", flat=True).first()
    return first


def _plans(who, lo: float, hi: float) -> dict | None:
    """The runs the subscriptions paid for in the period: counted, never priced."""
    if not who.is_admin:
        return None
    from .models import Run

    runs = Run.objects.filter(started_at__gte=lo, started_at__lt=hi)
    # A run on a model of your own server is paid by nobody, and its calls are in the log at $0
    # (`rouh/local_runs.py`), so no plan is said to pay for it.
    claude = runs.filter(agent="claude").exclude(model__startswith="local/").count()
    codex = runs.filter(agent="codex").count()
    keyed = runs.filter(agent="codex", detail__startswith="Codex, billed to the OpenAI API key").count()
    return {"claude": claude, "codex": codex - keyed, "codex_on_key": keyed}


def level(who, *, period: str = "days30", at: str | None = None, start: str | None = None,
          end: str | None = None, by: str | None = None, unpriced: bool = False, **asked) -> dict:
    """One level of the drill-down: the period, the trail, the total against the period before,
    a row for each thing it splits into, the chart by day (or by hour, for one day), and on the
    top levels the runs the subscriptions paid for.

    With `unpriced`, only the calls with no price are counted (Petar, 18 November 2026: "show
    us ONLY the calls without price. so I can drill in the same way"): dollars mean nothing
    there, so everything is measured in calls, with their tokens beside them, and the level
    may also be split by why a call has no price."""
    zone = clock.zone_of(who)
    zone_name = _zone_name(zone)
    filters = _filters_of(asked)
    if "why" in filters and not unpriced:
        raise Refused("why a call has no price is asked only of the calls with no price")
    if "day" in filters:
        span = period_of("day", filters["day"], None, None, zone)
    else:
        span = period_of(period, at, start, end, zone)
    chosen = set(filters)
    left = [d for d in ORDER + (("why",) if unpriced else ()) + ("source", "route")
            + (("item",) if "source" in filters else ()) if d not in chosen
            and not (d == "day" and span["days"] == 1)]
    if by is None or by == "":
        by = _default_by(filters, left)
    if by and by not in left:
        raise Refused(f"this level cannot be split by {by}")

    lo, hi = _bounds(span["from"], span["to"], zone)
    if "hour" in filters:
        h = int(filters["hour"])
        lo, hi = lo + h * 3600, lo + (h + 1) * 3600
    blo, bhi = _bounds(span["before_from"], span["before_to"], zone)
    if "hour" in filters:
        h = int(filters["hour"])
        blo, bhi = blo + h * 3600, blo + (h + 1) * 3600
    # The period and the one before it, in one question: everything before `lo` is the before.
    where, args = _where(who, [(blo, bhi), (lo, hi)], filters, zone_name, unpriced)
    began = _began(who)
    # Nothing was logged in the period before, so there is nothing to compare with; or the log
    # began part way through it.
    began_after = began is None or began >= bhi
    before_partial = not began_after and began > blo

    rows: list[dict] = []
    more = None
    if by:
        expr, eargs = _expr(by, zone_name)
        got = _rows(
            f"SELECT {expr} AS k,"
            " SUM(CASE WHEN started_at >= %s THEN cost_usd END),"
            " COUNT(*) FILTER (WHERE started_at >= %s),"
            " COUNT(*) FILTER (WHERE started_at >= %s AND cost_usd IS NULL),"
            " SUM(CASE WHEN started_at < %s THEN cost_usd END),"
            " COUNT(*) FILTER (WHERE started_at < %s),"
            f" SUM(CASE WHEN started_at >= %s THEN {TOKENS_SQL} END)"
            f" FROM llm_requests WHERE {where} GROUP BY 1",
            eargs + [lo, lo, lo, lo, lo, lo] + args)
        got = [g for g in got if g[2]]  # in the period itself, not only the one before
        if unpriced:
            got.sort(key=lambda g: (-g[2], -int(g[6] or 0), str(g[0])))
        else:
            got.sort(key=lambda g: (-_sum(g[1]), -g[2], str(g[0])))
        keys = [g[0] for g in got[:ROWS]]
        known = (_titles(keys, who.org_id) if by == "origin" else _item_titles(keys, who) if by == "item" else
                 people_named(keys, who) if by == "person" else {})
        for k, cost, calls, nopay, bcost, bcalls, tokens in got[:ROWS]:
            k = k or ""
            cost, bcost = _sum(cost), _sum(bcost)
            row = {"key": k, "cost": cost, "said": _money(cost) if calls > nopay else "not priced",
                   "calls": calls, "unpriced": nopay, "before": bcost, "before_calls": bcalls,
                   "tokens": int(tokens or 0),
                   "change": (_change(calls, bcalls, began_after, calls=True) if unpriced
                              else _change(cost, bcost, began_after)),
                   **_per_call(cost, calls - nopay)}
            row.update(_row_name(by, k, known))
            rows.append(row)
        rest = got[ROWS:]
        if rest:
            cost = sum(_sum(g[1]) for g in rest)
            more = {"count": len(rest), "cost": cost, "said": _money(cost),
                    "calls": sum(g[2] for g in rest)}

    total_cost, total_calls, total_unpriced, before_cost, before_calls, total_tokens = _rows(
        "SELECT SUM(CASE WHEN started_at >= %s THEN cost_usd END),"
        " COUNT(*) FILTER (WHERE started_at >= %s),"
        " COUNT(*) FILTER (WHERE started_at >= %s AND cost_usd IS NULL),"
        " SUM(CASE WHEN started_at < %s THEN cost_usd END),"
        " COUNT(*) FILTER (WHERE started_at < %s),"
        f" SUM(CASE WHEN started_at >= %s THEN {TOKENS_SQL} END)"
        f" FROM llm_requests WHERE {where}", [lo, lo, lo, lo, lo, lo] + args)[0]
    total_cost, before_cost = _sum(total_cost), _sum(before_cost)

    # The calls on a model no price list has (Petar, 18 November 2026): said by name on the
    # screen, rather than counted as nothing.
    # And what they most likely cost, so the total is never silently short (`not_counted`).
    gap = not_counted(who, where, args, lo, hi, zone_name) if total_unpriced else None

    missing = _rows(
        f"SELECT {_expr('model', zone_name)[0]}, COUNT(*) FROM llm_requests"
        f" WHERE {where} AND started_at >= %s AND cost_usd IS NULL AND {WHY_SQL} = 'no_price'"
        " GROUP BY 1 ORDER BY 2 DESC, 1", args + [lo])
    no_price = {"calls": sum(int(n) for _, n in missing),
                "models": [{"model": m or "", "name": named(m or "") if m else "an unnamed model",
                            "calls": int(n)} for m, n in missing]}

    series = _series(who, span, filters, by, rows, zone, zone_name, unpriced)
    plans = _plans(who, lo, hi) if not ({"model", "purpose", "origin", "hour", "source", "item"} & chosen) else None
    if plans is not None and filters.get("provider") not in (None, "anthropic", "openai"):
        plans = None
    if plans is not None and filters.get("provider") == "anthropic":
        plans = {"claude": plans["claude"], "codex": 0, "codex_on_key": 0}
    elif plans is not None and filters.get("provider") == "openai":
        plans = {"claude": 0, "codex": plans["codex"], "codex_on_key": plans["codex_on_key"]}

    trail = _trail(who, filters)

    if unpriced:
        total_said, before_said = _calls_said(total_calls), _calls_said(before_calls)
        change = _change(total_calls, before_calls, began_after, calls=True)
    else:
        total_said = _money(total_cost) if total_calls > total_unpriced or not total_calls else "not priced"
        before_said = _money(before_cost)
        change = _change(total_cost, before_cost, began_after)
    return {
        "period": span,
        "unpriced": unpriced,
        "trail": trail,
        "by": by,
        "by_said": DIMS.get(by, ""),
        "can_split": [{"dim": d, "said": DIMS[d]} for d in left],
        "total": {"cost": total_cost, "said": total_said,
                  "calls": total_calls, "unpriced": total_unpriced, "tokens": int(total_tokens or 0),
                  "no_price": no_price, "not_counted": gap,
                  **_per_call(total_cost, total_calls - total_unpriced)},
        "before": {"cost": before_cost, "said": before_said, "calls": before_calls,
                   "partial": before_partial, "none": began_after},
        "change": change,
        "rows": rows,
        "more": more,
        "caps": caps_for(who, [r["key"] for r in rows]) if by == "person" else None,
        "series": series,
        "plans": plans,
        "began": datetime.fromtimestamp(began, zone).date().isoformat() if began else None,
        "whose": "organisation" if who.is_admin else "yours",
        "currency": "USD",
    }


def not_counted(who, where: str, args: list, lo: float, hi: float, zone_name: str) -> dict:
    """What the calls with no price at this level most likely cost, and the most they could have:
    `{"usd", "most", "said", "calls", "estimated"}` (`CHARGED_SQL`, `SLOW_SQL`). Calls whose use and
    model never finished in the `AVERAGE_DAYS` before the end of the period have nothing to go by and
    are left out of the dollars (`estimated` counts the ones that were not)."""
    model = _expr("model", zone_name)[0]
    got = _rows(
        "WITH miss AS ("
        f" SELECT purpose, {model} AS m, {CHARGED_SQL} AS w, {SLOW_SQL} AS slow, COUNT(*) AS n"
        f" FROM llm_requests WHERE {where} AND started_at >= %s AND cost_usd IS NULL GROUP BY 1, 2, 3, 4),"
        " pairs AS (SELECT DISTINCT purpose, m FROM miss),"
        " paid AS ("
        f" SELECT r.purpose, {R_MODEL} AS m,"
        "  AVG(r.cost_usd) AS avg_all, AVG(r.cost_usd) FILTER (WHERE r.duration_ms >= %s) AS avg_slow"
        " FROM llm_requests r JOIN pairs p ON p.purpose = r.purpose"
        f"  AND p.m = {R_MODEL}"
        " WHERE r.org_id = %s AND r.cost_usd IS NOT NULL AND r.started_at >= %s AND r.started_at < %s"
        " GROUP BY 1, 2)"
        " SELECT SUM(miss.n),"
        "  SUM(miss.n) FILTER (WHERE paid.avg_all IS NOT NULL),"
        "  SUM(miss.n * miss.w * COALESCE(CASE WHEN miss.slow THEN paid.avg_slow END, paid.avg_all, 0)),"
        "  SUM(miss.n * COALESCE(CASE WHEN miss.slow THEN paid.avg_slow END, paid.avg_all, 0))"
        " FROM miss LEFT JOIN paid ON paid.purpose = miss.purpose AND paid.m = miss.m",
        args + [lo, SLOW_MS, who.org_id, hi - AVERAGE_DAYS * 86400, hi])[0]
    calls, estimated, usd, most = int(got[0] or 0), int(got[1] or 0), _sum(got[2]), _sum(got[3])
    return {"calls": calls, "estimated": estimated, "usd": usd, "most": most,
            "said": f"about {_money(usd)}" if usd >= 0.005 or not estimated else "under 1 cent",
            "most_said": _money(most)}


def _trail(who, filters: dict) -> list[dict]:
    """The choices made on the way down, each as the screen says it."""
    out = []
    for dim, value in filters.items():
        known = (_titles([value], who.org_id) if dim == "origin" else _item_titles([value], who) if dim == "item"
                 else people_named([value], who) if dim == "person" else {})
        named_ = _row_name(dim, value, known)
        out.append({"dim": dim, "value": value, "name": named_["name"], "what": DIMS[dim],
                    "link": named_.get("link", "")})
    return out


def source_named(key: str) -> str:
    """A memory source as the screen says it (`rouh/synapse/feeds.py`)."""
    from .synapse import feeds

    if key == "~not":
        return "Not a memory call"
    if key in ("", "~none"):
        return feeds.NOT_RECORDED
    return feeds.named(key)


def _item_titles(keys, who) -> dict:
    """The titles of the memory items among these keys, by key: the newest item kept under each, in the
    person's own memories (an administrator's, the organisation's)."""
    keys = [k for k in keys if k]
    if not keys:
        return {}
    sql = ("SELECT DISTINCT ON (i.source_key) i.source_key, i.title FROM synapse.item i"
           " JOIN synapse.dataset d ON d.id = i.dataset_id WHERE d.org_id = %s AND i.source_key = ANY(%s)"
           " AND i.title <> ''")
    args: list = [who.org_id, keys]
    if not who.is_admin:
        sql += " AND d.user_id = %s"
        args.append(who.user_id)
    try:
        return {k: t for k, t in _rows(sql + " ORDER BY i.source_key, i.updated_at DESC NULLS LAST", args)}
    except Exception:  # noqa: BLE001 - no memory on this Rouh: the keys say what they are
        return {}


def item_named(key: str, known: dict) -> str:
    """A memory item as the screen says it: its title, else what its key says."""
    if not key or key == "~":
        return NO_ITEM
    if known.get(key):
        return known[key]
    m = re.match(r"^task:task-(\d+)$", key)
    if m:
        return f"{_w("Task ")}{m.group(1)}"
    for prefix, said in (("file:", "File "), ("chat:", "Chat "), ("card:", "Card "), ("thread:", "Thread ")):
        if key.startswith(prefix):
            return said + key[len(prefix):][:120]
    return key[:120]


def _per_call(cost: float, priced: int) -> dict:
    if not priced:
        return {"per_call": None, "per_call_said": "not priced"}
    return {"per_call": cost / priced, "per_call_said": _money(cost / priced)}


def _row_name(dim: str, key: str, known: dict) -> dict:
    if dim == "provider":
        return {"name": provider_named(key), "link": ""}
    if dim == "model":
        return {"name": named(key), "link": ""}
    if dim == "purpose":
        return {"name": use_named(key), "link": ""}
    if dim == "day":
        d = date.fromisoformat(key)
        return {"name": d.strftime("%a %-d %b"), "link": ""}
    if dim == "hour":
        return {"name": f"{int(key):02d}:00 to {int(key) + 1:02d}:00", "link": ""}
    if dim == "origin":
        got = origin_named(key, known)
        return {"name": got["name"], "link": got["link"], "kind": got["kind"]}
    if dim == "why":
        return {"name": WHY.get(key, key), "link": ""}
    if dim == "source":
        return {"name": source_named(key), "link": ""}
    if dim == "item":
        return {"name": item_named(key, known), "link": ""}
    if dim == "person":
        return {"name": known.get(key) or ("Nobody named (Rouh's own work)" if not key else key), "link": ""}
    if dim == "route":
        return {"name": ROUTE_NAMES.get(key, key), "link": ""}
    return {"name": key, "link": ""}


def people_named(keys, who) -> dict:
    """Each person's id in the log as the screen names them: you, a guest by name and address, a public link."""
    from .models import User

    out: dict[str, str] = {}
    ids = [int(k) for k in keys if str(k or "").isdigit()]
    for u in User.objects.filter(id__in=ids).values("id", "first_name", "last_name", "email", "is_guest"):
        key = str(u["id"])
        name = " ".join(f"{u['first_name'] or ''} {u['last_name'] or ''}".split()) or u["email"] or f"Person {key}"
        if key == str(who.user_id):
            out[key] = f"You ({name})" if name else "You"
        elif u.get("is_guest"):
            out[key] = (f"{name} ({u['email']})" if u["email"] and u["email"] != name else name) + ", a guest"
        else:
            out[key] = name
    for k in keys:
        if str(k or "").startswith("link:"):
            out[str(k)] = "A visitor with a public link (" + str(k)[5:13] + "...)"
    return out


def caps_for(who, keys) -> dict | None:
    """The monthly cap of each guest on this level, and what they spent this month, for the owner to change
    (`rouh/guest_caps.py`). None for anybody but the owner."""
    if not who.is_admin:
        return None
    from . import guest_caps

    held = guest_caps.settings(who.user_id, who.org_id)
    rows = {}
    for k in keys:
        k = str(k or "")
        if not k or k == str(who.user_id):
            continue
        cap = float(held["people"].get(k, held["default"]))
        used = guest_caps.spent(k, who.org_id)
        rows[k] = {"cap": cap, "own": k in held["people"], "month": round(used, 4),
                   "cap_said": _money(cap), "month_said": _money(used),
                   "stopped": used >= cap, "near": cap > 0 and used >= cap * guest_caps.WARN_AT}
    from . import guest_limits

    limits = guest_limits.settings(who.user_id, who.org_id)
    return {"default": held["default"], "default_said": _money(held["default"]), "rows": rows,
            "limits": [{"key": k, "said": guest_limits.NAMES[k], "value": limits[k], "default": guest_limits.DEFAULTS[k],
                        "min": guest_limits.RANGES[k][0], "max": guest_limits.RANGES[k][1]}
                       for k in guest_limits.DEFAULTS]}


#: How many of a level's rows the chart colours one by one; the rest are one grey "Other".
SEGMENTS = 6


def _series(who, span: dict, filters: dict, by: str, rows: list[dict], zone, zone_name: str,
            unpriced: bool = False) -> dict:
    """The chart: one bar a day, or one an hour for a single day, each split into the level's
    largest rows. Each bar is dollars, or calls for the calls with no price (`measure`), and
    its `v` is that number either way."""
    unit = "hour" if span["days"] == 1 else "day"
    lo, hi = _bounds(span["from"], span["to"], zone)
    where, args = _where(who, [(lo, hi)], {k: v for k, v in filters.items() if k != "hour"}, zone_name,
                         unpriced)
    when, wargs = _expr(unit, zone_name)
    split = by if by and by not in ("day",) else ""
    big = "calls" if unpriced else "cost"
    top = [r["key"] for r in rows[:SEGMENTS] if r[big] > 0] if split else []
    if split:
        expr, eargs = _expr(split, zone_name)
        got = _rows(f"SELECT {when}, {expr}, SUM(cost_usd), COUNT(*) FROM llm_requests"
                    f" WHERE {where} GROUP BY 1, 2", wargs + eargs + args)
    else:
        got = [(w, "", c, n) for w, c, n in _rows(
            f"SELECT {when}, SUM(cost_usd), COUNT(*) FROM llm_requests WHERE {where} GROUP BY 1",
            wargs + args)]
    say = _calls_said if unpriced else _money
    points: dict[str, dict] = {}
    for at, key, cost, calls in got:
        p = points.setdefault(at, {"at": at, "cost": 0.0, "calls": 0, "segs": {}})
        p["cost"] += _sum(cost)
        p["calls"] += calls
        seg = (key or "") if (key or "") in top else "__other__"
        p["segs"][seg] = p["segs"].get(seg, 0.0) + (calls if unpriced else _sum(cost))
    out = []
    if unit == "hour":
        slots = [f"{h:02d}" for h in range(24)]
    else:
        first, last = date.fromisoformat(span["from"]), date.fromisoformat(span["to"])
        slots = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    for at in slots:
        p = points.get(at, {"at": at, "cost": 0.0, "calls": 0, "segs": {}})
        v_ = p["calls"] if unpriced else p["cost"]
        out.append({"at": at, "cost": p["cost"], "v": v_, "said": say(v_), "calls": p["calls"],
                    "segs": [{"key": k, "cost": v, "v": v, "said": say(v)}
                             for k, v in sorted(p["segs"].items(),
                                                key=lambda kv: (top.index(kv[0]) if kv[0] in top else 99))
                             if v > 0]})
    return {"unit": unit, "split": split, "keys": top, "points": out,
            "measure": "calls" if unpriced else "cost"}


# --- the calls ------------------------------------------------------------------------------

_CALL_FIELDS = ("id", "started_at", "provider", "model", "served_model", "purpose", "session_id",
                "subject", "status", "input_tokens", "output_tokens", "cache_read_tokens",
                "cache_write_tokens", "web_searches", "cost_usd", "duration_ms", "attempt",
                "turn_id", "stop_reason", "source", "source_key")


def calls(who, *, period: str = "days30", at: str | None = None, start: str | None = None,
          end: str | None = None, order: str = "cost", offset: int = 0, unpriced: bool = False,
          **asked) -> dict:
    """The calls of a level, dearest or newest first, a page at a time; only the calls with
    no price when asked, the ones with the most tokens first instead of the dearest."""
    zone = clock.zone_of(who)
    zone_name = _zone_name(zone)
    filters = _filters_of(asked)
    span = period_of("day", filters["day"], None, None, zone) if "day" in filters else \
        period_of(period, at, start, end, zone)
    lo, hi = _bounds(span["from"], span["to"], zone)
    if "hour" in filters:
        h = int(filters["hour"])
        lo, hi = lo + h * 3600, lo + (h + 1) * 3600
    where, args = _where(who, [(lo, hi)], filters, zone_name, unpriced)
    offset = max(0, int(offset or 0))
    order = order if order in ("cost", "time", "failed") else "cost"
    if order == "failed":
        # Calls that failed, were stopped half way or were lost in a restart, newest first: each
        # one was sent and may have been paid for.
        where += " AND status IN ('error', 'stopped', 'sent', 'lost')"
    sort = "cost_usd DESC NULLS LAST, started_at DESC" if order == "cost" else "started_at DESC"
    if unpriced and order == "cost":
        sort = f"{TOKENS_SQL} DESC, started_at DESC"
    got = _rows(f"SELECT {', '.join(_CALL_FIELDS)}, {ORIGIN_SQL} FROM llm_requests WHERE {where}"
                f" ORDER BY {sort} LIMIT %s OFFSET %s", args + [CALLS + 1, offset])
    count = _rows(f"SELECT COUNT(*) FROM llm_requests WHERE {where}", args)[0][0]
    known = _titles([g[-1] for g in got], who.org_id)
    out = [_call_row(dict(zip(_CALL_FIELDS + ("origin",), g)), zone, known) for g in got[:CALLS]]
    trail = _trail(who, filters)
    return {"period": span, "trail": trail, "calls": out, "count": count, "offset": offset,
            "more": len(got) > CALLS, "order": order, "unpriced": unpriced}


def _call_row(r: dict, zone, known: dict) -> dict:
    started = datetime.fromtimestamp(r["started_at"], zone)
    cost = r["cost_usd"]
    origin = origin_named(r.get("origin") or "", known)
    return {
        "id": r["id"],
        "when": started.strftime("%a %-d %b, %H:%M:%S"),
        "time": started.strftime("%H:%M"),
        "company": provider_named(r["provider"]),
        "model": named(r["model"] or r["served_model"]),
        "use": use_named(r["purpose"]),
        "fresh": r["input_tokens"], "cache_read": r["cache_read_tokens"],
        "cache_write": r["cache_write_tokens"], "output": r["output_tokens"],
        "cost": None if cost is None else float(cost),
        "said": costs.money(None if cost is None else float(cost)),
        "took": _took(r["duration_ms"]),
        "status": r["status"],
        "status_said": _status(r["status"], r.get("stop_reason") or ""),
        "attempt": r["attempt"],
        "origin": origin,
        "why_unpriced": why_unpriced(r) if cost is None else "",
        # Which source fed it, for a memory call (step 182-15), and the item's own key.
        "source": (source_named(r.get("source") or "") if r.get("source")
                   else feeds_not_recorded(r.get("purpose") or "")),
        "source_key": r.get("source_key") or "",
    }


def feeds_not_recorded(purpose: str) -> str:
    """What a call with no source says of it: "Source not recorded" for a memory call, nothing for any other."""
    from .synapse import feeds

    return feeds.NOT_RECORDED if str(purpose).startswith("synapse") else ""


def why_unpriced(r: dict) -> str:
    """Why a call has no price, in words, the same as `WHY_SQL` says it in the database."""
    status = r.get("status")
    if status == "sent":
        key = "waiting"
    elif status == "lost":
        key = "lost"
    elif status == "error":
        key = "failed"
    elif status == "stopped":
        key = "stopped"
    elif not any(r.get(k) for k in ("input_tokens", "output_tokens", "cache_read_tokens",
                                    "cache_write_tokens")):
        key = "no_tokens"
    else:
        key = "no_price"
    return WHY[key]


def _took(ms) -> str:
    if ms is None:
        return "not logged"
    if ms < 1000:
        return f"{ms} ms"
    s = ms / 1000
    return f"{s:.1f} s" if s < 60 else f"{int(s // 60)} min {int(s % 60)} s"


def _status(status: str, stop: str) -> str:
    if status == "ok":
        return "cut off at its length limit" if stop in ("max_tokens", "length") else "answered"
    if status == "error":
        return "failed"
    if status == "stopped":
        return "stopped before it finished"
    if status == "sent":
        return "still waiting for its answer"
    if status == "lost":
        return "lost in a restart"
    return status


#: How a call was told to think, in words.
THINKING = {"adaptive": "on, as much as it needed", "adaptive/summarized": "on, as much as it needed",
            "disabled": "off", "reasoning": "on"}


# --- one call -------------------------------------------------------------------------------

def one_call(who, call_id: int) -> dict:
    """Why one call cost what it did: the cost split into what it is made of, what the prompt
    was made of, and everything else the log knows about it."""
    from django.db import models

    from . import call_makeup
    from .models import LLMPiece
    from .usage import everything

    try:
        r = everything(who).filter(pk=int(call_id)).values().first()
    except (TypeError, ValueError):
        raise Refused("a call is a number")
    if not r:
        raise Refused("there is no such call")
    zone = clock.zone_of(who)
    origin_key = _rows(f"SELECT {ORIGIN_SQL} FROM llm_requests WHERE id = %s", [r["id"]])[0][0]
    row = _call_row({**r, "origin": origin_key}, zone, _titles([origin_key], who.org_id))

    model = r["model"] or r["served_model"]
    usage = r["usage"] or {}
    split = costs.tokens_of(usage) if usage else {
        "input": r["input_tokens"], "output": r["output_tokens"],
        "cache_read": r["cache_read_tokens"], "cache_write": r["cache_write_tokens"], "cache_write_1h": 0}
    rates = costs.rates_of(model)
    price = (rates["in"], rates["out"]) if rates else None
    parts = []
    if rates and r["cost_usd"] is not None:
        per_in, per_out = price
        hour = min(split["cache_write_1h"], split["cache_write"])
        read_rate = rates["cache_read"]

        def share(rate):
            return f"{round(rate / per_in * 100)}% of the input price" if per_in else "its own rate"

        def part(name, tokens, rate, said):
            if tokens or name == "Output":
                parts.append({"name": name, "tokens": tokens, "per_million": rate,
                              "cost": tokens * rate / costs.PER, "said": said})
        part("Fresh input", split["input"], per_in, "sent at the full input price")
        part("Read from the cache", split["cache_read"], read_rate,
             f"sent before and read back cheaply, at {share(read_rate)}")
        part("Written to the cache", split["cache_write"] - hour, rates["cache_write"],
             f"kept for 5 minutes, at {share(rates['cache_write'])}")
        part("Written to the cache for an hour", hour, rates["cache_write_1h"],
             f"kept for an hour, at {share(rates['cache_write_1h'])}")
        part("Output", split["output"], per_out, "the answer and its thinking")
        if r["web_searches"]:
            each = costs.web_search_price()
            parts.append({"name": "Web searches", "tokens": None, "count": r["web_searches"],
                          "cost": r["web_searches"] * each,
                          "said": f"{costs.money(each)} each" if each != 0.01 else "1 cent each"})
    worked = sum(p["cost"] for p in parts)
    logged = None if r["cost_usd"] is None else float(r["cost_usd"])
    for p in parts:
        p["money"] = _money(p["cost"])
        p["share"] = (p["cost"] / worked) if worked else 0
    # The log's own cost is the one that counts; a call priced by a rate of its own (OpenAI's
    # Decisions API, a picture) is said as that rather than by a sum that does not match it.
    matches = logged is not None and parts and abs(worked - logged) <= max(0.0005, logged * 0.02)

    pieces = []
    ids = [h for h in [r["system_piece"], r["tools_piece"]] if h] + [h for h in (r["message_pieces"] or []) if h]
    sizes = dict(LLMPiece.objects.filter(hash__in=ids).values_list("hash", "size")) if ids else {}
    if r["system_piece"]:
        pieces.append({"name": "Instructions", "chars": sizes.get(r["system_piece"])})
    if r["tools_piece"]:
        pieces.append({"name": "The list of tools it could use", "chars": sizes.get(r["tools_piece"])})
    msgs = [h for h in (r["message_pieces"] or []) if h]
    if msgs:
        known = [sizes[h] for h in msgs if h in sizes]
        pieces.append({"name": f"The conversation, {len(msgs)} message{'s' if len(msgs) != 1 else ''}",
                       "chars": sum(known) if known else None,
                       "last": sizes.get(msgs[-1])})
    sent_total = split["input"] + split["cache_read"] + split["cache_write"]
    same_turn = None
    if r["turn_id"]:
        n, c = everything(who).filter(turn_id=r["turn_id"]).aggregate(
            n=models.Count("id"), c=models.Sum("cost_usd")).values()
        same_turn = {"calls": n, "cost": _sum(c), "said": _money(_sum(c))}
    retries = 0
    if r["request_hash"]:
        retries = everything(who).filter(request_hash=r["request_hash"]).count() - 1

    return {
        **row,
        "why": _why(row, split, sent_total, parts, logged),
        "parts": parts,
        "parts_match": bool(matches),
        "sent": sent_total,
        "cached_share": (split["cache_read"] / sent_total) if sent_total else 0,
        "pieces": pieces,
        "request_bytes": r["request_bytes"],
        "max_tokens": r["max_tokens"],
        "effort": r["effort"] or "",
        "thinking": THINKING.get(r["thinking"] or "", r["thinking"] or ""),
        "first_word": _took(r["first_token_ms"]),
        "error": (r["error"] or "").strip().rstrip(":").strip()[:300],
        "same_turn": same_turn,
        "same_request": retries,
        "price": {"input": price[0], "output": price[1]} if price else None,
        "exchange": exchange(r, zone),
        # What it was made of, part by part, and why the cache read what it read (task 182, step 182-18).
        "makeup": call_makeup.of_call(who, r),
        # Which built-in rules its message was given, by tier, and what it touched without them (step 182-23).
        "rules": _rules_given(r),
    }


def _rules_given(r: dict) -> dict | None:
    """What the page of one chat call says of its message's rules (`rule_tiers.for_call`); None for any other."""
    if not r.get("turn_id") or (r.get("purpose") or "") != "turn":
        return None
    from . import rule_tiers

    return rule_tiers.for_call(str(r["turn_id"]))


# --- what was asked and what came back ------------------------------------------------------
#
# The owner, 19 November 2026: the page of one call should say what the call was, so it need not
# be asked of Rouh. Every call since then keeps it, short (`llmlog.asked_of`, `answered_of`); a
# call before is put together from what else was kept: an Ask AI question's own conversation and
# the page's history (`askai_messages`, `askai_edits`), or the call's full words while the log
# still keeps them (`rouh/lean.py`, "Model calls: their full words").

_THREAD = re.compile(r"^(?P<doc>.+) \(thread (?P<thread>\d+)\)$")

#: When the first call that kept what it was asked was made, once found: every call after it keeps it.
_FIRST_KEPT: list[float] = []


def _person(user_id: str) -> str:
    """Who a call was made for, by name and address."""
    from .models import User

    user_id = str(user_id or "")
    if user_id.startswith("link:"):
        from .pagehistory import LINK_NAME

        return LINK_NAME
    if not user_id.isdigit():
        return ""
    user = User.objects.filter(pk=int(user_id)).first()
    if user is None:
        return ""
    name = (user.get_full_name() or user.username or "").strip()
    email = (user.email or "").strip()
    return f"{name} <{email}>" if name and email and email != name else (name or email)


def _first_kept(after_id: int, zone) -> str:
    """The moment calls began to keep what they were asked, in the owner's words, or ""."""
    if not _FIRST_KEPT:
        rows = _rows("SELECT started_at FROM llm_requests WHERE id > %s AND asked IS NOT NULL "
                     "ORDER BY id LIMIT 1", [after_id])
        if not rows:
            return ""
        _FIRST_KEPT.append(float(rows[0][0]))
    return datetime.fromtimestamp(_FIRST_KEPT[0], zone).strftime("%-d %b %Y, %H:%M")


def _askai_turn(r: dict) -> dict | None:
    """The Ask AI question a call was part of, from the page's own records: the asker's words, what
    they selected, the answer the thread kept, and what it changed on the page."""
    from .models import AskEdit, AskMessage

    found = _THREAD.match(r.get("subject") or "")
    if not found:
        return None
    doc, thread = found["doc"], int(found["thread"])
    at = float(r["started_at"])
    mine = AskMessage.objects.filter(thread_id=thread, thread__doc=doc, user_id=r["user_id"])
    asked = mine.filter(role="user", created_at__lte=at + 1).order_by("-created_at").first()
    if asked is None:
        return None
    later = mine.filter(role="user", created_at__gt=asked.created_at).order_by("created_at").first()
    until = later.created_at if later else at + 3600
    reply = (AskMessage.objects.filter(thread_id=thread, role="assistant", created_at__gte=asked.created_at,
                                       created_at__lt=until).order_by("created_at").first())
    edits = list(AskEdit.objects.filter(page_org_id=r["org_id"], doc=doc, thread_id=thread, kind="",
                                        created_at__gte=asked.created_at, created_at__lt=until)
                 .order_by("id").values_list("summary", flat=True))
    return {"doc": doc, "words": asked.content, "selected": asked.selected_text,
            "reply": reply.content if reply else "",
            "changed": [" ".join((e or "Changed the page").split()) for e in edits]}


def _words_kept(r: dict) -> tuple[dict, dict]:
    """What a call before 19 November 2026 was asked and answered, from its full words, while kept."""
    from . import llmlog
    from .models import LLMPiece

    import json

    asked: dict = {}
    hashes = [h for h in (r.get("message_pieces") or []) if h][-8:]
    if hashes:
        bodies = dict(LLMPiece.objects.filter(hash__in=hashes).values_list("hash", "body"))
        said = []
        for h in hashes:
            try:
                said.append(json.loads(bodies[h]))
            except (KeyError, ValueError):
                continue
        asked = llmlog.asked_of(said)
    response = r.get("response") if isinstance(r.get("response"), dict) else {}
    blocks = [b for b in response.get("content") or [] if isinstance(b, dict)]
    answered = llmlog.answered_of(r.get("text") or "", blocks) if (r.get("text") or blocks) else {}
    return asked, answered


def _cut(text: str, most: int) -> dict:
    from .rouh_log import redact

    text = redact(str(text or "")).strip()
    return {"words": text[:most].rstrip(), "truncated": len(text) > most}


def exchange(r: dict, zone) -> dict:
    """What the call was asked, by whom, and what came back, as the page of one call shows it.

    `kept` says where it came from: "log" (kept with the call), "history" (put together from the
    page's history for an Ask AI call before), "words" (from the call's full words, still kept),
    "quiet" (an incognito chat: never kept) or "none"."""
    from .llmlog import ANSWER_MAX, ASKED_MAX

    asked, answered = r.get("asked"), r.get("answered")
    if (isinstance(asked, dict) and asked.get("quiet")) or (isinstance(answered, dict) and answered.get("quiet")):
        return {"kept": "quiet", "note": "Not kept: this call was part of an incognito chat."}
    askai = r.get("purpose") == "askai"
    turn = None
    if askai:
        try:
            turn = _askai_turn(r)
        except Exception:  # noqa: BLE001 - the rest of the page is still worth having
            turn = None
    out: dict = {"kept": "log", "who": "", "request": None, "response": None, "changed": [], "note": ""}
    if asked is not None or answered is not None:
        asked = asked if isinstance(asked, dict) else {}
        answered = answered if isinstance(answered, dict) else {}
        out["who"] = asked.get("who") or _person(r.get("user_id"))
        if asked.get("from") != "asker":
            out["who_said"] = "Made for"
        if asked.get("words"):
            out["request"] = {"words": asked["words"], "truncated": bool(asked.get("truncated")),
                              "pointed_at": asked.get("pointed_at") or ""}
        if answered.get("words") or answered.get("tools"):
            out["response"] = {"words": answered.get("words") or "", "truncated": bool(answered.get("truncated")),
                               "tools": answered.get("tools") or []}
        if turn:
            out["changed"] = turn["changed"]
        if not out["request"] and not out["response"]:
            out["note"] = "This call sent no words a person wrote, and had none in its answer."
        return out
    if turn:
        out.update(kept="history", who=_person(r.get("user_id")),
                   request={**_cut(turn["words"], ASKED_MAX), "pointed_at": " ".join(turn["selected"].split())[:600]},
                   changed=turn["changed"])
        if r.get("text"):
            out["response"] = {**_cut(r["text"], ANSWER_MAX), "tools": []}
            out["note"] = "From the page's history; the reply is this call's own, from the log's full words."
        elif turn["reply"]:
            out["response"] = {**_cut(turn["reply"], ANSWER_MAX), "tools": [], "whole_question": True}
            out["note"] = ("From the page's history; the model's full reply to this call was not kept then, "
                           "so this is Ask AI's answer to the whole question, as its conversation kept it.")
        else:
            out["note"] = "From the page's history; the model's full reply was not kept then."
        return out
    words_asked, words_answered = _words_kept(r)
    if words_asked or words_answered:
        out.update(kept="words", who=_person(r.get("user_id")), who_said="Made for",
                   note="Worked out from the call's full words, which the log still keeps.")
        if words_asked:
            out["request"] = {"words": words_asked["words"], "truncated": words_asked["truncated"], "pointed_at": ""}
        if words_answered.get("words") or words_answered.get("tools"):
            out["response"] = {"words": words_answered["words"], "truncated": words_answered["truncated"],
                               "tools": words_answered.get("tools") or []}
        return out
    since = _first_kept(int(r["id"]), zone)
    return {"kept": "none", "note": (f"Not recorded for calls before {since}." if since else
                                     "Not recorded for calls before 19 Nov 2026.")}


def _why(row: dict, split: dict, sent: int, parts: list[dict], logged: float | None) -> str:
    """The one sentence that says why it cost what it did."""
    if logged is None:
        if row["status"] != "ok":
            after = f" after {row['took']}" if row["took"] != "not logged" else ""
            return (f"This call {row['status_said']}{after}, before it said what it used, "
                    "so it has no price.")
        if row.get("why_unpriced") == WHY["no_tokens"]:
            return f"This call has no price: {row['company']} sent no token counts for it."
        return (f"This call has no price: neither the model template from rouh.land nor Rouh's own "
                f"list has a price for {row['model']}.")
    if not parts:
        return f"This call cost {row['said']}, at {row['model']}'s own rate."
    # The two kinds of cache write are one cause, so they are added together before the largest
    # is picked and its share said.
    whole = sum(p["cost"] for p in parts)
    causes: dict[str, float] = {}
    for p in parts:
        name = "Written to the cache" if p["name"].startswith("Written to the cache") else p["name"]
        causes[name] = causes.get(name, 0.0) + p["cost"]
    big_name = max(causes, key=causes.get)
    big = {"name": big_name, "cost": causes[big_name]}
    share = round(big["cost"] / whole * 100) if whole else 0
    if big["name"] == "Output":
        cause = f"its answer was {split['output']:,} tokens long"
    elif big["name"] == "Read from the cache":
        cause = f"it sent {sent:,} tokens, most of them read back from the cache"
    elif big["name"].startswith("Written to the cache"):
        cause = (f"it wrote {split['cache_write']:,} tokens to the cache, which costs more than sending them"
                 + (", and read nothing back from it" if not split["cache_read"] else ""))
    elif big["name"] == "Web searches":
        cause = "it searched the web"
    else:
        cause = f"it sent {split['input']:,} tokens that were not in the cache"
    part = "nearly all of it" if share >= 99 else f"{share}% of it"
    return f"This call cost {row['said']} on {row['model']}, {part} because {cause}."
