#!/usr/bin/env python3
"""The record of a design, kept in a checkout of Rouh's code while a screen is built.

Every change that a person sees follows one design standard (`rouh/design_standard.py`, `rouh/design/`):
journeys first, one of two directions, a stranger who can say where they are, a self-check at 1440 and
390 px, and on the full tier critic rounds until no blocker is left. This tool writes what was done into
`.design/record.json` in the checkout (never committed: `/.design/` is in .gitignore), and
`land.sh` reads it (`rouh/buildchecks.py`, `design`) before it pushes a change to the screen.

    python3 tools/design/record.py skill                        where the standard is, and what the workspace adds
    python3 tools/design/record.py start --tier full|small --direction world|midnight|brand --what "what is built"
                                                                once, before anything else: it begins the record anew
    python3 tools/design/record.py where --home "Your trips" --screens 6 --lost 1 [--finished]
                                                                the stranger's test (rouh/design/critic.md): on the
                                                                plain boxes, then with --finished on the real look
    python3 tools/design/record.py ease --new DIR/report.json --today DIR2/report.json [--fewest 2,3,1,4,2]
                                                                somebody new did real things in it and on today's
                                                                screen, counted by rouh/design/walk.py; --first "why"
                                                                in place of --today when there is no screen today
    python3 tools/design/record.py journey "Decide a problem" --target "1 click, 5 s" --met --how "..."
    python3 tools/design/record.py designs designs/<screen>     rouh/design/shoot.mjs on the prototype (full tier), before
                                                                the screen's code changes; designs/<screen>/ is
                                                                committed with the change
    python3 tools/design/record.py critic --round 1 --blockers 3 [--report path]
    python3 tools/design/record.py beside --with "the dream journal" --mine 8.5 --theirs 8.5 \
                                   --complaints 10 --again 0    the last critic's comparison with the best screen the
                                                                person has praised, and with what they complained of
    python3 tools/design/record.py states "the reply buttons" --state untouched --state answered \
                                   --state "old turn" --shot a.png --shot b.png   every state looked at, not
                                                                only the first look (both tiers)
    python3 tools/design/record.py subtract --found 4 --removed 4 [--kept "why"] [--report path]
                                                                the one round that only takes away (both tiers)
    python3 tools/design/record.py screens --url http://127.0.0.1:PORT --user U --password P / /evolution/trials
    python3 tools/design/record.py refresh [--since REF]          the same screens checked again on the code
                                                                as it is now, in a test world it stands up
                                                                and takes down itself (what landing does
                                                                when a screen file changed after the check)
    python3 tools/design/record.py cost --usd 12.40              what the run cost, when it is known
    python3 tools/design/record.py holds --url ... --user U --password P   every screen swept for a control a
                                                                hold for help would explain with nothing of its own
    python3 tools/design/record.py show

Landing refuses a change to the screen when: there is no record; a journey is missed; no state beyond the first look
was recorded; the subtractor did not look, or left something with no reason; `screens` found a fault or never ran. On
the full tier also when: no direction is named; a stranger was lost, or never saw the finished screens; nobody new did
real things in it, or its ease of use is under 7 of 10 or worse than today's; the last critic
round left a blocker; it was not set beside the best screen, or came out below it; `designs/<screen>/` (brief.md,
journeys.md, ia.md, states.md, loop-log.md, HANDOFF.md, a-<name>/index.html) is not committed whole, or the screen's own
files changed before its prototype was checked. A new script, style sheet or template is always the full tier. When only
the screen's files changed after `screens`, landing checks them again by itself.

`screens` needs Playwright (`.venv-e2e/bin/python tools/design/record.py screens ...`); the rest is
the standard library. It checks the real screens, signed in, with the same faults as
`rouh/design/shoot.mjs`, which checks only files: sideways scrolling, text cut off at its box's edge, a fixed
panel covering the page, a page that draws almost nothing, script errors, broken images,
requests to other sites, a red dot that leads nowhere (`RouhDots.audit()`, red dots are breadcrumbs), and a
control that a hold for help would explain with no entry of its own (`RouhHoldHelp.audit()`), and a link a hold explains that a phone would still answer with its own
menu over the card (`RouhHoldHelp.menus()`). Each fault blocks the landing until it is fixed and the check is run again.
Whatever the screen, it also opens a chat at four widths and fails when its title header is not the solid bar or the
floating pills that belong there (`HEAD_JS`).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from rouh import design_standard as ds  # noqa: E402 - the standard library only

RECORD = ROOT / ".design" / "record.json"
SHOTS = ROOT / ".design" / "shots"

#: The two widths and the two themes every screen is looked at in.
SIZES = (("desk", 1440, 900), ("phone", 390, 844))
SCHEMES = ("dark", "light")

#: The same checks as the skill's shoot.mjs, run inside the page. Rouh's own words and code
#: (task 169, steps 169-04 and 169-05), so they can live in Rouh's public code.
CHECK_JS = r"""() => {
  const W = window.innerWidth, H = window.innerHeight;
  const shown = e => { const cs = getComputedStyle(e); return cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity > 0.05; };
  const label = e => (e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '')) + ' "' + (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 30) + '"';
  const scrolls = a => { for (; a && a !== document.body; a = a.parentElement) { if (/^(auto|scroll)$/.test(getComputedStyle(a).overflowX)) return true; } return false; };
  const cut = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (cut.length >= 6) break;
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own || !shown(e)) continue;
    const r = e.getBoundingClientRect(); if (r.width <= 2 || r.height <= 2) continue;
    const cs = getComputedStyle(e);
    if (cs.clip !== 'auto' || /inset\(50%\)/.test(cs.clipPath)) continue;
    if (cs.textOverflow === 'ellipsis' || /^(auto|scroll)$/.test(cs.overflowX) || /^(auto|scroll)$/.test(cs.overflowY)) continue;
    if (['INPUT', 'TEXTAREA', 'SELECT', 'OPTION'].includes(e.tagName)) continue;
    // Where the element's own text really is, so a larger touch area drawn by a pseudo-element
    // (::after with a negative inset, as the guide's 44 px targets ask) is not taken for cut text.
    const rg = document.createRange(); let tl = 1e9, tr = -1e9, tb = -1e9;
    for (const n of e.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { rg.selectNodeContents(n); for (const q of rg.getClientRects()) { tl = Math.min(tl, q.left); tr = Math.max(tr, q.right); tb = Math.max(tb, q.bottom); } }
    const wide = e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 0 && (tr > r.right + 2 || tl < r.left - 2);
    const tall = /hidden|clip/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 2 && e.clientHeight > 0 && !(+cs.webkitLineClamp > 0) && tb > r.bottom + 2;
    if (wide || tall) cut.push(label(e) + (wide ? ` ${e.scrollWidth - e.clientWidth}px wider` : '') + (tall ? ` ${e.scrollHeight - e.clientHeight}px taller` : '') + ' than its box');
    else if (r.right > W + 1 && r.left < W && !scrolls(e.parentElement)) cut.push(label(e) + ' runs past the right edge of the screen');
  }
  let ink = 0, chars = 0;
  for (const e of document.body.querySelectorAll('*')) {
    if (!shown(e)) continue;
    const r = e.getBoundingClientRect(); if (r.bottom < 0 || r.top > H || !r.width || !r.height) continue;
    if (['IMG', 'SVG', 'CANVAS', 'VIDEO', 'svg'].includes(e.tagName)) ink += Math.min(r.width, W) * Math.min(r.height, H);
    for (const n of e.childNodes) if (n.nodeType === 3) chars += n.textContent.trim().length;
  }
  const covers = [];
  for (const e of document.body.querySelectorAll('*')) {
    const cs = getComputedStyle(e); if (cs.position !== 'fixed' || !shown(e) || cs.pointerEvents === 'none') continue;
    const r = e.getBoundingClientRect();
    const area = Math.max(0, Math.min(r.right, W) - Math.max(r.left, 0)) * Math.max(0, Math.min(r.bottom, H) - Math.max(r.top, 0));
    if (area > W * H * 0.25) covers.push(label(e) + ` covers ${Math.round(100 * area / (W * H))}% of the screen`);
  }
  return {
    sideways: document.documentElement.scrollWidth > window.innerWidth + 1,
    broken: [...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.getAttribute('src')).map(i => i.getAttribute('src')),
    cut, empty: chars < 40 && ink < W * H * 0.05, chars, covers,
    // Red dots are breadcrumbs (Petar, 15 December 2026): a red mark whose place shows no red
    // mark inside it is a dead end (`dotsAudit` in rouh/static/app/navgroups.js).
    dots: (window.RouhDots && window.RouhDots.audit) ? window.RouhDots.audit() : [],
    // A link into Rouh carries its task's number and icon (Petar, 30 December 2026: "internal links are
    // missing their tasks, their numbers, their icons"; `linksAudit` in rouh/static/app/transcript.js).
    links: (window.RouhLinks && window.RouhLinks.audit) ? window.RouhLinks.audit() : [],
    // Hold for help (Petar, 15 December 2026: "make sure none are empty like that"): a control on the
    // screen that a hold would explain with no entry of its own in rouh/hold_help.json.
    holds: (window.RouhHoldHelp && window.RouhHoldHelp.audit) ? window.RouhHoldHelp.audit().map(g => g.at + ' "' + g.name + '"') : [],
    // A link a hold explains that a phone would answer with its own menu over the card (Petar, 15 December
    // 2026, holding the bell: "Some links ... open up other stuff when you hold your finger").
    menus: (window.RouhHoldHelp && window.RouhHoldHelp.menus) ? window.RouhHoldHelp.menus() : [],
  };
}"""


#: The chat's title header, asked of the real page whatever screen was changed. The owner, 30 December 2026: solid
#: from end to end on a computer, a tablet and a phone whose side bars show; on a phone without them (writing) pills
#: over a blur, with the conversation behind them up to the top of the glass. The conversation is given enough to
#: scroll, scrolled, and each layout is looked at. `rouh/chat_head_guard.py` reads the style sheet for the same.
HEAD_SIZES = (("phone", 390, 844), ("iPad upright", 834, 1194), ("iPad sideways", 1194, 834), ("desk", 1440, 900))
HEAD_JS = r"""async (writing) => {
  const t = document.querySelector('#transcript'), col = document.querySelector('#chatCol'), root = document.documentElement;
  if (!t || !col || !t.getClientRects().length || root.classList.contains('chats-list')) return null;
  const phone = window.innerWidth <= 640;
  if (writing && !phone) return null;
  const more = document.createElement('div');
  more.style.cssText = 'height:4000px;background:repeating-linear-gradient(#888 0 20px,#444 20px 40px)';
  t.appendChild(more);
  t.scrollTop = 1500;
  // Nobody is really typing, so the page's own reading of the keyboard may take the mark off again: it is held on.
  const hold = new MutationObserver(() => { if (!root.classList.contains('kb-up')) root.classList.add('kb-up'); });
  if (writing) { root.classList.add('kb-up'); hold.observe(root, { attributes: true, attributeFilter: ['class'] }); }
  await new Promise(ok => setTimeout(ok, 600));
  const wrong = [], $ = s => col.querySelector(s), box = e => e.getBoundingClientRect();
  const alpha = c => { const m = /^rgba?\(([^)]*)\)$/.exec(c); if (m) { const p = m[1].split(','); return p.length > 3 ? +p[3] : 1; }
    const s = /\/\s*([\d.]+)\)$/.exec(c); return c === 'transparent' ? 0 : s ? +s[1] : 1; };
  const seen = e => !!e && e.getClientRects().length > 0;
  const crumb = $('.crumb'), all = box(col), strips = [...col.querySelectorAll('.fork-strip, .fork-stack')].filter(seen);
  const under = bottom => strips.forEach(s => { if (box(s).top < bottom - 1) wrong.push('a bar at the side runs up behind the title bar'); });
  if (!phone) {
    const lift = $('.chat-head-lift');
    if (seen(lift)) {
      const r = box(lift);
      if (alpha(getComputedStyle(lift).backgroundColor) < 1) wrong.push('the title bar is not solid');
      if (r.left > all.left + 2 || r.right < all.right - 2) wrong.push('the title bar does not run from end to end');
      under(r.bottom);
    } else if (strips.length) wrong.push('the title bar is not above the bars at the sides');
    if (box(crumb).bottom > box(t).top + 1) wrong.push('the conversation runs up behind the title bar');
  } else {
    const back = $('.chat-head-back'), bar = back && getComputedStyle(back, '::after');
    const solid = !writing && col.classList.contains('stripped');
    if (!back) wrong.push('there is nothing behind the title');
    else if (solid) {
      if (+bar.opacity < 1 || alpha(bar.backgroundColor) < 1) wrong.push('the title bar is not solid while the bars at the sides show');
      if (box(back).left > 1 || box(back).right < window.innerWidth - 1) wrong.push('the title bar does not run from end to end');
      under(box(back).top + parseFloat(bar.height));
    } else {
      if (+bar.opacity > 0) wrong.push('a solid bar stands behind the pills');
      if (![...back.children].some(e => { const c = getComputedStyle(e); return c.visibility === 'visible' && /blur/.test(c.backdropFilter || c.webkitBackdropFilter || ''); })) wrong.push('what scrolls behind the pills is not blurred');
      if (box(t).top > 1) wrong.push('the conversation does not reach the top of the glass');
      for (const s of ['.crumb-pill', '.crumb-acts']) { const e = $(s); if (!seen(e)) continue;
        const a = alpha(getComputedStyle(e).backgroundColor); if (a <= 0 || a >= 1) wrong.push(s + ' is not a see-through pill'); }
    }
    if (alpha(getComputedStyle(crumb).backgroundColor) > 0) wrong.push('the row of the title is painted');
  }
  more.remove();
  hold.disconnect();
  if (writing) root.classList.remove('kb-up');
  return [...new Set(wrong)];
}"""


def _chat_head(browser, a, base: str) -> tuple[list[str], str]:
    """The title header of the chat of this world, at four widths. (faults, the last screenshot)."""
    faults, shot = [], ""
    for size, w, h in HEAD_SIZES:
        ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme="dark", has_touch=w < 1200)
        page = ctx.new_page()
        if a.cookie:
            ctx.add_cookies([{"name": c.partition("=")[0], "value": c.partition("=")[2], "url": base} for c in a.cookie])
        if a.user:
            _sign_in(page, base, a.user, a.password)
        _open(page, base + next((p for p in a.paths if p.startswith("/chat/")), "/"))
        page.wait_for_timeout(max(a.settle, 1500))
        got = page.evaluate(HEAD_JS, False)
        page.screenshot(path=str(SHOTS / f"chat-title-header-{w}.png"))
        shot = str((SHOTS / f"chat-title-header-{w}.png").relative_to(ROOT))
        got_writing = page.evaluate(HEAD_JS, True)
        ctx.close()
        if got is not None:
            got += [f"while writing, {g}" for g in got_writing or []]
        if got is None:
            continue   # no conversation on this page: the one program's, or a phone on another pane
        print(f"{'FAIL' if got else 'ok  '} the chat's title header has its layout, {size} ({w} px)"
              + "".join("\n     " + g for g in got))
        faults += [f"the chat's title header has lost its layout ({size}, {w} px): {g}" for g in got]
    return faults, shot


def load() -> dict:
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(rec: dict) -> None:
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    (RECORD.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    RECORD.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def need(rec: dict) -> dict:
    if not rec.get("tier"):
        sys.exit("No design is started here: run `record.py start --tier full|small --what ...` first.")
    return rec


def cmd_skill(_a) -> int:
    print(ds.skill_report(ds.find_skill(ROOT), ROOT))
    return 0


def cmd_start(a) -> int:
    rec = {"tier": a.tier, "what": a.what, "started": time.time(), "journeys": [], "designs": [],
           "critic": [], "screens": {}, "files": {}, "cost_usd": None,
           "version": ds.EASE, "states": [], "subtract": None, "direction": a.direction or "", "where": []}
    found = ds.find_skill(ROOT)
    rec["skill"] = str(found["path"]) if found["path"] else ""
    rec["guide"] = "private" if found["guide"] else "the standard's own"
    save(rec)
    print(f"Started a {a.tier} design: {a.what}")
    print(ds.skill_report(found, ROOT))
    if a.direction == "world":
        # The first app built by this standard took it for granted that there was no plan, and drew in code.
        subprocess.run([sys.executable, str(Path(__file__).with_name("paint.py")), "--can"], check=False)
    return 0


def cmd_direction(a) -> int:
    rec = need(load())
    rec["direction"] = a.direction
    save(rec)
    print(f"Direction: {a.direction}.")
    return 0


def cmd_where(a) -> int:
    """The stranger's test: how many screens somebody who had never seen it could not place."""
    rec = need(load())
    if a.lost > a.screens:
        sys.exit("--lost cannot be more than --screens.")
    rec.setdefault("where", []).append({"home": a.home, "screens": a.screens, "lost": a.lost,
                                        "finished": bool(a.finished), "report": a.report or "", "at": time.time()})
    save(rec)
    print(f"Where am I: lost on {a.lost} of {a.screens} screen(s). Home is {a.home}."
          + (" Mend the structure or the title, and ask a new stranger." if a.lost else ""))
    return 0


