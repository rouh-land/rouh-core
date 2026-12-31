"""What the recovery page looks like: plain HTML made from plain values, and nothing else.

Part of the protected core (guard/README.md, "The recovery page"). Nothing of Rouh's own screens is
used here - no script, no style, no picture, no font, no cached file - so nothing that breaks them
can break this. It works with scripts off; the few lines of script only follow what is going on,
write times in the reader's own clock, and take Rouh's old files out of this browser.

``designs/rescue/`` holds the design; ``designs/rescue/build.py`` makes its prototype out of these
very functions. Every value that is not a sentence of this file goes through ``e``.
"""
from __future__ import annotations

import html
import time
from pathlib import Path
from urllib.parse import quote

ROOT = "/recover"


def e(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


CSS = """
:root { color-scheme: dark; --bg: #0a0c10; --panel: #12161c; --line: #2b3440; --edge: #6b7888; --text: #e7ecf3; --dim: #a3afbf;
  --accent: #5ec2ff; --accent-ink: #04121c; --focus: #ffd76a; --good: #57d9a3; --bad: #ff8b80; }
@media (prefers-color-scheme: light) { :root { color-scheme: light; --bg: #f5f6f8; --panel: #ffffff; --line: #d3d9e1;
  --edge: #77828f; --text: #12161c; --dim: #4b5563; --accent: #0b6fae; --accent-ink: #ffffff; --focus: #9a6a00; --good: #13795b; --bad: #b42318; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
/* The page is drawn under the clock and the home bar where there is no browser round it (Rouh's iPhone app), so it
   keeps clear of them itself; what scrolls passes behind a strip there, never behind the clock. */
main { --t: 20px; --s: 20px; --b: 48px; max-width: calc(600px + env(safe-area-inset-left, 0px) + env(safe-area-inset-right, 0px)); margin: 0 auto;
  padding: calc(var(--t) + env(safe-area-inset-top, 0px)) calc(var(--s) + env(safe-area-inset-right, 0px)) calc(var(--b) + env(safe-area-inset-bottom, 0px)) calc(var(--s) + env(safe-area-inset-left, 0px)); }
body::before { content: ""; position: fixed; z-index: 1; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); background: var(--bg); }
.who { margin: 0 0 16px; color: var(--dim); font-size: 14px; display: flex; justify-content: space-between; align-items: center; gap: 16px; min-height: 44px; }
.who a { flex: none; font-weight: 600; font-size: 16px; }
h1 { margin: 0 0 8px; font-size: 28px; line-height: 1.2; font-weight: 650; letter-spacing: -.01em; text-wrap: pretty; }
h2 { margin: 32px 0 0; font-size: 16px; line-height: 1.5; font-weight: 600; }
p { margin: 0 0 16px; text-wrap: pretty; }
.lead { color: var(--dim); }
.act { margin: 24px 0 0; }
button, .btn { font: inherit; font-weight: 600; min-height: 48px; padding: 12px 20px; border-radius: 12px; border: 1px solid var(--edge);
  background: transparent; color: var(--text); cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; justify-content: center; text-align: center; }
button:hover, .btn:hover { border-color: var(--text); }
button:active, .btn:active { transform: translateY(1px); }
.main { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
.main:hover { border-color: var(--text); }
:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
.acts { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 24px; }
.acts form { display: contents; }
a { color: var(--accent); }
.tall { display: inline-flex; align-items: center; min-height: 44px; }
.trail { list-style: none; margin: 24px 0 0; padding: 0; }
.trail li { display: grid; grid-template-columns: 24px 1fr; gap: 0 12px; position: relative; padding-bottom: 16px; }
.trail li:last-child { padding-bottom: 0; }
.trail li:not(:last-child)::before { content: ""; position: absolute; left: 11px; top: 24px; bottom: 0; width: 2px; background: var(--line); }
.trail svg { width: 24px; height: 24px; display: block; }
.trail strong { font-weight: 600; }
.trail span { color: var(--dim); font-size: 14px; display: block; }
.good { color: var(--good); } .bad { color: var(--bad); } .plain { color: var(--edge); }
.more { list-style: none; margin: 8px 0 0; padding: 0; border-top: 1px solid var(--line); }
.more li:last-child { border-bottom: 0; }
.more li { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 12px 0; border-bottom: 1px solid var(--line); }
.more span { color: var(--dim); }
.more .btn, .more button { flex: none; min-height: 44px; padding: 8px 16px; }
.note { margin: 24px 0 0; padding: 12px 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--panel); }
.note.wrong { border-color: var(--bad); }
.note p:last-child { margin: 0; }
label { display: block; font-weight: 600; margin: 24px 0 8px; }
input, textarea { font: inherit; width: 100%; min-height: 48px; padding: 12px; border-radius: 12px; border: 1px solid var(--edge); background: var(--panel); color: var(--text); }
textarea { min-height: 112px; resize: vertical; }
pre { margin: 8px 0 0; padding: 12px 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--panel); font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
.bar { height: 4px; border-radius: 2px; background: var(--line); overflow: hidden; margin: 24px 0; }
.bar i { display: block; width: 32%; height: 100%; border-radius: 2px; background: var(--accent); animation: go 1.8s ease-in-out infinite alternate; }
@keyframes go { from { margin-left: 0; } to { margin-left: 68%; } }
@media (prefers-reduced-motion: reduce) { .bar i { animation: none; } button:active, .btn:active { transform: none; } }
@media (max-width: 480px) { main { --t: 8px; --b: 40px; } h1 { font-size: 24px; } .acts > *, .acts button { width: 100%; } }
@media (pointer: coarse) { textarea { resize: none; } }
[hidden] { display: none !important; }
"""

MARKS = {
    "good": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Opened"><circle cx="12" cy="12" r="10"/><path d="M7.5 12.5l3 3 6-7"/></svg>',
    "bad": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" role="img" aria-label="Did not open"><circle cx="12" cy="12" r="10"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7"/></svg>',
    "plain": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="10" stroke-dasharray="3 4"/></svg>',
}

#: Times in the reader's own clock, and the page read again when what it follows has moved.
SCRIPT = """
(function () {
  document.querySelectorAll('time').forEach(function (t) {
    var d = new Date(t.dateTime); if (isNaN(d) || document.body.getAttribute('data-clock') === 'utc') return;
    var today = new Date().toDateString() === d.toDateString();
    t.textContent = d.toLocaleString([], today ? { hour: 'numeric', minute: '2-digit' } : { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' });
  });
  var fresh = document.getElementById('fresh');
  if (fresh && window.caches) {
    fresh.hidden = false;
    fresh.querySelector('button').addEventListener('click', function () {
      var b = this; b.disabled = true;
      var workers = navigator.serviceWorker ? navigator.serviceWorker.getRegistrations().then(function (all) {
        return Promise.all(all.map(function (r) { return r.unregister(); })); }) : Promise.resolve();
      Promise.all([workers, caches.keys().then(function (names) {
        return Promise.all(names.filter(function (n) { return n.indexOf('rouh-static-') === 0; }).map(function (n) { return caches.delete(n); })); })])
        .catch(function () {}).then(function () { location.href = '/'; });
    });
  }
  if (!document.body.hasAttribute('data-follow')) return;
  var was = document.body.getAttribute('data-mark');
  setInterval(function () {
    fetch('/recover/state', { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (s) {
      if (s.mark !== was) location.replace('/recover');
    }).catch(function () {});
  }, 3000);
}());
"""


def when(at, now: float | None = None) -> str:
    """A time, in words without the script and in the reader's own clock with it."""
    if not at:
        return ""
    t = time.gmtime(float(at))
    iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", t)
    return f'<time datetime="{iso}">{t.tm_mday} {time.strftime("%B, %H:%M", t)} UTC</time>'


def whole(title: str, body: str, *, nonce: str = "", name: str = "", out: str = "", follow: str = "",
          mark: str = "", refresh: int = 0, way: bool = True) -> str:
    """One whole page. `way` is the way back to Rouh on top: always, but where the page has it as a button already.
    In Rouh's phone app there is no browser round the page, so without it there is no way out."""
    meta = f'<noscript><meta http-equiv="refresh" content="{refresh}"></noscript>' if refresh else ""
    n = f' nonce="{e(nonce)}"' if nonce else ""
    data = (f' data-follow="{e(follow)}"' if follow else "") + (f' data-mark="{e(mark)}"' if mark else "")
    top = f'<p class="who"><span>{e(name) + ", recovery page" if name else "Rouh recovery page"}</span>{'<a class="tall" href="/">Back to Rouh</a>' if way else ""}</p>'
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex">'
            f'{meta}<title>{e(title)}</title><style{n}>{CSS}</style></head><body{data}><main>{top}{body}</main>'
            f'<script{n}>{SCRIPT}</script></body></html>')


