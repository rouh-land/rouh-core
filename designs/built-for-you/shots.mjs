// The review panel's states, clicked into (they open over the page, so shoot.mjs cannot open them as the page loads).
// node shots.mjs <out folder>   (needs playwright where node finds it)
import { chromium } from 'playwright';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const out = process.argv[2] || path.join(here, 'shots');
const states = ['review', 'edit', 'done', 'fail', 'scale-review', 'secret', 'filtered'];
const browser = await chromium.launch({ env: { ...process.env, FONTCONFIG_FILE: process.env.FONTS || '' } });
let bad = 0;
for (const scheme of ['dark', 'light']) for (const [tag, w, h] of [['desk', 1440, 900], ['phone', 390, 844]]) for (const s of states) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: scheme });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', e => errs.push(String(e)));
  await page.goto('file://' + path.join(here, 'a-month', 'index.html') + '#' + (s === 'secret' ? 'review' : s === 'filtered' ? 'main' : s));
  await page.waitForTimeout(200);
  if (s === 'secret') await page.evaluate(() => document.querySelector('.flag.block').scrollIntoView({ block: 'center' }));
  if (s === 'filtered') await page.getByRole('button', { name: /You asked/ }).click();
  const side = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1 || document.querySelector('dialog').scrollWidth > document.querySelector('dialog').clientWidth + 1);
  const f = path.join(out, `review-${s}-${scheme}-${tag}.png`);
  await page.screenshot({ path: f, fullPage: s === 'filtered' });
  if (errs.length || side) { bad++; console.log('FAIL', f, errs.join(' | '), side ? 'panel scrolls sideways' : ''); } else console.log('ok  ', f);
  await ctx.close();
}
await browser.close();
process.exit(bad ? 1 : 0);