def cmd_ease(a) -> int:
    """Ease of use, by arithmetic from what somebody new did in it, and on today's screen (2 January 2027)."""
    rec = need(load())
    if bool(a.today) == bool(a.first):
        sys.exit("Say --today <report of today's screen>, or --first \"why there is no screen today\".")
    read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731
    new = read(a.new)
    fewest = [int(x) for x in a.fewest.split(",")] if a.fewest else None
    if fewest and len(fewest) != len(new):
        sys.exit(f"--fewest has {len(fewest)} numbers for {len(new)} jobs.")
    try:
        rec["ease"] = {**ds.ease_marks(new, read(a.today) if a.today else None, fewest), "first": a.first, "at": time.time()}
    except ValueError as exc:
        sys.exit(f"{exc}.")
    save(rec)
    e = rec["ease"]
    for job, mark in zip(e["jobs"], e["each"]):
        print(f"  {mark:4g}  {job}")
    print(f"Ease of use: {e['mark']:g} of 10" + (f", today's {e['today']:g}." if e["today"] is not None else ".")
          + "".join(f" Landing refuses it: {w}." for w in ds.ease_wrong(rec)))
    return 0


def cmd_journey(a) -> int:
    rec = need(load())
    rec["journeys"] = [j for j in rec["journeys"] if j["name"] != a.name]
    rec["journeys"].append({"name": a.name, "target": a.target, "met": bool(a.met), "how": a.how})
    save(rec)
    print(f"Journey \"{a.name}\": {'met' if a.met else 'MISSED'} ({a.target}).")
    return 0


