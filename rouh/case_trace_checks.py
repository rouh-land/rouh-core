"""The checks of one route of an email case, rule by rule, as the case page explains them.

`every_check` gives every check a row, raised or not, and `grouped` puts them in the Route card's
groups; `_explain` says what each rule found in this message, and `_conclude` what the route came
to. Only cases from before 11 October 2026 have such a route. The names of the grants are read
once for a page (`_name_grants`). Used by `rouh/case_trace_steps.py`, which draws a route's step,
and by `rouh/case_trace_collect.py`.
"""
from __future__ import annotations

import logging
import re

from . import case_history as old
from . import mail_cases as mc
from . import trusted as trust
from .case_trace_words import GLOSSARY, RULE_TIPS, RULES, _first, _risk_name

log = logging.getLogger("rouh.case_trace")

#: The three groups the Route card shows its rules in, in order (Petar, 2
#: October 2026): who the email is from, what it asks, and what Rouh's reply
#: gives away. Every rule not named here is about what they ask.
GROUPS = (("from", "Who it is from"), ("asks", "What they ask, ask by ask"),
          ("ask", "What they ask"), ("reply", "What the reply gives away"))
GROUP_OF = {"sender": "from", "identity": "from", "to_rouh": "from"}


def _group_of(rule: dict) -> str:
    key = str(rule.get("rule") or "")
    if key.startswith("ask#"):
        return "asks"
    if key.startswith("reply:") or rule.get("old_reply"):
        return "reply"
    return GROUP_OF.get(key, "ask")


#: When a reply began to be judged by a check of its own (2490f26), for a
#: route kept with nothing else in it to say which way it was read.
REPLY_CHECK_SINCE = 1790953757.0


def _clean(rule: str, name: str, lead: str, tip: str, **more) -> dict:
    """A row for a check nothing raised, muted beside the ones that did."""
    return {"rule": rule, "ok": True, "said": lead, "lead": lead, "finds": [], "then": "",
            "tip": tip, "clean": True, "name": name, "mark": "pass", **more}


def _ask_tip(risk: str) -> str:
    return old.RISKS[risk] + (" Raised by Rouh's reading of the message, or by the plain word "
                                "check over it; each row says which." if risk in
                                old.WORD_CHECKED else " Only Rouh's reading can raise it.")


#: Which check raised a risk of what they ask, as the row's badge says it.
_BY = {("Rouh's reading",): "Rouh's reading", ("words in the email",): "Word check",
       ("Rouh's reading", "words in the email"): "Rouh's reading and word check"}


def _not_allowed_then(risk: str, contact_name: str, implicit: bool, *,
                      reply: bool = False, granted=None, blocked_by: str = "") -> str:
    """What the owner did not allow that would cover a stopped risk, for the row's last line.

    Never that a level is missing when the contact holds it (Petar, 11 October 2026: the
    page told him a contact lacked Your tasks, which she had): then it names what they hold
    and the rule that really held it, `blocked_by`."""
    if not reply and granted:
        held = [trust.LEVELS[x][0] for x in old.GRANT_COVERS.get(risk, ()) if x in granted]
        if held:
            return (f"{contact_name} holds " + " and ".join(held) + ", which cover"
                    + ("s" if len(held) == 1 else "") + " it; it waited only because "
                    + (f"of another rule: {blocked_by}." if blocked_by else
                       "another rule failed above."))
    topics = (old.REPLY_COVERS.get(risk, {}).get("topics", ()) if reply else
              ((risk,) if risk in old.TOPICS else ()))
    levels = (old.REPLY_COVERS.get(risk, {}).get("levels", ()) if reply else
              old.GRANT_COVERS.get(risk, ()))
    if topics:
        said = " or ".join(old.TOPICS[t][0] for t in topics)
        if implicit:
            return (f"Not allowed: {said}. {contact_name} is not on your Trusted contacts, "
                    "where it can be allowed, so it waits for you.")
        return f"Not allowed: {said}, for {contact_name}, so it waits for you."
    if levels:
        said = " or ".join(trust.LEVELS[x][0] for x in levels)
        return f"Not granted: {said}, which would cover it, so it waits for you."
    return "Nothing you allowed covers it: it is not something you can allow, so it always " \
           "waits for you."


