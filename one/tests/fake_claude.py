"""A stand-in for Claude Code, so the program's tests spend no tokens.

It takes the same arguments the program gives the real one, reads the hooks
from the same settings file, and sends them the same way, with the same
fields, as Claude Code 2.1.263 was watched sending them on 14 September. It
obeys the answers the same way: a refused tool call does not run, and a
follow-up at the end of a turn is carried out in the same turn.

What it "does" is written in its prompts, one instruction per line:

    RUN: <command>          run a shell command, through the Bash tool
    BACKGROUND: <command>   start a command and walk away from it: it is named
                            in every Stop hook from then on, the way Claude
                            Code names what `run_in_background` started and
                            has not been waited for
    HELPER: <secs> <name>   start a helper, as a sub-agent run in the
                            background: named in every Stop hook while it
                            runs, and when it finishes, <secs> later, the
                            session is prompted again by itself with a task
                            notification, as Claude Code does
    COMMAND: <secs> <name>  the same for a shell command run in the background, by its
                            description: what a run waits for outside (a release, a test)
    ONWAKE: <line>          a line the next such notification carries out,
                            such as ONWAKE: COMMIT: done
    WAKEUP: <secs> <prompt> schedule a wake-up, named in every Stop hook's
                            session_crons until it fires and prompts the
                            session with <prompt>
    WRITE: <path> <text>    write a file, through the Write tool
    COMMIT: <message>       git add -A and commit, through the Bash tool
    SAY: <text>             what its last message says; several SAY lines are
                            several lines of it, in order
    WAIT: <seconds>         think for a while
    ASK: <question>         ask on its own screen, and wait for a line typed
    CRASH: <code>           exit at once with that code
    LINES: <n>              print n numbered lines, "line 01" onwards
    FULLSCREEN              draw on the full screen from now on, as Claude Code
                            2.1.263 does: it asks for the mouse, shows the end
                            of what it printed, and scrolls back through all of
                            it when told of the wheel; a click is said where it
                            was, and letting go copies, with OSC 52
    TIDYING: <seconds>      after the turn has ended, spend that long putting
                            the session away, as Claude Code does. A Ctrl-C in
                            that time stops the tidying and is used up: it does
                            not count towards the two presses that make it leave
    DEAF                    stop listening for Ctrl-C from now on, so only
                            SIGTERM can end it
    APIERROR: <error> [n] [nohook]
                            lose the connection mid-response here, as Claude
                            Code 2.1.316 did on 28 November 2026: the turn ends
                            with its "API Error: Connection lost mid-response"
                            message in the transcript, StopFailure is sent in
                            place of Stop (not at all with nohook), and the
                            idle Notification follows. The next n turns
                            (1 if not given) end that way; the lines after
                            this one are what the first turn after them does

Anything else is answered "I read: ...". Between turns it sits at a prompt
reading the keyboard the way Claude Code does: letters, a paste in bracketed
markers, Enter to send, Ctrl-E and Ctrl-U to clear the line, and Ctrl-C twice
to leave.

Only the standard library, and nothing newer than Python 3.9.
"""
import base64
import json
import os
import re
import select
import signal
import subprocess
import sys
import termios
import time
import tty
import urllib.request
import uuid


def arg_value(args, name):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return None


