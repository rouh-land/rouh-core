"""The registry's `trials` tool: the made-up testers, their tries and the list of problems they hit (`rouh/trials/`).

`TrialTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_trial_tools` declares the tool
through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and `_trials` runs it.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import collections
import hashlib
import time


class TrialTools:
    """The tool that reads and runs the usability trials."""

    def _trial_tools(self) -> None:
        """Trials: tries, journeys, problems, testers and teams, read, kept and run."""
        # Trials (`rouh/trials/`): a made-up person tries each change, and the list of problems they hit.
        self._own(
            "trials",
            "Run usability trials, where a made-up tester tries a page of Rouh on a phone, and read and keep what "
            "they found. A job is one request the owner gave (\"test the guide with 10 journeys\"), kept with their own "
            "words; it holds journeys, each one goal a tester is asked to reach (such as signing in for the first time); "
            "and each journey holds its attempts (tries), one tester going through it. "
            "problems from every try and the owner's own confusions build up on one list, in Evolution, Trials, "
            "where the owner discusses each and decides what happens to it. "
            "A try has two modes. Automatic: the tests a feature build runs by itself, fixed by its builder within "
            "the feature's approved scope for at most two rounds, then shipped, with nobody asked. Review: one the "
            "owner asked for in their own words (\"Have Vesela test this\"): a report of the walk-through, results "
            "and suggestions for them to read and discuss, and nothing is fixed from it until they choose. "
            "run (always a review): start one only when the owner asks for someone to test something: page (an address in Rouh, a URL, or gene, "
            "whose page it opens) and goal, one sentence as the tester would put it, never how it was built, and job, "
            "the journey's name in a few words; or job_number to try a journey again. Every run called after the "
            "same words of the owner's is one job: give request_title, the whole request in a few words, the same on "
            "each. It answers with the try's number; "
            "its result comes back when its run finishes. "
            "The lists are a short index, one line each, newest first, 100 lines a page (offset for the next page, "
            "limit for another size), and each says how many match: drill down by number rather than reading "
            "everything. list: the tries, one line each (try number, date, tester, journey, job, phone or desktop, "
            "result), about 25 tokens a line, so the whole list is a few thousand tokens; persona, job_number "
            "(journey), request_number (job), result, device and days narrow it. read (number): one try whole, with "
            "its goal, round, how it managed, every step, the answers to What is this? What do I do here? What "
            "happens when I do it?, its ending and its problems, often 10,000 to 25,000 tokens, so read only the "
            "tries you need. jobs: the journeys, one line each (number, name, job, attempts, latest result and "
            "date, open problems), about 35 tokens a line; persona, request_number and result narrow it. job "
            "(job_number): one journey whole, its goal, page and every attempt with who did it, a few hundred to a "
            "few thousand tokens. problems and problem: the list, about 80 tokens a line and 50 a page (status "
            "open, decided, fixed, set_aside or all; persona, job_number, screen, source owner or persona, days "
            "narrow it), and one with every time it was seen, its discussion and the owner's decision. record: put a "
            "problem on the list by hand, such as something the owner found confusing, in their words. sighting: one "
            "more time a problem was seen. reopen: a fixed problem that is not fixed after all. Closing is never by "
            "hand: only a try that passes closes a problem. decide: the owner's decision on a problem, only on their "
            "own words: verdict wont_fix (with reason, why), decided (with decision, how to fix it) or none to take it "
            "back. personas and persona: the testers, and one whole profile. tester_add: a new tester, from what the "
            "owner said: name, age, job, city, short (one line), them (her, him or them), profile (Markdown written to "
            "them in the second person, a heading a part: home, work, family, money, devices, skills, temperament, "
            "reading, what annoys them, what they want from an assistant, quirks); or describe, one sentence, and the "
            "whole profile is written from it. tester_edit: change one (persona, and the fields to change). "
            "tester_remove and default: take a tester off the list (kept for old tries) or make one try every "
            "change, only when the owner says so in their own words. pause and resume: pause a tester (persona) "
            "or, with no persona, all testing at once, and let them go again, only on the owner's own words "
            "(\"pause Vesela\", \"stop the testing\"). A paused tester starts no automatic try (a build's or a "
            "nightly run's); a review the owner asks for (run) still starts and leaves the pause as it was; a try "
            "already going may finish; they stay on the list and stay the one who tries every "
            "change, so resume puts everything back as it was. A build that meets a pause skips its trial, which "
            "is not a failure. personas says who is paused. fix_chosen (number: a review's try): start one "
            "run that fixes the problems the owner chose from that review (decided, with how), only on their own "
            "words; nothing else from it is touched. Teams: testers are grouped into teams, each tester on one at "
            "most, and every list says each tester's team. The owner asks for a test either way, both equally: by "
            "person (\"Vesela should test the onboarding\": run with persona, that one tester only, exactly as "
            "always) or by team (\"Team UX should test the onboarding\", \"Rouh Launch, try the sign-up\": run "
            "once with team, and every tester on it tries, one try each, all in one job). Give whichever the owner "
            "named; a name given in the other field is still understood. Every try says who did it and their team. "
            "list, jobs, problems, pause and "
            "resume take team too, for what that team's testers did, or to pause or resume all of them; a person "
            "named still means that one person. teams: the teams and who is on each. team_create (team: its name, "
            "members: testers' first names), team_rename (team, name: the new name), team_add and team_remove "
            "(team, members), team_delete (team; its testers stay, on no team): change them, on the owner's own words. "
            "Link a journey as /evolution/testing/journey/<n>, a try "
            "as /evolution/testing/<n>, a problem as /evolution/testing/problem/<n>, a tester as "
            "/evolution/testing/tester/<name>, and the lists as /evolution/testing/problems and /evolution/testing/testers.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["run", "jobs", "job", "list", "read", "problems", "problem",
                                                      "record", "sighting", "reopen", "decide", "personas", "persona",
                                                      "tester_add", "tester_edit", "tester_remove", "default",
                                                      "fix_chosen", "pause", "resume", "teams", "team_create",
                                                      "team_rename", "team_add", "team_remove", "team_delete"]},
                "team": {"type": "string", "description": "A team's name, such as UX or Rouh Launch. For run: every "
                                                          "tester on it tries, one try each, in one job. For list, "
                                                          "jobs and problems: only what its testers did. For pause and "
                                                          "resume: all its testers. For tester_add: the team they "
                                                          "join. For the team actions: which team."},
                "members": {"type": "array", "items": {"type": "string"},
                            "description": "For team_create, team_add and team_remove: testers' first names."},
                "number": {"type": "integer", "description": "For read, problem, sighting, reopen and decide: the try's "
                                                             "or problem's number."},
                "job_number": {"type": "integer", "description": "For job, run and problems: the journey's number."},
                "persona": {"type": "string", "description": "A tester's first name, such as vesela or boris: for run, "
                                                             "the one person asked for (\"Vesela should test it\"). For "
                                                             "pause and resume, leave it out for all testing."},
                "days": {"type": "integer", "description": "For list and problems: only the last this many days."},
                "request_number": {"type": "integer", "description": "For list and jobs: only this job's (the "
                                                                    "owner's request, such as job 23)."},
                "result": {"type": "string", "enum": ["passed", "failed", "running", "queued", "broken", "all"],
                           "description": "For list: only tries with this result; for jobs: only journeys whose "
                                          "latest attempt had it. failed is did not pass, broken could not finish."},
                "offset": {"type": "integer", "description": "For list, jobs and problems: the line to start at, "
                                                            "for the next page of a long index."},
                "limit": {"type": "integer", "description": "For list, jobs and problems: lines a page (100, and "
                                                           "50 for problems, when not said)."},
                "status": {"type": "string", "enum": ["open", "decided", "fixed", "set_aside", "closed", "all"]},
                "source": {"type": "string", "enum": ["persona", "owner", "all"],
                           "description": "For problems: who found them. For record and sighting: owner when it is "
                                          "the owner's own words, persona with persona for a tester's."},
                "screen": {"type": "string", "description": "For problems: only those on this page, by its address. "
                                                            "For record: the page it happened on, when known."},
                "page": {"type": "string", "description": "For run: the address in Rouh to begin at, such as "
                                                          "/evolution/testing, or a public site's whole URL, such as "
                                                          "https://rouh.land, which is opened as it is."},
                "device": {"type": "string", "enum": ["phone", "tablet", "desktop"],
                           "description": "For run: the screen it is tried on, a phone's, a tablet's or a desktop's; "
                                          "leave it out for each tester's usual one. For list: only tries on this "
                                          "screen. For tester_add and tester_edit: the screen they usually use."},
                "gene": {"type": "string", "description": "For run: a gene's key, when the trial is of its page."},
                "goal": {"type": "string", "description": "For run: what the tester wants to do there, in one "
                                                          "sentence, as they would put it: \"You want to see what "
                                                          "Rouh did for you yesterday.\""},
                "job": {"type": "string", "description": "For run: the journey being tested, in a few plain words, "
                                                         "which names it."},
                "request_title": {"type": "string", "description": "For run: the job, the owner's whole request in a "
                                                                   "few words (\"Guide: first-time journeys\"), the "
                                                                   "same for every journey it asks for."},
                "what": {"type": "string", "description": "For record: the problem in one short line."},
                "quote": {"type": "string", "description": "For record and sighting: the words, exactly as said."},
                "how_bad": {"type": "string", "enum": ["blocked", "confused", "annoyed", "minor"]},
                "note": {"type": "string", "description": "For reopen: why."},
                "verdict": {"type": "string", "enum": ["wont_fix", "decided", "none"]},
                "decision": {"type": "string", "description": "For decide with decided: how to fix it."},
                "reason": {"type": "string", "description": "For decide with wont_fix: why it won't be fixed, in the owner's words."},
                "name": {"type": "string", "description": "For tester_add and tester_edit: their name. For "
                                                          "team_rename: the team's new name."},
                "age": {"type": "integer"}, "job_title": {"type": "string",
                                                                                   "description": "For tester_add and tester_edit: their job."},
                "city": {"type": "string"}, "short": {"type": "string"},
                "them": {"type": "string", "enum": ["her", "him", "them"]},
                "profile": {"type": "string", "description": "For tester_add and tester_edit: everything about them."},
                "describe": {"type": "string", "description": "For tester_add: one sentence; the profile is written from it."}},
             "required": ["action"]},
            self._trials, area="self",
            brief="Usability trials: a made-up tester tries a page; what they found")

    async def _trials(self, args, emit):
        """Trials (`rouh/trials/`): its jobs, tries, testers and list of problems, read and kept; a try by hand."""
        from .. import trials as _trials
        from ..tools import _his_own_words, _turns_chat

        who = await self._incubator_who()
        if who is None:
            return "Nobody is signed in here."
        action = str(args.get("action") or "list")
        since = time.time() - int(args["days"]) * 86400 if args.get("days") else None
        persona = str(args.get("persona") or "")
        source = "" if args.get("source") in (None, "", "all") else str(args["source"])
        job_no = args.get("job_number") or None
        team = str(args.get("team") or "").strip()
        # A list, or the same written out as text ("Vesela, Boris", '["Vesela", "Boris"]'): `_testers_named` reads both.
        members = args.get("members") or []
        try:
            # A test is asked for by person or by team, both equally (Petar, 2 December 2026: "I would like to be
            # able to say either Team X should test or Person X should test. both Options."). A name in the other
            # field is still understood: persona "UX" is the team, team "Vesela" is the person.
            if action in ("run", "list", "jobs", "problems", "pause", "resume") and bool(persona) != bool(team):
                said_name = persona or team
                is_tester = await asyncio.to_thread(_trials.is_tester_name, who, said_name)
                is_team = await asyncio.to_thread(_trials.is_team_name, who, said_name)
                if persona and not is_tester and is_team:
                    persona, team = "", said_name
                elif team and not is_team and is_tester:
                    persona, team = said_name, ""
            # A team asked for by name is known before anything is read, so a wrong name is said at once.
            if team and action not in ("team_create",):
                team = (await asyncio.to_thread(_trials._team, who, team)).name
            # The lists are an index, a short line each, page by page (Petar, 2 December 2026): the whole of one
            # try is read, and of one journey job; nothing is cut without the page saying where the rest is.
            result = "" if args.get("result") in (None, "", "all") else str(args["result"])
            req_no = args.get("request_number") or None
            offset = int(args.get("offset") or 0)
            most = int(args.get("limit") or (50 if action == "problems" else 100))
            narrowed = " that match" if (persona or team or since or job_no or req_no or result or args.get("device")) else ""
            if action == "teams":
                got = await asyncio.to_thread(_trials.teams, who)
                every = await asyncio.to_thread(_trials.personas, who)
                loose = [p["first"] for p in every if not p.get("team")]
                if not got:
                    return "There are no teams yet. team_create makes one."
                return "\n".join([_trials.team_line(t) for t in got]
                                 + ([f"On no team: {', '.join(loose)}."] if loose else []))
            if action in ("team_create", "team_rename", "team_add", "team_remove", "team_delete"):
                if action == "team_create":
                    t = await asyncio.to_thread(_trials.team_create, who, team or str(args.get("name") or ""), members)
                    return "Made: " + _trials.team_line(t)
                if action == "team_rename":
                    t = await asyncio.to_thread(_trials.team_rename, who, team, str(args.get("name") or ""))
                    return "Renamed: " + _trials.team_line(t)
                if action == "team_add":
                    t = await asyncio.to_thread(_trials.team_add, who, team, members)
                    return "Now " + _trials.team_line(t)
                if action == "team_remove":
                    t = await asyncio.to_thread(_trials.team_remove, who, team, members)
                    return "Now " + _trials.team_line(t)
                got = await asyncio.to_thread(_trials.team_delete, who, team)
                return (f"Team {got['name']} is gone" + (f"; {', '.join(got['freed'])} stay testers, on no team." if got["freed"] else ".")
                        + " Their old tries are untouched.")
            if action == "jobs":
                got = await asyncio.to_thread(_trials.jobs, who, tester=persona, result=result, team=team)
                if req_no:
                    got = [j for j in got if (j.get("request") or {}).get("number") == int(req_no)]
                if not got:
                    return "No journeys" + (narrowed + "." if narrowed else " yet: nothing has been tried.")
                titles: dict = {}
                for j in got:
                    if j.get("request"):
                        titles.setdefault(j["request"]["number"], j["request"]["title"])
                page, where = _trials.page_of_index([_trials.journey_index_line(j) for j in got], offset=offset, most=most)
                head = [f"{len(got)} journeys{narrowed}, the one tried most lately first. job opens one journey whole: "
                        "its goal, page and every attempt with who did it."]
                if titles:
                    head.append("Their jobs: " + "; ".join(f"job {n}: {t}" for n, t in sorted(titles.items())))
                return "\n".join(head + page + ([where] if where else []))
            if action == "job":
                j = await asyncio.to_thread(_trials.job, who, job_no or args.get("number"))
                lines = [_trials.job_line(j)]
                if j.get("covers"):
                    lines.append(f"Covers: {j['covers']}")
                lines += [f"{len(j['tries'])} attempts, newest first:"] + [("  " + _trials.line_for_model(t)) for t in j["tries"]]
                return "\n".join(lines)
            if action == "list":
                got = await asyncio.to_thread(lambda: _trials.tries_index(
                    who, persona_id=persona, job=job_no, request=req_no, state=result,
                    device=str(args.get("device") or ""), since=since, team=team))
                if not got:
                    return "No tries" + (narrowed + "." if narrowed else " yet.")
                by_state = collections.Counter(t["state"] for t in got)
                by_tester = collections.Counter(t["persona_name"] + (f" ({t['team_name']})" if t.get("team_name") else "")
                                                for t in got)
                page, where = _trials.page_of_index([_trials.try_index_line(t) for t in got], offset=offset, most=most)
                shown = {t["job"]: t["job_name"] for t in got[offset:offset + most] if t.get("job")}
                head = [f"{len(got)} tries{narrowed}, newest first: "
                        + ", ".join(f"{n} {_trials.STATE_WORDS.get(s, s)}" for s, n in by_state.most_common())
                        + ". By tester: " + ", ".join(f"{p} {n}" for p, n in by_tester.most_common())
                        + ". read opens one try whole: its goal, every step, its ending and its problems."]
                tail = ["Journeys on this page: " + "; ".join(f"{n}: {name}" for n, name in sorted(shown.items()))] if shown else []
                return "\n".join(head + page + tail + ([where] if where else []))
            if action == "read":
                t = await asyncio.to_thread(_trials.one, who, args.get("number"))
                lines = [_trials.line_for_model(t)]
                for s in t.get("walk") or []:
                    lines.append(f"Step {s['n']} ({s['title'] or s['screen']}): saw: {s['see']} | thought: {s['think']} "
                                 f"| did: {s['does']}")
                    if s.get("answers"):
                        a = s["answers"]
                        lines.append(f"  What is this? {a.get('what')} | What do I do here? {a.get('how')} | "
                                     f"What happens when I do it? {a.get('then')}")
                if t["state"] in ("queued", "running"):
                    lines.append(f"It is {t['state']} still; its result comes when its run finishes.")
                if t.get("ending"):
                    lines.append(f"Ending, in {t['persona_name']}'s words: {t['ending']}")
                if t.get("nearly_gave_up"):
                    lines.append(f"Nearly gave up: {t['nearly_gave_up']}")
                for f in t.get("found") or []:
                    lines.append(f"Problem {f['number']} at step {f['step']} ({f['how_bad']}, {f['verdict_name'].lower()}): "
                                 f"{f['what']} - \"{f['quote']}\"")
                return "\n".join(lines)
            if action == "problems":
                status = str(args.get("status") or "open")
                screen = _trials.screen_key(args["screen"]) if args.get("screen") else ""
                # Only the page asked for is read whole; the rest is counted by the database (23 thousand open, live).
                def read_page():
                    kw = dict(status="" if status == "all" else status, source=source, persona_id=persona,
                              since=since, job=job_no, team=team)
                    total = _trials.problem_query(who, **kw, screen=screen or None).count()
                    return total, _trials.problems(who, **kw, screen=screen, offset=offset or 0, limit=most or 100)
                total, got = await asyncio.to_thread(read_page)
                if not total:
                    return "No problems on the list" + (" that match." if (persona or team or since or screen or source or job_no) else ".")
                lines = [_trials.problem_line(p) for p in got]
                where = _trials.page_said(total, offset=offset or 0, most=most or 100, shown=len(lines))
                return "\n".join([f"{total} problems. problem opens one whole: every sighting, its discussion and the decision."]
                                 + lines + ([where] if where else []))
            if action == "problem":
                p = await asyncio.to_thread(_trials.problem, who, args.get("number"))
                lines = [_trials.problem_line(p)]
                for k, label in (("expected", "Should have"), ("actual", "What happened"), ("fix", "Suggested fix")):
                    if p.get(k):
                        lines.append(f"{label}: {p[k]}")
                for s in p.get("sightings") or []:
                    lines.append(f"- \"{s['quote']}\" ({s['persona'] or s['source']}"
                                 + (f", try {s['trial']} step {s['step']}" if s.get("trial") else "") + ")")
                for n in p.get("thread") or []:
                    lines.append(f"{'Owner' if n['who'] == 'owner' else 'Rouh'}: {n['text']}")
                if p["status"] == "closed":
                    lines.append(f"Fixed: {p['closed_note']}")
                return "\n".join(lines)
            if action == "decide":
                verdict = "" if args.get("verdict") in (None, "", "none") else str(args["verdict"])
                p = await asyncio.to_thread(lambda: _trials.set_verdict(
                    who, args.get("number"), verdict, decision=str(args.get("decision") or ""),
                    reason=str(args.get("reason") or "")))
                return "Saved: " + _trials.problem_line(p)
            if action == "run":
                # One request is one job, however many journeys it asks for (Petar, 22 November 2026): every run
                # called in this chat after the same words of the person's goes into the same job, which keeps
                # those words as its prompt.
                chat = _turns_chat()
                said = (await asyncio.to_thread(_his_own_words, chat, most=40)) if chat else []
                words = said[0] if said else ""
                request = {"source": "chat", "prompt": words, "title": str(args.get("request_title") or ""),
                           "key": ("chat:" + chat + ":" + hashlib.sha256(words.encode()).hexdigest()[:16]) if chat and words else ""}
                if team and not persona:
                    # A team asked for: every tester on it tries, one try each, all in this one job and journey
                    # (Petar, 2 December 2026: "say what I want to test by team X not person X").
                    crew = await asyncio.to_thread(_trials.team_members, who, team)
                    if not crew:
                        return f"Team {team} has nobody on it yet: team_add puts testers on it."
                    if not request.get("key"):
                        request["key"] = f"team:{team}:{time.time():.3f}"
                    request["title"] = request.get("title") or str(args.get("job") or "")
                    done, failed, jn = [], [], job_no
                    for m in crew:
                        try:
                            one_try = await _trials.run_by_hand(
                                who, persona_id=m["key"], goal=str(args.get("goal") or ""), page=str(args.get("page") or ""),
                                subject=str(args.get("job") or args.get("subject") or ""), gene=str(args.get("gene") or ""),
                                job_no=jn, request=request, device=str(args.get("device") or ""))
                        except _trials.Refused as exc:
                            failed.append(f"{m['first']}: {exc}")
                            continue
                        done.append(one_try)
                        # The same journey for every member, so their tries sit side by side.
                        jn = jn or one_try.get("job")
                    if not done:
                        return f"No try started for team {team}. " + " ".join(failed)
                    r = done[0].get("request") or {}
                    return (f"Team {team}: {len(done)} tries are starting, one each: "
                            + ", ".join(f"{t['persona_name']} in try {t['number']} (/evolution/testing/{t['number']})" for t in done)
                            + f". All are journey {done[0].get('job')}"
                            + (f", in job {r.get('number')} ({r.get('title')}, /evolution/testing/job/{r.get('number')})" if r else "")
                            + ". Each takes a few minutes; their results come back when their runs finish. Tell the owner "
                            "what each found, and fix nothing until they choose what."
                            + (" Not started: " + " ".join(failed) if failed else ""))
                got = await _trials.run_by_hand(who, persona_id=persona, goal=str(args.get("goal") or ""),
                                                page=str(args.get("page") or ""),
                                                subject=str(args.get("job") or args.get("subject") or ""),
                                                gene=str(args.get("gene") or ""), job_no=job_no, request=request,
                                                device=str(args.get("device") or ""))
                r = got.get("request") or {}
                return (got["said"] + f" It is attempt {got['number']} (a review) of journey {got.get('job')}"
                        + (f", in job {r.get('number')} ({r.get('title')}, /evolution/testing/job/{r.get('number')})" if r else "") + f": /evolution/testing/{got['number']}. "
                        "Its result comes back when its run finishes; then tell the owner what was found, and fix "
                        "nothing until they choose what.")
            if action == "record":
                p = await asyncio.to_thread(lambda: _trials.record(
                    who, what=str(args.get("what") or ""), quote=str(args.get("quote") or ""),
                    screen=str(args.get("screen") or ""), how_bad=str(args.get("how_bad") or "confused"),
                    source=source or ("persona" if persona else "owner"), persona_id=persona,
                    chat=str(getattr(self, "session_id", "") or "")))
                return "On the list: " + _trials.problem_line(p)
            if action == "sighting":
                p = await asyncio.to_thread(lambda: _trials.sighting(
                    who, args.get("number"), quote=str(args.get("quote") or ""), how_bad=str(args.get("how_bad") or ""),
                    source=source or ("persona" if persona else "owner"), persona_id=persona))
                return "Seen again: " + _trials.problem_line(p)
            if action == "reopen":
                p = await asyncio.to_thread(lambda: _trials.reopen(who, args.get("number"), note=str(args.get("note") or "")))
                return "Open again: " + _trials.problem_line(p)
            if action == "personas":
                got = await asyncio.to_thread(_trials.testers, who)
                everyone = await asyncio.to_thread(_trials.paused_all, who)
                lines = [f"{p['first']} ({p['id']}" + (f", team {p['team_name']}" if p.get("team_name") else ", no team")
                         + f"): {'Paused' if p['paused'] or everyone else 'Active'}; {p['short']}; "
                         f"{p['tries']} tries, {p['problems']} problems found; "
                         + ("tries every change" if p["default"] else "only when asked for by name")
                         + (f"; {p['running']} try going now" if p.get("running") else "")
                         + (f"; {p['skipped']} tries skipped while paused" if p.get("skipped") else "")
                         for p in got]
                head = ["All testing is paused: no tester starts an automatic try; a review the owner asks for still runs."] if everyone else []
                return "\n".join(head + lines) or "There are no testers."
            if action in ("pause", "resume"):
                on = action == "pause"
                if team and not persona:
                    crew = await asyncio.to_thread(_trials.team_members, who, team)
                    if not crew:
                        return f"Team {team} has nobody on it."
                    for m in crew:
                        await asyncio.to_thread(_trials.set_paused, who, m["key"], on)
                    everyone = await asyncio.to_thread(_trials.paused_all, who)
                    return (f"Team {team} is {'paused' if on else 'resumed'}: " + ", ".join(m["first"] for m in crew)
                            + (". No automatic try starts for them; a review you ask for still runs." if on else ".")
                            + (" All testing is still paused too." if everyone and not on else "")
                            + " Page: /evolution/testing/testers")
                got = await asyncio.to_thread(_trials.set_paused, who, persona, on)
                if got.get("everyone"):
                    return ("All testing is paused: no tester starts an automatic try until you resume it; a review "
                            "you ask for still runs, and a try already going may finish. Page: /evolution/testing/testers" if on else
                            "All testing is resumed. Testers paused on their own stay paused. Page: /evolution/testing/testers")
                tail = " (all testing is still paused too)" if got.get("paused_all") and not on else ""
                return (f"{got['first']} is {'paused: no automatic try starts, and a review you ask for still runs' if on else 'resumed'}{tail}. "
                        f"Page: /evolution/testing/tester/{got['key']}")
            if action == "persona":
                t = await asyncio.to_thread(_trials.tester_read, who, persona)
                return (f"{t['name']}, {t['age'] or '?'}, {t['job']}, {t['city']}"
                        + (f", team {t['team_name']}" if t.get("team_name") else "")
                        + f": /evolution/testing/tester/{t['key']}\n\n{t['profile']}")
            if action in ("tester_add", "tester_edit"):
                fields = {"name": args.get("name"), "age": args.get("age"), "job": args.get("job_title"),
                          "city": args.get("city"), "short": args.get("short"), "them": args.get("them"),
                          "profile": args.get("profile"), "device": args.get("device")}
                fields = {k: v for k, v in fields.items() if v not in (None, "")}
                if action == "tester_add" and args.get("describe") and not fields.get("profile"):
                    draft = await _trials.draft_tester(who, str(args["describe"]))
                    fields = {**{k: v for k, v in draft.items() if v not in (None, "")}, **fields}
                if action == "tester_add":
                    t = await asyncio.to_thread(_trials.add_tester, who, fields, made_by="rouh")
                    if team:
                        await asyncio.to_thread(_trials.team_add, who, team, [t["key"]])
                        t = await asyncio.to_thread(_trials.tester_read, who, t["key"])
                else:
                    t = await asyncio.to_thread(_trials.edit_tester, who, persona, fields)
                return (f"{'Added' if action == 'tester_add' else 'Changed'}: {t['name']}, {t['short']}. Their page: "
                        f"/evolution/testing/tester/{t['key']}")
            if action == "fix_chosen":
                got = await _trials.fix_chosen(who, args.get("number"))
                return got["said"]
            if action == "tester_remove":
                t = await asyncio.to_thread(_trials.remove_tester, who, persona)
                return f"{t['name']} is removed from the testers; their old tries still say who did them."
            if action == "default":
                got = await asyncio.to_thread(_trials.set_default_persona, who, persona)
                return f"{(await asyncio.to_thread(_trials.persona, who, got))['first']} now tries every change."
        except _trials.Refused as exc:
            return str(exc)
        return ("action is run, jobs, job, list, read, problems, problem, record, sighting, reopen, decide, personas, "
                "persona, tester_add, tester_edit, tester_remove, default, fix_chosen, pause, resume, teams, team_create, "
                "team_rename, team_add, team_remove or team_delete.")