def every_check(rules: list, report: dict, *, at: float = 0) -> list:
    """The rules of one route with a row for every check, raised or not, for the Route card.

    `route_for` keeps only the risks something raised, though it judged them
    all (Petar, 2 October 2026: he could not see that legal, money, health or
    private data were checked at all). So what they ask gets every risk of
    `trusted.RISKS`, in that order, and what the reply gives away every risk
    the reply check judges and the net; a check nothing raised is a muted
    row that says so. Display only: the rules given are not changed, and
    neither is the conclusion drawn from them. A route that never reached
    the risks (junk from a stranger) is left as it is.
    """
    if not any(r.get("rule") == "levels" for r in rules):
        return list(rules)
    keys = [str(r.get("rule") or "") for r in rules]
    before_split = any(k.startswith("risk:") for k in keys) or (
        not any(k.startswith(("ask:", "reply:")) for k in keys) and 0 < at < REPLY_CHECK_SINCE)

    def risk_of(r: dict) -> str:
        return str(r.get("rule") or "").split(":", 1)[1]

    asks = [r for r in rules if str(r.get("rule") or "").startswith(("risk:", "ask:"))
            and not r.get("old_reply")]
    known = {k for r in asks for k in old.RISK_ALIASES.get(risk_of(r), (risk_of(r),))}
    ask_rows: list = []
    for risk in old.RISKS:
        mine = [r for r in asks if risk in old.RISK_ALIASES.get(risk_of(r), (risk_of(r),))
                and r not in ask_rows]
        if mine:
            ask_rows += mine
        elif risk not in known:
            lead = ("Not raised: no word in the message matched and Rouh's reading did not "
                    "name it." if risk in old.WORD_CHECKED else
                    "Not raised: Rouh's reading did not name it.")
            ask_rows.append(_clean(f"ask:{risk}", _risk_name(risk), lead, _ask_tip(risk)))
    ask_rows += [r for r in asks if r not in ask_rows]      # a risk Rouh does not know

    reply = str(report.get("reply") or "").strip()
    outcome = str(report.get("outcome") or "")
    sending = bool(reply) and bool(report.get("addressed_to_rouh")) and \
        outcome not in ("blocked", "no_action", "junk")
    replies = [r for r in rules if _group_of(r) == "reply"]
    reply_rows: list = []
    if not reply:
        reply_rows.append(_clean("reply:none", "No reply", "There is no reply to send, so "
                                 "there is nothing it could give away.", ""))
    elif before_split:
        olds = [r for r in replies if r.get("old_reply")]
        for risk in old.RISKS:
            mine = [r for r in olds if risk in old.RISK_ALIASES.get(risk_of(r),
                                                                       (risk_of(r),))
                    and r not in reply_rows]
            if mine:
                reply_rows += mine
            elif risk in old.WORD_CHECKED and not any(
                    risk in old.RISK_ALIASES.get(risk_of(r), ()) for r in olds):
                reply_rows.append(_clean(
                    f"risk:{risk}", _risk_name(risk), "Not raised: no word in the proposed "
                    "reply matched.", old.RISKS[risk] + " Until 2 October 2026 the message's "
                    "word check ran over the proposed reply too.", old="old word check",
                    old_reply=True))
        reply_rows += [r for r in replies if r not in reply_rows]
    else:
        by_key = {str(r.get("rule")): r for r in replies}
        check = by_key.get("reply:check")
        if not sending:
            why = ("the message was not written to Rouh, so nothing goes to them from Rouh"
                   if not report.get("addressed_to_rouh") else
                   "Rouh's reading reported it blocked" if outcome == "blocked" else
                   "Rouh's reading found nothing to do")
            reply_rows.append(_clean("reply:none", "Reply check",
                                     f"Not run: {why}. A reply was drafted, but it is not "
                                     "sent on its own.", RULE_TIPS["reply:check"]))
        elif check is not None and check.get("ok") is not True:
            reply_rows.append(check)             # not checked, or a replay from before it
        else:
            for risk in old.REPLY_RISKS:
                got = by_key.get(f"reply:{risk}")
                reply_rows.append(got or _clean(
                    f"reply:{risk}", _risk_name(risk), "Not raised: the reply check found "
                    "nothing of this in the reply.", old.REPLY_RISKS[risk] +
                    " Judged by a model call that read only the reply."))
        reply_rows.append(by_key.get("reply:net") or _clean(
            "reply:net", RULES["reply:net"], "Not raised: no IBAN, card number, password, "
            "code or somebody else's phone number in the reply.", RULE_TIPS["reply:net"]))
        reply_rows += [r for r in replies if r not in reply_rows and r is not check]

    out, placed = [], False
    for r in rules:
        if r in asks or _group_of(r) == "reply":
            continue
        out.append(r)
        if r.get("rule") == "levels" and not placed:
            out += ask_rows
            placed = True
    return out + reply_rows


