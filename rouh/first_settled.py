"""Twenty genes for settling in during the first hours (night 80 of the ledger, 21 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." Each comes from a place where testers stopped, as the code stands today
(the problem numbers are beside each gene), and none adds a button to a screen's head or words to a
small control (‹owner›, 14 and 20 December 2026), explains a part of Rouh in general terms (15 December
2026), takes over a gesture the device already uses (16 December 2026), pushes a screen's words down
with a notice (19 December 2026), or calls the person back to something they left (20 December 2026).

The page is told which are on in `#rouhFirstSettled` (`for_page`) and reports each use through
``POST /api/first-settled`` (`rouh/web/first_settled.py`); what the server draws asks `on` itself.
The four kinds were built side by side, each in its own block below.
"""
from __future__ import annotations

#: Each gene's switch: its title, and the events the page (or the server) reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {}

# --- piece A: invisible ---
import re  # noqa: E402 - piece A's own, kept inside its block

GENES.update({
    # A notice that says itself there is nothing to do goes under the bell, never over the page
    # (problems 21247 and 26082).
    "quiet_no_action": ("A notice with nothing to do waits under the bell", ("read",)),
    # On a phone the chats start right under the chat setup card, not cut under it (problem 21088).
    "setup_room": ("Your chats start right under the setup card", ("opened",)),
    # The home-screen offer waits while another notice is on the screen (problems 16168 and 11418).
    "home_waits": ("The home-screen offer waits for the screen to be clear", ("offered",)),
    # A notice that only leads to the chat on the screen does not drop in over it (27737, 27733).
    "notice_here": ("No notice over the chat it is about", ("spared",)),
    # The setup card folds to its one line by itself once it has been read on three visits
    # (trial 2029: "the setup card shown in full on every visit").
    "setup_folds": ("The chat setup card folds itself once read", ("opened",)),
})


#: How a notice says itself that nothing is asked of the person: a sentence that starts so.
#: "Nothing to do with ..." is not one.
NOTHING_TO_DO = re.compile(
    r"(?:^|[.!?;:]\s+|\n\s*|-\s+)(?:there(?: is|'s| was) |you have )?"
    r"(?:nothing (?:for you )?to do(?! with)\b|no action (?:is )?needed\b)",
    re.IGNORECASE)


def nothing_asked(title: str, body: str) -> bool:
    """Whether a notice's last sentence says there is nothing to do (quiet_no_action)."""
    text = " ".join(f"{title or ''}. {body or ''}".split()).rstrip(" .")
    parts = re.split(r"(?<=[.!?])\s+", text)
    return bool(parts) and bool(NOTHING_TO_DO.search(parts[-1].strip()))
# --- end piece A ---


# --- piece B: shows up by itself ---
GENES.update({
    # History's empty list says what it holds and offers the next step (problem 16232).
    "history_empty_next": ("History's empty list offers the next step", ("next",)),
    # The Incubator says what scores its ideas, and whether that costs per use (problems 26645, 26655).
    "score_runs_on": ("The Incubator says what scores its ideas", ("seen", "models")),
    # Each key on Models says when Rouh last asked it, and how that went (problems 26996, 26968).
    "key_last_asked": ("Each key says when Rouh last asked it", ("seen",)),
    # A chat in one of your Active groups carries the group's tile in Chats (problems 16566, 18049).
    "chat_active_tile": ("A chat in Active carries its group's tile in Chats", ("opened",)),
    # With no key yet, Models names the company to start with, and why (problem 11628).
    "key_start_here": ("Models names the key to start with", ("started",)),
})


def scored_by(who) -> dict | None:
    """What scores the Incubator's ideas here, for its page (score_runs_on): the model the Models page has
    for "Scoring the Incubator's ideas", its company, whether it is asked on the Claude plan (no cost per
    use), and whether it can be asked at all. None while the switch is off."""
    if not on(who, "score_runs_on"):
        return None
    from . import modeldefaults
    from .config import PROVIDER_NAMES

    org = _org(who)
    model = modeldefaults.use_model("incubator_score", org)
    if not model or model in (modeldefaults.OFF, modeldefaults.NONE):
        return {"model": "", "name": "", "company": "", "plan": False, "can": False}
    company = modeldefaults.company(model)
    plan = modeldefaults.on_claude_code("incubator_score", org, model, str(getattr(who, "user_id", "") or ""))
    return {"model": model, "name": modeldefaults.model_name(model),
            "company": PROVIDER_NAMES.get(company, company), "plan": bool(plan), "can": True}