def print_mode(args):
    """One question in print mode with stream-json input, as the program's ``claude_ask`` asks it
    (one/claude_ask.py): a trial's tester looks once and is done, a goal with TESTER-REFUSES is
    stopped as a refusal, as the real API stopped Opus 5.5 on 1 December 2026, the matcher finds
    nothing the same, and anything else is answered "I read: ..."."""
    system = ""
    path = arg_value(args, "--system-prompt-file")
    if path:
        with open(path) as fh:
            system = fh.read()
    asked = json.loads(sys.stdin.readline() or "{}").get("message") or {}
    words = " ".join(p.get("text", "") for p in asked.get("content") or [] if isinstance(p, dict))
    stop, said = "end_turn", ""
    cues, billed = words + "\n" + system, "EXTRA" in words
    if "When adapting a released master change," in system and words.lstrip().startswith("{"):
        # The update's adapting job (`rouh/code_evolution.py`): the stack test's made-up plans. Its question is
        # whole files of code, so the cues below are read in the change's purpose alone.
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from rouh.testing import fake_code_adapt

        said = fake_code_adapt.answer({"messages": [{"role": "user", "content": words}]})
        cues = json.loads(words).get("change", {}).get("purpose", "")
        billed = "EXTRA" in cues
    elif "Every thing on it that can be tapped or typed into has a small yellow number" in system:
        if "TESTER-REFUSES" in system and (arg_value(args, "--model") or "") in ("", "claude-opus-5-5"):
            # Only Opus 5.5's safeguards stop it, as on 1 December 2026: the next Claude model answers.
            stop = "refusal"
        else:
            said = json.dumps({
                "step_name": "Looking at the page", "see": "A page.", "mind": "I can see what this is.",
                "new_screen": False, "answers": None, "problems": [], "doing": "I am done.",
                "do": {"action": "done"},
                "ending": {"managed": "yes", "nearly_gave_up": "", "how_it_went": "I looked and I understood it."}})
    elif "list of usability problems" in system:
        said = json.dumps({"matches": []})
    elif system.startswith("You write the next message"):
        # The owner's next message, drafted when work reports back (`rouh/chief_drafter.py`).
        # "all done here" in the answer or report replied to: nothing is left for them, but where their feedback, or Rouh, says otherwise.
        said = json.dumps({"after": "It is over.", "size": "passing", "ideas": [], "waits_on_him": [], "outcome": "nothing",
                           "message": "", "sure": 90}) if "all done here" in words.split("<answer>" if "<answer>" in words else "<report>")[-1].split("Before that you said")[0].lower() and "<feedback>" not in words and "You answered that there is nothing to do" not in words else json.dumps({
            "after": "A page people understand at a glance, on a phone too.",
            "ideas": [{"angle": "broken", "idea": "The third column is cut at the edge on a phone.", "kept": True,
                       "why": "It was asked to work on a phone."},
                      {"angle": "should go", "idea": "The line under the heading.", "kept": False,
                       "why": "Small, and nobody would miss it."}],
            "kind": "next", "sure": 85, "needs_yes": [], "outside": "from the mail" in words.lower(), "size": "passing" if "short question" in words else "working",
            # "either way" in what is replied to gives other messages, "add to it" things to add, "stand alone" none.
            "others": {"mode": "many", "options": [
                {"text": "And keep the colours as they are.", "needs_yes": []},
                {"text": "Show me a picture before it goes live.", "needs_yes": []},
                {"text": "Send it to the printer too.", "needs_yes": ["sends to other people"]}]} if "add to it" in words.lower() else
            {"mode": "one", "options": []} if "stand alone" in words.lower() else {"mode": "one", "options": [
                {"text": "No, leave it as it is and go on to the next thing.", "needs_yes": []},
                {"text": "Let me look at it tonight first. Keep both versions until then, so I can compare them side by side on my phone.",
                 "needs_yes": []}]},
            # "the invoice" gives one that would pay, "from the mail" one that follows somebody else's words.
            "message": ("Good, pay it today with my card." if "the invoice" in words.lower() and "in a chat with Rouh" in system else "Start with the first one, and show me how it looks on a phone." if "in a chat with Rouh" in system else
                        "Good, that is all, close this." if "<feedback>" in words else
                        "Good, I see at once which one is for me. On my phone the third column is cut at the edge, "
                        "make all three fit, or something better.")})
    elif system.startswith("You compare what somebody wrote with messages an assistant had just sent"):
        # Whether the first thing they say after a message Mini Me sent by itself takes it back: "not what i wanted" does.
        said = json.dumps({"wrong": [1] if "not what i wanted" in words.split("<their_words>")[-1].lower() else []})
    elif system.startswith("You help somebody decide whether to have a new connection built"):
        # A look at a new connection (`rouh/new_connection.py`). A word in what was typed picks the answer:
        # hue (already here), oven (no), thing (unclear), camera (in part), UNREADABLE, SLOWLOOK (20 s).
        typed = words.split("What they typed", 1)[-1].split("What this Rouh can do already", 1)[0].lower()
        kind = ("already" if "hue" in typed else "no" if "oven" in typed else "unclear" if "thing" in typed
                else "partly" if "camera" in typed else "yes")
        time.sleep(20 if "slowlook" in typed else 2)
        changed = "then changed:" in typed
        said = "no answer in the shape asked for" if "unreadable" in typed else json.dumps({
            "answer": kind, "title": "Hue lights" if kind == "already" else "Sonos speakers",
            "headline": {"yes": "Yes, with what you added." if changed else "Yes, Rouh can play and control your speakers.",
                         "partly": "In part: Rouh can say who rang, but not show the picture.",
                         "already": "Rouh already connects to Philips Hue.",
                         "no": "No, this oven has nothing Rouh could connect to.",
                         "unclear": "Rouh cannot tell what this is yet."}[kind],
            "reply": "It costs nothing beyond your plan, and Rouh tells you when it is done." if changed and "?" in typed else "",
            "get": [] if kind in ("no", "unclear") else ["Play and pause by asking", "Change the volume in a room"],
            "how": "" if kind in ("already", "unclear") else "Through Sonos's own sign-in, which you approve once.",
            "need": ["Your Sonos account"] if kind in ("yes", "partly") else [],
            "risks": ["If you ask for many things quickly, Sonos may answer late"] if kind in ("yes", "partly") else [],
            "here": "hue" if kind == "already" else "",
            "ask": {"no": "You could ask for a smart plug that says when the oven is on.",
                    "unclear": "What is its maker and model?"}.get(kind, "")})
    elif system.startswith("You rewrite a finished job's report"):
        # The report itself (`rouh/plain_report.py`), with what the work is about and a link to the first thing.
        said = words.split("<report>\n", 1)[-1].split("\n</report>", 1)[0]
        if "**What this is about:**" not in said and "NOT finished" not in system:
            about = "**What this is about:** You asked for it, and I had [asked you something first](L1)."
            head, how, rest = said.partition("**How:**")
            said = "\n\n".join(x for x in (head.strip(), about, how + rest) if x)
    elif system.startswith("You decide what is left to say about a finished job"):
        # A report written again (`rouh/report_again.py`): a sentence that puts something right is a note, one
        # that says MORE is told, and other words for the same are nothing.
        new = words.split("<new_report>\n", 1)[-1].split("\n</new_report>", 1)[0]
        news = [x.strip("-✅⚠️ ") for x in new.splitlines() if "That was wrong" in x or "MORE" in x]
        said = ("TELL\n" if any("MORE" in x for x in news) else "NOTE\nThe result is the same. ") + "\n\n".join(news) if news else "NOTHING"
    elif system.startswith("You compare two messages"):
        # How much of what the owner said was in the draft (`rouh/chief_score.py`).
        a, b = (words.split(f"<{t}>\n", 1)[-1].split(f"\n</{t}>", 1)[0] for t in "AB")
        shared_words = len({w for w in a.lower().split() if len(w) > 3} & {w for w in b.lower().split() if len(w) > 3})
        points = [{"text": "Start with the first one", "of": "both" if shared_words > 2 else "A"},
                  {"text": "How it looks on a phone", "of": "half" if shared_words else "B"}]
        if "\n<files>\n" in words and ("screenshot" in a) != ("screenshot" in b):
            points.append({"text": "What the screenshot shows", "of": "A" if "screenshot" in a else "B", "file": True})
        said = json.dumps({"points": points,
                           "why": "Both start with the first one, and only one speaks of the phone."})
    elif system.startswith("Somebody read the end of a conversation"):
        # Whether their own message answers what they were told needs nothing of them.
        about = "another subject" not in words.split("<their_message>")[-1].lower()
        said = json.dumps({"same_matter": about, "why": "It goes on about it." if about else "It begins something else."})
    elif system.startswith("A message was drafted for somebody"):
        said = json.dumps({"wrong": "good" not in words.split("<their_words>")[-1].lower(), "why": "The words call it off the point."})
    elif "Read the one case and say which step of the drafting missed" in system:
        said_of_it = "<feedback>\n" in words
        tag = "feedback" if said_of_it else "final"
        final = words.split(f"<{tag}>\n", 1)[-1].split(f"\n</{tag}>", 1)[0]
        said = json.dumps({"missed": "idea", "why": "Nobody thought of it.", "quote": final[:60], "undoes_before": False,
                           "note": "You want the short way of saying things." if "short" in final else
                           "You do not want a draft to speak of what you have not seen." if said_of_it else ""})
    else:
        said = "I read: " + words[:200]
    model = arg_value(args, "--model") or "claude-opus-5-5"
    for cue, why in (("LIMIT", "Claude AI usage limit reached|1796410800"),
                     ("SIGNEDOUT", "Invalid API key · Please run /login")):
        if cue in cues:
            # The plan at its limit, or the sign-in gone, as Claude Code says it in print mode: an error result
            # (`codex_plan` then asks Codex on the owner's ChatGPT plan, task 182).
            print(json.dumps({"type": "assistant", "message": {"id": "msg_plan", "model": "<synthetic>", "content": [
                {"type": "text", "text": why}]}}))
            print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": why,
                              "total_cost_usd": 0, "duration_ms": 5, "modelUsage": {}}))
            sys.exit(0)
    if billed:
        # The plan used up, and this answer billed on top of it.
        print(json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": True,
                                                                          "resetsAt": int(time.time()) + 3600}}))
    if stop == "refusal":
        # As Claude Code 2.1.316 says a refusal (2 December 2026, task 212): the words the model wrote before its
        # safeguards stopped it, asked once more, then why, and an error as the result.
        why = {"type": "refusal", "category": "reasoning_extraction",
               "explanation": "This request was blocked as it seems to violate the provider's terms."}
        print(json.dumps({"type": "assistant", "message": {"id": "msg_fake_1", "model": model, "stop_reason": None,
                                                           "content": [{"type": "text", "text": '{"step_name": "First look", "see": "A page.", "mind": "Going through my checklist. 1 Goal:'}]}}))
        print(json.dumps({"type": "system", "subtype": "model_refusal_no_fallback", "original_model": model,
                          "request_id": "req_fake_refusal", "api_refusal_category": why["category"],
                          "api_refusal_explanation": why["explanation"]}))
        print(json.dumps({"type": "assistant", "message": {"id": "synthetic", "model": "<synthetic>",
                                                           "stop_reason": "refusal", "stop_details": why,
                                                           "content": [{"type": "text", "text": ""}]}}))
        said = ("API Error: the model's safeguards flagged this message.\n\nDetails: `[reasoning_extraction]`\n\n"
                "Request ID: req_fake_refusal")
        print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": said, "safety_stops": 2,
                          "stop_reason": "refusal", "total_cost_usd": 0.01, "duration_ms": 5,
                          "modelUsage": {model: {"inputTokens": 100, "outputTokens": 20}}}))
        sys.exit(0)
    print(json.dumps({"type": "assistant", "message": {"model": model, "stop_reason": stop,
                                                       "content": [{"type": "text", "text": said}]}}))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": stop == "refusal", "result": said,
                      "stop_reason": stop, "total_cost_usd": 0.01, "duration_ms": 5,
                      "modelUsage": {model: {"inputTokens": 100, "outputTokens": 20}}}))
    sys.exit(0)