def cmd_designs(a) -> int:
    rec = need(load())
    env = dict(os.environ)
    nm = _node_modules()
    if nm:
        env["NODE_PATH"] = nm
    shoot = ds.standard(ROOT) / "shoot.mjs"
    # Node finds an ES module's packages from the module's own folder, not NODE_PATH, so the check
    # runs from a copy beside a node_modules that holds playwright.
    run_from = shoot
    if nm:
        stage = ROOT / ".design" / "shoot"
        stage.mkdir(parents=True, exist_ok=True)
        (stage / "shoot.mjs").write_bytes(shoot.read_bytes())
        (stage / "fonts.conf").write_bytes((shoot.parent / "fonts.conf").read_bytes())
        if not (stage / "fonts").exists():
            (stage / "fonts").symlink_to(shoot.parent / "fonts")
        link = stage / "node_modules"
        if not link.exists():
            link.symlink_to(nm)
        run_from = stage / "shoot.mjs"
    out = ROOT / ".design" / "shots" / "designs"
    got = subprocess.run(["node", str(run_from), str(Path(a.folder).resolve()), str(out)],
                         capture_output=True, text=True, env=env)
    said = (got.stdout + got.stderr).strip()
    print(said)
    fails = [ln.strip() for ln in said.splitlines() if ln.startswith("FAIL") or ln.startswith("     ")]
    if "built_before_design" not in rec:
        # The first look at the prototype says whether the screen's code was already written: a full-tier
        # design comes before the code it is for (rouh/design_standard.py, designs_wrong).
        rec["built_before_design"] = ds.screen_files(ROOT)
    rec["designs"].append({"folder": str(a.folder), "at": time.time(), "ok": got.returncode == 0,
                           "faults": fails[:40], "widths": [1440, 390]})
    save(rec)
    return got.returncode