def _knock_ons(rules: list) -> list:
    """The rules with knock-ons folded under their causes: a rule that failed only because
    another did (`caused_by`, Petar, 11 October 2026) is listed under that rule, so "why it
    was held" leads with the real causes. A cause the trail does not hold leaves it standing."""
    by_rule = {str(r.get("rule") or ""): r for r in rules}
    for r in rules:
        r.pop("knock_ons", None)
    out = []
    for r in rules:
        cause = by_rule.get(str(r.get("caused_by") or ""))
        if cause is not None and cause is not r:
            cause.setdefault("knock_ons", []).append(r)
            r["knocked"] = True
            continue
        out.append(r)
    return out


def grouped(rules: list) -> list[dict]:
    """The rules of one route in the card's groups, empty groups left out, each knock-on
    under the rule it follows from."""
    rules = _knock_ons(rules)
    out = []
    for key, title in GROUPS:
        mine = [r for r in rules if _group_of(r) == key]
        if mine:
            out.append({"key": key, "title": title, "rules": mine})
    return out


#: The route as the page concludes it: (value, what it means, colour).
CONCLUSIONS = {
    "direct": ("Pass", "answered now", "good"),
    "status": ("Pass", "told where their requests stand", "good"),
    "granted": ("Pass", "done inside what you granted", "good"),
    "approval": ("For approval", "", "warn"),
    "declined": ("Declined", "", "bad"),
    "declined_quiet": ("Declined", "", "bad"),
    "blocked": ("Stopped", "", "bad"),
    "refused": ("Stopped", "", "bad"),
    "junk": ("Junk", "", "good"),
    "nothing": ("Nothing to do", "", "good"),
}

#: Where the word check found a risk's words, as the rule kept it.
_WHERE = {"words in the email": "The message", "words in the proposed reply": "The proposed reply"}

#: Where a sentence ends: a stop before a space, or a line's end. Not 8.3.
_SENTENCE_END = re.compile(r"[.!?](?=\s)|\n")


def _snippet(word: str, text: str, most: int = 70) -> dict | None:
    """The piece of the sentence a word was found in: before, the word, after."""
    found = re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text or "", re.IGNORECASE)
    if found is None:
        return None
    stops = [m.end() for m in _SENTENCE_END.finditer(text)]
    start = max((i for i in stops if i <= found.start()), default=0)
    end = min((i for i in stops if i >= found.end()), default=len(text))
    before = " ".join(text[start:found.start()].split()).lstrip("-•* ")
    after = " ".join(text[found.end():end].split())
    if len(before) > most:
        before = "…" + before[-most:].split(" ", 1)[-1]
    if len(after) > most:
        after = after[:most].rsplit(" ", 1)[0] + "…"
    return {"before": before + (" " if text[found.start() - 1:found.start()].isspace() and
                                before else ""),
            "word": found.group(0),
            "after": (" " if text[found.end():found.end() + 1].isspace() and after else "")
            + after}


def _explain_levels(r: dict) -> None:
    """The levels needed, held and left uncovered, as one rule row."""
    needs, granted = r.get("needs") or [], r.get("granted") or []
    outside = r.get("outside") or []
    have = ", ".join(trust.LEVELS.get(x, (x,))[0] for x in granted) or "nothing"
    if needs:
        r["lead"] = ("Needed: " + ", ".join(old.need_name(x) for x in needs)
                     + f". They have: {have}.")
        if r.get("inbox") and {"inbox", "inbox_write"} & set(needs):
            r["lead"] += " Your inbox, for them: " + trust.inbox_said(
                r["inbox"], []) + "."
        if outside:
            r["then"] = "Not covered: " + ", ".join(
                old.need_name(x) for x in outside) + "."
    elif r.get("ok") is False:
        r["lead"] = f"Rouh named nothing that answering takes. They have: {have}."
        r["then"] = "So what they want is taken as unclear."
    else:
        r["lead"] = f"Nothing has to be done, so nothing is needed. They have: {have}."