# --- the pieces ------------------------------------------------------------------------------------


def _form(what: str, words: str, token: str, *, main: bool = False, path: str = "", more: str = "") -> str:
    """A press that changes something: a real form, with the token only this page has."""
    return (f'<form method="post" action="{ROOT}/{path or what}"><input type="hidden" name="token" value="{e(token)}">{more}'
            f'<button{" class=main" if main else ""} type="submit">{e(words)}</button></form>')


def _link(where: str, words: str, *, main: bool = False) -> str:
    return f'<a class="btn{" main" if main else ""}" href="{e(where)}">{e(words)}</a>'


def _trail(rows: list) -> str:
    if not rows:
        return ""
    out = []
    for r in rows:
        kind = r.get("mark") if r.get("mark") in MARKS else "plain"
        out.append(f'<li><div class="{kind}">{MARKS[kind]}</div><div><strong>{e(r["label"])}</strong>'
                   f'<span>{when(r.get("at")).join(e(r.get("said")).split("{at}"))}</span>'
                   + (f'<span>{e(r["new"])}</span>' if r.get("new") else "") + '</div></li>')
    return f'<ul class="trail">{"".join(out)}</ul>'


def _note(said: str, wrong: bool = False) -> str:
    return f'<div class="note{" wrong" if wrong else ""}" role="{"alert" if wrong else "status"}"><p>{e(said)}</p></div>' if said else ""