#: What the last request a key was used for came to, in words (key_last_asked).
_ASKED_WORDS = {"ok": "it answered", "sent": "it is answering now", "lost": "it was cut off by a restart",
                "stopped": "it was stopped before the end"}


def _asked_said(status: str, http: int | None) -> tuple[str, bool]:
    if status in _ASKED_WORDS:
        return _ASKED_WORDS[status], status != "lost"
    if http in (401, 403):
        return "it refused the key", False
    if http == 429:
        return "it said it was too busy or out of credit", False
    if http and http >= 500:
        return "it had a fault on its side", False
    return "it did not answer", False


def keys_asked(who, now: float | None = None) -> dict | None:
    """When Rouh last asked each provider with this organisation's key, and how that went, over the last
    30 days (key_last_asked): {provider: {"at": epoch seconds, "said": words, "ok": bool}}. One grouped
    reading and at most one row a provider. None while the switch is off."""
    if not on(who, "key_last_asked"):
        return None
    import time

    from django.db.models import Max

    from .models.llmlog import LLMRequest

    now = now or time.time()
    org = str(getattr(who, "org_id", "") or "")
    lasts = (LLMRequest.objects.filter(org_id=org, started_at__gte=now - 30 * 86400)
             .values("provider").annotate(last=Max("started_at")).order_by())
    out: dict = {}
    for got in lasts[:20]:  # bounded: one row a provider, a handful of them
        row = (LLMRequest.objects.filter(org_id=org, provider=got["provider"], started_at=got["last"])
               .values("status", "http_status")[:1])
        row = row[0] if row else {"status": "", "http_status": None}
        said, ok = _asked_said(str(row["status"] or ""), row["http_status"])
        out[str(got["provider"])] = {"at": float(got["last"]), "said": said, "ok": ok}
    return out


def start_with(who) -> dict | None:
    """With no key at all, the company to start with: the one whose model the chats ask first here
    (key_start_here). None when the switch is off or a key is already set."""
    if not on(who, "key_start_here"):
        return None
    from . import modeldefaults, providerkeys
    from .config import PROVIDER_NAMES

    org = _org(who)
    if providerkeys.available(org):
        return None
    # The first model on the Smart tier, which the chats ask once its company has a key.
    smart = modeldefaults.Now(org).tier("smart")
    first = str(smart[0]) if smart else ""
    if not first:
        return None
    company = modeldefaults.company(first)
    if company not in PROVIDER_NAMES:
        return None
    return {"id": company, "name": PROVIDER_NAMES[company], "model": modeldefaults.model_name(first)}


def models_extra(who) -> dict:
    """What tonight's genes add to the Models page's answer (`rouh/web/defaults.py`)."""
    out: dict = {}
    try:
        asked = keys_asked(who)
        if asked is not None:
            out["keys_asked"] = asked
        start = start_with(who)
        if start is not None:
            out["start_with"] = start
    except Exception:  # noqa: BLE001 - the page is drawn without them rather than not at all
        import logging

        logging.getLogger("rouh.first_settled").warning("piece B: the Models page's extras not read", exc_info=True)
    return out
# --- end piece B ---


# --- piece C: you ask for it ---
GENES.update({
    # Items of the chat's three dots, worked out only when pressed (problems 16003 and 27085's neighbours).
    "chat_copy_all": ("Copy the whole chat, from its three dots", ("copied",)),
    "chat_print": ("Print a chat, or save it as a PDF, from its three dots", ("printed",)),
    "chat_cost": ("What a chat cost, from its three dots", ("opened",)),
    # The Share menu of a page on the canvas.
    "page_words": ("Copy a page's words from its Share menu", ("copied",)),
    # The Tuning page's nightly run instructions (problem 15873).
    "night_parts": ("Go to one part of the nightly run's instructions", ("jumped",)),
})
# --- end piece C ---


