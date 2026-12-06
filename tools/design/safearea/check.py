#!/usr/bin/env python3
"""The phone's edges: every pressable thing on Rouh's screens, at iPhone size with the iPhone's
safe area emulated in Chromium (`Emulation.setSafeAreaInsetsOverride`), must sit outside the status
bar and the Dynamic Island, the home indicator and, lying sideways, the notch's sides, and must be
what a tap at its centre reaches. The open orb's four controls are tapped as a finger would.

Petar, 5 and 6 December 2026 (task 218): "buttons on the native app are covered and I can't press
them. We have to consider all such situations and screens on the native app." Kept here so the next
change to a phone screen can run it again (tools/design/safearea/README.md).

    .venv-e2e/bin/python tools/design/safearea/check.py BASE USER PASSWORD OUTDIR [scene,scene...]

BASE is a test world (`./e2e.sh serve`). It writes a screenshot of every faulty scene and
report.json into OUTDIR, and exits 1 if any scene has a fault. BOTH_THEMES=1 checks light too.
"""
import json, os, sys, time
from playwright.sync_api import sync_playwright

BASE, USER, PW, OUT = sys.argv[1:5]
ONLY = sys.argv[5] if len(sys.argv) > 5 else ''
os.makedirs(OUT, exist_ok=True)

# iPhone 15/16 Pro: 393 x 852 points, status bar with the Dynamic Island 59, home indicator 34;
# landscape: 59 each side, 21 at the bottom.
DEVICES = {
    'portrait': dict(w=393, h=852, ins=dict(top=59, bottom=34, left=0, right=0)),
    'landscape': dict(w=852, h=393, ins=dict(top=0, bottom=21, left=59, right=59)),
}

PRESSABLE = ('button, a[href], input:not([type=hidden]), select, textarea, summary, '
             '[role=button], [role=tab], [role=link], [role=menuitem], [role=switch], [role=checkbox], '
             '[contenteditable=true]')

CHECK_JS = r"""
([sel, ins]) => {
  const W = innerWidth, H = innerHeight, out = [];
  const strips = [];
  if (ins.top) strips.push(['status bar', 0, 0, W, ins.top]);
  if (ins.bottom) strips.push(['home indicator', 0, H - ins.bottom, W, H]);
  if (ins.left) strips.push(['left notch side', 0, 0, ins.left, H]);
  if (ins.right) strips.push(['right notch side', W - ins.right, 0, W, H]);
  const name = el => (el.getAttribute('aria-label') || el.title || el.textContent || el.id || el.className || el.tagName).toString().trim().replace(/\s+/g,' ').slice(0, 50);
  const path = el => { const p = []; for (let e = el; e && e !== document.body && p.length < 4; e = e.parentElement) p.unshift(e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.classList[0] ? '.' + e.classList[0] : '')); return p.join(' > '); };
  for (const el of document.querySelectorAll(sel)) {
    if (el.closest('[inert], [aria-hidden="true"]')) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.pointerEvents === 'none' || +cs.opacity === 0) continue;
    if (r.right <= 0 || r.bottom <= 0 || r.left >= W || r.top >= H) continue;   // off screen
    // Is it live: the topmost thing at its centre (clamped to the screen) is it, or inside it?
    const cx = Math.min(Math.max((r.left + r.right) / 2, 1), W - 1), cy = Math.min(Math.max((r.top + r.bottom) / 2, 1), H - 1);
    const hit = document.elementFromPoint(cx, cy);
    const live = hit && (hit === el || el.contains(hit) || (el.tagName === 'INPUT' && hit.tagName === 'LABEL' && hit.control === el) || hit.contains(el) && hit.tagName === 'LABEL');
    if (!live) {
      // Covered by something small that floats over it (a bar, a chip, a badge), rather than by
      // a dialog or a drawer over the whole page, which covers the page on purpose.
      let f = hit;
      for (; f && f !== document.body; f = f.parentElement) { const p = getComputedStyle(f).position; if (p === 'fixed' || p === 'sticky') break; }
      if (hit && f && f !== document.body && !f.contains(el) && !hit.closest('#notices')) {  // a pop-up notice is put away with its own Later
        const fr = f.getBoundingClientRect();
        // A floating button over a page that scrolls is fine when the page can carry the
        // control out from under it.
        let sc = el.parentElement;
        for (; sc; sc = sc.parentElement) { const o = getComputedStyle(sc).overflowY; if ((o === 'auto' || o === 'scroll') && sc.scrollHeight > sc.clientHeight + 1) break; }
        if (!sc) sc = document.scrollingElement;
        const roomDown = sc.scrollHeight - sc.clientHeight - sc.scrollTop, roomUp = sc.scrollTop;
        const need = Math.max(r.bottom - fr.top, fr.bottom - r.top);
        const freed = roomDown >= r.bottom - fr.top + 1 || roomUp >= fr.bottom - r.top + 1;
        if (!freed && fr.width * fr.height < 0.35 * W * H && !hit.closest('dialog, [role=dialog], [aria-modal=true]'))
          out.push({ what: name(el), where: path(el), rect: [r.left, r.top, r.width, r.height].map(Math.round), under: ['covered by ' + path(hit)] });
      }
      continue;
    }
    // Under which strips does it reach, and is any of it pressable outside them?
    const under = [];
    for (const [n, x1, y1, x2, y2] of strips) {
      const ox = Math.min(r.right, x2) - Math.max(r.left, x1), oy = Math.min(r.bottom, y2) - Math.max(r.top, y1);
      if (ox > 1 && oy > 1) under.push(n + ' ' + Math.round(ox) + 'x' + Math.round(oy));
    }
    if (!under.length) continue;
    // Content that a scroller can still move out of the strip is not stuck there.
    let sc = el.parentElement;
    for (; sc; sc = sc.parentElement) {
      const o = getComputedStyle(sc).overflowY;
      if ((o === 'auto' || o === 'scroll') && sc.scrollHeight > sc.clientHeight + 1) break;
    }
    if (!sc) sc = document.scrollingElement;
    const room = sc.scrollHeight - sc.clientHeight - sc.scrollTop;
    const onlyBottom = under.every(u => u.startsWith('home indicator'));
    if (onlyBottom && room >= (r.bottom - (H - ins.bottom)) + 1) continue;
    // Something inside a scroller that is scrolled to show it is fine only if the scroller
    // itself starts outside the strip; we check at the scroller's rest, so report all.
    out.push({ what: name(el), where: path(el), rect: [r.left, r.top, r.width, r.height].map(Math.round), under });
  }
  return out;
}
"""