#: What each action is called on its button, and what is said before it is done.
ACTIONS = {
    "back": ("Go back", "Go back to an earlier version?"),
    "update": ("Update now", "Update Rouh?"),
    "restart": ("Start again", "Start Rouh again?"),
}


def home(s: dict, *, token: str, nonce: str = "", said: str = "", wrong: bool = False) -> str:
    """The page itself: what is wrong, the versions, and the one thing to do about it."""
    back, main = s.get("back") or {}, s.get("main") or ""
    lines = []
    if main == "open":
        act = _link("/", "Open Rouh", main=True)
    elif main in ACTIONS:
        act = _link(f"{ROOT}/{main}", {"back": "Go back to the last version that worked", "update": f"Update to {s.get('newer') or 'the newest version'}",
                                       "restart": "Start Rouh again"}[main], main=True)
    else:
        act = ""
    if main != "open" and s.get("running"):
        lines.append(("Try the screen again as it is", _link("/", "Open Rouh")))
    if back.get("ok") and main != "back":
        lines.append((f"The version before, {back['label']}", _link(f"{ROOT}/back", "Go back"), back.get("until")))
    if s.get("newer") and main != "update":
        lines.append((f"A newer version, {s['newer']}", _link(f"{ROOT}/update", "Update now")))
    if main != "restart":
        lines.append(("The same version, stopped and started", _link(f"{ROOT}/restart", "Start again")))
    lines.append(("Tell Rouh’s makers", _link(f"{ROOT}/report", "Report a problem")))
    rows = "".join(f"<li><span>{e(a)}{f', which ran until {when(at[0])}' if at and at[0] else ''}</span>{b}</li>" for a, b, *at in lines)
    if s.get("running"):
        rows += ('<li id="fresh" hidden><span>When Rouh opens elsewhere, but not in this browser</span>'
                 '<button type="button">Load it afresh</button></li>')
    cannot = _note(back.get("why") or "") if back and not back.get("ok") and s.get("broken") else ""
    lead = f'<p class="lead">{e(s["lead"])}</p>' if s.get("lead") else ""
    body = (f'<h1>{e(s["headline"])}</h1>{lead}{_note(said, wrong)}{_trail(s.get("trail") or [])}'
            f'{cannot}{f"<div class=acts>{act}</div>" if act else ""}{"<h2>Other things you can do</h2>" if len(lines) > 1 else ""}'
            f'<ul class="more">{rows}</ul>')
    return whole("Recovery page", body, nonce=nonce, name=s.get("name", ""), follow="state", mark=s.get("mark", ""), refresh=30,
                 way=not s.get("running"))