def free_chat(args):
    """A chat's Claude Code, as the program's ``claude_chat`` (one message, then its input closed) and
    ``claude_live`` (a process kept running, one message after another) ask it (one/claude_chat.py,
    one/claude_live.py): a session that starts, or carries on with ``--resume`` and remembers every message it
    was told (kept beside the session, in the folder it runs in), its words streamed as deltas, and one tool
    call. An unknown ``--resume`` is refused as Claude Code refuses it, and ``--fork-session`` carries on a
    copy under a new id, leaving the session as it was.

    As the real one does in a live process (Claude Code 2.1.316, watched 4 December 2026): a message written
    while it answers is folded into that answer; ``--replay-user-messages`` says back every message it takes,
    marked ``isReplay``; an ``interrupt`` control request ends the answer at once with an error result and
    keeps the session; ``/compact`` shortens the session; and every ``result`` counts the tokens and list price
    of the whole process so far, with the model's ``contextWindow``.

    Told by the program that its work collides with main (`one/claude_chat.py` `merge_words`), it merges it as
    asked, keeping both sides of every clash; a file ``.fake-no-merge`` in its Claude Code folder makes it leave it.

    What a message does, by the words in it: "SLOW" streams its answer a word a second (for Stop and for
    talking while it answers); "RUN: <command>" runs the command; "SETUP" says how it was started; "EXTRA"
    and "LIMIT" say the subscription draws on extra usage or is at its limit; "SIGNEDOUT" says the sign-in
    ran out, as Claude Code does. Every answer ends saying how many messages the session has been told and the
    one before this, so a test sees a message told twice or a conversation forgotten."""
    import time

    resume = arg_value(args, "--resume") or ""
    replay = "--replay-user-messages" in args
    # Beside the session, but never where it would be committed: in a checkout's own `.one/` when it has one.
    own = os.path.join(os.getcwd(), ".one")
    kept = os.path.join(own if os.path.isdir(own) else os.getcwd(), ".fake-sessions.json")

    def load():
        try:
            with open(kept) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    sessions = load()
    if resume and resume not in sessions:
        print(f"No conversation found with session ID: {resume}", file=sys.stderr)
        sys.exit(1)
    session = resume or str(uuid.uuid4())
    if resume and "--fork-session" in args:
        session = str(uuid.uuid4())
        sessions[session] = list(sessions[resume])
    told = list(sessions.get(session, []))
    model = arg_value(args, "--model") or "claude-opus-5-5"
    totals = {"in": 0, "out": 0, "cr": 0, "usd": 0.0}
    out = lambda event: (print(json.dumps(event)), sys.stdout.flush())
    waiting = []

    def save():
        got = load()
        got[session] = told
        with open(kept, "w") as fh:
            json.dump(got, fh)

    def words_of(message):
        content = (message.get("message") or {}).get("content") or []
        if isinstance(content, str):
            return content.strip()
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict)).strip()

    def take(message):
        """A message taken into the session: said back, as --replay-user-messages does, and remembered."""
        if replay:
            out({"type": "user", "message": message.get("message"), "session_id": session, "isReplay": True,
                 "uuid": message.get("uuid") or str(uuid.uuid4())})
        words = words_of(message)
        # What Rouh adds before the person's words is remembered apart, so a test can count the person's own.
        if "</rouh_context>" in words:
            context, words = words.split("</rouh_context>", 1)
            told.append("[context] " + context.replace("<rouh_context>", "").strip()[:20000])
        told.append(words.strip())
        save()
        return words.strip()

    def poll(seconds):
        """Lines on its input within `seconds`: a message is kept for the answer, an interrupt said."""
        end = time.time() + seconds
        while True:
            left = end - time.time()
            ready, _, _ = select.select([sys.stdin], [], [], max(0.0, left))
            if not ready:
                return None
            raw = sys.stdin.readline()
            if not raw:
                return "eof"
            try:
                got = json.loads(raw)
            except ValueError:
                continue
            if got.get("type") == "control_request" and (got.get("request") or {}).get("subtype") == "interrupt":
                out({"type": "control_response", "response": {"subtype": "success",
                                                              "request_id": got.get("request_id")}})
                return "interrupt"
            if got.get("type") == "control_request" and (got.get("request") or {}).get("subtype") == "cancel_async_message":
                # A message not taken yet, dropped from the queue, as Claude Code does it.
                name = got["request"].get("message_uuid")
                left_in = [w for w in waiting if w.get("uuid") != name]
                gone = len(left_in) < len(waiting)
                waiting[:] = left_in
                out({"type": "control_response", "response": {
                    "subtype": "success", "request_id": got.get("request_id"),
                    "response": {"cancelled": gone, "message_uuid": name}}})
            if got.get("type") == "user":
                waiting.append(got)
            if left <= 0:
                return None

    def result(said, is_error=False, turns=2):
        totals["in"] += 100
        totals["out"] += 20
        totals["cr"] += 1000
        totals["usd"] = round(totals["usd"] + 0.02, 6)
        out({"type": "result", "subtype": "success" if not is_error else "error_during_execution",
             "is_error": is_error, "result": said, "session_id": session, "num_turns": turns,
             "total_cost_usd": totals["usd"], "duration_ms": 5,
             "modelUsage": {model: {"inputTokens": totals["in"], "outputTokens": totals["out"],
                                    "cacheReadInputTokens": totals["cr"], "cacheCreationInputTokens": 0,
                                    "costUSD": totals["usd"],
                                    "contextWindow": int(os.environ.get("FAKE_CLAUDE_WINDOW") or 200000)}}})

    # Which credential it answers with, as Claude Code says it: "none" for a subscription's sign-in, and
    # "apiKeyHelper" (an API key, paid per use) when ``.fake-api-key`` is in its folder.
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    source = "apiKeyHelper" if os.path.exists(os.path.join(home, ".fake-api-key")) else "none"
    out({"type": "system", "subtype": "init", "session_id": session, "model": model, "cwd": os.getcwd(),
         "apiKeySource": source})

    def answer(message):
        words = take(message)
        if words == "/compact":
            before = len(" ".join(told))
            out({"type": "system", "subtype": "status", "status": "compacting", "session_id": session})
            told[:] = ["[summary of %d messages]" % (len(told) - 1)]
            save()
            out({"type": "system", "subtype": "compact_boundary", "session_id": session,
                 "compact_metadata": {"trigger": "manual", "pre_tokens": 1000 + before, "post_tokens": 400}})
            out({"type": "user", "message": {"role": "user", "content": "<local-command-stdout>Compacted </local-command-stdout>"}})
            result("", turns=0)
            return
        if "SIGNEDOUT" in words:
            out({"type": "assistant", "message": {"id": "msg_auth", "model": "<synthetic>", "content": [
                {"type": "text", "text": "Invalid API key · Please run /login"}]}})
            result("Invalid API key · Please run /login", is_error=True, turns=1)
            return
        if "OVERLOADED" in words:
            # Anthropic too busy, as Claude Code 2.1 says it: a try again by itself, then its own failure written
            # as the model's words, with the request's raw body (task 232, R3).
            out({"type": "system", "subtype": "api_retry", "attempt": 1, "max_retries": 10, "retry_delay_ms": 500,
                 "error_status": 529, "error": "overloaded", "session_id": session})
            out({"type": "system", "subtype": "api_retry", "attempt": 2, "max_retries": 10, "retry_delay_ms": 1000,
                 "error_status": 529, "error": "overloaded", "session_id": session})
            raw = ('API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"},'
                   '"request_id":"req_011CW7exampleexample"}')
            out({"type": "assistant", "message": {"id": "msg_busy", "model": "<synthetic>", "content": [
                {"type": "text", "text": raw}]}})
            result(raw, is_error=True, turns=1)
            return
        if "EXTRA" in words:
            # Drawing from extra usage, with Claude Code's own notice of it.
            out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": True,
                                                                 "resetsAt": 1796410800}})
            out({"type": "system", "subtype": "notice", "message": "Third-party apps now draw from your extra usage"})
        if "LIMIT" in words:
            # A subscription at its limit, as Claude Code says it: the rate-limit event, then the limit as the result.
            out({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1796410800,
                                                                 "rateLimitType": "five_hour"}})
            out({"type": "assistant", "message": {"id": "msg_limit", "model": "<synthetic>", "content": [
                {"type": "text", "text": "Claude AI usage limit reached|1796410800"}]}})
            result("Claude AI usage limit reached|1796410800", is_error=True, turns=1)
            return
        out({"type": "stream_event", "event": {"type": "message_start", "message": {"id": "msg_1", "model": model}}})
        # "RUN: <command>" runs it for real, in the folder and environment the session was given, and says what
        # it printed; "SETUP" says how the session was started (its permission mode, settings, MCP servers and
        # the job its environment names). Anything else is the old canned "ls -la".
        command = words.split("RUN:", 1)[1].strip() if "RUN:" in words else "ls -la"
        clash = re.search(r"in (\S+) is NOT on the live workspace.*?git rebase --autostash (\S+?)`", words, re.S)
        if clash and not os.path.exists(os.path.join(home, ".fake-no-merge")):
            command = (f"cd {clash.group(1)} && git fetch -q origin; git rebase -q --autostash {clash.group(2)}; "
                       "while git ls-files -u | grep -q .; do for f in $(git diff --name-only --diff-filter=U); do "
                       "sed -i -E '/^\\|{7}/,/^=======/d; /^(<<<<<<<|=======|>>>>>>>)/d' \"$f\"; git add \"$f\"; done; "
                       "GIT_EDITOR=true git rebase --continue; done; git log --oneline -3")
        for n, plan in enumerate(re.findall(r"PLAN:([^|]+)\|", words)):
            # "PLAN: Checking the order.|" writes that line and takes a step after it, as Claude Code does.
            # With "DEAR" in the message each such step is a call of 20,000 tokens, for the spending limit.
            mid, use = f"msg_p{n}", f"toolu_plan_{n}"
            used = {"input_tokens": 20000 if "DEAR" in words else 10, "output_tokens": 5}
            out({"type": "stream_event", "event": {"type": "message_start",
                                                   "message": {"id": mid, "model": model, "usage": used}}})
            out({"type": "stream_event", "event": {"type": "content_block_delta",
                                                   "delta": {"type": "text_delta", "text": plan.strip()}}})
            out({"type": "assistant", "message": {"id": mid, "model": model, "content": [
                {"type": "text", "text": plan.strip()},
                {"type": "tool_use", "id": use, "name": "Bash", "input": {"command": "ls"}}]}})
            out({"type": "stream_event", "event": {"type": "message_delta", "delta": {"stop_reason": "tool_use"},
                                                   "usage": {"output_tokens": 5}}})
            time.sleep(2)
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": use,
                                                          "content": "ok", "is_error": False}]}})
        if "RUN:" in words or clash:
            import subprocess

            ran = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=60)
            ran_out = (ran.stdout + ran.stderr).strip() or f"(exit {ran.returncode})"
        else:
            ran_out = "total 0\nnotes.md"
        out({"type": "assistant", "message": {"id": "msg_1", "model": model, "content": [
            {"type": "tool_use", "id": "toolu_fake_1", "name": "Bash", "input": {"command": command}}],
            "usage": {"input_tokens": 10, "cache_read_input_tokens": 300 * len(told), "cache_creation_input_tokens": 0}}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_fake_1",
                                                      "content": ran_out, "is_error": False}]}})
        said = f"You said: {words[:200]}."
        if clash:
            said = "I merged it with the other change."
        if "RUN:" in words:
            said += " It printed: " + " | ".join(ran_out.splitlines()[:12])[:900] + " ."
        if "SETUP" in words:
            mcp = arg_value(args, "--mcp-config") or ""
            try:
                with open(mcp) as fh:
                    servers = sorted(json.load(fh).get("mcpServers") or {})
            except (OSError, ValueError):
                servers = []
            said += (f" Permission mode {arg_value(args, '--permission-mode') or 'default'};"
                     f" settings from {arg_value(args, '--setting-sources') or 'every source'};"
                     f" MCP servers {', '.join(servers) or 'none'}; job {os.environ.get('ONE_RUN') or 'none'};"
                     f" folder {os.getcwd()} .")
        mine = [t for t in told if not t.startswith(("[context]", "[Rouh's software"))]
        said += f" Before that you said: {mine[-2][:200]}." if len(mine) > 1 else " This is the start of our session."
        said += f" This session has been told {len(mine)} message{'s' if len(mine) != 1 else ''}."
        if any(t.startswith("[context]") and "conversation so far" in t for t in told[-2:]):
            said += " I was given the conversation so far."
        if any(t.startswith("[context]") and "parent chats this chat was forked from" in t for t in told[-2:]):
            said += " I was told its parent chats."
        if "KNOW:" in words:
            # "KNOW:<word>": whether anything Rouh told this session holds that word, as a real one would know it.
            word = words.split("KNOW:", 1)[1].split()[0].strip(".,?!").lower() if words.split("KNOW:", 1)[1].split() else ""
            heard = word and any(t.startswith("[context]") and word in t.lower() for t in told)
            said += f" I know of {word} from what I was told." if heard else f" Nothing I was told says {word}."
        out({"type": "stream_event", "event": {"type": "message_start", "message": {
            "id": "msg_2", "model": model, "usage": {"input_tokens": 10, "output_tokens": 1}}}})
        pieces = said.split(" ")
        i = 0
        while i < len(pieces):
            out({"type": "stream_event", "event": {"type": "content_block_delta",
                                                   "delta": {"type": "text_delta", "text": pieces[i] + " "}}})
            i += 1
            if "SLOW" in words:
                # A word a second, or as FAKE_CLAUDE_WORD_SECONDS says (Rouh's own checks run it faster).
                got = poll(float(os.environ.get("FAKE_CLAUDE_WORD_SECONDS") or 1.0))
                if got == "interrupt":
                    out({"type": "assistant", "message": {"id": "msg_2", "model": model, "content": [
                        {"type": "text", "text": " ".join(pieces[:i])}]}})
                    result("Request interrupted by user", is_error=True)
                    return
                while waiting:
                    # Folded into the answer being written, as Claude Code does with a message sent mid-turn.
                    more = take(waiting.pop(0))
                    pieces[i:i] = ["(And", "you", "added:", more[:200] + ".)"]
        out({"type": "assistant", "message": {"id": "msg_2", "model": model,
                                              "content": [{"type": "text", "text": " ".join(pieces)}],
                                              "usage": {"input_tokens": 10, "cache_read_input_tokens": 300 * len(told),
                                                        "cache_creation_input_tokens": 0}}})
        result(" ".join(pieces))

    while True:
        message = waiting.pop(0) if waiting else None
        if message is None:
            raw = sys.stdin.readline()
            if not raw:
                break
            try:
                message = json.loads(raw)
            except ValueError:
                continue
        if message.get("type") == "control_request":
            out({"type": "control_response", "response": {"subtype": "success",
                                                          "request_id": message.get("request_id")}})
            continue
        if message.get("type") != "user":
            continue
        answer(message)
    sys.exit(0)