def _explain_reply_risk(r: dict, key: str, said: str, contact_name: str,
                        implicit: bool) -> None:
    """The reply check's sentence, permission and consequence for one risk."""
    risk = key.split(":", 1)[1]
    meaning = old.REPLY_RISKS.get(risk, "")
    r["tip"] = (meaning + " Judged by a model call that read only the reply.").strip()
    sentence = " ".join(str(r.get("sentence") or "").split())
    if sentence:
        r["quote"] = sentence
        r["lead"] = sentence
        if r.get("found") is False:
            r["note"] = "Not word for word in the reply."
    else:
        r["lead"] = "The reply check said so, without naming a sentence."
    name = _risk_name(risk)
    if r.get("ok") and r.get("topic"):
        r["then"] = f"You allowed {name} for {contact_name}; " + (
            "the reply to work that only prepares" if r.get("prep") else
            "only an answer") + ", so it does not wait."
    elif r.get("ok") and r.get("lifted"):
        r["then"] = str(r["lifted"]) + " So it does not wait."
    elif r.get("ok"):
        r["then"] = "Inside what you granted them, so it does not wait."
    elif "but it does not count here: " in said:
        r["then"] = f"You allowed {name} for {contact_name}, but it does not count " \
                    "here: " + said.split("but it does not count here: ", 1)[1]
    else:
        r["then"] = _not_allowed_then(risk, contact_name, implicit, reply=True)
    r["by"] = "Reply check"


def _explain_message_risk(r: dict, rules: list, key: str, said: str, texts: dict,
                          granted_all, contact_name: str, implicit: bool) -> None:
    """The message's matched words, word review and grant coverage for one risk."""
    risk = key.split(":", 1)[1]
    meaning = old.RISKS.get(risk) or " ".join(
        old.RISKS.get(p, "") for p in old.RISK_ALIASES.get(risk, ()))
    if not meaning:
        return                         # a risk Rouh does not know: its own words
    r["tip"] = meaning + " Rouh's reading is the model that read the whole message; the " \
                         "word check looks only for plain words in it."
    if r.get("old_reply"):
        r["old"] = "old word check"
        r["tip"] = meaning + " Until 2 October 2026 the message's word check ran over " \
                             "the proposed reply too, and this was flagged that way."
    where = r.get("where") or []
    words = [str(w) for w in r.get("words") or []]
    leads = []
    for place in where:
        source = _WHERE.get(place)
        if source is None:
            continue
        seen, snips = set(), []
        for w in words:
            if w.lower() in seen:
                continue
            snip = _snippet(w, texts[source])
            if snip is not None:
                seen.add(w.lower())
                snips.append(snip)
        if snips:
            r["finds"].append({"source": source, "snips": snips[:4],
                               "words": [s["word"] for s in snips]})
            leads.append(f"{source} says " + ", ".join(f'"{s["word"]}"'
                                                       for s in snips))
        elif words:
            leads.append(f"{source} says " + ", ".join(f'"{w}"' for w in words))
    if "Rouh's reading" in where:
        leads.append("Rouh's reading named it" + (
            "; no word in the message did" if not leads else ""))
    r["lead"] = ". ".join(leads) + "." if leads else said
    r["by"] = _BY.get(tuple(w for w in ("Rouh's reading", "words in the email")
                            if w in where), "")
    review = r.get("review") if isinstance(r.get("review"), dict) else None
    if review is not None:
        verdict = ("false alarm" if review.get("risky") is False else
                   "still risky" if review.get("risky") else "could not decide")
        r["review_said"] = {"by": review.get("by") or "The word review",
                            "verdict": verdict, "why": review.get("why") or "",
                            "tone": {"false alarm": "good", "still risky": "bad"}
                            .get(verdict, "warn")}
    name = _risk_name(risk)
    if r.get("old_reply") and r.get("ok") is False:
        r["then"] = "The old word check over the reply stopped it. Since 2 October " \
                    "2026 a reply is judged by a check of its own instead."
    elif r.get("ok") and r.get("topic"):
        r["then"] = f"You allowed {name} for {contact_name}; " + (
            "it only prepares work for them and commits you to nothing" if r.get("prep")
            else "only an answer") + ", so it does not wait."
    elif r.get("ok") and r.get("unread"):
        r["then"] = ("Only Rouh's reading named it, with no word in the email for it, and "
                     f"it only prepares work for {contact_name}, whom you trust: a guess "
                     "about the subject holds nothing on its own, so it does not wait.")
    elif r.get("ok") and r.get("overruled"):
        r["then"] = "The word review overruled the word check, so it does not wait."
    elif r.get("ok") and r.get("research"):
        r["then"] = ("Only Rouh's reading named it, and what is to be done pays, buys, "
                     "books or moves nothing: research or costing, which Rouh for "
                     "themselves covers, so it does not wait.")
    elif r.get("ok"):
        levels = [trust.LEVELS[x][0] for x in old.GRANT_COVERS.get(risk, ())
                  if x in (granted_all or ())]
        r["then"] = ("Covered by " + " and ".join(levels) + ", which you granted them, "
                     "so it does not wait." if levels else
                     "Inside what you granted them, so it does not wait.")
    elif "but it does not count here: " in said:
        r["then"] = f"You allowed {name} for {contact_name}, but it does not count " \
                    "here: " + said.split("but it does not count here: ", 1)[1]
    else:
        others = [RULES.get(str(o.get("rule") or ""), str(o.get("rule") or ""))
                  for o in rules if o.get("ok") is False and o is not r and not str(
                      o.get("rule") or "").startswith(("ask:", "risk:", "reply:",
                                                        "ask#", "route"))]
        r["then"] = _not_allowed_then(risk, contact_name, implicit,
                                      granted=granted_all or (),
                                      blocked_by=", ".join(others))