def sure(s: dict, what: str, *, token: str, nonce: str = "") -> str:
    """Before one of the three is done: what will happen, and what happens to the data."""
    words, ask = ACTIONS[what]
    back = s.get("back") or {}
    said = {
        "back": [f"Rouh goes back to {back.get('label', 'the version before')} and starts again on it.",
                 "Your chats, tasks, files and settings stay. If the older version could not read them as they are now, "
                 "nothing changes and this page says so.",
                 *([back["warn"]] if back.get("warn") else []), "Takes one to five minutes."],
        "update": [f"Rouh tries out {s.get('newer') or 'the newest version'} first, and starts again on it only if it opens.",
                   "Your chats, tasks, files and settings stay.",
                   "Takes five to thirty minutes."],
        "restart": ["Rouh stops and starts on the same version. An answer it is writing now is cut off.",
                    "Your chats, tasks, files and settings stay.",
                    "Takes about a minute."],
    }[what]
    body = (f"<h1>{e(ask)}</h1>" + "".join(f"<p>{e(x)}</p>" for x in said)
            + f'<div class="acts">{_form(what, f"Go back to {back['label']}" if what == "back" and len(back.get("label") or "") in range(1, 24) else words, token, main=True)}{_link(ROOT, "Not now")}</div>')
    return whole(ask, body, nonce=nonce, name=s.get("name", ""))


def going(s: dict, *, nonce: str = "") -> str:
    """While something is being done: what, since when, and nothing to press."""
    g = s.get("going") or {}
    body = (f'<h1>{e(g.get("title") or "Rouh is being repaired")}</h1><p class="lead">{e(g.get("step") or "")}</p>'
            f'<div class="bar" aria-hidden="true"><i></i></div><p class="lead">Started {when(g.get("since"))}{", takes " + e(g["takes"]) if g.get("takes") else ""}. This page says when it is done. You can close it; the work goes on.</p>')
    return whole(g.get("title") or "Working", body, nonce=nonce, name=s.get("name", ""), follow="state",
                 mark=s.get("mark", ""), refresh=10)


def report(s: dict, text: str, *, token: str, nonce: str = "", words: str = "", said: str = "", ready: bool = True) -> str:
    """The problem report: the person's own words, and exactly what goes with them."""
    if not ready:
        body = (f'<h1>Send a problem report</h1><p>{e(said)}</p><h2>What it would say</h2><pre>{e(text)}</pre>'
                f'<div class="acts">{_link(ROOT, "Back")}</div>')
        return whole("Problem report", body, nonce=nonce, name=s.get("name", ""))
    body = (f'<h1>Send a problem report</h1><p class="lead">It goes to Rouh’s makers, with your sign-in email so they can answer.</p>{_note(said, True)}'
            f'<form method="post" action="{ROOT}/report"><input type="hidden" name="token" value="{e(token)}">'
            f'<label for="words">What happened (you may leave this empty)</label><textarea id="words" name="words" maxlength="4000">{e(words)}</textarea>'
            f'<h2>What is sent with it</h2><pre>{e(text)}</pre>'
            f'<div class="acts"><button class="main" type="submit">Send the report</button>{_link(ROOT, "Not now")}</div></form>')
    return whole("Problem report", body, nonce=nonce, name=s.get("name", ""))


