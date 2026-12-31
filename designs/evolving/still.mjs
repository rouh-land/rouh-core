// The evolving screen's still picture, out of the very shape its 3D draws: node designs/evolving/still.mjs
// writes guard/rescue/orb/still.svg. Shown until the 3D is there, and where there is none.
import { readFileSync, writeFileSync } from 'node:fs';
const here = new URL('.', import.meta.url), top = new URL('../../', here);
const src = readFileSync(new URL('guard/rescue/orb/orb.js', top), 'utf8');
const { tree } = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
const rules = JSON.parse(readFileSync(new URL('rouh/static/orb-branching.json', top), 'utf8'));
const f = (n) => (n * 1000).toFixed(0);
const path = (pts) => {
  const q = pts.map(([x, y, z]) => { const k = 2.44 / (2.44 - z); return [x * k, -(y * Math.cos(0.12) - z * Math.sin(0.12)) * k]; });
  let d = `M${f(q[0][0])} ${f(q[0][1])}`;
  for (let i = 1; i < q.length - 1; i++) d += `Q${f(q[i][0])} ${f(q[i][1])} ${f((q[i][0] + q[i + 1][0]) / 2)} ${f((q[i][1] + q[i + 1][1]) / 2)}`;
  return d + `L${f(q.at(-1)[0])} ${f(q.at(-1)[1])}`;
};
const lines = tree(rules).map((t) => {
  const isNew = t.kind === 'new';
  return `<path${isNew ? ` class="new${t.depth === 2 ? ' bud' : ''}" pathLength="1"` : ''} d="${path(t.pts)}" stroke="${isNew ? '#ffc933' : rules.palette[t.kind]}" stroke-width="${f(t.radius * (isNew ? 1.8 : 1.5))}"/>`;
});
writeFileSync(new URL('guard/rescue/orb/still.svg', top),
  `<svg viewBox="-840 -840 1680 1680" fill="none" stroke-linecap="round" aria-hidden="true"><defs><radialGradient id="g"><stop offset="0" stop-color="#fff"/><stop offset=".25" stop-color="#fff" stop-opacity=".55"/><stop offset=".6" stop-color="#fff" stop-opacity=".08"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>${lines.join('')}<circle r="165" fill="url(#g)"/><circle r="35" fill="#fff"/></svg>\n`);