def sign_in(page):
    page.goto(BASE + '/login')
    page.wait_for_load_state('domcontentloaded')
    u = page.locator('#email').first
    u.fill(USER)
    pw = page.locator('input[type=password]')
    if not pw.is_visible():
        page.click('#continueBtn')
        pw.wait_for(state='visible')
    pw.fill(PW)
    page.keyboard.press('Enter')
    page.wait_for_url(lambda u: '/login' not in u, timeout=30000)


def settle(page, ms=1200):
    page.wait_for_timeout(ms)


def open_orb(page):
    page.goto(BASE + '/'); settle(page, 2500)
    page.evaluate("document.getElementById('orbOpen') && document.getElementById('orbOpen').click()")
    settle(page, 1200)
    # On a phone the circle is the menu button: the orb opens from its row at the drawer's foot.
    page.evaluate("(() => { const l = document.getElementById('orbLayer'); if (l && l.dataset.orb !== 'open') document.getElementById('orbRow').click(); })()")
    settle(page, 1500)


def orb_then(btn):
    def f(page):
        open_orb(page)
        page.evaluate(f"document.getElementById('{btn}') && document.getElementById('{btn}').click()")
        settle(page, 1200)
    return f


def path(p):
    def f(page):
        page.goto(BASE + p); settle(page, 2500)
    return f


def force_dialog(did):
    """Open one dialog from the main page by force, to check its frame's controls."""
    def f(page):
        page.goto(BASE + '/'); settle(page, 2500)
        page.evaluate("""(id) => { const d = document.getElementById(id); if (!d) return;
          d.hidden = false; d.removeAttribute('hidden');
          if (d.tagName === 'DIALOG' && !d.open) { try { d.showModal(); } catch (e) { d.setAttribute('open', ''); } }
          d.style.display = d.style.display === 'none' ? '' : d.style.display; }""", did)
        settle(page, 600)
    return f


def menu(page):
    page.goto(BASE + '/'); settle(page, 2500)
    page.evaluate("""() => { const b = document.querySelector('#navToggle, .nav-toggle, [aria-label*="menu" i], #orbOpen'); b && b.click(); }""")
    settle(page, 1000)


def keyboard(page):
    """The software keyboard: the page uses interactive-widget=resizes-content, so on iOS the
    visible viewport shrinks; we stand that in with a shorter window and the composer focused."""
    page.goto(BASE + '/'); settle(page, 2500)
    page.evaluate("() => { const t = document.querySelector('textarea, [contenteditable=true]'); t && t.focus(); }")
    CDP[0].send('Emulation.setSafeAreaInsetsOverride', {'insets': dict(INS_NOW, bottom=0)})
    vp = page.viewport_size
    page.set_viewport_size({'width': vp['width'], 'height': vp['height'] - (336 if vp['height'] > 500 else 200)})
    settle(page, 800)