def sign_in(*, nonce: str = "", name: str = "", email: str = "", said: str = "", wrong: bool = False, step: str = "email",
            token: str = "", other: bool = False) -> str:
    """Email, then the code from the letter, or the password."""
    head = f'<h1>{"Check your email" if step == "code" else "Sign in to repair Rouh"}</h1>'
    only = "" if wrong else ("" if step == "password" else
                             '<p class="lead">With the email you sign in to Rouh with. A 6-digit code comes to it. Nothing here erases anything of yours.</p>')
    hidden = f'<input type="hidden" name="token" value="{e(token)}">'
    if step == "code":
        body = (f'{head}{"" if wrong else f'<p class="lead">If {e(email)} is the owner’s email, a code is on its way.</p>'}{_note(said, wrong)}'
                f'<form method="post" action="{ROOT}/sign-in">{hidden}<input type="hidden" name="step" value="code"><input type="hidden" name="email" value="{e(email)}">'
                '<label for="code">The 6-digit code</label><input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" required autofocus>'
                f'<div class="acts"><button class="main" type="submit">Sign in</button><button type="submit" form="again">Send a new code</button>{_link(ROOT + "/sign-in?with=password&email=" + quote(email), "Use my password")}</div></form>'
                f'<form id="again" method="post" action="{ROOT}/sign-in">{hidden}<input type="hidden" name="step" value="email"><input type="hidden" name="email" value="{e(email)}"></form>')
    elif step == "password":
        body = (f'{head}{only}{_note(said, wrong)}'
                f'<form method="post" action="{ROOT}/sign-in">{hidden}<input type="hidden" name="step" value="password">'
                f'<label for="email">Email</label><input id="email" name="email" type="text" autocomplete="username" value="{e(email)}" required>'
                '<label for="password">Your Rouh password</label><input id="password" name="password" type="password" autocomplete="current-password" required>'
                f'<div class="acts"><button class="main" type="submit">Sign in</button>{_link(ROOT + "/sign-in", "Email me a code")}</div></form>')
    else:
        body = (f'{head}{only}{_note(said, wrong)}'
                f'<form method="post" action="{ROOT}/sign-in" novalidate>{hidden}<input type="hidden" name="step" value="email">'
                f'<label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email" value="{e(email)}" required>'
                f'<div class="acts"><button class="main" type="submit">Email me a code</button>{_link(ROOT + "/sign-in?with=password", "Use my password")}</div></form>'
                + ('<p class="act"><a class="tall" href="/login?next=/recover">Use a passkey: your fingerprint, face or screen lock</a></p>' if other else ""))
    return whole("Sign in to repair Rouh", body, nonce=nonce, name=name)


def simple(title: str, said: str, *, nonce: str = "", name: str = "", button: str = "Back", where: str = ROOT) -> str:
    return whole(title, f'<h1>{e(title)}</h1><p>{e(said)}</p><div class="acts">{_link(where, button, main=True)}</div>', nonce=nonce, name=name)


# --- the evolving screen ------------------------------------------------------------------------------
# What this Rouh's address shows while Rouh is on its way: Rouh itself, moving, and what is being changed.
# The words, the still picture and the way back need no script; the script counts, asks and brings the 3D.

ORB = Path(__file__).resolve().parent / "orb"
STILL = (ORB / "still.svg").read_text(encoding="utf-8").strip() if (ORB / "still.svg").is_file() else ""

#: After this long it is not calm any more, in seconds; and no answer for this long is no connection.
LATE, LOST = 300, 30

