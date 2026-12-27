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
  var to = document.body.getAttribute('data-follow');
  if (!to) return;
  var was = document.body.getAttribute('data-mark');
  setInterval(function () {
    fetch('/recover/state', { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (s) {
      if (to === 'rouh' ? s.running : s.mark !== was) { if (to === 'rouh') location.reload(); else location.replace('/recover'); };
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


def not_running(s: dict, *, nonce: str = "") -> str:
    """What every other address of this Rouh shows while Rouh itself is not there to answer."""
    starting = s.get("starting", True)
    title = "Rouh is starting" if starting else "Rouh is not running"
    itself = "It opens here by itself when it is ready." if starting else "This page opens Rouh by itself once it runs again."
    body = (f'<h1>{e(title)}</h1><p class="lead">{e((s.get("step") or "") + " " + itself)}</p>'
            + ('<div class="bar" aria-hidden="true"><i></i></div>' if starting else "")
            + f'<div class="acts">{_link(ROOT, "Open the recovery page", main=not starting)}</div>')
    return whole(title, body, nonce=nonce, name=s.get("name", ""), follow="rouh", refresh=5, way=False)