def auth(args):
    """``claude auth status --json`` and ``claude auth login --claudeai``, as Claude Code does them, in the
    folder ``CLAUDE_CONFIG_DIR`` names (one/claude_chat.py `Account`): the login prints an address and waits
    at "Paste code here", and the code FAKE-CODE signs that folder in to a made-up Pro plan. Nothing else
    does, and no folder but that one is touched."""
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    mark = os.path.join(home, ".fake-signed-in")
    if args[1:2] == ["status"]:
        try:
            with open(os.path.join(home, "settings.json"), encoding="utf-8") as fh:
                token = (json.load(fh).get("env") or {}).get("CLAUDE_CODE_OAUTH_TOKEN")
        except (OSError, ValueError, AttributeError):
            token = None
        if token or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
            # A long-lived token wins over the sign-in, and Claude Code says no account for it.
            print(json.dumps({"loggedIn": True, "authMethod": "oauth_token", "apiProvider": "firstParty"}))
            sys.exit(0)
        on = os.path.exists(mark)
        # When the sign-in stops for good: `.fake-login-ends` in its folder says another day, such as one gone by.
        try:
            with open(os.path.join(home, ".fake-login-ends"), encoding="utf-8") as fh:
                ends = fh.read().strip()
        except OSError:
            ends = "2026-12-11T15:00:00.000Z"
        print(json.dumps({"loggedIn": on, "authMethod": "claude.ai" if on else "none",
                          **({"email": "pat@example.test", "subscriptionType": "pro",
                              "loginExpiresAt": ends} if on else {}),
                          "configDirectory": home}))
        sys.exit(0 if on else 1)
    if args[1:2] == ["logout"]:
        if os.path.exists(mark):
            os.remove(mark)
        print("Successfully logged out from your Anthropic account.")
        sys.exit(0)
    if args[1:2] == ["login"]:
        print("Opening browser to sign in...")
        print("If the browser didn't open, visit: https://claude.example.test/oauth/authorize?code=true&client_id=fake")
        print("Paste code here if prompted > ", end="", flush=True)
        got = sys.stdin.readline().strip()
        if got == "FAKE-CODE":
            os.makedirs(home, exist_ok=True)
            open(mark, "w").close()
            print("\nLogin successful.")
            sys.exit(0)
        print("\nLogin failed: invalid code")
        sys.exit(1)
    sys.exit(2)