# --- piece D: changes how you work ---
GENES.update({
    # The Down arrow in an empty message box goes to the newest answer's suggested replies; Enter sends one.
    "reply_down": ("Down arrow to the suggested replies", ("went", "sent")),
    # Ctrl or Cmd and a press, or the middle button, on a chat in the list opens it in a new browser tab.
    "chat_new_tab": ("Open a chat in a new browser tab", ("opened",)),
    # Words or a link dragged from anywhere onto the chat go into the message box.
    "text_drop": ("Drag words or a link into the chat", ("dropped",)),
    # A file dropped on a chat in the list goes to that chat, not to the one open.
    "drop_on_chat": ("Drop a file on a chat to give it to that chat", ("dropped",)),
    # Page Up and Page Down move through the chat while the cursor is in the message box.
    "page_keys": ("Page Up and Page Down read the chat while you type", ("paged",)),
})
# --- end piece D ---


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_org(org_id: str | None, name: str) -> bool:
    """For what the server draws with only an organisation at hand."""
    from . import switches

    return name in GENES and switches.on(name, org_id or None)


def on_for(who) -> list[str]:
    """The switches of tonight's genes that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def for_page(who) -> dict:
    """What `#rouhFirstSettled` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page or the server saw it: counted, nothing else. False for one
    not known, an event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.

    # --- piece A: invisible ---
    if switch == "quiet_no_action":
        evolution.used("quiet_no_action", "read", who=who, detail=detail)
        return True
    if switch == "setup_room":
        evolution.used("setup_room", "opened", who=who, detail=detail)
        return True
    if switch == "home_waits":
        evolution.used("home_waits", "offered", who=who, detail=detail)
        return True
    if switch == "notice_here":
        evolution.used("notice_here", "spared", who=who, detail=detail)
        return True
    if switch == "setup_folds":
        evolution.used("setup_folds", "opened", who=who, detail=detail)
        return True
    # --- end piece A ---


    # --- piece B: shows up by itself ---
    if switch == "history_empty_next":
        evolution.used("history_empty_next", "next", who=who, detail=detail)
        return True
    if switch == "score_runs_on" and event == "seen":
        evolution.used("score_runs_on", "seen", who=who, detail=detail)
        return True
    if switch == "score_runs_on" and event == "models":
        evolution.used("score_runs_on", "models", who=who, detail=detail)
        return True
    if switch == "key_last_asked":
        evolution.used("key_last_asked", "seen", who=who, detail=detail)
        return True
    if switch == "chat_active_tile":
        evolution.used("chat_active_tile", "opened", who=who, detail=detail)
        return True
    if switch == "key_start_here":
        evolution.used("key_start_here", "started", who=who, detail=detail)
        return True
    # --- end piece B ---


    # --- piece C: you ask for it ---
    if switch == "chat_copy_all":
        evolution.used("chat_copy_all", "copied", who=who, detail=detail)
        return True
    if switch == "chat_print":
        evolution.used("chat_print", "printed", who=who, detail=detail)
        return True
    if switch == "chat_cost":
        evolution.used("chat_cost", "opened", who=who, detail=detail)
        return True
    if switch == "page_words":
        evolution.used("page_words", "copied", who=who, detail=detail)
        return True
    if switch == "night_parts":
        evolution.used("night_parts", "jumped", who=who, detail=detail)
        return True

    # --- end piece C ---


    # --- piece D: changes how you work ---
    if switch == "reply_down" and event == "went":
        evolution.used("reply_down", "went", who=who, detail=detail)
        return True
    if switch == "reply_down" and event == "sent":
        evolution.used("reply_down", "sent", who=who, detail=detail)
        return True
    if switch == "chat_new_tab":
        evolution.used("chat_new_tab", "opened", who=who, detail=detail)
        return True
    if switch == "text_drop":
        evolution.used("text_drop", "dropped", who=who, detail=detail)
        return True
    if switch == "drop_on_chat":
        evolution.used("drop_on_chat", "dropped", who=who, detail=detail)
        return True
    if switch == "page_keys":
        evolution.used("page_keys", "paged", who=who, detail=detail)
        return True
    # --- end piece D ---

    return False


# --- piece C: you ask for it ---


def page_words(page) -> tuple[str, int]:
    """A workspace page's words as plain lines, one block (heading, paragraph, item, cell) a line, for
    page_words: read from its file, the way What changed reads it (`since_read.text_of`), and its
    number of lines."""
    from . import since_read

    # A line with no letter or digit in it is a control's mark (a menu's three bars, an arrow), not words.
    lines = [line for line in since_read.text_of(page.read_text(encoding="utf-8", errors="replace"))
             if any(ch.isalnum() for ch in line)]
    return "\n".join(lines).strip() + "\n", len(lines)

# --- end piece C ---


__all__ = ["GENES", "for_page", "on", "on_for", "on_org", "page_words", "used"]