EVOLVING_CSS = """
:root { color-scheme: dark; --void: #000; --text: #e7ecf3; --dim: #a3afbf; --new: #ffc933; --accent: #5ec2ff; --accent-ink: #04121c;
  --edge: #6b7888; --focus: #ffd76a; }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; background: var(--void); }
body { margin: 0; background: var(--void); color: var(--text); font: 17px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
#orb { position: fixed; inset: 0; width: 100%; height: 100%; opacity: 0; transition: opacity .8s ease; pointer-events: none; }
.drawn #orb { opacity: 1; }
.is-late #orb, .is-stopped #orb, .is-lost #orb, .is-late .stage, .is-stopped .stage, .is-lost .stage { filter: saturate(.25) brightness(.6); }
main { position: relative; min-height: 100vh; min-height: 100dvh; display: grid; grid-template-rows: minmax(240px, 1fr) auto;
  padding: env(safe-area-inset-top, 0px) calc(24px + env(safe-area-inset-right, 0px)) calc(16px + env(safe-area-inset-bottom, 0px)) calc(24px + env(safe-area-inset-left, 0px)); }
.stage { display: grid; place-items: center; min-width: 0; min-height: 0; position: relative; }
.stage svg { position: absolute; width: min(100%, 110vh); height: 100%; overflow: visible; transition: opacity .8s ease; }
.drawn .stage svg { opacity: 0; }
.new { stroke-dasharray: 1; animation: grow 90s cubic-bezier(.1, .6, .3, 1) both; }
.bud { opacity: 0; animation: bud 1s 50s ease both; }
@keyframes grow { from { stroke-dashoffset: .85; } to { stroke-dashoffset: 0; } }
@keyframes bud { to { opacity: 1; } }
.say { max-width: 560px; width: 100%; }
h1 { margin: 0 0 12px; font-size: clamp(40px, 11vw, 64px); line-height: 1.04; font-weight: 700; letter-spacing: -.03em; text-wrap: balance; }
p { margin: 0; text-wrap: pretty; }
.lead { margin-top: 20px; color: var(--dim); }
[data-when] { display: none; }
.is-calm [data-when~="calm"], .is-start [data-when~="start"], .is-late [data-when~="late"], .is-stopped [data-when~="stopped"],
.is-lost [data-when~="lost"], .is-ready [data-when~="ready"] { display: block; }
.what { margin: 20px 0 0; padding: 0; list-style: none; display: grid; gap: 16px; }
.what[hidden] { display: none; }
.what b { font-size: 19px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; overflow: hidden; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 5; }
.what span { display: block; margin-top: 2px; color: var(--dim); font-size: 15px; overflow-wrap: anywhere; }
.is-lost .what, .is-start .what { display: none; }
.ways { display: flex; flex-wrap: wrap; gap: 0 24px; margin: 20px 0 0; }
.ways a { display: inline-flex; align-items: center; min-height: 44px; color: #c3ccd8; font-size: 15px; text-decoration: underline; text-decoration-color: #56616f; text-underline-offset: 4px; }
.ways a:hover { color: var(--text); }
.ways a:active { opacity: .7; }
/* Yellow is what is new, and nothing is while Rouh only starts. */
.is-start .new, .is-lost .new, .is-stopped .new { display: none; }
.is-ready .ways { visibility: hidden; }
.is-late .ways, .is-stopped .ways, .is-lost .ways { gap: 12px 24px; margin-top: 24px; }
.is-late .rec, .is-stopped .rec, .is-lost .try { order: -1; min-height: 48px; padding: 12px 20px; border-radius: 12px; background: var(--accent); color: var(--accent-ink); font-size: 17px; font-weight: 600; text-decoration: none; }
.is-late .rec:hover, .is-stopped .rec:hover, .is-lost .try:hover { color: var(--accent-ink); filter: brightness(1.08); }
:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; border-radius: 4px; }
#told { min-height: 24px; font-size: 15px; color: var(--text); }
@media (min-width: 700px) { main { padding-left: 56px; padding-right: 56px; padding-bottom: calc(40px + env(safe-area-inset-bottom, 0px)); } }
@media (min-width: 900px) and (orientation: landscape), (max-height: 560px) and (orientation: landscape) {
  main { grid-template: 1fr / minmax(0, 5fr) minmax(0, 7fr); gap: clamp(24px, 6vw, 96px); align-items: center; padding-top: 16px; padding-bottom: 16px; padding-left: max(24px, 6vw); }
  .stage { order: 2; height: 100%; } h1 { font-size: clamp(36px, 5.4vw, 88px); } }
@media (max-height: 700px) { main { grid-template-rows: minmax(160px, 1fr) auto; } .what { gap: 8px; margin-top: 16px; } .lead { margin-top: 12px; } .ways { margin-top: 8px; } }
@media (max-height: 560px) and (orientation: landscape) { h1 { font-size: 34px; margin-bottom: 4px; } main { grid-template-rows: 1fr; } .what { margin-top: 8px; } .lead { margin-top: 8px; } .what b { font-size: 17px; -webkit-line-clamp: 1; } }
@media (prefers-reduced-motion: reduce) { .new, .bud { animation: none; stroke-dashoffset: .3; } .bud { opacity: 0; } #orb, .stage svg { transition: none; } }
"""

