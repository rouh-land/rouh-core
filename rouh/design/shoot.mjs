// Screenshots every design direction at desk width and phone width, and reports
// what a person would see as broken: sideways scrolling, images that did not
// load, console errors and network requests (a design must make none), text cut
// off at its container's edge, a page that draws almost nothing, and a fixed
// panel covering the page (the last three added in task 169, step 169-05).
//
//   node .claude/skills/bb-local-design/shoot.mjs <step>/designs [out-dir]
//   node .claude/skills/bb-local-design/shoot.mjs <step>/index.html [out-dir]
//
// Each folder under <designs> with an index.html is one direction. Screenshots go
// to <step>/temp/shots/<direction>-<dark|light>-<desk|phone>.png unless out-dir is given.
// Given one .html file instead (a workspace page: a step's page, an explainer), it checks
// that page alone and puts its screenshots in temp/shots/ beside it (added 7 November 2026).
// Needs playwright resolvable (see bb-visual-explainer/check-menu.mjs for how).
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright';

const target = path.resolve(process.argv[2] || '.');
const onePage = /\.html?$/i.test(target) && fs.existsSync(target) && fs.statSync(target).isFile();
const designs = onePage ? path.dirname(target) : target;
const out = path.resolve(process.argv[3] || (onePage ? path.join(designs, 'temp', 'shots') : path.join(designs, '..', 'temp', 'shots')));
fs.mkdirSync(out, { recursive: true });
// name -> the page's file
const pages = onePage ? { [path.basename(target).replace(/\.html?$/i, '')]: target } : Object.fromEntries(
  fs.readdirSync(designs, { withFileTypes: true })
    .filter(d => d.isDirectory() && fs.existsSync(path.join(designs, d.name, 'index.html')))
    .map(d => [d.name, path.join(designs, d.name, 'index.html')]));
const dirs = Object.keys(pages).sort();
if (!dirs.length) { console.error('No direction folders with index.html under ' + designs); process.exit(2); }