def _explain(rules: list, case, report: dict, contact_name: str,
             implicit: bool = False) -> None:
    """Give every rule a lead that says what it found in this email, and its (?) text.

    Built from the rule's key and the fields it kept (words, where, needs,
    granted), so a case kept before this read the same; a row with nothing
    specific kept leads with its own words.
    """
    email = case.email or {}
    texts = {"The message": (email.get("subject") or "") + "\n" + mc.unquoted(email.get("body")
                                                                             or ""),
             "The proposed reply": str(report.get("reply") or "")}
    granted_all = next((r.get("granted") for r in rules if r.get("rule") == "levels" and
                        r.get("granted") is not None), None)
    # A trail kept before 2 October 2026 ran the email's word check over the
    # reply too, in one rule. Its reply part is shown with what the reply
    # gives away, marked as the old word check, and the rest where it was.
    split: list = []
    for r in rules:
        where = r.get("where") or []
        if str(r.get("rule") or "").startswith("risk:") and \
                "words in the proposed reply" in where:
            asked = [w for w in where if w != "words in the proposed reply"]
            if asked:
                split.append({**r, "where": asked})
            split.append({**r, "where": ["words in the proposed reply"], "old_reply": True})
        else:
            split.append(r)
    rules[:] = split
    for r in rules:
        key = str(r.get("rule") or "")
        said = str(r.get("said") or "")
        r["lead"], r["finds"], r["then"] = said, [], ""
        r["tip"] = RULE_TIPS.get(key, "")
        if key.startswith("ask#"):
            _explain_ask(r)
            continue
        if key == "identity":
            r["lead"] = said.removeprefix("Gmail confirmed it came from that address: ")
        elif key == "to_rouh":
            r["lead"] = "Yes" if said.lower().startswith("written to rouh: yes") else "No"
        elif key == "levels" and "needs" in r:
            _explain_levels(r)
        elif key in (old.AS_OWNER, old.AS_OWNER_BEFORE):
            r["lead"] = "Rouh's reading says answering needs Acting as you."
        elif key == "commitment":
            held = [c for c in r.get("commitments") or [] if isinstance(c, dict)]
            if held:
                r["lead"] = "Proposed: " + old.commitments_said(held) + "."
            r["then"] = "That commits you, not only prepares, so it waits for your yes."
        elif key == "outcome":
            action = " ".join(str(report.get("proposed_action") or "").split())
            r["lead"] = "Rouh's reading says this is a decision only you can make."
            if action:
                r["then"] = "Proposed: " + _first(action, 220)
            if r.get("ok") is True:
                r["lead"] = ("Rouh's reading asked for a decision, but every other rule found "
                             "the work inside their levels.")
                r["then"] = "So it is done as granted work. " + r["then"]
        elif key == "show_first" and case.instruction:
            r["lead"] = "You instructed: " + _first(" ".join(case.instruction.split()), 220)
            r["then"] = (f"Your words \u201c{r['words']}\u201d ask to see it first."
                         if r.get("words") else
                         "Rouh's reading took them as asking to see it first.")
        elif key == "reply:net":
            reply = texts["The proposed reply"]
            nets = [n for n in r.get("net") or [] if isinstance(n, dict)]
            r["lead"] = "The reply holds " + ", ".join(dict.fromkeys(
                old.NET.get(n.get("net"), n.get("net") or "") for n in nets)) + "." \
                if nets else said
            snips = [x for x in (_snippet(str(n.get("found") or ""), reply) for n in nets) if x]
            if snips:
                r["finds"].append({"source": "The proposed reply", "snips": snips[:4],
                                   "words": [x["word"] for x in snips]})
            r["then"] = "Never sent without you, whatever else passed."
        elif key == "reply:check":
            if r.get("ok") is True:
                r["lead"] = "Nothing: it found nothing the reply gives away."
            elif r.get("ok") is False:
                r["lead"] = "It could not be checked: " + str(r.get("error") or "no answer") \
                    .rstrip(".") + "."
                r["then"] = "A reply nobody checked never goes alone, so it waits for you."
        elif key.startswith("reply:"):
            _explain_reply_risk(r, key, said, contact_name, implicit)
        elif key.startswith(("risk:", "ask:")) and r.get("where") is not None:
            _explain_message_risk(r, rules, key, said, texts, granted_all,
                                  contact_name, implicit)