EVOLVING_SCRIPT = """
(function () {
  var b = document.body, root = document.documentElement, next = b.getAttribute('data-next') || '/';
  var began = Date.now() - 1000 * Number(b.getAttribute('data-since') || 0), heard = Date.now(), ready = 0, asking = false;
  var LATE = 1000 * Number(b.getAttribute('data-late')), LOST = 1000 * Number(b.getAttribute('data-lost'));
  var first = b.getAttribute('data-state'), told = document.getElementById('told'), held = b.hasAttribute('data-held');
  function show(state) { if (!b.classList.contains('is-' + state)) b.className = 'is-' + state; }

  // What is being changed. It is in the page when its owner is signed in here; else Rouh said it to this browser as it went.
  var list = document.getElementById('what');
  function tell(what) {
    if (!list.hidden || !what || !what.changes || !what.changes.length) return;
    function line(tag, words) { var li = document.createElement('li'), it = document.createElement(tag); it.textContent = words; li.appendChild(it); list.appendChild(li); return li; }
    what.changes.slice(0, 3).forEach(function (c, i, all) {
      var li = line('b', c.what), after = all[i + 1], from;
      if (after && after.from === c.from) return;
      from = document.createElement('span'); from.textContent = (c.chat ? 'From ' : '') + (c.icon ? c.icon + ' ' : '') + c.from + (c.task ? ' \u00b7 ' + c.task : ''); li.appendChild(from);
    });
    if (what.more) line('span', 'And ' + what.more + ' more');
    list.hidden = false;
  }
  try {
    var kept = JSON.parse(localStorage.getItem('rouh.evolving.what') || 'null');
    if (kept && Date.now() - kept.at < 900000) tell(kept);
  } catch (e) { /* the screen is whole without it */ }

  // Rouh runs: this moment is seen, then the page that was asked for. A phone's app that is not signed in here signs in again itself.
  function go(s) {
    if (ready) return;
    ready = Date.now(); show('ready');
    setTimeout(function () {
      var app = b.hasAttribute('data-app') && !s.started;
      location.replace(app ? 'rouh://open?path=' + encodeURIComponent(next) : next);
      setTimeout(function () { ready = 0; }, 15000);
    }, 900);
  }
  function judge(s) {
    if (s.ok) return go(s);
    if (s.starting === false) return show('stopped');
    show(Date.now() - began > LATE ? 'late' : first === 'start' ? 'start' : 'calm');
  }
  function ask(pressed) {
    if (held || ready || asking) return;
    asking = true;
    var stop = typeof AbortController === 'function' ? new AbortController() : null, late = setTimeout(function () { if (stop) stop.abort(); }, 8000);
    // Rouh's own health answer once it is there, and until then the rescue service's in its place.
    fetch('/healthz', { cache: 'no-store', credentials: 'same-origin', signal: stop ? stop.signal : undefined }).then(function (r) { return r.json(); }).then(function (s) {
      heard = Date.now(); judge(s); tell(s.changed);
      if (pressed) told.textContent = ready ? '' : s.starting === false ? 'Asked. It is still stopped.' : 'Asked. Not ready yet.';
    }).catch(function () {
      if (Date.now() - heard > LOST) show('lost');
      if (pressed) told.textContent = 'Asked. No answer.';
    }).then(function () { clearTimeout(late); asking = false; if (pressed) setTimeout(function () { told.textContent = ''; }, 4000); });
  }
  setInterval(ask, 2500);
  // A device that slept heard nothing because it asked nothing.
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { heard = Date.now(); ask(); } });
  document.querySelector('.try').addEventListener('click', function (e) { e.preventDefault(); ask(true); });

  // Rouh itself, in 3D, once it is here; asked for again, because Rouh's address goes for some seconds on the way.
  var tries = 0;
  function bring() {
    var q = tries ? '?again=' + tries : '';
    Promise.all([import(ORB_JS + q), import(THREE_JS + q), RULES_AT ? fetch(RULES_AT, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw 0; return r.json(); }) : ORB_RULES]).then(function (got) {
      got[0].start(got[1], got[2], { canvas: document.getElementById('orb'), stage: document.querySelector('.stage'),
        still: matchMedia('(prefers-reduced-motion: reduce)').matches,
        // Most of the way in a usual update's time, and never the end before Rouh is there.
        grown: function () { return ready ? 1 : first === 'start' || b.classList.contains('is-lost') || b.classList.contains('is-stopped') ? 0 : 0.16 + 0.76 * (1 - Math.exp(-(Date.now() - began) / 70000)); },
        drawn: function () { root.classList.add('drawn'); }, lost: function () { root.classList.remove('drawn'); } });
    }).catch(function (e) { if (tries++ < 8 && !(e && /WebGL/.test(String(e.message)))) setTimeout(bring, 3000); });
  }
  bring();
}());
"""