def _node_modules() -> str:
    """A node_modules that holds playwright: the one npx keeps for Playwright MCP, or one beside us."""
    for p in [ROOT / "node_modules", *sorted(Path.home().glob(".npm/_npx/*/node_modules"))]:
        if (p / "playwright").is_dir():
            return str(p)
    return ""


def cmd_critic(a) -> int:
    rec = need(load())
    rec["critic"] = [c for c in rec["critic"] if c["round"] != a.round]
    rec["critic"].append({"round": a.round, "blockers": a.blockers, "report": a.report or "", "at": time.time()})
    rec["critic"].sort(key=lambda c: c["round"])
    save(rec)
    print(f"Critic round {a.round}: {a.blockers} blocker(s).")
    return 0


def cmd_beside(a) -> int:
    """How the design stood beside the best screen the person has praised (1 January 2027)."""
    rec = need(load())
    if a.again > a.complaints:
        sys.exit("--again cannot be more than --complaints.")
    rec["beside"] = {"with": a.with_, "mine": a.mine, "theirs": a.theirs, "complaints": a.complaints,
                     "again": a.again, "report": a.report or "", "at": time.time()}
    save(rec)
    print(f"Beside {a.with_}: {a.mine:g} to {a.theirs:g}; {a.again} of {a.complaints} complaint(s) would be made again."
          + "".join(f" Landing refuses it: {w}." for w in ds.beside_wrong(rec)))
    return 0