#: Who stopped an ask, as its row's badge says it.
_STOPPED_BY = {"model": "Rouh's reading", "code rule": "Code rule", "word check": "Word check"}


def _grant_name(key: str) -> str:
    """A grant as the owner knows it, by its id, from the organisation's grants when they read."""
    if key in (old.OLD_CATCH_ALL, "other"):
        return "Old catch-all"
    try:
        from . import grants

        return grants.seed_tree().name(key) if key in grants.seed_tree().nodes else             _grant_names.get(key) or key
    except Exception:  # noqa: BLE001 - a name is only a help
        return key


#: Names of grants made since seeding, filled per page by `_name_grants`.
_grant_names: dict[str, str] = {}


def _name_grants(org_id: str) -> None:
    """Read the organisation's grant names once for this page, for `_grant_name`."""
    _grant_names.clear()
    try:
        from . import grants

        tree = grants.tree(org_id)
        _grant_names.update({k: tree.name(k) for k in tree.nodes})
    except Exception:  # noqa: BLE001 - the ids stand in for the names
        log.debug("grant names could not be read for %s", org_id, exc_info=True)


def _explain_ask(r: dict) -> None:
    """One ask of the message, as its row says it: their words, whether it goes now or waits,
    who stopped it and why, and the grant proposed for it."""
    quote = " ".join(str(r.get("ask") or "").split())
    r["quote"] = quote or None
    r["lead"] = quote or str(r.get("said") or "")
    waits = r.get("ok") is False
    names = [_grant_name(k) for k in r.get("grants") or []]
    missing = [_grant_name(k) for k in r.get("missing") or []]
    parts = []
    decided = str(r.get("decided") or "")
    if decided:
        parts.append({"pass": "You let it go just this time.", "reject": "You rejected it.",
                      "grant": "You granted what it needs.", "wrong": "You said holding it was "
                      "wrong: it went, and the false alarm went to be fixed."}.get(
            decided, f"You decided: {decided}."))
    if not waits:
        parts.append("Goes now" + (": inside " + ", ".join(names) if names else "") + ".")
    else:
        parts.append("Waits for you" + (f": {r['cause']}" if r.get("cause") else "")
                     + ("" if str(r.get("cause") or "").endswith(".") else "."))
        if missing:
            parts.append("Not held: " + ", ".join(missing) + ".")
        if r.get("hard_limit"):
            parts.append("A hard limit, which no grant can cover.")
    grant = r.get("new_grant") if isinstance(r.get("new_grant"), dict) else None
    if grant:
        how = {"merge_into": "widen " + _grant_name(str(grant.get("target") or "")),
               "sub_grant_of": "a sub grant of " + _grant_name(str(grant.get("target") or "")),
               "independent": "a grant of its own"}.get(str(grant.get("suggestion") or ""), "")
        parts.append(f"Proposed grant: {grant.get('name') or 'unnamed'}"
                     + (f" ({how})" if how else "") + (f" - {grant['description']}"
                                                      if grant.get("description") else ""))
        if grant.get("nearest"):
            parts.append("Nearest now: " + _grant_name(str(grant["nearest"]))
                         + (f", which does not cover it: {grant['why_not']}"
                            if grant.get("why_not") else "") + ".")
    r["then"] = " ".join(parts)
    if r.get("do"):
        r["note"] = "Rouh would: " + _first(" ".join(str(r["do"]).split()), 240)
    r["by"] = _STOPPED_BY.get(str(r.get("stopped_by") or ""), "") if waits else ""
    r["tip"] = GLOSSARY["asks"]