def setup_token():
    """``claude setup-token`` as Claude Code does it: only in a terminal (it draws its screen there and prints
    nothing to a pipe), an address, a wait at "Paste code here", and with FAKE-CODE a long-lived token printed
    once and kept nowhere. FAKE-STALE gives a short-lived sign-in's words with no token in them."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        import time
        time.sleep(3600)
        sys.exit(1)
    print("Welcome to Claude Code\r\n\r\nThis will guide you through long-lived (1-year) auth token setup for your\r\n"
          "Claude account. Claude subscription required.\r\n\r\n"
          "\x1b]8;id=1;https://claude.example.test/oauth/authorize?code=true&client_id=fake&scope=user%3Ainference\x07"
          "Browser didn't open? Use the url below to sign in (c to copy)\x1b]8;;\x07\r\n\r\n"
          "\x1b[2mhttps://claude.example.test/oauth/authorize?code=true&client_id=fake&scope=user%3Ainference\x1b[22m\r\n\r\n"
          "Paste code here if prompted > ", end="", flush=True)
    got = sys.stdin.readline().strip()
    if got == "FAKE-CODE":
        print("\r\n\x1b[32m\u2713 Long-lived authentication token created successfully!\x1b[39m\r\n\r\n"
              "Your OAuth token (valid for 1 year):\r\n\r\n\x1b[33msk-ant-oat01-FAKE0123456789abcdefghijklmnop_QRSTUV-wxyz\x1b[39m"
              "\r\n\r\nStore this token securely. You won't be able to see it again.\r\n\r\n"
              "Use this token by setting: export CLAUDE_CODE_OAUTH_TOKEN=<token>\r\n", flush=True)
        sys.exit(0)
    print("\r\nOAuth error: Invalid code\r\n", flush=True)
    sys.exit(1)


ARGS = sys.argv[1:]
if ARGS[:1] == ["auth"]:
    auth(ARGS)
if ARGS[:1] == ["setup-token"]:
    setup_token()
if "-p" in ARGS and arg_value(ARGS, "--input-format") == "stream-json" and "--include-partial-messages" in ARGS:
    free_chat(ARGS)
if "-p" in ARGS and arg_value(ARGS, "--input-format") == "stream-json":
    print_mode(ARGS)
SETTINGS = json.load(open(arg_value(ARGS, "--settings")))
SESSION = arg_value(ARGS, "--session-id") or arg_value(ARGS, "--resume") or str(uuid.uuid4())
#: "bypassPermissions" never asks on its own screen, as Claude Code does in it.
MODE = arg_value(ARGS, "--permission-mode") or "default"
CWD = os.getcwd()
#: Where Claude Code keeps a session's transcript: a folder under
#: ~/.claude/projects named after the working folder, every character that is
#: not a letter or a digit made a dash, and a file named after the session.
#: The program reads it from there for the Read tab (one/transcripts.py), and
#: will read nothing that is anywhere else.
TRANSCRIPT = os.path.join(os.environ.get("HOME", "/tmp"), ".claude", "projects",
                          re.sub(r"[^A-Za-z0-9]", "-", CWD), SESSION + ".jsonl")
os.makedirs(os.path.dirname(TRANSCRIPT), exist_ok=True)
#: The flags that take a value, so a value is never mistaken for the prompt.
VALUED = {"--settings", "--permission-mode", "--model", "--name", "--debug-file", "--resume",
          "--session-id", "--append-system-prompt", "--effort"}


def positional(args):
    rest, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in VALUED:
            skip = True
        elif not a.startswith("--"):
            rest.append(a)
    return rest


PROMPT = (positional(ARGS) or [""])[-1]
#: A suggested next prompt to draw faint at the next prompt ("SUGGEST: ").
SUGGESTED: dict = {}
APPENDED = arg_value(ARGS, "--append-system-prompt") or ""


#: What it printed, line by line, and how far back the full screen is scrolled.
FULL = {"on": False, "lines": [""], "back": 0}

#: Keys that arrived while it was busy and were not Ctrl-C. read_line takes
#: these before it reads the terminal again, so nothing typed is lost.
PENDING = bytearray()
#: Set by DEAF: Ctrl-C is read and thrown away, so only a signal ends it.
DEAF = {"on": False}
#: The exit code Claude Code gives when SIGTERM ends it: 128 + 15.
TERM_EXIT = 143
#: And when a hangup ends it: 128 + 1. A machine going down sends SIGHUP to
#: whatever is in a terminal it is tearing down, and Claude Code answers it
#: the way it answers SIGTERM: it closes the session and exits with the
#: number. So a run killed by a reboot ends `exited`, with a code and no
#: signal, which is exactly how run 76a0d438 ended on 22 September 2026.
#: Until this was here the stand-in had no handler and simply died on the
#: signal, so no world in this repository could make that shape happen.
HUP_EXIT = 129
#: The two stopping signals this stand-in answers, and the code each leaves.
#: Both are "something stopped it" rather than "it broke", which is the whole
#: distinction `one.views.ended_state` turns into a colour.
STOP_EXIT = {int(signal.SIGTERM): TERM_EXIT, int(signal.SIGHUP): HUP_EXIT}


def eaten_ctrl_c():
    """Whether Ctrl-C arrived while it was busy, and using it up if it did.

    Claude Code answers Ctrl-C during a turn by stopping what it is doing, and
    that press is used up: it does not count towards the two presses that make
    it leave, and the prompt never sees it. The program stops a run by pressing
    twice half a second apart, and on 16 September 2026 the first press landed
    inside the tidying that follows a turn on a machine at 96% of its
    processor. Only the second reached the prompt, which armed "Press Ctrl-C
    again to exit" and nothing more, so the session stayed open until SIGTERM
    took the terminal away and it exited 143 - and six finished runs were
    called failed.
    """
    hit = False
    while os.isatty(0) and select.select([0], [], [], 0)[0]:
        ch = os.read(0, 1)
        if not ch:
            break
        if ch == b"\x03":
            hit = True
        else:
            PENDING.extend(ch)
    return hit


def on_stop(signum, *_):
    """A stopping signal, as Claude Code answers one.

    The session is put away and the process exits 128 plus the signal's own
    number, which is how a stopped run is told apart from a broken one:
    SIGTERM leaves TERM_EXIT and a hangup leaves HUP_EXIT, and neither of them
    is the run's own doing.
    """
    hook("SessionEnd", reason="other")
    out("\nResume this session with:\n")
    os._exit(STOP_EXIT.get(int(signum), 128 + int(signum)))


def out(text):
    lines = FULL["lines"]
    for ch in text:
        if ch == "\n":
            lines.append("")
        elif ch == "\b":
            lines[-1] = lines[-1][:-1]
        elif ch != "\r":
            lines[-1] += ch
    if FULL["on"]:
        draw()
    else:
        sys.stdout.write(text.replace("\n", "\r\n"))
        sys.stdout.flush()


def draw():
    """The full screen: the end of what it printed, or further back when scrolled."""
    try:
        cols, rows = os.get_terminal_size(1)
    except OSError:
        cols, rows = 80, 24
    lines = FULL["lines"]
    FULL["back"] = max(0, min(FULL["back"], len(lines) - rows))
    end = len(lines) - FULL["back"]
    shown = lines[max(0, end - rows):end]
    sys.stdout.write("\x1b[H\x1b[2J" + "".join(
        f"\x1b[{i + 1};1H{line[:cols]}" for i, line in enumerate(shown)))
    sys.stdout.flush()


def fullscreen():
    FULL["on"] = True
    signal.signal(signal.SIGWINCH, lambda *_: draw())
    sys.stdout.write("\x1b[?1049h\x1b[?1000h\x1b[?1002h\x1b[?1003h\x1b[?1006h\x1b[?2004h")
    draw()


def hook(event, **fields):
    """Send one hook, wait for the answer, and return it."""
    entries = SETTINGS.get("hooks", {}).get(event) or []
    answer = {}
    for group in entries:
        for h in group.get("hooks", []):
            body = {"session_id": SESSION, "transcript_path": TRANSCRIPT, "cwd": CWD,
                    "hook_event_name": event, "permission_mode": MODE,
                    "prompt_id": str(uuid.uuid4())}
            body.update(fields)
            if h.get("type") == "command":
                # As Claude Code runs a command hook: the payload on its input.
                try:
                    p = subprocess.run(["sh", "-c", h["command"]], input=json.dumps(body),
                                       capture_output=True, text=True, timeout=h.get("timeout", 60))
                    answer = json.loads(p.stdout) if p.stdout.strip() else {}
                except Exception as exc:
                    out(f"[hook {event} failed: {type(exc).__name__}]\n")
                continue
            request = urllib.request.Request(h["url"], data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=h.get("timeout", 60)) as r:
                    text = r.read().decode() or "{}"
                answer = json.loads(text) if text.strip() else {}
            except Exception as exc:  # a hook that fails is not fatal, as in Claude Code
                out(f"[hook {event} failed: {type(exc).__name__}]\n")
    return answer


def record(kind, content, **fields):
    """One record of the transcript, in the shape Claude Code 2.1.280 writes."""
    body = {"parentUuid": None, "isSidechain": False, "type": kind,
            "message": {"role": kind, "content": content},
            "uuid": str(uuid.uuid4()), "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "cwd": CWD, "sessionId": SESSION}
    body.update(fields)
    with open(TRANSCRIPT, "a") as fh:
        fh.write(json.dumps(body) + "\n")


def transcript(text):
    """What it said, as an assistant message of the transcript."""
    record("assistant", [{"type": "text", "text": text}])


def prompted(text, meta=False):
    """What it was asked, as the person's message of the transcript. The
    program's follow-up at the end of a turn is written as Claude Code writes
    a Stop hook's reason: a message of its own, marked as not the person's."""
    if meta:
        record("user", "Stop hook feedback:\n" + text, isMeta=True)
    else:
        record("user", text)


#: What the next tool call leaves out, to test what the program does when a
#: hook never arrives, as seen on the server on 14 September: "pre" skips
#: PreToolUse, so the call reaches the program only through PermissionRequest;
#: "all" skips both, as a read-only command Claude Code allows by itself does.
SKIP = {"next": None}

#: The connection losses still to come (APIERROR), and what the turn after
#: them carries on with: the lines the lost turn never reached.
API_FAIL = {"left": 0, "error": "server_error", "hook": True}
RESUME = []
LOST = "API Error: Connection lost mid-response. The response above may be incomplete."


def lose_connection(said):
    """End the turn as Claude Code does when the model's connection drops."""
    API_FAIL["left"] -= 1
    if said:
        transcript(said)
        out(f"\n{said}\n")
    record("assistant", [{"type": "text", "text": LOST}], isApiErrorMessage=True,
           error=API_FAIL["error"], apiError="connection_failed", model="<synthetic>")
    record("system", None, subtype="turn_duration")
    out(f"\n  {LOST}\n")
    if API_FAIL["hook"]:
        hook("StopFailure", error=API_FAIL["error"], error_details=None,
             last_assistant_message=LOST)
    time.sleep(0.5)
    hook("Notification", notification_type="idle_prompt",
         message="Claude is waiting for your input")


