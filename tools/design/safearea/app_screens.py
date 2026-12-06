#!/usr/bin/env python3
"""The iPhone app's own screens (rouh-mobile's www, in its demo states) at iPhone size with the
safe area emulated, with check.py's rule.

    .venv-e2e/bin/python tools/design/safearea/app_screens.py <rouh-mobile>/www OUTDIR
"""
import json, os, sys, subprocess, time
from playwright.sync_api import sync_playwright
src = open(os.path.join(os.path.dirname(__file__), 'check.py')).read()
CHECK_JS = src.split('CHECK_JS = r"""')[1].split('"""')[0]
PRESSABLE = src.split("PRESSABLE = (")[1].split(")\n")[0]
PRESSABLE = eval('(' + PRESSABLE + ')')
WWW, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
srv = subprocess.Popen([sys.executable, '-m', 'http.server', '5199', '--bind', '127.0.0.1', '-d', WWW], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
STATES = ['pair', 'paste', 'pair-error', 'waiting', 'refused', 'unreachable', 'revoked', 'ready', 'settings', 'unpair', 'approve', 'changed', 'request', 'request-sent', 'activity']
DEV = {'portrait': (393, 852, dict(top=59, bottom=34, left=0, right=0)), 'landscape': (852, 393, dict(top=0, bottom=21, left=59, right=59))}
bad = 0
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        for dev, (w, h, ins) in DEV.items():
            ctx = b.new_context(viewport={'width': w, 'height': h}, is_mobile=True, has_touch=True, device_scale_factor=2, color_scheme='dark')
            pg = ctx.new_page(); cdp = ctx.new_cdp_session(pg)
            cdp.send('Emulation.setSafeAreaInsetsOverride', {'insets': ins})
            for s in STATES:
                pg.goto(f'http://127.0.0.1:5199/?demo={s}'); pg.wait_for_timeout(700)
                f = pg.evaluate(CHECK_JS, [PRESSABLE, ins])
                pg.screenshot(path=f'{OUT}/{dev}-{s}.png')
                if f:
                    bad += 1
                print(dev, s, 'OK' if not f else json.dumps(f)[:400], flush=True)
            ctx.close()
        b.close()
finally:
    srv.kill()
print('states with faults:', bad); sys.exit(1 if bad else 0)