def cmd_states(a) -> int:
    """The states of one changed element that were looked at: a screen that is right fresh can be
    cluttered once used (the suggested replies, 20 December 2026)."""
    rec = need(load())
    missing = [s for s in a.shot if not Path(s).is_file()]
    if missing:
        sys.exit(f"No screenshot at {missing[0]}: take one of each state, then record it.")
    if not a.shot:
        sys.exit("Give the screenshot of each state with --shot, so the states were really looked at.")
    rec.setdefault("states", [])
    rec["states"] = [x for x in rec["states"] if x["what"] != a.what]
    rec["states"].append({"what": a.what, "states": a.state, "shots": [str(Path(s).resolve()) for s in a.shot],
                          "at": time.time()})
    save(rec)
    print(f"States of {a.what}: {', '.join(a.state)} ({len(a.shot)} shot(s)). Judge each like the first look; "
          "a label for a state already plain on the screen is noise.")
    return 0


def cmd_subtract(a) -> int:
    """The one round that only takes away, its count, and why anything it found was kept."""
    rec = need(load())
    if a.removed > a.found:
        sys.exit("--removed cannot be more than --found.")
    rec["subtract"] = {"found": a.found, "removed": a.removed, "kept": a.kept, "report": a.report or "",
                       "at": time.time()}
    save(rec)
    left = a.found - a.removed
    print(f"Subtraction round: {a.found} found, {a.removed} removed"
          + (f", {left} kept: {a.kept}" if left and a.kept else
             f", {left} kept with no reason: landing will refuse it until --kept says why" if left else "") + ".")
    return 0


def cmd_cost(a) -> int:
    rec = need(load())
    rec["cost_usd"] = a.usd
    save(rec)
    print(f"Cost: ${a.usd:.2f}")
    return 0


def cmd_screens(a) -> int:
    rec = need(load())
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("screens needs Playwright: run it with .venv-e2e/bin/python (./e2e.sh makes it).")
    base = a.url.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    conf = ds.standard(ROOT) / "fonts.conf"
    if conf.is_file() and sys.platform.startswith("linux"):
        env.setdefault("FONTCONFIG_FILE", str(conf))
    results, total = {}, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(env=env)
        for scheme in SCHEMES:
            for size, w, h in SIZES:
                ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme,
                                          device_scale_factor=2 if size == "phone" else 1)
                if a.cookie:
                    ctx.add_cookies([{"name": c.partition("=")[0], "value": c.partition("=")[2],
                                      "url": base} for c in a.cookie])
                page = ctx.new_page()
                if a.user:
                    _sign_in(page, base, a.user, a.password)
                for path in a.paths:
                    errors, outside = [], []
                    on_console = (lambda m: errors.append(m.text) if m.type == "error" else None)
                    on_error = (lambda e: errors.append(str(e)))
                    on_request = (lambda r: outside.append(r.url) if _outside(r.url, base) else None)
                    page.on("console", on_console)
                    page.on("pageerror", on_error)
                    page.on("request", on_request)
                    _open(page, base + path)
                    page.wait_for_timeout(a.settle)
                    got = page.evaluate(CHECK_JS)
                    page.remove_listener("console", on_console)
                    page.remove_listener("pageerror", on_error)
                    page.remove_listener("request", on_request)
                    tag = f"{_slug(path)}-{scheme}-{size}"
                    shot = SHOTS / f"{tag}.png"
                    page.screenshot(path=str(shot), full_page=False)
                    faults = []
                    if got["sideways"]:
                        faults.append("scrolls sideways")
                    if got["broken"]:
                        faults.append("broken images: " + ", ".join(got["broken"][:5]))
                    errors = [e for e in errors if not _ignorable(e)]
                    if errors:
                        faults.append("script errors: " + " | ".join(errors[:3])[:400])
                    if outside:
                        faults.append("requests to other sites: " + ", ".join(sorted(set(outside))[:5]))
                    if got["cut"]:
                        faults.append("text cut off: " + " | ".join(got["cut"]))
                    if got["empty"]:
                        faults.append(f"draws almost nothing on its first screen ({got['chars']} characters)")
                    if got["covers"]:
                        faults.append("fixed panel over the page: " + " | ".join(got["covers"]))
                    if got.get("dots"):
                        faults.append("red dot that leads nowhere: " + " | ".join(got["dots"][:4]))
                    if got.get("links"):
                        faults.append("link into Rouh without its task's number and icon: " + " | ".join(got["links"][:4]))
                    if got.get("holds"):
                        faults.append(f"held for help with no explanation of its own ({len(got['holds'])}; add each to "
                                      "rouh/hold_help.json): " + " | ".join(got["holds"][:6]))
                    if got.get("menus"):
                        faults.append(f"held link opens the phone's own menu ({len(got['menus'])}; mark it in "
                                      "app/hold_help.js guardLinks): " + " | ".join(got["menus"][:6]))
                    total += len(faults)
                    results.setdefault(path, {})[f"{scheme}-{size}"] = {"faults": faults, "shot": str(shot.relative_to(ROOT))}
                    print(f"{'FAIL' if faults else 'ok  '} {path} {scheme} {size} ({w} px) -> {shot.relative_to(ROOT)}"
                          + ("".join("\n     " + f for f in faults)))
                ctx.close()
        if not a.add:
            head, shot = _chat_head(browser, a, base)
            if head:
                total += len(head)
                results[a.paths[0]]["the chat's title header"] = {"faults": head, "shot": shot}
        browser.close()
    if a.add and rec.get("screens", {}).get("pages"):
        # One more batch of the same check: the pages before it are kept, and the faults counted across all.
        results = {**rec["screens"]["pages"], **results}
        total = sum(len(v.get("faults") or []) for views in results.values() for v in views.values())
    # How it was checked, so landing can check the same screens again by itself (`refresh`): the
    # world, how long each page settled, and whether it needed a cookie rather than a sign-in.
    rec["screens"] = {"at": time.time(), "url": base, "pages": results, "faults": total,
                      "world": a.world or rec.get("screens", {}).get("world") or "",
                      "settle": a.settle, "cookie": bool(a.cookie), "signed_in": bool(a.user)}
    rec["files"] = ds.blobs_now(ROOT, ds.screen_files(ROOT, a.since))
    save(rec)
    print(f"{total} fault(s) on {len(a.paths)} screen(s) at 1440 and 390 px, dark and light."
          + ("" if total else " Now look at every screenshot yourself."))
    return 1 if total else 0