def tool(name, tool_input, act):
    call = "toolu_01" + uuid.uuid4().hex[:22]
    record("assistant", [{"type": "tool_use", "id": call, "name": name, "input": tool_input}])
    result = run_tool(call, name, tool_input, act)
    ok = not result.startswith("refused")
    record("user", [{"type": "tool_result", "tool_use_id": call, "content": result,
                     "is_error": not ok or TOOL_FAILED.pop("failed", False)}])
    return result


#: Whether the last tool call's command failed, for its result in the transcript.
TOOL_FAILED = {}


def run_tool(call, name, tool_input, act):
    skip, SKIP["next"] = SKIP["next"], None
    if skip is None:
        answer = hook("PreToolUse", tool_name=name, tool_input=tool_input, tool_use_id=call)
        decision = (answer.get("hookSpecificOutput") or {}).get("permissionDecision", "ask")
    elif skip == "all":
        decision = "allow"
    else:
        decision = "ask"
    if decision == "deny":
        why = (answer.get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")
        out(f"  Refused: {why}\n")
        return f"refused: {why}"
    if decision == "ask" and MODE == "bypassPermissions":
        decision = "allow"
    if decision == "ask" and SETTINGS.get("hooks", {}).get("PermissionRequest"):
        # About to ask on its own screen: the PermissionRequest hook first.
        answer = hook("PermissionRequest", tool_name=name, tool_input=tool_input,
                      permission_suggestions=[])
        behaviour = ((answer.get("hookSpecificOutput") or {}).get("decision") or {}).get("behavior")
        if behaviour == "deny":
            why = ((answer.get("hookSpecificOutput") or {}).get("decision") or {}).get("message", "")
            out(f"  Refused: {why}\n")
            return f"refused: {why}"
        if behaviour == "allow":
            decision = "allow"
    if decision != "allow":
        # What Claude Code does when no hook decided: ask on its own screen,
        # and a few seconds later send a notification that it is waiting.
        out(f"  [{name} needs permission on this screen: y/n] ")
        hook("Notification", notification_type="permission_prompt",
             message=f"Claude needs your permission to use {name}")
        line = read_line()
        if line.strip().lower() != "y":
            return "refused on screen"
    started = time.time()
    result, ok = act()
    if not ok:
        TOOL_FAILED["failed"] = True
    hook("PostToolUse", tool_name=name, tool_input=tool_input, tool_use_id=call,
         duration_ms=int((time.time() - started) * 1000),
         tool_response={"stdout": result} if ok else {"is_error": True, "stderr": result})
    out(f"  {name}: {result.strip()[:200]}\n")
    return result


def bash(command):
    def act():
        p = subprocess.run(command, shell=True, cwd=CWD, capture_output=True, text=True)
        return (p.stdout + p.stderr), p.returncode == 0
    return tool("Bash", {"command": command, "description": command[:40]}, act)


def write(path, text):
    def act():
        full = os.path.join(CWD, path)
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        with open(full, "w") as fh:
            fh.write(text + "\n")
        return f"wrote {path}", True
    return tool("Write", {"file_path": os.path.join(CWD, path), "content": text}, act)


#: Commands started and not waited for, named in every Stop hook from then on.
BACKGROUND = []
#: Helpers and wake-ups still to come back: [when, what, the prompt it brings].
LATER = []
#: Lines the next helper's notification carries out.
ONWAKE = []


class Woken(Exception):
    """Something the session started came back while it sat at its prompt."""

    def __init__(self, prompt):
        super().__init__(prompt)
        self.prompt = prompt


def in_flight():
    """What a Stop hook names: the background work and the scheduled wake-ups."""
    tasks = list(BACKGROUND) + [{"id": f"t{i}", "type": "shell" if kind == "command" else "subagent",
                                 "status": "running", "description": what}
                                for i, (_, what, _, kind) in enumerate(LATER) if kind in ("helper", "command")]
    crons = [{"id": f"c{i}", "schedule": "* * * * *", "recurring": False, "prompt": prompt}
             for i, (_, _, prompt, kind) in enumerate(LATER) if kind == "cron"]
    return tasks, crons


def next_woken():
    """The prompt of whatever is due, or None, and how long until the next."""
    if not LATER:
        return None, None
    LATER.sort(key=lambda x: x[0])
    when, what, prompt, kind = LATER[0]
    left = when - time.time()
    if left > 0:
        return None, left
    LATER.pop(0)
    return prompt, 0


def cut_off():
    """The session ends by itself, mid-turn, exit code 0 (``CUTOFF``)."""
    hook("SessionEnd", reason="other")
    os._exit(0)


def cut_off_again():
    """Whether this start of the session is one ``CUTOFF`` said would end by itself too."""
    try:
        with open(TRANSCRIPT + ".cutoff") as fh:
            left = int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return False
    if left <= 0:
        return False
    with open(TRANSCRIPT + ".cutoff", "w") as fh:
        fh.write(str(left - 1))
    return True


def work(prompt):
    """Carry out one prompt, then end the turn, doing any follow-up the Stop hook gives."""
    if cut_off_again():
        prompted(prompt)
        cut_off()
    said = None
    again = False
    tidying = 0.0
    while True:
        prompted(prompt, meta=again)
        if API_FAIL["left"] > 0:
            # Still losing its connection: the turn ends before anything is done.
            lose_connection(None)
            return
        lines = list(RESUME) + prompt.splitlines()
        RESUME.clear()
        for i, line in enumerate(lines):
            line = line.strip()
            if line.startswith("APIERROR: "):
                words = line[10:].split()
                API_FAIL["error"] = words[0] if words else "server_error"
                API_FAIL["left"] = int(words[1]) if len(words) > 1 and words[1].isdigit() else 1
                API_FAIL["hook"] = "nohook" not in words
                RESUME.extend(lines[i + 1:])
                lose_connection(said)
                return
            if line.startswith("RUN: "):
                bash(line[5:])
            elif line.startswith("BACKGROUND: "):
                # As Claude Code 2.1.316 names a background shell in a Stop hook.
                BACKGROUND.append({"id": f"b{len(BACKGROUND)}", "type": "shell", "status": "running",
                                   "description": line[12:], "command": line[12:]})
            elif line.startswith(("HELPER: ", "COMMAND: ")):
                shell = line.startswith("COMMAND: ")
                secs, _, what = line.partition(": ")[2].partition(" ")
                lines = "\n".join(ONWAKE) or f"SAY: The {'command' if shell else 'helper'} {what} reported."
                ONWAKE.clear()
                who = "Background command" if shell else "Agent"
                LATER.append([time.time() + float(secs), what,
                              f"<task-notification>{who} \"{what}\" finished</task-notification>\n"
                              + lines, "command" if shell else "helper"])
            elif line.startswith("ONWAKE: "):
                ONWAKE.append(line[8:])
            elif line.startswith("WAKEUP: "):
                secs, _, then = line[8:].partition(" ")
                LATER.append([time.time() + float(secs), "wake-up", then, "cron"])
            elif line.startswith("WRITE: "):
                path, _, text = line[7:].partition(" ")
                write(path, text)
            elif line.startswith("COMMIT: "):
                bash(f"git add -A && git commit -q -m {json.dumps(line[8:])}")
            elif line.startswith("SAY: "):
                said = f"{said}\n{line[5:]}" if said else line[5:]
            elif line.startswith("WAIT: "):
                time.sleep(float(line[6:]))
            elif line.startswith("ASK: "):
                hook("Notification", notification_type="permission_prompt", message=line[5:])
                out(f"  ? {line[5:]} ")
                said = f"You answered: {read_line()}"
            elif line.startswith("CRASH: "):
                sys.exit(int(line[7:]))
            elif line.startswith("CUTOFF: "):
                # As run 3fd049d1 went on 5 December 2026: the session ends ("other") and the
                # process exits 0 in the middle of the turn, with nothing asking it to. And
                # again on each of the next n-1 starts of this session, before any work.
                left = int(line[8:] or 1) - 1
                if left > 0:
                    with open(TRANSCRIPT + ".cutoff", "w") as fh:
                        fh.write(str(left))
                cut_off()
            elif line.startswith("LINES: "):
                out("".join(f"line {i:02d}\n" for i in range(1, int(line[7:]) + 1)))
            elif line.startswith("SUGGEST: "):
                # As Claude Code 2.1 does: its own guess at the next prompt,
                # drawn faint in the empty box after the turn, never typed.
                SUGGESTED["text"] = line[9:]
            elif line == "FULLSCREEN":
                fullscreen()
            elif line.startswith("TIDYING: "):
                tidying = float(line[9:])
            elif line == "DEAF":
                DEAF["on"] = True
            elif line == "SKIPHOOK":
                SKIP["next"] = "pre"
            elif line == "NOHOOK":
                SKIP["next"] = "all"
            elif line == "NOSTOP":
                SKIP["stop"] = True
        said = said or f"I read: {prompt.strip()[:120]}"
        transcript(said)
        out(f"\n{said}\n")
        if SKIP.pop("stop", None):
            # As when the Stop hook is lost: Claude Code only says, later, that
            # it is waiting for input.
            hook("Notification", notification_type="idle_prompt",
                 message="Claude is waiting for your input")
            return
        tasks, crons = in_flight()
        answer = hook("Stop", last_assistant_message=said, stop_hook_active=again,
                      background_tasks=tasks, session_crons=crons)
        if answer.get("decision") == "block" and answer.get("reason"):
            prompt, said, again = answer["reason"], None, True
            out("\n[carrying on]\n")
            continue
        # Putting the session away, as Claude Code writes its skills and its
        # config after a turn. The program closes a run the moment its turn
        # ends, so this is exactly where its first Ctrl-C lands, and here as
        # there that press is used up.
        settle = time.time() + tidying
        while time.time() < settle:
            if eaten_ctrl_c():
                out("\n  Interrupted\n")
                break
            time.sleep(0.05)
        return


def read_escape():
    """The rest of an escape sequence after its ESC: a CSI up to its last
    byte, with the three bytes of the mouse in its old form, or one byte."""
    first = os.read(0, 1)
    if first != b"[":
        return first + (os.read(0, 1) if first == b"O" else b"")
    seq = b"["
    while True:
        ch = os.read(0, 1)
        if not ch:
            return seq
        seq += ch
        if seq == b"[M":
            rest = b""
            while len(rest) < 3:
                more = os.read(0, 3 - len(rest))
                if not more:
                    break
                rest += more
            return seq + rest
        if 0x40 <= ch[0] <= 0x7E:
            return seq


#: The pictures Claude Code attaches when their path is pasted at its prompt.
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp")

#: How many it has attached this session, which is the number it shows.
ATTACHED = {"n": 0}


def as_attachments(text):
    """A pasted line with every image path in it replaced by [Image #N].

    This is the one thing a run's terminal relies on that a stand-in could
    easily get wrong by being too kind. Claude Code attaches a picture only
    when its path arrives as a *paste*: measured against Claude Code 2.1.263
    on 16 September, the same path sent key by key stays a path on the screen
    and the picture never reaches the model, which is exactly the fault a
    dropped file had that day (D52). So the distinction lives here, and a
    test that drops a file can tell the two apart.
    """
    out = []
    for word in text.split(" "):
        bare = word.strip("'\"")
        if bare.lower().endswith(IMAGES) and os.path.isabs(bare) and os.path.exists(bare):
            ATTACHED["n"] += 1
            out.append(f"[Image #{ATTACHED['n']}]")
        else:
            out.append(word)
    return " ".join(out)


def read_line():
    """One line from the keyboard, the way a prompt box reads it."""
    buf = []
    pasting = False
    pasted = []
    ctrl_c = 0.0
    while True:
        if PENDING:
            ch = bytes(PENDING[:1])
            del PENDING[:1]
        else:
            if not buf and not pasting:
                # Sitting at the prompt: whatever it started may come back first.
                due, left = next_woken()
                if due is not None:
                    raise Woken(due)
                if left is not None and not select.select([0], [], [], left)[0]:
                    continue
            ch = os.read(0, 1)
        if not ch:
            raise EOFError
        if ch == b"\x1b":
            seq = read_escape()
            if seq == b"[200~":
                pasting = True
                pasted = []
            elif seq == b"[201~":
                pasting = False
                shown = as_attachments(b"".join(pasted).decode("utf-8", "replace"))
                buf.append(shown.encode("utf-8"))
                out(shown.replace("\r", "\n"))
            elif seq.startswith(b"[<") and FULL["on"]:
                # The mouse, in the form 1006: the wheel scrolls the full screen,
                # a press of the first button is said where it was, and letting
                # it go copies, as the fullscreen renderer copies a selection.
                fields = seq[2:-1].split(b";")
                button, where = fields[0], b",".join(fields[1:]).decode()
                if button in (b"64", b"65"):
                    FULL["back"] += 1 if button == b"64" else -1
                    draw()
                elif button == b"0" and seq.endswith(b"M"):
                    out(f"clicked {where}\n")
                elif button == b"0" and seq.endswith(b"m"):
                    copied = base64.b64encode(f"copied at {where}".encode()).decode()
                    sys.stdout.write(f"\x1b]52;c;{copied}\x07")
                    sys.stdout.flush()
            continue
        if ch == b"\x03":
            if DEAF["on"]:
                continue
            if time.time() - ctrl_c < 2.0:
                raise KeyboardInterrupt
            ctrl_c = time.time()
            buf = []
            out("\n  Press Ctrl-C again to exit\n> ")
            continue
        if ch in (b"\x05",):
            continue
        if ch == b"\x15":
            buf = []
            continue
        if ch in (b"\r", b"\n") and not pasting:
            out("\n")
            return b"".join(buf).decode("utf-8", "replace")
        if pasting:
            # Held back until the paste ends: what it says on the screen
            # depends on the whole of it, not on each character as it lands.
            pasted.append(ch)
            continue
        if ch == b"\x7f":
            if buf:
                buf.pop()
                out("\b \b")
            continue
        buf.append(ch)
        out(ch.decode("utf-8", "replace") if ch not in (b"\r", b"\n") else "\n")


def main():
    old = None
    if os.isatty(0):
        old = termios.tcgetattr(0)
        tty.setraw(0)
    for sig in STOP_EXIT:
        signal.signal(sig, on_stop)
    try:
        hook("SessionStart", source="startup")
        out(f"Fake Claude Code, session {SESSION[:8]}\n")
        if APPENDED:
            out("(told the one program's instructions for this session)\n")
            # Kept where a check can read what arrived, as the stand-in for
            # Codex keeps its SessionStart context.
            with open(TRANSCRIPT + ".appended", "w") as fh:
                fh.write(APPENDED)
        if PROMPT:
            hook("UserPromptSubmit", prompt=PROMPT)
            work(PROMPT)
        while True:
            if SUGGESTED.get("text"):
                sys.stdout.write("\u276f \x1b[2m" + SUGGESTED.pop("text") + "\x1b[22m\r\x1b[2C")
                sys.stdout.flush()
            else:
                out("> ")
            try:
                line = read_line()
            except Woken as woken:
                line = woken.prompt
                out("\n[woken]\n")
            if not line.strip():
                continue
            hook("UserPromptSubmit", prompt=line)
            work(line)
    except (KeyboardInterrupt, EOFError):
        hook("SessionEnd", reason="prompt_input_exit")
        out("\nbye\n")
    finally:
        if old is not None:
            termios.tcsetattr(0, termios.TCSADRAIN, old)


if __name__ == "__main__":
    main()