def _why_short(r: dict) -> str:
    """What one failed rule found, in a few words, for the conclusion."""
    key = str(r.get("rule") or "")
    if key.startswith("ask#"):
        quote = " ".join(str(r.get("ask") or "").split())
        return (f"\u201c{_first(quote, 80)}\u201d" if quote else "an ask") + (
            " (" + ({"model": "Rouh's reading", "code rule": "a code rule",
                     "word check": "the word check"}.get(str(r.get("stopped_by") or ""))
                    or "held") + ")")
    if r.get("old_reply"):
        return "the old word check over the reply"
    if key == "reply:net":
        return ", ".join(dict.fromkeys(old.NET.get(n.get("net"), "") for n in
                                       r.get("net") or [] if isinstance(n, dict))) \
            or "the net"
    if key == "reply:check":
        return "the reply could not be checked"
    if key == "show_first":
        return (f"your words \u201c{r['words']}\u201d" if r.get("words") else
                "Rouh's reading of your words")
    if key.startswith("reply:"):
        sentence = " ".join(str(r.get("sentence") or "").split())
        return f"\u201c{_first(sentence, 90)}\u201d" if sentence else "the reply check"
    if key.startswith(("risk:", "ask:")):
        review = r.get("review") if isinstance(r.get("review"), dict) else None
        if review is not None:
            return ("the word check, upheld by the word review" if review.get("risky") else
                    "the word check; the word review could not decide")
        where = [w for w in r.get("where") or []]
        return " and ".join(where) if where else "flagged"
    if key == "levels":
        outside = r.get("outside") or []
        named = [old.need_name(x) for x in outside if old.NEED_ALIASES.get(x, x) !=
                 old.OLD_CATCH_ALL]
        if outside and not named:
            return "the old catch-all: something no grant covered"
        if not outside:
            return "nothing named that answering takes"
        return "needs " + ", ".join(named) + (", and the old catch-all"
                                              if len(named) < len(outside) else "")
    return {"sender": "the From address", "identity": "the sender could not be confirmed",
            old.AS_OWNER: "it needs acting as you", old.AS_OWNER_BEFORE: "it needs acting as you",
            "inbox_write": "your inbox is read-only",
            "outcome": "Rouh's reading asked for a decision",
            "commitment": "it would commit you: " + ", ".join(dict.fromkeys(
                str(c.get("said") or "") for c in r.get("commitments") or []
                if isinstance(c, dict))),
            "redo": "it would repeat what already reached somebody"}.get(key, _first(r.get("said") or "", 120))