def _changing(what: dict | None) -> str:
    """The changes Rouh wrote down as it went (rouh/evolving.py), each with the chat it came from under it."""
    rows, changes = [], list((what or {}).get("changes") or [])[:3]
    for i, c in enumerate(changes):
        last = i + 1 == len(changes) or changes[i + 1].get("from") != c.get("from")
        source = ("From " if c.get("chat") else "") + (f"{c['icon']} " if c.get("icon") else "") + str(c.get("from") or "") + (f" \u00b7 {c['task']}" if c.get("task") else "")
        rows.append(f"<li><b>{e(c.get('what'))}</b>{f'<span>{e(source)}</span>' if last else ''}</li>")
    if rows and what and what.get("more"):
        rows.append(f"<li><span>And {int(what['more'])} more</span></li>")
    return "".join(rows)


def evolving(s: dict, *, nonce: str = "", next: str = "/", app: bool = False) -> str:
    """What this Rouh's address shows while Rouh is on its way. `s`: "planned", whether it stopped on purpose to
    change; "since", how many seconds ago; "starting", whether it is still on its way;
    "changed", what is being changed, only ever for the owner's own signed-in browser. Everything the screen can come to say is in it from the start, for a
    device that hears nothing more."""
    n = f' nonce="{e(nonce)}"' if nonce else ""
    since = max(0, int(s.get("since") or 0))
    state = "stopped" if not s.get("starting", True) else "late" if since > LATE else "calm" if s.get("planned") else "start"
    script = EVOLVING_SCRIPT.replace("ORB_JS", f"'{ROOT}/orb/orb.js'").replace("THREE_JS", f"'{ROOT}/orb/three.js'").replace("RULES_AT", f"'{ROOT}/orb/rules.json'").replace("ORB_RULES", "null")
    settings = '<a href="rouh://settings">Settings</a>' if app else ""
    rows = _changing(s.get("changed"))
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex">'
            f'<meta name="theme-color" content="#000000"><noscript><meta http-equiv="refresh" content="5"></noscript><title>Rouh is evolving</title><style{n}>{EVOLVING_CSS}</style></head>'
            f'<body class="is-{state}" data-state="{state}" data-since="{since}" data-late="{LATE}" data-lost="{LOST}" data-next="{e(next)}"{" data-app" if app else ""}>'
            f'<canvas id="orb" aria-hidden="true"></canvas><main><div class="stage">{STILL}</div><div class="say">'
            '<div role="status">'
            '<h1><span data-when="calm">Rouh is evolving</span><span data-when="start">Rouh is starting</span><span data-when="late">This is taking too long</span>'
            '<span data-when="stopped">Rouh is not running</span><span data-when="lost">No answer from Rouh</span><span data-when="ready">Rouh is ready</span></h1>'
            f'</div><ul class="what" id="what"{"" if rows else " hidden"}>{rows}</ul>'
            '<p class="lead" data-when="calm start">Opens by itself in a minute or two.</p>'
            '<p class="lead" data-when="late stopped">Nothing of yours is lost.</p>'
            '<p class="lead" data-when="lost">Check this device’s internet and Rouh’s computer.</p>'
            f'<div class="ways"><a class="try" href="{e(next)}">Try again</a><a class="rec" href="{ROOT}">Recovery page</a>{settings}</div><p id="told" role="status"></p>'
            f'</div></main><script{n}>{script}</script></body></html>')