#: The test world `refresh` stands up when the record does not name one: Rouh, signed in.
REFRESH_WORLD = "rouh"
#: Paths checked in one go: about seven at once stalled the second sign-in on a busy machine.
REFRESH_BATCH = 4


def cmd_refresh(a) -> int:
    """The record's screens checked again on the code as it is now, by a machine, with nobody there.

    For the one fault a machine can mend (rouh/design_standard.py, STALE_ONLY): a screen file changed
    after the screen check, by an edit after it or by main's own change to the same file that the
    replay onto main brought in. Landing calls it (rouh/buildchecks.py, ``design``), so finished work
    is never stranded on it (6 December 2026). The pages, the world and the settle are the record's
    own; a test world is stood up with ./e2e.sh serve and taken down after. Exit 0 checked with no
    fault, 1 checked and a fault found (a real design failure, which still blocks), 2 not checked."""
    rec = load()
    screens = rec.get("screens") or {}
    paths = sorted(screens.get("pages") or {})
    if not rec.get("tier") or not paths:
        print("refresh: no screens were ever checked here, so there is nothing to check again", file=sys.stderr)
        return 2
    if screens.get("cookie"):
        print("refresh: these screens were checked with a cookie (the one program's page), which a machine "
              "cannot stand up again by itself", file=sys.stderr)
        return 2
    dirty = subprocess.run(["git", "-c", "safe.directory=*", "status", "--porcelain", "--", *ds.SCREEN_PATHS],
                           cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        print("refresh: the screen files hold changes that are not committed: " + dirty.splitlines()[0],
              file=sys.stderr)
        return 2
    world = screens.get("world") or REFRESH_WORLD
    settle = max(int(screens.get("settle") or 0), 9000)
    import signal

    # Stopped from outside (landing's time limit), it still takes its world down: the finally below.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(2))
    log_path = ROOT / ".design" / "refresh-world.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"refresh: standing up the test world {world} to check {len(paths)} screen(s) again", flush=True)
    with open(log_path, "w") as log:
        proc = subprocess.Popen(["./e2e.sh", "serve", world], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        url, user, password = _world_up(proc, log_path, a.wait)
        if not url:
            tail = log_path.read_text(errors="replace").strip().splitlines()[-3:]
            print("refresh: the test world did not come up: " + " / ".join(tail)[:300], file=sys.stderr)
            return 2
        py = ROOT / ".venv-e2e" / "bin" / "python"
        rc = 0
        for n in range(0, len(paths), REFRESH_BATCH):
            batch = paths[n:n + REFRESH_BATCH]
            args = [str(py if py.exists() else sys.executable), str(Path(__file__).resolve()), "screens", "--url", url,
                    "--settle", str(settle), "--since", a.since, "--world", world]
            if user and screens.get("signed_in", True):
                args += ["--user", user, "--password", password]
            if n:
                args.append("--add")
            began = time.time()
            got = subprocess.run([*args, *batch], cwd=ROOT, capture_output=True, text=True)
            print((got.stdout + got.stderr).strip()[-3000:], flush=True)
            # A check that broke (a traceback also ends 1) wrote nothing: that is "not checked", never a fault.
            if got.returncode not in (0, 1) or float((load().get("screens") or {}).get("at") or 0) < began:
                return 2
            rc = max(rc, got.returncode)
        rec = load()
        rec.setdefault("refreshed", []).append({"at": time.time(), "by": "refresh", "world": world,
                                                "faults": (rec.get("screens") or {}).get("faults", 0)})
        save(rec)
        return rc
    finally:
        _stop_world(proc)


def _world_up(proc, log_path: Path, wait: float) -> tuple[str, str, str]:
    """(address, user, password) once ./e2e.sh serve says its world is up, or ("", "", "")."""
    import re

    end = time.time() + wait
    while time.time() < end:
        text = log_path.read_text(errors="replace") if log_path.exists() else ""
        if "Drive it with a real browser" in text:
            up = text.split(": up", 1)[-1]
            url = re.search(r"https?://127\.0\.0\.1:\d+", up)
            who = re.search(r"sign in\s+(\S+)\s*/\s*(\S+)", up)
            return (url.group(0) if url else "", who.group(1) if who else "", who.group(2) if who else "")
        if proc.poll() is not None:
            return "", "", ""
        time.sleep(2)
    return "", "", ""


def _stop_world(proc) -> None:
    """Take the world down the way a person does (Ctrl-C, so it tears down), then for good."""
    import signal

    if proc.poll() is not None:
        return
    for sig, grace in ((signal.SIGINT, 60), (signal.SIGTERM, 20), (signal.SIGKILL, 5)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            continue


def _open(page, url: str, tries: int = 3) -> None:
    """Open a screen and wait for it to load, trying again when a busy machine stalls the load: on
    7 November 2026 one load in about sixteen stalled past 30 s with the server answering in
    milliseconds, and the whole check died on it. A screen that never loads still fails."""
    for n in range(tries):
        try:
            # The last try waits for the page's own content only: on a machine shared by many runs'
            # worlds a stalled request can hold "load" back for minutes (25 November 2026). The settle
            # wait and the checks (broken images among them) follow either way.
            page.goto(url, wait_until="load" if n < tries - 1 else "domcontentloaded", timeout=45000)
            return
        except Exception as exc:  # noqa: BLE001 - Playwright's TimeoutError; anything else is raised on the last try
            if n == tries - 1 or "Timeout" not in type(exc).__name__:
                raise
            print(f"     {url} did not finish loading in 45 s; trying again ({n + 2} of {tries})")


def _sign_in(page, base: str, user: str, password: str) -> None:
    """Sign in as a person would: the address first, then the password, whichever form it is."""
    page.goto(base + "/login", wait_until="load")
    who = page.locator("input#email, input[name=username], input[name=email]").first
    who.fill(user)
    pw = page.locator("input[type=password]")
    if not pw.count() or not pw.first.is_visible():
        page.locator("button[type=submit]").first.click()
        page.wait_for_load_state("load")
        # Email first: the link and code by email, and the password closed under "Can't get the email?".
        closed = page.locator("details:has(input[type=password]) > summary")
        if closed.count() and not pw.first.is_visible():
            closed.first.click()
        pw.first.wait_for(state="visible", timeout=15000)
    pw.first.fill(password)
    # The password's own form's button: the page may hold another form above it (the email's code).
    own = pw.first.locator("xpath=ancestor::form[1]//button[@type='submit']")
    (own if own.count() else page.locator("button[type=submit]:visible")).first.click()
    # Off the sign-in page as soon as the address changes; the page it lands on may take minutes to
    # finish loading in a test world still indexing its workspace (its panels also ask the server a
    # lot at once), so its load gets longer.
    page.wait_for_url(lambda u: "/login" not in u, timeout=60000, wait_until="commit")
    page.wait_for_load_state("load", timeout=300000)


def _outside(url: str, base: str) -> bool:
    return not (url.startswith(base) or url.startswith("data:") or url.startswith("blob:")
                or url.startswith("about:") or url.startswith("ws://127.0.0.1") or url.startswith("http://127.0.0.1"))


def _ignorable(text: str) -> bool:
    """A test world has no model and no network: what it says about that is not the screen's fault."""
    return any(s in text for s in ("net::ERR_", "Failed to load resource", "WebSocket"))


def _slug(path: str) -> str:
    s = "".join(c if c.isalnum() else "-" for c in path.strip("/")) or "home"
    return s.strip("-")[:60] or "home"


def cmd_show(_a) -> int:
    rec = load()
    if not rec:
        print("No design record here.")
        return 0
    print(ds.summary(rec))
    return 0


def cmd_holds(a) -> int:
    """Every screen reached from the menu, at a desk and on a phone, and every opener of the main page pressed:
    each control a hold for help would explain with no entry of its own (`RouhHoldHelp.audit(true)`), drawn
    or not. Petar, 15 December 2026: "find everything that acquired this ability and make sure none are
    empty". The screen check does the same for the screens a change touches; this sweeps them all."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("holds needs Playwright: run it with .venv-e2e/bin/python (./e2e.sh makes it).")
    base = a.url.rstrip("/")
    found: dict[str, dict] = {}

    def take(page, where: str, size: str) -> None:
        got = page.evaluate("() => window.RouhHoldHelp && window.RouhHoldHelp.audit ? window.RouhHoldHelp.audit(true) : null")
        for g in got or []:
            row = found.setdefault(g["at"] + "|" + g["name"], {**g, "pages": [], "sizes": []})
            for k, v in (("pages", where), ("sizes", size)):
                if v not in row[k]:
                    row[k].append(v)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size, w, h in SIZES:
            ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=size == "phone", has_touch=size == "phone")
            page = ctx.new_page()
            _sign_in(page, base, a.user, a.password)
            page.wait_for_timeout(a.settle)
            if a.say:
                # An answer, so the row under it is there (a world with a stand-in model answers).
                try:
                    page.wait_for_timeout(4000)
                    box = page.locator("#input").first
                    box.click()
                    box.fill(a.say)
                    box.press("Enter")
                    page.wait_for_selector(".turn:not(.user) .turn-acts", timeout=90000)
                    page.wait_for_timeout(2000)
                except Exception as exc:  # noqa: BLE001 - no model in this world: the rest is still swept
                    print(f"     no answer to look under ({type(exc).__name__})")
            take(page, "/", size)
            n = page.evaluate("""() => { const all = [...document.querySelectorAll('button[aria-haspopup], button[aria-expanded="false"]')]
              .filter(b => b.getClientRects().length && !b.closest('.hl-card, .hl-help'));
              all.forEach((b, i) => b.setAttribute('data-holds-sweep', i)); return all.length; }""")
            for i in range(n):
                try:
                    loc = page.locator(f'[data-holds-sweep="{i}"]')
                    if not loc.count() or not loc.first.is_visible():
                        continue
                    loc.first.click(timeout=3000)
                    page.wait_for_timeout(600)
                    take(page, "/ (opened)", size)
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(300)
                    if page.url.rstrip("/") != base:
                        _open(page, base + "/")
                        page.wait_for_timeout(a.settle)
                except Exception:  # noqa: BLE001 - one opener that will not open is not the sweep's fault
                    continue
            hrefs = page.evaluate("""() => [...new Set([...document.querySelectorAll('a[href^="/"]')].map(x => x.getAttribute('href'))
              .filter(x => !/^\\/(api|static|logout|login|setup)/.test(x)))]""")
            for href in sorted(set(hrefs) | set(a.paths)):
                try:
                    _open(page, base + href)
                    page.wait_for_timeout(a.settle)
                    take(page, href, size)
                except Exception as exc:  # noqa: BLE001
                    print(f"     {href}: {type(exc).__name__}")
            ctx.close()
        browser.close()
    for g in sorted(found.values(), key=lambda r: r["at"]):
        print(f"FAIL {g['at']} \"{g['name']}\" on {', '.join(g['pages'][:3])} ({', '.join(g['sizes'])})")
    if a.json:
        Path(a.json).write_text(json.dumps(found, indent=1, ensure_ascii=False))
    print(f"{len(found)} control(s) a hold would explain with no entry of its own" if found
          else "Every control a hold can reach has an entry of its own.")
    return 1 if found else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("skill").set_defaults(fn=cmd_skill)
    s = sub.add_parser("start")
    s.add_argument("--tier", choices=ds.TIERS, required=True)
    s.add_argument("--direction", choices=ds.DIRECTIONS, help="the full tier needs one")
    s.add_argument("--what", required=True)
    s.set_defaults(fn=cmd_start)
    s = sub.add_parser("direction")
    s.add_argument("direction", choices=ds.DIRECTIONS)
    s.set_defaults(fn=cmd_direction)
    s = sub.add_parser("where")
    s.add_argument("--home", required=True, help="the screen that opens first, and why")
    s.add_argument("--screens", type=int, required=True, help="how many screens the stranger was shown")
    s.add_argument("--lost", type=int, required=True, help="on how many of them they were wrong or could not tell")
    s.add_argument("--finished", action="store_true", help="the finished screens, not the plain boxes")
    s.add_argument("--report", default="")
    s.set_defaults(fn=cmd_where)
    s = sub.add_parser("journey")
    s.add_argument("name")
    s.add_argument("--target", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--met", action="store_true")
    g.add_argument("--missed", action="store_true")
    s.add_argument("--how", default="")
    s.set_defaults(fn=cmd_journey)
    s = sub.add_parser("designs")
    s.add_argument("folder")
    s.set_defaults(fn=cmd_designs)
    s = sub.add_parser("critic")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--blockers", type=int, required=True)
    s.add_argument("--report", default="")
    s.set_defaults(fn=cmd_critic)
    s = sub.add_parser("ease")
    s.add_argument("--new", required=True)
    s.add_argument("--today", default="")
    s.add_argument("--first", default="")
    s.add_argument("--fewest", default="")
    s.set_defaults(fn=cmd_ease)
    s = sub.add_parser("beside")
    s.add_argument("--with", dest="with_", required=True)
    s.add_argument("--mine", type=float, required=True)
    s.add_argument("--theirs", type=float, required=True)
    s.add_argument("--complaints", type=int, required=True)
    s.add_argument("--again", type=int, required=True)
    s.add_argument("--report")
    s.set_defaults(fn=cmd_beside)
    s = sub.add_parser("states")
    s.add_argument("what", help="the element that changed, in a few words")
    s.add_argument("--state", action="append", required=True,
                   help="a state looked at: untouched, after acting, closed or expired, repeated further up")
    s.add_argument("--shot", action="append", default=[], help="the screenshot of a state; give each")
    s.set_defaults(fn=cmd_states)
    s = sub.add_parser("subtract")
    s.add_argument("--found", type=int, required=True, help="how many things the round said could go")
    s.add_argument("--removed", type=int, required=True, help="how many of them were taken away")
    s.add_argument("--kept", default="", help="why the rest stayed")
    s.add_argument("--report", default="")
    s.set_defaults(fn=cmd_subtract)
    s = sub.add_parser("cost")
    s.add_argument("--usd", type=float, required=True)
    s.set_defaults(fn=cmd_cost)
    s = sub.add_parser("screens")
    s.add_argument("--url", required=True)
    s.add_argument("--user", default="")
    s.add_argument("--password", default="")
    s.add_argument("--settle", type=int, default=1500, help="milliseconds to wait after a page loads")
    s.add_argument("--cookie", action="append", default=[], metavar="NAME=VALUE",
                   help="a cookie for the address, such as the one program's paired browser's "
                        "(its page has no password to sign in with); may be given more than once")
    s.add_argument("--since", default="origin/main", help="what the screen files are compared with")
    s.add_argument("--world", default="", help="the ./e2e.sh serve world the address is (kept, for refresh)")
    s.add_argument("--add", action="store_true", help="keep the pages checked before and add these")
    s.add_argument("paths", nargs="+")
    s.set_defaults(fn=cmd_screens)
    s = sub.add_parser("refresh")
    s.add_argument("--since", default="origin/main", help="what the screen files are compared with")
    s.add_argument("--wait", type=float, default=600.0, help="seconds to wait for the test world")
    s.set_defaults(fn=cmd_refresh)
    s = sub.add_parser("holds")
    s.add_argument("--url", required=True)
    s.add_argument("--user", required=True)
    s.add_argument("--password", required=True)
    s.add_argument("--settle", type=int, default=2500, help="milliseconds to wait after a page loads")
    s.add_argument("--say", default="Hello, what can you do? TOOL list_memory {}",
                   help="a message sent first, so an answer's row and a tool's line are there")
    s.add_argument("--json", default="", help="also write what was found here")
    s.add_argument("paths", nargs="*", help="more addresses to sweep beyond the menu's")
    s.set_defaults(fn=cmd_holds)
    sub.add_parser("show").set_defaults(fn=cmd_show)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
