"""Rouh's own checks of what a turn for somebody other than the owner may reach (`rouh/turn_reach.py`).

Petar, 29 December 2026: a contact's chat was answered by the owner's own Claude Code session, which read
and saved files not shared with them. Each check here walks everything there is of a kind - every tool of
the registry, every engine, every block of the prompt - so one added tomorrow with nothing said of it fails.
`own.py` lists them; nothing here registers itself.
"""
from __future__ import annotations

import contextlib
import re

from . import expect
from .own_base import CODE


def _turn(**more):
    from rouh import mail_turn

    given = {"mode": mail_turn.ASSESS, "trusted_id": 7, "sender": "sam@rouh-check.example",
             "sender_contact": "p-sam", "thread_id": "t-sam", **more}
    return mail_turn.MailTurn("check-user", "check-org", "m1", **given)


@contextlib.contextmanager
def _as(turn):
    from rouh import mail_turn

    was = mail_turn.CURRENT.set(turn)
    try:
        yield turn
    finally:
        mail_turn.CURRENT.reset(was)


@contextlib.contextmanager
def _with(module, **values):
    old = {k: getattr(module, k) for k in values}
    try:
        for k, v in values.items():
            setattr(module, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(module, k, v)


def _registry_names() -> set[str]:
    """Every tool the registry's source declares, by the name it is declared with."""
    out: set[str] = set()
    for path in [CODE / "rouh" / "tools.py", *sorted((CODE / "rouh" / "toolsets").glob("*.py"))]:
        out |= set(re.findall(r"self\.(?:_own|_add|_tool|_declare)\(\s*\"([a-z_0-9]+)\"", path.read_text("utf-8")))
    return out


def others_have_only_held_tools() -> None:
    """No tool reaches a turn for somebody else unless `turn_reach.HELD` says what holds it to what is theirs."""
    from rouh import capabilities, grants, mail_turn, turn_reach

    names = _registry_names()
    expect(len(names) > 100, f"only {len(names)} tools were found in the registry's source, so this checks nothing")
    listed = {*mail_turn.MAY_USE, *mail_turn.CASE_ONLY, *mail_turn.ASSESS_READS, *mail_turn.GRANT_TOOLS}
    for seed in grants.SEED:
        listed |= set(seed.get("tools") or ())
    for cap in capabilities.catalogue().caps.values():
        listed |= set(cap.tools())
    unsaid = sorted(n for n in listed if not turn_reach.held(n))
    expect(not unsaid, f"offered to somebody else with nothing in turn_reach.HELD saying what holds it: {unsaid}")

    # Even one a grant or a list names: refused until it is described there.
    every = names | listed | {"a_tool_added_tomorrow"}
    for mode in ("", mail_turn.ASSESS, mail_turn.CARRY_OUT):
        turn = _turn(mode=mode, extra_tools=tuple(every), limits=frozenset())
        got = sorted(n for n in every if turn.may_use(n) and n not in turn_reach.HELD)
        expect(not got, f"a turn for somebody else ({mode or 'no case'}) may call {got}")
    for name in ("run_command", "read_workspace", "write_workspace", "page_comments", "synapse_find",
                 "list_memory", "goals", "meeting_read", "slack_read", "what_is_running", "job_status"):
        expect(not _turn(mode=mail_turn.CARRY_OUT, extra_tools=(name,)).may_use(name),
               f"a turn for somebody else may call {name}")
    own = mail_turn.MailTurn("check-user", "check-org", "m2", from_owner=True)
    expect(own.may_use("read_workspace") and own.may_use("a_tool_added_tomorrow"),
           "the owner's own mail lost a tool")


def others_never_reach_the_owners_session() -> None:
    """Claude Code, with its shell and every file, answers the owner and nobody else."""
    import asyncio
    import types

    from rouh import claude_code_chats, demo, freechat, incognito, mail_turn, tenancy

    who = types.SimpleNamespace(user_id="check-user", org_id="check-org")
    own = mail_turn.MailTurn("check-user", "check-org", "m2", from_owner=True)
    clockwork = _turn(mode=mail_turn.CARRY_OUT)
    stranger = _turn(mode="", trusted_id=0)
    with _with(claude_code_chats, available=lambda: True, is_on=lambda *a: True), \
            _with(freechat, is_free=lambda c: False), _with(incognito, ids=lambda: set()), \
            _with(demo, on_stage=lambda: False), _with(tenancy, speaker=lambda: who):
        for turn, theirs in ((None, False), (own, False), (_turn(), True), (clockwork, True), (stranger, True)):
            with _as(turn):
                expect(claude_code_chats.applies("chat-check", note=True) is not theirs,
                       "somebody else's message is answered by the owner's Claude Code session" if theirs else
                       "the owner's own chat is no longer answered by Claude Code")
    for engine in (claude_code_chats.turn, freechat.turn):
        with _as(_turn()):
            try:
                asyncio.run(engine(None, "chat-check", None, "x", None, None))
            except RuntimeError as exc:
                expect("somebody else" in str(exc), f"{engine.__module__} failed for another reason: {exc}")
            else:
                expect(False, f"{engine.__module__} answered somebody else's message")


def others_are_told_nothing_of_the_owner() -> None:
    """Every block of live context in the prompt is one somebody else's turn is told, or is left out of it."""
    from rouh import turn_reach

    source = (CODE / "rouh" / "brain_system.py").read_text("utf-8")
    loop = source[source.index("for at, label, source, block in ("):source.index("turn.at(REPLY_RULES_AT)")]
    blocks = {int(n): label for n, label in re.findall(r"^\s+\((\d+), \"([^\"]+)\"", loop, re.M)}
    expect(len(blocks) > 15, f"only {len(blocks)} blocks of context were found, so this checks nothing")
    expect("if theirs and at not in turn_reach.TOLD:" in loop, "the prompt no longer leaves the owner's context out")
    told = {n: label for n, label in blocks.items() if n in turn_reach.TOLD}
    expect(told == {32: "What is turned off in this chat"}, f"somebody else's turn is told {told}")


def others_remember_only_their_own() -> None:
    """In a chat the owner talks in too, a contact's turn is sent their own messages and nothing else."""
    from rouh import case_lines, mail_turn, turn_reach

    note = "[note] {}"
    history = [{"role": "user", "content": "the owner's private question"},
               {"role": "assistant", "content": "a private answer"},
               {"role": "user", "content": note.format("sam")}, {"role": "assistant", "content": "to sam"},
               {"role": "user", "content": note.format("kim")}, {"role": "assistant", "content": "to kim"},
               {"role": "user", "content": note.format("unknown")}, {"role": "assistant", "content": "to nobody"}]
    cases = {case_lines._digest(note.format("sam")): {"contact_id": 7, "sender": "", "thread_id": "t-sam"},  # noqa: SLF001
             case_lines._digest(note.format("kim")): {"contact_id": 8, "sender": "", "thread_id": "t-kim"}}  # noqa: SLF001
    spans = [(2, 4, note.format("sam")), (4, 6, note.format("kim")), (6, 8, note.format("unknown"))]
    with _with(case_lines, entries=lambda h: spans, _cases_for=lambda notes: cases):
        with _as(_turn()):
            expect(turn_reach.their_entries(history) == history[2:4],
                   "a contact's turn was sent more, or less, of the chat than their own messages")
        with _as(_turn(thread_id="t-other", withheld=mail_turn.SLACK_WITHHELD)):
            expect(turn_reach.their_entries(history) == [],
                   "an answer others read was sent a contact's private messages")
        with _as(_turn(trusted_id=0, sender="who@rouh-check.example")):
            expect(turn_reach.their_entries(history) == [], "a stranger's turn was sent the chat")
    source = (CODE / "rouh" / "memory_messages.py").read_text("utf-8")
    expect("if turn and turn_reach.somebody_elses():" in source, "a turn's history is no longer held to whose it is")


def others_read_only_what_is_theirs() -> None:
    """The mail, calendars, contacts and jobs a contact's turn reads are theirs, and the owner's reading is whole."""
    import types

    from rouh import apple_contacts, grants, turn_reach

    sam = types.SimpleNamespace(name="Sam", addresses=["sam@rouh-check.example", "sam@home.example"])
    mine = {"from": "Sam <sam@home.example>", "to": "rouh@rouh-check.example", "thread_id": "t9"}
    theirs = {"from": "Kim <kim@rouh-check.example>", "to": "rouh@rouh-check.example", "thread_id": "t8",
              "subject": "sam@rouh-check.example"}
    person = types.SimpleNamespace(id="p-kim", silos=[])
    with _with(turn_reach, _contact=lambda turn: sam):
        with _as(None):
            expect(turn_reach.may_read_mail(theirs) and turn_reach.mail_query("x") == "x"
                   and turn_reach.calendars() is None and turn_reach.own_contact("p-kim")
                   and turn_reach.own_jobs([{"id": "a"}]) == [{"id": "a"}], "the owner's own reading was narrowed")
        with _as(_turn()):
            expect(turn_reach.may_read_mail(mine), "a contact's own mail cannot be read for them")
            expect(turn_reach.may_read_mail({**theirs, "cc": "Sam <SAM@rouh-check.example>"}),
                   "mail a contact was copied on cannot be read for them")
            expect(turn_reach.may_read_mail({**theirs, "thread_id": "t-sam"}), "their own thread cannot be read")
            expect(not turn_reach.may_read_mail(theirs), "a contact's turn read somebody else's mail to Rouh")
            expect("from:sam@home.example" in turn_reach.mail_query("invoice"), "their search is not narrowed")
            expect(turn_reach.own_contact("p-sam") and not apple_contacts._on_their_side(person),  # noqa: SLF001
                   "a contact's turn looked up somebody else's contact")
            with _with(grants, calendars_of=lambda *a: {}):
                expect(turn_reach.calendars() == frozenset(), "a contact with no calendar given to them reads one")
            with _with(grants, calendars_of=lambda *a: {"cal": ["shared"]},
                       calendar_reach=lambda *a: frozenset({"shared"})):
                expect(turn_reach.calendars() == {"shared"}, "a contact's calendar is not the one given to them")
        with _as(_turn(trusted_id=0)):
            expect(turn_reach.own_jobs([{"id": "abcdefgh"}]) == [], "a stranger's turn was shown jobs")


def shared_page_changes_add_no_script() -> None:
    """Somebody a page is shared with changes its words and look, never what runs in it or what it hands out."""
    from rouh import askai, guest_markup, turn_reach

    page = ('<h1>Plan</h1><p style="color:red">One</p><img src="a.png"><script>const c=[{t:"Old words",n:3}];'
            'show(c);</script>')
    for good in (page.replace("One", "Two (2)"), page.replace("red", "blue"), page.replace("Old", "New"),
                 page.replace("n:3", "n:4"), page.replace("Old words", "It's 3 = 3 (really)"), page.replace("<h1>", '<h1 class="big">'),
                 page + '<a href="https://example.com/x">x</a><p>on time = good</p>'):
        expect(not guest_markup.refused(page, good), f"an ordinary change was refused: {good[-90:]}")
    for bad in ("<script>x()</script>", "<ScRiPt src=//x>", '<img src=x: onerror="x()">', "<svg/onload=x()>",
                '<a href="java&#10;script:x()">x</a>', '<iframe src="https://x.example"></iframe>',
                '<a href="AGENTS.md">x</a>', "<a href='../other/data.csv'>x</a>", '<form action="/api">',
                '<meta http-equiv="refresh" content="0">', '<p style="background:url(b.png)">x</p>',
                '<base href="https://x.example">'):
        expect(guest_markup.refused(page, page + bad), f"a shared page took {bad}")
    for a, b in (("show(c)", "show(c);x()"), ("Old words", "<img src=x onerror=x()>"), ("Old words", '"+x()+"'),
                 ("show", "eval"), ("Old words", "script"), ("Old words", "rouh-page-work"),
                 ("</script>", ";x()</script>")):
        expect(guest_markup.refused(page, page.replace(a, b)), f"a shared page's script took {b}")
    import inspect

    expect("guest_markup.refused(" in inspect.getsource(askai._keep_change),  # noqa: SLF001
           "a change to a shared page is written without the check")
    expect(not turn_reach.notes_shared("1", "org", "")("work/9.x/notes.md"),
           "a visitor with a link is answered from the notes beside the page")