const SIZES = [['desk', 1440, 900], ['phone', 390, 844]];
// Our worker container maps system-ui and sans-serif to a typewriter font (Liberation Mono), so a design
// asking for the system font looked monospaced in screenshots, though not on a Mac or a phone (found in
// task 169, step 169-05). fonts.conf beside this file maps them to a normal sans, as a real device would.
const fontsConf = path.join(path.dirname(new URL(import.meta.url).pathname), 'fonts.conf');
const env = { ...process.env };
if (!env.FONTCONFIG_FILE && process.platform === 'linux' && fs.existsSync(fontsConf)) env.FONTCONFIG_FILE = fontsConf;
const browser = await chromium.launch({ env });
let problems = 0;
// Both themes: Playwright renders light unless told, and our pages are dark first.
const SCHEMES = ['dark', 'light'];
for (const name of dirs) {
  const url = pathToFileURL(pages[name]).href;
  for (const scheme of SCHEMES) for (const [size, width, height] of SIZES) {
    const tag = `${scheme}-${size}`;
    const ctx = await browser.newContext({ viewport: { width, height }, colorScheme: scheme, deviceScaleFactor: size === 'phone' ? 2 : 1 });
    const page = await ctx.newPage();
    const errors = [], requests = [];
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', e => errors.push(String(e)));
    page.on('request', r => { if (!r.url().startsWith('file:') && !r.url().startsWith('data:')) requests.push(r.url()); });
    await page.goto(url, { waitUntil: 'load' });
    await page.waitForTimeout(400);
    // Lazy pictures on pages not shown yet (an explainer's other menu pages) never load on their own, and
    // would read as broken: load them all, so a missing file is still caught (added 7 November 2026).
    await page.evaluate(() => Promise.all([...document.images].filter(i => i.loading === 'lazy').map(i => {
      i.loading = 'eager';
      return i.complete ? null : new Promise(r => { i.addEventListener('load', r, { once: true }); i.addEventListener('error', r, { once: true }); setTimeout(r, 5000); });
    })));
    const check = await page.evaluate(() => {
      const W = window.innerWidth, H = window.innerHeight;
      const shown = e => { const cs = getComputedStyle(e); return cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity > 0.05; };
      const label = e => (e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/)[0] : '')) + ' "' + (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 30) + '"';
      // Text cut off: an element holding text of its own whose content is wider or taller than its box,
      // either hidden by overflow (and not an intended ellipsis) or spilling over its edge.
      const cut = [];
      for (const e of document.body.querySelectorAll('*')) {
        if (cut.length >= 6) break;
        const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        if (!own || !shown(e)) continue;
        const r = e.getBoundingClientRect(); if (r.width <= 2 || r.height <= 2) continue; // also skips screen-reader-only text
        const cs = getComputedStyle(e);
        if (cs.clip !== 'auto' || /inset\(50%\)/.test(cs.clipPath)) continue;
        if (cs.textOverflow === 'ellipsis' || /^(auto|scroll)$/.test(cs.overflowX) || /^(auto|scroll)$/.test(cs.overflowY)) continue;
        if (['INPUT', 'TEXTAREA', 'SELECT', 'OPTION'].includes(e.tagName)) continue;
        // Where the element's own text really is: scrollWidth also grows for a pseudo-element, such as a
        // 44 px touch area made with ::after { position:absolute; inset:-11px }, which is not cut text
        // (found by run 2f037a9e on Rouh's Rules page, 7 November 2026).
        let tl = Infinity, tr = -Infinity, tb = -Infinity;
        for (const n of e.childNodes) if (n.nodeType === 3 && n.textContent.trim()) {
          const rg = document.createRange(); rg.selectNodeContents(n);
          for (const q of rg.getClientRects()) { if (!q.width) continue; tl = Math.min(tl, q.left); tr = Math.max(tr, q.right); tb = Math.max(tb, q.bottom); }
        }
        const wide = e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 0 && (tr > r.right + 2 || tl < r.left - 2);
        const tall = /hidden|clip/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 2 && e.clientHeight > 0 && !(+cs.webkitLineClamp > 0) && tb > r.bottom + 2;
        if (wide || tall) cut.push(label(e) + (wide ? ` ${e.scrollWidth - e.clientWidth}px wider` : '') + (tall ? ` ${e.scrollHeight - e.clientHeight}px taller` : '') + ' than its box');
        else if (r.right > W + 1 && r.left < W && !(function scrolls(a) { for (; a && a !== document.body; a = a.parentElement) { if (/^(auto|scroll)$/.test(getComputedStyle(a).overflowX)) return true; } return false; })(e.parentElement)) cut.push(label(e) + ' runs past the right edge of the screen');
      }
      // A page that draws almost nothing on its first screen.
      let ink = 0, chars = 0;
      for (const e of document.body.querySelectorAll('*')) {
        if (!shown(e)) continue;
        const r = e.getBoundingClientRect(); if (r.bottom < 0 || r.top > H || !r.width || !r.height) continue;
        if (['IMG', 'SVG', 'CANVAS', 'VIDEO', 'svg'].includes(e.tagName)) ink += Math.min(r.width, W) * Math.min(r.height, H);
        for (const n of e.childNodes) if (n.nodeType === 3) chars += n.textContent.trim().length;
      }
      const empty = chars < 40 && ink < W * H * 0.05;
      // A fixed panel that covers much of the first screen as the page opens.
      const covers = [];
      for (const e of document.body.querySelectorAll('*')) {
        const cs = getComputedStyle(e); if (cs.position !== 'fixed' || !shown(e) || cs.pointerEvents === 'none') continue;
        const r = e.getBoundingClientRect();
        const area = Math.max(0, Math.min(r.right, W) - Math.max(r.left, 0)) * Math.max(0, Math.min(r.bottom, H) - Math.max(r.top, 0));
        if (area > W * H * 0.25) covers.push(label(e) + ` covers ${Math.round(100 * area / (W * H))}% of the screen`);
      }
      return {
        sideways: document.documentElement.scrollWidth > window.innerWidth + 1,
        broken: [...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src')),
        cut, empty, chars, covers,
      };
    });
    const file = path.join(out, `${name}-${tag}.png`);
    await page.screenshot({ path: file, fullPage: true });
    const issues = [];
    if (check.sideways) issues.push('scrolls sideways');
    if (check.broken.length) issues.push('broken images: ' + check.broken.join(', '));
    if (errors.length) issues.push('console errors: ' + errors.join(' | '));
    if (requests.length) issues.push('network requests: ' + requests.join(', '));
    if (check.cut.length) issues.push('text cut off: ' + check.cut.join(' | '));
    if (check.empty) issues.push(`draws almost nothing on its first screen (${check.chars} characters of text)`);
    if (check.covers.length) issues.push('fixed panel over the page: ' + check.covers.join(' | '));
    problems += issues.length;
    console.log(`${issues.length ? 'FAIL' : 'ok  '} ${name} ${tag} -> ${file}${issues.length ? '\n     ' + issues.join('\n     ') : ''}`);
    await ctx.close();
  }
}
await browser.close();
console.log(problems ? `${problems} problem(s). Look at the screenshots too.` : 'No mechanical problems. Now look at every screenshot.');
process.exit(problems ? 1 : 0);