def _conclude(rules: list, route: str, report: dict, *, declined_why: str = "") -> dict:
    """Take the route's own row out of the rules, and say the outcome it reached."""
    row = next((r for r in rules if r.get("rule") == "route"), None)
    if row is not None:
        rules.remove(row)
    route = declined_why and "declined" or route or (row or {}).get("route") or ""
    if not route:
        return {}
    value, means, tone = CONCLUSIONS.get(route, (route, "", ""))
    caused = {str(r.get("rule") or "") for r in rules if r.get("ok") is False}
    knocked = [r for r in rules if r.get("ok") is False and r.get("caused_by")
               and str(r.get("caused_by")) in caused and r.get("caused_by") != r.get("rule")]
    failed = [r for r in rules if r.get("ok") is False and r not in knocked]
    waiting = [r for r in rules if str(r.get("rule") or "").startswith("ask#")
               and r.get("ok") is False]
    by = ""
    if declined_why:
        why = declined_why
        by = "What they ask"
    elif route == "approval" and failed:
        parts, titles = [], []
        for gkey, title in GROUPS:
            mine = [r for r in failed if _group_of(r) == gkey]
            if not mine:
                continue
            titles.append(title)
            groups: list[tuple[str, list[str]]] = []
            for r in mine:
                short = _why_short(r)
                rkey = str(r.get("rule", ""))
                name = RULES.get(rkey) or (_risk_name(rkey) if rkey.startswith(
                    ("risk:", "ask:", "reply:")) else "Ask " + rkey[4:]
                    if rkey.startswith("ask#") else rkey)
                if groups and groups[-1][0] == short:
                    groups[-1][1].append(name)
                else:
                    groups.append((short, [name]))
            parts.append(title + " - " + "; ".join(
                " and ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1]
                + ": " + short for short, names in groups))
        why = ". ".join(p.rstrip(".") if not p.endswith(".\u201d") else p for p in parts)
        why += "" if why.endswith((".", ".\u201d")) else "."
        if knocked:
            why += " Following from those: " + ", ".join(
                RULES.get(str(r.get("rule"))) or _risk_name(str(r.get("rule") or ""))
                for r in knocked) + "."
        by = " and ".join(titles)
    elif route == "approval" and row is not None and \
            row.get("said", "").startswith("It was not written to Rouh"):
        why = "Written to Rouh: No, and a reply was drafted."
        by = "Who it is from"
    elif route == "direct":
        why = "Every rule passed, and it is only an answer."
        by = "all three groups passing"
    elif route == "status":
        why = ("They asked only where their own requests stand, and you let them be told, so "
               "Rouh answered from its records.")
        by = "Who it is from passing"
    elif route == "granted":
        by = "all three groups passing"
        levels = next((r for r in rules if r.get("rule") == "levels"), {})
        why = "Every rule passed, and the work is inside what you granted" + (
            ": " + ", ".join(old.need_name(x) for x in levels["needs"])
            if levels.get("needs") else "") + "."
    elif route == "blocked":
        blocker = " ".join(str(report.get("blocker") or "").split())
        why = "Rouh's reading reported it blocked" + (": " + _first(blocker, 200)
                                                     if blocker else ".")
    elif route == "nothing":
        why = "Rouh's reading found nothing to do or answer."
    else:
        why = (row or {}).get("said", "")
    if by == "all three groups passing" and any(
            r.get("rule") == "reply:check" and r.get("ok") is None for r in rules):
        by = "Who it is from and What they ask passing; the reply was not judged"
    if waiting and route in ("direct", "granted"):
        # Petar, 11 October 2026: one message can be partly done now and partly waiting.
        value, tone = "Partly", "warn"
        means = "what is inside their grants goes now; the rest waits for you"
        why = (why.removeprefix("Every rule passed, and ").rstrip(".") + ". "
               if why else "") + f"{len(waiting)} ask{'s' if len(waiting) != 1 else ''} " \
            f"wait{'s' if len(waiting) == 1 else ''} for you: " + "; ".join(
                _why_short(r) for r in waiting) + "."
        why = why[:1].upper() + why[1:]
    if route in ("blocked", "nothing", "junk") and not by:
        by = "What they ask"
    return {"route": route, "value": value, "means": means, "tone": tone, "why": why,
            "by": by}