def taps(page):
    """Real taps, as a finger: each of the open orb's controls does its job."""
    def tap(sel):
        r = page.locator(sel).bounding_box()
        page.touchscreen.tap(r['x'] + r['width'] / 2, r['y'] + r['height'] / 2); settle(page, 900)
    open_orb(page)
    assert page.locator('#orbLayer').get_attribute('data-orb') == 'open', 'orb did not open'
    tap('#orbCog'); assert page.locator('#orbPanel').is_visible(), 'cog tap did not open the settings'
    tap('#orbCog'); assert not page.locator('#orbPanel').is_visible(), 'cog tap did not close the settings'
    before = page.locator('#orbSound').get_attribute('aria-pressed')
    tap('#orbSound'); assert page.locator('#orbSound').get_attribute('aria-pressed') != before, 'sound tap did nothing'
    tap('#orbSound')
    tap('#orbUsage'); assert page.locator('#orbUsageView').is_visible(), 'usage tap did not open the costs'
    tap('#orbUsage'); assert not page.locator('#orbUsageView').is_visible(), 'usage tap did not close the costs'
    tap('#orbClose'); assert page.locator('#orbLayer').get_attribute('data-orb') != 'open', 'close tap did not close the orb'
    open_orb(page)


SCENES = {
    'orb-taps': taps,
    'main': path('/'),
    'menu': menu,
    'orb-open': open_orb,
    'orb-settings': orb_then('orbCog'),
    'orb-costs': orb_then('orbUsage'),
    'keyboard': keyboard,
}
for p in ['/tasks', '/goals', '/decisions', '/actions', '/guide', '/guide/path', '/evolution', '/runs', '/brief',
          '/notifications', '/anatomy', '/rules', '/apps', '/thoughts', '/live', '/watch', '/box', '/offline',
          '/metabolism', '/synapse', '/receipts', '/music', '/home', '/clockwork', '/reminders', '/quests',
          '/feedback', '/handholding', '/gene-therapy', '/control', '/heartbeat', '/agent-instructions',
          '/mail/approvals', '/trials', '/evolution/testing', '/no-such-page-here']:
    SCENES['page' + p.replace('/', '-')] = path(p)
for d in ['contentPop', 'readingPop', 'freePop', 'toldFull', 'sharePanel', 'dvRemoveSheet', 'yrSheet', 'laSheet',
          'rulesPicker', 'nfAsk', 'oneStartDialog', 'parentNoteDialog', 'tierDialog', 'ownerDialog', 'underDialog',
          'delDialog', 'moveDialog', 'nameDialog', 'searchDialog', 'detachDialog', 'lightbox', 'picEditor']:
    SCENES['dialog-' + d] = force_dialog(d)

report = {}
INS_NOW = {}
CDP = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for dev, spec in DEVICES.items():
        for scheme in (['dark', 'light'] if os.environ.get('BOTH_THEMES') else ['dark']):
            ctx = b.new_context(viewport={'width': spec['w'], 'height': spec['h']}, is_mobile=True, has_touch=True,
                                device_scale_factor=2, color_scheme=scheme,
                                user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 RouhMobile/0.1.0')
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            CDP[:] = [cdp]
            cdp.send('Emulation.setSafeAreaInsetsOverride', {'insets': spec['ins']})
            INS_NOW.clear(); INS_NOW.update(spec['ins'])
            if not ONLY or 'signin' in ONLY:
                page.goto(BASE + '/login'); settle(page, 1200)
                faults = page.evaluate(CHECK_JS, [PRESSABLE, spec['ins']])
                report[f'{dev}/{scheme}/signin'] = faults
                page.screenshot(path=f'{OUT}/{dev}-{scheme}-signin.png')
                print(f'{dev}/{scheme}/signin', 'OK' if not faults else faults, flush=True)
            sign_in(page)
            for name, fn in SCENES.items():
                if ONLY and not any(o in name for o in ONLY.split(',')):
                    continue
                page.set_viewport_size({'width': spec['w'], 'height': spec['h']})
                INS_NOW.clear(); INS_NOW.update(spec['ins'])
                cdp.send('Emulation.setSafeAreaInsetsOverride', {'insets': spec['ins']})
                ins_used = dict(spec['ins'], bottom=0) if name == 'keyboard' else spec['ins']
                try:
                    fn(page)
                    faults = page.evaluate(CHECK_JS, [PRESSABLE, ins_used])
                except Exception as e:
                    faults = [{'error': str(e)[:200]}]
                key = f'{dev}/{scheme}/{name}'
                report[key] = faults
                if faults or name in ('orb-open', 'orb-settings', 'orb-costs', 'main', 'menu', 'keyboard'):
                    page.screenshot(path=f'{OUT}/{dev}-{scheme}-{name}.png')
                print(key, 'OK' if not faults else f'{len(faults)} FAULT(S)', flush=True)
                for f in faults[:8]:
                    print('   ', json.dumps(f), flush=True)
            ctx.close()
    b.close()
json.dump(report, open(f'{OUT}/report.json', 'w'), indent=1)
bad = sum(1 for v in report.values() if v)
print(f'\n{len(report)} scenes, {bad} with faults')
sys.exit(1 if bad else 0)
